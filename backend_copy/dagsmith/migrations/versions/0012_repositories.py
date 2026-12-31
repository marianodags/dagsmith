"""repositories, change proposals, test runs, evidence and local releases"""
import sqlalchemy as sa
from alembic import op

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def _id():
    return sa.Column('id', sa.String(length=32), primary_key=True, nullable=False)


def _ref(name, table, nullable=False, **more):
    return sa.Column(name, sa.String(length=32), sa.ForeignKey(f'{table}.id'), nullable=nullable, **more)


def _text(name, length=None, nullable=False):
    return sa.Column(name, sa.String(length=length) if length else sa.Text(), nullable=nullable)


def _time(name, nullable=False):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _json(name):
    return sa.Column(name, sa.JSON(), nullable=False)


def upgrade() -> None:
    op.create_table(
        'repositories', _id(), _ref('project_id', 'projects'), _text('name', 200), _text('path'), _text('created_by', 80), _time('created_at'),
        sa.UniqueConstraint('project_id', 'path', name='uq_repositories_path'),
    )
    op.create_table(
        'change_proposals', _id(), _ref('project_id', 'projects'), _ref('repository_id', 'repositories'), _text('title', 200), _text('author', 200),
        _json('requirements'), _json('files'), _text('base_sha', 40), _text('commit_sha', 40), _text('branch', 80), _text('diff'), _text('status', 16),
        _time('created_at'), _text('decided_by', 80, True), _time('decided_at', True), _text('decision_reason'), _text('decided_on_run', 32, True),
        sa.Column('accepted_untested', sa.Boolean(), nullable=False), _time('applied_at', True), _time('withdrawn_at', True),
        sa.CheckConstraint("status IN ('proposed', 'approved', 'rejected', 'applied', 'withdrawn')", name='ck_change_proposals_status'),
        sa.UniqueConstraint('repository_id', 'branch', name='uq_change_proposals_branch'),
    )
    op.create_index('ix_change_proposals_project', 'change_proposals', ['project_id'])
    op.create_table(
        'test_runs', _id(), _ref('project_id', 'projects'), _ref('repository_id', 'repositories'), _ref('change_id', 'change_proposals', True),
        _text('commit_sha', 40), _text('tree_sha256', 64), _json('command'), _text('image', 200), _json('limits'), _time('started_at'),
        sa.Column('seconds', sa.Double(), nullable=False), sa.Column('exit_code', sa.Integer(), nullable=True), sa.Column('timed_out', sa.Boolean(), nullable=False),
        _text('state', 16), _text('detail'), _text('output'), _json('tests'),
        sa.CheckConstraint("state IN ('not_executed', 'passed', 'failed', 'skipped', 'blocked', 'inconclusive')", name='ck_test_runs_state'),
    )
    op.create_index('ix_test_runs_project', 'test_runs', ['project_id'])
    op.create_index('ix_test_runs_commit', 'test_runs', ['repository_id', 'commit_sha'])
    op.create_table('trace_link_tests', _ref('link_id', 'trace_links', primary_key=True), _text('test_name'))
    op.create_table(
        'inspections', _id(), _ref('project_id', 'projects'), _ref('requirement_id', 'requirements'), sa.Column('requirement_version', sa.Integer(), nullable=False),
        _text('commit_sha', 40), _text('inspector', 80), sa.Column('passed', sa.Boolean(), nullable=False), _text('note'), _time('created_at'),
    )
    op.create_index('ix_inspections_requirement', 'inspections', ['requirement_id'])
    op.create_table(
        'risk_decisions', _id(), _ref('risk_id', 'risks'), _text('status', 16), _text('impact', 16), _text('reason'), _text('decided_by', 80), _time('created_at'),
    )
    op.create_index('ix_risk_decisions_risk', 'risk_decisions', ['risk_id'])
    op.create_table(
        'releases', _id(), _ref('project_id', 'projects'), _ref('change_id', 'change_proposals'), _ref('test_run_id', 'test_runs'), _text('commit_sha', 40),
        _text('version', 80), _text('channel', 16), _text('notes'), _json('files'), _json('manifest'), _text('created_by', 80), _time('created_at'),
        sa.CheckConstraint("channel IN ('dev', 'alpha', 'beta', 'rc', 'stable')", name='ck_releases_channel'),
        sa.UniqueConstraint('project_id', 'version', name='uq_releases_version'),
    )


def downgrade() -> None:
    for table in ('releases', 'risk_decisions', 'inspections', 'trace_link_tests', 'test_runs', 'change_proposals', 'repositories'):
        op.drop_table(table)
