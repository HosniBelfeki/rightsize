"""Routing proxy: dry run, forward mode against a mocked upstream, security limits and model mapping."""

from __future__ import annotations

import json

import httpx
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from rightsize import config as C
from rightsize import data as D
from rightsize import optimizer as O
from rightsize import proxy as P

KEY = "test-upstream-key-not-real"
CODING_PROMPT = "Debug this Python function, it raises a KeyError"


@pytest.fixture
def candidates(raw_frame):
    clean = D.clean(raw_frame)
    by_length = {length: O.build_candidates(clean, clean[C.DATE].max(), length) for length in ("Short", "Medium")}
    return lambda length: by_length.get(length, by_length["Medium"])


def chat(client: TestClient, content: str = CODING_PROMPT, model: str = P.AUTO_MODEL, **extra):
    body = {"model": model, "messages": [{"role": "user", "content": content}], **extra}
    return client.post("/v1/chat/completions", json=body, headers=extra.pop("headers", None) or {})


class Upstream:
    """A fake OpenAI-compatible upstream that records what it receives."""

    def __init__(self, models: list[str], fail: int | None = None, stream: bool = False, timeout: bool = False):
        self.models, self.fail, self.stream, self.timeout = models, fail, stream, timeout
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.headers["authorization"] == f"Bearer {KEY}"
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": m} for m in self.models]})
        if self.timeout:
            raise httpx.ReadTimeout("slow", request=request)
        if self.fail:
            return httpx.Response(self.fail, json={"error": {"message": "upstream broke"}})
        payload = json.loads(request.content)
        if self.stream:
            chunks = b'data: {"choices":[{"delta":{"content":"Hi"}}]}\n\ndata: [DONE]\n\n'
            return httpx.Response(200, content=chunks, headers={"content-type": "text/event-stream"})
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-1",
                "object": "chat.completion",
                "model": payload["model"],
                "choices": [
                    {"index": 0, "message": {"role": "assistant", "content": "Fixed."}, "finish_reason": "stop"}
                ],
            },
        )

    def chat_payloads(self) -> list[dict]:
        return [json.loads(r.content) for r in self.requests if r.url.path.endswith("/chat/completions")]


def forward_client(candidates, upstream: Upstream, **settings) -> TestClient:
    app = P.create_app(
        P.ProxySettings(mode="forward", upstream_key=KEY, **settings),
        candidates_fn=candidates,
        transport=httpx.MockTransport(upstream),
    )
    return TestClient(app)


# ---------------------------------------------------------------------------------------------------------- dry run
def test_dry_run_routes_and_explains(candidates):
    with TestClient(P.create_app(P.ProxySettings(), candidates_fn=candidates)) as client:
        response = chat(client)
    assert response.status_code == 200
    data = response.json()
    meta = data["rightsize"]
    assert meta["task"] == "coding"
    assert data["model"] == meta["model"] == response.headers["x-rightsize-model"]
    assert 0 <= meta["savings_pct"] <= 100
    assert "dry run" in data["choices"][0]["message"]["content"]


def test_dry_run_rejects_other_models_and_unknown_tasks(candidates):
    with TestClient(P.create_app(P.ProxySettings(), candidates_fn=candidates)) as client:
        assert chat(client, model="openai/gpt-5").status_code == 400
        bad = chat(client, model="rightsize/poetry")
        assert bad.status_code == 400 and "error" in bad.json()
        forced = chat(client, "hello", model="rightsize/coding")
        assert forced.json()["rightsize"]["task"] == "coding"


def test_models_health_and_stats(candidates):
    with TestClient(P.create_app(P.ProxySettings(), candidates_fn=candidates)) as client:
        ids = {m["id"] for m in client.get("/v1/models").json()["data"]}
        assert P.AUTO_MODEL in ids and "rightsize/coding" in ids
        assert client.get("/health").json()["status"] == "ok"
        chat(client)
        chat(client, "Write a polite email to reschedule the meeting")
        stats = client.get("/stats").json()
    assert stats["requests"] == stats["routed"] == 2
    assert stats["saved"] >= 0
    assert sum(stats["by_task"].values()) == 2


# --------------------------------------------------------------------------------------------------------- security
def test_access_token_is_required_when_set(candidates):
    app = P.create_app(P.ProxySettings(access_token="s3cret"), candidates_fn=candidates)
    with TestClient(app) as client:
        denied = chat(client)
        assert denied.status_code == 401 and denied.json()["error"]["type"] == "authentication_error"
        assert client.get("/stats").status_code == 401
        allowed = chat(client, headers={"Authorization": "Bearer s3cret"})
        assert allowed.status_code == 200


def test_invalid_requests(candidates):
    with TestClient(P.create_app(P.ProxySettings(), candidates_fn=candidates)) as client:
        assert client.post("/v1/chat/completions", content=b"{not json").status_code == 400
        assert client.post("/v1/chat/completions", json={"model": P.AUTO_MODEL, "messages": []}).status_code == 400
    small = P.ProxySettings(max_body_mb=0.001)
    with TestClient(P.create_app(small, candidates_fn=candidates)) as client:
        huge = {"model": P.AUTO_MODEL, "messages": [{"role": "user", "content": "x" * 2_000}]}
        assert client.post("/v1/chat/completions", json=huge).status_code == 413
    assert P.ProxySettings().max_body_bytes == 8_000_000
    assert P.ProxySettings.from_env({"RIGHTSIZE_MAX_BODY_MB": "2"}).max_body_bytes == 2_000_000


def test_settings_from_env():
    assert P.ProxySettings.from_env({}).mode == "dry-run"
    forward = P.ProxySettings.from_env({"AI_GATEWAY_API_KEY": KEY})
    assert forward.mode == "forward" and KEY not in repr(forward)
    with pytest.raises(ValueError):
        P.ProxySettings(mode="forward")
    with pytest.raises(ValueError):
        P.ProxySettings(planning_mode="optimistic")


# ------------------------------------------------------------------------------------------------------ forward mode
FIXTURE_UPSTREAM = ["openai/big", "google/mid", "meta/small", "meta/fast", "anthropic/slow-thinker"]


def test_forward_sends_the_chosen_model_upstream(candidates):
    upstream = Upstream(FIXTURE_UPSTREAM)
    with forward_client(candidates, upstream) as client:
        response = chat(client)
    assert response.status_code == 200
    data = response.json()
    sent = upstream.chat_payloads()[0]
    assert sent["model"] == data["rightsize"]["upstream_model"] == data["model"]
    assert sent["messages"][0]["content"] == CODING_PROMPT
    assert data["choices"][0]["message"]["content"] == "Fixed."
    assert KEY not in response.text


def test_forward_only_routes_to_models_the_upstream_serves(candidates):
    upstream = Upstream(["meta/small", "openai/big"])
    with forward_client(candidates, upstream) as client:
        response = chat(client, "Write a polite email to reschedule the meeting")
    assert response.json()["rightsize"]["model"] in {"Small", "Big (high)", "Big (low)"}


def test_forward_sets_reasoning_effort_for_effort_variants(candidates):
    upstream = Upstream(["openai/big"])
    with forward_client(candidates, upstream, max_ttft=None) as client:
        chat(client, model="rightsize/general")
    sent = upstream.chat_payloads()[0]
    assert sent["model"] == "openai/big"
    assert sent["reasoning_effort"] in {"high", "low"}


def test_forward_passes_explicit_models_through(candidates):
    upstream = Upstream(FIXTURE_UPSTREAM)
    with forward_client(candidates, upstream) as client:
        response = chat(client, model="openai/big")
    assert response.status_code == 200
    assert upstream.chat_payloads()[0]["model"] == "openai/big"
    assert "rightsize" not in response.json()


def test_forward_streams(candidates):
    upstream = Upstream(FIXTURE_UPSTREAM, stream=True)
    with forward_client(candidates, upstream) as client:
        response = chat(client, stream=True)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert b"[DONE]" in response.content
    assert "x-rightsize-model" in response.headers


def test_forward_upstream_errors(candidates):
    with forward_client(candidates, Upstream(FIXTURE_UPSTREAM, fail=500)) as client:
        assert chat(client).status_code == 500
    with forward_client(candidates, Upstream(FIXTURE_UPSTREAM, timeout=True)) as client:
        timed_out = chat(client)
    assert timed_out.status_code == 504 and timed_out.json()["error"]["type"] == "upstream_error"
    with forward_client(candidates, Upstream([])) as client:
        assert chat(client).status_code == 502  # no dataset model is served upstream


# ---------------------------------------------------------------------------------------------------- model mapping
def test_map_to_upstream_matches_real_names():
    cand = pd.DataFrame(
        {
            C.MODEL: ["GPT-5 mini (medium)", "Claude 4.5 Sonnet", "Gemini 2.5 Pro (AI Studio)", "Llama 3 8B"],
            C.API_ID: ["gpt-5-mini-2025-08-07", "claude-sonnet-4-5-20250929", "gemini-2.5-pro", "llama3-8b-instruct"],
            C.COMPANY: ["OpenAI", "Anthropic", "Google", "Meta"],
            "base_model": ["GPT-5 mini", "Claude 4.5 Sonnet", "Gemini 2.5 Pro (AI Studio)", "Llama 3 8B"],
        }
    )
    ids = ["openai/gpt-5-mini", "anthropic/claude-sonnet-4.5", "google/gemini-2.5-pro", "openai/gpt-5"]
    mapping = P.map_to_upstream(cand, ids)
    assert mapping == {
        "GPT-5 mini (medium)": "openai/gpt-5-mini",
        "Claude 4.5 Sonnet": "anthropic/claude-sonnet-4.5",
        "Gemini 2.5 Pro (AI Studio)": "google/gemini-2.5-pro",
    }


@pytest.mark.parametrize("tokens, length", [(200, "Short"), (900, "Medium"), (1500, "Long"), (4000, "Extra Long")])
def test_length_from_max_tokens(tokens, length):
    assert P._length_from_request({"max_tokens": tokens}, "Medium") == length
    assert P._length_from_request({}, "Short") == "Short"


def test_small_token_limits_avoid_thinking_models(candidates):
    with TestClient(P.create_app(P.ProxySettings(max_ttft=None), candidates_fn=candidates)) as client:
        free = chat(client, model="rightsize/coding").json()["rightsize"]["model"]
        capped = chat(client, model="rightsize/coding", max_tokens=200).json()["rightsize"]["model"]
    cand = candidates("Medium").set_index(C.MODEL)
    thinking = P.thinking_models(cand.reset_index()).to_numpy()
    thinking_names = set(cand.index[thinking])
    assert capped not in thinking_names
    assert free is not None


class RegionBlockedUpstream(Upstream):
    """Refuses the first model it is asked for (like a model blocked in the caller's region), every time."""

    def __init__(self, models: list[str]):
        super().__init__(models)
        self.blocked: str | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/chat/completions"):
            model = json.loads(request.content)["model"]
            self.blocked = self.blocked or model
            if model == self.blocked:
                self.requests.append(request)
                return httpx.Response(400, json={"error": {"message": "Access to this model is not allowed here"}})
        return super().__call__(request)


def test_forward_falls_back_and_cools_down_refused_models(candidates):
    upstream = RegionBlockedUpstream(FIXTURE_UPSTREAM)
    with forward_client(candidates, upstream, max_ttft=None) as client:
        first = chat(client, "Write a polite email to reschedule the meeting")
        second = chat(client, "Write a polite email to reschedule the meeting")
    assert first.status_code == second.status_code == 200
    meta = first.json()["rightsize"]
    assert meta["upstream_model"] != upstream.blocked
    assert len(meta["fallbacks"]) == 1
    sent = [p["model"] for p in upstream.chat_payloads()]
    # First request: blocked model, then the fallback. Second request: the blocked model is skipped directly.
    assert sent.count(upstream.blocked) == 1
    assert second.json()["rightsize"]["fallbacks"] == []


def test_bad_requests_do_not_cool_down_models(candidates):
    upstream = Upstream(FIXTURE_UPSTREAM, fail=400)
    with forward_client(candidates, upstream, max_ttft=None) as client:
        assert chat(client).status_code == 400
        engine = client.app.state.engine
        assert engine.cooling() == set()  # every model failed, so the request itself was the problem


# ------------------------------------------------------------------------------------------------- cost awareness
class PricedUpstream(Upstream):
    """Upstream with a priced catalogue and a reported cost in every response."""

    PRICES = {
        "openai/big": ("0.00002", "0.00008"),  # expensive
        "anthropic/slow-thinker": ("0.0000001", "0.0000004"),  # cheap
        "google/mid": ("0.000001", "0.000004"),
        "meta/small": ("0.0000001", "0.0000001"),
        "meta/fast": ("0.0000001", "0.0000001"),
    }

    def __init__(self, cost: float = 0.01, stream: bool = False):
        super().__init__(list(self.PRICES), stream=stream)
        self.cost = cost

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            data = [{"id": m, "pricing": {"input": i, "output": o}} for m, (i, o) in self.PRICES.items()]
            return httpx.Response(200, json={"data": data})
        response = super().__call__(request)
        if self.stream:
            usage = json.dumps({"choices": [], "usage": {"total_tokens": 10, "cost": self.cost}})
            body = response.content.replace(b"data: [DONE]", f"data: {usage}\n\ndata: [DONE]".encode())
            return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})
        data = response.json()
        data["usage"] = {"total_tokens": 10, "cost": self.cost}
        return httpx.Response(200, json=data)


def test_parse_prices_and_estimate_tokens():
    models = [
        {"id": "a/x", "pricing": {"input": "0.000001", "output": "0.000002"}},
        {"id": "a/y", "pricing": {"input": "free"}},
        {"id": "a/z"},
    ]
    assert P.parse_prices(models) == {"a/x": (0.000001, 0.000002)}
    tokens_in, tokens_out = P.estimate_tokens({"messages": [{"role": "user", "content": "x" * 400}]}, "Short")
    assert 100 <= tokens_in <= 120 and tokens_out == 300


def test_objective_changes_the_choice(candidates):
    picks = {}
    for objective in ("carbon", "cost", "balanced"):
        with forward_client(candidates, PricedUpstream(), max_ttft=None, objective=objective) as client:
            meta = chat(client, model="rightsize/coding").json()["rightsize"]
        picks[objective] = meta
    # Coding floor 90% of 88 points: Slow thinker (88, 8 Wh, cheap), Big high (85, 20 Wh) and Big low (80, 5 Wh, expensive).
    assert picks["carbon"]["model"] == "Big (low)" and picks["carbon"]["objective"] == "carbon"
    assert picks["cost"]["model"] == "Slow thinker"
    assert picks["cost"]["est_cost_usd"] < picks["carbon"]["est_cost_usd"]
    assert picks["balanced"]["objective"] == "balanced"
    assert picks["balanced"]["model"] in {"Slow thinker", "Big (low)"}


def test_reported_cost_and_budget_cap(candidates):
    with forward_client(candidates, PricedUpstream(cost=0.5), budget_usd=0.4) as client:
        assert chat(client).status_code == 200
        stats = client.get("/stats").json()
        assert stats["cost_usd"] == 0.5 and stats["budget_usd"] == 0.4
        capped = chat(client)
    assert capped.status_code == 402
    assert capped.json()["error"]["code"] == "budget_exceeded"


def test_streaming_cost_is_recorded(candidates):
    with forward_client(candidates, PricedUpstream(cost=0.25, stream=True)) as client:
        response = chat(client, stream=True)
        assert b"[DONE]" in response.content
        assert client.get("/stats").json()["cost_usd"] == 0.25


def test_dry_run_falls_back_to_carbon(candidates):
    with TestClient(P.create_app(P.ProxySettings(objective="cost"), candidates_fn=candidates)) as client:
        meta = chat(client).json()["rightsize"]
    assert meta["objective"] == "carbon" and meta["est_cost_usd"] is None


def test_quality_floor_override(candidates):
    with TestClient(P.create_app(P.ProxySettings(quality_floor=0.5), candidates_fn=candidates)) as client:
        meta = chat(client, "Prove this sorting function is correct, step by step", model="rightsize/coding").json()[
            "rightsize"
        ]
    assert meta["difficulty"] == "hard" and meta["quality_floor_pct"] == 50
    with pytest.raises(ValueError):
        P.ProxySettings(quality_floor=1.5)


def agent_turn(client: TestClient, step: str, model: str = "rightsize/coding"):
    """One step of an agent conversation: same system prompt and first request, a different latest message."""
    messages = [
        {"role": "system", "content": "You are a coding agent."},
        {"role": "user", "content": CODING_PROMPT},
        {"role": "assistant", "content": "Looking at the code."},
        {"role": "user", "content": step},
    ]
    return client.post("/v1/chat/completions", json={"model": model, "messages": messages})


def test_session_affinity_keeps_the_model_while_it_qualifies(candidates):
    upstream = PricedUpstream()
    with forward_client(candidates, upstream, max_ttft=None, objective="carbon") as client:
        first = agent_turn(client, "Read utils.py").json()["rightsize"]
        second = agent_turn(client, "Now fix the bug").json()["rightsize"]
        other = chat(client, "Write a polite email to reschedule the meeting").json()["rightsize"]
        # A model that stops qualifying (here: refused upstream and cooling down) ends the affinity.
        client.app.state.engine.cool_down(first["model"])
        third = agent_turn(client, "Run the tests").json()["rightsize"]
    assert first["session_affinity"] is False
    assert second["session_affinity"] is True and second["model"] == first["model"]
    assert other["session_affinity"] is False
    assert third["model"] != first["model"]


def test_session_key_ignores_later_turns():
    base = [{"role": "system", "content": "s"}, {"role": "user", "content": "task"}]
    later = base + [{"role": "assistant", "content": "ok"}, {"role": "user", "content": "next"}]
    assert P.session_key(base) == P.session_key(later)
    assert P.session_key([{"role": "user", "content": "another task"}]) != P.session_key(base)
    assert P.session_key([{"role": "system", "content": "s"}]) is None


# ------------------------------------------------------------------------------------------- Anthropic format (agents)
TOOLS = [{"name": "read_file", "description": "Read a file", "input_schema": {"type": "object", "properties": {}}}]
CLAUDE_CODE_UA = "claude-cli/2.1.200 (external, cli)"


class AnthropicUpstream(Upstream):
    """A fake gateway serving the Anthropic Messages format (like Vercel AI Gateway's /v1/messages)."""

    def __init__(self, models: list[str], stream: bool = False, retired: set[str] | None = None, cost: str = "0.002"):
        super().__init__(models, stream=stream)
        self.retired, self.cost = retired or set(), cost

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if not request.url.path.endswith("/messages"):
            return super().__call__(request)
        self.requests.append(request)
        payload = json.loads(request.content)
        if payload["model"] in self.retired:
            return httpx.Response(410, json={"type": "error", "error": {"type": "not_found_error", "message": "gone"}})
        gateway = {"gateway": {"cost": self.cost}}
        if self.stream:
            events = [
                ("message_start", {"type": "message_start", "message": {"usage": {"input_tokens": 120}}}),
                ("content_block_start", {"type": "content_block_start", "index": 0}),
                (
                    "message_delta",
                    {
                        "type": "message_delta",
                        "usage": {"input_tokens": 120, "output_tokens": 7},
                        "provider_metadata": gateway,
                    },
                ),
                ("message_stop", {"type": "message_stop"}),
            ]
            body = "".join(f"event: {name}\ndata: {json.dumps(data)}\n\n" for name, data in events).encode()
            return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})
        return httpx.Response(
            200,
            json={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": payload["model"],
                "content": [{"type": "tool_use", "id": "t1", "name": "read_file", "input": {}}],
                "stop_reason": "tool_use",
                "usage": {"input_tokens": 120, "output_tokens": 9},
                "provider_metadata": gateway,
            },
        )

    def message_payloads(self) -> list[dict]:
        return [json.loads(r.content) for r in self.requests if r.url.path.endswith("/messages")]


def message(client: TestClient, content=CODING_PROMPT, model: str = P.AUTO_MODEL, headers: dict | None = None, **extra):
    body = {"model": model, "max_tokens": 32000, "messages": [{"role": "user", "content": content}], **extra}
    return client.post("/v1/messages", json=body, headers={"user-agent": CLAUDE_CODE_UA, **(headers or {})})


def anthropic_client(candidates, upstream: Upstream, sink: list | None = None, **settings) -> TestClient:
    app = P.create_app(
        P.ProxySettings(mode="forward", upstream_key=KEY, **settings),
        candidates_fn=candidates,
        transport=httpx.MockTransport(upstream),
        usage_sink=None if sink is None else sink.append,
    )
    return TestClient(app)


def test_messages_route_and_forward_tool_use(candidates):
    upstream = AnthropicUpstream(FIXTURE_UPSTREAM)
    events: list[dict] = []
    with anthropic_client(candidates, upstream, events, max_ttft=None) as client:
        response = message(client, tools=TOOLS, headers={"anthropic-beta": "context-1m"})
    assert response.status_code == 200
    data = response.json()
    assert data["content"][0]["type"] == "tool_use"
    sent = upstream.message_payloads()[0]
    request = [r for r in upstream.requests if r.url.path.endswith("/messages")][0]
    assert sent["model"] == data["rightsize"]["upstream_model"]
    assert sent["tools"] == TOOLS and "reasoning_effort" not in sent
    assert request.headers["anthropic-version"] == P.ANTHROPIC_VERSION
    assert request.headers["anthropic-beta"] == "context-1m"
    assert set(data["rightsize"]["footprint"]) == {"carbon", "energy", "water"}
    assert KEY not in response.text
    (event,) = events
    assert event["api"] == "anthropic" and event["client"] == "claude-code"
    assert event["cost_usd"] == 0.002 and (event["input_tokens"], event["output_tokens"]) == (120, 9)
    assert event["model"] == data["rightsize"]["model"] and event["status"] == 200


def test_messages_stream_records_cost_and_tokens(candidates):
    events: list[dict] = []
    with anthropic_client(candidates, AnthropicUpstream(FIXTURE_UPSTREAM, stream=True), events) as client:
        response = message(client, stream=True)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        assert b"message_stop" in response.content
        assert client.get("/stats").json()["cost_usd"] == 0.002
    (event,) = events
    assert event["stream"] is True and (event["input_tokens"], event["output_tokens"]) == (120, 7)


def test_messages_fall_back_when_a_model_is_retired(candidates):
    first = AnthropicUpstream(FIXTURE_UPSTREAM)
    with anthropic_client(candidates, first, max_ttft=None) as client:
        chosen = message(client).json()["rightsize"]["upstream_model"]
    upstream = AnthropicUpstream(FIXTURE_UPSTREAM, retired={chosen})
    with anthropic_client(candidates, upstream, max_ttft=None) as client:
        response = message(client)
        assert response.status_code == 200
        meta = response.json()["rightsize"]
        assert meta["upstream_model"] != chosen and len(meta["fallbacks"]) == 1
        assert meta["fallbacks"][0] in client.app.state.engine.cooling()


def test_messages_auth_and_errors_use_the_anthropic_format(candidates):
    app = P.create_app(P.ProxySettings(access_token="s3cret"), candidates_fn=candidates)
    with TestClient(app) as client:
        denied = message(client)
        assert denied.status_code == 401
        assert denied.json() == {
            "type": "error",
            "error": {"type": "authentication_error", "message": "Invalid or missing proxy token."},
        }
        assert message(client, headers={"x-api-key": "s3cret"}).status_code == 200
        assert message(client, headers={"Authorization": "Bearer s3cret"}).status_code == 200
        bad = client.post("/v1/messages", json={"model": P.AUTO_MODEL, "messages": []}, headers={"x-api-key": "s3cret"})
        assert bad.status_code == 400 and bad.json()["error"]["type"] == "invalid_request_error"
        # OpenAI clients keep the OpenAI error format.
        assert chat(client).json()["error"]["type"] == "authentication_error"


def test_messages_dry_run_and_count_tokens(candidates):
    with TestClient(P.create_app(P.ProxySettings(), candidates_fn=candidates)) as client:
        reply = message(client).json()
        assert reply["type"] == "message" and "dry run" in reply["content"][0]["text"]
        streamed = message(client, stream=True)
        assert b"event: message_start" in streamed.content and b"event: message_stop" in streamed.content
        openai_stream = chat(client, stream=True)
        assert openai_stream.headers["content-type"].startswith("text/event-stream")
        assert b"[DONE]" in openai_stream.content
        body = {"model": P.AUTO_MODEL, "system": "s" * 400, "messages": [{"role": "user", "content": "x" * 400}]}
        counted = client.post("/v1/messages/count_tokens", json=body).json()
    assert 200 <= counted["input_tokens"] <= 230


def test_models_list_reads_in_both_formats(candidates):
    with TestClient(P.create_app(P.ProxySettings(), candidates_fn=candidates)) as client:
        listing = client.get("/v1/models").json()
    first = listing["data"][0]
    assert first["id"] == P.AUTO_MODEL and first["object"] == "model" and first["type"] == "model"
    assert first["display_name"] and listing["has_more"] is False


def test_routing_text_skips_tool_results_and_reminders():
    anthropic = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "<system-reminder>Project context, ignore</system-reminder>"},
                {"type": "text", "text": CODING_PROMPT},
            ],
        },
        {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "read_file", "input": {}}]},
        {
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": "t1", "content": "def f(): ..."},
                {"type": "text", "text": "<system-reminder>todo list is empty</system-reminder>"},
            ],
        },
    ]
    assert P._prompt_text(anthropic) == CODING_PROMPT
    openai = [
        {"role": "user", "content": CODING_PROMPT},
        {"role": "assistant", "content": None, "tool_calls": [{"id": "t1"}]},
        {"role": "tool", "tool_call_id": "t1", "content": "write a poem"},
    ]
    assert P._prompt_text(openai) == CODING_PROMPT
    # Anthropic conversations keep their identity through the top-level system prompt.
    assert P.session_key(anthropic, "You are Claude Code") != P.session_key(anthropic, "Another agent")


def test_stale_answer_length_uses_the_nearest_current_snapshot(candidates):
    current = candidates("Medium")
    stale = current.assign(**{C.DATE: current[C.DATE] - pd.Timedelta(days=120)})
    frames = {"Short": current, "Medium": current, "Long": current, "Extra Long": stale}
    engine = P.RoutingEngine(P.ProxySettings(max_ttft=None), lambda length: frames[length])
    body = {"max_tokens": 32000, "messages": [{"role": "user", "content": CODING_PROMPT}]}
    decision = engine.decide(CODING_PROMPT, body)
    assert decision.requested_length == "Extra Long" and decision.length == "Long"
    assert decision.metadata("carbon")["requested_length"] == "Extra Long"
    # Current data is used as is, and a length without rows does not break routing.
    assert engine.data_length("Medium") == "Medium"
    empty = P.RoutingEngine(P.ProxySettings(), lambda length: pd.DataFrame() if length == "Extra Long" else current)
    assert empty.data_length("Extra Long") == "Long"


@pytest.mark.parametrize(
    "agent, name",
    [
        (CLAUDE_CODE_UA, "claude-code"),
        ("opencode/1.17.8 ai-sdk/provider-utils", "opencode"),
        ("OpenAI/Python 1.99.0", "openai-sdk"),
        ("Anthropic/JS 0.60.0", "anthropic-sdk"),
        ("curl/8.0", "curl"),
        ("SomethingElse/1.0", "other"),
        (None, "unknown"),
    ],
)
def test_client_name(agent, name):
    assert P.client_name(agent) == name


def test_reported_cost_and_tokens_in_both_formats():
    assert P.reported_cost({"usage": {"cost": 0.01}}) == 0.01
    assert P.reported_cost({"provider_metadata": {"gateway": {"cost": "0.00000795"}}}) == pytest.approx(7.95e-6)
    assert P.reported_cost({"usage": {"total_tokens": 3}}) is None and P.reported_cost("x") is None
    assert P.reported_tokens({"usage": {"prompt_tokens": 5, "completion_tokens": 2}}) == (5, 2)
    assert P.reported_tokens({"message": {"usage": {"input_tokens": 9, "output_tokens": 1}}}) == (9, 1)
