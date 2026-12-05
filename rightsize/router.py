"""Prompt router: detect the task type and the expected answer length of a request.

A transparent keyword scorer in English and French. It costs nothing to run (no extra model call), which matters for a
tool whose purpose is to reduce the footprint of AI use. Every decision lists the words that triggered it, so a user
can see why a task was chosen and override it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from rightsize import config as C

KEYWORDS: dict[str, dict[str, float]] = {
    "coding": {
        "code": 2,
        "function": 2,
        "bug": 2,
        "debug": 3,
        "python": 3,
        "javascript": 3,
        "typescript": 3,
        "java": 2,
        "sql": 3,
        "api": 1.5,
        "refactor": 3,
        "compile": 2,
        "stack trace": 3,
        "exception": 2,
        "regex": 3,
        "class": 1,
        "unit test": 3,
        "script": 2,
        "fonction": 2,
        "programme": 2,
        "erreur": 1,
        "react": 2,
        "docker": 2,
    },
    "agentic": {
        "agent": 3,
        "tool": 2,
        "workflow": 2,
        "automate": 3,
        "terminal": 3,
        "shell": 2,
        "command line": 3,
        "step by step plan": 2,
        "browse": 2,
        "call the api": 3,
        "multi-step": 3,
        "automatiser": 3,
        "outil": 2,
    },
    "math": {
        "solve": 2,
        "equation": 3,
        "integral": 3,
        "derivative": 3,
        "probability": 3,
        "proof": 3,
        "prove": 3,
        "calculate": 2,
        "compute": 1.5,
        "theorem": 3,
        "matrix": 2,
        "statistics": 2,
        "résoudre": 2,
        "calculer": 2,
        "démontrer": 3,
        "intégrale": 3,
        "probabilité": 3,
    },
    "reasoning": {
        "analyze": 2,
        "analyse": 2,
        "why": 1,
        "explain": 1,
        "compare": 2,
        "trade-off": 2,
        "evaluate": 2,
        "hypothesis": 3,
        "scientific": 3,
        "physics": 3,
        "chemistry": 3,
        "biology": 3,
        "root cause": 3,
        "pourquoi": 1,
        "expliquer": 1,
        "comparer": 2,
        "analyser": 2,
    },
    "writing": {
        "write": 2,
        "email": 3,
        "rewrite": 3,
        "rephrase": 3,
        "translate": 3,
        "summary": 1,
        "tone": 2,
        "letter": 3,
        "post": 1.5,
        "blog": 3,
        "format": 1.5,
        "bullet points": 2,
        "rédiger": 3,
        "écrire": 2,
        "traduire": 3,
        "reformuler": 3,
        "lettre": 3,
        "courriel": 3,
    },
    "long_context": {
        "document": 2,
        "pdf": 3,
        "contract": 3,
        "transcript": 3,
        "report attached": 3,
        "long file": 3,
        "these pages": 3,
        "entire": 1.5,
        "whole file": 3,
        "attached": 2,
        "contrat": 3,
        "rapport": 1.5,
        "pièce jointe": 3,
    },
    "factual": {
        "who": 1.5,
        "when": 1.5,
        "what is": 2,
        "fact": 2,
        "capital of": 3,
        "history": 2,
        "define": 2,
        "definition": 2,
        "source": 1.5,
        "true or false": 3,
        "qui": 1,
        "quand": 1.5,
        "qu'est-ce": 2,
        "définition": 2,
    },
}

LONG_HINTS = ("detailed", "in depth", "comprehensive", "full report", "essay", "article", "détaillé", "complet")
SHORT_HINTS = ("short", "brief", "one line", "one sentence", "yes or no", "tl;dr", "quick", "court", "bref")


@dataclass
class RouteDecision:
    task: str
    confidence: float
    length: str
    matches: dict[str, list[str]] = field(default_factory=dict)

    @property
    def task_label(self) -> str:
        return C.TASKS[self.task].label


def _score(text: str) -> tuple[dict[str, float], dict[str, list[str]]]:
    scores: dict[str, float] = {}
    matches: dict[str, list[str]] = {}
    for task, words in KEYWORDS.items():
        for word, weight in words.items():
            if re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", text):
                scores[task] = scores.get(task, 0.0) + weight
                matches.setdefault(task, []).append(word)
    if "```" in text or re.search(r"\bdef |\bimport |;\s*$|\{\s*$", text, re.MULTILINE):
        scores["coding"] = scores.get("coding", 0.0) + 4
        matches.setdefault("coding", []).append("code block")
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


def route(prompt: str) -> RouteDecision:
    """Classify a prompt into one of the RightSize tasks (``general`` when nothing stands out)."""
    text = (prompt or "").lower()
    scores, matches = _score(text)
    length = estimate_length(text)
    if not scores:
        return RouteDecision("general", 0.0, length, {})
    total = sum(scores.values())
    task, best = max(scores.items(), key=lambda item: item[1])
    confidence = best / total if total else 0.0
    if best < 2:
        return RouteDecision("general", confidence, length, matches)
    return RouteDecision(task, round(confidence, 2), length, matches)
