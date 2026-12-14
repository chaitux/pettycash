import os
from collections.abc import Iterator
from typing import Any

import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from agentorch.tokens.service import new_private_hex
from tests.pg import migrated_postgres

os.environ.setdefault("AO_TOKEN_PRIVATE_KEY", new_private_hex())
os.environ.setdefault("AO_DEV_JWT_SECRET", "test-secret-" + "0" * 32)
os.environ.setdefault("AO_DEV_LOGIN", "true")


class DemoChat(BaseChatModel):
    """Scripted chat model for deterministic agent tests. Replies are consumed in order."""

    script: list[AIMessage]

    @property
    def _llm_type(self) -> str:
        return "demo"

    def bind_tools(self, tools: Any, **_: Any) -> "DemoChat":
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self.script.pop(0))])


def route(next_: str, instruction: str = "go") -> AIMessage:
    import json

    return AIMessage(json.dumps({"next": next_, "instruction": instruction}))


def tool(name: str, **args: Any) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"c-{name}"}])


@pytest.fixture(scope="session")
def pg_url() -> Iterator[str]:
    """Real Postgres + pgvector with migrations applied (needs Docker)."""
    os.environ["AO_OLLAMA_URL"] = "http://127.0.0.1:9"  # memory embedder off in tests
    with migrated_postgres() as url:
        yield url
