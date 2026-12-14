import os
from collections.abc import Iterator
from typing import Any

import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from agentorch.tokens.service import new_private_hex

os.environ.setdefault("AO_TOKEN_PRIVATE_KEY", new_private_hex())
os.environ.setdefault("AO_DEV_JWT_SECRET", "test-secret-" + "0" * 32)
os.environ.setdefault("AO_DEV_LOGIN", "true")


class DemoChat(BaseChatModel):
    """Scripted chat model for deterministic agent tests. Replies are consumed in order."""

    script: list[AIMessage]

    @property
    def _llm_type(self) -> str:
        return "demo"

    def bind_tools(self, tools: Any, **_: Any) -> "DemoChat":  # type: ignore[override]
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
    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer("pgvector/pgvector:pg17", driver="psycopg") as pg:
        url = pg.get_connection_url()
        os.environ["AO_DATABASE_URL"] = url
        os.environ["AO_OLLAMA_URL"] = "http://127.0.0.1:9"  # memory embedder off in tests
        from agentorch.db.session import get_engine
        from agentorch.settings import get_settings

        get_settings.cache_clear()
        get_engine.cache_clear()
        from alembic import command
        from alembic.config import Config

        cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
        cfg.set_main_option(
            "script_location", os.path.join(os.path.dirname(__file__), "..", "migrations")
        )
        command.upgrade(cfg, "head")
        from sqlalchemy.orm import Session

        from agentorch.db.seed import seed

        with Session(get_engine()) as s:
            seed(s)
        yield url
