"""circuit simulations"""
import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('electronics_runs',
    sa.Column('id', sa.String(length=32), nullable=False),
    sa.Column('project_id', sa.String(length=32), nullable=True),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('example', sa.String(length=40), nullable=True),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('simulator', sa.String(length=40), nullable=False),
    sa.Column('version', sa.String(length=80), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('detail', sa.Text(), nullable=False),
    sa.Column('analysis', sa.JSON(), nullable=False),
    sa.Column('netlist', sa.Text(), nullable=False),
    sa.Column('netlist_sha256', sa.String(length=64), nullable=False),
    sa.Column('measurements', sa.JSON(), nullable=False),
    sa.Column('waveforms', sa.JSON(none_as_null=True), nullable=True),
    sa.Column('family', sa.JSON(none_as_null=True), nullable=True),
    sa.Column('warnings', sa.JSON(), nullable=False),
    sa.Column('assumptions', sa.JSON(), nullable=False),
    sa.Column('log', sa.Text(), nullable=False),
    sa.Column('seconds', sa.Double(), nullable=False),
    sa.CheckConstraint("status IN ('ran', 'failed', 'refused', 'timed_out')", name='ck_electronics_runs_status'),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('electronics_runs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_electronics_runs_at'), ['at'], unique=False)
        batch_op.create_index(batch_op.f('ix_electronics_runs_project_id'), ['project_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('electronics_runs', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_electronics_runs_project_id'))
        batch_op.drop_index(batch_op.f('ix_electronics_runs_at'))

    op.drop_table('electronics_runs')
