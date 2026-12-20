"""store the currency of an application

Revision ID: 8c1d5e2f7a90
Revises: 3ec2883ab7b5
Create Date: 2026-12-20

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8c1d5e2f7a90"
down_revision: Union[str, Sequence[str], None] = "3ec2883ab7b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.add_column(sa.Column("currency", sa.String(length=3), nullable=True))
        batch_op.add_column(sa.Column("currency_rate", sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.drop_column("currency_rate")
        batch_op.drop_column("currency")
