"""academic papers, chapters and references"""
import sqlalchemy as sa
from alembic import op

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'academic_papers',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('project_id', sa.String(length=32), nullable=True),
        sa.Column('title', sa.String(length=300), nullable=False),
        sa.Column('paper_type', sa.String(length=24), nullable=False),
        sa.Column('author', sa.String(length=200), nullable=False),
        sa.Column('institution', sa.String(length=200), nullable=False),
        sa.Column('department', sa.String(length=200), nullable=False),
        sa.Column('degree', sa.String(length=160), nullable=False),
        sa.Column('advisor', sa.String(length=200), nullable=False),
        sa.Column('citation_style', sa.String(length=20), nullable=False),
        sa.Column('abstract', sa.Text(), nullable=False),
        sa.Column('keywords', sa.JSON(), nullable=False),
        sa.Column('research_question', sa.Text(), nullable=False),
        sa.Column('methodology', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("paper_type IN ('capstone', 'thesis', 'research_paper')", name='ck_academic_papers_type'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_academic_papers_project_id', 'academic_papers', ['project_id'], unique=False)

    op.create_table(
        'academic_chapters',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('paper_id', sa.String(length=32), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=300), nullable=False),
        sa.Column('purpose', sa.Text(), nullable=False),
        sa.Column('sections', sa.JSON(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('model', sa.String(length=200), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['paper_id'], ['academic_papers.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('paper_id', 'position', name='uq_academic_chapters_position'),
    )
    op.create_index('ix_academic_chapters_paper_id', 'academic_chapters', ['paper_id'], unique=False)

    op.create_table(
        'academic_references',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('paper_id', sa.String(length=32), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=400), nullable=False),
        sa.Column('authors', sa.String(length=400), nullable=False),
        sa.Column('year', sa.String(length=20), nullable=False),
        sa.Column('source', sa.String(length=400), nullable=False),
        sa.Column('url', sa.String(length=600), nullable=False),
        sa.Column('kind', sa.String(length=24), nullable=False),
        sa.Column('document_id', sa.String(length=32), nullable=True),
        sa.Column('artifact_id', sa.String(length=32), nullable=True),
        sa.Column('page', sa.Integer(), nullable=True),
        sa.Column('quote', sa.Text(), nullable=False),
        sa.Column('note', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['artifact_id'], ['artifacts.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['document_id'], ['knowledge_documents.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['paper_id'], ['academic_papers.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('paper_id', 'number', name='uq_academic_references_number'),
    )
    op.create_index('ix_academic_references_paper_id', 'academic_references', ['paper_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_academic_references_paper_id', table_name='academic_references')
    op.drop_table('academic_references')
    op.drop_index('ix_academic_chapters_paper_id', table_name='academic_chapters')
    op.drop_table('academic_chapters')
    op.drop_index('ix_academic_papers_project_id', table_name='academic_papers')
    op.drop_table('academic_papers')
