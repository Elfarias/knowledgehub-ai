"""
Ingestão de documentos do KnowledgeHub AI.

Lê os documentos de backend/data/docs (PDF, Word, PowerPoint, Excel, texto e
imagens), gera chunks rastreáveis (documento + página), calcula os embeddings e
reconstrói a coleção no ChromaDB.

Imagens e PDFs escaneados são lidos pelo modelo de visão (requer LLM_API_KEY;
desligue com VISION_ENABLED=false). As descrições ficam em cache, então só a
primeira ingestão de cada imagem chama o modelo.

Uso (a partir da pasta backend/):
    python ingest.py
"""

import logging
from collections import Counter
from pathlib import Path

from app.core.config import settings
from app.services.parsers import IMAGE_MIME_TYPES, SUPPORTED_EXTENSIONS, extract_document
from app.services.pdf_processor import create_chunks
from app.vectorstore.chroma_manager import ChromaManager

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("ingest")


def build_vision():
    if not settings.vision_enabled:
        logger.info("Leitura de imagens desligada (VISION_ENABLED=false).")
        return None
    try:
        from app.services.vision_parser import VisionParser
        return VisionParser()
    except ValueError as exc:
        logger.warning("Imagens e PDFs escaneados serão ignorados: %s", exc)
        return None


def run_ingestion() -> int:
    docs_dir = Path(settings.docs_dir)
    logger.info("Documentos: %s", docs_dir)
    logger.info("ChromaDB:   %s", settings.chroma_dir)

    if not docs_dir.exists():
        logger.error("Diretório de documentos não encontrado: %s", docs_dir)
        return 0

    files = sorted(p for p in docs_dir.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS)
    if not files:
        logger.warning("Nenhum documento suportado em %s", docs_dir)
        return 0

    vision = build_vision()
    all_chunks, formats = [], Counter()
    for file in files:
        if vision is None and file.suffix.lower() in IMAGE_MIME_TYPES:
            logger.warning("%s: ignorado (imagem sem modelo de visão)", file.name)
            continue
        try:
            pages = extract_document(file, describe_image=vision)
        except Exception:
            # um arquivo corrompido não deve derrubar a ingestão dos demais
            logger.exception("%s: falha na leitura, arquivo ignorado", file.name)
            continue
        file_chunks = create_chunks(pages, settings.chunk_size, settings.chunk_overlap)
        logger.info("%s: %d páginas -> %d chunks", file.name, len(pages), len(file_chunks))
        all_chunks.extend(file_chunks)
        formats[file.suffix.lower()] += 1

    logger.info("Total: %d arquivos (%s), %d chunks", sum(formats.values()),
                ", ".join(f"{n} {ext}" for ext, n in sorted(formats.items())), len(all_chunks))

    logger.info("Carregando modelo de embeddings %s...", settings.embedding_model)
    manager = ChromaManager()

    # A base é pequena: reconstruir a coleção do zero a cada ingestão é simples e
    # garante que chunks de documentos removidos ou alterados não fiquem para trás.
    manager.reset_collection()
    written = manager.add_chunks(all_chunks)

    logger.info("Ingestão concluída: %d chunks indexados (métrica: %s).", manager.count(), manager.distance_metric)
    return written


if __name__ == "__main__":
    run_ingestion()
