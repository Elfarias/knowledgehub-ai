"""add departments to query_logs

Registra a quais departamentos a busca foi restrita (Fase 2.6). Nulo = a
consulta usou a base inteira.

Revision ID: c3e8f1a2d4b6
Revises: b7d41c2e9a10
Create Date: 2026-12-05 10:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c3e8f1a2d4b6"
down_revision: Union[str, Sequence[str], None] = "b7d41c2e9a10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("query_logs", sa.Column("departments", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("query_logs", "departments")
