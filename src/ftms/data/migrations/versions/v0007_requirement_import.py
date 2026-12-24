"""Requirements imported from a document, and the test points they propose."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    def text(name: str) -> sa.Column[str]:
        return sa.Column(name, sa.String(), nullable=False, server_default="")

    for name in ("procedure", "prerequisites", "source_document", "source_ref"):
        op.add_column("flight_test_requirement", text(name))
    op.add_column("flight_test_requirement", sa.Column("proposed_points", sa.JSON(), nullable=True))
    for name in ("condition_ref", "test_conditions"):
        op.add_column("test_point", text(name))
