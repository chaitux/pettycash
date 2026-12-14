"""Model factory (ADR 0006). Local Ollama by default; paid providers only when configured."""

from collections.abc import Sequence
from typing import Any, cast

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.runnables import Runnable

from agentorch.settings import get_settings


def _model(name: str, fmt: dict[str, Any] | None = None) -> BaseChatModel:
    s = get_settings()
    if s.provider == "openai":  # optional extra, not installed by default
        from langchain_openai import ChatOpenAI

        return cast(BaseChatModel, ChatOpenAI(model=name, timeout=s.llm_timeout_s, max_retries=2))
    if s.provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        model = ChatAnthropic(model_name=name, timeout=s.llm_timeout_s, max_retries=2, stop=None)
        return cast(BaseChatModel, model)
    from langchain_ollama import ChatOllama

    return ChatOllama(
        model=name,
        base_url=s.ollama_url,
        temperature=0,
        reasoning=False,  # qwen3 thinking off: faster, and we never show chain of thought
        client_kwargs={"timeout": s.llm_timeout_s},
        format=fmt,
    )


def chat_models(fmt: dict[str, Any] | None = None) -> list[BaseChatModel]:
    """Primary then fallback. `fmt` is a JSON schema for structured output (Ollama only)."""
    s = get_settings()
    return [_model(s.model_primary, fmt), _model(s.model_fallback, fmt)]


def with_tools(models: Sequence[BaseChatModel], tools: Sequence[Any]) -> Runnable[Any, BaseMessage]:
    bound = [m.bind_tools(tools) for m in models]
    return bound[0].with_fallbacks(bound[1:]) if len(bound) > 1 else bound[0]


def plain(models: Sequence[BaseChatModel]) -> Runnable[Any, BaseMessage]:
    return models[0].with_fallbacks(list(models[1:])) if len(models) > 1 else models[0]


def tokens_of(msg: BaseMessage) -> int:
    usage = getattr(msg, "usage_metadata", None) if isinstance(msg, AIMessage) else None
    return int(usage["total_tokens"]) if usage else 0
