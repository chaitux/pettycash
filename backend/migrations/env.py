from alembic import context
from sqlalchemy import create_engine

from agentorch.db.models import Base
from agentorch.settings import get_settings

engine = create_engine(get_settings().database_url)
with engine.connect() as conn:
    context.configure(connection=conn, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
