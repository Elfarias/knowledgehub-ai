"""
Aplicação principal FastAPI do KnowledgeHub AI.

Expõe a consulta RAG com citação de fontes, health check, auditoria no PostgreSQL
e um endpoint de diagnóstico do ChromaDB (somente em desenvolvimento).
"""

import logging
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.modules.chat.service import create_query_log
from app.services.hybrid_retrieval import HybridRetriever
from app.services.llm_service import LLMService
from app.services.pdf_processor import DEPARTMENTS, UNKNOWN_DEPARTMENT
from app.services.rag_pipeline import RAGPipeline
from app.vectorstore.chroma_manager import ChromaManager

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("KnowledgeHubAPI")

EXCERPT_MAX_CHARS = 300


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Carrega ChromaDB, modelo de embeddings e cliente do LLM uma única vez, na subida da API."""
    logger.info("Inicializando ChromaDB em %s e modelo %s...", settings.chroma_dir, settings.embedding_model)
    app.state.vector_store = ChromaManager()
    app.state.llm = LLMService()

    if app.state.vector_store.count() == 0:
        logger.warning("A coleção está vazia. Rode 'python ingest.py' na pasta backend.")
    if app.state.vector_store.distance_metric != "cosine":
        logger.warning("A coleção usa a métrica '%s'. Rode 'python ingest.py' para recriá-la com cosseno.",
                       app.state.vector_store.distance_metric)

    if settings.retrieval_mode == "hybrid":
        app.state.retriever = HybridRetriever(app.state.vector_store)
        app.state.retriever.refresh()  # monta o índice BM25 já na subida, não na 1ª pergunta
    else:
        app.state.retriever = app.state.vector_store

    logger.info("Serviços prontos. Busca: %s | LLM: %s", settings.retrieval_mode, app.state.llm.provider_label)
    yield


app = FastAPI(
    title="KnowledgeHub AI API",
    description="API corporativa de RAG com citação de fontes e auditoria em PostgreSQL.",
    version="1.5.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=2000,
                       description="Pergunta do usuário para a base corporativa",
                       examples=["Quais são as regras para home office?"])
    # 5 e não 3: com 3 trechos, o trecho com a resposta às vezes fica de fora mesmo com o
    # documento certo no topo (avaliação da Fase 2.3: 88% de respostas corretas com 3, 98% com 5).
    top_k: int = Field(default=5, ge=1, le=20, description="Número de chunks a recuperar (1 a 20)")
    # Fase 2.6: restringe a busca aos documentos desses departamentos. Vazio ou ausente = toda a base.
    departments: Optional[List[str]] = Field(
        default=None, max_length=len(DEPARTMENTS) + 1,
        description="Siglas dos departamentos a consultar (ex.: [\"RH\", \"FIN\"]). Ausente = todos.",
        examples=[["RH"]],
    )

    @field_validator("departments")
    @classmethod
    def normalize_departments(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        if not value:
            return None
        normalized = list(dict.fromkeys(d.strip().upper() for d in value))
        unknown = [d for d in normalized if d not in DEPARTMENTS and d != UNKNOWN_DEPARTMENT]
        if unknown:
            raise ValueError(f"Departamento(s) desconhecido(s): {', '.join(unknown)}. "
                             f"Válidos: {', '.join(DEPARTMENTS)}.")
        return normalized


class Source(BaseModel):
    source: str
    page: Any
    excerpt: str
    score: float | None = None


class QueryResponse(BaseModel):
    query: str
    answer: str
    sources: List[Source]
    # False = os documentos não trazem a resposta; as fontes são só "relacionadas" (Fase 2.4)
    answer_found: bool = True
    # True = a primeira tentativa não achou a resposta e houve uma segunda, com mais contexto
    context_expanded: bool = False
    # Departamentos aos quais a busca foi restrita (Fase 2.6); None = toda a base
    departments: Optional[List[str]] = None


class Department(BaseModel):
    code: str
    name: str
    documents: int


def build_sources(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Uma fonte por (documento, página), mantendo o trecho mais relevante e a ordem de relevância."""
    sources: List[Dict[str, Any]] = []
    seen = set()
    for chunk in chunks:
        meta = chunk["metadata"]
        key = (meta.get("source", "Desconhecido"), meta.get("page", "N/A"))
        if key in seen:
            continue
        seen.add(key)

        text = chunk["text"]
        excerpt = text if len(text) <= EXCERPT_MAX_CHARS else text[:EXCERPT_MAX_CHARS].rstrip() + "…"
        distance = chunk.get("distance")
        sources.append({
            "source": key[0],
            "page": key[1],
            "excerpt": excerpt,
            # com distância cosseno, similaridade = 1 - distância
            "score": round(1 - distance, 4) if distance is not None else None,
        })
    return sources


@app.get("/", tags=["Status"])
def read_root():
    return {"status": "online", "service": "KnowledgeHub AI API", "version": app.version}


@app.get("/health", tags=["Status"])
def health_check(request: Request):
    """Valida a conectividade com o ChromaDB e informa o provedor de LLM configurado."""
    try:
        return {
            "status": "healthy",
            "chroma_db": "connected",
            "documents_indexed": request.app.state.vector_store.count(),
            "retrieval_mode": settings.retrieval_mode,
            "llm_provider": request.app.state.llm.provider_label,
        }
    except Exception:
        logger.exception("Health check falhou")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Serviço degradado ou dependências inacessíveis.")


@app.get("/api/v1/departments", response_model=List[Department], tags=["RAG Query"])
def list_departments(request: Request):
    """Departamentos com documentos indexados, para montar o filtro da consulta (Fase 2.6)."""
    counts = request.app.state.vector_store.departments()
    return [
        Department(code=code, name=DEPARTMENTS.get(code, "Outros documentos"), documents=n)
        for code, n in counts.items()
    ]


@app.get("/api/v1/debug/chroma", tags=["Debug"])
def debug_chroma_collection(request: Request):
    """Amostra do conteúdo do ChromaDB (somente em desenvolvimento)."""
    if not settings.is_development:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Endpoint de debug desativado fora de desenvolvimento.")

    store: ChromaManager = request.app.state.vector_store
    sample = store.collection.peek(limit=5)
    return {
        "total_chunks_indexados": store.count(),
        "metrica_distancia": store.distance_metric,
        "amostra_metadados": sample.get("metadatas", []),
        "amostra_textos": sample.get("documents", []),
    }


@app.post("/api/v1/query", response_model=QueryResponse, tags=["RAG Query"])
async def query_knowledge_base(
    payload: QueryRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    pipeline = RAGPipeline(
        retriever=request.app.state.retriever,  # HybridRetriever ou ChromaManager (RETRIEVAL_MODE)
        store=request.app.state.vector_store,
        llm=request.app.state.llm,
        corrective=settings.corrective_rag,
    )

    try:
        # Busca e chamadas ao LLM são síncronas e lentas: rodam numa thread
        # para não bloquear o event loop (e as outras requisições) do FastAPI.
        result = await run_in_threadpool(pipeline.answer, payload.query, payload.top_k, payload.departments)
    except Exception:
        logger.exception("Erro ao processar a consulta RAG")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Erro interno no processamento da consulta RAG. Tente novamente mais tarde.",
        )

    sources = build_sources(result.chunks)
    await create_query_log(db=db, user_query=payload.query, llm_response=result.answer,
                           sources=sources, answer_found=result.answer_found, departments=payload.departments)

    logger.info("Consulta respondida (answer_found=%s, contexto ampliado=%s, %d fontes, departamentos=%s).",
                result.answer_found, result.context_expanded, len(sources), payload.departments or "todos")
    return QueryResponse(query=payload.query, answer=result.answer, sources=sources,
                         answer_found=result.answer_found, context_expanded=result.context_expanded,
                         departments=payload.departments)
