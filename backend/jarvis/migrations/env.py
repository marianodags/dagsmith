from alembic import context

from jarvis import assistant, hardware, knowledge  # noqa: F401 (their tables)
from jarvis.db import Base, engine

connection = context.config.attributes.get("connection")


def run(conn):
    context.configure(connection=conn, target_metadata=Base.metadata, render_as_batch=True, include_name=knowledge.include_name)
    with context.begin_transaction():
        context.run_migrations()


if connection is not None:
    run(connection)
else:
    with engine.connect() as conn:
        run(conn)
