"""add_crm_advanced_features

Revision ID: b4f8a1c92d3e
Revises: 090e7dd163ad
Create Date: 2026-11-25 21:15:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b4f8a1c92d3e"
down_revision: str | None = "090e7dd163ad"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Add fields to users
    op.add_column("users", sa.Column("telegram_chat_id", sa.String(length=64), nullable=True))

    # 2. Add fields to leads
    op.add_column("leads", sa.Column("tags", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("leads", sa.Column("reject_reason", sa.String(length=255), nullable=True))

    # 3. Add fields to deals
    op.add_column("deals", sa.Column("tags", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("deals", sa.Column("reject_reason", sa.String(length=255), nullable=True))

    # 4. Create comments table
    op.create_table(
        "comments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("entity_type", sa.String(length=20), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_comments_id"), "comments", ["id"], unique=False)
    op.create_index(op.f("ix_comments_user_id"), "comments", ["user_id"], unique=False)
    op.create_index(op.f("ix_comments_entity_type"), "comments", ["entity_type"], unique=False)
    op.create_index(op.f("ix_comments_entity_id"), "comments", ["entity_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_comments_entity_id"), table_name="comments")
    op.drop_index(op.f("ix_comments_entity_type"), table_name="comments")
    op.drop_index(op.f("ix_comments_user_id"), table_name="comments")
    op.drop_index(op.f("ix_comments_id"), table_name="comments")
    op.drop_table("comments")

    op.drop_column("deals", "reject_reason")
    op.drop_column("deals", "tags")

    op.drop_column("leads", "reject_reason")
    op.drop_column("leads", "tags")

    op.drop_column("users", "telegram_chat_id")
