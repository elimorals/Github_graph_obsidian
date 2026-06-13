"""Initial schema: repos, profiles, relations, ideas, reports, sync_log

Revision ID: 001_initial
Revises:
Create Date: 2026-06-13

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "repos",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("github_id", sa.Integer(), nullable=False),
        sa.Column("full_name", sa.String(), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("language", sa.String()),
        sa.Column("topics", postgresql.ARRAY(sa.String()), server_default="{}"),
        sa.Column("stars_count", sa.Integer()),
        sa.Column("forks_count", sa.Integer()),
        sa.Column("license", sa.String()),
        sa.Column("pushed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("starred_at", sa.DateTime(timezone=True)),
        sa.Column("last_synced_at", sa.DateTime(timezone=True)),
        sa.Column("sync_status", sa.String(), server_default="pending", nullable=False),
        sa.Column("metadata_extra", postgresql.JSONB(astext_type=sa.Text()), server_default="{}"),
        sa.Column("removed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.UniqueConstraint("github_id", name="uq_repos_github_id"),
        sa.UniqueConstraint("full_name", name="uq_repos_full_name"),
    )
    op.create_index("ix_repos_starred_at", "repos", ["starred_at"])
    op.create_index("ix_repos_sync_status", "repos", ["sync_status"])
    op.create_index("ix_repos_language", "repos", ["language"])

    op.create_table(
        "repo_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("repo_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("categories", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("technologies", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("capabilities", postgresql.ARRAY(sa.String())),
        sa.Column("integration_points", postgresql.ARRAY(sa.String())),
        sa.Column("use_cases", postgresql.ARRAY(sa.String())),
        sa.Column("complexity_level", sa.String()),
        sa.Column("raw_content", sa.Text()),
        sa.Column("generated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("model_used", sa.String()),
        sa.ForeignKeyConstraint(["repo_id"], ["repos.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("repo_id", name="uq_repo_profiles_repo_id"),
    )

    op.create_table(
        "repo_relations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("repo_a_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("repo_b_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("relation_type", sa.String(), nullable=False),
        sa.Column("strength", sa.Float(), nullable=False),
        sa.Column("reasoning", sa.Text()),
        sa.Column("discovered_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["repo_a_id"], ["repos.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["repo_b_id"], ["repos.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("repo_a_id", "repo_b_id", name="uq_repo_relations_pair"),
    )
    op.create_index("ix_repo_relations_repo_a_id", "repo_relations", ["repo_a_id"])
    op.create_index("ix_repo_relations_repo_b_id", "repo_relations", ["repo_b_id"])
    op.create_index("ix_repo_relations_strength", "repo_relations", ["strength"])

    op.create_table(
        "project_ideas",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("repo_ids", postgresql.ARRAY(postgresql.UUID(as_uuid=True))),
        sa.Column("category", sa.String()),
        sa.Column("feasibility_score", sa.Float()),
        sa.Column("innovation_score", sa.Float()),
        sa.Column("detailed_plan", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("user_rating", sa.Integer()),
    )

    op.create_table(
        "reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("report_type", sa.String(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("filters", postgresql.JSONB(astext_type=sa.Text())),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_reports_created_at", "reports", ["created_at"])

    op.create_table(
        "sync_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("repos_added", sa.Integer(), server_default="0", nullable=False),
        sa.Column("repos_updated", sa.Integer(), server_default="0", nullable=False),
        sa.Column("repos_removed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", sa.String(), server_default="running", nullable=False),
        sa.Column("error_message", sa.Text()),
    )
    op.create_index("ix_sync_log_started_at", "sync_log", ["started_at"])


def downgrade() -> None:
    op.drop_index("ix_sync_log_started_at", table_name="sync_log")
    op.drop_table("sync_log")
    op.drop_index("ix_reports_created_at", table_name="reports")
    op.drop_table("reports")
    op.drop_table("project_ideas")
    op.drop_index("ix_repo_relations_strength", table_name="repo_relations")
    op.drop_index("ix_repo_relations_repo_b_id", table_name="repo_relations")
    op.drop_index("ix_repo_relations_repo_a_id", table_name="repo_relations")
    op.drop_table("repo_relations")
    op.drop_table("repo_profiles")
    op.drop_index("ix_repos_language", table_name="repos")
    op.drop_index("ix_repos_sync_status", table_name="repos")
    op.drop_index("ix_repos_starred_at", table_name="repos")
    op.drop_table("repos")
