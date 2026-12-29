[OpsPilot overview (main README)](https://github.com/supp429/opspilot/blob/main/README.md)

# How OpsPilot uses RAG

OpsPilot uses retrieval-augmented generation (RAG) to help engineers investigate Kubernetes alerts. It finds relevant troubleshooting steps and shows where the advice came from.

## What’s in the corpus?

**3 runbooks + 3 resolved incidents → 10 passages → 10 embeddings**

The [corpus](https://github.com/supp429/opspilot/tree/main/knowledge) is the collection of reviewed documents OpsPilot searches. Each runbook pairs with a simulated incident about registry access, missing image tags or OpenShift operator failures.

## How it works

1. **Split the documents.** LangChain splits each Markdown file by heading. Each passage keeps its filename and section title for citations.
2. **Embed and store.** OpenAI’s `text-embedding-3-small` turns each passage into a vector that represents its meaning. PostgreSQL stores the vector with the text and its source.
3. **Run a hybrid search.** OpsPilot filters by platform and environment. BM25 matches terms like `unauthorized`, while `pgvector` finds similar symptoms described in different words.
4. **Generate a cited answer.** GPT uses the current alerts and up to five matching passages to suggest next steps. OpsPilot checks that each citation points to a source it supplied.

## Try it in the Assistant

**Why is ImagePullBackOff happening on aks-dev01?**

Four alerts report `registry pull unauthorized`. Check whether the account pulling the image has permission to read the repository. [1]

**Have we seen this before?**

In CASE-101, a credential change disrupted image pulls. [2] Check whether credentials changed just before the current alerts began.

Open **View reasoning and sources** to inspect the evidence and retrieved passages.

[1. Registry authentication](https://github.com/supp429/opspilot/blob/main/knowledge/runbooks/kubernetes/image-pull.md#diagnosis-registry-authentication) · [2. CASE-101](https://github.com/supp429/opspilot/blob/main/knowledge/resolved_incidents/case-registry.md) · [RAG source code](https://github.com/supp429/opspilot/tree/main/backend/app/rag)
