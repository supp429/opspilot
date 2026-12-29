# OpsPilot | Week 2 RAG submission

[OpsPilot overview (main README)](https://github.com/supp429/opspilot/blob/main/README.md) · [How OpsPilot uses RAG (one-page PDF)](OpsPilot-Week-2-Corpus-and-RAG.pdf)

## Investigating an image pull failure

Four workloads on the development cluster `aks-dev01` report `ImagePullBackOff`.
The events in the payments, catalog, orders and search namespaces all contain
`registry pull unauthorized`. OpsPilot uses current alert records to identify the
symptoms and retrieves reviewed knowledge to recommend the next checks.

![OpsPilot dashboard in dark mode with the development cluster finding and its four related alerts](dashboard-dev.png)

## Run the investigation

Use the application checkout for Week 2. The `docs` branch holds the submission materials.
Follow **Local development** in the application README to start PostgreSQL, load the
sample data and launch OpsPilot.

For the full hybrid search demo, configure OpenRouter or OpenAI as described under
**Hosted models** in `backend/README.md`. Keep the key in the ignored root `.env` file.
In a separate terminal, run the following from the application repository root.

```sh
cd backend
uv run python -m app.rag
```

With the supplied corpus and a working embedding provider, the index contains six
documents, ten passages and ten embeddings. Hosted calls can incur charges.
Without a key, `uv run python -m app.rag --keywords-only` enables BM25 search
and directly cited excerpts.

Open [OpsPilot](http://localhost:8000). Choose **Dev** in **Needs immediate attention**
and find `aks-dev01` in the **Development** group under **Clusters**. Open **Assistant** and select
**New chat** to start across all environments. Keep the following questions in one
conversation.

| Ask OpsPilot | What to inspect |
| --- | --- |
| Why is ImagePullBackOff happening on aks-dev01? | Check the four alerts and the cited **Registry authentication** section. The shared error points to an access problem. |
| How can we resolve this? | Look for checks on the pull identity, registry permissions and credential references, then steps to verify recovery. |
| Have we seen this before? | Compare the symptoms with **CASE-101**, a past incident after a credential rotation. That incident suggests a check. It does not establish the current cause. |
| Is this issue happening in other clusters? | The supplied snapshot has no active alerts of the same type on the other 11 clusters. Check which clusters the assistant examined. |
| Run fresh triage for ALR-364742 | Open **Alerts**, search for this ID, select the alert name and choose **History** to inspect the saved finding and its evidence. |

## Verify the RAG pipeline

Open **View reasoning and sources** under the first answer. Expand **Operational
evidence** to see the alert records, then **Knowledge search** to check the query,
filters, retrieval mode and passage rankings. Select an inline citation to read
the source text.

| Stage | Implementation |
| --- | --- |
| Corpus | Reviewed Markdown under `knowledge/runbooks/` and `knowledge/resolved_incidents/`. |
| Chunking | LangChain splits by section, then divides long sections into passages of up to 300 words with up to 30 words of overlap. |
| Embedding and storage | The indexer stores 1,536-dimensional embeddings with passage text, scope and source metadata in PostgreSQL. |
| Retrieval | Both searches filter for applicable knowledge. `pg_textsearch` scores keyword matches using BM25. `pgvector` finds semantically similar passages. Reciprocal rank fusion combines the rankings within preference groups. |
| Cited generation | GPT receives the operational evidence and up to five retrieved passages. OpsPilot validates citation references and falls back to local guidance if validation fails. |

The assistant can save triage findings without adding them to the reviewed knowledge
corpus. The operator remains responsible for confirming the cause and applying any fix.

The [ingestion diagram](rag_database_architecture.md#ingestion-pipeline-design)
shows how LangChain indexes reviewed documents in PostgreSQL.
The [hybrid search diagram](rag_database_architecture.md#how-the-agents-retrieve-knowledge)
shows how both agents retrieve the indexed passages.
