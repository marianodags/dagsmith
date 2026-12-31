"""runs of the Microfactory's digital twin"""
import sqlalchemy as sa
from alembic import op

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'microfactory_runs',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('project_id', sa.String(length=32), nullable=True),
        sa.Column('kind', sa.String(length=8), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('scenario', sa.String(length=10), nullable=True),
        sa.Column('at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('took', sa.Double(), nullable=False),
        sa.Column('summary', sa.JSON(), nullable=False),
        sa.Column('result', sa.JSON(), nullable=False),
        sa.CheckConstraint("kind IN ('run', 'check')", name='ck_microfactory_runs_kind'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.PrimaryKeyConstraint('id'))
    for name in ('project_id', 'at'):
        op.create_index(f'ix_microfactory_runs_{name}', 'microfactory_runs', [name])


def downgrade() -> None:
    op.drop_table('microfactory_runs')
