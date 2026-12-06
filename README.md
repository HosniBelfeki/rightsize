# RightSize

> **▶ [Watch the demo video (2 min)](https://github.com/HosniBelfeki/rightsize/blob/main/docs/RightSize_demo.mp4)** · **[Pitch deck (9 slides, .pptx)](https://github.com/HosniBelfeki/rightsize/blob/main/RightSize_pitch_9slides_v3.pptx)**
>
> **▶ Demo videos on Google Drive:** [Video 1](https://drive.google.com/file/d/1KB1gVezbHnSRw56if1P9gUywsrnTtrNO/view?usp=sharing) · [Video 2](https://drive.google.com/file/d/1qu-RSTGAzNBUxCkdvDw03nxghArQTLb8/view?usp=sharing)

**Right-size every AI request.** RightSize recommends, for each task, the LLM configuration (model and reasoning effort) with the smallest environmental footprint that still meets the user's quality and speed requirements, and keeps that recommendation up to date as footprints drift.

**Live:** [landing page](https://rightsize-eta.vercel.app) · [Console demo](https://rightsize-console.vercel.app)

It works on `master_environmental_dataset.csv`: daily snapshots (September 2025 to November 2026) of 82 commercial language models from 8 providers, with their benchmark scores, speed, and estimated energy, carbon and water footprint per query.

| | |
|---|---|
| **Problem** | Teams default to the biggest model at the highest reasoning effort for every request. In the dataset, GPT-5 (high) uses 21.7 Wh per answer and GPT-5 mini (medium) 2.9 Wh, for an Intelligence Index of 45 vs 39. |
| **Users** | Team leads and CTOs who set AI usage policy, developers who pick a model per feature, sustainability and finance teams who report AI's footprint. |
| **Decision** | Which model, at which reasoning effort, for which task, under which quality, latency and footprint limits. |
| **Result** | In a walk-forward backtest over 29 weeks and 8 tasks: **59% less CO₂** than always using the best model per task, at **95% of its quality**, with **zero** decisions below the 90% quality floor, within **2%** of a hindsight oracle. |

![RightSize recommending a model for coding tasks](docs/images/app-recommend.png)

## Results

Walk-forward backtest: every week, each policy picks one model per task using only the data available that day; the choice is scored on the real footprint of the following week. Constraints: quality floor 90% of the best usable model, first token within 30 s, Medium answers (1,000 tokens), carbon. Period: October 2025 to May 2026 (the fresh part of the dataset, see [Data quality](#data-quality-finding)).

| Policy | CO₂ avoided | Worst week | Quality vs best | Decisions below floor | Weeks above plan |
|---|---|---|---|---|---|
| Best model per task (baseline) | 0% | 0% | 100% | 0% | |
| One flagship for everything | 17.0% | **−45.5%** | 93.3% | 23.2% | 68.1% |
| RightSize, chosen once | 48.9% | 29.4% | 92.7% | 18.3% | 40.4% |
| RightSize, weekly (latest value) | 59.5% | 39.2% | 94.7% | 0% | 54.3% |
| **RightSize, weekly (DriftGuard P90)** | **59.3%** | **40.8%** | **94.7%** | **0%** | **14.4%** |
| RightSize, weekly (cautious) | 58.9% | 39.2% | 94.7% | 0% | 3.8% |
| Hindsight oracle (upper bound) | 60.0% | 40.9% | 94.6% | 0% | |

What this shows:

- **Weekly refresh matters.** A choice made once saves less and breaks the quality floor in 18% of decisions as better models arrive.
- **One flagship is not enough.** It saves 17% on average, but in its worst week it emits 45% *more* than the baseline.
- **DriftGuard makes plans reliable.** Same savings, but the real footprint exceeds the planned one in 14% of weeks instead of 54%.
- **Caution is cheap.** Adding the dataset's own estimate uncertainty (cautious mode) costs 0.4 points of savings and brings weeks above plan down to 4%.
- **The result holds under other settings.** Savings range from 19% (quality floor 95%) to 83% (no latency cap): 78% at an 80% floor, 22% with a 10 s latency cap, 57% for water, 55% for energy, 61% for long answers. There are zero quality-floor breaches in every scenario. Details: `results/backtest_sensitivity.csv` and the app's Evidence tab.

## How it works

```mermaid
flowchart LR
    A[master_environmental_dataset.csv<br/>59,926 rows x 109 columns] --> B[Clean<br/>parse, de-duplicate,<br/>detect frozen period]
    B --> C[Quality per task<br/>8 tasks x benchmarks<br/>+ imputation model]
    B --> D[DriftGuard<br/>P90 footprint next week<br/>quantile GBM + conformal]
    C --> E[Decision engine]
    D --> E
    E --> F[Per-task recommendation<br/>greenest model above<br/>the quality floor]
    E --> G[Team plan<br/>linear programme<br/>under a budget]
    E --> H[Request gateway<br/>keyword router]
    F & G & H --> I[Streamlit app]
    E --> J[Walk-forward backtest<br/>vs baselines and oracle]
```

1. **Clean** (`rightsize/data.py`): parse "76%", "1,079", "−11" and "--"; remove 519 duplicate rows; merge model aliases; flag the frozen period.
2. **Score quality per task** (`rightsize/quality.py`): eight tasks mapped to their benchmarks (for example, Coding uses LiveCodeBench and SciCode). Missing scores are filled by an iterative Bayesian-ridge imputer, with **58% lower error** than a column average on held-out scores.
3. **Price the risk** (`rightsize/forecast.py`): **DriftGuard** predicts a calibrated P90 bound on each model's footprint for the next week (gradient-boosted quantile regression with normalised split-conformal calibration, refit every 4 weeks).
4. **Account for uncertainty** (`rightsize/optimizer.py`): the dataset gives a standard deviation for every estimate, from 4% to 59% of the mean depending on the model. It is shown as error bars in the app, and the **cautious** mode widens DriftGuard's bound by it, so poorly known footprints are penalised as well as volatile ones.
5. **Decide** (`rightsize/optimizer.py`): per task, the lowest-impact model above the quality floor and under the latency cap; per team, a linear programme (SciPy HiGHS) that maximises quality under a footprint budget.
6. **Label** (`rightsize/ecolabel.py`): every model that meets the quality floor gets an energy-style **eco-label from A to E** per task; the others are marked "below floor". The score is the cross-efficiency of a DEA model (quality out, energy, carbon and water in), and the grade is its fifth of the ranking.
7. **Report** (`rightsize/report.py`): a team plan becomes a downloadable **PDF or CSV footprint report** (monthly and yearly carbon, energy and water against the best-model baseline, and the traffic split).

### New in this version

| Feature | Where | What it does |
|---|---|---|
| **Eco-label A to E** | Recommend tab, gateway cards | Grades the models that meet the quality floor for the chosen task, like an appliance energy label: A delivers the most quality per unit of footprint, E the least (cross-efficiency DEA). Cheaper models below the floor are marked "below floor" rather than graded, so a weak model never earns an A just for being cheap. |
| **Quality floor by difficulty** | Gateway demo | The router also rates a request easy, medium or hard (English and French cues, request length). Easy requests need 80% of the best model's quality, medium 90%, hard 95%, so small models answer simple questions and large ones keep the hard work. The user can override the difficulty. Measured on the held-out prompts: 57.5% exactly right, 100% within one level, and no hard request rated easy. |
| **Short-answer lever** | Recommend tab, gateway demo | Shows how much a short answer (about 300 tokens) saves on the chosen model, from the dataset's per-length rows, and gives the instruction to add to the prompt. Reasoning models save less because their hidden reasoning tokens dominate. |
| **Footprint report** | Team plan tab | Download the plan as a PDF for sustainability or internal reporting, or as a CSV for a spreadsheet. Figures are modelled estimates, labelled as such. |

Full details: [docs/METHODOLOGY.md](docs/METHODOLOGY.md).

### The models

| Model | What it does | Evaluation |
|---|---|---|
| **DriftGuard** (risk model) | P90 bound on next week's energy per query, per model and answer length | Out-of-sample from 15 Jan 2026, refit every 4 weeks. Coverage is about the same for stable, medium and volatile models (around 87%), while a constant safety margin swings from about 94% on stable models to about 82% on volatile ones. |
| **Quality imputer** | Fills missing benchmark scores from the other benchmarks of the same snapshot | 15% of known scores hidden, 30 repeats: 6.7 points mean error vs 15.7 for a column average. |
| **Router** | Detects task, answer length and difficulty from a prompt (English and French) | Transparent keyword scorer with no inference cost. **97.5%** correct on 80 held-out prompts never used for tuning (English 98%, French 95%). Difficulty: 57.5% exact, 100% within one level. |

An honest finding: no model beat the latest observed value as a *point* forecast of next week's footprint (the series behave close to a random walk). DriftGuard therefore models the *risk* instead of the mean.

### Data quality finding

From **19 May 2026** onwards, every model's footprint is identical from one snapshot to the next, although daily snapshots continue until November 2026 (from mid-July to late October they contain almost only Long answers). RightSize detects this automatically (`detect_frozen_start`), trains and evaluates only on fresh data (10 Sep 2025 to 18 May 2026), and uses the latest snapshot for current recommendations. Without this check, any forecasting model would look perfect on the frozen months.

## The app

| Tab | What it does |
|---|---|
| **Recommend** | Pick a task and a quality floor: see the greenest qualifying model, the model it replaces, the saving, the eco-label of every model, the Pareto frontier, the reasoning-effort ladder and the effect of shorter answers. |
| **Team plan** | Set a task mix, a monthly volume and a footprint budget: the linear programme splits traffic across models and reports annual savings with equivalents taken from the dataset. Download the result as a PDF or CSV footprint report. |
| **Gateway demo** | Type a request: the router detects the task, length and difficulty, sets the quality floor from the difficulty, and routes it, with an optional short-answer instruction and a running savings counter. |
| **Evidence** | Backtest table and weekly chart, DriftGuard coverage, sensitivity analysis, imputation accuracy. |
| **Data and method** | Data-quality facts, method, limitations, data disclosure, and the snapshot used for recommendations. |

Sidebar settings apply everywhere: footprint to minimise (carbon, energy, water), answer length, planning mode (robust, cautious or expected), latency cap, allowed providers, and whether imputed scores may be used.

| Team plan | Gateway demo | Evidence |
|---|---|---|
| ![Team plan](docs/images/app-team-plan.png) | ![Gateway demo](docs/images/app-gateway.png) | ![Evidence](docs/images/app-evidence.png) |

## Command line

The same decisions are available from a terminal or a script, for developers who want them in their own workflow. Add `--json` for machine-readable output.

```bash
python -m rightsize tasks
python -m rightsize recommend --task coding --floor 0.9
python -m rightsize recommend --task math --mode cautious --metric water
python -m rightsize route "Debug this Python function, it raises a KeyError"
python -m rightsize plan --mix coding=40,writing=30,general=30 --volume 500000 --budget 0.4
```

```text
$ python -m rightsize recommend --task coding --top 3
Task:        Coding
Recommended: Gemini 2.5 Pro (AI Studio)
Instead of:  o4-mini (high) (best usable model)
Saving:      74% carbon at 92% of the quality
Mode:        Robust (DriftGuard P90)

Model                       Provider  Quality  gCO2e/query  Uncertainty  First token (s)
--------------------------  --------  -------  -----------  -----------  ---------------
Gemini 2.5 Pro (AI Studio)  Google    92.5%    0.465        ±33%         17.5
Gemini 2.5 Pro Vertex       Google    92.5%    0.551        ±24%         24.6
Kimi K2 Thinking            Moonshot  95.5%    1.549        ±40%         15.9
```

Exit codes: 0 success, 1 no model meets the limits, 2 invalid arguments, 3 dataset missing.

## Routing proxy (OpenAI- and Anthropic-compatible)

RightSize can also route live requests. Point any OpenAI client (or Anthropic client, [see below](#use-it-with-claude-code-anthropic-format)) at the proxy and ask for the model `rightsize/auto`: for each request it detects the task, difficulty and answer length, picks the lowest-footprint model that meets the quality floor for that difficulty, and returns the decision or the model's answer.

```bash
python -m rightsize serve            # http://127.0.0.1:8787/v1
```

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8787/v1", api_key="local")   # the only change in your code
reply = client.chat.completions.create(
    model="rightsize/auto",                        # or rightsize/coding, rightsize/writing, ...
    messages=[{"role": "user", "content": "Debug this Python function, it raises a KeyError"}],
)
```

| Mode | When | What happens |
|---|---|---|
| **Dry run** | default, no key needed | No model is called. The reply explains the routing decision and the estimated saving. |
| **Forward** | `AI_GATEWAY_API_KEY` is set | The request is sent to the chosen model through [Vercel AI Gateway](https://vercel.com/docs/ai-gateway), which serves many providers behind one OpenAI-compatible endpoint. Only models the gateway lists in `GET /v1/models` are considered. Streaming is supported. |

Every routed reply carries the decision in a `rightsize` field and in `X-RightSize-*` headers (task, difficulty, model, saving). `GET /stats` returns the running totals: requests routed and footprint avoided since start. Other model names are passed through unchanged in forward mode.

Built for real traffic:

- **Fallback.** If the upstream refuses the chosen model (blocked in your region, missing, rate-limited or down), the proxy retries with the next-greenest model that meets the floor, up to two fallbacks, and lists them in `rightsize.fallbacks`. A model refused for access reasons is skipped for an hour, but only after another model has succeeded, so a malformed request never blacklists models.
- **Small token limits.** When a client sets `max_tokens` below 1,024, models that think before answering are skipped: they can spend the whole budget on hidden reasoning and return an empty reply. A model counts as thinking when it is a reasoning variant or the dataset's time to first answer token is 5 seconds or more.
- **Dollar cost.** The dataset has no prices, so the cheapest-carbon model can be an expensive one. In forward mode the proxy reads each model's token prices from the gateway and estimates the cost of every request from its size. The default objective, `balanced`, weighs carbon and dollars (each relative to the best usable model); `carbon` and `cost` are also available. Quality and latency limits always come first. `/stats` shows the cost the gateway actually reports, and `RIGHTSIZE_BUDGET_USD` stops forwarding (HTTP 402) once it is reached.
- **Session affinity.** A conversation keeps its model while that model still qualifies, so coding agents keep the provider's prompt cache instead of paying full price for their context on every step.
- **`.env` support.** `serve` reads `AI_GATEWAY_API_KEY` and the variables below from a `.env` file in the working directory (git-ignored), without overriding variables already set.

### Use it with a coding agent (OpenCode)

Coding agents can run through the proxy too. Copy [`docs/opencode.example.jsonc`](docs/opencode.example.jsonc) to `opencode.jsonc` in your project, start the proxy, then pick a RightSize model:

```bash
python -m rightsize serve --floor 0.8 --budget 2            # terminal 1
opencode run -m rightsize/agentic "Add a unit test for utils.py"   # terminal 2, or `opencode` then /models
```

`rightsize/agentic` scores quality on agentic benchmarks (Terminal-Bench Hard, tau2-Bench), `rightsize/coding` on coding benchmarks, and `rightsize/auto` lets the router decide. Agent steps are usually rated medium or hard, so with the default floors only frontier models qualify and the bill stays close to using the best model. Agents resend a long context on every step, which makes the floor the main cost lever: with prices from the gateway, an agent step on GPT-5 mini (floor 80%) costs about $0.008 against $0.046 on o3 (default floor), and emits less carbon. Set a budget while you experiment. Agents resend the whole conversation on every step; the request limit is 8 MB by default (`RIGHTSIZE_MAX_BODY_MB`).

Tested live through Vercel AI Gateway: the gateway served 32 of the 55 models in the latest snapshot; an easy factual question went to GPT-4o (about 82% less carbon than the best usable model), a coding request to GPT-4.1 mini (59% less), and when Llama 4 Maverick was blocked in the caller's region the proxy fell back to Llama 4 Scout (76% less). With OpenCode 2.4.2, an agent task (create and check a small Python file) completed through the proxy, routed to o3 and GPT-5 (medium).

### Use it with Claude Code (Anthropic format)

The proxy also speaks the Anthropic Messages API (`POST /v1/messages`, `POST /v1/messages/count_tokens`), so Claude Code and the Anthropic SDKs work without a translator. Vercel AI Gateway serves every model in this format, tools and streaming included, so the proxy only replaces the model with the one it chose. Errors come back in the Anthropic format, and the proxy token is accepted as `x-api-key` or as a bearer token.

```powershell
python -m rightsize serve                                   # terminal 1
$env:ANTHROPIC_BASE_URL = "http://127.0.0.1:8787"           # terminal 2 (PowerShell; use export on macOS/Linux)
$env:ANTHROPIC_AUTH_TOKEN = "local"                         # or your RIGHTSIZE_PROXY_TOKEN
$env:ANTHROPIC_MODEL = "rightsize/auto"
$env:ANTHROPIC_DEFAULT_HAIKU_MODEL = "rightsize/auto"       # Claude Code's background calls are routed too
claude
```

Routing ignores what an agent adds to the conversation: tool results and `<system-reminder>` notes are skipped, so each step is routed on the request the person wrote. Tested live with Claude Code 2.1: it created and ran a Python file through the proxy, routed to Gemini 2.5 Pro (75% less carbon than the best usable model), keeping the same model for the whole conversation.

Agents ask for long answers (`max_tokens` in the thousands, the "Extra Long" category). The Extra Long snapshot ends in July 2026, months before the others, and still lists models the providers have retired, so a length whose data is more than 30 days older than the freshest snapshot is routed with the nearest current length (`rightsize.requested_length` keeps what was asked). A model the provider has retired (HTTP 410) triggers the fallback like any other refusal.

Every routed reply also reports the footprint on all three metrics (`rightsize.footprint`: carbon, energy and water for the chosen model and the baseline). Embedding apps can pass `usage_sink` to `create_app` to receive one event per request (routing decision, client such as `claude-code` or `opencode`, status, latency, tokens and reported cost; never the prompt or the answer).

| Variable | Default | Purpose |
|---|---|---|
| `AI_GATEWAY_API_KEY` | not set | Upstream key; enables forward mode |
| `RIGHTSIZE_PROXY_MODE` | `forward` if a key is set, else `dry-run` | Force a mode |
| `RIGHTSIZE_UPSTREAM_URL` | `https://ai-gateway.vercel.sh/v1` | Any OpenAI-compatible upstream |
| `RIGHTSIZE_PROXY_TOKEN` | not set | Access token clients must send as their API key |
| `RIGHTSIZE_METRIC` / `RIGHTSIZE_PLANNING_MODE` | `carbon` / `robust` | Footprint to minimise and planning mode |
| `RIGHTSIZE_MAX_TTFT` | `30` | Maximum seconds to first token (0 = no cap) |
| `RIGHTSIZE_MAX_BODY_MB` | `8` | Largest accepted request body |
| `RIGHTSIZE_OBJECTIVE` | `balanced` | `balanced`, `carbon` or `cost` among qualifying models |
| `RIGHTSIZE_BUDGET_USD` | not set | Spending cap; forwarding stops once the reported cost reaches it |
| `RIGHTSIZE_QUALITY_FLOOR` | by difficulty | Quality floor for every request (0 to 1), replacing 80% / 90% / 95% |

Security and privacy: the upstream key is read from the environment and never logged or returned; the proxy listens on this computer only and refuses other interfaces unless `RIGHTSIZE_PROXY_TOKEN` is set; prompts are never logged or stored; request bodies are capped (8 MB by default) and upstream calls time out. Note that the dataset estimates each model's footprint on a specific host; a gateway may serve the same model from another provider, so real footprints can differ.

## RightSize Cloud (hosted proxy and Console)

The same proxy can run for several teams. Set `RIGHTSIZE_DATABASE` and `python -m rightsize serve` starts RightSize Cloud: organizations, projects and access tokens, a per-project routing policy and monthly budget, a decision log that never stores prompts, and a web Console. Passwords are hashed with scrypt, stored upstream keys are encrypted, and client addresses are kept only as keyed hashes. It is a single-server demo deployment (`Dockerfile.cloud`, `deploy/`), not a production service yet.

A static, read-only demo of the Console (in-memory demo API, precomputed recommendations, no backend) is live at **<https://rightsize-console.vercel.app>**.

The Console's **Models** page is the model explorer from the dashboard: pick a task, a quality floor, a latency limit and an answer length, and see the recommended model, the model it replaces, the quality vs footprint chart, the options table and the A to E eco-labels. **Overview** shows the footprint avoided, requests, cost and budget of a project; **Live**, **Playground**, **Access tokens** and **Settings** cover the rest.

![Console: Models page](docs/images/console-models.png)

| Overview | Landing page |
|---|---|
| ![Console overview](docs/images/console-overview.png) | ![Landing page](docs/images/site-landing.png) |

```bash
cd console && pnpm install && pnpm build && cd ..        # build the Console once (needs Node.js and pnpm)
RIGHTSIZE_DATABASE=cloud.db RIGHTSIZE_SECRET_KEY=<random> python -m rightsize serve
# open http://127.0.0.1:8787 and press "Try the demo", or create an account
```

## Run it

A step-by-step self-hosting guide (install, web app, routing proxy, forward mode, network access, Docker, configuration and troubleshooting) is in [`site/self-hosting.html`](site/self-hosting.html), next to the project's landing page, [`site/index.html`](site/index.html) (live at <https://rightsize-eta.vercel.app>). Both are static pages: open them in a browser, or serve the folder with `python -m http.server -d site 8000`.

Requirements: Python 3.11 or later (tested on 3.12). No GPU, no API key.

```bash
git clone <this repository>
cd rightsize
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Optional: rebuild every result from the raw data (about 5 minutes on a laptop)
python -m rightsize.pipeline

# Start the app (python -m makes sure the virtual environment's Streamlit is used)
python -m streamlit run app/streamlit_app.py
```

The app works with Streamlit 1.30 and later; `requirements.txt` pins the tested version (1.68).

The repository ships a compressed Parquet copy of the dataset (`data/master_environmental_dataset.parquet`) and the pipeline outputs (`results/`), so the app starts without running the pipeline. To use the original CSV instead, place `master_environmental_dataset.csv` in `data/`; it takes precedence.

Docker:

```bash
docker build -t rightsize .
docker run -p 8501:8501 rightsize
```

Development:

```bash
pip install -r requirements-dev.txt
pytest -q                      # unit tests and an app smoke test
ruff check rightsize app tests
```

## Repository layout

```
rightsize/            Python package
  config.py           paths, columns, task-to-benchmark mapping
  data.py             loading, cleaning, frozen-period detection
  quality.py          task quality scores and imputation model
  forecast.py         DriftGuard risk model and its evaluation
  optimizer.py        per-task recommendation and team linear programme
  backtest.py         walk-forward backtest of policies
  router.py           prompt task, length and difficulty detection, and its evaluation
  service.py          shared entry points for the app and the CLI
  cli.py              command-line interface (python -m rightsize)
  proxy.py            OpenAI-compatible routing proxy (python -m rightsize serve)
  envfile.py          minimal .env loader for local settings
  ecolabel.py         A-to-E eco-label (cross-efficiency DEA)
  report.py           PDF and CSV footprint report for a team plan
  pipeline.py         end-to-end run that writes results/
app/streamlit_app.py  web app
data/                 dataset (Parquet) and labelled router prompts (router_eval/)
tests/                unit, CLI and app tests
results/              pipeline outputs used by the app
docs/                 methodology and screenshots
```

## Data disclosure

- `master_environmental_dataset.csv` is the only data source for recommendations, models and results.
- **Equivalents** (car-years, Olympic pools, drinking water) are derived from the dataset's own equivalence columns.
- **Router evaluation prompts** (`data/router_eval/`, 120 prompts) were written by the RightSize authors to measure the router; they are not used by any recommendation.
- No other external data is used.

## Limitations

- Footprints are modelled estimates from the dataset, not meter readings.
- Benchmarks approximate real task quality; the quality floor lets users ask for more.
- Part of the difference between models comes from the host's grid carbon intensity; minimising energy instead of carbon separates the two.
- The backtest covers about seven months of fresh data, with equal weights across 8 tasks.
- The router is a keyword heuristic. Its test prompts were written by the same authors as its keywords, so accuracy on real user prompts may be lower; users can override the detected task.
- The eco-label is relative: it ranks the models in the dataset against each other for one task, not against an absolute standard.

## Roadmap

- Budget alerts on top of the footprint report.
- Learning task quality from user feedback on top of benchmark scores.

## Licence

MIT, see [LICENSE](LICENSE).
