"""RightSize Cloud: tenant isolation, Upstream selection, budgets, privacy, demo Organization, sign-up limits, purge."""

from __future__ import annotations

import json
import time
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from rightsize import config as C
from rightsize import data as D
from rightsize import optimizer as O
from rightsize import proxy as P
from rightsize.cloud.app import create_cloud_app
from rightsize.cloud.db import Database, iso, now
from rightsize.cloud.tenancy import CloudConfig

HOUSE = "house-key-not-real"
OWN = "own-key-not-real"
SECRET_PROMPT = "Debug my zebra-unicorn-4711 Python function, it raises a KeyError"
MODELS = ["openai/big", "google/mid", "meta/small", "meta/fast", "anthropic/slow-thinker"]


@pytest.fixture
def candidates(raw_frame):
    clean = D.clean(raw_frame)
    by_length = {length: O.build_candidates(clean, clean[C.DATE].max(), length) for length in ("Short", "Medium")}
    return lambda length: by_length.get(length, by_length["Medium"])


class Upstream:
    """Fake OpenAI-compatible Upstream that reports a cost and records which key each request used."""

    def __init__(self, cost: float = 0.01):
        self.cost = cost
        self.keys: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            data = [{"id": m, "pricing": {"input": "0.000001", "output": "0.000002"}} for m in MODELS]
            return httpx.Response(200, json={"data": data})
        self.keys.append(request.headers["authorization"].removeprefix("Bearer "))
        payload = json.loads(request.content)
        usage = {"prompt_tokens": 12, "completion_tokens": 34, "total_tokens": 46, "cost": self.cost}
        if payload.get("stream"):
            body = (
                'data: {"choices":[{"delta":{"content":"Fixed."}}]}\n\n'
                f"data: {json.dumps({'choices': [], 'usage': usage})}\n\ndata: [DONE]\n\n"
            )
            return httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})
        message = {"role": "assistant", "content": "Fixed: the answer text."}
        return httpx.Response(
            200,
            json={
                "id": "c1",
                "object": "chat.completion",
                "model": payload["model"],
                "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
                "usage": usage,
            },
        )


@pytest.fixture
def make_app(tmp_path, candidates):
    def build(upstream: Upstream | None = None, seed: bool = False, **config):
        settings = {"database": str(tmp_path / "cloud.db"), "secret_key": "test-secret", "house_key": HOUSE, **config}
        return create_cloud_app(
            CloudConfig(**settings),
            candidates_fn=candidates,
            transport=httpx.MockTransport(upstream or Upstream()),
            seed=seed,
            console_dist=tmp_path / "dist",
            demo_ticker=False,
        )

    return build


_ip = iter(range(1, 10_000))


def signup(client: TestClient, email: str) -> dict:
    """Sign up from a fresh IP; the session cookie stays in the client."""
    response = client.post(
        "/api/signup",
        json={"email": email, "password": "correct horse"},
        headers={"x-forwarded-for": f"10.0.0.{next(_ip)}"},
    )
    assert response.status_code == 200, response.text
    me = response.json()
    me["cookie"] = client.cookies.get("rs_session")
    return me


def use(client: TestClient, me: dict) -> None:
    """Switch the client to another user's session. Clear first: setting the cookie again would add a second
    rs_session next to the one the server set, and the client would keep sending the old one."""
    client.cookies.clear()
    client.cookies.set("rs_session", me["cookie"])


def new_token(client: TestClient, project_id: int) -> str:
    response = client.post(f"/api/projects/{project_id}/tokens", json={"name": "ci"})
    assert response.status_code == 201, response.text
    assert response.json()["token"].startswith("rs_") and len(response.json()["token"]) == 35
    return response.json()["token"]


def chat(client: TestClient, token: str | None, content: str = SECRET_PROMPT, **extra) -> httpx.Response:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    body = {"model": P.AUTO_MODEL, "messages": [{"role": "user", "content": content}], **extra}
    return client.post("/v1/chat/completions", json=body, headers=headers)


def decisions(client: TestClient, project_id: int) -> list[dict]:
    response = client.get(f"/api/projects/{project_id}/decisions")
    assert response.status_code == 200, response.text
    return response.json()["items"]


# ------------------------------------------------------------------------------------------------------ isolation
def test_tenant_isolation(make_app):
    with TestClient(make_app()) as client:
        a, b = signup(client, "a@example.com"), signup(client, "b@example.com")
        pa, pb = a["projects"][0]["id"], b["projects"][0]["id"]
        use(client, b)
        token_b = new_token(client, pb)
        b_token_id = client.get(f"/api/projects/{pb}/tokens").json()[0]["id"]
        use(client, a)
        token_a = new_token(client, pa)

        # A's session cannot see or change B's Project or token.
        for method, path in [
            ("GET", f"/api/projects/{pb}/overview"),
            ("GET", f"/api/projects/{pb}/decisions"),
            ("GET", f"/api/projects/{pb}/tokens"),
            ("POST", f"/api/projects/{pb}/tokens"),
            ("PATCH", f"/api/projects/{pb}"),
            ("POST", f"/api/projects/{pb}/playground"),
            ("DELETE", f"/api/tokens/{b_token_id}"),
        ]:
            response = client.request(method, path, json={"name": "x", "prompt": "hi"})
            assert response.status_code == 404, (method, path)
            assert response.json()["error"]["code"] == "not_found"

        # A's token only writes into A's Project.
        assert chat(client, token_a).status_code == 200
        assert len(decisions(client, pa)) == 1
        use(client, b)
        assert decisions(client, pb) == []
        assert chat(client, token_b).status_code == 200
        assert client.get("/stats", headers={"Authorization": f"Bearer {token_a}"}).json()["requests"] == 1

        # Missing, unknown and revoked tokens are refused.
        assert chat(client, None).status_code == 401
        assert chat(client, "rs_not-a-real-token").status_code == 401
        assert client.delete(f"/api/tokens/{b_token_id}").status_code == 204
        assert chat(client, token_b).status_code == 401
        assert client.get(f"/api/projects/{pb}/tokens").json()[0]["revoked"] is True
        client.cookies.clear()
        assert client.get("/api/me").status_code == 401


# ------------------------------------------------------------------------------------------------------ upstream
def test_own_key_is_used_and_not_charged_to_the_house(make_app):
    upstream = Upstream(cost=0.2)
    with TestClient(make_app(upstream)) as client:
        me = signup(client, "own@example.com")
        put = client.put("/api/upstream", json={"url": "https://example.test/v1", "key": OWN})
        assert put.json() == {"configured": True, "url": "https://example.test/v1", "key_hint": "…real"}
        token = new_token(client, me["projects"][0]["id"])
        response = chat(client, token)
        assert response.status_code == 200 and response.json()["choices"][0]["message"]["content"].startswith("Fixed")
        assert upstream.keys == [OWN]
        row = decisions(client, me["projects"][0]["id"])[0]
        assert row["via_house_key"] is False and row["outcome"] == "answered" and row["cost_usd"] == 0.2
        assert (row["tokens_in"], row["tokens_out"]) == (12, 34)
        assert client.get("/api/me").json()["house"]["trial_spent_usd"] == 0
        test = client.post("/api/upstream/test").json()
        assert test["ok"] is True and test["models_served"] > 0
        assert client.delete("/api/upstream").status_code == 204
        assert client.get("/api/me").json()["org"]["upstream"]["configured"] is False


def test_house_key_until_trial_credit_is_used(make_app):
    upstream = Upstream(cost=0.3)
    with TestClient(make_app(upstream, trial_credit_usd=0.5)) as client:
        me = signup(client, "trial@example.com")
        project = me["projects"][0]["id"]
        assert me["house"]["available"] is True
        token = new_token(client, project)
        assert chat(client, token).json()["choices"][0]["message"]["content"].startswith("Fixed")
        assert chat(client, token, stream=True).status_code == 200  # streaming is charged too
        assert upstream.keys == [HOUSE, HOUSE]
        house = client.get("/api/me").json()["house"]
        assert house["trial_spent_usd"] == pytest.approx(0.6) and house["available"] is False
        # Trial credit used up: a dry run that says why, never an error, and the Upstream is not called.
        response = chat(client, token)
        assert response.status_code == 200
        assert "Trial credit used up" in response.json()["choices"][0]["message"]["content"]
        assert len(upstream.keys) == 2
        rows = decisions(client, project)
        assert [r["outcome"] for r in rows] == ["dry_run", "answered", "answered"]
        assert [r["via_house_key"] for r in rows] == [False, True, True]


def test_house_pool_cap_applies_across_organizations(make_app):
    upstream = Upstream(cost=0.6)
    with TestClient(make_app(upstream, trial_credit_usd=1.0, house_cap_usd=0.5)) as client:
        first = signup(client, "first@example.com")
        assert chat(client, new_token(client, first["projects"][0]["id"])).status_code == 200
        second = signup(client, "second@example.com")
        assert second["house"]["available"] is False and second["house"]["pool_spent_usd"] == pytest.approx(0.6)
        reply = chat(client, new_token(client, second["projects"][0]["id"])).json()
        assert "House key" in reply["choices"][0]["message"]["content"]
        assert upstream.keys == [HOUSE]


def test_dry_run_without_house_key(make_app):
    upstream = Upstream()
    with TestClient(make_app(upstream, house_key=None)) as client:
        me = signup(client, "nokey@example.com")
        reply = chat(client, new_token(client, me["projects"][0]["id"]))
        assert reply.status_code == 200 and "rightsize" in reply.json()
        assert "Upstream key" in reply.json()["choices"][0]["message"]["content"]
        assert upstream.keys == []


def test_anthropic_clients_use_x_api_key(make_app):
    """Claude Code sends the Access token as x-api-key to /v1/messages; the dry-run reply explains why."""
    with TestClient(make_app(Upstream(), house_key=None)) as client:
        me = signup(client, "claude@example.com")
        project = me["projects"][0]["id"]
        token = new_token(client, project)
        body = {"model": P.AUTO_MODEL, "max_tokens": 2048, "messages": [{"role": "user", "content": SECRET_PROMPT}]}
        assert client.post("/v1/messages", json=body).status_code == 401
        reply = client.post("/v1/messages", json=body, headers={"x-api-key": token})
        assert reply.status_code == 200, reply.text
        assert reply.json()["type"] == "message"
        assert "Upstream key" in reply.json()["content"][0]["text"]
        assert [d["outcome"] for d in decisions(client, project)] == ["dry_run"]


def test_monthly_budget_returns_402(make_app):
    with TestClient(make_app(Upstream(cost=0.5))) as client:
        me = signup(client, "budget@example.com")
        project = me["projects"][0]["id"]
        client.put("/api/upstream", json={"url": "https://example.test/v1", "key": OWN})
        patched = client.patch(f"/api/projects/{project}", json={"monthly_budget_usd": 0.4, "objective": "carbon"})
        assert patched.status_code == 200 and patched.json()["monthly_budget_usd"] == 0.4
        token = new_token(client, project)
        assert chat(client, token).status_code == 200
        capped = chat(client, token)
        assert capped.status_code == 402 and capped.json()["error"]["code"] == "budget_exceeded"
        overview = client.get(f"/api/projects/{project}/overview").json()
        assert overview["budget"] == {"monthly_budget_usd": 0.4, "month_spent_usd": 0.5, "pct": 1.25}
        assert overview["totals"]["requests"] == 1 and len(overview["by_day"]) == 30
        assert client.post(f"/api/projects/{project}/playground", json={"prompt": "hi"}).status_code == 402


def test_project_settings_are_validated_and_applied(make_app):
    with TestClient(make_app(house_key=None)) as client:
        me = signup(client, "settings@example.com")
        project = me["projects"][0]["id"]
        assert client.patch(f"/api/projects/{project}", json={"objective": "speed"}).status_code == 400
        assert (
            client.patch(f"/api/projects/{project}", json={"floor_mode": "fixed", "floor_value": 50}).status_code == 200
        )
        reply = client.post(f"/api/projects/{project}/playground", json={"prompt": SECRET_PROMPT}).json()
        assert reply["dry_run"] is True and "quality floor 50%" in reply["answer"]
        assert reply["decision"]["outcome"] == "dry_run" and reply["reason"]
        created = client.post("/api/projects", json={"name": "Second"})
        assert created.status_code == 201 and created.json()["month_spent_usd"] == 0


# ------------------------------------------------------------------------------------------------------- privacy
def test_decisions_store_no_prompt_or_answer_text(make_app, tmp_path):
    with TestClient(make_app()) as client:
        me = signup(client, "privacy@example.com")
        project = me["projects"][0]["id"]
        token = new_token(client, project)
        assert chat(client, token).status_code == 200
        assert client.post(f"/api/projects/{project}/playground", json={"prompt": SECRET_PROMPT}).status_code == 200
        assert len(decisions(client, project)) == 2
        dump = "\n".join(client.app.state.db.conn.iterdump())
    raw = b"".join(path.read_bytes() for path in Path(tmp_path).glob("cloud.db*"))
    for text in ("zebra-unicorn-4711", "the answer text", "10.0.0.", OWN):
        assert text not in dump
        assert text.encode() not in raw


# ---------------------------------------------------------------------------------------------------------- demo
def test_demo_organization_is_read_only(make_app):
    with TestClient(make_app(seed=True)) as client:
        me = client.post("/api/demo").json()
        assert me["org"]["is_demo"] is True
        assert [p["name"] for p in me["projects"]] == ["Support bot", "Coding agent"]
        project = me["projects"][0]["id"]
        overview = client.get(f"/api/projects/{project}/overview").json()
        assert overview["totals"]["requests"] > 300 and overview["totals"]["avoided"] > 0
        assert decisions(client, project)[0]["grade"] in {"A", "B", "C", "D", "E", None}
        for method, path, body in [
            ("POST", "/api/projects", {"name": "x"}),
            ("PATCH", f"/api/projects/{project}", {"name": "x"}),
            ("POST", f"/api/projects/{project}/tokens", {"name": "x"}),
            ("PUT", "/api/upstream", {"url": "https://example.test/v1", "key": OWN}),
            ("DELETE", "/api/upstream", None),
        ]:
            response = client.request(method, path, json=body)
            assert response.status_code == 403, (method, path)
            assert response.json()["error"]["code"] == "demo_read_only"
        played = client.post(f"/api/projects/{project}/playground", json={"prompt": "Write a haiku about rain"})
        assert played.status_code == 200 and played.json()["dry_run"] is True


# ------------------------------------------------------------------------------------------------------ accounts
def test_signup_limit_ignores_forged_forwarded_for(make_app):
    """A client cannot dodge the limit by prepending fake addresses: the reverse proxy appends the real one last."""
    with TestClient(make_app()) as client:
        for i in range(3):
            forged = {"x-forwarded-for": f"203.0.113.{i}, 192.0.2.50"}
            response = client.post(
                "/api/signup", json={"email": f"f{i}@ex.com", "password": "12345678"}, headers=forged
            )
            assert response.status_code == 200
        forged = {"x-forwarded-for": "203.0.113.99, 192.0.2.50"}
        limited = client.post("/api/signup", json={"email": "f9@ex.com", "password": "12345678"}, headers=forged)
        assert limited.status_code == 429


def test_signup_login_and_rate_limit(make_app):
    with TestClient(make_app()) as client:
        ip = {"x-forwarded-for": "192.0.2.7"}
        for i in range(3):
            assert (
                client.post(
                    "/api/signup", json={"email": f"u{i}@ex.com", "password": "12345678"}, headers=ip
                ).status_code
                == 200
            )
        limited = client.post("/api/signup", json={"email": "u9@ex.com", "password": "12345678"}, headers=ip)
        assert limited.status_code == 429 and limited.json()["error"]["code"] == "rate_limited"
        other = {"x-forwarded-for": "192.0.2.8"}
        assert (
            client.post("/api/signup", json={"email": "u0@ex.com", "password": "12345678"}, headers=other).status_code
            == 409
        )
        assert (
            client.post("/api/signup", json={"email": "short@ex.com", "password": "123"}, headers=other).status_code
            == 400
        )
        assert client.post("/api/logout").status_code == 204
        assert client.get("/api/me").status_code == 401
        assert client.post("/api/login", json={"email": "u1@ex.com", "password": "wrong-pass"}).status_code == 401
        me = client.post("/api/login", json={"email": "u1@ex.com", "password": "12345678"})
        assert me.status_code == 200 and me.json()["user"] == {"email": "u1@ex.com"}
        assert me.json()["projects"][0]["name"] == "Default"
        assert "httponly" in me.headers["set-cookie"].lower()
        assert client.get("/api/me").json()["org"]["name"] == "u1"


# --------------------------------------------------------------------------------------------------------- purge
def test_purge_old_decisions(make_app, tmp_path):
    app = make_app()
    with TestClient(app) as client:
        me = signup(client, "purge@example.com")
        project = me["projects"][0]["id"]
        assert chat(client, new_token(client, project)).status_code == 200
    db: Database = app.state.db
    db.run("UPDATE decisions SET created_at = ?", (iso(now() - timedelta(days=40)),))
    db.run(
        "INSERT INTO decisions (project_id, created_at, task, difficulty, length, model, replaced_model, tokens_in, "
        "tokens_out, footprint, replaced_footprint, metric, outcome) "
        "VALUES (?, ?, 'coding', 'easy', 'Short', 'm', 'b', 1, 1, 1, 2, 'carbon', 'dry_run')",
        (project, iso(now() - timedelta(days=2))),
    )
    make_app()  # startup purges
    assert [r["created_at"] > iso(now() - timedelta(days=35)) for r in db.all("SELECT created_at FROM decisions")] == [
        True
    ]


# ------------------------------------------------------------------------------------------------------- console
def test_console_files_and_spa_fallback(make_app, tmp_path):
    app = make_app()
    with TestClient(app) as client:
        assert "Console has not been built" in client.get("/").text
        dist = tmp_path / "dist"
        (dist / "assets").mkdir(parents=True)
        (dist / "index.html").write_text("<html>console</html>")
        (dist / "assets" / "app.js").write_text("console.log(1)")
        assert client.get("/live").text == "<html>console</html>"
        assert client.get("/assets/app.js").text == "console.log(1)"
        assert client.get("/api/unknown").json()["error"]["code"] == "not_found"
        assert client.get("/v1/unknown").status_code == 404
        assert client.get("/health").json()["status"] == "ok"
        models = client.get("/v1/models")
        assert models.status_code == 401


def test_demo_ticker_adds_live_decisions(make_app):
    from rightsize.cloud.seed import DemoTicker

    app = make_app(seed=True)
    db: Database = app.state.db
    ticker = DemoTicker(db, app.state.tenancy, seed=1)
    before = db.one("SELECT MAX(id) AS id FROM decisions")["id"]
    spent = {r["id"]: db.month_spent(r["id"]) for r in db.all("SELECT id FROM projects")}
    ids = [ticker.tick() for _ in range(20)]
    assert all(i is not None and i > before for i in ids)
    rows = db.all("SELECT * FROM decisions WHERE id > ?", (before,))
    assert len(rows) == 20 and not any(r["via_house_key"] for r in rows)
    assert all(r["created_at"] >= iso(now() - timedelta(minutes=1)) for r in rows)
    for project_id, before_spent in spent.items():  # ticker rows barely move the demo budgets
        assert db.month_spent(project_id) - before_spent < 0.01
    assert db.house_pool_spent() == 0
    with TestClient(app) as client:
        project = client.post("/api/demo").json()["projects"][0]["id"]
        fresh = client.get(f"/api/projects/{project}/decisions?after={before}").json()
        assert fresh["items"] and fresh["last_id"] > before


def test_demo_ticker_runs_in_the_lifespan_and_stops(make_app, tmp_path, candidates, monkeypatch):
    from rightsize.cloud.seed import DemoTicker

    monkeypatch.setattr(DemoTicker, "INTERVAL_S", (0.01, 0.02))
    app = create_cloud_app(
        CloudConfig(database=str(tmp_path / "ticker.db"), secret_key="s", demo_ticker=True),
        candidates_fn=candidates,
        console_dist=tmp_path / "dist",
    )
    db: Database = app.state.db
    seeded = db.one("SELECT MAX(id) AS id FROM decisions")["id"]
    with TestClient(app):
        for _ in range(200):
            if db.one("SELECT MAX(id) AS id FROM decisions")["id"] > seeded:
                break
            time.sleep(0.02)
    stopped = db.one("SELECT MAX(id) AS id FROM decisions")["id"]
    assert stopped > seeded
    time.sleep(0.1)
    assert db.one("SELECT MAX(id) AS id FROM decisions")["id"] == stopped  # cancelled on shutdown
    assert CloudConfig.from_env({"RIGHTSIZE_DATABASE": "x", "RIGHTSIZE_DEMO_TICKER": "0"}).demo_ticker is False
    assert CloudConfig.from_env({"RIGHTSIZE_DATABASE": "x"}).demo_ticker is True


# ------------------------------------------------------------------------------------------------------ recommend
def test_recommend_explorer(make_app):
    with TestClient(make_app()) as client:
        assert client.get("/api/recommend").status_code == 401
        signup(client, "explorer@example.com")
        data = client.get("/api/recommend", params={"task": "coding", "floor": 0.9}).json()
        assert data["choice"]["model"] and data["baseline"]["model"]
        assert data["choice"]["grade"] in {"A", "B", "C", "D", "E"}
        statuses = {p["status"] for p in data["points"]}
        assert {"recommended", "baseline"} <= statuses or data["choice"]["model"] == data["baseline"]["model"]
        assert all(o["quality_vs_best_pct"] >= 90 - 1e-6 for o in data["options"])
        assert data["front"] and data["labels"]
        assert client.get("/api/recommend", params={"task": "nope"}).status_code == 400
        assert client.get("/api/recommend", params={"floor": 2}).status_code == 400
