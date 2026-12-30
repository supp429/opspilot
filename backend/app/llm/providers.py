"""Server-only model selection. A credential is bound to one provider endpoint."""
from dataclasses import dataclass, field
import logging
import os

from dotenv import dotenv_values

from app.core.config import ROOT
from app.observability.usage import model_call
from app.storage import database as db
from . import embeddings

ENDPOINTS = {
    "openrouter": ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1"),
    "openai": ("OPENAI_API_KEY", "https://api.openai.com/v1"),
}


@dataclass(frozen=True)
class Provider:
    name: str
    key: str = field(repr=False)
    model: str
    embedding_model: str = ""

    @property
    def engine(self):
        return {"openai": "gpt", "openrouter": "openrouter", "anthropic": "claude"}[self.name]

    @property
    def embedding_space(self):
        # Both gateways serve the same OpenAI vectors with different model IDs.
        if self.name == "openai":
            return "openai/" + self.embedding_model
        return self.embedding_model

    def chat(self, *, timeout=22):
        if self.name == "anthropic":
            from langchain_anthropic import ChatAnthropic
            return ChatAnthropic(api_key=self.key, model=self.model, temperature=0,
                                 max_tokens=4000, timeout=timeout, max_retries=0)
        from langchain_openai import ChatOpenAI
        options = {}
        if self.name == "openrouter":
            options = {"use_responses_api": False, "extra_body": {"provider": {"require_parameters": True}}}
        return ChatOpenAI(api_key=self.key, base_url=ENDPOINTS[self.name][1], model=self.model,
                          timeout=timeout, max_retries=0, **options)

    def generate(self, schema, prompt, *, purpose="answer"):
        with model_call(self.name, self.model, purpose) as usage:
            result = self.chat().with_structured_output(schema, include_raw=True).invoke(prompt)
            raw = result["raw"]
            usage.update(raw.usage_metadata or {})
            usage.update(raw.response_metadata.get("token_usage") or {})
            if result["parsing_error"]:
                raise ValueError("Invalid structured response") from result["parsing_error"]
            return result["parsed"]

    def embed(self, texts):
        return embeddings.embed(self, texts, ENDPOINTS[self.name][1])


def current(*, planner=False) -> Provider | None:
    override = os.environ.get("OPSPILOT_TRIAGE_PLANNER") if planner else None
    # The sample dashboard's .env must not silently forward live lab observations.
    if db.lab_enabled() and not (override or os.environ.get("LLM_PROVIDER")):
        return None
    # Re-read the ignored file so a local key can be added while the app is running.
    env = {**dotenv_values(ROOT / ".env", interpolate=False), **os.environ}
    selected = (override or env.get("LLM_PROVIDER") or "").strip().lower()
    if not selected:
        if env.get("OPENAI_API_KEY"):
            selected = "openai"
        elif env.get("OPENROUTER_API_KEY"):
            selected = "openrouter"
        elif os.environ.get("ANTHROPIC_API_KEY"):
            return Provider("anthropic", os.environ["ANTHROPIC_API_KEY"],
                            os.environ.get("SRE_MODEL", "claude-sonnet-5-5"))
        else:
            return None
    if selected not in ENDPOINTS:
        logging.getLogger(__name__).warning("Unknown LLM_PROVIDER. Using local data only.")
        return None
    key = (env.get(ENDPOINTS[selected][0]) or "").strip()
    if not key:
        return None

    def model_id(model):
        if selected == "openrouter":
            return model if "/" in model else "openai/" + model
        return model.removeprefix("openai/")

    chat = env.get("LLM_MODEL") or env.get("OPSPILOT_GPT_MODEL") or "gpt-5.4-mini"
    embedding = env.get("EMBEDDING_MODEL") or "text-embedding-3-small"
    return Provider(selected, key, model_id(chat), model_id(embedding))
