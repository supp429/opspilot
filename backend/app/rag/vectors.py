"""Read the existing pgvector column through LangChain without enabling native FTS."""
from threading import Lock

from langchain_postgres import PGEngine, PGVectorStore
from sqlalchemy import URL

from app.llm.embeddings import ProviderEmbeddings
from app.storage import database as db
from .postgres import METADATA

_lock = Lock()
_engine = None


def _pool():
    global _engine
    with _lock:
        if _engine is None:
            _engine = PGEngine.from_connection_string(
                URL.create("postgresql+psycopg"), connect_args=db.connection_params(),
                pool_size=3, max_overflow=2, pool_pre_ping=True, hide_parameters=True,
            )
        return _engine


async def close_pool():
    global _engine
    with _lock:
        engine, _engine = _engine, None
    if engine is not None:
        await engine.close()


def nearest(query, schema, provider, filters):
    store = PGVectorStore.create_sync(
        engine=_pool(), embedding_service=ProviderEmbeddings(provider),
        table_name="knowledge_chunks", schema_name=schema,
        id_column="chunk_id", content_column="search_text", embedding_column="embedding",
        metadata_columns=[*METADATA, "embedding_model"], metadata_json_column=None,
    )
    conditions = {name: {"$in": values} for name, values in filters.items()}
    conditions.update(embedding_model=provider.embedding_space, embedding={"$exists": True})
    pairs = store.similarity_search_with_score(query, k=10, filter=conditions)
    # Resolve equal distances in a reproducible order, including in the audit trace.
    return [dict(doc.metadata, chunk_id=doc.id, search_text=doc.page_content, score=distance)
            for doc, distance in sorted(pairs, key=lambda pair: (pair[1], pair[0].id))]
