"""LangChain's document index and BM25 retriever share the caller's transaction."""
from typing import Any

from langchain_core.documents import Document
from langchain_core.indexing import DocumentIndex
from psycopg import sql
from pydantic import Field

INDEX_LOCK = 721004
METADATA = ("document", "title", "section", "kind", "platform", "environment",
            "category", "alert_name", "component", "section_type", "excerpt")
COLUMNS = sql.SQL(", ").join(map(sql.Identifier, ("chunk_id", "search_text", *METADATA)))


def as_document(row):
    return Document(id=row["chunk_id"], page_content=row["search_text"],
                    metadata={k: v for k, v in row.items() if k not in ("chunk_id", "search_text")})


class KnowledgeIndex(DocumentIndex):
    """Store passages, including those without vectors, and rank scoped keyword matches."""

    conn: Any = Field(exclude=True, repr=False)
    filters: dict[str, list[str]] = Field(default_factory=dict)

    def upsert(self, items, /, **kwargs):
        # The ID covers the text and original scope. Only enrichment can change in place.
        with self.conn.cursor() as cursor:
            cursor.executemany("""
                INSERT INTO knowledge_chunks
                    (chunk_id, document, title, section, kind, platform, environment, category,
                     alert_name, component, section_type, excerpt, search_text)
                VALUES (%(chunk_id)s, %(document)s, %(title)s, %(section)s, %(kind)s, %(platform)s,
                        %(environment)s, %(category)s, %(alert_name)s, %(component)s,
                        %(section_type)s, %(excerpt)s, %(search_text)s)
                ON CONFLICT (chunk_id) DO UPDATE SET alert_name = EXCLUDED.alert_name,
                    component = EXCLUDED.component, section_type = EXCLUDED.section_type
            """, [dict(doc.metadata, chunk_id=doc.id, search_text=doc.page_content) for doc in items])
        return {"succeeded": [doc.id for doc in items], "failed": []}

    def delete(self, ids=None, **kwargs):
        if ids is None:
            raise ValueError("Explicit passage IDs required.")
        removed = self.conn.execute(
            "DELETE FROM knowledge_chunks WHERE chunk_id = ANY(%s) RETURNING chunk_id", (ids,))
        return {"succeeded": [row["chunk_id"] for row in removed], "failed": []}

    def get(self, ids, /, **kwargs):
        query = sql.SQL("SELECT {} FROM knowledge_chunks WHERE chunk_id = ANY(%s)").format(COLUMNS)
        return [as_document(row) for row in self.conn.execute(query, (list(ids),))]

    def _scope(self):
        if not self.filters:
            return sql.SQL("TRUE")
        return sql.SQL(" AND ").join(
            sql.SQL("{} = ANY(%s)").format(sql.Identifier(key)) for key in self.filters
        )

    def has_embeddings(self, model):
        query = sql.SQL("""
            SELECT 1 FROM knowledge_chunks WHERE {} AND embedding IS NOT NULL
            AND embedding_model = %s LIMIT 1
        """).format(self._scope())
        return self.conn.execute(query, (*self.filters.values(), model)).fetchone() is not None

    def _get_relevant_documents(self, query, *, run_manager):
        statement = sql.SQL("""
            WITH scoped AS MATERIALIZED (
                SELECT {} FROM knowledge_chunks WHERE {}
            )
            SELECT scoped.*, search_text OPERATOR(public.<@>)
                public.to_bm25query(%s, 'knowledge_bm25') AS score
            FROM scoped ORDER BY score, chunk_id LIMIT 10
        """).format(COLUMNS, self._scope())
        rows = self.conn.execute(statement, (*self.filters.values(), query))
        return [as_document(row) for row in rows if row["score"] < 0]
