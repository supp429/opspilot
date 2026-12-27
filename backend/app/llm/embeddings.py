"""Batch embedding requests, preserve usage metrics and check vector dimensions."""
from langchain_core.embeddings import Embeddings

from app.observability.usage import model_call

DIMENSIONS = 1536


class ProviderEmbeddings(Embeddings):
    """Bind LangChain's document and query operations to one audited model space."""

    def __init__(self, provider):
        self.provider = provider

    def embed_documents(self, texts):
        return self.provider.embed(texts)

    def embed_query(self, text):
        return self.provider.embed([text])[0]


def embed(provider, texts, base_url):
    from langchain_openai import OpenAIEmbeddings
    client = OpenAIEmbeddings(api_key=provider.key, base_url=base_url,
                              model=provider.embedding_model, check_embedding_ctx_length=False,
                              request_timeout=15, max_retries=0)
    # The high-level embed_documents helper discards the API's usage object.
    vectors = []
    for start in range(0, len(texts), client.chunk_size):
        batch = texts[start:start + client.chunk_size]
        with model_call(provider.name, provider.embedding_model, "embedding") as usage:
            response = client.client.create(input=batch, model=provider.embedding_model, encoding_format="float")
            if response.usage:
                usage.update(response.usage.model_dump())
            rows = sorted(response.data, key=lambda row: row.index)
            if len(rows) != len(batch) or any(row.index != i or len(row.embedding) != DIMENSIONS
                                              for i, row in enumerate(rows)):
                raise ValueError("Expected one 1,536-dimensional embedding per input.")
            vectors.extend(row.embedding for row in rows)
    return vectors
