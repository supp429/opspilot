CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
CREATE EXTENSION IF NOT EXISTS pg_textsearch WITH SCHEMA public;

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    chunk_id text PRIMARY KEY,
    document text NOT NULL,
    title text NOT NULL,
    section text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('runbook', 'case')),
    platform text NOT NULL,
    environment text NOT NULL,
    excerpt text NOT NULL,
    search_text text NOT NULL,
    embedding public.vector(1536)
);
ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS category text;
ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS embedding_model text;
ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS alert_name text;
ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS component text;
ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS section_type text;
-- Before provider selection, all stored vectors came from this model.
UPDATE knowledge_chunks SET embedding_model = 'openai/text-embedding-3-small'
WHERE embedding IS NOT NULL AND embedding_model IS NULL;
CREATE INDEX IF NOT EXISTS knowledge_bm25 ON knowledge_chunks
    USING bm25(search_text) WITH (text_config='english');
