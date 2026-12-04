"""
Modelos relacionais para registro de consultas e auditoria (QueryLog).
"""

from datetime import datetime, timezone

from sqlalchemy import JSON, Column, DateTime, Integer, Text

from app.core.database import Base


def _utcnow() -> datetime:
    # Coluna sem fuso horário: gravamos UTC "naive" (datetime.utcnow está depreciado).
    return datetime.now(timezone.utc).replace(tzinfo=None)


class QueryLogModel(Base):
    __tablename__ = "query_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    query = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    sources = Column(JSON, nullable=True)  # Lista de fontes utilizadas, em JSON
    created_at = Column(DateTime, default=_utcnow, nullable=False)
