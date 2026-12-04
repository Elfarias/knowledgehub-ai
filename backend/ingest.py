"""
Ingestão de documentos do KnowledgeHub AI.

Lê os PDFs de backend/data/docs, gera chunks rastreáveis (documento + página),
calcula os embeddings e reconstrói a coleção no ChromaDB.

Uso (a partir da pasta backend/):
    python ingest.py
"""

import logging
from pathlib import Path

from app.core.config import settings
from app.services.pdf_processor import create_chunks, extract_text_with_metadata
from app.vectorstore.chroma_manager import ChromaManager

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("ingest")


def run_ingestion() -> int:
    docs_dir = Path(settings.docs_dir)
    logger.info("Documentos: %s", docs_dir)
    logger.info("ChromaDB:   %s", settings.chroma_dir)

    if not docs_dir.exists():
        logger.error("Diretório de documentos não encontrado: %s", docs_dir)
        return 0

    pdf_files = sorted(docs_dir.rglob("*.pdf"))
    if not pdf_files:
        logger.warning("Nenhum PDF encontrado em %s", docs_dir)
        return 0

    all_chunks = []
    for pdf_file in pdf_files:
        pages = extract_text_with_metadata(pdf_file)
        file_chunks = create_chunks(pages, settings.chunk_size, settings.chunk_overlap)
        logger.info("%s: %d páginas -> %d chunks", pdf_file.name, len(pages), len(file_chunks))
        all_chunks.extend(file_chunks)

    logger.info("Total: %d PDFs, %d chunks", len(pdf_files), len(all_chunks))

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
