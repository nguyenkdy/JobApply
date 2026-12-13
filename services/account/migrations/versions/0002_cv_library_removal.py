"""Allow candidates to remove CVs from their library while preserving submissions."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("cvs", sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True))
    # Existing CVs may already be referenced by Application Service.
    op.add_column("cvs", sa.Column("snapshot_issued", sa.Boolean(), nullable=True))


def downgrade():
    op.drop_column("cvs", "snapshot_issued")
    op.drop_column("cvs", "removed_at")
