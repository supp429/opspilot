"""Coordinate cached dashboard triage and operator-requested refreshes."""
from dataclasses import dataclass
from threading import Lock
from time import monotonic

from fastapi import APIRouter, HTTPException

from app.agents.supervisor import run_triage
from app.core.config import ENVS, Environment
from app.storage import database as db, records as data

router = APIRouter()
TRIAGE_CACHE_SECONDS = 60


@dataclass
class CachedTriage:
    revision: str
    created_at: float
    result: dict


_triage_cache: dict[tuple[bool, str], CachedTriage] = {}
_triage_locks = {(live, env): Lock() for live in (True, False) for env in ("all", *ENVS)}


def get_triage(env: Environment, *, force: bool = False) -> dict:
    # Serialize runs for the same environment so a late run cannot overwrite a newer one.
    key = (db.lab_enabled(), env)
    with _triage_locks[key]:
        revision = data.triage_revision()
        cached = _triage_cache.get(key)
        if not force and cached and cached.revision == revision and monotonic() - cached.created_at < TRIAGE_CACHE_SECONDS:
            return cached.result

        result = run_triage(env, trigger="on_demand") if force and db.enabled() else run_triage(env)
        if data.triage_revision() != revision:
            _triage_cache.pop(key, None)
            raise HTTPException(status_code=409, detail="Data changed during triage. Reload and try again.")
        _triage_cache[key] = CachedTriage(revision, monotonic(), result)
        return result


@router.get("/api/triage")
def triage(env: Environment = "all"):
    return get_triage(env)


@router.post("/api/triage/run")
def triage_run(env: Environment = "all"):
    return get_triage(env, force=True)
