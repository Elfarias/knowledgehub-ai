"""add answer_found to query_logs

Registra se a resposta foi encontrada nos documentos (Fase 2.4). As consultas
com answer_found = false mostram as lacunas da base documental.

Revision ID: b7d41c2e9a10
Revises: 9de9105b0f79
Create Date: 2026-12-04 23:30:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b7d41c2e9a10"
down_revision: Union[str, Sequence[str], None] = "9de9105b0f79"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # nulo nos registros antigos: não sabemos se aquelas consultas tiveram resposta
    op.add_column("query_logs", sa.Column("answer_found", sa.Boolean(), nullable=True))
    op.create_index("ix_query_logs_answer_found", "query_logs", ["answer_found"])


def downgrade() -> None:
    op.drop_index("ix_query_logs_answer_found", table_name="query_logs")
    op.drop_column("query_logs", "answer_found")
