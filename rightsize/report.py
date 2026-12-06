"""Downloadable footprint report for a team plan (CSV and PDF).

Companies are increasingly asked to report the footprint of their AI use, for example in sustainability reporting.
The report turns a team plan into a file they can attach: settings, the monthly and yearly footprint for carbon, energy
and water against the "best model for every task" baseline, and the traffic split per task and model. Figures are
modelled estimates from the dataset, not measurements, and the report says so.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

import pandas as pd
from fpdf import FPDF
from fpdf.fonts import FontFace

from rightsize import config as C
from rightsize import optimizer as O

# Display units for monthly and yearly totals (per-query values stay in g, Wh and mL).
TOTAL_UNITS = {
    "carbon": (1e-3, "kg CO2e", 1e-6, "t CO2e"),
    "energy": (1e-3, "kWh", 1e-6, "MWh"),
    "water": (1e-3, "L", 1e-6, "m3"),
}


@dataclass
class TeamReport:
    settings: dict[str, str]
    summary: pd.DataFrame  # one row per impact metric
    allocation: pd.DataFrame  # one row per (task, model)
    notes: list[str] = field(default_factory=list)


def build_team_report(
    cand: pd.DataFrame,
    mix: dict[str, float],
    plan: O.TeamPlan,
    volume: int,
    constraints: O.Constraints,
    metric: str,
    mode: str,
    settings: dict[str, str] | None = None,
    equivalences: dict[str, float] | None = None,
) -> TeamReport:
    """Collect everything the report shows. Impacts use the plan's mode (P50 or DriftGuard P90)."""
    total = sum(v for v in mix.values() if v > 0)
    weights = {t: v / total for t, v in mix.items() if v > 0}
    by_model = cand.drop_duplicates(C.MODEL).set_index(C.MODEL)
    per_query = {m: O.impact(by_model, m, mode) for m in C.IMPACTS}

    alloc = plan.allocation.copy()
    alloc["task_share"] = alloc["task"].map(weights)
    alloc["requests_per_month"] = alloc["task_share"] * alloc["share"] * volume
    rows = []
    for _, r in alloc.iterrows():
        row = {
            "task": C.TASKS[r["task"]].label,
            "model": r["model"],
            "share_of_task_traffic_pct": round(r["share"] * 100, 1),
            "requests_per_month": round(r["requests_per_month"]),
            "quality_vs_best_pct": round(r["quality"] * 100, 1),
        }
        for m, spec in C.IMPACTS.items():
            row[f"{m}_per_query_{spec['unit']}"] = float(per_query[m][r["model"]])
            row[f"{m}_per_month_{spec['unit']}"] = float(per_query[m][r["model"]] * r["requests_per_month"])
        rows.append(row)
    allocation = pd.DataFrame(rows)

    baseline_models = {}
    for task in weights:
        rec = O.recommend(
            cand,
            task,
            O.Constraints(
                0.0, constraints.max_ttft, constraints.companies, constraints.min_context_k, constraints.exclude_imputed
            ),
            metric,
            mode,
        )
        baseline_models[task] = rec.baseline[C.MODEL]

    summary_rows = []
    for m, spec in C.IMPACTS.items():
        plan_q = float((alloc["task_share"] * alloc["share"] * alloc["model"].map(per_query[m])).sum())
        base_q = float(sum(w * per_query[m][baseline_models[t]] for t, w in weights.items()))
        monthly_plan, monthly_base = plan_q * volume, base_q * volume
        summary_rows.append(
            {
                "metric": m,
                "unit_per_query": spec["unit"],
                "plan_per_query": plan_q,
                "baseline_per_query": base_q,
                "plan_per_month": monthly_plan,
                "baseline_per_month": monthly_base,
                "saved_per_year": (monthly_base - monthly_plan) * 12,
                "saving_pct": (1 - plan_q / base_q) * 100 if base_q > 0 else 0.0,
            }
        )
    summary = pd.DataFrame(summary_rows)

    notes = [
        f"Average quality kept: {plan.quality * 100:.1f}% of the best usable model for each task.",
        "Baseline: the best usable model for every task ("
        + ", ".join(f"{C.TASKS[t].label}: {m}" for t, m in baseline_models.items())
        + ").",
    ]
    if equivalences:
        carbon = summary.set_index("metric").loc["carbon", "saved_per_year"] / 1e6
        water = summary.set_index("metric").loc["water", "saved_per_year"] / 1e6
        if equivalences.get("car_t_per_year"):
            notes.append(
                f"Carbon saved per year: about {carbon / equivalences['car_t_per_year']:,.1f} petrol cars "
                "driven for a year (factor from the dataset's equivalence columns)."
            )
        if equivalences.get("person_water_kl"):
            notes.append(
                f"Water saved per year: the annual drinking water of about "
                f"{water / equivalences['person_water_kl']:,.0f} people (factor from the dataset)."
            )
    notes.append("Footprints are modelled estimates from master_environmental_dataset.csv, not meter readings.")
    return TeamReport(settings or {}, summary, allocation, notes)


def _fmt_total(value: float, metric: str, yearly: bool = False) -> str:
    month_scale, month_unit, year_scale, year_unit = TOTAL_UNITS[metric]
    scale, unit = (year_scale, year_unit) if yearly else (month_scale, month_unit)
    return f"{value * scale:,.2f} {unit}"


def to_csv(report: TeamReport) -> bytes:
    """Allocation table followed by a plan total and a baseline total, ready for a spreadsheet."""
    frame = report.allocation.copy()
    totals = []
    for label, column in (
        ("TOTAL (plan)", "plan_per_month"),
        ("TOTAL (baseline: best model per task)", "baseline_per_month"),
    ):
        row = {"task": label, "requests_per_month": round(report.allocation["requests_per_month"].sum())}
        for _, s in report.summary.iterrows():
            row[f"{s['metric']}_per_month_{s['unit_per_query']}"] = s[column]
        totals.append(row)
    frame = pd.concat([frame, pd.DataFrame(totals)], ignore_index=True)
    buffer = io.StringIO()
    buffer.write("# RightSize team footprint report\n")
    for key, value in report.settings.items():
        buffer.write(f"# {key}: {value}\n")
    frame.to_csv(buffer, index=False, float_format="%.6g")
    return buffer.getvalue().encode("utf-8-sig")


_ASCII = str.maketrans(
    {
        "₂": "2",
        "³": "3",
        "–": "-",
        "—": "-",
        "’": "'",
        "×": "x",
        "≥": ">=",
        "≤": "<=",
        "→": "->",
        "·": "-",
        "…": "...",
        "τ": "tau",
        "𝜏": "tau",
    }
)


def _safe(text: object) -> str:
    """Core PDF fonts only cover Latin-1: replace the few symbols the app uses."""
    return str(text).translate(_ASCII).encode("latin-1", "replace").decode("latin-1")


def to_pdf(report: TeamReport) -> bytes:
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_title("RightSize team footprint report")
    pdf.add_page()
    green, dark = (15, 157, 88), (11, 61, 46)

    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(*dark)
    pdf.cell(0, 10, "RightSize - AI footprint report", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(80, 90, 85)
    pdf.multi_cell(
        0,
        5,
        _safe(
            "Team plan: the traffic split across models that keeps the most quality under the "
            "footprint budget, compared with using the best model for every task."
        ),
    )
    pdf.ln(2)

    def heading(text: str) -> None:
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(*dark)
        pdf.cell(0, 7, _safe(text), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(30, 30, 30)
        pdf.set_font("Helvetica", "", 9)

    header_style = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=green)

    heading("Settings")
    with pdf.table(
        col_widths=(55, 125), text_align=("LEFT", "LEFT"), headings_style=header_style, line_height=5.5
    ) as table:
        table.row(["Setting", "Value"])
        for key, value in report.settings.items():
            table.row([_safe(key), _safe(value)])

    heading("Footprint: plan vs best model for every task")
    with pdf.table(
        col_widths=(24, 34, 34, 34, 34, 20),
        text_align=("LEFT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "RIGHT"),
        headings_style=header_style,
        line_height=5.5,
    ) as table:
        table.row(["Impact", "Plan / month", "Baseline / month", "Saved / year", "Per query (plan)", "Saving"])
        for _, s in report.summary.iterrows():
            table.row(
                [
                    C.IMPACTS[s["metric"]]["label"],
                    _fmt_total(s["plan_per_month"], s["metric"]),
                    _fmt_total(s["baseline_per_month"], s["metric"]),
                    _fmt_total(s["saved_per_year"], s["metric"], yearly=True),
                    _safe(f"{s['plan_per_query']:.4g} {s['unit_per_query']}"),
                    f"{s['saving_pct']:.0f}%",
                ]
            )

    heading("Traffic split")
    with pdf.table(
        col_widths=(34, 56, 20, 26, 22, 22),
        text_align=("LEFT", "LEFT", "RIGHT", "RIGHT", "RIGHT", "RIGHT"),
        headings_style=header_style,
        line_height=5.5,
    ) as table:
        table.row(["Task", "Model", "Share", "Requests / month", "Quality", "gCO2e / query"])
        for _, r in report.allocation.iterrows():
            table.row(
                [
                    _safe(r["task"]),
                    _safe(r["model"]),
                    f"{r['share_of_task_traffic_pct']:.0f}%",
                    f"{r['requests_per_month']:,.0f}",
                    f"{r['quality_vs_best_pct']:.0f}%",
                    f"{r['carbon_per_query_gCO2e']:.3f}",
                ]
            )

    heading("Notes")
    for note in report.notes:
        pdf.multi_cell(0, 5, _safe(f"- {note}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(110, 120, 115)
    pdf.multi_cell(
        0,
        4,
        _safe(
            "Generated by RightSize from master_environmental_dataset.csv. Figures are modelled estimates, not "
            "measurements. Recommendations are decision support: people review and approve each policy change."
        ),
    )
    return bytes(pdf.output())
