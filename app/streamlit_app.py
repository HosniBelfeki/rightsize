"""RightSize web app: right-size every AI request.

Run with:  streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rightsize import config as C  # noqa: E402
from rightsize import data as D  # noqa: E402
from rightsize import ecolabel as E  # noqa: E402
from rightsize import optimizer as O  # noqa: E402
from rightsize import report as RP  # noqa: E402
from rightsize import router, service  # noqa: E402
from rightsize.backtest import POLICY_LABELS  # noqa: E402


def _streamlit_version() -> tuple[int, int]:
    try:
        major, minor = st.__version__.split(".")[:2]
        return int(major), int(minor)
    except (AttributeError, ValueError):
        return (0, 0)


# Streamlit 1.50+ sizes elements with width="stretch"; older versions use use_container_width=True.
FULL_WIDTH = {"width": "stretch"} if _streamlit_version() >= (1, 50) else {"use_container_width": True}

st.set_page_config(page_title="RightSize | Right-size every AI request", page_icon="🌿", layout="wide")

GREEN = "#0f9d58"
DARK = "#0b3d2e"
GREY = "#9aa5a0"
st.markdown(
    f"""
    <style>
      .block-container {{padding-top: 1.6rem; padding-bottom: 2rem;}}
      .rs-hero h1 {{font-size: 2.1rem; margin-bottom: 0; color: {DARK};}}
      .rs-hero p {{font-size: 1.05rem; color: #44524c; margin-top: .2rem;}}
      .rs-card {{border: 1px solid #e3ebe7; border-radius: 14px; padding: 1rem 1.2rem; background: #fbfdfc;}}
      .rs-card h4 {{margin: 0 0 .3rem 0; color: #5d6b65; font-weight: 500; font-size: .85rem; text-transform: uppercase;
                   letter-spacing: .04em;}}
      .rs-card .big {{font-size: 1.45rem; font-weight: 700; color: {DARK};}}
      .rs-card .sub {{color: #5d6b65; font-size: .9rem;}}
      .rs-pill {{display: inline-block; padding: .1rem .55rem; border-radius: 999px; background: #e7f6ee; color: {GREEN};
                font-size: .8rem; font-weight: 600; margin-right: .3rem;}}
      .rs-note {{color: #5d6b65; font-size: .85rem;}}
      .rs-label {{display: inline-block; min-width: 1.7rem; text-align: center; font-weight: 700; border-radius: 6px;
                 padding: .05rem .45rem; margin-left: .45rem; font-size: 1.05rem; vertical-align: middle;}}
      div[data-testid="stMetricValue"] {{color: {DARK};}}
    </style>
    """,
    unsafe_allow_html=True,
)


# ----------------------------------------------------------------------------------------------------------------------
# Data loading
# ----------------------------------------------------------------------------------------------------------------------
@st.cache_data(show_spinner="Loading the dataset...")
def load_data() -> pd.DataFrame:
    return D.load_clean()


@st.cache_data
def load_results() -> dict:
    out: dict = {}
    for name in [
        "backtest_summary",
        "backtest_regret",
        "backtest_sensitivity",
        "forecast_eval",
        "forecast_volatility",
        "risk_ratio",
    ]:
        path = C.RESULTS_DIR / f"{name}.csv"
        if path.exists():
            out[name] = pd.read_csv(path)
    for name in ["data_quality", "imputation", "metadata", "router_eval"]:
        path = C.RESULTS_DIR / f"{name}.json"
        if path.exists():
            out[name] = json.loads(path.read_text(encoding="utf-8"))
    weekly = C.RESULTS_DIR / "backtest_weekly.parquet"
    if weekly.exists():
        out["weekly"] = pd.read_parquet(weekly)
    return out


@st.cache_data(show_spinner="Scoring models...")
def candidates(length: str) -> pd.DataFrame:
    return service.latest_candidates(length, load_data())


@st.cache_data(show_spinner=False)
def eco_table(length: str, task: str, mode: str, floor: float) -> pd.DataFrame:
    """Eco-label A-E of the models of the latest snapshot that meet the quality floor for one task."""
    return E.eco_labels(candidates(length), task, mode, floor)


def label_badge(letter: str | None) -> str:
    if not isinstance(letter, str) or letter not in E.LABEL_COLORS:
        return ""
    return (
        f'<span class="rs-label" title="Eco-label for this task" style="background:{E.LABEL_COLORS[letter]};'
        f'color:{E.LABEL_TEXT[letter]}">{letter}</span>'
    )


@st.cache_data
def equivalence_factors() -> dict[str, float]:
    """Conversion factors implied by the dataset's own 'equivalent' columns (median over all rows)."""
    df = load_data()

    def ratio(numerator: str, denominator: str, fallback: float) -> float:
        if numerator in df and denominator in df:
            r = (df[numerator] / df[denominator]).replace([np.inf, -np.inf], np.nan).dropna()
            if not r.empty:
                return float(r.median())
        return fallback

    return {
        "car_t_per_year": ratio(
            "Carbon Emissions of 1 Billion Prompts (TonsCO2e)", "Gasoline Car Equiv. – 1B Prompts (TonsCO2e)", 4.6
        ),
        "pool_kl": ratio(
            "Water Consumption of 1 Billion Prompts (Kiloliter)",
            "Olympic Swimming Pools Equiv. – 1B Prompts (kL)",
            2500.0,
        ),
        "person_water_kl": ratio(
            "Water Consumption of 1 Billion Prompts (Kiloliter)",
            "People Annual Drinking Water Equiv. – 1B Prompts (kL)",
            1.2,
        ),
    }


def fmt_impact(value: float, metric: str) -> str:
    unit = C.IMPACTS[metric]["unit"]
    if value >= 100:
        return f"{value:,.0f} {unit}"
    if value >= 1:
        return f"{value:,.2f} {unit}"
    return f"{value:,.3f} {unit}"


def card(title: str, big: str, sub: str = "") -> None:
    st.markdown(
        f'<div class="rs-card"><h4>{title}</h4><div class="big">{big}</div><div class="sub">{sub}</div></div>',
        unsafe_allow_html=True,
    )


def model_label(row: pd.Series) -> str:
    return f"{row[C.MODEL]}"


# ----------------------------------------------------------------------------------------------------------------------
# Sidebar: global settings
# ----------------------------------------------------------------------------------------------------------------------
try:
    df_all = load_data()
except FileNotFoundError as exc:
    st.error(f"{exc}\n\nThen run `python -m rightsize.pipeline`.")
    st.stop()

results = load_results()
latest_date = df_all[C.DATE].max()

with st.sidebar:
    st.markdown("### Settings")
    metric = st.radio(
        "Footprint to minimise",
        list(C.IMPACTS),
        format_func=lambda m: f"{C.IMPACTS[m]['label']} ({C.IMPACTS[m]['unit']} per query)",
        horizontal=False,
    )
    length = st.select_slider(
        "Typical answer length",
        options=C.LENGTH_ORDER,
        value=C.DEFAULT_LENGTH,
        help="Output tokens: Short 300, Medium 1,000, Long 1,500, Extra Long 2,000.",
    )
    mode = st.radio(
        "Planning mode",
        ["robust", "cautious", "expected"],
        format_func=lambda m: O.MODE_LABELS[m],
        help=(
            "Robust ranks models by their likely worst week (DriftGuard), so volatile models are penalised. "
            "Cautious also penalises models whose footprint estimate is uncertain in the dataset. "
            "Expected uses the latest estimate only."
        ),
    )
    max_ttft = st.slider(
        "Max wait for the first token (s)",
        1,
        120,
        int(C.DEFAULT_MAX_TTFT),
        help="Reasoning models think before answering. This caps that delay.",
    )
    companies_all = sorted(df_all[C.COMPANY].dropna().unique())
    companies = st.multiselect(
        "Allowed providers",
        companies_all,
        default=companies_all,
        help="For example, to respect a company policy or data residency rule.",
    )
    exclude_imputed = st.toggle(
        "Only use measured benchmark scores",
        value=False,
        help="Off: missing scores are estimated by the imputation model.",
    )
    st.divider()
    st.caption(f"Data: master_environmental_dataset.csv, latest snapshot {latest_date:%d %b %Y}.")
    dq = results.get("data_quality")
    if dq and dq.get("frozen_from"):
        st.caption(f"Values are unchanged since {pd.Timestamp(dq['frozen_from']):%d %b %Y}; see the Data tab.")

constraints = O.Constraints(
    quality_floor=0.9, max_ttft=float(max_ttft), companies=companies, exclude_imputed=exclude_imputed
)
cand = candidates(length)

# ----------------------------------------------------------------------------------------------------------------------
# Header
# ----------------------------------------------------------------------------------------------------------------------
st.markdown(
    '<div class="rs-hero"><h1>RightSize</h1><p>Right-size every AI request: the model and reasoning effort with the '
    "smallest footprint that still meets your quality and speed needs.</p></div>",
    unsafe_allow_html=True,
)
summary = results.get("backtest_summary")
if summary is not None and not summary.empty:
    s = summary.set_index("policy")
    k1, k2, k3, k4 = st.columns(4)
    if "rightsize_robust" in s.index:
        r = s.loc["rightsize_robust"]
        k1.metric(
            "CO₂ avoided in backtest",
            f"{r['savings_pct']:.0f}%",
            help="Versus always using the best model for each task, 8 tasks, weekly decisions, Oct 2025 to May 2026.",
        )
        k2.metric(
            "Quality kept",
            f"{r['quality_vs_best_pct']:.1f}%",
            help="Average task score relative to the best usable model.",
        )
        k3.metric(
            "Weeks above plan",
            f"{r['above_prediction_pct']:.0f}%",
            delta=f"{r['above_prediction_pct'] - s.loc['rightsize', 'above_prediction_pct']:.0f} pts vs latest value",
            delta_color="inverse",
        )
    reg = results.get("backtest_regret")
    if reg is not None and not reg.empty and "rightsize_robust" in set(reg["policy"]):
        k4.metric(
            "Gap to hindsight oracle",
            f"{reg.set_index('policy').loc['rightsize_robust', 'regret_pct']:.1f}%",
            help="Extra footprint compared with an oracle that knows next week's real footprint.",
        )

tab_rec, tab_team, tab_gateway, tab_evidence, tab_data = st.tabs(
    ["Recommend", "Team plan", "Gateway demo", "Evidence", "Data and method"]
)

# ----------------------------------------------------------------------------------------------------------------------
# Tab 1: per-task recommendation
# ----------------------------------------------------------------------------------------------------------------------
with tab_rec:
    left, right = st.columns([1, 2.2])
    with left:
        task = st.selectbox("Task", list(C.TASKS), format_func=lambda k: C.TASKS[k].label)
        st.caption(C.TASKS[task].description + " Quality measured with: " + ", ".join(C.TASKS[task].benchmarks) + ".")
        floor = st.slider("Minimum quality (share of the best usable model)", 50, 100, 90, step=1, format="%d%%") / 100
    constraints.quality_floor = floor
    rec = O.recommend(cand, task, constraints, metric, mode)

    if rec.choice is None:
        st.warning("No model meets these limits. Allow more providers or a longer wait.")
    else:
        ch, bl = rec.choice, rec.baseline
        eco = eco_table(length, task, mode, floor)
        labels = eco.set_index(C.MODEL)["label"]
        with left:
            card(
                "Recommended",
                ch[C.MODEL] + label_badge(labels.get(ch[C.MODEL])),
                f"{ch[C.COMPANY]} on {ch[C.HOST]} · first token in {ch[C.TTFT]:.1f} s",
            )
            st.write("")
            card(
                "Instead of",
                bl[C.MODEL] + label_badge(labels.get(bl[C.MODEL])),
                f"best usable model for this task · first token in {bl[C.TTFT]:.1f} s",
            )
            st.write("")
            c1, c2 = st.columns(2)
            c1.metric(f"{C.IMPACTS[metric]['label']} avoided", f"{rec.savings * 100:.0f}%")
            c2.metric("Quality kept", f"{rec.quality_retained * 100:.0f}%")
            per_m = ch["impact"] * 1e6
            base_m = bl["impact"] * 1e6
            unit = C.IMPACTS[metric]["unit"]
            scale = {"gCO2e": (1e-6, "tCO₂e"), "Wh": (1e-6, "MWh"), "mL": (1e-6, "m³")}[unit]
            st.markdown(
                f'<p class="rs-note">Per million requests: <b>{per_m * scale[0]:,.2f} {scale[1]}</b> instead of '
                f"<b>{base_m * scale[0]:,.2f} {scale[1]}</b> ({ {'robust': 'P90 bound', 'cautious': 'cautious bound', 'expected': 'latest estimate'}[mode] }).</p>",
                unsafe_allow_html=True,
            )
            for note in rec.notes:
                st.info(note)

        with right:
            pool = rec.ranked.copy()
            pool["uncertainty"] = pool["impact"] * pool["energy_cv"]
            pool["status"] = np.where(pool["feasible"], "Meets quality floor", "Below quality floor")
            pool.loc[pool[C.MODEL] == ch[C.MODEL], "status"] = "Recommended"
            pool.loc[pool[C.MODEL] == bl[C.MODEL], "status"] = "Baseline (best model)"
            colors = {
                "Recommended": GREEN,
                "Baseline (best model)": "#d93025",
                "Meets quality floor": "#7cc8a0",
                "Below quality floor": "#cfd8d3",
            }
            fig = px.scatter(
                pool,
                x="impact",
                y="quality",
                color="status",
                color_discrete_map=colors,
                error_x="uncertainty",
                log_x=True,
                hover_name=C.MODEL,
                hover_data={
                    C.COMPANY: True,
                    C.TTFT: ":.1f",
                    "impact": ":.3f",
                    "uncertainty": ":.3f",
                    "quality": ":.1f",
                    "status": False,
                },
                labels={
                    "impact": f"{C.IMPACTS[metric]['label']} per query ({C.IMPACTS[metric]['unit']}, log scale)",
                    "quality": f"{C.TASKS[task].label} score",
                },
            )
            front = O.pareto_front(pool)
            fig.add_trace(
                go.Scatter(
                    x=front["impact"],
                    y=front["quality"],
                    mode="lines",
                    line=dict(color=DARK, dash="dot", width=1),
                    name="Pareto frontier",
                    hoverinfo="skip",
                )
            )
            fig.add_hline(
                y=bl["quality"] * floor,
                line=dict(color=GREY, dash="dash"),
                annotation_text=f"{floor:.0%} of best",
                annotation_position="bottom left",
            )
            fig.update_traces(marker=dict(size=11, line=dict(width=0.5, color="white")), selector=dict(mode="markers"))
            fig.update_traces(
                error_x=dict(thickness=1, width=0, color="rgba(90,107,101,0.35)"), selector=dict(mode="markers")
            )
            # Draw the two highlighted models last and larger, so they are never hidden behind other points.
            for row, color, label in ((bl, "#d93025", "Best model"), (ch, GREEN, "Recommended")):
                fig.add_trace(
                    go.Scatter(
                        x=[row["impact"]],
                        y=[row["quality"]],
                        mode="markers",
                        marker=dict(size=19, color=color, line=dict(width=2.5, color="white")),
                        hovertext=[f"{label}: {row[C.MODEL]}"],
                        hoverinfo="text",
                        showlegend=False,
                    )
                )
            q_min, q_max = pool["quality"].min(), pool["quality"].max()
            pad = (q_max - q_min) * 0.08 or 1.0
            fig.update_yaxes(range=[q_min - pad, q_max + pad])
            fig.update_layout(
                height=470,
                margin=dict(l=10, r=10, t=80, b=10),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text=""),
                plot_bgcolor="white",
            )
            fig.update_xaxes(gridcolor="#eef2f0")
            fig.update_yaxes(gridcolor="#eef2f0")
            st.plotly_chart(fig, **FULL_WIDTH)
            st.caption(
                "Horizontal bars: ±1 standard deviation of the dataset's own estimate for each model "
                "(its uncertainty columns). Wide bars mean the footprint is poorly known."
            )

        st.markdown("##### Options that meet your limits")
        show = rec.ranked[rec.ranked["feasible"]].head(10)
        table = pd.DataFrame(
            {
                "Model": show[C.MODEL],
                "Eco-label": show[C.MODEL].map(labels).fillna("–"),
                "Provider": show[C.COMPANY],
                "Quality vs best": (show["quality_vs_best"] * 100).round(1).astype(str) + "%",
                f"Expected ({C.IMPACTS[metric]['unit']})": show["impact_p50"].round(4),
                "Estimate uncertainty": "±" + (show["energy_cv"] * 100).round(0).astype(int).astype(str) + "%",
                f"Robust P90 ({C.IMPACTS[metric]['unit']})": show["impact_p90"].round(4),
                f"Cautious ({C.IMPACTS[metric]['unit']})": show["impact_cautious"].round(4),
                f"Saving vs {bl[C.MODEL]}": (show["savings_vs_best"] * 100).round(0).astype(int).astype(str) + "%",
                "First token (s)": show[C.TTFT].round(1),
                "Score estimated": show[f"imp_{task}"].map({True: "yes", False: ""}),
            }
        )
        st.dataframe(table, hide_index=True, **FULL_WIDTH)

        with st.expander("Eco-label: every model graded from A to E for this task", expanded=True):
            st.caption(
                "Like an appliance energy label, for the models that meet your quality floor "
                f"({floor:.0%} of the best usable score on {', '.join(C.TASKS[task].benchmarks)}). A cross-efficiency "
                "Data Envelopment Analysis (the method of the 'How Hungry is AI?' benchmark) scores how much quality "
                "each model delivers for its energy, carbon and water, judged with every other model's weights. "
                "A = top 20% of qualifying models, E = bottom 20%. Models below the floor are not graded."
            )
            counts = eco["label"].value_counts()
            st.markdown(
                " ".join(f"{label_badge(letter)} {counts.get(letter, 0)}" for letter in E.LABELS)
                + f" &nbsp; {counts.get(E.BELOW_FLOOR, 0)} models below the floor",
                unsafe_allow_html=True,
            )
            top = eco[eco["label"] != E.BELOW_FLOOR].head(15).iloc[::-1]
            fig_eco = px.bar(
                top,
                x="eco_score",
                y=C.MODEL,
                orientation="h",
                color="label",
                color_discrete_map=E.LABEL_COLORS,
                category_orders={"label": E.LABELS},
                text=top["label"],
                hover_data={"quality": ":.1f", "energy_wh": ":.3f", "eco_score": ":.1f", "label": False},
                labels={"eco_score": "Eco-efficiency score (0 to 100)", C.MODEL: "", "label": "Label"},
            )
            fig_eco.update_layout(
                height=440, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white", showlegend=False
            )
            fig_eco.update_traces(textangle=0, textposition="inside", insidetextanchor="end", textfont_size=13)
            fig_eco.update_yaxes(categoryorder="array", categoryarray=top[C.MODEL].tolist())
            fig_eco.update_xaxes(gridcolor="#eef2f0")
            st.plotly_chart(fig_eco, **FULL_WIDTH)
            st.dataframe(
                pd.DataFrame(
                    {
                        "Label": eco["label"],
                        "Model": eco[C.MODEL],
                        "Eco-score": eco["eco_score"].round(1),
                        f"{C.TASKS[task].label} score": eco["quality"].round(1),
                        "Quality vs best": (eco["quality_vs_best"] * 100).round(0).astype(int).astype(str) + "%",
                        "Energy per query (Wh)": eco["energy_wh"].round(3),
                    }
                ),
                hide_index=True,
                height=260,
                **FULL_WIDTH,
            )

        with st.expander("Reasoning effort: same model, different thinking budgets"):
            family = cand[cand["base_model"] == ch["base_model"]]
            if family["effort"].notna().sum() < 2:
                family = cand[cand["effort"].notna() & cand["base_model"].str.startswith("GPT-5")]
                st.caption("The recommended model has a single effort level. Example with the GPT-5 family:")
            fam = family.assign(impact=O.impact(family, metric, "expected")).sort_values("impact")
            fam_q = fam[f"q_{task}"]
            fig2 = px.bar(
                fam,
                x=C.MODEL,
                y="impact",
                text=fam_q.round(0).astype("Int64").astype(str) + " pts",
                labels={"impact": f"{C.IMPACTS[metric]['label']} per query ({C.IMPACTS[metric]['unit']})", C.MODEL: ""},
                color_discrete_sequence=[GREEN],
            )
            fig2.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white")
            st.plotly_chart(fig2, **FULL_WIDTH)
            st.caption(
                "Bar labels show the task quality score. Higher effort means longer thinking and more energy per answer."
            )

        with st.expander("Answer length: same model, shorter answers"):
            profile = O.length_profile(df_all, ch[C.MODEL], latest_date, metric)
            if profile.empty:
                st.caption("No length breakdown is available for this model in the latest snapshot.")
            else:
                profile["label"] = (
                    profile[C.LENGTH] + " (" + profile["tokens"].astype(int).map("{:,}".format) + " tokens)"
                )
                fig3 = px.bar(
                    profile,
                    x="label",
                    y="impact",
                    text=profile["impact"].map(lambda v: f"{v:.2f}"),
                    labels={
                        "impact": f"{C.IMPACTS[metric]['label']} per query ({C.IMPACTS[metric]['unit']})",
                        "label": "",
                    },
                    color_discrete_sequence=[GREEN],
                )
                fig3.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white")
                st.plotly_chart(fig3, **FULL_WIDTH)
                extra = O.shorter_answer_saving(profile, length)
                if length != "Short" and extra is not None:
                    st.success(
                        f"Asking {ch[C.MODEL]} for Short answers (300 tokens) instead of {length} avoids "
                        f"{extra * 100:.0f}% more {C.IMPACTS[metric]['label'].lower()} per query."
                    )
                st.caption(
                    f"{ch[C.MODEL]} in the latest snapshot. Asking for concise answers or setting a maximum output length "
                    "is a second lever, on top of choosing the model and its reasoning effort. Reasoning models gain "
                    "less, because their hidden thinking tokens do not shrink with the answer."
                )

# ----------------------------------------------------------------------------------------------------------------------
# Tab 2: team plan (linear programme)
# ----------------------------------------------------------------------------------------------------------------------
with tab_team:
    st.markdown(
        "Plan a team's AI use under a footprint budget. The optimiser (a linear programme) splits each task's traffic across models to keep the most quality for the budget you set."
    )
    defaults = {
        "coding": 30,
        "general": 20,
        "writing": 15,
        "reasoning": 10,
        "agentic": 10,
        "long_context": 5,
        "factual": 5,
        "math": 5,
    }
    cols = st.columns(4)
    mix = {}
    for i, (key, task_def) in enumerate(C.TASKS.items()):
        mix[key] = cols[i % 4].number_input(
            f"{task_def.label} (%)", 0, 100, defaults.get(key, 0), step=5, key=f"mix_{key}"
        )
    c1, c2 = st.columns([1, 2])
    volume = c1.number_input("Requests per month", 1_000, 1_000_000_000, 500_000, step=50_000)
    budget_share = c2.slider("Footprint budget (share of the best-model plan)", 10, 100, 40, format="%d%%") / 100

    if sum(mix.values()) <= 0:
        st.warning("Set at least one task share above zero.")
    else:
        team_constraints = O.Constraints(0.0, float(max_ttft), companies, exclude_imputed=exclude_imputed)
        try:
            free = O.team_plan(cand, mix, None, team_constraints, metric, mode)
            plan = O.team_plan(
                cand, mix, free.baseline_impact_per_request * budget_share, team_constraints, metric, mode
            )
            frontier = O.team_frontier(cand, mix, team_constraints, metric, mode)
        except ValueError as exc:
            st.error(str(exc))
            plan = None
        if plan is not None and plan.status != "optimal":
            st.warning("This budget is below the greenest possible plan. Raise the budget.")
        elif plan is not None:
            unit = C.IMPACTS[metric]["unit"]
            monthly_base = plan.baseline_impact_per_request * volume
            monthly_plan = plan.impact_per_request * volume
            yearly_saved = (monthly_base - monthly_plan) * 12
            m1, m2, m3 = st.columns(3)
            m1.metric("Footprint avoided", f"{plan.savings * 100:.0f}%")
            m2.metric("Quality kept", f"{plan.quality * 100:.1f}%")
            if metric == "carbon":
                f = equivalence_factors()
                m3.metric(
                    "Saved per year",
                    f"{yearly_saved / 1e6:,.2f} tCO₂e",
                    help=f"About {yearly_saved / 1e6 / f['car_t_per_year']:,.1f} petrol cars driven for a year (factor from the dataset's equivalence columns).",
                )
            elif metric == "water":
                f = equivalence_factors()
                m3.metric(
                    "Saved per year",
                    f"{yearly_saved / 1e6:,.1f} m³",
                    help=f"Annual drinking water of about {yearly_saved / 1e6 / f['person_water_kl']:,.0f} people (factor from the dataset).",
                )
            else:
                m3.metric("Saved per year", f"{yearly_saved / 1e6:,.2f} MWh")

            left, right = st.columns([1.1, 1])
            with left:
                alloc = plan.allocation.copy()
                alloc["Task"] = alloc["task"].map(lambda k: C.TASKS[k].label)
                alloc["Traffic share"] = (alloc["share"] * 100).round(0).astype(int).astype(str) + "%"
                alloc["Quality vs best"] = (alloc["quality"] * 100).round(1).astype(str) + "%"
                alloc[f"{unit} per query"] = alloc["impact"].round(4)
                st.dataframe(
                    alloc[["Task", "model", "Traffic share", "Quality vs best", f"{unit} per query"]].rename(
                        columns={"model": "Model"}
                    ),
                    hide_index=True,
                    **FULL_WIDTH,
                )
            with right:
                if not frontier.empty:
                    figf = go.Figure()
                    figf.add_trace(
                        go.Scatter(
                            x=frontier["impact"],
                            y=frontier["quality"] * 100,
                            mode="lines+markers",
                            line=dict(color=GREEN),
                            name="Best quality for each budget",
                        )
                    )
                    figf.add_trace(
                        go.Scatter(
                            x=[plan.impact_per_request],
                            y=[plan.quality * 100],
                            mode="markers",
                            marker=dict(size=14, color=DARK),
                            name="Your plan",
                        )
                    )
                    figf.add_trace(
                        go.Scatter(
                            x=[plan.baseline_impact_per_request],
                            y=[100],
                            mode="markers",
                            marker=dict(size=12, color="#d93025", symbol="x"),
                            name="Best model for every task",
                        )
                    )
                    figf.update_layout(
                        height=360,
                        margin=dict(l=10, r=10, t=30, b=10),
                        plot_bgcolor="white",
                        legend=dict(orientation="h", y=1.12),
                        xaxis_title=f"Average {unit} per request",
                        yaxis_title="Quality kept (%)",
                    )
                    st.plotly_chart(figf, **FULL_WIDTH)
            st.caption(
                f"Monthly footprint: {fmt_impact(monthly_plan, metric)} with this plan vs {fmt_impact(monthly_base, metric)} with the best model for every task."
            )

            st.markdown("##### Footprint report")
            st.caption(
                "A file to attach to sustainability or internal reporting: carbon, energy and water per month and "
                "per year against the best-model baseline, and the traffic split per task. Figures are modelled estimates."
            )
            report_settings = {
                "Data snapshot": f"{latest_date:%d %b %Y} (master_environmental_dataset.csv)",
                "Generated": pd.Timestamp.now().strftime("%d %b %Y %H:%M"),
                "Footprint minimised": C.IMPACTS[metric]["label"],
                "Planning mode": "Robust (DriftGuard P90)" if mode == "robust" else "Expected (latest value)",
                "Answer length": f"{length} ({C.LENGTH_TOKENS[length]:,} output tokens)",
                "Max wait for the first token": f"{max_ttft} s",
                "Allowed providers": ", ".join(companies) if companies else "none",
                "Imputed benchmark scores": "excluded" if exclude_imputed else "allowed",
                "Requests per month": f"{volume:,}",
                "Footprint budget": f"{budget_share:.0%} of the best-model plan",
                "Task mix": ", ".join(f"{C.TASKS[k].label} {v}%" for k, v in mix.items() if v > 0),
            }
            team_report = RP.build_team_report(
                cand, mix, plan, int(volume), team_constraints, metric, mode, report_settings, equivalence_factors()
            )
            r1, r2 = st.columns(2)
            r1.download_button(
                "Download report (PDF)",
                RP.to_pdf(team_report),
                file_name="rightsize-footprint-report.pdf",
                mime="application/pdf",
                type="primary",
                **FULL_WIDTH,
            )
            r2.download_button(
                "Download data (CSV)",
                RP.to_csv(team_report),
                file_name="rightsize-footprint-report.csv",
                mime="text/csv",
                **FULL_WIDTH,
            )

# ----------------------------------------------------------------------------------------------------------------------
# Tab 3: gateway demo
# ----------------------------------------------------------------------------------------------------------------------
with tab_gateway:
    st.markdown(
        "Type a request as a user would. RightSize detects the task, the answer length and the difficulty, then picks the configuration. No model is called: the router is a keyword scorer, so routing itself costs no inference."
    )
    examples = {
        "Fix a bug": "My Python function raises a KeyError when the dict is empty, can you debug it and add a unit test?",
        "Write an email": "Write a short email to a client to reschedule tomorrow's meeting, polite tone.",
        "Analyse a contract": "Here is the attached contract (40 pages). Find the termination clauses and summarise the risks in a detailed report.",
        "Quick fact": "What is the capital of Australia?",
    }
    if "gateway_prompt" not in st.session_state:
        st.session_state.gateway_prompt = examples["Fix a bug"]
    ex_cols = st.columns(len(examples))
    for col, (name, text) in zip(ex_cols, examples.items()):
        if col.button(name, **FULL_WIDTH):
            st.session_state.gateway_prompt = text
    prompt = st.text_area("Request", key="gateway_prompt", height=110)
    decision = router.route(prompt)
    g1, g2, g3 = st.columns(3)
    g_task = g1.selectbox(
        "Detected task", list(C.TASKS), index=list(C.TASKS).index(decision.task), format_func=lambda k: C.TASKS[k].label
    )
    g_len = g2.selectbox("Expected answer length", C.LENGTH_ORDER, index=C.LENGTH_ORDER.index(decision.length))
    g3.metric("Router confidence", f"{decision.confidence * 100:.0f}%")
    if decision.matches:
        st.markdown(
            " ".join(f'<span class="rs-pill">{w}</span>' for words in decision.matches.values() for w in words[:4]),
            unsafe_allow_html=True,
        )

    d1, d2, d3 = st.columns(3)
    g_diff = d1.selectbox(
        "Detected difficulty",
        C.DIFFICULTY_ORDER,
        index=C.DIFFICULTY_ORDER.index(decision.difficulty),
        format_func=str.capitalize,
        help="Easy requests do not need the best model; hard ones stay close to it. You can override it.",
    )
    g_floor = C.DIFFICULTY_FLOOR[g_diff]
    d2.metric("Quality floor applied", f"{g_floor:.0%}", help="Share of the best usable model's score to keep.")
    d3.caption("Floors: easy 80%, medium 90%, hard 95% of the best usable model.")
    if decision.difficulty_matches:
        d3.markdown(
            " ".join(f'<span class="rs-pill">{w}</span>' for w in decision.difficulty_matches[:5]),
            unsafe_allow_html=True,
        )

    g_cand = candidates(g_len)
    g_rec = O.recommend(
        g_cand,
        g_task,
        O.Constraints(g_floor, float(max_ttft), companies, exclude_imputed=exclude_imputed),
        metric,
        mode,
    )
    if g_rec.choice is not None:
        if "saved" not in st.session_state:
            st.session_state.saved, st.session_state.requests = 0.0, 0
        g_labels = eco_table(g_len, g_task, mode, g_floor).set_index(C.MODEL)["label"]
        choice_impact = float(g_rec.choice["impact"])
        base_impact = float(g_rec.baseline["impact"])

        g_profile = O.length_profile(df_all, g_rec.choice[C.MODEL], latest_date, metric)
        extra = O.shorter_answer_saving(g_profile, g_len)
        short_tip = False
        if g_len != "Short" and extra is not None and extra > 0.005:
            short_tip = st.toggle(
                f"Also ask for a short answer (about 300 tokens): {extra * 100:.0f}% less on this model",
                value=False,
                help="Answer length is a second lever on top of the model choice. Values from the same model's Short row.",
            )
        if short_tip:
            choice_impact *= 1 - extra

        total_saving = 1 - choice_impact / base_impact if base_impact > 0 else 0.0
        a, b, c = st.columns(3)
        a.markdown(
            f'<div class="rs-card"><h4>Route to</h4><div class="big">{g_rec.choice[C.MODEL]}'
            f"{label_badge(g_labels.get(g_rec.choice[C.MODEL]))}</div>"
            f'<div class="sub">{"short answer" if short_tip else g_len.lower() + " answer"}</div></div>',
            unsafe_allow_html=True,
        )
        b.markdown(
            f'<div class="rs-card"><h4>Instead of</h4><div class="big">{g_rec.baseline[C.MODEL]}'
            f"{label_badge(g_labels.get(g_rec.baseline[C.MODEL]))}</div>"
            f'<div class="sub">best usable model, {g_len.lower()} answer</div></div>',
            unsafe_allow_html=True,
        )
        c.metric(
            f"{C.IMPACTS[metric]['label']} avoided",
            f"{total_saving * 100:.0f}%",
            f"{fmt_impact(base_impact - choice_impact, metric)} on this request",
        )
        if short_tip:
            st.markdown("Instruction added to the request:")
            st.code("Answer concisely, in 150 words or fewer.", language=None)
        if st.button("Send request (simulate)", type="primary"):
            st.session_state.saved += float(base_impact - choice_impact)
            st.session_state.requests += 1
        st.caption(
            f"Session: {st.session_state.requests} simulated requests, {fmt_impact(st.session_state.saved, metric)} avoided."
        )

# ----------------------------------------------------------------------------------------------------------------------
# Tab 4: evidence
# ----------------------------------------------------------------------------------------------------------------------
with tab_evidence:
    if summary is None:
        st.info("Run `python -m rightsize.pipeline` to generate the backtest results.")
    else:
        st.markdown("#### Walk-forward backtest, 8 tasks, weekly decisions")
        st.caption(
            "Each week every policy picks one model per task with the data available that day; the choice is scored on the real footprint of the following week. Constraints: quality floor 90% of the best usable model, first token within 30 s, Medium answers, carbon."
        )
        view = summary.copy()
        view_t = pd.DataFrame(
            {
                "Policy": view["label"],
                "CO₂ avoided": view["savings_pct"].round(1).astype(str) + "%",
                "Worst week": view["worst_week_savings_pct"].round(1).astype(str) + "%",
                "Quality vs best": view["quality_vs_best_pct"].round(1).astype(str) + "%",
                "Below quality floor": view["below_floor_pct"].round(1).astype(str) + "%",
                "Weeks above plan": view["above_prediction_pct"].round(1).astype(str) + "%",
            }
        )
        st.dataframe(view_t, hide_index=True, **FULL_WIDTH)
        plot_df = view[view["policy"] != "best"]
        figb = px.bar(
            plot_df,
            x="savings_pct",
            y="label",
            orientation="h",
            text=plot_df["savings_pct"].round(0).astype(int).astype(str) + "%",
            color="policy",
            color_discrete_map={
                "flagship": "#cfd8d3",
                "static": "#a8d5ba",
                "rightsize": "#4cb07a",
                "rightsize_robust": GREEN,
                "rightsize_cautious": DARK,
                "oracle": "#9aa5a0",
            },
            labels={"savings_pct": "CO₂ avoided vs best model per task (%)", "label": ""},
        )
        figb.update_layout(height=330, showlegend=False, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white")
        st.plotly_chart(figb, **FULL_WIDTH)

        weekly = results.get("weekly")
        if weekly is not None:
            wk = (
                weekly.dropna(subset=["realized", "baseline_realized"])
                .groupby(["date", "policy"])
                .agg(r=("realized", "mean"), b=("baseline_realized", "mean"))
                .reset_index()
            )
            wk["savings"] = (1 - wk["r"] / wk["b"]) * 100
            wk = wk[wk["policy"].isin(["flagship", "static", "rightsize_robust"])]
            wk["Policy"] = wk["policy"].map(POLICY_LABELS)
            figw = px.line(
                wk,
                x="date",
                y="savings",
                color="Policy",
                labels={"savings": "CO₂ avoided that week (%)", "date": ""},
                color_discrete_sequence=["#b0bab5", "#7cc8a0", GREEN],
            )
            figw.add_hline(y=0, line=dict(color="#d93025", width=1))
            figw.update_layout(
                height=320,
                margin=dict(l=10, r=10, t=10, b=10),
                plot_bgcolor="white",
                legend=dict(orientation="h", y=1.15),
            )
            st.plotly_chart(figw, **FULL_WIDTH)
            st.caption(
                "Below the red line, a policy emitted more than simply using the best model. A single flagship sometimes does; a choice made once slowly goes stale."
            )

        st.markdown("#### DriftGuard: how high could a model's footprint go next week?")
        fv = results.get("forecast_volatility")
        fe = results.get("forecast_eval")
        c1, c2 = st.columns([1.2, 1])
        if fv is not None:
            long = fv.melt(
                id_vars="group",
                value_vars=["coverage_driftguard", "coverage_constant"],
                var_name="method",
                value_name="coverage",
            )
            long["method"] = long["method"].map(
                {"coverage_driftguard": "DriftGuard P90", "coverage_constant": "Constant safety margin"}
            )
            figv = px.bar(
                long,
                x="group",
                y="coverage",
                color="method",
                barmode="group",
                text=long["coverage"].round(0).astype(int).astype(str) + "%",
                color_discrete_map={"DriftGuard P90": GREEN, "Constant safety margin": "#cfd8d3"},
                labels={"coverage": "Weeks under the bound (%)", "group": ""},
            )
            figv.add_hline(y=90, line=dict(color=DARK, dash="dash"), annotation_text="target 90%")
            figv.update_layout(
                height=330,
                margin=dict(l=10, r=10, t=10, b=10),
                plot_bgcolor="white",
                legend=dict(orientation="h", y=1.15),
                yaxis_range=[60, 100],
            )
            c1.plotly_chart(figv, **FULL_WIDTH)
        if fe is not None:
            c2.dataframe(fe.drop(columns=["kind"]).round(3), hide_index=True, **FULL_WIDTH)
            c2.caption(
                "Out-of-sample from 15 Jan 2026, refitting every 4 weeks as in production. The latest value is the best point forecast (the series behave like a random walk), so DriftGuard focuses on the risk bound: its coverage is about the same for stable and volatile models, while a constant margin over-protects stable models and under-protects volatile ones."
            )

        sens = results.get("backtest_sensitivity")
        if sens is not None:
            st.markdown("#### Sensitivity: does the result hold under other settings?")
            sv = sens[sens["policy"].isin(["rightsize_robust", "flagship", "static"])].copy()
            sv["Scenario"] = sv["scenario"].map(lambda s: ", ".join(f"{k} = {v}" for k, v in json.loads(s).items()))
            pivot = sv.pivot_table(index="Scenario", columns="label", values="savings_pct").round(1)
            st.dataframe(pivot, **FULL_WIDTH)

        imp = results.get("imputation")
        if imp:
            st.markdown("#### Quality imputation model")
            st.write(
                f"Hiding 15% of known benchmark scores at random (30 repeats, {imp['held_out_cells']:,} cells), the imputer recovers them with a mean "
                f"error of **{imp['mae_imputer_points']:.1f} points**, versus {imp['mae_column_mean_points']:.1f} points for a column average "
                f"(**{imp['error_reduction_pct']:.0f}% lower error**)."
            )

        rev = results.get("router_eval")
        if rev and "test" in rev:
            test = rev["test"]
            st.markdown("#### Request router")
            st.write(
                f"On {test['n']} held-out prompts in English and French (never used to tune the keywords), the router picks "
                f"the right task for **{test['accuracy'] * 100:.1f}%** of them "
                f"(English {test['by_lang'].get('en', 0) * 100:.0f}%, French {test['by_lang'].get('fr', 0) * 100:.0f}%)."
            )
            per_task = pd.DataFrame(
                {
                    "Task": [C.TASKS[k].label for k in test["by_task"]],
                    "Accuracy": [f"{v * 100:.0f}%" for v in test["by_task"].values()],
                }
            )
            st.dataframe(per_task, hide_index=True, **FULL_WIDTH)
            diff = test.get("difficulty")
            if diff:
                st.write(
                    f"**Difficulty** (sets the quality floor: easy 80%, medium 90%, hard 95%): "
                    f"{diff['accuracy'] * 100:.1f}% exactly right and {diff['within_one_level'] * 100:.0f}% within one "
                    f"level on the same held-out prompts; {diff['hard_rated_easy']} hard requests rated easy. "
                    f"{diff['under_rated'] * 100:.0f}% are rated one level too easy (a slightly lower floor) and "
                    f"{diff['over_rated'] * 100:.0f}% one level too hard (a missed saving only)."
                )
            st.caption(
                "The prompts and their labels were written by the RightSize authors, so accuracy on real user prompts "
                "may be lower. Users can always override the detected task and difficulty."
            )

# ----------------------------------------------------------------------------------------------------------------------
# Tab 5: data and method
# ----------------------------------------------------------------------------------------------------------------------
with tab_data:
    dq = results.get("data_quality", {})
    a, b, c, d = st.columns(4)
    a.metric("Rows after cleaning", f"{dq.get('clean_rows', len(df_all)):,}")
    b.metric("Duplicates removed", f"{dq.get('duplicates_removed', 0):,}")
    c.metric("Models", dq.get("models", df_all[C.MODEL].nunique()))
    d.metric("Fresh data until", f"{pd.Timestamp(dq['live_end']):%d %b %Y}" if dq.get("live_end") else "n/a")
    st.markdown(
        f"""
**Data quality finding.** From **{pd.Timestamp(dq.get("frozen_from", latest_date)):%d %B %Y}** onwards, every model's footprint stays identical
from one snapshot to the next, although daily snapshots continue until November 2026. RightSize detects this automatically
(`rightsize.data.detect_frozen_start`), trains and evaluates only on the fresh period, and uses the latest snapshot for current recommendations.

**Method in four steps**

1. **Clean**: parse percentages, thousands separators and Unicode minus signs; merge duplicate model names; remove {dq.get("duplicates_removed", 0)} duplicate rows.
2. **Score quality per task**: each task maps to benchmarks (for example Coding: LiveCodeBench and SciCode). Missing scores are filled by an iterative Bayesian-ridge imputer fitted within the same snapshot, because the Intelligence Index was re-scaled during the period.
3. **Price the risk**: DriftGuard, a gradient-boosted quantile model with normalised split-conformal calibration, gives each model a P90 bound on next week's energy per query. Carbon and water follow from host factors (grid carbon intensity, WUE, PUE).
4. **Decide**: per task, the lowest-impact model above the quality floor and under the latency cap; per team, a linear programme that maximises quality under a budget.
5. **Eco-label A to E**: a cross-efficiency Data Envelopment Analysis turns energy, carbon and water per query into a quality-per-footprint score for each task; models are graded in fifths (A = top 20%).
6. **Gateway**: the router detects the task, the answer length and the difficulty of a request; the quality floor follows the difficulty (easy 80%, medium 90%, hard 95%), and a short-answer option shows the extra saving from asking for 300 tokens.

**Limitations.** Footprints are modelled estimates, not meter readings. Benchmarks approximate real task quality. Part of the difference between models comes from the host's grid, not from the model itself. The router is a keyword heuristic.

**Data disclosure.** Only `master_environmental_dataset.csv` is used. No external data.
"""
    )
    st.markdown("##### Latest snapshot used for recommendations")
    show_cols = [C.MODEL, C.COMPANY, C.HOST, C.SIZE, C.TTFT, C.TPS, C.ENERGY, C.CARBON, C.WATER]
    st.dataframe(cand[show_cols + ["energy_p90"]].sort_values(C.ENERGY).round(3), hide_index=True, **FULL_WIDTH)
