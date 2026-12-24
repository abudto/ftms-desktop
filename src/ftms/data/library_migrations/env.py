"""Alembic entry point. session.py supplies the open connection."""

from alembic import context

from ftms.data.library_models import LibraryBase

context.configure(
    connection=context.config.attributes["connection"],
    target_metadata=LibraryBase.metadata,
    render_as_batch=True,  # SQLite cannot alter most columns in place
)
with context.begin_transaction():
    context.run_migrations()
