"""add app_albums table and migration_folders album fk

Revision ID: 6d67c1015da9
Revises: 2377e705d3b2
Create Date: 2026-07-19 09:27:37.019370

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.infrastructure.database.types import UTCDateTime

# revision identifiers, used by Alembic.
revision: str = "6d67c1015da9"
down_revision: str | None = "2377e705d3b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "app_albums",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("google_photos_album_id", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("source_drive_folder_id", sa.String(length=255), nullable=True),
        sa.Column("source_drive_folder_name", sa.String(length=1024), nullable=True),
        sa.Column("media_item_count", sa.Integer(), nullable=False),
        sa.Column("cover_photo_url", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("last_synced_at", UTCDateTime(), nullable=True),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "google_photos_album_id", name="uq_app_albums_user_google_photos_album"
        ),
    )
    op.create_index(op.f("ix_app_albums_title"), "app_albums", ["title"], unique=False)
    op.create_index(op.f("ix_app_albums_user_id"), "app_albums", ["user_id"], unique=False)
    # SQLite cannot ALTER TABLE ADD CONSTRAINT directly; batch mode recreates
    # the table under the hood to add the FK (05-modelo-dados.md SS32,
    # same approach as the `workers.current_job_id` FK added in Phase 3).
    with op.batch_alter_table("migration_folders", schema=None) as batch_op:
        batch_op.create_foreign_key(
            "fk_migration_folders_target_album_id_app_albums",
            "app_albums",
            ["target_album_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("migration_folders", schema=None) as batch_op:
        batch_op.drop_constraint(
            "fk_migration_folders_target_album_id_app_albums", type_="foreignkey"
        )
    op.drop_index(op.f("ix_app_albums_user_id"), table_name="app_albums")
    op.drop_index(op.f("ix_app_albums_title"), table_name="app_albums")
    op.drop_table("app_albums")
