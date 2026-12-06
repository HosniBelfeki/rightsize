"""Multi-tenant Proxy for RightSize Cloud: Access token -> Project -> settings, Upstream and Decision records.

The Proxy itself (``rightsize.proxy``) is unchanged; this module plugs into its ``Tenancy`` hook. For every request it
picks the Upstream key (the Organization's own, else the House key while Trial credit and the House pool last, else a
dry run that explains why), applies the Project's routing settings and monthly budget, and records one Decision row.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import pandas as pd
from fastapi import Request

from rightsize import config as C
from rightsize import ecolabel as E
from rightsize import proxy as P
from rightsize import service
from rightsize.cloud.auth import KeyBox, sha256
from rightsize.cloud.db import Database, iso

log = logging.getLogger("rightsize.cloud")

ENGINE_TTL_S = 3600
PURGE_EVERY_S = 3600
NOTE_DEMO = (
    "This is the read-only demo Organization: requests are routed but never forwarded. Sign up to route your own."
)
NOTE_NO_HOUSE = "No Upstream key yet: add your own Upstream key in the Console to get real answers."
NOTE_TRIAL = "Trial credit used up: add your own Upstream key in the Console to keep getting real answers."
NOTE_POOL = "The House key's budget for this demo is used up: add your own Upstream key in the Console."
NOTE_BAD_KEY = "Your Upstream key could not be decrypted: set it again in the Console."


@dataclass
class CloudConfig:
    """RightSize Cloud settings, read from environment variables (see ``from_env``)."""

    database: str
    secret_key: str = field(repr=False)
    house_key: str | None = field(default=None, repr=False)
    house_url: str = P.DEFAULT_UPSTREAM
    house_cap_usd: float = 3.0
    trial_credit_usd: float = 0.5
    timeout_s: float = 120.0
    demo_ticker: bool = True  # simulated live traffic in the demo Organization

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> CloudConfig:
        """``RIGHTSIZE_DATABASE`` (SQLite path), ``RIGHTSIZE_SECRET_KEY``, ``RIGHTSIZE_HOUSE_KEY``,
        ``RIGHTSIZE_HOUSE_CAP_USD`` (default 3), ``RIGHTSIZE_TRIAL_CREDIT_USD`` (default 0.5) and
        ``RIGHTSIZE_DEMO_TICKER`` (0 turns the demo Organization's simulated live traffic off)."""
        env = dict(os.environ) if env is None else env
        secret = env.get("RIGHTSIZE_SECRET_KEY") or ""
        if not secret:
            secret = os.urandom(32).hex()
            log.warning("RIGHTSIZE_SECRET_KEY is not set: saved Upstream keys will be unreadable after a restart.")
        return cls(
            database=env["RIGHTSIZE_DATABASE"],
            secret_key=secret,
            house_key=env.get("RIGHTSIZE_HOUSE_KEY") or None,
            house_url=env.get("RIGHTSIZE_UPSTREAM_URL", P.DEFAULT_UPSTREAM),
            house_cap_usd=float(env.get("RIGHTSIZE_HOUSE_CAP_USD") or 3),
            trial_credit_usd=float(env.get("RIGHTSIZE_TRIAL_CREDIT_USD") or 0.5),
            timeout_s=float(env.get("RIGHTSIZE_TIMEOUT_S") or 120),
            demo_ticker=env.get("RIGHTSIZE_DEMO_TICKER", "1").strip().lower() not in {"0", "false", "no", "off"},
        )


def floor_of(project: sqlite3.Row) -> float | None:
    """The Project's fixed Quality floor as a share (accepts 0.85 or 85), or None to use the difficulty-based floor."""
    value = project["floor_value"]
    if project["floor_mode"] != "fixed" or value is None:
        return None
    value = float(value) / 100 if float(value) > 1 else float(value)
    return min(max(value, 0.01), 1.0)


class CloudTenancy:
    """Resolves each Proxy request to its Project and records the Decision (implements ``proxy.Tenancy``)."""

    def __init__(self, db: Database, config: CloudConfig, candidates_fn: Callable[[str], pd.DataFrame] | None = None):
        self.db, self.config = db, config
        self.keys = KeyBox(config.secret_key)
        self._source = candidates_fn or service.latest_candidates
        self._candidates: dict[str, pd.DataFrame] = {}
        self._engines: dict[tuple[str, str], tuple[P.RoutingEngine, float]] = {}
        self.dry_engine = P.RoutingEngine(P.ProxySettings(), self.candidates)
        self._grades: dict[tuple, dict[str, str]] = {}
        self._purged_at = time.monotonic()

    # -------------------------------------------------------------------------------------------- shared resources
    def candidates(self, length: str) -> pd.DataFrame:
        """Snapshot candidates, loaded once per answer length and shared by every engine."""
        if length not in self._candidates:
            self._candidates[length] = self._source(length)
        return self._candidates[length]

    def engine_for(self, url: str, key: str) -> P.RoutingEngine:
        """One engine (model list, prices, cooldowns, session affinity) per Upstream, dropped after an idle hour."""
        now = time.monotonic()
        ident = (url, hashlib.sha256(key.encode()).hexdigest()[:16])
        if ident not in self._engines:
            self._engines = {k: v for k, v in self._engines.items() if now - v[1] < ENGINE_TTL_S}
            settings = P.ProxySettings(mode="forward", upstream_url=url, upstream_key=key)
            self._engines[ident] = (P.RoutingEngine(settings, self.candidates), now)
        engine = self._engines[ident][0]
        self._engines[ident] = (engine, now)
        return engine

    def grade(self, decision: P.Decision, planning_mode: str) -> str | None:
        """Eco-label (A to E) of the chosen model for the request's task, or None when it is not graded."""
        try:
            cand = self.candidates(decision.length)
            key = (decision.length, decision.task, round(decision.quality_floor, 3), planning_mode)
            if key not in self._grades:
                labels = E.eco_labels(cand, decision.task, planning_mode, decision.quality_floor)
                self._grades[key] = dict(zip(labels[C.MODEL], labels["label"], strict=True))
            label = self._grades[key].get(decision.model)
            return label if label in E.LABELS else None
        except Exception:  # the grade is a nice-to-have
            log.exception("eco-label failed")
            return None

    # ---------------------------------------------------------------------------------------------------- upstream
    def house(self, org: sqlite3.Row) -> dict:
        pool = self.db.house_pool_spent()
        trial = float(org["house_spent_usd"])
        available = (
            bool(self.config.house_key)
            and not org["is_demo"]
            and trial < self.config.trial_credit_usd
            and pool < self.config.house_cap_usd
        )
        return {
            "trial_credit_usd": self.config.trial_credit_usd,
            "trial_spent_usd": round(trial, 6),
            "pool_cap_usd": self.config.house_cap_usd,
            "pool_spent_usd": round(pool, 6),
            "available": available,
        }

    def upstream_for(self, org: sqlite3.Row) -> tuple[str | None, str | None, bool, str | None]:
        """(url, key, via House key, dry-run note) for an Organization; no key means a dry run."""
        if org["is_demo"]:
            return None, None, False, NOTE_DEMO
        if org["upstream_key_enc"]:
            key = self.keys.decrypt(org["upstream_key_enc"])
            if key is None:
                return None, None, False, NOTE_BAD_KEY
            return org["upstream_url"] or P.DEFAULT_UPSTREAM, key, False, None
        if not self.config.house_key:
            return None, None, False, NOTE_NO_HOUSE
        if float(org["house_spent_usd"]) >= self.config.trial_credit_usd:
            return None, None, False, NOTE_TRIAL
        if self.db.house_pool_spent() >= self.config.house_cap_usd:
            return None, None, False, NOTE_POOL
        return self.config.house_url, self.config.house_key, True, None

    # ------------------------------------------------------------------------------------------------------ tenants
    def tenant_for(self, project: sqlite3.Row, org: sqlite3.Row, token_id: int | None = None) -> P.Tenant:
        """The Proxy settings, engine and recorder for one request of ``project``."""
        url, key, via_house, note = self.upstream_for(org)
        common = {
            "metric": project["metric"],
            "planning_mode": "robust",
            "max_ttft": float(project["max_ttft_s"]) if project["max_ttft_s"] and project["max_ttft_s"] > 0 else None,
            "objective": project["objective"],
            "quality_floor": floor_of(project),
            "timeout_s": self.config.timeout_s,
        }
        if key:
            settings = P.ProxySettings(mode="forward", upstream_url=url, upstream_key=key, **common)
            engine = self.engine_for(settings.upstream_url, key)
        else:
            settings = P.ProxySettings(mode="dry-run", **common)
            engine = self.dry_engine
        return P.Tenant(
            settings=settings,
            engine=engine,
            stats=P.Stats(),
            scope=f"p{project['id']}",
            note=note,
            on_done=self.on_done,
            info={"project_id": project["id"], "org_id": org["id"], "token_id": token_id, "via_house": via_house},
        )

    def check_budget(self, project: sqlite3.Row) -> None:
        budget = project["monthly_budget_usd"]
        if budget is None:
            return
        spent = self.db.month_spent(project["id"])
        if spent >= budget:
            raise P.ProxyError(
                402,
                f"Monthly budget of ${budget:.2f} reached for this Project (${spent:.4f} spent this month). "
                "Raise it in the Console.",
                "insufficient_quota",
                "budget_exceeded",
            )

    async def resolve(self, request: Request) -> P.Tenant:
        # ``Authorization: Bearer`` (OpenAI clients) or ``x-api-key`` (Anthropic clients such as Claude Code).
        header = request.headers.get("authorization", "")
        token = header[7:].strip() if header.lower().startswith("bearer ") else request.headers.get("x-api-key", "")
        row = None
        if token:
            row = self.db.one(
                "SELECT id, project_id FROM access_tokens WHERE token_hash = ? AND revoked_at IS NULL", (sha256(token),)
            )
        if row is None:
            raise P.ProxyError(401, "Invalid or missing Access token.", "authentication_error", "invalid_api_key")
        self.db.run("UPDATE access_tokens SET last_used_at = ? WHERE id = ?", (iso(), row["id"]))
        project = self.db.project(row["project_id"])
        org = self.db.org(project["org_id"]) if project else None
        if project is None or org is None:
            raise P.ProxyError(401, "Invalid or missing Access token.", "authentication_error", "invalid_api_key")
        if request.method == "POST" and request.url.path.endswith("/chat/completions"):
            self.check_budget(project)
        return self.tenant_for(project, org, row["id"])

    async def stats(self, tenant: P.Tenant) -> dict:
        """``/stats`` for the token's Project, from its Decision records."""
        metric = tenant.settings.metric
        rows = self.db.all(
            "SELECT task, model, outcome, footprint, replaced_footprint, cost_usd FROM decisions "
            "WHERE project_id = ? AND metric = ?",
            (tenant.info["project_id"], metric),
        )
        impact = sum(r["footprint"] for r in rows)
        baseline = sum(r["replaced_footprint"] for r in rows)
        by_task: dict[str, int] = {}
        by_model: dict[str, int] = {}
        for r in rows:
            by_task[r["task"]] = by_task.get(r["task"], 0) + 1
            by_model[r["model"]] = by_model.get(r["model"], 0) + 1
        project = self.db.project(tenant.info["project_id"])
        return {
            "mode": tenant.settings.mode,
            "metric": metric,
            "unit": C.IMPACTS[metric]["unit"],
            "requests": len(rows),
            "routed": len(rows),
            "impact": round(impact, 4),
            "baseline_impact": round(baseline, 4),
            "saved": round(baseline - impact, 4),
            "saved_pct": round((baseline - impact) / baseline * 100, 1) if baseline > 0 else 0.0,
            "by_task": by_task,
            "by_model": dict(sorted(by_model.items(), key=lambda kv: -kv[1])),
            "objective": tenant.settings.objective,
            "cost_usd": round(sum(r["cost_usd"] or 0 for r in rows), 6),
            "budget_usd": project["monthly_budget_usd"] if project else None,
        }

    # ------------------------------------------------------------------------------------------------- recording
    async def on_done(
        self, tenant: P.Tenant, decision: P.Decision | None, outcome: str, usage: dict | None, body: dict
    ) -> None:
        """Record one Decision (never the prompt or the answer) and charge House-key spending."""
        await asyncio.to_thread(self._record, tenant, decision, outcome, usage, body)

    def _record(
        self, tenant: P.Tenant, decision: P.Decision | None, outcome: str, usage: dict | None, body: dict
    ) -> None:
        info = tenant.info
        reported = _number((usage or {}).get("cost"))
        if decision is not None:
            est_in, est_out = P.estimate_tokens(body, decision.length)
            tokens_in = int(_number((usage or {}).get("prompt_tokens")) or est_in)
            tokens_out = int(_number((usage or {}).get("completion_tokens")) or est_out)
            cost = reported
            if cost is None and outcome == "answered":
                cost = decision.est_cost_usd
            row = decision_row(
                decision,
                project_id=info["project_id"],
                token_id=info.get("token_id"),
                created_at=iso(),
                tokens=(tokens_in, tokens_out),
                cost=cost,
                metric=tenant.settings.metric,
                outcome=outcome,
                via_house=bool(info.get("via_house")),
                grade=self.grade(decision, tenant.settings.planning_mode),
            )
            info["decision_id"] = self.db.run(INSERT_DECISION, row)
        else:
            cost = reported
        if info.get("via_house") and cost:
            self.db.add_house_spend(info["org_id"], float(cost))
        if time.monotonic() - self._purged_at > PURGE_EVERY_S:
            self._purged_at = time.monotonic()
            self.db.purge()


INSERT_DECISION = (
    "INSERT INTO decisions (project_id, token_id, created_at, task, difficulty, length, model, replaced_model, "
    "tokens_in, tokens_out, cost_usd, footprint, replaced_footprint, metric, fallbacks, outcome, via_house_key, grade) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


def decision_row(
    decision: P.Decision,
    *,
    project_id: int,
    token_id: int | None,
    created_at: str,
    tokens: tuple[int, int],
    cost: float | None,
    metric: str,
    outcome: str,
    via_house: bool,
    grade: str | None,
    fallbacks: int | None = None,
) -> tuple:
    """Values for INSERT_DECISION: routing facts only."""
    return (
        project_id,
        token_id,
        created_at,
        decision.task,
        decision.difficulty,
        decision.length,
        decision.model,
        decision.baseline,
        tokens[0],
        tokens[1],
        None if cost is None else float(cost),
        float(decision.impact),
        float(decision.baseline_impact),
        metric,
        len(decision.fallbacks) if fallbacks is None else fallbacks,
        outcome,
        int(via_house),
        grade,
    )


def _number(value: object) -> float | None:
    try:
        return None if value is None or isinstance(value, bool) else float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
