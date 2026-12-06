"""Minimal ``.env`` loader for local configuration, such as the proxy's upstream key.

Supports ``KEY=value`` lines with optional spaces around ``=``, an optional ``export`` prefix, single or double quotes,
blank lines and ``#`` comments. Variables already set in the environment are never overridden, and values are never
logged. Keep ``.env`` out of version control (it is listed in ``.gitignore``).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def parse(text: str) -> dict[str, str]:
    """Return the variables defined in ``.env`` text; malformed lines are skipped."""
    values: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        if stripped.startswith("export "):
            stripped = stripped[len("export ") :]
        name, _, value = stripped.partition("=")
        name, value = name.strip(), value.strip()
        if not _NAME.match(name):
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].rstrip()
        values[name] = value
    return values


def load(path: str | Path = ".env", environ: dict[str, str] | None = None) -> list[str]:
    """Load ``path`` into ``environ`` (default: ``os.environ``) without overriding existing variables.

    Returns the names of the variables that were set. A missing file is not an error.
    """
    target = os.environ if environ is None else environ
    file = Path(path)
    if not file.is_file():
        return []
    loaded = []
    for name, value in parse(file.read_text(encoding="utf-8-sig")).items():
        if name not in target:
            target[name] = value
            loaded.append(name)
    return loaded
