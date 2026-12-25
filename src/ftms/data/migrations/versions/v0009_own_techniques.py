"""An analysis covers points of any technique, so its techniques come from its points."""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE ftha DROP COLUMN technique_code")
