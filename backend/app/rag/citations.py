"""Check citations against supplied evidence and number sources in display order."""
from pydantic import BaseModel, ConfigDict, Field, StrictInt


class Claim(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1)
    sources: list[StrictInt] = Field(min_length=1)


def validate_source_ids(source_ids, sources):
    allowed = {s["id"] for s in sources}
    if not source_ids or not set(source_ids) <= allowed:
        raise ValueError("Answer did not cite available evidence")


def source_kinds(claim, references):
    if any(n < 1 or n > len(references) for n in claim.sources):
        raise ValueError("Unknown citation")
    return {references[n - 1]["kind"] for n in claim.sources}


class Citations:
    def __init__(self, references):
        self.references = references
        self.used = []

    def cite(self, ref):
        if ref not in self.used:
            self.used.append(ref)
        return self.used.index(ref) + 1

    def block(self, claim):
        numbers = [self.cite(self.references[n - 1]) for n in dict.fromkeys(claim.sources)]
        return {"text": claim.text, "sources": numbers}
