"""Turn reviewed Markdown sections into passages with stable citation IDs."""
import hashlib
import re


def reviewed_documents(directory):
    # Filenames are part of existing citations and chunk IDs, independent of folders.
    by_name = {}
    for collection in ("runbooks", "resolved_incidents"):
        for path in (directory / collection).rglob("*.md"):
            if "drafts" in path.relative_to(directory).parts:
                continue
            key = path.name.casefold()
            if key in by_name:
                raise ValueError(f"Duplicate knowledge filename: {path.name}")
            by_name[key] = path
    return sorted(by_name.values(), key=lambda path: path.name)


def chunks(directory):
    for path in reviewed_documents(directory):
        header, *sections = re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.M)
        title, scope = header.strip().splitlines()
        title = title.removeprefix("# ").strip()
        kind, platform, env, category = (part.strip() for part in scope.split("|"))
        if (not sections or not title or kind not in ("runbook", "case")
                or platform not in ("all", "aks", "eks", "ocp", "gke")
                or env not in ("all", "dev", "test", "prod")):
            raise ValueError(f"Invalid knowledge document {path.name}")
        for section in sections:
            heading, text = section.strip().split("\n", 1)
            words = text.split()
            for offset in range(0, len(words), 300):
                excerpt = " ".join(words[offset:offset + 300])
                searchable = f"{title}\n{heading}\n{excerpt}"
                key = f"{path.name}\n{scope}\n{offset}\n{searchable}"
                yield dict(chunk_id=hashlib.sha256(key.encode()).hexdigest(), document=path.name,
                           title=title, section=heading, kind=kind, platform=platform, category=category,
                           environment=env, excerpt=excerpt, search_text=searchable)
