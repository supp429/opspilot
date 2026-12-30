"""Scoped LangChain retrieval with pg_textsearch BM25 and PGVectorStore."""
import logging
import re

from langchain_core.retrievers import BaseRetriever
import psycopg

from app.core.exceptions import StoreUnavailable
from app.llm import providers
from app.storage import database as db
from .postgres import INDEX_LOCK, KnowledgeIndex, as_document
from .ranking import fuse
from .vectors import nearest

LOG = logging.getLogger(__name__)


def _passage(doc):
    return dict(doc.metadata, chunk_id=doc.id, search_text=doc.page_content)


class HybridRetriever(BaseRetriever):
    """Apply one set of eligibility rules before both top-ten searches."""

    platform: str
    environment: str
    categories: list[str] | None = None
    kind: str | None = None
    alert_name: str | None = None
    component: str | None = None
    preferred_section: str | None = None
    preferred_category: str | None = None

    def _filters(self):
        filters = {}
        for field in ("platform", "environment", "alert_name", "component"):
            value = getattr(self, field)
            if field in ("platform", "environment") or value:
                filters[field] = ["all", value] if value and value != "all" else ["all"]
        if self.categories is not None:
            filters["category"] = self.categories
        if self.kind is not None:
            filters["kind"] = [self.kind]
        return filters

    def _get_relevant_documents(self, query, *, run_manager, trace=None):
        trace = trace if trace is not None else {}
        trace.pop("reason", None)
        trace.pop("ranking", None)
        filters = self._filters()
        trace.update(query=query, platform=self.platform, environment=self.environment,
                     categories=self.categories, kind=self.kind, filters=filters,
                     preferred_section=self.preferred_section, preferred_category=self.preferred_category,
                     mode="unavailable")
        if not db.enabled():
            return []
        with db.knowledge_connect() as conn:
            # The keyword and vector connections must see the same published corpus.
            conn.execute("SELECT pg_advisory_xact_lock_shared(%s)", (INDEX_LOCK,))
            table = conn.execute("""
                SELECT n.nspname AS schema_name
                FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE c.oid = to_regclass('knowledge_chunks')
            """).fetchone()
            if not table:
                return []
            index = KnowledgeIndex(conn=conn, filters=filters)
            keyword = [_passage(doc) for doc in index.invoke(
                query, config={"callbacks": run_manager.get_child()})]
            semantic = []
            provider = providers.current()
            if not provider or not provider.embedding_model:
                trace["reason"] = "No embedding provider configured."
            elif not index.has_embeddings(provider.embedding_space):
                trace["reason"] = "No matching indexed embeddings in this scope."
            else:
                try:
                    semantic = nearest(query, table["schema_name"], provider, filters)
                except Exception as exc:
                    LOG.warning("Vector retrieval unavailable (%s). Using keyword retrieval.", type(exc).__name__)
                    trace["reason"] = "The query embedding or vector search failed."
        trace["mode"] = "hybrid" if semantic else "bm25"
        ranked = fuse(keyword, semantic, trace=trace, preferred_section=self.preferred_section,
                      preferred_category=self.preferred_category)
        return [as_document(row) for row in ranked]


def search(query, platform, env, *, trace=None, **filters):
    trace = trace if trace is not None else {}
    retriever = HybridRetriever(platform=platform or "all", environment=env or "all", **filters)
    docs = retriever.invoke(query, trace=trace)
    return [_passage(doc) for doc in docs], trace["mode"]


def retrieve(query, platform, env, **filters):
    try:
        return search(query, platform, env, **filters)
    except (psycopg.Error, StoreUnavailable):
        LOG.warning("Knowledge search unavailable. Returning operational evidence only.")
        return [], "unavailable"


def image_passages(question, symptoms, cluster, env, *, kind=None, trace=None, purpose="diagnosis"):
    evidence = symptoms or question
    access = re.search(r"unauthorized|denied|(?:image\s*)?pull\s*secrets?|credential|permission", evidence, re.I)
    manifest = re.search(r"manifest (?:unknown|not found)|(?:image|tag|digest) not found|missing tag", evidence, re.I)
    # Only a single clear signal can exclude another cause. "Not found" alone is ambiguous.
    dns = re.search(r"no such host|DNS (?:lookup|resolution) fail", evidence, re.I)
    categories = [name for name, match in (("access", access), ("manifest", manifest), ("dns", dns)) if match]
    preference = None
    if not categories:
        categories = ["access", "manifest"]
        if re.search(r"authenticat|identity|forbidden|secret", evidence, re.I):
            preference = "access"
        elif re.search(r"\b(tag|digest|manifest|release)\b", evidence, re.I):
            preference = "manifest"
    platform = cluster.split("-")[0] if cluster else "all"
    return retrieve(f"ImagePullBackOff {symptoms} {question}", platform, env,
                    categories=categories, kind=kind, trace=trace, alert_name="ImagePullBackOff",
                    component="container_registry", preferred_section=purpose, preferred_category=preference)
