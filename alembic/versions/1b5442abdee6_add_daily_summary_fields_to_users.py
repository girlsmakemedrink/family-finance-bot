"""add daily summary fields to users

Revision ID: 1b5442abdee6
Revises: 14e15678b1d1
Create Date: 2026-05-26 15:24:51.921534

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1b5442abdee6'
down_revision: Union[str, None] = '14e15678b1d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('daily_summary_enabled', sa.Boolean(), server_default='1'))
    op.add_column('users', sa.Column('daily_summary_time', sa.Integer(), server_default='21'))


def downgrade() -> None:
    op.drop_column('users', 'daily_summary_time')
    op.drop_column('users', 'daily_summary_enabled')
