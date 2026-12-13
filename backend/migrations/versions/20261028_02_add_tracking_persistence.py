"""Add durable tracking sessions, runs, and frame observations."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261028_02"
down_revision: str | None = "20261002_01"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "medvision_tracking_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("study_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["medvision_studies.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_medvision_tracking_sessions_study_created",
        "medvision_tracking_sessions",
        ["study_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "medvision_tracking_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("session_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tracker_name", sa.String(length=32), nullable=False),
        sa.Column("start_frame", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["medvision_tracking_sessions.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_medvision_tracking_runs_session_created",
        "medvision_tracking_runs",
        ["session_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "medvision_frame_observations",
        sa.Column("run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("frame_number", sa.Integer(), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("width", sa.Float(), nullable=False),
        sa.Column("height", sa.Float(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["medvision_tracking_runs.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", "frame_number"),
    )
    op.create_index(
        "ix_medvision_frame_observations_run_frame",
        "medvision_frame_observations",
        ["run_id", "frame_number"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_medvision_frame_observations_run_frame",
        table_name="medvision_frame_observations",
    )
    op.drop_table("medvision_frame_observations")
    op.drop_index(
        "ix_medvision_tracking_runs_session_created",
        table_name="medvision_tracking_runs",
    )
    op.drop_table("medvision_tracking_runs")
    op.drop_index(
        "ix_medvision_tracking_sessions_study_created",
        table_name="medvision_tracking_sessions",
    )
    op.drop_table("medvision_tracking_sessions")
