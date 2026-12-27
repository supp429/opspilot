"""Exercise the real LangChain and OpenAI request serialization without network calls."""
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx2

from app.agents.assistant import guidance
from app.llm import providers
from app.observability import usage


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(providers, "dotenv_values", return_value={}))
        self.enterContext(patch.dict(os.environ, {
            "LLM_PROVIDER": "openrouter", "OPENROUTER_API_KEY": "router-test",
            "OPENAI_API_KEY": "direct-test", "ANTHROPIC_API_KEY": "anthropic-test",
            "OPENAI_BASE_URL": "https://unused.invalid/v1",
            "LLM_MODEL": "", "EMBEDDING_MODEL": "", "OPSPILOT_GPT_MODEL": "",
        }))

    def test_gateway_and_direct_requests(self):
        for name, base, prefix, token in (
                ("openrouter", "https://openrouter.ai/api/v1", "openai/", "router-test"),
                ("openai", "https://api.openai.com/v1", "", "direct-test")):
            with self.subTest(name=name), patch.dict(os.environ, {"LLM_PROVIDER": name}):
                provider = providers.current()
                self.assertNotIn(token, repr(provider))
                requests = []

                def respond(client, request, **kwargs):
                    requests.append(request)
                    if request.url.path.endswith("/embeddings"):
                        body = {"object": "list", "usage": {"prompt_tokens": 3, "total_tokens": 3,
                                                            "cost": 0.00000006}, "data": [
                            {"index": 0, "object": "embedding", "embedding": [1.] + [0.] * 1535}]}
                    else:
                        content = json.dumps({"summary": {"text": "Check identity.", "sources": [1]},
                                              "assessment": None, "steps": []})
                        body = {"id": "chatcmpl-test", "model": provider.model,
                                "object": "chat.completion", "created": 1, "usage": {
                                    "prompt_tokens": 99, "completion_tokens": 12, "total_tokens": 111,
                                    "cost": 0.00015, "extra_detail": "do not expose"},
                                "choices": [{"finish_reason": "stop", "index": 0,
                                             "message": {"role": "assistant", "content": content}}]}
                    return httpx2.Response(200, json=body, request=request)

                with usage.capture_calls() as calls, patch.object(httpx2.Client, "send", autospec=True, side_effect=respond):
                    self.assertEqual(len(provider.embed(["image pull"])[0]), 1536)
                    answer = guidance._gpt("Why?", [{"kind": "knowledge"}], provider, "guide")
                    self.assertEqual(answer.summary.text, "Check identity.")
                self.assertEqual([call["purpose"] for call in calls], ["embedding", "answer"])
                self.assertEqual([call["cost_usd"] for call in calls], [0.00000006, 0.00015])
                self.assertEqual([call["total_tokens"] for call in calls], [3, 111])
                self.assertEqual(calls[1]["input_tokens"], 99)
                self.assertEqual(calls[1]["output_tokens"], 12)
                self.assertNotIn("do not expose", str(calls))
                self.assertNotIn(token, str(calls))

                self.assertEqual([str(r.url) for r in requests], [base + "/embeddings", base + "/chat/completions"])
                for req in requests:
                    self.assertEqual(req.headers["authorization"], "Bearer " + token)
                    self.assertNotIn(token, req.content.decode())
                embedding, chat = [json.loads(r.content) for r in requests]
                self.assertEqual(embedding["input"], ["image pull"])
                self.assertEqual(embedding["encoding_format"], "float")
                self.assertEqual(embedding["model"], prefix + "text-embedding-3-small")
                self.assertEqual(chat["model"], prefix + "gpt-5.4-mini")
                self.assertEqual(chat["response_format"]["type"], "json_schema")
                if name == "openrouter":
                    self.assertTrue(chat["provider"]["require_parameters"])
                else:
                    self.assertNotIn("provider", chat)

    def test_selection_fails_closed_and_models_can_be_overridden(self):
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}):
            self.assertIsNone(providers.current())
        with patch.dict(os.environ, {"LLM_PROVIDER": "unknown"}):
            self.assertIsNone(providers.current())
        with patch.dict(os.environ, {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": ""}):
            self.assertIsNone(providers.current())
        with patch.dict(os.environ, {"LLM_MODEL": "openai/gpt-custom", "EMBEDDING_MODEL": "openai/embedding-custom"}):
            self.assertEqual(providers.current().model, "openai/gpt-custom")
            self.assertEqual(providers.current().embedding_model, "openai/embedding-custom")
            with patch.dict(os.environ, {"LLM_PROVIDER": "openai"}):
                self.assertEqual(providers.current().model, "gpt-custom")
                self.assertEqual(providers.current().embedding_model, "embedding-custom")

    def test_embedding_dimension_check(self):
        with patch("langchain_openai.OpenAIEmbeddings") as embeddings:
            embeddings.return_value.chunk_size = 100
            embeddings.return_value.client.create.return_value = SimpleNamespace(
                usage=None, data=[SimpleNamespace(index=0, embedding=[0.1, 0.2])])
            with self.assertRaisesRegex(ValueError, "1,536"):
                providers.current().embed(["an alert"])
