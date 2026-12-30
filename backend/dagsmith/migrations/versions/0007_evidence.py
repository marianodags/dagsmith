"""measured values, and what a result was made from"""
import sqlalchemy as sa
from alembic import op

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('artifacts', sa.Column('made_with', sa.JSON(none_as_null=True), nullable=True))
    op.add_column('bench_results', sa.Column('value', sa.Double(), nullable=True))
    op.add_column('bench_results', sa.Column('unit', sa.String(length=12), server_default='', nullable=False))


def downgrade() -> None:
    op.drop_column('bench_results', 'unit')
    op.drop_column('bench_results', 'value')
    op.drop_column('artifacts', 'made_with')
