# ADR 0006 - LLM provider layer: LangChain chat models with fallbacks

Status: accepted (2026-12-14)

## Context
FR-13: Ollama by default, OpenAI/Anthropic pluggable but off, per-agent model routing, fallback,
retries, timeouts, token accounting.

## Options
1. Hand-written provider interface with an adapter per vendor.
2. **LangChain chat model classes** (`langchain-ollama`, optional `langchain-openai`,
   `langchain-anthropic`), already in LangGraph's dependency tree, with `.with_fallbacks()` and
   `usage_metadata` for token counts.
3. LiteLLM proxy as a separate service.

## Decision
Option 2 behind one small factory `get_model(agent_name)` that reads per-agent settings. No new
abstraction layer: LangChain's `BaseChatModel` already is the interface. Paid providers are optional
extras that are not installed by default.

## Consequences
- Fallback chain default: `qwen3:8b` -> `qwen3:4b` (both local, $0).
- Cost accounting reports tokens; dollar cost is 0 for local models and computed from a price table
  only if a paid provider is enabled.
