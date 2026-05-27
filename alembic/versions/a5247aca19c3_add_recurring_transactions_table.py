"""add recurring_transactions table

Revision ID: a5247aca19c3
Revises: 1d94fa31cefb
Create Date: 2026-05-28 00:12:56.471328

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a5247aca19c3'
down_revision: Union[str, None] = '1d94fa31cefb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'recurring_transactions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('family_id', sa.Integer(), nullable=False),
        sa.Column('created_by_user_id', sa.Integer(), nullable=False),
        sa.Column('category_id', sa.Integer(), nullable=False),
        sa.Column(
            'transaction_type',
            sa.Enum('expense', 'income', native_enum=False),
            nullable=False,
        ),
        sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('day_of_month', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, default=True),
        sa.Column('next_run_date', sa.Date(), nullable=False),
        sa.Column('last_run_date', sa.Date(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(
            ['family_id'], ['families.id'], ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['created_by_user_id'], ['users.id'], ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['category_id'], ['categories.id'], ondelete='RESTRICT'
        ),
    )
    op.create_index(
        'ix_recurring_family', 'recurring_transactions', ['family_id']
    )
    op.create_index(
        'ix_recurring_family_active',
        'recurring_transactions',
        ['family_id', 'is_active'],
    )
    op.create_index(
        'ix_recurring_next_run',
        'recurring_transactions',
        ['next_run_date', 'is_active'],
    )


def downgrade() -> None:
    op.drop_index('ix_recurring_next_run', table_name='recurring_transactions')
    op.drop_index(
        'ix_recurring_family_active', table_name='recurring_transactions'
    )
    op.drop_index('ix_recurring_family', table_name='recurring_transactions')
    op.drop_table('recurring_transactions')
