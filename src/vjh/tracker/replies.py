"""Find Gmail replies, suggest application matches, and record reviewed changes."""

from __future__ import annotations

import re
import unicodedata
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import httpx
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..config import AppConfig
from ..db import migrate
from ..db.tables import ApplicationEventRow, ApplicationReplyRow, ApplicationRow, JobRow
from .gmail import GmailError, GmailMailbox, GmailMessage, GmailMessageMissing, authorized_mailbox
from .service import set_status

LABELS = {"acknowledgement": "Application received", "interview": "Interview invitation",
          "offer": "Offer", "rejected": "Rejection", "reply": "Other reply"}

# A conflicting stage signal stays a generic reply, even for known threads.
SIGNALS = {
    "rejected": re.compile(r"\b(?:not (?:be )?(?:moving|progressing|proceeding)|(?:not|unable to) offer you|"
                           r"decided (?:not to|to move forward with other)|application (?:was |has been )?rejected|"
                           r"(?:application|bewerbung) absage|leider.{0,30}nicht|nicht weiter berücksichtigen|"
                           r"non (?:è stata selezionata|proseguiremo|possiamo proseguire)|esito negativo)\b"),
    "interview": re.compile(r"\b(?:invit\w* you to (?:an? )?(?:\w+ ){0,3}interview|"
                            r"(?:schedule|arrange|book) (?:an? |your )?(?:\w+ ){0,2}interview|interview invitation|"
                            r"einladung zum (?:vorstellungs|bewerbungs)gespräch|"
                            r"(?:invito|invitiamo) (?:a|al|ad un|a un) colloquio)\b"),
    "offer": re.compile(r"\b(?:pleased to offer you (?:the|a|an)|(?:formal |employment )offer letter|job offer|"
                        r"wir möchten ihnen die stelle anbieten|arbeitsangebot|offerta di (?:lavoro|assunzione))\b"),
    "acknowledgement": re.compile(r"\b(?:thank(?:s| you) for (?:applying|your application)|"
                                  r"(?:received|receiving) your application|application (?:received|confirmation)|"
                                  r"bewerbung (?:erhalten|eingegangen)|vielen dank für ihre bewerbung|"
                                  r"ricevuto la (?:tua|sua) candidatura|grazie per la (?:tua|sua) candidatura)\b"),
}
AUTO_SIGNALS = {
    "interview": re.compile(r"\b(?:invit\w* you to (?:an? )?(?:\w+ ){0,3}interview|"
                            r"einladung zum (?:vorstellungs|bewerbungs)gespräch|"
                            r"invitiamo (?:a|al|ad un|a un) colloquio)\b"),
    "offer": re.compile(r"\b(?:pleased to offer you (?:the|a|an)|wir möchten ihnen die stelle anbieten)\b"),
    "rejected": re.compile(r"\b(?:will not (?:be )?(?:moving|progressing|proceeding)|decided not to proceed|"
                           r"nicht weiter berücksichtigen|non (?:proseguiremo|possiamo proseguire))\b"),
}
QUOTED = re.compile(r"(?im)^(?:\s*>|on .{1,300} wrote:|am .{1,300} schrieb .*?:|"
                    r"il .{1,300} ha scritto:|[- ]{2,}(?:original message|forwarded message))")
POST_APPLICATION = {"applied", "interview", "offer", "rejected", "archived"}
TRANSITIONS = {"applied": {"interview", "offer", "rejected"},
               "interview": {"offer", "rejected"}}


@dataclass(frozen=True)
class ReplySync:
    checked: int = 0
    pending: int = 0
    linked: int = 0

    @property
    def summary(self) -> str:
        return f"{self.checked} message(s) checked, {self.pending} to review, {self.linked} linked"


def _words(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(re.findall(r"[^\W_]+", value))


def _contains(phrase: str, words: str) -> bool:
    return len(phrase) >= 3 and f" {phrase} " in f" {words} "


def _classify(message: GmailMessage) -> tuple[str | None, str, bool]:
    body = QUOTED.split(message.body, maxsplit=1)[0][:4000]
    body = unicodedata.normalize("NFKC", " ".join(body.casefold().split()))
    content = " ".join((message.subject.casefold(), body))
    stages = [kind for kind in TRANSITIONS["applied"] if SIGNALS[kind].search(content)]
    if len(stages) > 1:
        return "reply", _words(content), False
    if stages:
        kind = stages[0]
        return kind, _words(content), bool(AUTO_SIGNALS[kind].search(body))
    kind = "acknowledgement" if SIGNALS["acknowledgement"].search(content) else None
    return kind, _words(content), False


def applied_jobs(session: Session) -> list[tuple[ApplicationRow, JobRow]]:
    query = select(ApplicationRow, JobRow).join(JobRow, ApplicationRow.job_id == JobRow.id).where(
        ApplicationRow.status.in_(POST_APPLICATION), ApplicationRow.date_submitted.is_not(None))
    return [(app, job) for app, job in session.execute(query)]


def _domain_matches(sender: str, url: str | None) -> bool:
    domain = sender.rpartition("@")[2]
    try:
        job_host = (urlsplit(url or "").hostname or "").removeprefix("www.").casefold()
    except ValueError:
        return False
    return bool(domain and job_host and (domain == job_host or domain.endswith("." + job_host)))


def _suggest(session: Session, mailbox: str, msg: GmailMessage, words: str,
             candidates: list[tuple[ApplicationRow, JobRow]]) -> tuple[int | None, bool]:
    eligible = {j.id: j for a, j in candidates if a.date_submitted <= msg.received.date()}
    if msg.thread_id:
        history = session.execute(select(ApplicationReplyRow.job_id, ApplicationReplyRow.sender).where(
            ApplicationReplyRow.mailbox == mailbox, ApplicationReplyRow.thread_id == msg.thread_id,
            ApplicationReplyRow.confirmed.is_(True))).all()
        confirmed = {job_id for job_id, _ in history if job_id in eligible}
        if len(confirmed) == 1:
            job_id = confirmed.pop()
            known_sender = bool(msg.sender and any(job == job_id and sender == msg.sender for job, sender in history))
            return job_id, known_sender
        if confirmed:
            return None, False
    matches = [j.id for j in eligible.values()
               if _contains(_words(j.title), words)
               and (_contains(_words(j.employer), words) or _domain_matches(msg.sender, j.url))]
    return (matches[0] if len(matches) == 1 else None), False


def _update_stage(session: Session, row: ApplicationReplyRow, app: ApplicationRow,
                  *, automatic: bool) -> bool:
    if row.kind not in TRANSITIONS.get(app.status, ()):
        return False
    if automatic:
        last_event = session.scalar(select(func.max(ApplicationEventRow.occurred_at)).where(
            ApplicationEventRow.application_id == app.id,
            (ApplicationEventRow.from_status.is_(None)) | (ApplicationEventRow.from_status != ApplicationEventRow.to_status)))
        if last_event and last_event > row.received_at:
            return False
    note = f"Gmail reply #{row.id} ({'automatic' if automatic else 'reviewed'})"
    set_status(session, app.job_id, row.kind, note=note, when=row.received_at.date(),
               now=row.received_at if automatic else None)
    return True


def _scan(session: Session, mailbox: str, messages: list[GmailMessage], now: datetime,
          auto_update: bool) -> ReplySync:
    candidates = applied_jobs(session)
    by_job = {j.id: a for a, j in candidates}
    pending = linked = checked = 0
    for msg in sorted(messages, key=lambda message: message.received):
        if session.scalar(select(ApplicationReplyRow.id).where(ApplicationReplyRow.mailbox == mailbox,
                                                                 ApplicationReplyRow.message_id == msg.message_id)):
            continue
        kind, words, clear_stage = _classify(msg)
        job_id, known_thread = _suggest(session, mailbox, msg, words, candidates)
        if kind is None and job_id is not None:
            kind = "reply"
        row = ApplicationReplyRow(mailbox=mailbox, message_id=msg.message_id,
                                  thread_id=msg.thread_id if kind else None, job_id=job_id, received_at=msg.received,
                                  discovered_at=now, sender=msg.sender if kind else None,
                                  subject=msg.subject if kind else None, kind=kind,
                                  state="pending" if kind else "ignored", confirmed=False)
        session.add(row)
        checked += 1
        if kind:
            session.flush()
            if auto_update and known_thread and clear_stage and _update_stage(session, row, by_job[job_id], automatic=True):
                row.state = "linked"
                linked += 1
            else:
                pending += 1
    return ReplySync(checked, pending, linked)


def sync_replies(cfg: AppConfig, *, now: datetime | None = None, mailbox: GmailMailbox | None = None) -> ReplySync:
    now = now or datetime.now()
    settings = cfg.settings.automation
    if migrate.current_revision(cfg.db_path) != migrate.head_revision():
        raise GmailError("The database needs an upgrade. Run vjh init.")
    since = now - timedelta(days=settings.reply_lookback_days)
    engine = migrate.make_engine(cfg.db_path)
    try:
        with ExitStack() as stack:
            source = mailbox if mailbox is not None else authorized_mailbox(
                cfg, stack.enter_context(httpx.Client(timeout=20)))
            messages = []
            for page in source.ids(since):
                if not page:
                    continue
                with Session(engine) as session:
                    seen = set(session.scalars(select(ApplicationReplyRow.message_id).where(
                        ApplicationReplyRow.mailbox == source.account, ApplicationReplyRow.message_id.in_(page))))
                for message_id in (item for item in page if item not in seen):
                    try:
                        messages.append(source.message(message_id))
                    except GmailMessageMissing:
                        continue
                    if len(messages) >= settings.reply_max_messages:
                        break
                if len(messages) >= settings.reply_max_messages:
                    break
        if not messages:
            return ReplySync()
        with Session(engine) as session, session.begin():
            # Serialize the short local write phase with other syncs and review actions.
            session.execute(text("BEGIN IMMEDIATE"))
            return _scan(session, source.account, messages, now, settings.auto_update_from_replies)
    finally:
        engine.dispose()


def review_reply(session: Session, reply_id: int, job_id: int | None, *, update_stage: bool = False) -> bool:
    """Link to an application or ignore. Returns whether the application moved stages."""
    session.execute(text("BEGIN IMMEDIATE"))
    row = session.get(ApplicationReplyRow, reply_id)
    if row is None or row.state != "pending":
        raise GmailError("This reply has already been reviewed or is no longer available.")
    if job_id is None:
        row.state = "ignored"
        return False
    app = session.scalar(select(ApplicationRow).where(ApplicationRow.job_id == job_id))
    if (app is None or app.status not in POST_APPLICATION or not app.date_submitted
            or row.received_at.date() < app.date_submitted):
        raise GmailError("Choose an application submitted by the time this message arrived.")
    row.job_id = job_id
    row.state = "linked"
    row.confirmed = True
    return update_stage and _update_stage(session, row, app, automatic=False)
