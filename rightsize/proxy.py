"""Routing proxy, OpenAI- and Anthropic-compatible: RightSize applied to live requests.

Point any OpenAI client (``/v1/chat/completions``) or Anthropic client such as Claude Code (``/v1/messages``) at the
proxy and ask for the model ``rightsize/auto``. For each request the proxy detects the task, difficulty and expected
answer length, picks the lowest-footprint model that meets the quality floor for that difficulty, and either answers
with the decision (dry run) or forwards the request to that model (forward mode).

Forward mode sends requests to an upstream that speaks both formats, by default Vercel AI Gateway
(https://ai-gateway.vercel.sh/v1), which serves models from many providers behind one API key. The proxy only routes
to models the upstream lists in ``GET /v1/models``. Only the model is changed: tools, streaming and every other
field pass through.

Security and privacy:

* the upstream key is read from the environment (``AI_GATEWAY_API_KEY``) and is never logged or returned;
* the proxy can require its own access token (``RIGHTSIZE_PROXY_TOKEN``), checked in constant time;
* prompts are never logged or stored; only the routing decision is counted;
* request bodies are capped (8 MB by default) and upstream calls have a timeout;
* an optional spending cap (``RIGHTSIZE_BUDGET_USD``) stops forwarding once the cost reported by the upstream reaches it.

Cost: the challenge dataset has no prices, so a carbon-only choice can pick an expensive model. In forward mode the proxy
reads each model's token prices from the upstream catalogue and, with the default ``balanced`` objective, weighs the
estimated dollar cost of the request against its carbon footprint. Quality and latency limits are applied first.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import time
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from typing import Protocol

import httpx
import pandas as pd
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from rightsize import __version__, service
from rightsize import config as C
from rightsize import optimizer as O
from rightsize import router as R

log = logging.getLogger("rightsize.proxy")

AUTO_MODEL = "rightsize/auto"
MODEL_PREFIX = "rightsize/"
DEFAULT_UPSTREAM = "https://ai-gateway.vercel.sh/v1"
# Coding agents resend the whole conversation and tool definitions on every step, so bodies can reach megabytes.
DEFAULT_MAX_BODY_MB = 8.0
MODEL_LIST_TTL_S = 3600
# Below this output limit, a model that thinks before answering can spend the whole budget on hidden reasoning and
# return an empty reply, so such models are skipped.
THINKING_MIN_TOKENS = 1024
# The dataset's time to first answer token includes the thinking phase: above this, a model is treated as thinking.
THINKING_TTFT_S = 5.0
# When the upstream refuses a model (blocked in the region, missing, rate-limited or down), try the next-greenest model
# that meets the floor. Models refused for access reasons are skipped for a while, once another model has succeeded.
MAX_FALLBACKS = 2
# 410 Gone: the provider retired the model.
FALLBACK_STATUS = {400, 403, 404, 410, 429, 500, 502, 503}
COOLDOWN_STATUS = {400, 403, 404, 410}
# Answer lengths do not all end on the same day (Extra Long rows stop months before the others). Data this much older
# than the freshest snapshot still lists models the upstream has since retired, so the nearest current length is used.
STALE_SNAPSHOT_DAYS = 30
ANTHROPIC_VERSION = "2023-06-01"
# The two request formats the proxy speaks, and where each goes upstream.
OPENAI, ANTHROPIC = "openai", "anthropic"
UPSTREAM_PATHS = {OPENAI: "/chat/completions", ANTHROPIC: "/messages"}
# Anthropic error types by HTTP status (https://docs.anthropic.com/en/api/errors).
ANTHROPIC_ERRORS = {
    400: "invalid_request_error",
    401: "authentication_error",
    402: "billing_error",
    403: "permission_error",
    404: "not_found_error",
    413: "request_too_large",
    422: "invalid_request_error",
    429: "rate_limit_error",
    529: "overloaded_error",
}
# Coding agents and SDKs, recognised from the User-Agent header (most specific first).
CLIENTS = (
    ("claude-cli", "claude-code"),
    ("claude-code", "claude-code"),
    ("opencode", "opencode"),
    ("cursor", "cursor"),
    ("cline", "cline"),
    ("roo", "roo-code"),
    ("continue", "continue"),
    ("aider", "aider"),
    ("anthropic", "anthropic-sdk"),
    ("openai", "openai-sdk"),
    ("ai-sdk", "vercel-ai-sdk"),
    ("langchain", "langchain"),
    ("curl", "curl"),
    ("python-httpx", "python"),
    ("python-requests", "python"),
    ("node", "node"),
)
_REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.DOTALL)
COOLDOWN_S = 3600
OBJECTIVES = ("balanced", "carbon", "cost")
CHARS_PER_TOKEN = 4  # rough size of a token, used to estimate the input tokens of a request
# A conversation keeps its model while it still qualifies: switching mid-session loses the provider's prompt cache,
# which makes every following step of a coding agent more expensive.
AFFINITY_TTL_S = 1800
# Dataset company -> model creator slug used by gateways ("creator/model").
CREATORS = {
    "OpenAI": "openai",
    "Anthropic": "anthropic",
    "Google": "google",
    "Meta": "meta",
    "Mistral AI": "mistral",
    "DeepSeek": "deepseek",
    "xAI": "xai",
    "Moonshot": "moonshotai",
}
_DATE_SUFFIX = re.compile(r"-(?:\d{4}-\d{2}-\d{2}|\d{8}|\d{4})$")


class ProxyError(Exception):
    """An error returned to the client in the OpenAI error format."""

    def __init__(self, status: int, message: str, kind: str = "invalid_request_error", code: str | None = None):
        super().__init__(message)
        self.status, self.message, self.kind, self.code = status, message, kind, code


def _error_response(exc: ProxyError, anthropic: bool = False) -> JSONResponse:
    """The error in the client's format: OpenAI (default) or Anthropic, for requests to /v1/messages."""
    if anthropic:
        kind = ANTHROPIC_ERRORS.get(exc.status, "api_error")
        return JSONResponse({"type": "error", "error": {"type": kind, "message": exc.message}}, status_code=exc.status)
    return JSONResponse({"error": {"message": exc.message, "type": exc.kind, "code": exc.code}}, status_code=exc.status)


def client_name(user_agent: str | None) -> str:
    """Short name of the calling agent or SDK, from its User-Agent ("other" when unknown)."""
    agent = (user_agent or "").lower()
    return next((name for marker, name in CLIENTS if marker in agent), "other" if agent else "unknown")


def reported_cost(event: object) -> float | None:
    """Dollar cost an upstream reports in a response or stream event (Vercel AI Gateway: OpenAI ``usage.cost``,
    Anthropic ``provider_metadata.gateway.cost``)."""
    if not isinstance(event, dict):
        return None
    usage, meta = event.get("usage"), event.get("provider_metadata")
    gateway = meta.get("gateway") if isinstance(meta, dict) else None
    values = [usage.get("cost") if isinstance(usage, dict) else None]
    values.append(gateway.get("cost") if isinstance(gateway, dict) else None)
    for value in values:
        try:
            if value is not None:
                return float(value)
        except (TypeError, ValueError):
            continue
    return None


@dataclass
class ProxySettings:
    """Proxy configuration, normally read from environment variables (see ``from_env``)."""

    mode: str = "dry-run"
    upstream_url: str = DEFAULT_UPSTREAM
    upstream_key: str | None = field(default=None, repr=False)
    access_token: str | None = field(default=None, repr=False)
    metric: str = "carbon"
    planning_mode: str = "robust"
    max_ttft: float | None = C.DEFAULT_MAX_TTFT
    timeout_s: float = 120.0
    send_reasoning_effort: bool = True
    max_body_mb: float = DEFAULT_MAX_BODY_MB
    objective: str = "balanced"
    budget_usd: float | None = None
    quality_floor: float | None = None

    def __post_init__(self) -> None:
        if self.mode not in {"dry-run", "forward"}:
            raise ValueError("mode must be 'dry-run' or 'forward'")
        if self.mode == "forward" and not self.upstream_key:
            raise ValueError("forward mode needs an upstream key (set AI_GATEWAY_API_KEY)")
        if self.metric not in C.IMPACTS:
            raise ValueError(f"metric must be one of {list(C.IMPACTS)}")
        if self.planning_mode not in O.MODES:
            raise ValueError(f"planning mode must be one of {list(O.MODES)}")
        if self.max_body_mb <= 0:
            raise ValueError("max_body_mb must be positive")
        if self.objective not in OBJECTIVES:
            raise ValueError(f"objective must be one of {list(OBJECTIVES)}")
        if self.budget_usd is not None and self.budget_usd <= 0:
            raise ValueError("budget_usd must be positive")
        if self.quality_floor is not None and not 0 < self.quality_floor <= 1:
            raise ValueError("quality_floor must be between 0 and 1")
        self.upstream_url = self.upstream_url.rstrip("/")

    @property
    def max_body_bytes(self) -> int:
        return int(self.max_body_mb * 1_000_000)

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> ProxySettings:
        """Build settings from environment variables.

        ``AI_GATEWAY_API_KEY`` (upstream key), ``RIGHTSIZE_PROXY_MODE`` (``dry-run`` or ``forward``; default: forward
        when a key is set), ``RIGHTSIZE_UPSTREAM_URL``, ``RIGHTSIZE_PROXY_TOKEN``, ``RIGHTSIZE_METRIC``,
        ``RIGHTSIZE_PLANNING_MODE``, ``RIGHTSIZE_MAX_TTFT`` (0 = no cap), ``RIGHTSIZE_TIMEOUT_S`` and
        ``RIGHTSIZE_MAX_BODY_MB``, ``RIGHTSIZE_OBJECTIVE`` (``balanced``, ``carbon`` or ``cost``),
        ``RIGHTSIZE_BUDGET_USD`` and ``RIGHTSIZE_QUALITY_FLOOR`` (overrides the difficulty-based floor).
        """
        env = dict(os.environ) if env is None else env
        key = env.get("AI_GATEWAY_API_KEY") or None
        max_ttft = float(env.get("RIGHTSIZE_MAX_TTFT", C.DEFAULT_MAX_TTFT))
        return cls(
            mode=env.get("RIGHTSIZE_PROXY_MODE") or ("forward" if key else "dry-run"),
            upstream_url=env.get("RIGHTSIZE_UPSTREAM_URL", DEFAULT_UPSTREAM),
            upstream_key=key,
            access_token=env.get("RIGHTSIZE_PROXY_TOKEN") or None,
            metric=env.get("RIGHTSIZE_METRIC", "carbon"),
            planning_mode=env.get("RIGHTSIZE_PLANNING_MODE", "robust"),
            max_ttft=None if max_ttft <= 0 else max_ttft,
            timeout_s=float(env.get("RIGHTSIZE_TIMEOUT_S", 120)),
            max_body_mb=float(env.get("RIGHTSIZE_MAX_BODY_MB", DEFAULT_MAX_BODY_MB)),
            objective=env.get("RIGHTSIZE_OBJECTIVE", "balanced"),
            budget_usd=float(env["RIGHTSIZE_BUDGET_USD"]) if env.get("RIGHTSIZE_BUDGET_USD") else None,
            quality_floor=float(env["RIGHTSIZE_QUALITY_FLOOR"]) if env.get("RIGHTSIZE_QUALITY_FLOOR") else None,
        )


# ----------------------------------------------------------------------------------------------------------------------
# Model mapping and routing decisions
# ----------------------------------------------------------------------------------------------------------------------
def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(text).lower())


def map_to_upstream(cand: pd.DataFrame, upstream_ids: list[str]) -> dict[str, str]:
    """Map dataset model names to upstream model IDs ("creator/model"); models without a match are left out.

    Matches on the dataset's API ID without its date suffix ("gpt-5-mini-2025-08-07" -> "gpt-5-mini"), then on the
    base model name, comparing letters and digits only. A match with the same creator is preferred.
    """
    by_creator: dict[tuple[str, str], str] = {}
    by_name: dict[str, str] = {}
    for gid in upstream_ids:
        creator, _, name = gid.partition("/")
        if not name:
            continue
        by_creator.setdefault((creator.lower(), _norm(name)), gid)
        by_name.setdefault(_norm(name), gid)
    mapping: dict[str, str] = {}
    for _, row in cand.iterrows():
        creator = CREATORS.get(row.get(C.COMPANY, ""), "")
        keys = [_DATE_SUFFIX.sub("", str(row.get(C.API_ID, ""))), str(row.get("base_model", row[C.MODEL]))]
        for key in keys:
            name = _norm(key)
            gid = by_creator.get((creator, name)) or by_name.get(name)
            if name and gid:
                mapping[row[C.MODEL]] = gid
                break
    return mapping


def _length_from_request(body: dict, fallback: str) -> str:
    """Answer length category from max_tokens / max_completion_tokens when the client sets one."""
    limit = body.get("max_completion_tokens") or body.get("max_tokens")
    if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
        return fallback
    for length in C.LENGTH_ORDER:
        if limit <= C.LENGTH_TOKENS[length] * 1.2:
            return length
    return C.LENGTH_ORDER[-1]


def parse_prices(models: list[dict]) -> dict[str, tuple[float, float]]:
    """Per-token (input, output) prices in USD from an upstream catalogue; models without both prices are left out."""
    prices: dict[str, tuple[float, float]] = {}
    for model in models:
        pricing = model.get("pricing") if isinstance(model, dict) else None
        if not isinstance(pricing, dict) or not model.get("id"):
            continue
        try:
            price_in, price_out = float(pricing["input"]), float(pricing["output"])
        except (KeyError, TypeError, ValueError):
            continue
        if price_in >= 0 and price_out >= 0:
            prices[model["id"]] = (price_in, price_out)
    return prices


def estimate_tokens(body: dict, length: str) -> tuple[int, int]:
    """Rough (input, output) token counts of a request: its system prompt, messages and tools, and the expected answer
    length. Anthropic requests carry the system prompt outside the messages."""
    return input_tokens(body), C.LENGTH_TOKENS[length]


def input_tokens(body: dict) -> int:
    """Rough input token count of a request (about four characters per token)."""
    parts = [body.get("system", ""), body.get("messages", []), body.get("tools", [])]
    return max(1, len(json.dumps(parts, ensure_ascii=False)) // CHARS_PER_TOKEN)


def _content_text(content: object) -> str:
    """Text of a message content: a string, or the text blocks of a list (tool calls and results are left out)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    return ""


def session_key(messages: list, system: object = None) -> str | None:
    """Stable identifier of a conversation: a hash of its system prompt and first user message (never stored as text).

    ``system`` is the top-level system prompt of Anthropic requests; OpenAI requests carry it as a message.
    """

    def text_of(message: dict) -> str:
        content = message.get("content")
        if isinstance(content, list):
            return " ".join(p.get("text", "") for p in content if isinstance(p, dict))
        return content if isinstance(content, str) else ""

    system = _content_text(system) if system else ""
    system = system or next((text_of(m) for m in messages if isinstance(m, dict) and m.get("role") == "system"), "")
    first_user = next((text_of(m) for m in messages if isinstance(m, dict) and m.get("role") == "user"), None)
    if first_user is None:
        return None
    return hashlib.sha256(f"{system[:4000]}\x00{first_user[:4000]}".encode()).hexdigest()[:24]


def _token_limit(body: dict) -> int | None:
    limit = body.get("max_completion_tokens") or body.get("max_tokens")
    if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0:
        return limit
    return None


def thinking_models(cand: pd.DataFrame) -> pd.Series:
    """Models that think before answering: flagged as reasoning models, or slow to their first answer token."""
    flagged = cand["is_reasoning"].astype(bool) if "is_reasoning" in cand else False
    return flagged | (cand[C.TTFT] >= THINKING_TTFT_S)


def _prompt_text(messages: list) -> str:
    """Text of the latest request a person wrote, used to detect the task and difficulty.

    Coding agents add messages that are not the person's request: tool results (Anthropic ``tool_result`` blocks,
    OpenAI ``tool`` messages) and ``<system-reminder>`` notes. Those are skipped, so every step of an agent's work is
    routed on the request that started it. Falls back to the text of every message.
    """

    def text_of(message: dict) -> str:
        return _REMINDER.sub(" ", _content_text(message.get("content"))).strip()

    for message in reversed(messages):
        if isinstance(message, dict) and message.get("role") == "user":
            text = text_of(message)
            if text:
                return text
    return " ".join(text_of(m) for m in messages if isinstance(m, dict)).strip()


@dataclass
class Decision:
    task: str
    difficulty: str
    length: str
    quality_floor: float
    model: str
    baseline: str
    upstream_model: str | None
    effort: str | None
    impact: float
    baseline_impact: float
    quality_kept: float
    matched: list[str]
    alternatives: list[dict] = field(default_factory=list)
    fallbacks: list[str] = field(default_factory=list)
    objective: str = "carbon"
    est_cost_usd: float | None = None
    baseline_cost_usd: float | None = None
    session: str | None = None
    sticky: bool = False
    # Per-query footprint of the chosen model and of the baseline on every metric: {"carbon": ..., "energy": ...}.
    impacts: dict[str, float] = field(default_factory=dict)
    baseline_impacts: dict[str, float] = field(default_factory=dict)
    requested_length: str | None = None

    def switch_to(self, alternative: dict, failed: list[str]) -> Decision:
        """The same decision served by the next-greenest qualifying model."""
        return replace(self, alternatives=[], fallbacks=list(failed), **alternative)

    @property
    def savings(self) -> float:
        return 1 - self.impact / self.baseline_impact if self.baseline_impact > 0 else 0.0

    @property
    def cost_savings(self) -> float | None:
        if self.est_cost_usd is None or not self.baseline_cost_usd:
            return None
        return 1 - self.est_cost_usd / self.baseline_cost_usd

    def metadata(self, metric: str) -> dict:
        return {
            "task": self.task,
            "difficulty": self.difficulty,
            "answer_length": self.length,
            "quality_floor_pct": round(self.quality_floor * 100),
            "model": self.model,
            "upstream_model": self.upstream_model,
            "instead_of": self.baseline,
            "quality_kept_pct": round(self.quality_kept * 100, 1),
            "savings_pct": round(self.savings * 100, 1),
            "impact_per_query": round(self.impact, 5),
            "baseline_impact_per_query": round(self.baseline_impact, 5),
            "unit": C.IMPACTS[metric]["unit"],
            "matched": self.matched,
            "fallbacks": self.fallbacks,
            "objective": self.objective,
            "est_cost_usd": None if self.est_cost_usd is None else round(self.est_cost_usd, 6),
            "baseline_est_cost_usd": None if self.baseline_cost_usd is None else round(self.baseline_cost_usd, 6),
            "cost_savings_pct": None if self.cost_savings is None else round(self.cost_savings * 100, 1),
            "session_affinity": self.sticky,
            "requested_length": self.requested_length or self.length,
            "footprint": {
                name: {
                    "unit": C.IMPACTS[name]["unit"],
                    "model": round(self.impacts[name], 5),
                    "baseline": round(self.baseline_impacts.get(name, float("nan")), 5),
                }
                for name in C.IMPACTS
                if name in self.impacts
            },
        }

    def headers(self) -> dict[str, str]:
        return {
            "X-RightSize-Task": self.task,
            "X-RightSize-Difficulty": self.difficulty,
            "X-RightSize-Model": self.model,
            "X-RightSize-Savings-Pct": f"{self.savings * 100:.1f}",
            **({"X-RightSize-Est-Cost-USD": f"{self.est_cost_usd:.6f}"} if self.est_cost_usd is not None else {}),
        }


class RoutingEngine:
    """Turns a request into a routing decision, using the latest snapshot and, in forward mode, the upstream catalogue."""

    def __init__(self, settings: ProxySettings, candidates_fn: Callable[[str], pd.DataFrame] | None = None):
        self.settings = settings
        self._candidates_fn = candidates_fn or service.latest_candidates
        self._candidates: dict[str, pd.DataFrame] = {}
        self._data_length: dict[str, str] = {}
        self._mapping: dict[str, str] | None = None
        self._mapping_at = 0.0
        self._cooldown: dict[str, float] = {}
        self._prices: dict[str, tuple[float, float]] = {}
        self._affinity: dict[str, tuple[str, float]] = {}
        self.refresh_lock = asyncio.Lock()  # concurrent first requests fetch the upstream catalogue once

    def remember(self, session: str | None, model: str) -> None:
        """Keep ``model`` for this conversation (see AFFINITY_TTL_S)."""
        if session:
            self._affinity[session] = (model, time.monotonic() + AFFINITY_TTL_S)
            if len(self._affinity) > 10_000:  # bound memory: drop expired entries
                now = time.monotonic()
                self._affinity = {k: v for k, v in self._affinity.items() if v[1] > now}

    def preferred(self, session: str | None) -> str | None:
        entry = self._affinity.get(session) if session else None
        return entry[0] if entry and entry[1] > time.monotonic() else None

    def cool_down(self, model: str) -> None:
        """Skip a model the upstream refused, for COOLDOWN_S seconds."""
        self._cooldown[model] = time.monotonic() + COOLDOWN_S
        log.warning("model=%s refused upstream; skipped for %d minutes", model, COOLDOWN_S // 60)

    def cooling(self) -> set[str]:
        now = time.monotonic()
        return {model for model, until in self._cooldown.items() if until > now}

    def candidates(self, length: str) -> pd.DataFrame:
        if length not in self._candidates:
            try:
                self._candidates[length] = self._candidates_fn(length)
            except ValueError:  # the dataset has no rows for this answer length
                self._candidates[length] = pd.DataFrame()
        return self._candidates[length]

    def data_length(self, length: str) -> str:
        """The answer length whose snapshot routes a request: ``length`` itself, unless its data is missing or more than
        STALE_SNAPSHOT_DAYS older than the freshest snapshot. Then the nearest length with current data is used (a
        longer one on ties), so a request is never routed on a catalogue of models the providers have since retired.
        """
        if length in self._data_length:
            return self._data_length[length]

        def snapshot_date(name: str) -> pd.Timestamp | None:
            """Latest snapshot date; None without data, NaT when the frame carries no date (treated as current)."""
            cand = self.candidates(name)
            if cand.empty:
                return None
            return pd.Timestamp(cand[C.DATE].max()) if C.DATE in cand else pd.NaT

        dates = {name: snapshot_date(name) for name in C.LENGTH_ORDER}
        known = [d for d in dates.values() if d is not None and not pd.isna(d)]
        newest = max(known) if known else None

        def current(name: str) -> bool:
            date = dates.get(name)
            if date is None:
                return False
            return pd.isna(date) or newest is None or (newest - date).days <= STALE_SNAPSHOT_DAYS

        chosen = length
        if not current(length):
            index = C.LENGTH_ORDER.index(length)
            usable = [name for name in C.LENGTH_ORDER if current(name)]
            usable.sort(key=lambda name: (abs(C.LENGTH_ORDER.index(name) - index), -C.LENGTH_ORDER.index(name)))
            if usable:
                chosen = usable[0]
                latest = dates.get(length)
                log.info(
                    "%s answers have no current snapshot (latest: %s); routing them with %s data",
                    length,
                    latest.date() if latest is not None else "none",
                    chosen,
                )
        self._data_length[length] = chosen
        return chosen

    def set_upstream_models(
        self, upstream_ids: list[str], prices: dict[str, tuple[float, float]] | None = None
    ) -> None:
        cand = self.candidates(C.DEFAULT_LENGTH)
        self._mapping = map_to_upstream(cand, upstream_ids)
        self._prices = prices or {}
        self._mapping_at = time.monotonic()
        log.info("Upstream serves %d of the %d dataset models", len(self._mapping), cand[C.MODEL].nunique())

    def mapping_is_fresh(self) -> bool:
        return self._mapping is not None and time.monotonic() - self._mapping_at < MODEL_LIST_TTL_S

    @property
    def mapping(self) -> dict[str, str] | None:
        return self._mapping

    def decide(
        self,
        prompt: str,
        body: dict,
        forced_task: str | None = None,
        settings: ProxySettings | None = None,
        scope: str | None = None,
    ) -> Decision:
        """Route one request. ``settings`` overrides the engine's own (one engine can serve several RightSize Cloud
        Projects that share an Upstream) and ``scope`` keeps their session-affinity keys apart."""
        settings = settings or self.settings
        route = R.route(prompt)
        task = forced_task or route.task
        requested_length = _length_from_request(body, route.length)
        length = self.data_length(requested_length)
        cand = self.candidates(length)
        if cand.empty:
            raise ProxyError(503, f"No snapshot data for {length} answers.", "server_error")
        if settings.mode == "forward":
            if not self._mapping:
                raise ProxyError(502, "No model of the dataset is available upstream.", "upstream_error")
            cand = cand[cand[C.MODEL].isin(self._mapping) & ~cand[C.MODEL].isin(self.cooling())]
        limit = _token_limit(body)
        if limit is not None and limit < THINKING_MIN_TOKENS:
            cand = cand[~thinking_models(cand)]
        floor = settings.quality_floor or route.quality_floor
        constraints = O.Constraints(quality_floor=floor, max_ttft=settings.max_ttft)
        rec = O.recommend(cand, task, constraints, settings.metric, settings.planning_mode)
        if rec.choice is None:
            raise ProxyError(422, "No available model meets the quality floor and latency limit for this request.")

        mapping = self._mapping or {}
        feasible = rec.ranked[rec.ranked["feasible"]].copy()
        tokens_in, tokens_out = estimate_tokens(body, length)

        def cost_of(model: str) -> float:
            price = self._prices.get(mapping.get(model, ""))
            return float("nan") if price is None else tokens_in * price[0] + tokens_out * price[1]

        feasible["est_cost"] = feasible[C.MODEL].map(cost_of)
        baseline_cost = cost_of(rec.baseline[C.MODEL])
        objective = settings.objective
        if objective != "carbon" and feasible["est_cost"].notna().any():
            if pd.isna(baseline_cost) or baseline_cost <= 0:
                baseline_cost = float(feasible["est_cost"].median())
            base_impact = float(rec.baseline["impact"]) or 1.0
            if objective == "cost":
                feasible["score"] = feasible["est_cost"]
            else:
                feasible["score"] = feasible["impact"] / base_impact + feasible["est_cost"] / baseline_cost
            feasible = feasible.sort_values(["score", "impact"], na_position="last")
        else:
            objective = "carbon"  # no prices (dry run, or the upstream publishes none): rank by footprint only
        session = session_key(body.get("messages", []), body.get("system"))
        if session and scope:
            session = f"{scope}:{session}"
        keep = self.preferred(session)
        sticky = keep is not None and keep in set(feasible[C.MODEL])
        if sticky:
            feasible = pd.concat([feasible[feasible[C.MODEL] == keep], feasible[feasible[C.MODEL] != keep]])
        choice = feasible.iloc[0]
        self.remember(session, choice[C.MODEL])

        def effort_of(row: pd.Series) -> str | None:
            return row.get("effort") if isinstance(row.get("effort"), str) else None

        def as_cost(value: float) -> float | None:
            return None if pd.isna(value) else float(value)

        def footprint(row: pd.Series) -> dict[str, float]:
            """Per-query carbon, energy and water of one model, in the configured planning mode."""
            frame = row.to_frame().T
            try:
                return {name: float(O.impact(frame, name, settings.planning_mode).iloc[0]) for name in C.IMPACTS}
            except (KeyError, TypeError, ValueError):
                return {}

        alternatives = [
            {
                "model": row[C.MODEL],
                "upstream_model": mapping.get(row[C.MODEL]),
                "effort": effort_of(row),
                "impact": float(row["impact"]),
                "quality_kept": float(row["quality_vs_best"]),
                "est_cost_usd": as_cost(row["est_cost"]),
                "impacts": footprint(row),
            }
            for _, row in feasible.iloc[1 : 1 + MAX_FALLBACKS].iterrows()
        ]
        return Decision(
            task=task,
            difficulty=route.difficulty,
            length=length,
            quality_floor=floor,
            model=choice[C.MODEL],
            baseline=rec.baseline[C.MODEL],
            upstream_model=mapping.get(choice[C.MODEL]),
            effort=effort_of(choice),
            impact=float(choice["impact"]),
            baseline_impact=float(rec.baseline["impact"]),
            quality_kept=float(choice["quality_vs_best"]),
            matched=[w for words in route.matches.values() for w in words][:8],
            alternatives=alternatives,
            objective=objective,
            est_cost_usd=as_cost(choice["est_cost"]),
            baseline_cost_usd=as_cost(baseline_cost),
            session=session,
            sticky=sticky,
            impacts=footprint(choice),
            baseline_impacts=footprint(rec.baseline),
            requested_length=requested_length,
        )


@dataclass
class Stats:
    """Counters for /stats. Only routing decisions are counted; prompts are never stored."""

    started: float = field(default_factory=time.time)
    requests: int = 0
    routed: int = 0
    passthrough: int = 0
    impact: float = 0.0
    baseline_impact: float = 0.0
    by_task: Counter = field(default_factory=Counter)
    by_model: Counter = field(default_factory=Counter)
    cost_usd: float = 0.0
    cost_reports: int = 0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    async def add_cost(self, event: object) -> float | None:
        """Add the cost an upstream reports in a response or stream event (see ``reported_cost``); returns it."""
        cost = reported_cost(event)
        if cost is None:
            return None
        async with self.lock:
            self.cost_usd += cost
            self.cost_reports += 1
        return cost

    async def record(self, decision: Decision | None) -> None:
        async with self.lock:
            self.requests += 1
            if decision is None:
                self.passthrough += 1
                return
            self.routed += 1
            self.impact += decision.impact
            self.baseline_impact += decision.baseline_impact
            self.by_task[decision.task] += 1
            self.by_model[decision.model] += 1

    def summary(self, settings: ProxySettings) -> dict:
        saved = self.baseline_impact - self.impact
        return {
            "mode": settings.mode,
            "metric": settings.metric,
            "unit": C.IMPACTS[settings.metric]["unit"],
            "uptime_s": round(time.time() - self.started),
            "requests": self.requests,
            "routed": self.routed,
            "passthrough": self.passthrough,
            "impact": round(self.impact, 4),
            "baseline_impact": round(self.baseline_impact, 4),
            "saved": round(saved, 4),
            "saved_pct": round(saved / self.baseline_impact * 100, 1) if self.baseline_impact > 0 else 0.0,
            "by_task": dict(self.by_task),
            "by_model": dict(self.by_model.most_common()),
            "objective": settings.objective,
            "cost_usd": round(self.cost_usd, 6),
            "cost_reports": self.cost_reports,
            "budget_usd": settings.budget_usd,
        }


# ----------------------------------------------------------------------------------------------------------------------
# Application
# ----------------------------------------------------------------------------------------------------------------------
@dataclass
class Tenant:
    """Whom a request is served for: the settings, engine and counters to use, and where to report the outcome.

    Self-hosted, one Tenant serves every request. On RightSize Cloud a Tenancy builds one per request from the
    Access token (see ``rightsize.cloud``).
    """

    settings: ProxySettings
    engine: RoutingEngine
    stats: Stats
    scope: str | None = None  # keeps session-affinity keys of different Projects apart
    note: str | None = None  # why the request is answered as a dry run, shown in the reply
    # Called once per request with (tenant, decision, outcome, upstream usage, request body); never stores the body.
    on_done: Callable[[Tenant, Decision | None, str, dict | None, dict], Awaitable[None]] | None = None
    info: dict = field(default_factory=dict)  # free space for the Tenancy


class Tenancy(Protocol):
    """Per-request settings resolver used by RightSize Cloud (Self-hosted deployments have none)."""

    async def resolve(self, request: Request) -> Tenant:
        """Authenticate the request and return its Tenant; raise ProxyError (401, 402...) to refuse it."""
        ...

    async def stats(self, tenant: Tenant) -> dict:
        """Figures for ``/stats``."""
        ...


def create_app(
    settings: ProxySettings | None = None,
    candidates_fn: Callable[[str], pd.DataFrame] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    usage_sink: Callable[[dict], object] | None = None,
    tenancy: Tenancy | None = None,
) -> FastAPI:
    """Build the proxy application. ``candidates_fn`` and ``transport`` exist so tests run without data or network.

    ``usage_sink`` receives one event per answered request (see ``usage_event``: routing decision, status, latency,
    tokens, reported cost; never the prompt or the answer). It may be a function or a coroutine function.
    ``tenancy`` makes the proxy multi-tenant (RightSize Cloud).
    """
    settings = settings or ProxySettings.from_env()
    engine = RoutingEngine(settings, candidates_fn)
    stats = Stats()
    local = Tenant(settings, engine, stats)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with httpx.AsyncClient(timeout=settings.timeout_s, transport=transport) as client:
            app.state.client = client
            yield

    app = FastAPI(title="RightSize routing proxy", version=__version__, lifespan=lifespan)
    app.state.engine, app.state.stats, app.state.settings = engine, stats, settings

    def check_auth(request: Request) -> None:
        """Require the proxy token when one is set: ``Authorization: Bearer`` (OpenAI clients) or ``x-api-key``
        (Anthropic clients such as Claude Code with ANTHROPIC_API_KEY)."""
        if not settings.access_token:
            return
        header = request.headers.get("authorization", "")
        token = header[7:] if header.lower().startswith("bearer ") else request.headers.get("x-api-key", "")
        if not hmac.compare_digest(token.encode(), settings.access_token.encode()):
            raise ProxyError(401, "Invalid or missing proxy token.", "authentication_error", "invalid_api_key")

    async def resolve(request: Request) -> Tenant:
        if tenancy is not None:
            return await tenancy.resolve(request)
        check_auth(request)
        return local

    def check_budget(tenant: Tenant) -> None:
        cap, spent = tenant.settings.budget_usd, tenant.stats.cost_usd
        if cap is not None and spent >= cap:
            raise ProxyError(
                402,
                f"Spending cap of ${cap:.2f} reached (${spent:.4f} spent since start). "
                "Raise RIGHTSIZE_BUDGET_USD or restart the proxy.",
                "insufficient_quota",
                "budget_exceeded",
            )

    def upstream_headers(s: ProxySettings, request: Request | None = None, api: str = OPENAI) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {s.upstream_key}", "Content-Type": "application/json"}
        if api == ANTHROPIC:
            incoming = request.headers if request is not None else {}
            headers["anthropic-version"] = incoming.get("anthropic-version") or ANTHROPIC_VERSION
            if incoming.get("anthropic-beta"):
                headers["anthropic-beta"] = incoming["anthropic-beta"]
        return headers

    async def refresh_upstream_models(tenant: Tenant, client: httpx.AsyncClient) -> None:
        if tenant.engine.mapping_is_fresh():
            return
        async with tenant.engine.refresh_lock:
            if tenant.engine.mapping_is_fresh():
                return
            await _fetch_upstream_models(tenant, client)

    async def _fetch_upstream_models(tenant: Tenant, client: httpx.AsyncClient) -> None:
        s = tenant.settings
        try:
            response = await client.get(f"{s.upstream_url}/models", headers=upstream_headers(s))
        except httpx.HTTPError as exc:
            raise ProxyError(502, f"Could not list upstream models ({type(exc).__name__}).", "upstream_error") from exc
        if response.status_code != 200:
            raise ProxyError(502, f"Upstream model list failed with HTTP {response.status_code}.", "upstream_error")
        models = [m for m in response.json().get("data", []) if isinstance(m, dict) and m.get("id")]
        tenant.engine.set_upstream_models([m["id"] for m in models], parse_prices(models))

    async def emit(event: dict) -> None:
        """Hand a usage event to the sink (local dashboard, hosted logs). A failing sink never fails the request."""
        if usage_sink is None:
            return
        try:
            result = usage_sink(event)
            if asyncio.iscoroutine(result):
                await result
        except Exception:  # noqa: BLE001 - logging must not break serving
            log.exception("usage sink failed")

    async def report(tenant: Tenant, decision: Decision | None, outcome: str, usage: object, body: dict) -> None:
        """Tell the tenant's ``on_done`` hook (RightSize Cloud's decision log) how the request ended."""
        if tenant.on_done is None:
            return
        try:
            await tenant.on_done(tenant, decision, outcome, usage if isinstance(usage, dict) else None, body)
        except Exception:  # noqa: BLE001 - recording must never break a reply
            log.exception("could not record the decision")

    def usage_event(
        tenant: Tenant,
        request: Request | None,
        api: str,
        body: dict,
        served: Decision | None,
        status: int,
        started: float,
        cost: float | None = None,
        tokens: tuple[int | None, int | None] = (None, None),
    ) -> dict:
        """What is recorded about one request. Never the prompt or the answer."""
        s = tenant.settings
        event = {
            "ts": time.time(),
            "api": api,
            "client": client_name(request.headers.get("user-agent") if request is not None else None),
            "requested_model": str(body.get("model") or AUTO_MODEL),
            "stream": bool(body.get("stream")),
            "status": status,
            "latency_ms": round((time.monotonic() - started) * 1000),
            "cost_usd": cost,
            "input_tokens": tokens[0],
            "output_tokens": tokens[1],
            "mode": s.mode,
            "metric": s.metric,
            "routed": served is not None,
        }
        if served is not None:
            event.update(served.metadata(s.metric))
        else:
            event["model"] = event["upstream_model"] = event["requested_model"]
        return event

    async def finish(
        tenant: Tenant,
        request: Request | None,
        api: str,
        body: dict,
        served: Decision | None,
        status: int,
        started: float,
        cost: float | None = None,
        tokens: tuple[int | None, int | None] = (None, None),
        usage: object = None,
    ) -> None:
        """One request is over: send the usage event and the outcome to the tenant's hook."""
        await emit(usage_event(tenant, request, api, body, served, status, started, cost, tokens))
        if tenant.settings.mode == "dry-run":
            outcome = "dry_run"
        else:
            outcome = "answered" if status < 400 else "failed"
        if isinstance(usage, dict):  # one shape for both APIs: OpenAI token names and the cost the stats counted
            usage = {**usage, "prompt_tokens": tokens[0], "completion_tokens": tokens[1], "cost": cost}
        await report(tenant, served, outcome, usage, body)

    @app.exception_handler(ProxyError)
    async def handle_proxy_error(request: Request, exc: ProxyError) -> JSONResponse:
        return _error_response(exc, anthropic=request.url.path.startswith("/v1/messages"))

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "mode": settings.mode, "version": __version__}

    @app.get("/v1/models")
    async def models(request: Request) -> dict:
        """The routing models, readable by OpenAI clients (``object``, ``owned_by``) and Anthropic clients
        (``type``, ``display_name``, ``created_at``)."""
        await resolve(request)
        names = {AUTO_MODEL: "RightSize auto (task detected per request)"}
        names.update({f"{MODEL_PREFIX}{key}": f"RightSize {task.label}" for key, task in C.TASKS.items()})
        data = [
            {
                "id": model_id,
                "object": "model",
                "type": "model",
                "owned_by": "rightsize",
                "display_name": label,
                "created_at": "2026-01-01T00:00:00Z",
            }
            for model_id, label in names.items()
        ]
        return {"object": "list", "data": data, "has_more": False, "first_id": data[0]["id"], "last_id": data[-1]["id"]}

    @app.get("/stats")
    async def get_stats(request: Request) -> dict:
        tenant = await resolve(request)
        if tenancy is not None:
            return await tenancy.stats(tenant)
        return stats.summary(settings)

    def validate(body: object) -> dict:
        if not isinstance(body, dict) or not isinstance(body.get("messages"), list) or not body["messages"]:
            raise ProxyError(400, "'messages' must be a non-empty list.")
        return body

    async def read_body(tenant: Tenant, request: Request) -> dict:
        raw = await request.body()
        limit = tenant.settings.max_body_bytes
        if len(raw) > limit:
            raise ProxyError(413, f"Request body larger than {limit:,} bytes.")
        try:
            body = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProxyError(400, "Request body is not valid JSON.") from exc
        return validate(body)

    async def route(tenant: Tenant, client: httpx.AsyncClient, body: dict) -> Decision | None:
        """The routing decision for ``rightsize/...`` models; None for an explicit model passed through."""
        s = tenant.settings
        requested = str(body.get("model") or AUTO_MODEL)
        if not requested.startswith(MODEL_PREFIX):
            if s.mode == "dry-run":
                raise ProxyError(400, f"Dry-run mode only routes {AUTO_MODEL} and {MODEL_PREFIX}<task> models.")
            check_budget(tenant)
            return None
        forced = requested[len(MODEL_PREFIX) :]
        if forced != "auto" and forced not in C.TASKS:
            raise ProxyError(400, f"Unknown model {requested!r}; use {AUTO_MODEL} or {MODEL_PREFIX}<task>.")
        if s.mode == "forward":
            check_budget(tenant)
            await refresh_upstream_models(tenant, client)
        prompt = _prompt_text(body["messages"])
        decision = await asyncio.to_thread(
            tenant.engine.decide, prompt, body, None if forced == "auto" else forced, s, tenant.scope
        )
        log.info(
            "routed task=%s difficulty=%s model=%s%s carbon_savings=%.0f%% est_cost=%s",
            decision.task,
            decision.difficulty,
            decision.model,
            " (same model as earlier in this conversation)" if decision.sticky else "",
            decision.savings * 100,
            "n/a" if decision.est_cost_usd is None else f"${decision.est_cost_usd:.4f}",
        )
        return decision

    async def serve(
        tenant: Tenant,
        client: httpx.AsyncClient,
        request: Request | None,
        body: dict,
        api: str,
        started: float,
    ) -> Response:
        """Route and answer one request for ``tenant`` in the given API format."""
        s = tenant.settings
        decision = await route(tenant, client, body)
        if s.mode == "dry-run":
            assert decision is not None
            await tenant.stats.record(decision)
            await finish(tenant, request, api, body, decision, 200, started)
            if body.get("stream"):
                return StreamingResponse(
                    iter(_dry_run_events(decision, s, api, tenant.note)),
                    media_type="text/event-stream",
                    headers=decision.headers(),
                )
            reply = (
                _dry_run_message(decision, s, tenant.note)
                if api == ANTHROPIC
                else _dry_run_completion(decision, s, tenant.note)
            )
            return JSONResponse(reply, headers=decision.headers())
        try:
            return await _forward(tenant, client, request, body, decision, api, started)
        except ProxyError:
            await report(tenant, decision, "failed", None, body)
            raise

    async def complete(tenant: Tenant, body: object, client: httpx.AsyncClient) -> Response:
        """Route and answer one chat completion for ``tenant`` (also used by the Console's playground)."""
        return await serve(tenant, client, None, validate(body), OPENAI, time.monotonic())

    app.state.complete = complete

    async def handle(request: Request, api: str) -> Response:
        started = time.monotonic()
        tenant = await resolve(request)
        body = await read_body(tenant, request)
        return await serve(tenant, request.app.state.client, request, body, api, started)

    @app.post("/v1/chat/completions", response_model=None)
    async def chat_completions(request: Request) -> Response:
        """OpenAI Chat Completions format (OpenCode, Cursor, Continue, the OpenAI SDKs...)."""
        return await handle(request, OPENAI)

    @app.post("/v1/messages", response_model=None)
    async def messages(request: Request) -> Response:
        """Anthropic Messages format (Claude Code, the Anthropic SDKs). The upstream (Vercel AI Gateway) serves every
        model in this format, tools and streaming included, so only the model is changed."""
        return await handle(request, ANTHROPIC)

    @app.post("/v1/messages/count_tokens")
    async def count_tokens(request: Request) -> dict:
        """Estimated input tokens of an Anthropic request (about four characters per token), without a model call."""
        tenant = await resolve(request)
        return {"input_tokens": input_tokens(await read_body(tenant, request))}

    def _payload(s: ProxySettings, body: dict, decision: Decision | None, api: str) -> dict:
        payload = dict(body)
        if decision:
            payload["model"] = decision.upstream_model
            if api == OPENAI and s.send_reasoning_effort and decision.effort and "reasoning_effort" not in body:
                payload["reasoning_effort"] = decision.effort
        return payload

    async def _send(
        s: ProxySettings, client: httpx.AsyncClient, request: Request | None, payload: dict, api: str
    ) -> httpx.Response:
        url = f"{s.upstream_url}{UPSTREAM_PATHS[api]}"
        upstream_request = client.build_request("POST", url, json=payload, headers=upstream_headers(s, request, api))
        try:
            return await client.send(upstream_request, stream=bool(payload.get("stream")))
        except httpx.TimeoutException as exc:
            raise ProxyError(504, "The upstream model did not answer in time.", "upstream_error") from exc
        except httpx.HTTPError as exc:
            raise ProxyError(502, f"Upstream request failed ({type(exc).__name__}).", "upstream_error") from exc

    async def _forward(
        tenant: Tenant,
        client: httpx.AsyncClient,
        request: Request | None,
        body: dict,
        decision: Decision | None,
        api: str,
        started: float,
    ) -> Response:
        """Send the request upstream, falling back to the next-greenest qualifying model when one is refused."""
        s, routing = tenant.settings, tenant.engine
        attempts: list[Decision | None] = [decision]
        if decision is not None:
            attempts += [decision.switch_to(alt, []) for alt in decision.alternatives[:MAX_FALLBACKS]]
        failed: list[tuple[str, int]] = []
        upstream: httpx.Response | None = None
        served = decision
        for index, attempt in enumerate(attempts):
            served = replace(attempt, fallbacks=[m for m, _ in failed]) if attempt is not None else None
            upstream = await _send(s, client, request, _payload(s, body, served, api), api)
            is_last = index == len(attempts) - 1
            if served is None or upstream.status_code not in FALLBACK_STATUS or is_last:
                break
            await upstream.aread()
            await upstream.aclose()
            failed.append((served.model, upstream.status_code))
            log.warning("model=%s returned HTTP %d upstream; trying the next model", served.model, upstream.status_code)
        assert upstream is not None
        status = upstream.status_code
        if status < 400:
            # Another model succeeded, so the earlier refusals were about those models: skip them for a while.
            for model, refused in failed:
                if refused in COOLDOWN_STATUS:
                    routing.cool_down(model)
            if served is not None and failed:
                routing.remember(served.session, served.model)
            await tenant.stats.record(served)
        headers = served.headers() if served else {}

        streaming = upstream.headers.get("content-type", "").startswith("text/event-stream")
        if status >= 400 or not streaming:
            await upstream.aread()
            await upstream.aclose()
            try:
                data = upstream.json()
            except ValueError:
                await finish(tenant, request, api, body, served, status, started)
                return Response(upstream.content, status_code=status, headers=headers)
            cost = await tenant.stats.add_cost(data) if status < 400 else None
            if served and status < 400 and isinstance(data, dict):
                data["rightsize"] = served.metadata(s.metric)
            usage = data.get("usage") if isinstance(data, dict) and status < 400 else None
            await finish(tenant, request, api, body, served, status, started, cost, reported_tokens(data), usage)
            return JSONResponse(data, status_code=status, headers=headers)

        async def relay():
            pending = ""
            cost: float | None = None
            tokens: tuple[int | None, int | None] = (None, None)
            usage: object = None
            try:
                async for chunk in upstream.aiter_bytes():
                    yield chunk
                    # Watch the event stream for usage blocks: token counts and the reported cost.
                    pending += chunk.decode("utf-8", errors="ignore")
                    *lines, pending = pending.split("\n")
                    for line in lines:
                        if not line.startswith("data:") or ('"usage"' not in line and '"cost"' not in line):
                            continue
                        try:
                            event = json.loads(line[5:].strip())
                        except ValueError:
                            continue
                        found = await tenant.stats.add_cost(event)
                        cost = found if found is not None else cost
                        tokens = _merge_tokens(tokens, reported_tokens(event))
                        if isinstance(event, dict) and isinstance(event.get("usage"), dict):
                            usage = event["usage"]
            finally:
                await upstream.aclose()
                await finish(tenant, request, api, body, served, status, started, cost, tokens, usage)

        return StreamingResponse(relay(), media_type=upstream.headers["content-type"], headers=headers)

    return app


def reported_tokens(event: object) -> tuple[int | None, int | None]:
    """(input, output) token counts in a response or stream event: OpenAI ``usage.prompt_tokens`` /
    ``completion_tokens``, Anthropic ``usage.input_tokens`` / ``output_tokens`` (also inside ``message_start``)."""
    if not isinstance(event, dict):
        return None, None
    usage = event.get("usage")
    if not isinstance(usage, dict) and isinstance(event.get("message"), dict):
        usage = event["message"].get("usage")
    if not isinstance(usage, dict):
        return None, None

    def first_int(*keys: str) -> int | None:
        for key in keys:
            value = usage.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                return value
        return None

    return first_int("prompt_tokens", "input_tokens"), first_int("completion_tokens", "output_tokens")


def _merge_tokens(
    seen: tuple[int | None, int | None], new: tuple[int | None, int | None]
) -> tuple[int | None, int | None]:
    """Keep the largest count seen so far: streams report partial, then final, usage."""
    return tuple(
        max(a, b) if a is not None and b is not None else (b if b is not None else a) for a, b in zip(seen, new)
    )


def _dry_run_text(decision: Decision, settings: ProxySettings, note: str | None = None) -> str:
    unit = C.IMPACTS[settings.metric]["unit"]
    head = (
        f"[RightSize dry run] Task: {C.TASKS[decision.task].label}; difficulty: {decision.difficulty} "
        f"(quality floor {decision.quality_floor:.0%}); answer length: {decision.length}. "
    )
    if decision.model == decision.baseline:
        body = (
            f"Route to {decision.model}: it is already the lowest-footprint model that meets the floor "
            f"({decision.impact:.3f} {unit} per query)."
        )
    else:
        body = (
            f"Route to {decision.model} instead of {decision.baseline}: {decision.savings:.0%} less "
            f"{C.IMPACTS[settings.metric]['label'].lower()} ({decision.impact:.3f} vs {decision.baseline_impact:.3f} "
            f"{unit} per query) at {decision.quality_kept:.0%} of the quality."
        )
    return head + body + " " + (note or "Set AI_GATEWAY_API_KEY to forward requests.")


def _dry_run_completion(decision: Decision, settings: ProxySettings, note: str | None = None) -> dict:
    """An OpenAI-shaped completion whose message explains the routing decision (no model is called)."""
    return {
        "id": f"chatcmpl-rightsize-{uuid.uuid4().hex[:12]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": decision.model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": _dry_run_text(decision, settings, note)},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        "rightsize": decision.metadata(settings.metric),
    }


def _dry_run_message(decision: Decision, settings: ProxySettings, note: str | None = None) -> dict:
    """The same explanation as an Anthropic Messages response."""
    return {
        "id": f"msg_rightsize_{uuid.uuid4().hex[:12]}",
        "type": "message",
        "role": "assistant",
        "model": decision.model,
        "content": [{"type": "text", "text": _dry_run_text(decision, settings, note)}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 0, "output_tokens": 0},
        "rightsize": decision.metadata(settings.metric),
    }


def _dry_run_events(decision: Decision, settings: ProxySettings, api: str, note: str | None = None) -> list[str]:
    """The dry-run explanation as a server-sent event stream, for clients that always stream."""
    text = _dry_run_text(decision, settings, note)

    def sse(data: dict, event: str | None = None) -> str:
        return (f"event: {event}\n" if event else "") + f"data: {json.dumps(data)}\n\n"

    if api == ANTHROPIC:
        message = _dry_run_message(decision, settings, note)
        start = {**message, "content": [], "stop_reason": None}
        start.pop("rightsize")
        return [
            sse({"type": "message_start", "message": start}, "message_start"),
            sse(
                {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
                "content_block_start",
            ),
            sse(
                {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
                "content_block_delta",
            ),
            sse({"type": "content_block_stop", "index": 0}, "content_block_stop"),
            sse(
                {
                    "type": "message_delta",
                    "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                    "usage": {"output_tokens": 0},
                },
                "message_delta",
            ),
            sse({"type": "message_stop"}, "message_stop"),
        ]
    chunk = {
        "id": f"chatcmpl-rightsize-{uuid.uuid4().hex[:12]}",
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": decision.model,
    }
    return [
        sse(
            {**chunk, "choices": [{"index": 0, "delta": {"role": "assistant", "content": text}, "finish_reason": None}]}
        ),
        sse({**chunk, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}),
        "data: [DONE]\n\n",
    ]
