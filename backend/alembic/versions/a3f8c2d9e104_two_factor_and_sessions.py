"""two-step verification and login sessions

Revision ID: a3f8c2d9e104
Revises: 9d2e6f3a1b47
Create Date: 2026-12-22

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a3f8c2d9e104"
down_revision: Union[str, Sequence[str], None] = "9d2e6f3a1b47"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(sa.Column("totp_secret", sa.String(length=255)))
        batch_op.add_column(sa.Column("totp_pending_secret", sa.String(length=255)))
        batch_op.add_column(sa.Column("totp_enabled_at", sa.DateTime()))
        batch_op.add_column(sa.Column("totp_last_step", sa.Integer()))
        batch_op.add_column(sa.Column("recovery_codes", sa.JSON()))
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime()),
        sa.Column("last_seen_at", sa.DateTime()),
        sa.Column("expires_at", sa.DateTime()),
        sa.Column("ip_address", sa.String(length=45)),
        sa.Column("user_agent", sa.String(length=255)),
        sa.Column("revoked_at", sa.DateTime()),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_user_sessions_user_id", table_name="user_sessions")
    op.drop_table("user_sessions")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("recovery_codes")
        batch_op.drop_column("totp_last_step")
        batch_op.drop_column("totp_enabled_at")
        batch_op.drop_column("totp_pending_secret")
        batch_op.drop_column("totp_secret")
