"""Prompt router: detect the task type and the expected answer length of a request.

A transparent keyword scorer in English and French. It costs nothing to run (no extra model call), which matters for a
tool whose purpose is to reduce the footprint of AI use. Every decision lists the words that triggered it, so a user
can see why a task was chosen and override it. The router also rates a request easy, medium or hard, which sets the
quality floor applied to it.

Accuracy is measured on a held-out set of labelled prompts (``data/router_eval/test.csv``) that was never used to tune
the keywords; ``data/router_eval/dev.csv`` is the set used for tuning. See ``evaluate``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from rightsize import config as C

# Words and phrases per task, with a weight. Matching is case-insensitive on whole words; a trailing "*" matches any
# word that starts with the stem (for example "rédig*" matches "rédige" and "rédiger").
KEYWORDS: dict[str, dict[str, float]] = {
    "coding": {
        "code": 2,
        "coding": 2,
        "function": 2,
        "method": 1.5,
        "class": 1,
        "variable": 2,
        "loop": 2,
        "array": 2,
        "bug": 2,
        "debug*": 3,
        "fix the": 1,
        "error": 1,
        "exception": 2,
        "stack trace": 3,
        "compile*": 2,
        "refactor*": 3,
        "unit test*": 3,
        "regex": 3,
        "json": 2,
        "parse": 1.5,
        "query": 1.5,
        "endpoint": 2,
        "python": 3,
        "javascript": 3,
        "typescript": 3,
        "java": 2,
        "golang": 3,
        "in go": 2,
        "rust": 2,
        "c++": 3,
        "c#": 3,
        "php": 3,
        "ruby": 2,
        "kotlin": 3,
        "swift": 2,
        "sql": 3,
        "html": 3,
        "css": 3,
        "bash": 2,
        "react": 2,
        "vue": 2,
        "angular": 2,
        "django": 3,
        "flask": 3,
        "node": 2,
        "docker": 2,
        "git": 2,
        "mypy": 3,
        "type hints": 3,
        "list comprehension": 3,
        "binary search": 3,
        "frontend": 2,
        "backend": 2,
        "fonction": 2,
        "boucle": 2,
        "requête": 1.5,
        "programme": 2,
        "erreur": 1,
        "corrige": 1,
        "test unitaire": 3,
    },
    "agentic": {
        "agent": 3,
        "agents": 3,
        "tool": 2,
        "tools": 2,
        "outil": 2,
        "workflow": 3,
        "automate*": 3,
        "automatis*": 3,
        "terminal": 3,
        "shell": 2.5,
        "command line": 3,
        "commands": 1.5,
        "multi-step": 3,
        "pipeline": 2,
        "step by step": 1.5,
        "steps": 1.5,
        "execute": 2,
        "run the": 1.5,
        "fetch": 2,
        "upload": 2,
        "download": 2,
        "scrape*": 3,
        "browse": 2,
        "call the": 2,
        "apis": 2,
        "api": 1,
        "every night": 2.5,
        "schedule*": 2,
        "monitor*": 2,
        "deploy*": 2,
        "migrate": 2,
        "rename": 2,
        "publie": 1.5,
        "slack": 2,
        "inbox": 2,
        "tickets": 2,
        "one by one": 2,
        "and email it": 2,
        "save the results": 2,
        "update the sheet": 2,
    },
    "math": {
        "solve": 2.5,
        "résoudre": 2.5,
        "equation*": 3,
        "équation*": 3,
        "integral": 3,
        "intégrale": 3,
        "derivative": 3,
        "dérivée": 3,
        "probability": 3,
        "probabilité": 3,
        "proof": 3,
        "prove": 3,
        "démontrer": 3,
        "calculate": 2,
        "calcule*": 2,
        "compute": 1.5,
        "theorem": 3,
        "matrix": 2.5,
        "eigenvalue*": 3,
        "statistics": 2,
        "standard deviation": 3,
        "variance": 3,
        "mean": 1,
        "median": 2.5,
        "expected value": 3,
        "dice": 3,
        "coin": 2,
        "how many ways": 3,
        "irrational": 3,
        "prime": 2,
        "monthly payment": 2.5,
        "per year": 1,
        "système d'équations": 3,
        "au carré": 2,
        "for x": 3,
    },
    "reasoning": {
        "analyze": 2,
        "analyse": 2,
        "analyser": 2,
        "why": 1.5,
        "pourquoi": 1.5,
        "explain": 1,
        "expliquer": 1,
        "compare": 2,
        "comparer": 2,
        "trade-off*": 3,
        "evaluate": 2,
        "assess": 2,
        "hypothesis": 3,
        "scientific": 3,
        "physics": 3,
        "chemistry": 3,
        "biology": 3,
        "root cause": 3,
        "causes": 2,
        "causality": 3,
        "risks": 2,
        "risques": 2,
        "strategy": 2,
        "stratégie": 2,
        "forces et faiblesses": 3,
        "pros and cons": 3,
        "for and against": 3,
        "advantages": 2,
        "avantages": 2,
        "drop": 1.5,
        "baisse": 1.5,
        "higher": 1,
        "versus": 2,
        "vs": 1.5,
    },
    "writing": {
        "write": 2,
        "rewrite": 3,
        "rephrase": 3,
        "reformule*": 3,
        "translate": 3,
        "tradui*": 3,
        "draft": 3,
        "email": 2,
        "e-mail": 2,
        "courriel": 3,
        "letter": 3,
        "lettre": 3,
        "note": 1.5,
        "post": 1.5,
        "blog": 3,
        "article": 2,
        "tone": 2.5,
        "ton": 1.5,
        "polite": 2,
        "formal": 2,
        "friendlier": 3,
        "bullet points": 3,
        "rédig*": 3,
        "écri*": 2,
        "annonce": 2.5,
        "description": 1.5,
        "apology": 3,
        "sound": 1.5,
        "linkedin": 3,
        "message": 1.5,
        "paragraph": 2.5,
    },
    "long_context": {
        "document": 2,
        "documents": 2,
        "pdf": 3,
        "contract": 3,
        "contrat": 3,
        "transcript": 3,
        "attached": 2.5,
        "pièce jointe": 3,
        "entire": 2,
        "whole": 2,
        "full": 1,
        "complet": 1.5,
        "report": 1.5,
        "rapport": 1.5,
        "summari*": 2,
        "résume": 2,
        "log file": 3,
        "manual": 2,
        "these pages": 3,
        "research paper": 3,
        "codebase": 2.5,
        "terms and conditions": 3,
        "policy": 1.5,
        "every mention": 3,
        "every clause": 3,
    },
    "factual": {
        "who": 2,
        "qui": 1.5,
        "when": 2,
        "quand": 2,
        "what is the": 1.5,
        "what does": 1.5,
        "stand for": 3,
        "fact": 2,
        "capital of": 3,
        "capitale": 3,
        "history": 2,
        "define": 2.5,
        "definition": 2.5,
        "définition": 2.5,
        "qu'est-ce": 2.5,
        "true or false": 3,
        "population of": 3,
        "currency": 3,
        "monnaie": 3,
        "quelle est": 1.5,
        "painted": 3,
        "invented": 3,
        "inventé": 3,
        "founded": 3,
        "fondée": 3,
        "released": 2,
        "wrote": 2.5,
        "boiling point": 3,
        "tallest": 3,
        "largest": 2.5,
    },
}

# Structural patterns that keywords miss, with the task they point to and a weight.
PATTERNS: list[tuple[str, str, float, str]] = [
    ("long_context", r"\b\d{2,4}[- ]?(?:page|pages)\b", 4.0, "page count"),
    ("long_context", r"\b(?:two|three|\d+)[- ]hour\b.*\btranscript\b", 2.0, "long transcript"),
    ("math", r"\d\s*[a-z]?\s*(?:\^|\*\*)\s*\d|\b\d+\s*x\b|\bx\s*[-+*/=]|=\s*-?\d", 3.0, "equation"),
    ("math", r"\b\d+(?:\.\d+)?\s*%\s*(?:per year|par an|interest)", 2.0, "rate"),
    ("coding", r"```|\bdef |\bimport |;\s*$|\{\s*$|\b\w+\(\)", 4.0, "code"),
    ("coding", r"\b(?:500|404|403)\b.*\berror\b|\berror\b.*\b(?:500|404|403)\b", 2.0, "HTTP error"),
]

# Difficulty signals (English and French). Hard requests need expert reasoning, several steps or long inputs; easy ones
# are lookups, small rewrites or one-line answers.
HARD_HINTS: dict[str, float] = {
    "prove": 3,
    "proof": 3,
    "derive": 2,
    "theorem": 3,
    "optimize": 2,
    "optimise": 2,
    "architecture": 2,
    "design a system": 3,
    "trade-off": 2,
    "trade-offs": 2,
    "step by step": 2,
    "in depth": 2,
    "in-depth": 2,
    "comprehensive": 2,
    "detailed": 1.5,
    "complex": 2,
    "research": 1.5,
    "root cause": 2,
    "multi-step": 2,
    "edge cases": 2,
    "contract": 1.5,
    "legal": 1.5,
    "diagnose": 2,
    "strategy": 1.5,
    "démontrer": 3,
    "démonstration": 3,
    "théorème": 3,
    "optimiser": 2,
    "approfondi": 2,
    "détaillé": 1.5,
    "complexe": 2,
    "stratégie": 1.5,
    "étape par étape": 2,
    "contrat": 1.5,
}
EASY_HINTS: dict[str, float] = {
    "what is": 1.5,
    "who is": 2,
    "who wrote": 2,
    "when did": 2,
    "capital of": 3,
    "define": 2,
    "definition": 2,
    "translate": 2,
    "rephrase": 1.5,
    "fix the typo": 3,
    "spelling": 2,
    "yes or no": 3,
    "true or false": 3,
    "one sentence": 2,
    "one line": 2,
    "short": 1.5,
    "brief": 1.5,
    "quick": 1.5,
    "simple": 1.5,
    "list": 1,
    "qu'est-ce": 1.5,
    "qui a": 2,
    "quelle est": 1.5,
    "définition": 2,
    "traduire": 2,
    "traduis": 2,
    "reformuler": 1.5,
    "orthographe": 2,
    "court": 1.5,
    "bref": 1.5,
    "rapide": 1.5,
}
HARD_TASKS = {"math", "reasoning", "agentic", "long_context"}

LONG_HINTS = ("detailed", "in depth", "comprehensive", "full report", "essay", "article", "détaillé", "complet")
SHORT_HINTS = ("short", "brief", "one line", "one sentence", "yes or no", "tl;dr", "quick", "court", "bref")
MIN_SCORE = 1.5


def _compile(word: str) -> re.Pattern[str]:
    if word.endswith("*"):
        return re.compile(rf"(?<![\w-]){re.escape(word[:-1])}\w*", re.IGNORECASE)
    return re.compile(rf"(?<![\w-]){re.escape(word)}(?![\w-])", re.IGNORECASE)


_KEYWORD_RE = {
    task: [(word, weight, _compile(word)) for word, weight in words.items()] for task, words in KEYWORDS.items()
}
_PATTERN_RE = [
    (task, re.compile(rx, re.IGNORECASE | re.MULTILINE), weight, label) for task, rx, weight, label in PATTERNS
]


@dataclass
class RouteDecision:
    task: str
    confidence: float
    length: str
    matches: dict[str, list[str]] = field(default_factory=dict)
    difficulty: str = "medium"
    difficulty_matches: list[str] = field(default_factory=list)

    @property
    def task_label(self) -> str:
        return C.TASKS[self.task].label

    @property
    def quality_floor(self) -> float:
        """Quality floor that fits the request's difficulty (share of the best usable model's score)."""
        return C.DIFFICULTY_FLOOR[self.difficulty]


def _score(text: str) -> tuple[dict[str, float], dict[str, list[str]]]:
    scores: dict[str, float] = {}
    matches: dict[str, list[str]] = {}
    for task, entries in _KEYWORD_RE.items():
        for word, weight, pattern in entries:
            if pattern.search(text):
                scores[task] = scores.get(task, 0.0) + weight
                matches.setdefault(task, []).append(word.rstrip("*"))
    for task, pattern, weight, label in _PATTERN_RE:
        if pattern.search(text):
            scores[task] = scores.get(task, 0.0) + weight
            matches.setdefault(task, []).append(label)
    return scores, matches


def estimate_length(text: str) -> str:
    """Expected answer length category, from explicit hints or the size of the request."""
    lowered = text.lower()
    if any(hint in lowered for hint in SHORT_HINTS):
        return "Short"
    if any(hint in lowered for hint in LONG_HINTS):
        return "Long" if "extra" not in lowered else "Extra Long"
    words = len(lowered.split())
    if words < 25:
        return "Short"
    if words < 200:
        return "Medium"
    return "Long"


def _hits(text: str, words: dict[str, float]) -> tuple[float, list[str]]:
    found = [w for w in words if re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])", text)]
    return sum(words[w] for w in found), found


def estimate_difficulty(text: str, task: str = "general") -> tuple[str, list[str]]:
    """Return ("easy" | "medium" | "hard", matched signals) for a request.

    Explicit signals decide first ("prove", "step by step" make a request hard; "capital of", "translate" make it easy).
    Without a clear signal, very short requests are easy and very long ones (pasted documents, code) are hard. Requests
    in the math, reasoning, agentic and long-document tasks are never treated as easy.
    """
    lowered = (text or "").lower()
    hard, hard_words = _hits(lowered, HARD_HINTS)
    easy, easy_words = _hits(lowered, EASY_HINTS)
    words = len(lowered.split())
    if words > 250:
        hard += 2
        hard_words.append(f"{words} words")
    elif words <= 12 and hard == 0:
        easy += 1
        easy_words.append(f"{words} words")
    if hard >= 2 and hard > easy:
        return "hard", hard_words
    if easy >= 1.5 and easy > hard and task not in HARD_TASKS:
        return "easy", easy_words
    return "medium", hard_words + easy_words


def route(prompt: str) -> RouteDecision:
    """Classify a prompt into one of the RightSize tasks (``general`` when nothing stands out) and rate its difficulty."""
    text = prompt or ""
    scores, matches = _score(text)
    length = estimate_length(text)
    task, confidence = "general", 0.0
    if scores:
        total = sum(scores.values())
        best_task, best = max(scores.items(), key=lambda item: item[1])
        confidence = round(best / total, 2) if total else 0.0
        if best >= MIN_SCORE:
            task = best_task
    difficulty, signals = estimate_difficulty(text, task)
    return RouteDecision(task, confidence, length, matches if scores else {}, difficulty, signals)


def evaluate(path: str | Path) -> dict:
    """Accuracy of ``route`` on a labelled CSV with columns ``task``, ``lang`` and ``prompt``.

    Returns overall accuracy, accuracy per task and per language, the number of prompts, and the misrouted prompts.
    """
    import pandas as pd

    frame = pd.read_csv(path, encoding="utf-8")
    missing = {"task", "lang", "prompt"} - set(frame.columns)
    if missing:
        raise ValueError(f"{path} is missing columns: {sorted(missing)}")
    unknown = set(frame["task"]) - set(C.TASKS)
    if unknown:
        raise ValueError(f"{path} contains unknown tasks: {sorted(unknown)}")
    decisions = frame["prompt"].map(route)
    frame["predicted"] = decisions.map(lambda d: d.task)
    frame["correct"] = frame["predicted"] == frame["task"]
    report = {
        "n": int(len(frame)),
        "accuracy": float(frame["correct"].mean()),
        "by_task": frame.groupby("task")["correct"].mean().round(3).to_dict(),
        "by_lang": frame.groupby("lang")["correct"].mean().round(3).to_dict(),
        "errors": frame.loc[~frame["correct"], ["task", "predicted", "prompt"]].to_dict("records"),
    }
    if "difficulty" in frame:
        report["difficulty"] = _difficulty_report(frame, decisions.map(lambda d: d.difficulty))
    return report


def _difficulty_report(frame, predicted) -> dict:
    """Difficulty accuracy, with under-rating (quality risk) separated from over-rating (extra footprint only)."""
    rank = {level: i for i, level in enumerate(C.DIFFICULTY_ORDER)}
    truth = frame["difficulty"].map(rank)
    guess = predicted.map(rank)
    confusion = {
        actual: {
            level: int(((frame["difficulty"] == actual) & (predicted == level)).sum()) for level in C.DIFFICULTY_ORDER
        }
        for actual in C.DIFFICULTY_ORDER
    }
    return {
        "accuracy": float((truth == guess).mean()),
        "within_one_level": float(((truth - guess).abs() <= 1).mean()),
        "under_rated": float((guess < truth).mean()),
        "over_rated": float((guess > truth).mean()),
        "hard_rated_easy": int(((truth == 2) & (guess == 0)).sum()),
        "confusion": confusion,
    }
