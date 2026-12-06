"""Sign in with ChatGPT for local open-source clients."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import tempfile
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4

import httpx
import jwt
from filelock import FileLock
from filelock import Timeout as LockTimeout

from ..linux.paths import data_home
from .client import BackendUnavailable

ISSUER = "https://auth.openai.com"
AUTHORIZE = ISSUER + "/api/accounts/authorize"
TOKEN = ISSUER + "/api/accounts/oauth/token"
REVOKE = ISSUER + "/api/accounts/oauth/revoke"
JWKS = ISSUER + "/.well-known/jwks.json"
RESOURCE = "https://api.openai.com/v1"
REGISTER = "dynamic_agent_client"
PLAN_SCOPE = "chatgpt.tokens.use.direct"
SCOPES = f"openid profile email offline_access resource.invoke {PLAN_SCOPE}"
CALLBACK_PATH = "/auth/callback"
LOGIN_AGAIN = "Run vjh openai login to connect ChatGPT."


def _browser_authorize(query: dict[str, str]) -> tuple[dict[str, str], str]:
    result: dict[str, str] = {}

    class Callback(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(3)
            super().setup()

        def log_message(self, *_):
            pass  # The request URL contains an authorization code.

        def do_GET(self):
            url = urlsplit(self.path)
            fields = parse_qs(url.query)
            state = fields.get("state", [""])[0]
            valid = url.path == CALLBACK_PATH and hmac.compare_digest(state.encode(), query["state"].encode())
            if valid:
                result.update({k: fields[k][0] for k in ("code", "client_id", "error") if k in fields})
                if not result:
                    result["error"] = "missing_code"
            body = (b"Return to Job Hunter to finish signing in." if valid else b"Invalid sign-in callback.")
            self.send_response(200 if valid else 400)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        redirect = f"http://127.0.0.1:{server.server_port}{CALLBACK_PATH}"
        # The URL may contain a previous ID token. Pass it only to the browser.
        if not webbrowser.open(AUTHORIZE + "?" + urlencode({**query, "redirect_uri": redirect})):
            raise BackendUnavailable("Could not open a browser on this computer for ChatGPT sign-in.")
        deadline = time.monotonic() + 180
        server.timeout = 1
        while not result and time.monotonic() < deadline:
            server.handle_request()
    if not result:
        raise BackendUnavailable("ChatGPT sign-in timed out.")
    return result, redirect


def _token(client: httpx.Client, **data) -> dict:
    response = client.post(TOKEN, data={**data, "resource": RESOURCE})
    if response.is_error:
        try:
            expired = response.json().get("error") in {"invalid_grant", "invalid_client"}
        except ValueError:
            expired = False
        if expired:
            raise BackendUnavailable(f"The ChatGPT authorization expired or was revoked. {LOGIN_AGAIN}")
        raise BackendUnavailable(f"OpenAI could not authorize Job Hunter (HTTP {response.status_code}).")
    token = response.json()
    if not isinstance(token, dict):
        raise BackendUnavailable("OpenAI returned an invalid token response.")
    return token


def _validate_id_token(value: str, client_id: str, nonce: str) -> dict:
    try:
        key = jwt.PyJWKClient(JWKS, timeout=15).get_signing_key_from_jwt(value).key
        claims = jwt.decode(value, key, algorithms=["RS256"], audience=client_id, issuer=ISSUER,
                            options={"require": ["iss", "aud", "exp", "sub", "nonce"]})
        if claims["nonce"] != nonce or claims.get("azp", client_id) != client_id:
            raise jwt.InvalidTokenError("nonce mismatch")
    except (jwt.PyJWTError, ValueError, TypeError):
        raise BackendUnavailable("Could not verify the OpenAI sign-in identity.") from None
    return claims


def _session(token: dict, previous: dict | None = None) -> dict:
    previous = previous or {}
    scope = token.get("scope")
    scopes = scope.split() if isinstance(scope, str) else previous.get("scopes", [])
    if not {PLAN_SCOPE, "resource.invoke"}.issubset(scopes):
        raise BackendUnavailable("This ChatGPT account did not grant plan usage to Job Hunter.")
    access = token.get("access_token")
    refresh = token.get("refresh_token") or previous.get("refresh_token")
    expiry = token.get("expires_in")
    if (str(token.get("token_type", "")).lower() != "bearer" or
            not isinstance(access, str) or not access or not isinstance(refresh, str) or not refresh or
            not isinstance(expiry, int) or expiry <= 0):
        raise BackendUnavailable("OpenAI returned incomplete ChatGPT session credentials.")
    return {"access_token": access, "refresh_token": refresh, "scopes": scopes,
            "expires_at": time.time() + expiry, "id_token": token.get("id_token") or previous.get("id_token")}


class ChatGPTAuth:
    def __init__(self, path: Path):
        self.path = path
        self.lock = FileLock(path.with_suffix(".lock"), timeout=35)

    @classmethod
    def for_project(cls, root: Path) -> ChatGPTAuth:
        home = (os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
                if os.name == "nt" else data_home(os.environ, str(Path.home())))
        project = hashlib.sha256(os.fsencode(os.path.normcase(root.resolve()))).hexdigest()
        return cls(Path(home) / "job-hunter" / "openai" / project / "accounts.json")

    def _read(self) -> dict:
        if not self.path.exists():
            return {"host": f"urn:uuid:{uuid4()}", "active": None, "accounts": {}}
        try:
            state = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(state.get("accounts"), dict) or not isinstance(state.get("host"), str):
                raise ValueError
            return state
        except (ValueError, AttributeError, OSError):
            raise BackendUnavailable("Could not read the local ChatGPT account settings.") from None

    def _write(self, state: dict) -> None:
        # NamedTemporaryFile creates the file privately. Replace credentials as a unit.
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                         delete=False) as handle:
            name = Path(handle.name)
            try:
                json.dump(state, handle)
                handle.close()
                name.replace(self.path)
            finally:
                name.unlink(missing_ok=True)

    def _prepare(self) -> None:
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)

    def login(self, *, new: bool = False, account: str | None = None) -> str:
        self._prepare()
        with self.lock:
            state = self._read()
            if not self.path.exists():
                self._write(state)
        selected = None if new else account or state["active"]
        previous = state["accounts"].get(selected)
        if account and previous is None:
            raise BackendUnavailable("Unknown ChatGPT account. Run vjh openai accounts to list saved registrations.")

        verifier = secrets.token_urlsafe(48)
        nonce = secrets.token_urlsafe(32)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        query = {"client_id": selected or REGISTER, "ext_agent_host_id": state["host"],
                 "response_type": "code", "scope": SCOPES, "resource": RESOURCE, "nonce": nonce,
                 "state": secrets.token_urlsafe(32), "code_challenge": challenge, "code_challenge_method": "S256"}
        if previous is None:
            query["agent_name_hint"] = "Job Hunter AI"
        elif previous.get("id_token"):
            query["id_token_hint"] = previous["id_token"]
        callback, redirect = _browser_authorize(query)
        if callback.get("error") or not callback.get("code"):
            raise BackendUnavailable("ChatGPT sign-in was declined or interrupted.")
        issued = callback.get("client_id")
        if (selected and issued and issued != selected) or (not selected and not issued):
            raise BackendUnavailable("OpenAI returned an unexpected ChatGPT client registration.")
        client_id = selected or issued
        if client_id == REGISTER:
            raise BackendUnavailable("OpenAI did not issue a ChatGPT client registration.")

        # Serialize exchange, refresh and logout for stored credentials.
        with self.lock, httpx.Client(timeout=15) as client:
            token = _token(client, grant_type="authorization_code", client_id=client_id,
                           code=callback["code"], code_verifier=verifier, redirect_uri=redirect)
            claims = _validate_id_token(token.get("id_token", ""), client_id, nonce)
            if previous and claims["sub"] != previous["subject"]:
                raise BackendUnavailable("ChatGPT signed in with a different account than selected.")
            session = _session(token)
            state = self._read()
            state["accounts"][client_id] = {"subject": claims["sub"], "email": claims.get("email"), **session}
            state["active"] = client_id
            self._write(state)
        return claims.get("email") or client_id

    def accounts(self) -> list[tuple[str, str, bool]]:
        state = self._read()
        return [(key, value.get("email") or key, key == state["active"])
                for key, value in state["accounts"].items()]

    def connection(self) -> str:
        state = self._read()
        account = state["accounts"].get(state["active"], {})
        if account.get("refresh_token"):
            return account.get("email") or state["active"]
        raise BackendUnavailable(f"ChatGPT is not connected. {LOGIN_AGAIN}")

    def access_token(self, client: httpx.Client, *, rejected: tuple[str, str] | None = None) -> tuple[str, str]:
        self.connection()
        try:
            with self.lock:
                state = self._read()
                active = state["active"]
                account = state["accounts"].get(active, {})
                if rejected and active != rejected[0]:
                    raise BackendUnavailable("The active ChatGPT account changed. Start the request again.")
                if not account.get("refresh_token"):
                    raise BackendUnavailable(f"ChatGPT is not connected. {LOGIN_AGAIN}")
                access = account["access_token"]
                if (active, access) != rejected and account["expires_at"] > time.time() + 60:
                    return active, access
                token = _token(client, grant_type="refresh_token", client_id=state["active"],
                               refresh_token=account["refresh_token"])
                # Retain the last verified ID token for reauthorization.
                token.pop("id_token", None)
                account.update(_session(token, account))
                self._write(state)
                return active, account["access_token"]
        except LockTimeout:
            raise BackendUnavailable("ChatGPT sign-in is busy. Try again shortly.") from None

    def logout(self) -> bool:
        self._prepare()
        with self.lock, httpx.Client(timeout=15) as client:
            state = self._read()
            active = state["active"]
            account = state["accounts"].get(active, {})
            refresh = account.get("refresh_token")
            confirmed = True
            if refresh:
                try:
                    confirmed = client.post(REVOKE, data={"token": refresh, "token_type_hint": "refresh_token",
                                                          "client_id": active}).status_code == 200
                except httpx.HTTPError:
                    confirmed = False
                state["accounts"][active] = {"subject": account["subject"], "email": account["email"]}
                self._write(state)
            return confirmed
