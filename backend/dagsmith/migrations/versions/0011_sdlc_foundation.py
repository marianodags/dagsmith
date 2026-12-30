"""software lifecycle foundation: project kind, stages, requirements, decisions and trace links"""
import sqlalchemy as sa
from alembic import op

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None

STAGES = "'INCEPTION', 'PLANNING', 'DEVELOPMENT', 'QA', 'BUILD_RELEASE', 'CICD', 'DEPLOYMENT', 'OPERATIONS', 'MAINTENANCE', 'FEEDBACK'"
SOFTWARE_TYPES = "'web_app', 'mobile_app', 'desktop_app', 'backend', 'rest_api', 'graphql_api', 'saas', 'enterprise', 'developer_tools', 'ai_apps', 'automation', 'full_stack', 'open_source'"


def upgrade() -> None:
    with op.batch_alter_table('projects', schema=None) as batch_op:
        batch_op.add_column(sa.Column('lifecycle_type', sa.String(length=16), nullable=False, server_default='engineering'))
        batch_op.add_column(sa.Column('project_type', sa.String(length=32), nullable=True))
        batch_op.create_check_constraint('ck_projects_lifecycle_type', "lifecycle_type IN ('engineering', 'software', 'hybrid')")
        batch_op.create_check_constraint('ck_projects_project_type', f"project_type IS NULL OR project_type IN ({SOFTWARE_TYPES})")

    with op.batch_alter_table('task_dependencies', schema=None) as batch_op:
        batch_op.add_column(sa.Column('kind', sa.String(length=16), nullable=False, server_default='technical'))
        batch_op.create_check_constraint('ck_task_dependencies_kind', "kind IN ('technical', 'interface', 'verification', 'release')")

    op.create_table(
        'stage_visits',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('project_id', sa.String(length=32), nullable=False),
        sa.Column('stage_code', sa.String(length=20), nullable=False),
        sa.Column('workstream', sa.String(length=16), nullable=False),
        sa.Column('visit_no', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('entered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('exited_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('entered_via_transition_id', sa.String(length=32), nullable=True),
        sa.CheckConstraint(f"stage_code IN ({STAGES})", name='ck_stage_visits_stage_code'),
        sa.CheckConstraint("workstream IN ('software', 'engineering', 'shared')", name='ck_stage_visits_workstream'),
        sa.CheckConstraint("status IN ('planned', 'active', 'gate_pending', 'passed', 'returned', 'blocked', 'cancelled')", name='ck_stage_visits_status'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'stage_code', 'workstream', 'visit_no', name='uq_stage_visits_no'),
    )
    op.create_index('ix_stage_visits_project_stage', 'stage_visits', ['project_id', 'stage_code'], unique=False)
    op.create_index('ix_stage_visits_project_workstream', 'stage_visits', ['project_id', 'workstream'], unique=False)

    op.create_table(
        'stage_transitions',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('project_id', sa.String(length=32), nullable=False),
        sa.Column('from_visit_id', sa.String(length=32), nullable=True),
        sa.Column('to_visit_id', sa.String(length=32), nullable=True),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('trigger_type', sa.String(length=16), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('created_by', sa.String(length=80), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('forward', 'return', 'rollback', 'reopen')", name='ck_stage_transitions_kind'),
        sa.CheckConstraint("trigger_type IN ('gate', 'qa_failure', 'incident', 'feedback', 'security', 'human', 'ops')", name='ck_stage_transitions_trigger_type'),
        sa.ForeignKeyConstraint(['from_visit_id'], ['stage_visits.id'], ),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
        sa.ForeignKeyConstraint(['to_visit_id'], ['stage_visits.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_stage_transitions_project', 'stage_transitions', ['project_id'], unique=False)

    op.create_table(
        'stage_gate_results',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('visit_id', sa.String(length=32), nullable=False),
        sa.Column('gate_code', sa.String(length=60), nullable=False),
        sa.Column('outcome', sa.String(length=16), nullable=False),
        sa.Column('criteria', sa.JSON(), nullable=False),
        sa.Column('inputs', sa.JSON(), nullable=False),
        sa.Column('evaluator_version', sa.String(length=40), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('created_by', sa.String(length=80), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("outcome IN ('passed', 'failed', 'blocked', 'inconclusive', 'pending')", name='ck_stage_gate_results_outcome'),
        sa.ForeignKeyConstraint(['visit_id'], ['stage_visits.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_stage_gate_results_visit', 'stage_gate_results', ['visit_id'], unique=False)

    op.create_table(
        'product_briefs',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('project_id', sa.String(length=32), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('problem', sa.Text(), nullable=False),
        sa.Column('target_users', sa.Text(), nullable=False),
        sa.Column('outcomes', sa.JSON(), nullable=False),
        sa.Column('scope', sa.Text(), nullable=False),
        sa.Column('non_goals', sa.Text(), nullable=False),
        sa.Column('assumptions', sa.JSON(), nullable=False),
        sa.Column('open_questions', sa.JSON(), nullable=False),
        sa.Column('success_measures', sa.JSON(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('created_by', sa.String(length=80), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('proposed', 'approved')", name='ck_product_briefs_status'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'version', name='uq_product_briefs_version'),
    )

    op.create_table(
        'requirements',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('project_id', sa.String(length=32), nullable=False),
        sa.Column('key', sa.String(length=24), nullable=False),
        sa.Column('current_version', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('proposed', 'approved', 'retired')", name='ck_requirements_status'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'key', name='uq_requirements_key'),
    )

    op.create_table(
        'requirement_versions',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('requirement_id', sa.String(length=32), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('priority', sa.String(length=12), nullable=False),
        sa.Column('verification_method', sa.String(length=20), nullable=False),
        sa.Column('source', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('created_by', sa.String(length=80), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('functional', 'non_functional', 'constraint')", name='ck_requirement_versions_kind'),
        sa.CheckConstraint("priority IN ('must', 'should', 'could')", name='ck_requirement_versions_priority'),
        sa.CheckConstraint("verification_method IN ('test', 'inspection', 'analysis', 'demonstration')", name='ck_requirement_versions_method'),
        sa.CheckConstraint("status IN ('proposed', 'approved', 'superseded')", name='ck_requirement_versions_status'),
        sa.ForeignKeyConstraint(['requirement_id'], ['requirements.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('requirement_id', 'version', name='uq_requirement_versions_no'),
    )

    op.create_table(
        'acceptance_criteria',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('requirement_version_id', sa.String(length=32), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('verification_method', sa.String(length=20), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('created_by', sa.String(length=80), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('proposed', 'approved')", name='ck_acceptance_criteria_status'),
        sa.CheckConstraint("verification_method IN ('test', 'inspection', 'analysis', 'demonstration')", name='ck_acceptance_criteria_method'),
        sa.ForeignKeyConstraint(['requirement_version_id'], ['requirement_versions.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_acceptance_criteria_version', 'acceptance_criteria', ['requirement_version_id'], unique=False)

    op.create_table(
        'user_stories',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('project_id', sa.String(length=32), nullable=False),
        sa.Column('key', sa.String(length=24), nullable=False),
        sa.Column('current_version', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('proposed', 'approved')", name='ck_user_stories_status'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'key', name='uq_user_stories_key'),
    )

    op.create_table(
        'user_story_versions',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('story_id', sa.String(length=32), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('persona', sa.String(length=120), nullable=False),
        sa.Column('action', sa.Text(), nullable=False),
        sa.Column('benefit', sa.Text(), nullable=False),
        sa.Column('priority', sa.String(length=12), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('created_by', sa.String(length=80), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("priority IN ('must', 'should', 'could')", name='ck_user_story_versions_priority'),
        sa.CheckConstraint("status IN ('proposed', 'approved')", name='ck_user_story_versions_status'),
        sa.ForeignKeyConstraint(['story_id'], ['user_stories.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('story_id', 'version', name='uq_user_story_versions_no'),
    )

    op.create_table(
        'risks',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('project_id', sa.String(length=32), nullable=False),
        sa.Column('key', sa.String(length=24), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('likelihood', sa.String(length=10), nullable=False),
        sa.Column('impact', sa.String(length=10), nullable=False),
        sa.Column('mitigation', sa.Text(), nullable=False),
        sa.Column('owner_role', sa.String(length=80), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("likelihood IN ('low', 'medium', 'high')", name='ck_risks_likelihood'),
        sa.CheckConstraint("impact IN ('low', 'medium', 'high')", name='ck_risks_impact'),
        sa.CheckConstraint("status IN ('open', 'mitigated', 'accepted', 'closed')", name='ck_risks_status'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'key', name='uq_risks_key'),
    )

    op.create_table(
        'architecture_decisions',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('project_id', sa.String(length=32), nullable=False),
        sa.Column('key', sa.String(length=24), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('context', sa.Text(), nullable=False),
        sa.Column('decision', sa.Text(), nullable=False),
        sa.Column('consequences', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('decided_by', sa.String(length=80), nullable=True),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_by', sa.String(length=80), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('proposed', 'accepted', 'rejected', 'superseded')", name='ck_architecture_decisions_status'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'key', 'version', name='uq_architecture_decisions_version'),
    )

    op.create_table(
        'milestones',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('project_id', sa.String(length=32), nullable=False),
        sa.Column('stage_code', sa.String(length=20), nullable=True),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('planned', 'active', 'done', 'blocked')", name='ck_milestones_status'),
        sa.CheckConstraint(f"stage_code IS NULL OR stage_code IN ({STAGES})", name='ck_milestones_stage_code'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_milestones_project', 'milestones', ['project_id'], unique=False)

    op.create_table(
        'trace_links',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('project_id', sa.String(length=32), nullable=False),
        sa.Column('from_type', sa.String(length=32), nullable=False),
        sa.Column('from_id', sa.String(length=48), nullable=False),
        sa.Column('from_version', sa.Integer(), nullable=True),
        sa.Column('to_type', sa.String(length=32), nullable=False),
        sa.Column('to_id', sa.String(length=48), nullable=False),
        sa.Column('to_version', sa.Integer(), nullable=True),
        sa.Column('link_type', sa.String(length=24), nullable=False),
        sa.Column('creator', sa.String(length=80), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('evidence_artifact_id', sa.String(length=32), nullable=True),
        sa.Column('retired_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('retired_reason', sa.Text(), nullable=False),
        sa.CheckConstraint("link_type IN ('derives_from', 'satisfies', 'verifies', 'implements', 'includes', 'deploys', 'observes', 'resolves', 'duplicates', 'affects', 'supersedes')", name='ck_trace_links_link_type'),
        sa.ForeignKeyConstraint(['evidence_artifact_id'], ['artifacts.id'], ),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_trace_links_project', 'trace_links', ['project_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_trace_links_project', table_name='trace_links')
    op.drop_table('trace_links')
    op.drop_index('ix_milestones_project', table_name='milestones')
    op.drop_table('milestones')
    op.drop_table('architecture_decisions')
    op.drop_table('risks')
    op.drop_table('user_story_versions')
    op.drop_table('user_stories')
    op.drop_index('ix_acceptance_criteria_version', table_name='acceptance_criteria')
    op.drop_table('acceptance_criteria')
    op.drop_table('requirement_versions')
    op.drop_table('requirements')
    op.drop_table('product_briefs')
    op.drop_index('ix_stage_gate_results_visit', table_name='stage_gate_results')
    op.drop_table('stage_gate_results')
    op.drop_index('ix_stage_transitions_project', table_name='stage_transitions')
    op.drop_table('stage_transitions')
    op.drop_index('ix_stage_visits_project_workstream', table_name='stage_visits')
    op.drop_index('ix_stage_visits_project_stage', table_name='stage_visits')
    op.drop_table('stage_visits')

    with op.batch_alter_table('task_dependencies', schema=None) as batch_op:
        batch_op.drop_constraint('ck_task_dependencies_kind', type_='check')
        batch_op.drop_column('kind')

    with op.batch_alter_table('projects', schema=None) as batch_op:
        batch_op.drop_constraint('ck_projects_project_type', type_='check')
        batch_op.drop_constraint('ck_projects_lifecycle_type', type_='check')
        batch_op.drop_column('project_type')
        batch_op.drop_column('lifecycle_type')
