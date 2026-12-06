"""Shared constants: paths, column names and the task-to-benchmark mapping."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_CSV = DATA_DIR / "master_environmental_dataset.csv"
RAW_PARQUET = DATA_DIR / "master_environmental_dataset.parquet"
PROCESSED = DATA_DIR / "processed" / "snapshots.parquet"
ROUTER_EVAL_DIR = DATA_DIR / "router_eval"
RESULTS_DIR = ROOT / "results"
MODELS_DIR = ROOT / "models"

# Identification columns (kept as text).
DATE = "SnapshotDate"
MODEL = "Model"
API_ID = "API ID"
COMPANY = "Company"
SIZE = "Size"
HARDWARE = "Hardware"
HOST = "Host"
LENGTH = "length"
TOKENS = "Query Length"
CONTEXT = "ContextWindow"

ID_COLUMNS = [DATE, MODEL, API_ID, COMPANY, SIZE, HARDWARE, HOST, LENGTH, CONTEXT]

# Impact and performance columns used by the engine.
ENERGY = "Mean Combined Energy (Wh)"
ENERGY_STD = "Std Combined Energy (Wh)"
CARBON = "Mean Combined Carbon (gCO2e)"
CARBON_STD = "Std Combined Carbon (gCO2e)"
WATER = "Mean Combined Water (Site & Source, mL)"
WATER_STD = "Std Combined Water (Site & Source, mL)"
TTFT = "First AnswerToken (s)"
TPS = "MedianTokens/s"
PUE = "PUE"
CIF = "CIF"
WUE_SITE = "WUE (Site)"
WUE_SOURCE = "WUE (Source)"

LENGTH_ORDER = ["Short", "Medium", "Long", "Extra Long"]
LENGTH_TOKENS = {"Short": 300, "Medium": 1000, "Long": 1500, "Extra Long": 2000}
SIZE_ORDER = {"Nano": 0, "Micro": 1, "Small": 2, "Medium": 3, "Large": 4}

# Benchmark columns (scores in percent, except the two indices).
INTELLIGENCE = "Artificial Analysis Intelligence Index"
BENCHMARKS = [
    INTELLIGENCE,
    "AA-LCR (Long Context Reasoning)",
    "AA-OmniscienceAccuracy",
    "AA-OmniscienceNon-HallucinationRate",
    "AIME 2025 (Competition Math)",
    "GPQA Diamond (Scientific Reasoning)",
    "Humanity's Last Exam (Reasoning & Knowledge)",
    "IFBench (Instruction Following)",
    "LiveCodeBench (Coding)",
    "SciCode (Coding)",
    "Terminal-Bench Hard (Agentic Coding & Terminal Use)",
    "\U0001d70f²-Bench Telecom (Agentic Tool Use)",
    "MMMU-Pro (Visual Reasoning)",
]

IMPACTS = {
    "carbon": {"column": CARBON, "std": CARBON_STD, "unit": "gCO2e", "label": "Carbon"},
    "energy": {"column": ENERGY, "std": ENERGY_STD, "unit": "Wh", "label": "Energy"},
    "water": {"column": WATER, "std": WATER_STD, "unit": "mL", "label": "Water"},
}


@dataclass(frozen=True)
class Task:
    """A family of user requests and the benchmarks that measure quality for it."""

    key: str
    label: str
    benchmarks: tuple[str, ...]
    description: str


TASKS: dict[str, Task] = {
    task.key: task
    for task in [
        Task(
            "general",
            "General assistant",
            (INTELLIGENCE,),
            "Everyday questions, summaries and mixed requests.",
        ),
        Task(
            "coding",
            "Coding",
            ("LiveCodeBench (Coding)", "SciCode (Coding)"),
            "Writing, fixing and explaining code.",
        ),
        Task(
            "agentic",
            "Agents and tool use",
            ("Terminal-Bench Hard (Agentic Coding & Terminal Use)", "\U0001d70f²-Bench Telecom (Agentic Tool Use)"),
            "Multi-step workflows that call tools or run commands.",
        ),
        Task(
            "reasoning",
            "Analysis and reasoning",
            ("GPQA Diamond (Scientific Reasoning)", "Humanity's Last Exam (Reasoning & Knowledge)"),
            "Scientific, technical and expert-level analysis.",
        ),
        Task(
            "math",
            "Mathematics",
            ("AIME 2025 (Competition Math)",),
            "Calculations, proofs and quantitative problems.",
        ),
        Task(
            "writing",
            "Writing and instructions",
            ("IFBench (Instruction Following)",),
            "Emails, reports and text that must follow precise instructions.",
        ),
        Task(
            "long_context",
            "Long documents",
            ("AA-LCR (Long Context Reasoning)",),
            "Questions over long files, contracts or transcripts.",
        ),
        Task(
            "factual",
            "Factual Q&A",
            ("AA-OmniscienceAccuracy", "AA-OmniscienceNon-HallucinationRate"),
            "Knowledge questions where hallucinations are costly.",
        ),
    ]
}

# Defaults used by the backtest and the app.
DEFAULT_QUALITY_FLOOR = 0.90

# Quality floor applied to a request according to its detected difficulty: easy requests do not need the best model,
# hard ones keep close to it. The backtest's sensitivity analysis measures the effect of each floor.
DIFFICULTY_ORDER = ["easy", "medium", "hard"]
DIFFICULTY_FLOOR = {"easy": 0.80, "medium": 0.90, "hard": 0.95}
DEFAULT_MAX_TTFT = 30.0
DEFAULT_LENGTH = "Medium"
HORIZON_DAYS = 7
