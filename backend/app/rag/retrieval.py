"""Scope retrieval to applicable knowledge before ranking matches."""
import json
import logging
import re

import psycopg

from app.core.exceptions import StoreUnavailable
from app.llm import providers
from app.storage import database as db
from .ranking import fuse

LOG = logging.getLogger(__name__)


def search(query, platform, env, *, categories=None, kind=None, trace=None):
    """Both rankings filter scope before limiting. Unknown scopes match global guidance only."""
    if trace is not None:
        trace.update(query=query, platform=platform, environment=env, categories=categories, kind=kind)

    def keywords_only(reason):
        if trace is not None:
            trace["reason"] = reason
        return fuse(keyword, [], trace=trace), "bm25"

    if not db.enabled():
        return [], "unavailable"
    scope = (platform or "all", env or "all", categories, categories, kind, kind)
    sql = """
        WITH scoped AS MATERIALIZED (
            SELECT chunk_id, document, title, section, kind, platform, environment, excerpt, search_text, embedding, embedding_model
            FROM knowledge_chunks
            WHERE platform IN ('all', %s) AND environment IN ('all', %s)
              AND (%s::text[] IS NULL OR category = ANY(%s::text[]))
              AND (%s::text IS NULL OR kind = %s)
        )
    """
    with db.connect() as conn:
        if not conn.execute("SELECT to_regclass('knowledge_chunks') AS kb").fetchone()["kb"]:
            return [], "unavailable"
        keyword = conn.execute(sql + """
            SELECT chunk_id, document, title, section, kind, platform, environment, excerpt,
                   search_text OPERATOR(public.<@>) public.to_bm25query(%s, 'knowledge_bm25') AS score
            FROM scoped ORDER BY score, chunk_id LIMIT 10
        """, (*scope, query)).fetchall()
        keyword = [r for r in keyword if r["score"] < 0]
        provider = providers.current()
        if not provider or not provider.embedding_model:
            return keywords_only("No embedding provider configured.")
        if not conn.execute(sql + """
            SELECT 1 FROM scoped WHERE embedding IS NOT NULL AND embedding_model = %s LIMIT 1
        """, (*scope, provider.embedding_space)).fetchone():
            return keywords_only("No matching indexed embeddings in this scope.")
        try:
            vector = provider.embed([query])[0]
        except Exception:
            LOG.warning("Query embedding unavailable. Using keyword retrieval.")
            return keywords_only("The query embedding failed.")
        semantic = conn.execute(sql + """
            SELECT chunk_id, document, title, section, kind, platform, environment, excerpt,
                   embedding OPERATOR(public.<=>) %s::public.vector AS score
            FROM scoped WHERE embedding IS NOT NULL AND embedding_model = %s
            ORDER BY score, chunk_id LIMIT 10
        """, (*scope, json.dumps(vector), provider.embedding_space)).fetchall()
        return fuse(keyword, semantic, trace=trace), "hybrid"


def retrieve(query, platform, env, **filters):
    try:
        return search(query, platform, env, **filters)
    except (psycopg.Error, StoreUnavailable):
        LOG.warning("Knowledge search unavailable. Returning operational evidence only.")
        return [], "unavailable"


def image_passages(question, symptoms, cluster, env, *, kind=None, trace=None):
    categories = ["access", "manifest"]
    if re.search(r"manifest unknown|not found|missing tag", symptoms or question, re.I):
        categories = ["manifest"]
    elif re.search(r"unauthorized|denied|credential|permission", symptoms or question, re.I):
        categories = ["access"]
    platform = cluster.split("-")[0] if cluster else "all"
    return retrieve(f"ImagePullBackOff {symptoms} {question}", platform, env,
                    categories=categories, kind=kind, trace=trace)
