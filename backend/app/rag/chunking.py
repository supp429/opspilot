"""Turn reviewed Markdown sections into passages with stable citation IDs."""
import hashlib
import re

from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter


def reviewed_documents(directory):
    # Filenames are part of existing citations and chunk IDs, independent of folders.
    by_name = {}
    for collection in ("runbooks", "resolved_incidents"):
        for path in (directory / collection).rglob("*.md"):
            if any(part.casefold() == "drafts" for part in path.relative_to(directory).parts):
                continue
            key = path.name.casefold()
            if key in by_name:
                raise ValueError(f"Duplicate knowledge filename: {path.name}")
            by_name[key] = path
    return sorted(by_name.values(), key=lambda path: path.name)


def documents(directory):
    """Split within a section only. Keep scope and citation data on every child."""
    headers = MarkdownHeaderTextSplitter(headers_to_split_on=[("##", "section")])
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=300, chunk_overlap=30, length_function=lambda text: len(text.split()),
        separators=["\n\n", "\n", ". ", " "], keep_separator="end",
    )
    for path in reviewed_documents(directory):
        title, scope, body = path.read_text(encoding="utf-8").split("\n", 2)
        fields = [field.strip() for field in scope.split("|")]
        if len(fields) == 4:  # Original corpus format
            fields.extend(["all", "all"])
        if len(fields) != 6 or not all(fields) or not title.startswith("# "):
            raise ValueError(f"Invalid knowledge document {path.name}")
        title = title[2:].strip()
        kind, platform, env, category, alert_name, component = fields
        sections = headers.split_text(body)
        if (not sections or not title or kind not in ("runbook", "case")
                or platform not in ("all", "aks", "eks", "ocp", "gke")
                or env not in ("all", "dev", "test", "prod")):
            raise ValueError(f"Invalid knowledge document {path.name}")
        for section in sections:
            label = section.metadata.get("section", "")
            match = re.fullmatch(r"(?:\[(overview|diagnosis|recovery|verification|case)\] )?([^\s\[].*)", label)
            if not match:
                raise ValueError(f"Invalid section in {path.name}: {label}")
            purpose, heading = match.groups()
            purpose = purpose or ("case" if kind == "case" else "general")
            for position, chunk in enumerate(splitter.split_documents([section])):
                excerpt = " ".join(chunk.page_content.split())
                searchable = f"{title}\n{heading}\n{excerpt}"
                # Preserve the existing content-based IDs when enriching metadata.
                identity = " | ".join(fields[:4])
                key = f"{path.name}\n{identity}\n{position}\n{searchable}"
                yield Document(
                    id=hashlib.sha256(key.encode()).hexdigest(), page_content=searchable,
                    metadata=dict(document=path.name, title=title, section=heading, kind=kind,
                                  platform=platform, environment=env, category=category,
                                  alert_name=alert_name, component=component, section_type=purpose,
                                  excerpt=excerpt),
                )


def chunks(directory):
    """Return the passage mapping used by callers inspecting the corpus."""
    for doc in documents(directory):
        yield dict(doc.metadata, chunk_id=doc.id, search_text=doc.page_content)
