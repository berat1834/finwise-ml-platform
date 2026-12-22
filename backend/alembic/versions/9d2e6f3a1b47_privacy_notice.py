"""store which privacy notice a user confirmed

Revision ID: 9d2e6f3a1b47
Revises: 8c1d5e2f7a90
Create Date: 2026-12-22

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "9d2e6f3a1b47"
down_revision: Union[str, Sequence[str], None] = "8c1d5e2f7a90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("privacy_notice_version", sa.String(length=20), nullable=True)
        )
        batch_op.add_column(
            sa.Column("privacy_notice_accepted_at", sa.DateTime(), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("privacy_notice_accepted_at")
        batch_op.drop_column("privacy_notice_version")
