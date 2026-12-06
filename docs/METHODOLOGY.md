# RightSize methodology

This document explains every step from the raw CSV to a recommendation, and how each step is evaluated. Code references point to the `rightsize/` package.

## 1. Target, success metric and baseline

RightSize targets a **decision**: which model configuration to use for which task, under quality, latency and footprint constraints.

| Item | Choice | Why |
|---|---|---|
| Target | The configuration (model + reasoning effort, at a given answer length) chosen for each task, refreshed weekly | This is the decision users actually make, and the one that drives the footprint |
| Success metric | Realised footprint avoided (carbon by default; energy and water also reported), at a quality floor of 90% of the best usable model, with no quality-floor breaches | Savings only count if quality is kept |
| Baseline | The best usable model for each task (highest benchmark score, first token within 30 s) | This is the default most users follow: "use the best model" |
| Upper bound | A hindsight oracle that picks the greenest qualifying model knowing next week's real footprint | Shows how much of the possible saving is captured |

## 2. Data preparation (`rightsize/data.py`)

- **Numbers written as text**: percentages ("76%"), thousands separators ("1,079"), a Unicode minus sign ("−11") and "--" for missing values are parsed into floats.
- **Duplicates**: 519 rows repeat a (date, model, length) key; the last one is kept.
- **Aliases**: "Gemini 2.5 Pro (AI_Studio)" and "Gemini 2.5 Pro (AI Studio)" are merged.
- **Empty columns**: "Chatbot Arena" is empty throughout and is dropped.
- **Derived columns**: base model and reasoning effort (from names such as "GPT-5 mini (high)"), context window in thousands of tokens, size rank.
- **Impact factors**: in the dataset, carbon is energy times the grid carbon intensity (CIF), and total water is energy times (WUE site / PUE + WUE source). A unit test checks these identities on every row, so one energy forecast gives all three impacts.
- **Frozen period**: from 19 May 2026, per-query values no longer change between snapshots, although daily snapshots continue until November 2026; from mid-July to late October they contain almost only Long answers. Extra Long rows stop on 7 July 2026, so recommendations for each answer length use that length's own latest snapshot. `detect_frozen_start` finds the first date after which fewer than 20% of series change, ignoring one-off corrections. Training and evaluation use the fresh period only (10 Sep 2025 to 18 May 2026). Current recommendations use the latest snapshot.

## 3. Quality per task (`rightsize/quality.py`)

Eight tasks map to the benchmarks that measure them:

| Task | Benchmarks |
|---|---|
| General assistant | Artificial Analysis Intelligence Index |
| Coding | LiveCodeBench, SciCode |
| Agents and tool use | Terminal-Bench Hard, τ²-Bench Telecom |
| Analysis and reasoning | GPQA Diamond, Humanity's Last Exam |
| Mathematics | AIME 2025 |
| Writing and instructions | IFBench |
| Long documents | AA-LCR |
| Factual Q&A | AA-Omniscience Accuracy, AA-Omniscience Non-Hallucination Rate |

Benchmarks with very low coverage (AIME 2024, Math 500, HumanEval, MMLU-Pro) are not used.

**Imputation model.** About a quarter of the benchmark cells are empty. An `IterativeImputer` with Bayesian ridge regression predicts each missing benchmark from the others, fitted on the models of the same snapshot. Scores are only compared within a snapshot, because the Intelligence Index was re-scaled during the period (GPT-5 high moved from 67 to 45).

**Evaluation.** 15% of the known scores are hidden at random, 30 times; the imputer recovers them with a mean absolute error of about 6.7 points, versus 15.7 points for a column average (about 58% lower error). The app flags every recommendation whose quality score was imputed, and a switch excludes imputed scores entirely.

## 4. DriftGuard risk model (`rightsize/forecast.py`)

**Question.** How high could a model's footprint per query go over the next 7 days?

**Features** per (model, length, day), using only past data: latest log energy; 7, 14 and 30-day means, standard deviations, minimum and maximum; deviation from the 30-day mean; week-on-week trend; log time to first token and its deviation; log tokens per second; number of observations; age of the series; size class; reasoning flag; output tokens; day of week; host, hardware and company (categorical).

**Target.** Mean log energy over the next 7 days, minus today's log energy.

**Model.** `HistGradientBoostingRegressor` with a quantile loss at 0.9. The prediction is then widened with **normalised split-conformal calibration**: on the most recent weeks (at most 84 days, never more than a third of the history), the scores (actual − predicted) / recent volatility give a quantile shift that targets 90% coverage. Volatility scaling is what lets the bound be tight for stable models and wide for volatile ones.

**Point forecast.** Time-based tests show the latest observed value is the best point forecast (lower error than a 14-day average and than the boosted median): the series behave close to a random walk. RightSize therefore uses the latest value as P50 and spends its modelling effort on the risk bound.

**Evaluation.** Out-of-sample from 15 January 2026, refitting every 4 weeks as in production. Compared with a constant safety margin calibrated the same way, DriftGuard's coverage is about the same for stable, medium and volatile models, while the constant margin over-protects stable models and under-protects volatile ones. See `results/forecast_eval.csv` and `results/forecast_volatility.csv`.

**Use.** In robust mode, models are ranked by their P90 footprint, so a model that is cheap on average but swings a lot is penalised.

## 5. Estimate uncertainty (`rightsize/optimizer.py`)

DriftGuard covers how much a footprint may move over time. The dataset also says how uncertain each estimate is today: every impact comes with a standard deviation (the `Std Combined ...` columns). Relative to the mean, it ranges from 4% to 59% depending on the model, and it is the same for energy, carbon and water, which are proportional.

RightSize uses it in two ways:

- **Shown**: error bars of ±1 standard deviation on the recommendation chart, and an "Estimate uncertainty" column in the options table and the CLI.
- **Planned for**: the **cautious** mode ranks models by DriftGuard's P90 multiplied by (1 + 1.2816 × relative standard deviation), where 1.2816 is the one-sided 90% quantile of a normal distribution. The bound covers both the week-to-week drift and the uncertainty of today's estimate; adding the two margins makes it deliberately conservative.

The backtest scores choices on the dataset's own estimates, so it cannot show that cautious choices are "more correct"; it shows what the extra caution costs. The answer: 0.4 points of savings (58.9% instead of 59.3%), while the realised footprint exceeds the planned bound in 3.8% of weeks instead of 14.4%.

## 6. Decisions (`rightsize/optimizer.py`)

**Per task.** Among models that respond within the latency cap and belong to allowed providers, the baseline is the one with the best task score. RightSize recommends the model with the lowest impact (P50 or P90) whose task score is at least the quality floor times the baseline's score.

**Per team.** For a task mix with shares *w_t*, variables *x_tm* give the share of task *t*'s traffic sent to model *m*. The linear programme maximises Σ *w_t* *x_tm* *q_tm* subject to Σ *w_t* *x_tm* *I_m* ≤ budget, Σ_m *x_tm* = 1 and 0 ≤ *x* ≤ 1, where *q* is quality relative to the task's best usable model and *I* the impact per query. Pairs below 60% relative quality are excluded. SciPy's HiGHS solver returns the optimum in milliseconds; sweeping the budget draws the Pareto frontier.

## 7. Walk-forward backtest (`rightsize/backtest.py`)

Every 7 days from late October 2025 to May 2026, each policy chooses one model per task with the data available that day; DriftGuard is retrained every 4 weeks. The choice is scored on the mean footprint of that model over the following 7 days. Policies: best model per task (baseline), one flagship for everything, RightSize chosen once, RightSize weekly (latest value), RightSize weekly (DriftGuard P90), and the hindsight oracle. The sensitivity analysis repeats the backtest with quality floors of 80% and 95%, no latency cap, a 10 s cap, water and energy as the metric, and long answers (`results/backtest_sensitivity.csv`).

## 8. Request router (`rightsize/router.py`)

A transparent keyword scorer in English and French assigns a prompt to a task and estimates the answer length. Weighted keywords (with prefix stems for French verb forms) are complemented by a few structural patterns: page counts point to long documents, equations to mathematics, code syntax to coding. It runs no model, so routing has no inference footprint of its own. The app and the CLI show the matched words, and the user can override the result.

**Evaluation.** Two labelled sets were written before measuring: a development set of 40 prompts used to tune the keywords, and a test set of 80 prompts (10 per task, English and French) that was never used for tuning. The first version scored 55% on the development set; after tuning, it scores 97.5% on the development set and **97.5% on the held-out test set** (English 98.3%, French 95.2%). The two test errors are small-talk requests that contain a factual-sounding word. Because the same authors wrote the prompts and the keywords, accuracy on real user prompts may be lower. Results: `results/router_eval.json`.

**Difficulty.** The router also rates each request easy, medium or hard from English and French cues ("prove", "step by step", "trade-offs", "démontrer" for hard; "what is", "translate", "qui a" for easy) and its length (over 250 words counts as hard; 12 words or fewer with no hard cue leans easy). Maths, reasoning, agentic and long-document requests are never rated easy. The difficulty sets the quality floor: 80% of the best usable model's score for easy, 90% for medium and 95% for hard (`config.DIFFICULTY_FLOOR`).

**Difficulty evaluation.** Every prompt of both evaluation sets also carries a difficulty label, written before the estimator was run on them; the estimator was not tuned afterwards. On the held-out set it is exactly right for 57.5% of prompts and within one level for 100%, and it never rates a hard request as easy. Most errors fall back to medium: 20 of 33 easy prompts are rated medium (a missed saving) and 13 of 18 hard prompts are rated medium (a 90% floor instead of 95%). Users can override the difficulty in the app.

**Short answers.** For the chosen model, `optimizer.length_profile` reads the dataset's rows for each answer length (Short to Extra Long) on the latest snapshot, and `shorter_answer_saving` gives the saving of asking for a short answer. The gateway then adds a one-line instruction ("Answer concisely, in 150 words or fewer.") to the request.

## 9. Eco-label (`rightsize/ecolabel.py`)

Only models whose task score reaches the quality floor (90% of the best score by default, the user's floor in the app) are graded; the others are marked "below floor". Without this rule, a model with 17% of the best coding score earned an A on the latest snapshot simply for being cheap. For one task, each eligible model is a decision-making unit with one output (its task quality score) and three inputs (energy, carbon and water per query). Each column is scaled to a mean of 1. A CCR multiplier linear programme gives every model the weights most favourable to it; the cross-efficiency score then averages how every model looks under every other model's weights, which separates the many models that would all score 1 under plain CCR. Scores are ranked and the rank position r of n eligible models maps to label floor((r - 1) x 5 / n): fifths for large groups, and the best eligible model always gets an A. Inputs follow the selected planning mode (expected, robust or cautious). The label is relative to the models in the dataset for that task.

## 10. Footprint report (`rightsize/report.py`)

A team plan is exported as a PDF (settings, plan vs baseline per month and per year for carbon, energy and water, traffic split, notes) or a CSV (one row per task and model, then plan and baseline totals). Totals are the per-query impact times the monthly volume; the baseline is the best usable model for each task under the same latency and provider limits.

## 11. Command-line interface (`rightsize/cli.py`)

`python -m rightsize` exposes the decisions to developers and scripts: `tasks`, `recommend`, `route` and `plan`, each with a `--json` option. It uses the same code path as the app (`rightsize/service.py`).

## 12. Routing proxy (`rightsize/proxy.py`)

`python -m rightsize serve` starts an OpenAI-compatible server (FastAPI). A request for `rightsize/auto` goes through the router (task, difficulty, answer length; the length comes from `max_tokens` when the client sets it), then through the per-task recommendation with the difficulty's quality floor and the configured planning mode. In dry-run mode the reply describes the decision; in forward mode the request is sent to an OpenAI-compatible upstream, by default Vercel AI Gateway, with the model replaced by the chosen one and, for effort variants, the matching `reasoning_effort`.

Dataset models are matched to the upstream catalogue (`GET /v1/models`, refreshed hourly) by API ID without its date suffix, then by base model name; only matched models are eligible. The match ignores snapshot versions (for example "GPT-4o (Nov)" maps to `openai/gpt-4o`), so the served version may differ from the one the dataset measured.

Cost. The dataset has no prices, so the lowest-carbon qualifying model can be an expensive one: in a live OpenCode session every step went to o3. In forward mode the proxy reads per-token input and output prices from the upstream catalogue and estimates each request's cost as (request characters / 4) input tokens plus the answer length's output tokens. The `balanced` objective (default) ranks qualifying models by impact / baseline impact + cost / baseline cost, where the baseline is the best usable model; `cost` ranks by cost alone; `carbon` by footprint alone. The cost reported by the upstream in each response is summed in `/stats`, and an optional budget stops forwarding when reached. The estimate ignores prompt caching and hidden reasoning tokens, so real bills can be lower (cached prefixes) or higher (long reasoning).

Session affinity. A conversation is identified by a hash of its system prompt and first user message. It keeps its model for 30 minutes while that model still qualifies, because providers bill a cached prompt prefix at a fraction of the normal input price and a coding agent resends the same prefix on every step. When the request's difficulty raises the floor above the kept model, or the model is refused upstream, the proxy switches.

Two safeguards come from live testing. When the upstream refuses the chosen model (HTTP 400, 403, 404, 429 or 5xx), the request is retried with the next-greenest qualifying models, up to two; a model refused with 400, 403 or 404 is then skipped for an hour, but only once another model has succeeded, which shows the request itself was valid. When the client caps the output below 1,024 tokens, models that think before answering (reasoning variants, or a time to first answer token of 5 seconds or more in the dataset) are excluded, because hidden reasoning can consume the whole budget and leave an empty reply. The proxy keeps running totals of routed requests and footprint avoided, computed with the dataset's per-query estimates; prompts are not stored. Tests run against a mocked upstream, so no paid API is called in CI.

## 13. Limitations

- Footprints are modelled estimates from the dataset, not meter readings.
- Benchmarks approximate real task quality; users can raise the quality floor.
- Part of the gap between models comes from the host's grid carbon intensity, not from the model; minimising energy instead of carbon separates the two.
- The backtest covers about seven months of fresh data and 8 tasks with equal weights.
- The router and its difficulty estimate are keyword heuristics evaluated on prompts written by their authors; users can correct both.
- The eco-label ranks models against each other, not against an absolute standard.
- Through a gateway, a model may be served by another provider than the host the dataset measured, so real footprints can differ from the estimates.

## 14. Human review

RightSize recommends; people decide. In a team deployment, an administrator approves each weekly policy change, and users can override any routing decision. Recommendations based on imputed quality scores are flagged.
