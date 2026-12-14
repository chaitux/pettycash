"""Initial schema, append-only audit log, seed policies.

Revision ID: 0001
"""

from alembic import op

from agentorch.db.models import Base

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # Built from the live models: later migrations must therefore be idempotent (IF NOT EXISTS).
    # Freeze this into explicit DDL before the first real deployment.
    Base.metadata.create_all(op.get_bind())
    # Audit rows can only be inserted. The trigger also stops the table owner.
    op.execute(
        """
        CREATE FUNCTION audit_log_block() RETURNS trigger AS $$
        BEGIN RAISE EXCEPTION 'audit_log is append-only'; END $$ LANGUAGE plpgsql;
        CREATE TRIGGER audit_log_no_change BEFORE UPDATE OR DELETE ON audit_log
          FOR EACH ROW EXECUTE FUNCTION audit_log_block();
        CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON audit_log
          FOR EACH STATEMENT EXECUTE FUNCTION audit_log_block();
        """
    )
    op.execute(
        """
        INSERT INTO policies (role, tools, max_amount_cents, spend_cap_cents, auto_approve_cents)
        VALUES
          ('operator', ARRAY['read_invoice','lookup_vendor','get_balance','pay_vendor',
                             'issue_refund','send_email','read_inbox'], 500000, 1000000, 100000),
          ('admin', ARRAY['read_invoice','lookup_vendor','get_balance','pay_vendor',
                          'issue_refund','send_email','read_inbox'], 5000000, 10000000, 500000)
        """
    )


def downgrade() -> None:
    Base.metadata.drop_all(op.get_bind())
    op.execute("DROP FUNCTION IF EXISTS audit_log_block CASCADE")
