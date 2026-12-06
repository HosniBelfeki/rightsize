"""Demo Organization: read-only, filled with simulated traffic (no prompt text is stored).

The 120 prompts of ``data/router_eval`` are routed by the real engine (dry run), then replayed with timestamps spread
over the last 30 days to give about 1,500 Decisions. Token counts come from the Proxy's estimator plus a typical
context size, and costs from a static price guess proportional to each model's footprint.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from rightsize import config as C
from rightsize import proxy as P
from rightsize.cloud.api import DEMO_EMAIL, create_project, create_user
from rightsize.cloud.db import Database, iso, now
from rightsize.cloud.tenancy import INSERT_DECISION, CloudTenancy, decision_row

log = logging.getLogger("rightsize.cloud")

CODING_TASKS = {"coding", "reasoning", "math", "agentic", "long_context"}
# Static price guess for the replaced (largest) model, USD per token; chosen models scale with their footprint.
BASELINE_PRICE = (2.5e-6, 10e-6)
PROJECTS = [
    # name, settings, number of decisions, extra context tokens per request, keep prompt if...
    ("Support bot", {"objective": "balanced"}, 850, (300, 1500), lambda task: task not in CODING_TASKS),
    ("Coding agent", {"objective": "carbon"}, 650, (2000, 12000), lambda task: task in CODING_TASKS),
]


def demo_exists(db: Database) -> bool:
    return db.one("SELECT id FROM organizations WHERE is_demo = 1") is not None


def _prompts() -> pd.DataFrame:
    frames = [pd.read_csv(path) for path in sorted(C.ROUTER_EVAL_DIR.glob("*.csv"))]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["task", "prompt"])


def _route_prompts(engine: P.RoutingEngine, prompts: pd.DataFrame, keep, settings: P.ProxySettings) -> list[P.Decision]:
    """Route the evaluation prompts a demo Project would receive (dry run); only the Decisions are kept."""
    routed: list[P.Decision] = []
    for prompt in prompts.loc[prompts["task"].map(keep), "prompt"]:
        body = {"model": P.AUTO_MODEL, "messages": [{"role": "user", "content": prompt}]}
        try:
            routed.append(engine.decide(prompt, body, None, settings))
        except P.ProxyError:
            continue
    return routed


def _simulated_row(
    tenancy: CloudTenancy,
    rng: np.random.Generator,
    decision: P.Decision,
    project_id: int,
    created: datetime,
    context: tuple[int, int],
    settings: P.ProxySettings,
    cost_scale: float = 1.0,
) -> tuple:
    """One simulated Decision row: estimated tokens, a guessed cost, and a few failures and fallbacks."""
    tokens_in = int(rng.integers(*context)) + 20
    tokens_out = int(C.LENGTH_TOKENS[decision.length] * rng.uniform(0.3, 1.0))
    ratio = max(decision.impact / decision.baseline_impact, 0.05) if decision.baseline_impact > 0 else 1.0
    cost = (tokens_in * BASELINE_PRICE[0] + tokens_out * BASELINE_PRICE[1]) * ratio * cost_scale
    roll = rng.uniform()
    outcome = "failed" if roll < 0.01 else "answered"
    return decision_row(
        decision,
        project_id=project_id,
        token_id=None,
        created_at=iso(created),
        tokens=(tokens_in, tokens_out),
        cost=None if outcome == "failed" else round(cost, 8),
        metric=settings.metric,
        outcome=outcome,
        via_house=False,
        grade=tenancy.grade(decision, settings.planning_mode),
        fallbacks=1 if roll > 0.96 else 0,
    )


def _settings(overrides: dict) -> P.ProxySettings:
    return P.ProxySettings(objective=overrides["objective"], max_ttft=30.0)


def seed_demo(db: Database, tenancy: CloudTenancy, scale: float = 1.0, seed: int = 7) -> bool:
    """Create the demo Organization if it is missing; returns True when it was created."""
    if demo_exists(db):
        return False
    rng = np.random.default_rng(seed)
    _, org_id = create_user(db, DEMO_EMAIL, secrets.token_urlsafe(24), is_demo=True)
    prompts = _prompts()
    engine = P.RoutingEngine(P.ProxySettings(), tenancy.candidates)  # its own engine: no shared affinity
    start = now()
    for name, overrides, count, context, keep in PROJECTS:
        project_id = create_project(db, org_id, name, **overrides)
        settings = _settings(overrides)
        routed = _route_prompts(engine, prompts, keep, settings)
        if not routed:
            continue
        rows = []
        for _ in range(int(count * scale)):
            decision = routed[int(rng.integers(len(routed)))]
            # More traffic in recent days, like a growing app.
            created = start - timedelta(seconds=float(30 * 86400 * (1 - np.sqrt(rng.uniform()))))
            rows.append(_simulated_row(tenancy, rng, decision, project_id, created, context, settings))
        rows.sort(key=lambda row: row[2])  # ids follow time, so the Live view reads naturally
        db.many(INSERT_DECISION, rows)
        # Budgets chosen so the Overview shows one Project near its limit (80% banner) and one well within it.
        spent = db.month_spent(project_id)
        share = 0.84 if name == "Support bot" else 0.45
        if spent > 0:
            db.run("UPDATE projects SET monthly_budget_usd = ? WHERE id = ?", (round(spent / share, 2), project_id))
    total = db.one(
        "SELECT COUNT(*) AS n FROM decisions d JOIN projects p ON p.id = d.project_id WHERE p.org_id = ?", (org_id,)
    )["n"]
    log.info("Seeded the demo Organization with %d simulated decisions", total)
    return True


class DemoTicker:
    """Keeps the demo Organization's Live Decisions moving: one simulated Decision every few seconds.

    The prompts are routed once (on the first tick) and replayed afterwards, so a tick is a single insert. Ticker rows
    cost a hundredth of a seeded row, so the demo budgets stay roughly where the seed put them (Support bot keeps its
    80% banner for many hours), and nothing is charged to the House key.
    """

    COST_SCALE = 0.01
    INTERVAL_S = (3.0, 6.0)

    def __init__(self, db: Database, tenancy: CloudTenancy, seed: int | None = None):
        self.db, self.tenancy = db, tenancy
        self.rng = np.random.default_rng(seed)
        self._projects: list[tuple[int, list[P.Decision], tuple[int, int], P.ProxySettings]] | None = None

    def _prepare(self) -> None:
        demo = self.db.one("SELECT id FROM organizations WHERE is_demo = 1")
        if demo is None:
            return
        rows = {
            r["name"]: r["id"] for r in self.db.all("SELECT id, name FROM projects WHERE org_id = ?", (demo["id"],))
        }
        engine = P.RoutingEngine(P.ProxySettings(), self.tenancy.candidates)
        prompts = _prompts()
        projects = []
        for name, overrides, _, context, keep in PROJECTS:
            if name in rows:
                settings = _settings(overrides)
                routed = _route_prompts(engine, prompts, keep, settings)
                if routed:
                    projects.append((rows[name], routed, context, settings))
        self._projects = projects

    def tick(self) -> int | None:
        """Record one simulated Decision in a random demo Project; returns its id (None without a demo)."""
        if not self._projects:
            self._prepare()
        if not self._projects:
            return None
        project_id, routed, context, settings = self._projects[int(self.rng.integers(len(self._projects)))]
        decision = routed[int(self.rng.integers(len(routed)))]
        row = _simulated_row(
            self.tenancy, self.rng, decision, project_id, now(), context, settings, cost_scale=self.COST_SCALE
        )
        return self.db.run(INSERT_DECISION, row)

    async def run(self) -> None:
        """Tick forever with random jitter; cancel the task to stop."""
        while True:
            await asyncio.sleep(float(self.rng.uniform(*self.INTERVAL_S)))
            try:
                await asyncio.to_thread(self.tick)
            except Exception:  # never let the ticker die on a transient error
                log.exception("demo ticker failed")
