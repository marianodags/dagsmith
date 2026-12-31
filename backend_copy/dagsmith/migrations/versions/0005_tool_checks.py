"""self-tests of the engineering tools"""
import sqlalchemy as sa
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('tool_checks',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tool', sa.String(length=40), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ok', sa.Boolean(), nullable=False),
    sa.Column('version', sa.String(length=60), nullable=False),
    sa.Column('what', sa.Text(), nullable=False),
    sa.Column('detail', sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('tool_checks', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_tool_checks_tool'), ['tool'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('tool_checks', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_tool_checks_tool'))

    op.drop_table('tool_checks')
