"""timezone aware columns

Revision ID: a42d16abd653
Revises: bdc7e1785407
Create Date: 2026-05-07 09:31:57.732419

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a42d16abd653'
down_revision: Union[str, None] = 'bdc7e1785407'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # alter existing timestamp columns to timestamptz (timezone aware)
    op.alter_column(
        "users",
        "created_at",
        type_=sa.DateTime(timezone=True),
        postgresql_using="created_at AT TIME ZONE 'UTC'",
    )

    op.alter_column(
        "short_urls",
        "created_at",
        type_=sa.DateTime(timezone=True),
        postgresql_using="created_at AT TIME ZONE 'UTC'",
    )

    op.alter_column(
        "short_urls",
        "expires_at",
        type_=sa.DateTime(timezone=True),
        postgresql_using="expires_at AT TIME ZONE 'UTC'",
    )

    op.alter_column(
        "click_events",
        "timestamp",
        type_=sa.DateTime(timezone=True),
        postgresql_using="timestamp AT TIME ZONE 'UTC'",
    )


def downgrade() -> None:
    # revert columns back to timestamp without time zone
    op.alter_column(
        "users",
        "created_at",
        type_=sa.DateTime(timezone=False),
        postgresql_using="created_at AT TIME ZONE 'UTC'",
    )

    op.alter_column(
        "short_urls",
        "created_at",
        type_=sa.DateTime(timezone=False),
        postgresql_using="created_at AT TIME ZONE 'UTC'",
    )

    op.alter_column(
        "short_urls",
        "expires_at",
        type_=sa.DateTime(timezone=False),
        postgresql_using="expires_at AT TIME ZONE 'UTC'",
    )

    op.alter_column(
        "click_events",
        "timestamp",
        type_=sa.DateTime(timezone=False),
        postgresql_using="timestamp AT TIME ZONE 'UTC'",
    )
