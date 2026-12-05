import logging
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.chat.models import QueryLogModel

logger = logging.getLogger(__name__)


async def create_query_log(
    db: AsyncSession,
    user_query: str,
    llm_response: str,
    sources: Optional[list] = None,
    answer_found: Optional[bool] = None,
    departments: Optional[list] = None,
) -> None:
    """
    Registra a consulta RAG no banco de forma segura.
    Se ocorrer um erro, registra-o no log do servidor, mas não interrompe a resposta ao usuário.
    """
    try:
        db.add(QueryLogModel(query=user_query, answer=llm_response, sources=sources,
                             answer_found=answer_found, departments=departments))
        await db.commit()
    except Exception as e:
        # rollback para não deixar a sessão num estado inválido
        await db.rollback()
        logger.error("Falha ao gravar o log de auditoria da query RAG: %s", e)
