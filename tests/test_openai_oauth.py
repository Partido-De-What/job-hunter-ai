"""ChatGPT sign-in and Responses requests use simulated OpenAI services."""

import base64
import hashlib
import json
from urllib.parse import parse_qs

import httpx
import pytest

from vjh.cli_pipeline import _llm, backend_ready
from vjh.config import load_config
from vjh.llm import openai_oauth, openai_responses
from vjh.llm.client import BackendUnavailable
from vjh.llm.openai_oauth import ChatGPTAuth
from vjh.llm.openai_responses import OpenAILLM

TOKEN = {"access_token": "fixture-access", "refresh_token": "fixture-refresh",
         "token_type": "Bearer", "expires_in": 3600, "scope": openai_oauth.SCOPES, "id_token": "fixture-id"}


def test_dynamic_login_refresh_and_logout(tmp_path, monkeypatch):
    auth = ChatGPTAuth(tmp_path / "private" / "accounts.json")
    observed = {}

    def callback(query):
        observed.update(query)
        assert query["client_id"] == "dynamic_agent_client"
        assert query["ext_agent_host_id"].startswith("urn:uuid:")
        return {"code": "fixture-code", "client_id": "oaiapp_fixture"}, "http://127.0.0.1:1234/auth/callback"

    def handler(request):
        form = parse_qs(request.content.decode())
        assert form["client_id"] == ["oaiapp_fixture"]
        if str(request.url) == openai_oauth.REVOKE:
            assert form["token"] == ["new-refresh"]
            return httpx.Response(200)
        assert str(request.url) == openai_oauth.TOKEN
        assert form["resource"] == [openai_oauth.RESOURCE]
        if form["grant_type"] == ["authorization_code"]:
            assert form["code"] == ["fixture-code"]
            digest = hashlib.sha256(form["code_verifier"][0].encode()).digest()
            assert observed["code_challenge"] == base64.urlsafe_b64encode(digest).decode().rstrip("=")
            return httpx.Response(200, json=TOKEN)
        assert form["refresh_token"] == ["fixture-refresh"]
        return httpx.Response(200, json={**TOKEN, "access_token": "new-access", "refresh_token": "new-refresh"})

    def validate(token, client_id, nonce):
        assert (token, client_id, nonce) == ("fixture-id", "oaiapp_fixture", observed["nonce"])
        return {"sub": "fixture-subject", "email": "test@example.com"}

    client = httpx.Client
    monkeypatch.setattr(openai_oauth, "_browser_authorize", callback)
    monkeypatch.setattr(openai_oauth, "_validate_id_token", validate)
    monkeypatch.setattr(httpx, "Client", lambda **kw: client(transport=httpx.MockTransport(handler), **kw))
    assert auth.login() == "test@example.com"
    assert auth.connection() == "test@example.com"
    with httpx.Client() as session:
        assert auth.access_token(session) == ("oaiapp_fixture", "fixture-access")
        assert auth.access_token(session, rejected=("oaiapp_fixture", "fixture-access")) == ("oaiapp_fixture", "new-access")
    assert auth.logout()
    assert auth.accounts() == [("oaiapp_fixture", "test@example.com", True)]
    with pytest.raises(BackendUnavailable, match="not connected"):
        auth.connection()


def test_responses_uses_oauth_structured_output_and_enforces_plan_limit(fake_project, monkeypatch):
    cfg = load_config(fake_project)
    cfg.settings.llm.backend = "openai_oauth"

    class FakeAuth:
        def connection(self):
            return "test@example.com"

        def access_token(self, client, *, rejected=None):
            return "fixture-account", "fixture-access"

    monkeypatch.setattr(ChatGPTAuth, "for_project", lambda root: FakeAuth())
    assert backend_ready(cfg)[0]
    llm = _llm(cfg)
    assert isinstance(llm, OpenAILLM)
    model = cfg.settings.llm.evaluation_model
    requests = []
    schema = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}

    def handler(request):
        requests.append(request)
        assert str(request.url) == "https://api.openai.com/v1/responses"
        assert request.headers["Authorization"] == "Bearer fixture-access"
        body = json.loads(request.content)
        assert body["instructions"] == "system" and body["input"] == [{"role": "user", "content": "job"}]
        assert body["text"]["format"]["schema"] == schema
        assert body["model"] == model and not body["store"] and body["stream"] and "tools" not in body
        if len(requests) == 2:
            return httpx.Response(429)
        event = {"type": "response.completed", "response": {
            "output": [{"type": "message", "content": [{"type": "output_text", "text": "{}"}]}],
            "usage": {"input_tokens": 7, "input_tokens_details": {"cached_tokens": 3}, "output_tokens": 2}}}
        return httpx.Response(200, text=f"data: {json.dumps(event)}\n\n")

    client = httpx.Client
    monkeypatch.setattr(openai_responses.httpx, "Client",
                        lambda **kw: client(transport=httpx.MockTransport(handler), **kw))
    result = llm.complete_json(system="system", user="job", schema=schema, model=model)
    assert (result.text, result.stop_reason, result.input_tokens, result.cache_read_tokens) == ("{}", "end_turn", 4, 3)
    with pytest.raises(BackendUnavailable, match="usage limit"):
        llm.complete_json(system="system", user="job", schema=schema, model=model)


def test_refusal_and_truncated_stream():
    refusal = {"type": "response.completed", "response": {
        "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "declined"}]}]}}
    assert openai_responses._stream_result(iter([f"data: {json.dumps(refusal)}", ""]), "m").stop_reason == "refusal"
    with pytest.raises(RuntimeError, match="before completion"):
        openai_responses._stream_result(iter(["data: {\"type\":\"response.created\"}", ""]), "m")
