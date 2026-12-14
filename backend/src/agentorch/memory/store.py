"""Long-term memory in pgvector with provenance and trust labels (ADR 0005).

Memory is advisory context only: nothing here can set a token caveat.
"""

import logging

from langchain_ollama import OllamaEmbeddings
from sqlalchemy import select
from sqlalchemy.orm import Session

from agentorch.db.models import Memory
from agentorch.settings import get_settings

log = logging.getLogger(__name__)


def _embed(text: str) -> list[float] | None:
    s = get_settings()
    try:
        emb = OllamaEmbeddings(
            model=s.embed_model, base_url=s.ollama_url, client_kwargs={"timeout": 30}
        )
        return emb.embed_query(text)
    except Exception as exc:  # memory is optional; a down embedder must not fail a run
        log.warning("embedding failed: %s", type(exc).__name__)
        return None


def remember(session: Session, content: str, source: str, trust: str, run_id: str | None) -> None:
    vec = _embed(content)
    if vec is not None:
        session.add(
            Memory(content=content, embedding=vec, source=source, trust=trust, run_id=run_id)
        )


def recall(session: Session, query: str, k: int = 3) -> list[str]:
    """Top-k memories as labeled lines, e.g. '[trusted:system] Paid INV-1 ...'."""
    vec = _embed(query)
    if vec is None:
        return []
    # Only trusted memory (built from executed tool calls) reaches prompts; filtered before ranking.
    q = select(Memory).where(Memory.trust == "trusted")
    rows = session.scalars(q.order_by(Memory.embedding.cosine_distance(vec)).limit(k))
    return [f"[{m.trust}:{m.source}] {m.content}" for m in rows]
