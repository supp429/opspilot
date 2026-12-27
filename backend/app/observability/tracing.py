"""Opt-in persistence of public answer traces."""
import logging
import os

import psycopg
from psycopg.types.json import Jsonb

from app.core.exceptions import StoreUnavailable
from app.storage import database as db


def save(result):
    """Saving questions and replies beyond this chat requires explicit local opt-in."""
    if not db.enabled() or os.getenv("OPSPILOT_SAVE_TRACES") != "1":
        return None
    try:
        with db.connect() as conn:
            row = conn.execute("""
                INSERT INTO assistant_traces (environment, cluster_id, answer, engine, as_of, trace)
                VALUES (%s, %s, %s, %s, %s, %s) RETURNING trace_id
            """, (result["env"], result["cluster_id"], result["answer"], result["engine"],
                  result["as_of"], Jsonb(result["trace"]))).fetchone()
            return row["trace_id"]
    except (StoreUnavailable, psycopg.Error, ValueError, TypeError):
        logging.getLogger(__name__).warning("Could not save assistant trace. Check the database schema.")
        return None
