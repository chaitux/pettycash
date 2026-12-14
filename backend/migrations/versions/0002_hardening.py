"""Approval delivery flag, LangGraph checkpoint tables, least-privilege app role.

Revision ID: 0002
"""

import os
import re

from alembic import op

revision = "0002"
down_revision = "0001"

APP_ROLE = "agentorch_app"


def upgrade() -> None:
    # 0001 builds tables from the live models, so a fresh database already has this column.
    op.execute(
        "ALTER TABLE approvals ADD COLUMN IF NOT EXISTS resumed boolean NOT NULL DEFAULT false"
    )

    # Checkpoint tables are created here, by the owner, so the app role needs no DDL rights.
    from langgraph.checkpoint.postgres import PostgresSaver

    url = op.get_bind().engine.url.render_as_string(hide_password=False)
    with PostgresSaver.from_conn_string(
        url.replace("postgresql+psycopg://", "postgresql://")
    ) as cp:
        cp.setup()

    password = os.environ.get("AO_APP_DB_PASSWORD", "agentorch_app")
    if not re.fullmatch(r"[A-Za-z0-9_]{8,64}", password):  # interpolated into DDL below
        raise ValueError("AO_APP_DB_PASSWORD must be 8-64 chars of [A-Za-z0-9_]")
    # Role name is a constant and the password is validated above.
    op.execute(
        f"""
        DO $$ BEGIN
          IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
            CREATE ROLE {APP_ROLE} LOGIN PASSWORD '{password}';
          END IF;
        END $$;
        GRANT USAGE ON SCHEMA public TO {APP_ROLE};
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE};
        REVOKE UPDATE, DELETE, TRUNCATE ON audit_log FROM {APP_ROLE};
        GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE};
        """
    )


def downgrade() -> None:
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {APP_ROLE}")
    op.drop_column("approvals", "resumed")
