"""Run LangChain indexing and vector backfill in one PostgreSQL transaction."""
import json

from langchain_core.indexing import InMemoryRecordManager, index as index_documents

from app.core.config import CORPUS, SQL_DIR
from app.llm import providers
from app.llm.embeddings import ProviderEmbeddings
from app.storage import database as db
from .chunking import documents
from .postgres import INDEX_LOCK, KnowledgeIndex


def _sync(conn, passages):
    # The durable record of indexed IDs is the knowledge table itself. Rebuild
    # the per-run manager under the lock so rollbacks cannot leave it out of sync.
    manager = InMemoryRecordManager(namespace="knowledge_chunks")
    fields = ("alert_name", "component", "section_type")
    incoming = {doc.id: tuple(doc.metadata[k] for k in fields) for doc in passages}
    rows = conn.execute("SELECT chunk_id, alert_name, component, section_type FROM knowledge_chunks")
    # Seed unchanged and obsolete IDs. A changed label needs an upsert, not a new embedding.
    existing = []
    for row in rows:
        key = row["chunk_id"]
        if key not in incoming or incoming[key] == tuple(row[k] for k in fields):
            existing.append(key)
    manager.update(existing)
    index_documents(passages, manager, KnowledgeIndex(conn=conn), source_id_key="document",
                    key_encoder=lambda doc: doc.id, cleanup="full")


def _backfill(conn, provider):
    missing = conn.execute("""
        SELECT chunk_id, search_text FROM knowledge_chunks
        WHERE embedding IS NULL OR embedding_model IS DISTINCT FROM %s ORDER BY chunk_id
    """, (provider.embedding_space,)).fetchall()
    if not missing:
        return
    vectors = ProviderEmbeddings(provider).embed_documents([row["search_text"] for row in missing])
    with conn.cursor() as cursor:
        cursor.executemany("""
            UPDATE knowledge_chunks SET embedding = %s::public.vector, embedding_model = %s
            WHERE chunk_id = %s
        """, [(json.dumps(v), provider.embedding_space, row["chunk_id"])
              for row, v in zip(missing, vectors, strict=True)])


def index(directory=CORPUS, *, keywords_only=False):
    passages = list(documents(directory))
    if not passages:
        raise ValueError("Refusing to replace the knowledge base with an empty corpus.")
    provider = None if keywords_only else providers.current()
    with db.knowledge_connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (INDEX_LOCK,))
        conn.execute((SQL_DIR / "rag.sql").read_text())
        _sync(conn, passages)
        if provider and provider.embedding_model:
            _backfill(conn, provider)
        return conn.execute("""
            SELECT count(DISTINCT document) AS documents, count(*) AS passages,
                   count(embedding) AS embeddings FROM knowledge_chunks
        """).fetchone()
