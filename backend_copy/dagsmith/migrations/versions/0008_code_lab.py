"""program text and its runs in the sandbox"""
import sqlalchemy as sa
from alembic import op

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'code_programs',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('project_id', sa.String(length=32), nullable=True),
        sa.Column('parent_id', sa.String(length=32), nullable=True),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('request', sa.Text(), nullable=False),
        sa.Column('author', sa.String(length=200), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('files', sa.JSON(), nullable=False),
        sa.Column('sha256', sa.String(length=64), nullable=False),
        sa.Column('notes', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.ForeignKeyConstraint(['parent_id'], ['code_programs.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_code_programs_project_id', 'code_programs', ['project_id'])
    op.create_index('ix_code_programs_created_at', 'code_programs', ['created_at'])
    op.create_table(
        'sandbox_runs',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('program_id', sa.String(length=32), nullable=False),
        sa.Column('project_id', sa.String(length=32), nullable=True),
        sa.Column('author', sa.String(length=200), nullable=False),
        sa.Column('what', sa.String(length=16), nullable=False),
        sa.Column('files', sa.JSON(), nullable=False),
        sa.Column('image', sa.String(length=200), nullable=False),
        sa.Column('limits', sa.JSON(), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('seconds', sa.Double(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('exit_code', sa.Integer(), nullable=True),
        sa.Column('detail', sa.Text(), nullable=False),
        sa.Column('output', sa.Text(), nullable=False),
        sa.CheckConstraint("status IN ('ran', 'failed', 'timed_out', 'out_of_memory', 'refused')", name='ck_sandbox_runs_status'),
        sa.ForeignKeyConstraint(['program_id'], ['code_programs.id']),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.PrimaryKeyConstraint('id'))
    for name in ('program_id', 'project_id', 'started_at'):
        op.create_index(f'ix_sandbox_runs_{name}', 'sandbox_runs', [name])


def downgrade() -> None:
    op.drop_table('sandbox_runs')
    op.drop_table('code_programs')
