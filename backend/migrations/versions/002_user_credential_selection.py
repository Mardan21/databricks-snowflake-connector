"""Add user credential selection (databricks_credential_id, snowflake_credential_id)

Revision ID: 002
Revises: 001
Create Date: 2026-02-02

Stores which Databricks and Snowflake credentials the user has selected
for the dashboard/sync (Option B: current selection).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '002'
down_revision: Union[str, None] = '001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('databricks_credential_id', sa.Integer(), nullable=True))
    op.add_column('users', sa.Column('snowflake_credential_id', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'snowflake_credential_id')
    op.drop_column('users', 'databricks_credential_id')
