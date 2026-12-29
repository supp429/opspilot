"""Request, model output and graph state for scoped conversations."""
from typing import Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Environment
from app.rag.citations import Claim


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=6000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    env: Environment = "prod"
    cluster_id: str | None = Field(default=None, max_length=64)
    focus_id: str | None = Field(default=None, max_length=80)
    focus_run_id: int | None = Field(default=None, gt=0)
    message: str = Field(min_length=1, max_length=2000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=10)


class Answer(BaseModel):
    answer: str = Field(min_length=1, max_length=6000)
    source_ids: list[str]


class State(TypedDict, total=False):
    request: ChatRequest
    snapshot: dict
    env: str
    cluster_id: str | None
    topic: str
    records: list[dict]
    sources: list[dict]
    answer: str
    engine: str
    model: str | None
    stop: bool
    finding: dict | None
    focus: dict | None
    fresh: bool
    retrieval: str
    suggestions: list[str]
    trace: dict
    report: dict | None


class CitedAnswer(BaseModel):
    summary: Claim
    assessment: Claim | None
    steps: list[Claim] = Field(max_length=5)


class CaseComparison(BaseModel):
    assessment: Claim
