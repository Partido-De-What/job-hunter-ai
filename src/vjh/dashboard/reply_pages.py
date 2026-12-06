"""Gmail tracking inbox and job-level reply history."""

from __future__ import annotations

import os
import sys

import streamlit as st
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import AppConfig
from ..db.tables import ApplicationReplyRow
from ..tracker.gmail import GmailError, connected_account, disconnect, gmail_link
from ..tracker.replies import LABELS, applied_jobs, review_reply, sync_replies
from .setup_pages import _new_console, save_settings


def _mailbox_settings(cfg: AppConfig) -> None:
    account = connected_account(cfg)
    if not account:
        st.info("Connect Gmail with read-only access to check for application replies.")
        st.caption("Create a Desktop OAuth client in Google Cloud, enable the Gmail API, then add "
                   "GMAIL_OAUTH_CLIENT_ID and GMAIL_OAUTH_CLIENT_SECRET to .env.")
        if st.button("Connect Gmail", type="primary"):
            if os.name == "nt":
                _new_console([sys.executable, "-m", "vjh.cli", "replies", "connect"], cfg.root)
                st.info("Finish in the browser, then reload this page.")
            else:
                st.code("vjh replies connect", language="bash")
                st.info("Run this in your Job Hunter terminal, finish in the browser, then reload this page.")
        return
    st.text(f"Connected Gmail: {account}")
    left, right = st.columns(2)
    if left.button("Check Gmail now", type="primary"):
        with st.spinner("Checking for application replies…"):
            st.success(sync_replies(cfg).summary)
    if right.button("Disconnect Gmail"):
        revoked = disconnect(cfg)
        st.session_state["reply_notice"] = ("Gmail disconnected." if revoked else
                                             "Disconnected locally. Revoke Job Hunter in your Google account.")
        st.rerun()


def _scheduled_settings(cfg: AppConfig) -> None:
    settings = cfg.settings.automation
    with st.expander("Scheduled checks"), st.form("reply_settings"):
        daily = st.checkbox("Check Gmail during each daily run", value=settings.check_application_replies)
        auto = st.checkbox("Update statuses automatically in confirmed threads",
                           value=settings.auto_update_from_replies)
        st.caption("Automatic updates require a sender you previously linked in that thread and a clear "
                   "interview, offer or rejection.")
        if st.form_submit_button("Save") and save_settings(cfg, {
            "automation.check_application_replies": daily, "automation.auto_update_from_replies": auto,
        }):
            st.rerun()


def _message(row: ApplicationReplyRow) -> None:
    st.text(row.subject or "(No subject)")
    st.text(f"{row.sender or 'Unknown sender'} · {row.received_at:%d %b %Y %H:%M} · {LABELS[row.kind]}")
    if link := gmail_link(row.mailbox, row.thread_id):
        st.link_button("Open in Gmail", link)


def _review(engine, row_id: int, job_id: int | None, update: bool) -> None:
    with Session(engine) as session, session.begin():
        changed = review_reply(session, row_id, job_id, update_stage=update)
    st.session_state["reply_notice"] = ("Reply ignored." if job_id is None else
                                         "Reply linked and application status updated." if changed else "Reply linked.")
    st.rerun()


def tracking_inbox(cfg: AppConfig, engine) -> None:
    if notice := st.session_state.pop("reply_notice", None):
        st.info(notice)
    try:
        _mailbox_settings(cfg)
    except (GmailError, OSError) as exc:
        st.error(str(exc))
    _scheduled_settings(cfg)
    with Session(engine) as session:
        count = session.scalar(select(func.count()).select_from(ApplicationReplyRow)
                               .where(ApplicationReplyRow.state == "pending"))
        pending = list(session.scalars(select(ApplicationReplyRow).where(ApplicationReplyRow.state == "pending")
                                       .order_by(ApplicationReplyRow.received_at.desc()).limit(25)))
        apps = [(j.id, a.date_submitted, f"#{j.id} {j.title} · {j.employer}") for a, j in applied_jobs(session)]
    st.subheader(f"To review ({count})")
    if not pending:
        st.caption("No replies waiting for review.")
    for row in pending:
        with st.container(border=True):
            _message(row)
            choices = {job_id: label for job_id, submitted, label in apps if submitted <= row.received_at.date()}
            options = [None, *choices]
            with st.form(f"reply_{row.id}"):
                selected = st.selectbox("Application", options,
                                        index=options.index(row.job_id) if row.job_id in choices else 0,
                                        format_func=lambda key, choices=choices: choices.get(key, "Select a submitted application"))
                update = st.checkbox("Apply the suggested status change", disabled=row.kind not in
                                     {"interview", "offer", "rejected"})
                left, right = st.columns(2)
                link = left.form_submit_button("Link reply", disabled=not choices)
                ignore = right.form_submit_button("Ignore")
            try:
                if ignore:
                    _review(engine, row.id, None, False)
                elif link and selected:
                    _review(engine, row.id, selected, update)
                elif link:
                    st.warning("Choose an application to link.")
            except GmailError as exc:
                st.error(str(exc))
    if count > len(pending):
        st.caption("Showing the newest 25 replies. Review them to reveal older items.")


def job_replies(engine, job_id: int) -> None:
    with Session(engine) as session:
        linked = list(session.scalars(select(ApplicationReplyRow).where(
            ApplicationReplyRow.job_id == job_id, ApplicationReplyRow.state == "linked")
            .order_by(ApplicationReplyRow.received_at.desc()).limit(25)))
    if linked:
        with st.expander(f"Gmail replies ({len(linked)} shown)"):
            for row in linked:
                _message(row)
