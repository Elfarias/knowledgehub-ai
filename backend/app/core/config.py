"""
Configuração centralizada do KnowledgeHub AI.

Todas as variáveis de ambiente são lidas aqui (a partir do .env na raiz do projeto)
e o restante do código importa `settings` em vez de chamar os.getenv espalhado.
"""

from functools import lru_cache
from pathlib import Path
from typing import List, Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]  # .../backend
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Ambiente ---
    environment: str = "development"
    allowed_origins: str = "http://localhost:8501,http://127.0.0.1:8501"

    # --- LLM (qualquer provedor com API compatível com OpenAI) ---
    # Aceita LLM_API_KEY ou, por compatibilidade, OPENROUTER_API_KEY.
    llm_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("LLM_API_KEY", "OPENROUTER_API_KEY"),
    )
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "nvidia/nemotron-3.5-super-vl:free"
    llm_timeout_seconds: float = 60.0
    # Modelo do juiz na avaliação das respostas (Fase 2.3). Vazio = mesmo modelo do LLM_MODEL.
    judge_model: str = ""

    # --- Banco relacional (auditoria) ---
    database_url: str = "postgresql+asyncpg://postgres:postgrespassword@localhost:5432/knowledgehub"

    # --- Banco vetorial e embeddings ---
    chroma_dir: Path = BACKEND_DIR / "data" / "chroma_db"
    docs_dir: Path = BACKEND_DIR / "data" / "docs"
    collection_name: str = "knowledgehub_docs"
    embedding_model: str = "intfloat/multilingual-e5-large"

    # --- Recuperação ---
    # "hybrid" = embeddings + BM25 fundidos por RRF (Fase 2.2); "dense" = só embeddings.
    retrieval_mode: Literal["dense", "hybrid"] = "hybrid"
    # Sem resposta na 1ª tentativa -> tenta de novo com mais contexto (Fase 2.4).
    corrective_rag: bool = True

    # --- Leitura de imagens e PDFs escaneados (Fase 2.5) ---
    vision_enabled: bool = True
    vision_model: str = ""  # vazio = mesmo modelo do LLM_MODEL (precisa aceitar imagens)
    vision_cache_path: Path = BACKEND_DIR / "data" / "vision_cache.json"

    # --- Chunking ---
    chunk_size: int = 500
    chunk_overlap: int = 50

    @property
    def origins_list(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def is_development(self) -> bool:
        return self.environment.lower() in ("development", "dev", "local")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
