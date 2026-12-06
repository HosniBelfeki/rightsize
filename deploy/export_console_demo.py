"""Precompute the Console's Models page for the static demo build (``VITE_DEMO=1``).

Usage:  python deploy/export_console_demo.py console/public/demo/recommend

Calls the real ``GET /api/recommend`` of RightSize Cloud (in-process, temporary database) for every task, metric,
planning mode, answer length and a quality floor of 80, 85, 90 or 95%, with the default 30 s latency limit, and
writes one JSON file per combination. The demo build then serves them as static files.
"""

from __future__ import annotations

import itertools
import json
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rightsize import config as C  # noqa: E402
from rightsize.cloud.app import create_cloud_app  # noqa: E402
from rightsize.cloud.tenancy import CloudConfig  # noqa: E402

FLOORS = (80, 85, 90, 95)
LENGTHS = ("Short", "Medium", "Long")
MODES = ("expected", "robust", "cautious")


def main(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # SQLite keeps the file open on Windows
        config = CloudConfig(database=str(Path(tmp) / "demo.db"), secret_key="export-only", house_key=None)
        app = create_cloud_app(config, console_dist=Path(tmp) / "dist", demo_ticker=False)
        with TestClient(app) as client:
            if client.post("/api/demo").status_code != 200:
                print("could not open the demo organization", file=sys.stderr)
                return 1
            count = 0
            for task, metric, mode, length, floor in itertools.product(C.TASKS, C.IMPACTS, MODES, LENGTHS, FLOORS):
                params = {"task": task, "metric": metric, "mode": mode, "length": length, "floor": floor / 100}
                response = client.get("/api/recommend", params=params)
                if response.status_code != 200:
                    print(f"skipped {params}: HTTP {response.status_code}", file=sys.stderr)
                    continue
                name = f"{task}_{metric}_{mode}_{length}_{floor}.json"
                (out / name).write_text(json.dumps(response.json(), separators=(",", ":")), encoding="utf-8")
                count += 1
    print(f"wrote {count} files to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "console" / "public" / "demo" / "recommend"))
