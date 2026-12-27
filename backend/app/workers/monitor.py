"""Run the background triage loop independently of web requests."""
import argparse
import logging
from time import sleep

from app.agents.triage import run_triage
from app.storage import database as db


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Scan a single snapshot and exit")
    args = parser.parse_args()
    if not db.enabled():
        parser.error("Background triage needs PostgreSQL.")
    while True:
        try:
            result = run_triage(trigger="background")
            print(f"Checked {result['alerts_considered']} active alerts. "
                  f"Saved {len(result['findings'])} new findings.", flush=True)
        except Exception:
            if args.once:
                raise
            logging.exception("Triage failed. Retrying on the next scan.")
        if args.once:
            return
        sleep(60)


if __name__ == "__main__":
    main()
