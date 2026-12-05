"""
Modelos relacionais para registro de consultas e auditoria (QueryLog).
"""

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, Column, DateTime, Integer, Text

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
    # False = os documentos não traziam a resposta: lacuna da base documental (Fase 2.4).
    # Nulo nos registros anteriores à coluna.
    answer_found = Column(Boolean, nullable=True, index=True)
    # Departamentos aos quais a busca foi restrita (Fase 2.6). Nulo = toda a base.
    departments = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
