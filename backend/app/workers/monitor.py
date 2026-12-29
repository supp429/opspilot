"""Run the background triage loop independently of web requests."""
import argparse
import asyncio
import logging
from time import sleep

from app.agents.triage import run_triage
from app.rag.vectors import close_pool
from app.storage import activity, database as db


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Scan a single snapshot and exit")
    args = parser.parse_args()
    if not db.enabled():
        parser.error("Background triage needs PostgreSQL.")
    try:
        scan(args.once)
    finally:
        asyncio.run(close_pool())


def scan(once):
    while True:
        started = result = None
        try:
            try:
                started = activity.start_scan(once)
            except Exception:
                logging.exception("Could not report monitor start.")
            result = run_triage(trigger="background")
            print(f"Checked {result['alerts_considered']} active alerts. "
                  f"Saved {len(result['findings'])} new findings.", flush=True)
        except Exception:
            if once:
                raise
            logging.exception("Triage failed. Retrying on the next scan.")
        finally:
            if started:
                try:
                    activity.finish_scan(started, result)
                except Exception:
                    logging.exception("Could not report monitor completion.")
        if once:
            return
        sleep(60)


if __name__ == "__main__":
    main()
