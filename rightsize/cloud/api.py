"""Console API (``/api``): sign-up, sessions, Projects, Access tokens, Upstream key, usage and the playground.

JSON in and out, authenticated by the ``rs_session`` cookie. Errors are ``{"error": {"message", "code"}}``. Every
``/api/projects/:id`` route checks that the session's Organization owns the Project (404 otherwise), and the demo
Organization is read-only (403 ``demo_read_only``) except for the playground, which always runs as a dry run.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import timedelta

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from rightsize import config as C
from rightsize import ecolabel as E
from rightsize import optimizer as O
from rightsize import proxy as P
from rightsize.cloud import auth
from rightsize.cloud.db import Database, iso, now
from rightsize.cloud.tenancy import CloudTenancy

router = APIRouter(prefix="/api")

MAX_SIGNUPS_PER_DAY = 3
DEMO_EMAIL = "demo@rightsize.dev"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
FLOOR_MODES = ("difficulty", "fixed")


class ApiError(Exception):
    """An error returned as ``{"error": {"message", "code"}}``."""

    def __init__(self, status: int, message: str, code: str):
        super().__init__(message)
        self.status, self.message, self.code = status, message, code


def error_response(exc: ApiError) -> JSONResponse:
    return JSONResponse({"error": {"message": exc.message, "code": exc.code}}, status_code=exc.status)


# ---------------------------------------------------------------------------------------------------------- helpers
def _db(request: Request) -> Database:
    return request.app.state.db


def _tenancy(request: Request) -> CloudTenancy:
    return request.app.state.tenancy


async def _json(request: Request) -> dict:
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
        body = None
    if not isinstance(body, dict):
        raise ApiError(400, "The request body must be a JSON object.", "invalid_request")
    return body


def _current(request: Request) -> tuple[sqlite3.Row, sqlite3.Row]:
    """(user, organization) of the session, or 401."""
    db = _db(request)
    user_id = auth.session_user(db, request.cookies.get(auth.SESSION_COOKIE))
    user = db.one("SELECT * FROM users WHERE id = ?", (user_id,)) if user_id else None
    org = db.one("SELECT * FROM organizations WHERE owner_user_id = ?", (user_id,)) if user else None
    if user is None or org is None:
        raise ApiError(401, "Please log in.", "unauthorized")
    return user, org


def _writable(org: sqlite3.Row) -> None:
    if org["is_demo"]:
        raise ApiError(403, "The demo Organization is read-only. Sign up to make changes.", "demo_read_only")


def _owned_project(request: Request, project_id: int, org: sqlite3.Row) -> sqlite3.Row:
    project = _db(request).project(project_id)
    if project is None or project["org_id"] != org["id"]:
        raise ApiError(404, "Project not found.", "not_found")
    return project


def _client_ip(request: Request) -> str:
    """Client address for the sign-up limit. Reverse proxies (Caddy, nginx) append the address they saw last in
    X-Forwarded-For; the first entries come from the client and can be forged, so only the last one is used."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def _is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").startswith("https")


def _start_session(request: Request, response: Response, user_id: int) -> None:
    cookie = auth.create_session(_db(request), user_id)
    response.set_cookie(
        auth.SESSION_COOKIE,
        cookie,
        max_age=auth.SESSION_DAYS * 86400,
        httponly=True,
        samesite="lax",
        secure=_is_https(request),
        path="/",
    )


def project_json(db: Database, project: sqlite3.Row) -> dict:
    return {
        "id": project["id"],
        "name": project["name"],
        "floor_mode": project["floor_mode"],
        "floor_value": project["floor_value"],
        "objective": project["objective"],
        "metric": project["metric"],
        "max_ttft_s": project["max_ttft_s"],
        "monthly_budget_usd": project["monthly_budget_usd"],
        "month_spent_usd": round(db.month_spent(project["id"]), 6),
    }


def upstream_json(tenancy: CloudTenancy, org: sqlite3.Row) -> dict:
    key = tenancy.keys.decrypt(org["upstream_key_enc"]) if org["upstream_key_enc"] else None
    return {
        "configured": bool(org["upstream_key_enc"]),
        "url": org["upstream_url"] if org["upstream_key_enc"] else None,
        "key_hint": f"…{key[-4:]}" if key else None,
    }


def me_json(request: Request, user: sqlite3.Row, org: sqlite3.Row) -> dict:
    db, tenancy = _db(request), _tenancy(request)
    projects = db.all("SELECT * FROM projects WHERE org_id = ? ORDER BY id", (org["id"],))
    return {
        "user": {"email": user["email"]},
        "org": {
            "id": org["id"],
            "name": org["name"],
            "is_demo": bool(org["is_demo"]),
            "upstream": upstream_json(tenancy, org),
        },
        "projects": [project_json(db, p) for p in projects],
        "house": tenancy.house(org),
    }


def decision_json(row: sqlite3.Row) -> dict:
    replaced = row["replaced_footprint"]
    saving = (1 - row["footprint"] / replaced) * 100 if replaced and replaced > 0 else 0.0
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "task": row["task"],
        "difficulty": row["difficulty"],
        "length": row["length"],
        "model": row["model"],
        "replaced_model": row["replaced_model"],
        "tokens_in": row["tokens_in"],
        "tokens_out": row["tokens_out"],
        "cost_usd": row["cost_usd"],
        "footprint": row["footprint"],
        "replaced_footprint": row["replaced_footprint"],
        "saving_pct": round(saving, 1),
        "fallbacks": row["fallbacks"],
        "outcome": row["outcome"],
        "via_house_key": bool(row["via_house_key"]),
        "grade": row["grade"],
    }


def create_project(db: Database, org_id: int, name: str, **settings) -> int:
    values = {"floor_mode": "difficulty", "objective": "balanced", "metric": "carbon", "max_ttft_s": 30.0}
    values.update(settings)
    return db.run(
        "INSERT INTO projects (org_id, name, floor_mode, floor_value, objective, metric, max_ttft_s, "
        "monthly_budget_usd, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            org_id,
            name,
            values["floor_mode"],
            values.get("floor_value"),
            values["objective"],
            values["metric"],
            values["max_ttft_s"],
            values.get("monthly_budget_usd"),
            iso(),
        ),
    )


def create_user(db: Database, email: str, password: str, is_demo: bool = False) -> tuple[int, int]:
    """Create a user, their Organization (named after the e-mail's local part) and a "Default" Project."""
    user_id = db.run(
        "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
        (email, auth.hash_password(password), iso()),
    )
    org_id = db.run(
        "INSERT INTO organizations (name, owner_user_id, is_demo, created_at) VALUES (?, ?, ?, ?)",
        (email.split("@")[0][:60], user_id, int(is_demo), iso()),
    )
    return user_id, org_id


def _name(body: dict, field: str = "name", default: str | None = None) -> str:
    name = body.get(field, default)
    if not isinstance(name, str) or not name.strip() or len(name) > 80:
        raise ApiError(400, f"'{field}' must be a non-empty string of at most 80 characters.", "invalid_request")
    return name.strip()


# ------------------------------------------------------------------------------------------------------- accounts
@router.post("/signup")
async def signup(request: Request) -> Response:
    db = _db(request)
    body = await _json(request)
    email = str(body.get("email") or "").strip().lower()
    password = body.get("password")
    if not EMAIL_RE.match(email) or len(email) > 254:
        raise ApiError(400, "Enter a valid e-mail address.", "invalid_email")
    if not isinstance(password, str) or len(password) < 8:
        raise ApiError(400, "The password must have at least 8 characters.", "weak_password")
    ip_hash, day = _tenancy(request).keys.ip_hash(_client_ip(request)), iso()[:10]
    row = db.one("SELECT count FROM signups WHERE ip_hash = ? AND day = ?", (ip_hash, day))
    if row and row["count"] >= MAX_SIGNUPS_PER_DAY:
        raise ApiError(429, "Too many sign-ups from this network today. Try again tomorrow.", "rate_limited")
    if db.one("SELECT id FROM users WHERE email = ?", (email,)):
        raise ApiError(409, "An account with this e-mail already exists.", "email_taken")
    user_id, org_id = create_user(db, email, password)
    create_project(db, org_id, "Default")
    db.run(
        "INSERT INTO signups (ip_hash, day, count) VALUES (?, ?, 1) "
        "ON CONFLICT (ip_hash, day) DO UPDATE SET count = count + 1",
        (ip_hash, day),
    )
    user = db.one("SELECT * FROM users WHERE id = ?", (user_id,))
    org = db.org(org_id)
    response = JSONResponse(me_json(request, user, org))
    _start_session(request, response, user_id)
    return response


@router.post("/login")
async def login(request: Request) -> Response:
    db = _db(request)
    body = await _json(request)
    email = str(body.get("email") or "").strip().lower()
    user = db.one("SELECT * FROM users WHERE email = ?", (email,))
    if user is None or not auth.check_password(str(body.get("password") or ""), user["password_hash"]):
        raise ApiError(401, "Wrong e-mail or password.", "invalid_credentials")
    org = db.one("SELECT * FROM organizations WHERE owner_user_id = ?", (user["id"],))
    if org is None or org["is_demo"]:
        raise ApiError(401, "Wrong e-mail or password.", "invalid_credentials")
    response = JSONResponse(me_json(request, user, org))
    _start_session(request, response, user["id"])
    return response


@router.post("/logout")
async def logout(request: Request) -> Response:
    auth.end_session(_db(request), request.cookies.get(auth.SESSION_COOKIE))
    response = Response(status_code=204)
    response.delete_cookie(auth.SESSION_COOKIE, path="/")
    return response


@router.post("/demo")
async def demo(request: Request) -> Response:
    db = _db(request)
    user = db.one("SELECT * FROM users WHERE email = ?", (DEMO_EMAIL,))
    org = db.one("SELECT * FROM organizations WHERE owner_user_id = ? AND is_demo = 1", (user["id"],)) if user else None
    if user is None or org is None:
        raise ApiError(503, "The demo Organization is not available.", "demo_unavailable")
    response = JSONResponse(me_json(request, user, org))
    _start_session(request, response, user["id"])
    return response


@router.get("/me")
async def get_me(request: Request) -> dict:
    user, org = _current(request)
    return me_json(request, user, org)


# ------------------------------------------------------------------------------------------------------- projects
def _validated_settings(body: dict) -> dict:
    """The Project settings present in ``body``, checked."""
    out: dict = {}
    if "name" in body:
        out["name"] = _name(body)
    if "floor_mode" in body:
        if body["floor_mode"] not in FLOOR_MODES:
            raise ApiError(400, f"floor_mode must be one of {list(FLOOR_MODES)}.", "invalid_request")
        out["floor_mode"] = body["floor_mode"]
    if "floor_value" in body:
        value = body["floor_value"]
        if value is not None and (not _is_number(value) or not 0 < float(value) <= 100):
            raise ApiError(400, "floor_value must be a share (0 to 1) or a percentage (up to 100).", "invalid_request")
        out["floor_value"] = None if value is None else float(value)
    if "objective" in body:
        if body["objective"] not in P.OBJECTIVES:
            raise ApiError(400, f"objective must be one of {list(P.OBJECTIVES)}.", "invalid_request")
        out["objective"] = body["objective"]
    if "metric" in body:
        if body["metric"] not in C.IMPACTS:
            raise ApiError(400, f"metric must be one of {list(C.IMPACTS)}.", "invalid_request")
        out["metric"] = body["metric"]
    if "max_ttft_s" in body:
        if not _is_number(body["max_ttft_s"]) or float(body["max_ttft_s"]) <= 0:
            raise ApiError(400, "max_ttft_s must be a positive number of seconds.", "invalid_request")
        out["max_ttft_s"] = float(body["max_ttft_s"])
    if "monthly_budget_usd" in body:
        value = body["monthly_budget_usd"]
        if value is not None and (not _is_number(value) or float(value) <= 0):
            raise ApiError(400, "monthly_budget_usd must be a positive number or null.", "invalid_request")
        out["monthly_budget_usd"] = None if value is None else float(value)
    return out


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


@router.post("/projects", status_code=201)
async def new_project(request: Request) -> dict:
    _, org = _current(request)
    _writable(org)
    body = await _json(request)
    db = _db(request)
    if db.one("SELECT COUNT(*) AS n FROM projects WHERE org_id = ?", (org["id"],))["n"] >= 20:
        raise ApiError(400, "An Organization can have at most 20 Projects.", "too_many_projects")
    project_id = create_project(db, org["id"], _name(body))
    return project_json(db, db.project(project_id))


@router.patch("/projects/{project_id}")
async def update_project(project_id: int, request: Request) -> dict:
    _, org = _current(request)
    project = _owned_project(request, project_id, org)
    _writable(org)
    changes = _validated_settings(await _json(request))
    db = _db(request)
    if changes:
        assignments = ", ".join(f"{column} = ?" for column in changes)  # columns come from the validator only
        db.run(f"UPDATE projects SET {assignments} WHERE id = ?", (*changes.values(), project["id"]))
    return project_json(db, db.project(project["id"]))


# --------------------------------------------------------------------------------------------------------- tokens
@router.get("/projects/{project_id}/tokens")
async def list_tokens(project_id: int, request: Request) -> list:
    _, org = _current(request)
    project = _owned_project(request, project_id, org)
    rows = _db(request).all("SELECT * FROM access_tokens WHERE project_id = ? ORDER BY id DESC", (project["id"],))
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "prefix": r["prefix"],
            "created_at": r["created_at"],
            "last_used_at": r["last_used_at"],
            "revoked": r["revoked_at"] is not None,
        }
        for r in rows
    ]


def create_token(db: Database, project_id: int, name: str) -> tuple[int, str]:
    token = auth.new_access_token()
    token_id = db.run(
        "INSERT INTO access_tokens (project_id, name, prefix, token_hash, created_at) VALUES (?, ?, ?, ?, ?)",
        (project_id, name, token[:8], auth.sha256(token), iso()),
    )
    return token_id, token


@router.post("/projects/{project_id}/tokens", status_code=201)
async def new_token(project_id: int, request: Request) -> dict:
    _, org = _current(request)
    project = _owned_project(request, project_id, org)
    _writable(org)
    name = _name(await _json(request), default="Access token")
    db = _db(request)
    token_id, token = create_token(db, project["id"], name)
    row = db.one("SELECT * FROM access_tokens WHERE id = ?", (token_id,))
    return {"id": token_id, "name": name, "prefix": row["prefix"], "created_at": row["created_at"], "token": token}


@router.delete("/tokens/{token_id}", status_code=204)
async def revoke_token(token_id: int, request: Request) -> Response:
    _, org = _current(request)
    db = _db(request)
    row = db.one(
        "SELECT t.id FROM access_tokens t JOIN projects p ON p.id = t.project_id WHERE t.id = ? AND p.org_id = ?",
        (token_id, org["id"]),
    )
    if row is None:
        raise ApiError(404, "Access token not found.", "not_found")
    _writable(org)
    db.run("UPDATE access_tokens SET revoked_at = COALESCE(revoked_at, ?) WHERE id = ?", (iso(), token_id))
    return Response(status_code=204)


# ------------------------------------------------------------------------------------------------------- usage
@router.get("/projects/{project_id}/overview")
async def overview(project_id: int, request: Request, days: int = 30) -> dict:
    _, org = _current(request)
    project = _owned_project(request, project_id, org)
    db = _db(request)
    days = min(max(days, 1), 90)
    start_day = (now() - timedelta(days=days - 1)).date()
    metric = project["metric"]
    rows = db.all(
        "SELECT created_at, task, model, outcome, footprint, replaced_footprint, cost_usd FROM decisions "
        "WHERE project_id = ? AND metric = ? AND created_at >= ?",
        (project["id"], metric, start_day.isoformat()),
    )
    outcomes = {"answered": 0, "dry_run": 0, "failed": 0}
    by_model: dict[str, dict] = {}
    by_task: dict[str, dict] = {}
    by_day = {(start_day + timedelta(days=i)).isoformat(): {"requests": 0, "avoided": 0.0} for i in range(days)}
    footprint = replaced = cost = 0.0
    for r in rows:
        avoided = r["replaced_footprint"] - r["footprint"]
        outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
        footprint += r["footprint"]
        replaced += r["replaced_footprint"]
        cost += r["cost_usd"] or 0.0
        m = by_model.setdefault(r["model"], {"model": r["model"], "requests": 0, "footprint": 0.0, "avoided": 0.0})
        m["requests"] += 1
        m["footprint"] += r["footprint"]
        m["avoided"] += avoided
        t = by_task.setdefault(r["task"], {"task": r["task"], "requests": 0, "avoided": 0.0})
        t["requests"] += 1
        t["avoided"] += avoided
        day = by_day.get(r["created_at"][:10])
        if day is not None:
            day["requests"] += 1
            day["avoided"] += avoided
    avoided_total = replaced - footprint
    budget = project["monthly_budget_usd"]
    month_spent = db.month_spent(project["id"])

    def rounded(item: dict) -> dict:
        return {k: round(v, 6) if isinstance(v, float) else v for k, v in item.items()}

    return {
        "days": days,
        "metric": metric,
        "unit": C.IMPACTS[metric]["unit"],
        "totals": {
            "requests": len(rows),
            **outcomes,
            "footprint": round(footprint, 6),
            "replaced_footprint": round(replaced, 6),
            "avoided": round(avoided_total, 6),
            "avoided_pct": round(avoided_total / replaced * 100, 1) if replaced > 0 else 0.0,
            "cost_usd": round(cost, 6),
        },
        "budget": {
            "monthly_budget_usd": budget,
            "month_spent_usd": round(month_spent, 6),
            "pct": round(month_spent / budget, 4) if budget else None,  # a share: 0.836 = 83.6%
        },
        "by_model": [rounded(m) for m in sorted(by_model.values(), key=lambda m: -m["requests"])],
        "by_task": [rounded(t) for t in sorted(by_task.values(), key=lambda t: -t["requests"])],
        "by_day": [rounded({"day": day, **values}) for day, values in by_day.items()],
    }


@router.get("/projects/{project_id}/decisions")
async def decisions(project_id: int, request: Request, after: int | None = None, limit: int = 50) -> dict:
    _, org = _current(request)
    project = _owned_project(request, project_id, org)
    limit = min(max(limit, 1), 200)
    rows = _db(request).all(
        "SELECT * FROM decisions WHERE project_id = ? AND id > ? ORDER BY id DESC LIMIT ?",
        (project["id"], after or 0, limit),
    )
    items = [decision_json(r) for r in rows]
    return {"items": items, "last_id": max((r["id"] for r in rows), default=after or 0)}


# ------------------------------------------------------------------------------------------------------ upstream
@router.put("/upstream")
async def set_upstream(request: Request) -> dict:
    _, org = _current(request)
    _writable(org)
    body = await _json(request)
    url = str(body.get("url") or P.DEFAULT_UPSTREAM).strip().rstrip("/")
    key = body.get("key")
    if not re.match(r"^https?://[^\s/]+", url) or len(url) > 300:
        raise ApiError(400, "url must be an http(s) URL of an OpenAI-compatible API.", "invalid_request")
    if not isinstance(key, str) or not key.strip() or len(key) > 500:
        raise ApiError(400, "key must be a non-empty string.", "invalid_request")
    db, tenancy = _db(request), _tenancy(request)
    db.run(
        "UPDATE organizations SET upstream_url = ?, upstream_key_enc = ? WHERE id = ?",
        (url, tenancy.keys.encrypt(key.strip()), org["id"]),
    )
    return upstream_json(tenancy, db.org(org["id"]))


@router.delete("/upstream", status_code=204)
async def delete_upstream(request: Request) -> Response:
    _, org = _current(request)
    _writable(org)
    _db(request).run("UPDATE organizations SET upstream_url = NULL, upstream_key_enc = NULL WHERE id = ?", (org["id"],))
    return Response(status_code=204)


@router.post("/upstream/test")
async def test_upstream(request: Request) -> dict:
    """List the Upstream's models with the saved key (or a ``{url, key}`` given in the body, not saved)."""
    _, org = _current(request)
    tenancy = _tenancy(request)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if isinstance(body, dict) and body.get("key"):
        url, key = str(body.get("url") or P.DEFAULT_UPSTREAM).rstrip("/"), str(body["key"])
    elif org["upstream_key_enc"]:
        url, key = org["upstream_url"] or P.DEFAULT_UPSTREAM, tenancy.keys.decrypt(org["upstream_key_enc"])
    else:
        return {"ok": False, "models_served": 0, "message": "No Upstream key is configured."}
    if not key or not re.match(r"^https?://[^\s/]+", url):
        return {"ok": False, "models_served": 0, "message": "The Upstream URL or key is not valid."}
    client: httpx.AsyncClient = request.app.state.client
    try:
        response = await client.get(f"{url}/models", headers={"Authorization": f"Bearer {key}"}, timeout=15)
    except httpx.HTTPError as exc:
        return {"ok": False, "models_served": 0, "message": f"Could not reach the Upstream ({type(exc).__name__})."}
    if response.status_code != 200:
        return {"ok": False, "models_served": 0, "message": f"The Upstream answered HTTP {response.status_code}."}
    try:
        ids = [m["id"] for m in response.json().get("data", []) if isinstance(m, dict) and m.get("id")]
    except (ValueError, AttributeError):
        return {"ok": False, "models_served": 0, "message": "The Upstream's model list is not OpenAI-compatible."}
    cand = tenancy.candidates(C.DEFAULT_LENGTH)
    served = len(P.map_to_upstream(cand, ids))
    ok = served > 0
    message = (
        f"Connected: the Upstream serves {served} of the {cand[C.MODEL].nunique()} models RightSize can route to."
        if ok
        else "Connected, but the Upstream serves none of the models RightSize can route to."
    )
    return {"ok": ok, "models_served": served, "message": message}


# ---------------------------------------------------------------------------------------------------- playground
@router.post("/projects/{project_id}/playground")
async def playground(project_id: int, request: Request) -> dict:
    """Send one prompt through the same Proxy path as ``/v1/chat/completions`` (recorded like any request)."""
    _, org = _current(request)
    project = _owned_project(request, project_id, org)
    body = await _json(request)
    prompt = body.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 20_000:
        raise ApiError(400, "prompt must be a non-empty string of at most 20,000 characters.", "invalid_request")
    tenancy = _tenancy(request)
    try:
        tenancy.check_budget(project)
        tenant = tenancy.tenant_for(project, org)
        chat = {"model": P.AUTO_MODEL, "messages": [{"role": "user", "content": prompt}]}
        response = await request.app.state.complete(tenant, chat, request.app.state.client)
    except P.ProxyError as exc:
        raise ApiError(exc.status, exc.message, exc.code or exc.kind) from exc
    try:
        data = json.loads(bytes(response.body))
    except (AttributeError, ValueError) as exc:
        raise ApiError(502, "The Upstream's reply could not be read.", "upstream_error") from exc
    if response.status_code >= 400:
        message = data.get("error", {}).get("message") if isinstance(data, dict) else None
        raise ApiError(response.status_code, str(message or "The Upstream refused the request."), "upstream_error")
    decision_id = tenant.info.get("decision_id")
    row = _db(request).one("SELECT * FROM decisions WHERE id = ?", (decision_id,)) if decision_id else None
    if row is None:
        raise ApiError(500, "The decision could not be recorded.", "server_error")
    try:
        answer = data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        answer = ""
    dry_run = tenant.settings.mode == "dry-run"
    return {"decision": decision_json(row), "answer": answer, "dry_run": dry_run, "reason": tenant.note}


# ---------------------------------------------------------------------------------------------------- recommend
def _model_json(row, grades: dict) -> dict:
    return {
        "model": str(row[C.MODEL]),
        "company": str(row[C.COMPANY]),
        "ttft_s": round(float(row[C.TTFT]), 1),
        "quality": round(float(row["quality"]), 1),
        "impact": float(row["impact"]),
        "grade": grades.get(str(row[C.MODEL])),
    }


@router.get("/recommend")
async def recommend(
    request: Request,
    task: str = "coding",
    floor: float = C.DEFAULT_QUALITY_FLOOR,
    metric: str = "carbon",
    mode: str = "robust",
    max_ttft: float | None = C.DEFAULT_MAX_TTFT,
    length: str = C.DEFAULT_LENGTH,
) -> dict:
    """The model explorer: the lowest-footprint model that meets the quality floor for one task, with every model
    of the latest snapshot for the chart, the options table and the A to E eco-labels. Read-only."""
    _current(request)
    if task not in C.TASKS:
        raise ApiError(400, f"Unknown task {task!r}.", "invalid_request")
    if metric not in C.IMPACTS:
        raise ApiError(400, f"Unknown metric {metric!r}.", "invalid_request")
    if mode not in O.MODES:
        raise ApiError(400, f"Unknown planning mode {mode!r}.", "invalid_request")
    if length not in C.LENGTH_ORDER:
        raise ApiError(400, f"Unknown answer length {length!r}.", "invalid_request")
    if not 0.5 <= floor <= 1:
        raise ApiError(400, "floor must be between 0.5 and 1.", "invalid_request")
    if max_ttft is not None and max_ttft <= 0:
        max_ttft = None
    cand = _tenancy(request).candidates(length)
    constraints = O.Constraints(quality_floor=floor, max_ttft=max_ttft)
    rec = O.recommend(cand, task, constraints, metric, mode)
    if rec.choice is None:
        raise ApiError(422, rec.notes[0] if rec.notes else "No model meets these limits.", "no_model")
    # Grade the same pool the recommendation used (latency limit applied), so the chosen model is never "below floor".
    usable = cand[constraints.usable(cand, task)]
    eco = E.eco_labels(usable, task, mode, floor)
    grades = {str(m): (g if g in ("A", "B", "C", "D", "E") else None) for m, g in zip(eco[C.MODEL], eco["label"])}
    pool = rec.ranked
    choice, baseline = rec.choice, rec.baseline
    front = O.pareto_front(pool)

    def status(row) -> str:
        if row[C.MODEL] == choice[C.MODEL]:
            return "recommended"
        if row[C.MODEL] == baseline[C.MODEL]:
            return "baseline"
        return "feasible" if row["feasible"] else "below"

    options = pool[pool["feasible"]].head(10)
    graded = eco[eco["label"].isin(["A", "B", "C", "D", "E"])]
    return {
        "task": task,
        "task_label": C.TASKS[task].label,
        "task_description": C.TASKS[task].description,
        "benchmarks": list(C.TASKS[task].benchmarks),
        "metric": metric,
        "unit": C.IMPACTS[metric]["unit"],
        "mode": mode,
        "floor": floor,
        "max_ttft": max_ttft,
        "length": length,
        "choice": _model_json(choice, grades),
        "baseline": _model_json(baseline, grades),
        "savings_pct": round(rec.savings * 100, 1),
        "quality_kept_pct": round(float(choice["quality"] / baseline["quality"] * 100), 1),
        "floor_quality": round(float(baseline["quality"] * floor), 2),
        "points": [{**_model_json(r, grades), "status": status(r)} for _, r in pool.iterrows()],
        "front": [{"impact": float(r["impact"]), "quality": float(r["quality"])} for _, r in front.iterrows()],
        "options": [
            {
                **_model_json(r, grades),
                "quality_vs_best_pct": round(float(r["quality_vs_best"] * 100), 1),
                "impact_p50": float(r["impact_p50"]),
                "impact_p90": float(r["impact_p90"]),
                "uncertainty_pct": round(float(r["energy_cv"] * 100)),
                "savings_pct": round(float(r["savings_vs_best"] * 100)),
                "estimated": bool(r.get(f"imp_{task}", False)),
            }
            for _, r in options.iterrows()
        ],
        "labels": [
            {
                "model": str(r[C.MODEL]),
                "grade": str(r["label"]),
                "eco_score": round(float(r["eco_score"]), 1),
                "quality_vs_best_pct": round(float(r["quality_vs_best"] * 100)),
                "energy_wh": float(r["energy_wh"]),
            }
            for _, r in graded.iterrows()
        ],
        "below_floor": int((eco["label"] == E.BELOW_FLOOR).sum()),
        "notes": rec.notes,
    }
