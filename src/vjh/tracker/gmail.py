"""A read-only Gmail connection for post-application email tracking."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from email.headerregistry import Address
from email.utils import parseaddr
from pathlib import Path
from urllib.parse import quote, urlencode

import httpx
from bs4 import BeautifulSoup
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from oauthlib.oauth2 import OAuth2Error

from ..config import AppConfig
from ..linux.paths import data_home

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
AUTH_URI = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URI = "https://oauth2.googleapis.com/token"
REVOKE_URI = "https://oauth2.googleapis.com/revoke"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"
GMAIL_ID = re.compile(r"[A-Za-z0-9_-]{1,100}")
MAX_TEXT = 10000


class GmailError(RuntimeError):
    pass


class GmailMessageMissing(GmailError):
    pass


def _credential_path(cfg: AppConfig) -> Path:
    if os.name == "nt":
        home = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    else:
        home = data_home(os.environ, str(Path.home()))
    project = hashlib.sha256(os.fsencode(os.path.normcase(cfg.root.resolve()))).hexdigest()
    return Path(home) / "job-hunter" / "gmail" / project / "connection.json"


def _client_credentials() -> tuple[str, str]:
    client_id = os.environ.get("GMAIL_OAUTH_CLIENT_ID", "").strip()
    secret = os.environ.get("GMAIL_OAUTH_CLIENT_SECRET", "").strip()
    if not client_id or not secret:
        raise GmailError("Set GMAIL_OAUTH_CLIENT_ID and GMAIL_OAUTH_CLIENT_SECRET in .env to connect Gmail.")
    return client_id, secret


def _load_connection(cfg: AppConfig) -> dict | None:
    try:
        value = json.loads(_credential_path(cfg).read_text(encoding="utf-8"))
        if not isinstance(value, dict) or not all(isinstance(value.get(k), str) and value[k]
                                                  for k in ("account", "refresh_token", "client_id")):
            raise ValueError
        return value
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise GmailError("Could not read the local Gmail connection. Reconnect Gmail.") from None


def connected_account(cfg: AppConfig) -> str | None:
    info = _load_connection(cfg)
    return info["account"] if info else None


def _save_connection(cfg: AppConfig, value: dict) -> None:
    path = _credential_path(cfg)
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            json.dump(value, handle)
            handle.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def _mailbox(client: httpx.Client) -> str:
    account = _get(client, "/profile").get("emailAddress", "").strip().casefold()
    try:
        address = Address(addr_spec=account)
    except ValueError:
        raise GmailError("Gmail did not return a valid mailbox address.") from None
    if not address.domain:
        raise GmailError("Gmail did not return a valid mailbox address.")
    return account


def connect(cfg: AppConfig) -> str:
    client_id, secret = _client_credentials()
    flow = InstalledAppFlow.from_client_config(
        {"installed": {"client_id": client_id, "client_secret": secret,
                       "auth_uri": AUTH_URI, "token_uri": TOKEN_URI}},
        scopes=[SCOPE], autogenerate_code_verifier=True,
    )
    try:
        credentials = flow.run_local_server(host="127.0.0.1", port=0, prompt="consent", timeout_seconds=180,
                                            authorization_prompt_message=None,
                                            success_message="Return to Job Hunter to finish connecting Gmail.")
    except (OSError, ValueError, OAuth2Error, GoogleAuthError, AttributeError):
        raise GmailError("Gmail authorization failed or was cancelled. Check your Desktop OAuth configuration.") from None
    if not credentials.refresh_token or SCOPE not in (credentials.granted_scopes or credentials.scopes or []):
        raise GmailError("Google did not grant renewable read-only Gmail access.")
    with httpx.Client(headers={"Authorization": f"Bearer {credentials.token}"}, timeout=20) as client:
        account = _mailbox(client)
    _save_connection(cfg, {"account": account, "refresh_token": credentials.refresh_token, "client_id": client_id})
    return account


def disconnect(cfg: AppConfig) -> bool:
    info = _load_connection(cfg)
    if not info:
        return True
    try:
        revoked = httpx.post(REVOKE_URI, data={"token": info["refresh_token"]}, timeout=15).is_success
    except httpx.RequestError:
        revoked = False
    _credential_path(cfg).unlink(missing_ok=True)
    return revoked


def _get(client: httpx.Client, path: str, **params) -> dict:
    try:
        response = client.get(GMAIL_API + path, params=params)
    except httpx.RequestError:
        raise GmailError("Could not reach Gmail.") from None
    if response.status_code == 404 and path.startswith("/messages/"):
        raise GmailMessageMissing("The message was removed from Gmail.")
    if response.status_code in {401, 403}:
        raise GmailError("Gmail refused access. Check that the Gmail API is enabled and reconnect Gmail.")
    if response.is_error:
        raise GmailError(f"Gmail returned HTTP {response.status_code}.")
    try:
        return response.json()
    except ValueError:
        raise GmailError("Gmail returned an invalid response.") from None


def _plain_body(payload: dict) -> str:
    if payload.get("filename"):
        return ""
    if parts := payload.get("parts"):
        if payload.get("mimeType") == "multipart/alternative":
            parts = sorted(parts, key=lambda p: p.get("mimeType") != "text/plain")
            return next((body for part in parts if (body := _plain_body(part))), "")
        return "\n".join(filter(None, (_plain_body(part) for part in parts)))[:MAX_TEXT]
    mime = payload.get("mimeType")
    data = (payload.get("body") or {}).get("data", "")
    if mime not in {"text/plain", "text/html"} or not data:
        return ""
    try:
        # Attachments are never fetched. Limit inline data before decoding.
        text = base64.urlsafe_b64decode(data[: 4 * MAX_TEXT] + "===").decode("utf-8", errors="replace")
    except ValueError:
        return ""
    if mime == "text/html":
        soup = BeautifulSoup(text, "html.parser")
        for quote in soup.select("blockquote, .gmail_quote"):
            quote.decompose()
        text = soup.get_text("\n", strip=True)
    return text[:MAX_TEXT]


@dataclass(frozen=True)
class GmailMessage:
    message_id: str
    thread_id: str
    received: datetime
    sender: str
    subject: str
    body: str


def gmail_link(account: str, thread_id: str | None) -> str | None:
    if thread_id and GMAIL_ID.fullmatch(thread_id):
        return "https://mail.google.com/mail/?" + urlencode({"authuser": account}) + "#all/" + thread_id
    return None


class GmailMailbox:
    def __init__(self, account: str, client: httpx.Client):
        self.account = account
        self.client = client

    def ids(self, since: datetime) -> Iterator[list[str]]:
        params = {"q": f"after:{int(since.timestamp())} -in:sent -in:drafts -category:promotions -category:social",
                  "maxResults": 100}
        while True:
            result = _get(self.client, "/messages", **params)
            yield [entry["id"] for entry in result.get("messages", []) if GMAIL_ID.fullmatch(entry["id"])]
            if not (next_page := result.get("nextPageToken")):
                return
            params["pageToken"] = next_page

    def message(self, message_id: str) -> GmailMessage:
        msg = _get(self.client, "/messages/" + quote(message_id, safe=""), format="full",
                   fields="threadId,internalDate,payload")
        payload = msg.get("payload") or {}
        headers = {h["name"].casefold(): h["value"] for h in payload.get("headers", [])}
        received = datetime.fromtimestamp(int(msg["internalDate"]) / 1000)
        sender = parseaddr(headers.get("from", ""))[1].casefold()[:320]
        subject = " ".join(headers.get("subject", "").split())[:500]
        return GmailMessage(message_id, msg.get("threadId", ""), received, sender, subject, _plain_body(payload))


def authorized_mailbox(cfg: AppConfig, client: httpx.Client) -> GmailMailbox:
    info = _load_connection(cfg)
    if not info:
        raise GmailError("Gmail is not connected. Run vjh replies connect.")
    client_id, secret = _client_credentials()
    if client_id != info["client_id"]:
        raise GmailError("The Gmail OAuth client changed. Reconnect Gmail before checking for replies.")
    credentials = Credentials(token=None, refresh_token=info["refresh_token"], token_uri=TOKEN_URI,
                              client_id=client_id, client_secret=secret, scopes=[SCOPE])

    def token_request(*args, **kwargs):
        return Request()(*args, **{**kwargs, "timeout": 20})

    try:
        credentials.refresh(token_request)
    except GoogleAuthError:
        raise GmailError("Could not renew Gmail access. Check your connection or reconnect Gmail.") from None
    client.headers["Authorization"] = f"Bearer {credentials.token}"
    return GmailMailbox(info["account"], client)
