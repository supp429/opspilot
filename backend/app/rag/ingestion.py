"""Index the reviewed corpus, reusing embeddings for unchanged passages."""
import json

from app.core.config import CORPUS, SQL_DIR
from app.llm import providers
from app.storage import database as db
from .chunking import chunks


def index(directory=CORPUS, *, keywords_only=False):
    passages = list(chunks(directory))
    if not passages:
        raise ValueError("Refusing to replace the knowledge base with an empty corpus.")
    provider = None if keywords_only else providers.current()
    with db.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(721004)")
        conn.execute((SQL_DIR / "rag.sql").read_text())
        with conn.cursor() as cursor:
            cursor.executemany("""
                INSERT INTO knowledge_chunks
                    (chunk_id, document, title, section, kind, platform, environment, excerpt, search_text, category)
                VALUES (%(chunk_id)s, %(document)s, %(title)s, %(section)s, %(kind)s,
                        %(platform)s, %(environment)s, %(excerpt)s, %(search_text)s, %(category)s)
                ON CONFLICT DO NOTHING
            """, passages)
        conn.execute("DELETE FROM knowledge_chunks WHERE NOT (chunk_id = ANY(%s))",
                     ([p["chunk_id"] for p in passages],))
        if provider and provider.embedding_model:
            missing = conn.execute("""
                SELECT chunk_id, search_text FROM knowledge_chunks
                WHERE embedding IS NULL OR embedding_model IS DISTINCT FROM %s ORDER BY chunk_id
            """, (provider.embedding_space,)).fetchall()
            if missing:
                vectors = provider.embed([row["search_text"] for row in missing])
                with conn.cursor() as cursor:
                    cursor.executemany("""
                        UPDATE knowledge_chunks SET embedding = %s::public.vector, embedding_model = %s
                        WHERE chunk_id = %s
                    """, [(json.dumps(v), provider.embedding_space, row["chunk_id"])
                          for row, v in zip(missing, vectors, strict=True)])
        return conn.execute("""
            SELECT count(DISTINCT document) AS documents, count(*) AS passages,
                   count(embedding) AS embeddings FROM knowledge_chunks
        """).fetchone()
