"""``python -m rightsize.cloud seed-demo``: create the demo Organization in RIGHTSIZE_DATABASE if it is missing."""

from __future__ import annotations

import argparse
import logging

from rightsize.cloud.db import Database
from rightsize.cloud.seed import seed_demo
from rightsize.cloud.tenancy import CloudConfig, CloudTenancy


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m rightsize.cloud", description="RightSize Cloud maintenance")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed-demo", help="create the read-only demo Organization (needs RIGHTSIZE_DATABASE)")
    sub.add_parser("purge", help="delete Decisions older than the retention period")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        config = CloudConfig.from_env()
    except KeyError:
        parser.error("set RIGHTSIZE_DATABASE to the SQLite file to use")
    db = Database(config.database)
    if args.command == "purge":
        print(f"Deleted {db.purge()} old decisions.")
        return 0
    created = seed_demo(db, CloudTenancy(db, config))
    print("Demo Organization created." if created else "Demo Organization already exists.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
