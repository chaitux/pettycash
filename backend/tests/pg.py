"""Throwaway Postgres + pgvector with migrations and seed data. Shared by tests and evals."""

import os
from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def migrated_postgres() -> Iterator[str]:
    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer("pgvector/pgvector:pg17", driver="psycopg") as pg:
        url = pg.get_connection_url()
        os.environ["AO_DATABASE_URL"] = url
        from agentorch.db.session import get_engine
        from agentorch.settings import get_settings

        get_settings.cache_clear()
        get_engine.cache_clear()
        from alembic import command
        from alembic.config import Config

        here = os.path.dirname(__file__)
        cfg = Config(os.path.join(here, "..", "alembic.ini"))
        cfg.set_main_option("script_location", os.path.join(here, "..", "migrations"))
        command.upgrade(cfg, "head")
        from sqlalchemy.orm import Session

        from agentorch.db.seed import seed

        with Session(get_engine()) as s:
            seed(s)
        yield url
