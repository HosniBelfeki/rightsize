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
        "summarize": 2,
        "summarise": 2,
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
        "résume": 2,
        "résumer": 2,
        "résumé": 1.5,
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
        "qui a": 2,
        "quand": 1.5,
        "qu'est-ce": 2,
        "définition": 2,
    },
}

LONG_HINTS = ("detailed", "in depth", "comprehensive", "full report", "essay", "article", "détaillé", "complet")
SHORT_HINTS = ("short", "brief", "one line", "one sentence", "yes or no", "tl;dr", "quick", "court", "bref")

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
    text = (prompt or "").lower()
    scores, matches = _score(text)
    length = estimate_length(text)
    if not scores:
        task, confidence = "general", 0.0
    else:
        total = sum(scores.values())
        task, best = max(scores.items(), key=lambda item: item[1])
        confidence = round(best / total, 2) if total else 0.0
        if best < 2:
            task = "general"
    difficulty, signals = estimate_difficulty(text, task)
    return RouteDecision(task, confidence, length, matches, difficulty, signals)
