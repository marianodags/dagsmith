"""Versioned embedded studio designs."""
import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "studio_designs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "version", name="uq_studio_design_version"),
    )
    op.create_index("ix_studio_designs_project_id", "studio_designs", ["project_id"])


def downgrade():
    op.drop_index("ix_studio_designs_project_id", table_name="studio_designs")
    op.drop_table("studio_designs")
