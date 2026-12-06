"""Command-line interface: RightSize decisions from a terminal or a script.

Examples::

    python -m rightsize tasks
    python -m rightsize recommend --task coding --floor 0.9
    python -m rightsize route "Debug this Python function, it throws a KeyError"
    python -m rightsize plan --mix coding=40,writing=30,general=30 --volume 500000 --budget 0.4
    python -m rightsize recommend --task writing --json      # machine-readable output
    python -m rightsize serve --port 8787                    # OpenAI-compatible routing proxy
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from collections.abc import Sequence

from rightsize import __version__, envfile, service
from rightsize import config as C
from rightsize import optimizer as O
from rightsize import router as R

EXIT_OK, EXIT_NO_OPTION, EXIT_DATA = 0, 1, 3


def _table(rows: list[list[str]], headers: list[str]) -> str:
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    line = "  ".join("{:<" + str(w) + "}" for w in widths)
    out = [line.format(*headers), line.format(*["-" * w for w in widths])]
    out += [line.format(*map(str, row)) for row in rows]
    return "\n".join(out)


def _fmt(value: float) -> str:
    return f"{value:,.3f}" if value < 100 else f"{value:,.0f}"


def _human(value: float, unit: str) -> str:
    """Scale a total to a readable unit (grams to tonnes, watt-hours to megawatt-hours, millilitres to cubic metres)."""
    steps = {
        "gCO2e": [(1e6, "tCO2e"), (1e3, "kgCO2e")],
        "Wh": [(1e6, "MWh"), (1e3, "kWh")],
        "mL": [(1e6, "m3"), (1e3, "L")],
    }
    for factor, label in steps.get(unit, []):
        if abs(value) >= factor:
            return f"{value / factor:,.2f} {label}"
    return f"{value:,.1f} {unit}"


def _constraints(args: argparse.Namespace, floor: float | None = None) -> O.Constraints:
    providers = [p.strip() for p in args.providers.split(",")] if args.providers else None
    max_ttft = None if args.max_ttft is not None and args.max_ttft <= 0 else args.max_ttft
    return O.Constraints(
        quality_floor=args.floor if floor is None else floor,
        max_ttft=max_ttft,
        companies=providers,
        exclude_imputed=args.measured_only,
    )


def _recommendation_payload(rec: O.Recommendation, top: int) -> dict:
    unit = C.IMPACTS[rec.metric]["unit"]
    options = rec.ranked[rec.ranked["feasible"]].head(top)
    return {
        "task": rec.task,
        "metric": rec.metric,
        "unit_per_query": unit,
        "mode": rec.mode,
        "recommended": rec.choice[C.MODEL],
        "instead_of": rec.baseline[C.MODEL],
        "savings_pct": round(rec.savings * 100, 1),
        "quality_kept_pct": round(rec.quality_retained * 100, 1),
        "notes": rec.notes,
        "options": [
            {
                "model": r[C.MODEL],
                "provider": r[C.COMPANY],
                "quality_vs_best_pct": round(float(r["quality_vs_best"]) * 100, 1),
                "impact": round(float(r["impact"]), 5),
                "estimate_uncertainty_pct": round(float(r["energy_cv"]) * 100, 1),
                "first_token_s": round(float(r[C.TTFT]), 2),
                "quality_score_estimated": bool(r[f"imp_{rec.task}"]),
            }
            for _, r in options.iterrows()
        ],
    }


def _print_recommendation(payload: dict) -> None:
    unit = payload["unit_per_query"]
    print(f"Task:        {C.TASKS[payload['task']].label}")
    print(f"Recommended: {payload['recommended']}")
    print(f"Instead of:  {payload['instead_of']} (best usable model)")
    print(
        f"Saving:      {payload['savings_pct']:.0f}% {C.IMPACTS[payload['metric']]['label'].lower()} "
        f"at {payload['quality_kept_pct']:.0f}% of the quality"
    )
    print(f"Mode:        {O.MODE_LABELS[payload['mode']]}")
    for note in payload["notes"]:
        print(f"Note:        {note}")
    rows = [
        [
            o["model"],
            o["provider"],
            f"{o['quality_vs_best_pct']:.1f}%",
            _fmt(o["impact"]),
            f"±{o['estimate_uncertainty_pct']:.0f}%",
            f"{o['first_token_s']:.1f}",
        ]
        for o in payload["options"]
    ]
    print()
    print(_table(rows, ["Model", "Provider", "Quality", f"{unit}/query", "Uncertainty", "First token (s)"]))


def cmd_tasks(args: argparse.Namespace) -> int:
    rows = [[key, t.label, ", ".join(t.benchmarks)] for key, t in C.TASKS.items()]
    if args.json:
        print(json.dumps([{"task": r[0], "label": r[1], "benchmarks": r[2]} for r in rows], indent=2))
    else:
        print(_table(rows, ["Task", "Label", "Benchmarks"]))
    return EXIT_OK


def cmd_recommend(args: argparse.Namespace) -> int:
    cand = service.latest_candidates(args.length)
    rec = O.recommend(cand, args.task, _constraints(args), args.metric, args.mode)
    if rec.choice is None:
        print("No model meets these limits. Allow more providers or a longer wait.", file=sys.stderr)
        return EXIT_NO_OPTION
    payload = _recommendation_payload(rec, args.top)
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        _print_recommendation(payload)
    return EXIT_OK


def cmd_route(args: argparse.Namespace) -> int:
    decision = R.route(args.prompt)
    length = args.length or decision.length
    cand = service.latest_candidates(length)
    rec = O.recommend(cand, decision.task, _constraints(args), args.metric, args.mode)
    if rec.choice is None:
        print("No model meets these limits. Allow more providers or a longer wait.", file=sys.stderr)
        return EXIT_NO_OPTION
    payload = {
        "detected_task": decision.task,
        "answer_length": length,
        "router_confidence": decision.confidence,
        "matched": decision.matches,
        **_recommendation_payload(rec, args.top),
    }
    if args.json:
        print(json.dumps(payload, indent=2))
        return EXIT_OK
    words = ", ".join(w for ws in decision.matches.values() for w in ws) or "none"
    print(
        f"Detected:    {decision.task_label}, {length} answer (confidence {decision.confidence:.0%}; matched: {words})"
    )
    _print_recommendation(payload)
    return EXIT_OK


def _parse_mix(text: str) -> dict[str, float]:
    mix: dict[str, float] = {}
    for part in text.split(","):
        key, sep, value = part.partition("=")
        key = key.strip()
        if not sep or key not in C.TASKS:
            raise argparse.ArgumentTypeError(f"invalid mix entry {part!r}: use task=share with tasks {list(C.TASKS)}")
        try:
            mix[key] = float(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"invalid share in {part!r}") from exc
    if sum(mix.values()) <= 0:
        raise argparse.ArgumentTypeError("the mix needs at least one positive share")
    return mix


def cmd_plan(args: argparse.Namespace) -> int:
    cand = service.latest_candidates(args.length)
    constraints = _constraints(args, floor=0.0)
    free = O.team_plan(cand, args.mix, None, constraints, args.metric, args.mode)
    plan = O.team_plan(
        cand, args.mix, free.baseline_impact_per_request * args.budget, constraints, args.metric, args.mode
    )
    if plan.status != "optimal":
        print("This budget is below the greenest possible plan. Raise --budget.", file=sys.stderr)
        return EXIT_NO_OPTION
    unit = C.IMPACTS[args.metric]["unit"]
    yearly_saved = (plan.baseline_impact_per_request - plan.impact_per_request) * args.volume * 12
    payload = {
        "metric": args.metric,
        "mode": args.mode,
        "budget_share": args.budget,
        "savings_pct": round(plan.savings * 100, 1),
        "quality_kept_pct": round(plan.quality * 100, 1),
        "impact_per_request": round(plan.impact_per_request, 5),
        "baseline_impact_per_request": round(plan.baseline_impact_per_request, 5),
        "yearly_saved": round(yearly_saved, 1),
        "unit": unit,
        "allocation": [
            {"task": r["task"], "model": r["model"], "share_pct": round(r["share"] * 100, 1)}
            for _, r in plan.allocation.iterrows()
        ],
    }
    if args.json:
        print(json.dumps(payload, indent=2))
        return EXIT_OK
    print(f"Footprint avoided: {payload['savings_pct']:.0f}%  |  Quality kept: {payload['quality_kept_pct']:.1f}%")
    print(f"Saved per year at {args.volume:,} requests/month: {_human(yearly_saved, unit)}")
    print()
    rows = [[C.TASKS[a["task"]].label, a["model"], f"{a['share_pct']:.0f}%"] for a in payload["allocation"]]
    print(_table(rows, ["Task", "Model", "Traffic share"]))
    return EXIT_OK


LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def cmd_serve(args: argparse.Namespace) -> int:
    try:
        import uvicorn

        from rightsize.proxy import ProxySettings, create_app
    except ImportError as exc:  # pragma: no cover - dependencies are in requirements.txt
        print(f"The proxy needs fastapi, uvicorn and httpx: {exc}", file=sys.stderr)
        return EXIT_DATA
    loaded = envfile.load(args.env_file)
    if loaded:
        print(f"Loaded {', '.join(sorted(loaded))} from {args.env_file}")
    env = dict(os.environ)
    if env.get("RIGHTSIZE_DATABASE"):
        return _serve_cloud(args)
    if args.mode:
        env["RIGHTSIZE_PROXY_MODE"] = args.mode
    if args.metric:
        env["RIGHTSIZE_METRIC"] = args.metric
    if args.planning_mode:
        env["RIGHTSIZE_PLANNING_MODE"] = args.planning_mode
    if args.objective:
        env["RIGHTSIZE_OBJECTIVE"] = args.objective
    if args.budget is not None:
        env["RIGHTSIZE_BUDGET_USD"] = str(args.budget)
    if args.floor is not None:
        env["RIGHTSIZE_QUALITY_FLOOR"] = str(args.floor)
    try:
        settings = ProxySettings.from_env(env)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.host not in LOCAL_HOSTS and not settings.access_token:
        print(
            f"Refusing to listen on {args.host} without an access token: set RIGHTSIZE_PROXY_TOKEN, or use the "
            "default host 127.0.0.1.",
            file=sys.stderr,
        )
        return 2
    # Show routing decisions (task, difficulty, model, saving); prompts are never logged.
    logging.getLogger("rightsize.proxy").setLevel(logging.INFO)
    budget = f", budget ${settings.budget_usd:.2f}" if settings.budget_usd else ""
    budget += f", floor {settings.quality_floor:.0%}" if settings.quality_floor else ""
    print(
        f"RightSize proxy ({settings.mode}, objective {settings.objective}{budget}) on "
        f"http://{args.host}:{args.port}/v1  model: rightsize/auto"
    )
    uvicorn.run(create_app(settings), host=args.host, port=args.port, log_level="info")
    return EXIT_OK


def _serve_cloud(args: argparse.Namespace) -> int:
    """RightSize Cloud (RIGHTSIZE_DATABASE is set): every request needs an Access token from the database, so any
    interface may be used."""
    import uvicorn

    from rightsize.cloud import create_cloud_app

    logging.getLogger("rightsize.proxy").setLevel(logging.INFO)
    logging.getLogger("rightsize.cloud").setLevel(logging.INFO)
    app = create_cloud_app()
    print(f"RightSize Cloud on http://{args.host}:{args.port}  (Console /, Console API /api, Proxy /v1)")
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rightsize",
        description="Right-size every AI request: the LLM configuration with the smallest footprint that meets your "
        "quality and speed needs.",
    )
    parser.add_argument("--version", action="version", version=f"rightsize {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser, floor: bool = True) -> None:
        p.add_argument("--metric", choices=list(C.IMPACTS), default="carbon", help="footprint to minimise")
        p.add_argument("--mode", choices=list(O.MODES), default="robust", help="planning mode")
        p.add_argument(
            "--max-ttft", type=float, default=C.DEFAULT_MAX_TTFT, help="max seconds to first token (0 = no cap)"
        )
        p.add_argument("--providers", help="comma-separated allowed providers, e.g. OpenAI,Google")
        p.add_argument("--measured-only", action="store_true", help="ignore models whose score was imputed")
        p.add_argument("--json", action="store_true", help="print machine-readable JSON")
        if floor:
            p.add_argument("--floor", type=float, default=C.DEFAULT_QUALITY_FLOOR, help="quality floor, 0 to 1")
            p.add_argument("--top", type=int, default=5, help="number of options to list")

    p = sub.add_parser("tasks", help="list tasks and the benchmarks that measure them")
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p.set_defaults(func=cmd_tasks)

    p = sub.add_parser("recommend", help="greenest model for a task")
    p.add_argument("--task", required=True, choices=list(C.TASKS))
    p.add_argument("--length", choices=C.LENGTH_ORDER, default=C.DEFAULT_LENGTH, help="typical answer length")
    common(p)
    p.set_defaults(func=cmd_recommend)

    p = sub.add_parser("route", help="detect the task of a prompt and recommend a model")
    p.add_argument("prompt")
    p.add_argument("--length", choices=C.LENGTH_ORDER, help="override the detected answer length")
    common(p)
    p.set_defaults(func=cmd_route)

    p = sub.add_parser("plan", help="team plan under a footprint budget")
    p.add_argument("--mix", type=_parse_mix, required=True, help="task shares, e.g. coding=40,writing=30,general=30")
    p.add_argument("--volume", type=int, default=500_000, help="requests per month")
    p.add_argument("--budget", type=float, default=0.4, help="budget as a share of the best-model plan (0 to 1)")
    p.add_argument("--length", choices=C.LENGTH_ORDER, default=C.DEFAULT_LENGTH, help="typical answer length")
    common(p, floor=False)
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("serve", help="run the OpenAI-compatible routing proxy")
    p.add_argument("--host", default="127.0.0.1", help="interface to listen on (default: this computer only)")
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--mode", choices=["dry-run", "forward"], help="default: forward if AI_GATEWAY_API_KEY is set")
    p.add_argument("--metric", choices=list(C.IMPACTS), help="footprint to minimise (default: carbon)")
    p.add_argument("--planning-mode", choices=list(O.MODES), help="planning mode (default: robust)")
    p.add_argument(
        "--objective",
        choices=["balanced", "carbon", "cost"],
        help="what to minimise among qualifying models (default: balanced, carbon and dollars together)",
    )
    p.add_argument("--budget", type=float, help="stop forwarding once this many USD have been spent")
    p.add_argument(
        "--floor",
        type=float,
        help="quality floor for every request, 0 to 1 (default: by difficulty, 0.8 easy, 0.9 medium, 0.95 hard)",
    )
    p.add_argument("--env-file", default=".env", help="file with variables such as AI_GATEWAY_API_KEY (default: .env)")
    p.set_defaults(func=cmd_serve)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    floor = getattr(args, "floor", None)
    if floor is not None and not 0 <= floor <= 1:
        print("--floor must be between 0 and 1", file=sys.stderr)
        return 2
    budget = getattr(args, "budget", None)
    if budget is not None and not 0 < budget <= 1:
        print("--budget must be between 0 and 1", file=sys.stderr)
        return 2
    try:
        return args.func(args)
    except FileNotFoundError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_DATA
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_NO_OPTION


if __name__ == "__main__":
    raise SystemExit(main())
