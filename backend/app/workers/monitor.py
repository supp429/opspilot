"""Run the background triage loop independently of web requests."""
import argparse
import asyncio
import logging
from time import sleep

from app.agents.supervisor import run_triage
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
    lab = db.lab_enabled()
    if lab:
        from app.agents.k8s_monitoring_agent import AGENT, run_k8s_monitoring_agent
        from app.storage import k8s
        k8s.initialize()
    while True:
        started = result = None
        try:
            try:
                started = activity.start_scan(once)
            except Exception:
                logging.exception("Could not report monitor start.")
            if lab:
                run_k8s_monitoring_agent()
                print(f"{AGENT} updated the lab snapshot.", flush=True)
            result = run_triage(trigger="background")
            print(f"investigation-supervisor checked {result['alerts_considered']} active alerts. "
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
