"""add rate_limit_counters

Fixed-window request counters for the per-client cost controls on code
submission (per IP) and chat messages (per user). See app/core/rate_limit.py.

Revision ID: 5c2e9a7d41b3
Revises: dcf235f97791
Create Date: 2026-12-11 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5c2e9a7d41b3'
down_revision: Union[str, None] = 'dcf235f97791'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'rate_limit_counters',
        sa.Column('bucket', sa.String(length=32), nullable=False),
        sa.Column('subject', sa.String(length=255), nullable=False),
        sa.Column('window_start', sa.DateTime(), nullable=False),
        sa.Column('hits', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('bucket', 'subject', 'window_start'),
    )


def downgrade() -> None:
    op.drop_table('rate_limit_counters')
