"""Reciprocal rank fusion for keyword and vector search results."""


def fuse(keyword, semantic, *, trace=None):
    scores, matches, ranks = {}, {}, {}
    for method, ranking in (("bm25", keyword), ("semantic", semantic)):
        for rank, row in enumerate(ranking, start=1):
            key = row["chunk_id"]
            matches[key] = row
            scores[key] = scores.get(key, 0) + 1 / (60 + rank)
            if trace is not None:
                # SQL sorts negative BM25 and cosine distance ascending. Show higher-is-better scores.
                score = -row["score"] if method == "bm25" else 1 - row["score"]
                ranks.setdefault(key, {})[method] = {"rank": rank, "score": score}
    ordered = sorted(scores, key=scores.get, reverse=True)
    if trace is not None:
        trace["ranking"] = [
            dict(id="knowledge:" + key, document=matches[key]["document"], section=matches[key]["section"],
                 rank=rank, rrf=scores[key], **ranks[key])
            for rank, key in enumerate(ordered, start=1)
        ]
    return [matches[key] for key in ordered[:5]]
