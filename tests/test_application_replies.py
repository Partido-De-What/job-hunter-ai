"""Gmail sync, manual review, and optional stage updates never access a real mailbox."""

import base64
from datetime import datetime, timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from vjh.automation.report import build_daily_report
from vjh.config import load_config
from vjh.db import migrate
from vjh.db.tables import ApplicationReplyRow, ApplicationRow, JobRow
from vjh.tracker.gmail import GMAIL_API, GmailError, GmailMailbox, GmailMessage
from vjh.tracker.replies import review_reply, sync_replies
from vjh.tracker.service import history, set_status

NOW = datetime(2026, 12, 6, 11)
ACK = "Thank you for your application for Research Technician at Acme."
INTERVIEW = "We would like to invite you to an interview next week."
OFFER = "We are pleased to offer you the role."


class Mailbox:
    account = "applicant@example.com"

    def __init__(self, messages):
        self.messages = {m.message_id: m for m in messages}
        self.fetched = []

    def ids(self, since):
        yield list(self.messages)

    def message(self, message_id):
        self.fetched.append(message_id)
        return self.messages[message_id]


def _message(id_, body, *, thread="fc", sender="jobs@acme.example", hour=1):
    return GmailMessage(id_, thread, NOW - timedelta(hours=hour), sender, "Recruitment", body)


@pytest.fixture
def project(fake_project):
    cfg = load_config(fake_project)
    cfg.settings.automation.check_application_replies = True
    migrate.upgrade(cfg.db_path)
    engine = migrate.make_engine(cfg.db_path)
    with Session(engine) as session, session.begin():
        job = JobRow(title="Research Technician", employer="Acme", source="manual",
                     discovered_at=NOW - timedelta(days=3), retrieved_at=NOW, content_hash="test")
        session.add(job)
        session.flush()
        job_id = job.id
        set_status(session, job_id, "applied", now=NOW - timedelta(days=2))
    yield cfg, engine, job_id
    engine.dispose()


def test_sync_suggests_matches_and_ignores_unrelated_mail(project):
    cfg, engine, job_id = project
    mailbox = Mailbox([_message("1", ACK), _message("2", "Your restaurant reservation is ready.", thread="aa")])
    result = sync_replies(cfg, now=NOW, mailbox=mailbox)
    assert (result.checked, result.pending, result.linked) == (2, 1, 0)
    assert sync_replies(cfg, now=NOW, mailbox=mailbox).checked == 0
    assert mailbox.fetched == ["1", "2"]
    with Session(engine) as session:
        queued, unrelated = session.scalars(select(ApplicationReplyRow).order_by(ApplicationReplyRow.id)).all()
        assert queued.job_id == job_id and queued.kind == "acknowledgement" and queued.state == "pending"
        assert unrelated.subject is None and unrelated.sender is None and unrelated.state == "ignored"
        report = build_daily_report(session, NOW, cfg.settings)
        assert report.application_replies == 1 and report.has_news


def test_confirmed_thread_updates_stages_when_opted_in(project):
    cfg, engine, job_id = project
    sync_replies(cfg, now=NOW, mailbox=Mailbox([_message("1", ACK, hour=4)]))
    with Session(engine) as session, session.begin():
        assert not review_reply(session, 1, job_id)
    cfg.settings.automation.auto_update_from_replies = True
    result = sync_replies(cfg, now=NOW, mailbox=Mailbox([
        _message("3", OFFER), _message("2", INTERVIEW, hour=2),
        _message("4", INTERVIEW, sender="different@acme.example", hour=3),
    ]))
    assert (result.linked, result.pending) == (2, 1)
    with Session(engine) as session:
        assert [event.to_status for event in history(session, job_id)] == ["new", "applied", "interview", "offer"]
        other_sender = session.scalar(select(ApplicationReplyRow).where(ApplicationReplyRow.message_id == "4"))
        assert other_sender.job_id == job_id and other_sender.state == "pending"
        assert session.scalar(select(ApplicationRow)).result == "offer"


def test_manual_review_updates_an_interview_once(project):
    cfg, engine, job_id = project
    msg = _message("1", INTERVIEW + "\n\nOn Monday someone wrote:\nUnfortunately we will not be progressing.")
    assert sync_replies(cfg, now=NOW, mailbox=Mailbox([msg])).pending == 1
    with Session(engine) as session, session.begin():
        assert review_reply(session, 1, job_id, update_stage=True)
    with Session(engine) as session, session.begin(), pytest.raises(GmailError, match="already been reviewed"):
        review_reply(session, 1, job_id, update_stage=True)
    with Session(engine) as session:
        assert session.scalar(select(ApplicationRow)).status == "interview"


def test_gmail_pages_and_payload_use_read_only_requests():
    def handler(request):
        assert request.method == "GET"
        if str(request.url).startswith(GMAIL_API + "/messages?"):
            nxt = request.url.params.get("pageToken")
            assert "after:" in request.url.params["q"]
            return httpx.Response(200, json=({"messages": [{"id": "d2"}]} if nxt else
                                              {"messages": [{"id": "d1"}], "nextPageToken": "next"}))
        assert request.url.params["format"] == "full"
        payload = {"mimeType": "multipart/alternative",
                   "headers": [{"name": "From", "value": "Acme <jobs@acme.example>"},
                               {"name": "Subject", "value": "Application update"}],
                   "parts": [{"mimeType": "text/html", "body": {"data": base64.urlsafe_b64encode(
                       b"<p>HTML</p>").decode()}},
                             {"mimeType": "text/plain", "body": {"data": base64.urlsafe_b64encode(
                                 ACK.encode()).decode()}},
                             {"mimeType": "text/plain", "filename": "private.txt", "body": {"attachmentId": "file"}}]}
        return httpx.Response(200, json={"threadId": "ac1", "internalDate": str(int(NOW.timestamp()) * 1000),
                                         "payload": payload})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        mailbox = GmailMailbox("fixture@example.com", client)
        assert list(mailbox.ids(NOW)) == [["d1"], ["d2"]]
        message = mailbox.message("d1")
    assert (message.sender, message.body, message.received) == ("jobs@acme.example", ACK, NOW)
