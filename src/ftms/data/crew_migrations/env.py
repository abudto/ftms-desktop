"""Alembic entry point. session.py supplies the open connection."""

from alembic import context

from ftms.data.crew_models import CrewBase

context.configure(
    connection=context.config.attributes["connection"],
    target_metadata=CrewBase.metadata,
    render_as_batch=True,  # SQLite cannot alter most columns in place
)
with context.begin_transaction():
    context.run_migrations()
