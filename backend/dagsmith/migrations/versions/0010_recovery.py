"""what Dagsmith knows about each AI model, why a task failed, and your reviews of components"""
import sqlalchemy as sa
from alembic import op

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('ai_providers', sa.Column('auto_pick', sa.Boolean(), nullable=True))
    op.add_column('engineering_tasks', sa.Column('failure', sa.JSON(), nullable=True))
    op.create_table(
        'ai_models',
        sa.Column('provider_id', sa.String(length=32), nullable=False),
        sa.Column('model', sa.String(length=160), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('context', sa.Integer(), nullable=True),
        sa.Column('abilities', sa.JSON(), nullable=False),
        sa.Column('listed', sa.Boolean(), nullable=False),
        sa.Column('checked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_ok', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_fail', sa.DateTime(timezone=True), nullable=True),
        sa.Column('fail_kind', sa.String(length=20), nullable=False),
        sa.Column('error', sa.Text(), nullable=False),
        sa.Column('fails', sa.Integer(), nullable=False),
        sa.Column('rest_until', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['provider_id'], ['ai_providers.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('provider_id', 'model'))
    op.create_table(
        'component_reviews',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('component_id', sa.String(length=80), nullable=False),
        sa.Column('record_sha256', sa.String(length=64), nullable=False),
        sa.Column('approved', sa.Boolean(), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_component_reviews_component_id', 'component_reviews', ['component_id'])


def downgrade() -> None:
    op.drop_table('component_reviews')
    op.drop_table('ai_models')
    op.drop_column('engineering_tasks', 'failure')
    op.drop_column('ai_providers', 'auto_pick')
