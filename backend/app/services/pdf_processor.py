"""
Processamento de PDFs e chunking.

Extrai o texto página por página (PyMuPDF), normaliza espaços e divide em chunks
de tamanho fixo com sobreposição, preservando documento e página de cada trecho.
"""

import re
from pathlib import Path
from typing import Any, Dict, List, NamedTuple

import fitz  # PyMuPDF


DEPARTMENTS = {
    "COM": "Compras e Suprimentos",
    "FIN": "Financeiro",
    "JUR": "Jurídico",
    "PRD": "Produção",
    "QUA": "Qualidade",
    "RH": "Recursos Humanos",
    "TI": "Tecnologia da Informação",
}

# Departamento dos arquivos fora do padrão de nome
UNKNOWN_DEPARTMENT = "OUTROS"

# "RH-002 - Política de Home Office.pdf" -> ("RH-002", "RH", "Política de Home Office")
_DOC_NAME_PATTERN = re.compile(r"^(?P<code>(?P<dept>[A-Z]{2,4})-\d{3})\s*-\s*(?P<title>.+)$")


class DocumentInfo(NamedTuple):
    doc_code: str
    department: str
    title: str


def parse_document_name(file_name: str) -> DocumentInfo:
    """
    Extrai código, departamento e título do nome do arquivo, que segue o padrão
    de codificação do QUA-002 ("SIGLA-NNN - Título.ext"). Arquivos fora do padrão
    recebem o departamento "OUTROS" e o próprio nome como código.
    """
    stem = Path(file_name).stem
    match = _DOC_NAME_PATTERN.match(stem)
    if not match:
        return DocumentInfo(doc_code=stem, department=UNKNOWN_DEPARTMENT, title=stem)
    return DocumentInfo(match["code"], match["dept"], match["title"].strip())


def clean_text(text: str) -> str:
    """Colapsa quebras de linha e espaços repetidos."""
    return re.sub(r"\s+", " ", text or "").strip()


def extract_text_with_metadata(pdf_path: str | Path) -> List[Dict[str, Any]]:
    """
    Lê um PDF e devolve uma entrada por página com texto:
    [{"file_name": "RH-002 ....pdf", "path": "...", "page": 1, "text": "..."}, ...]
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {pdf_path}")

    pages: List[Dict[str, Any]] = []
    with fitz.open(pdf_path) as doc:
        for page_index, page in enumerate(doc):
            text = clean_text(page.get_text("text"))
            if text:  # descarta páginas vazias
                pages.append({
                    "file_name": pdf_path.name,
                    "path": str(pdf_path.resolve()),
                    "page": page_index + 1,  # numeração humana
                    "text": text,
                })
    return pages


def create_chunks(
    extracted_pages: List[Dict[str, Any]],
    chunk_size: int = 500,
    overlap: int = 50,
) -> List[Dict[str, Any]]:
    """
    Divide o texto de cada página em janelas de `chunk_size` caracteres com `overlap`.

    O ID é estável (arquivo + página + índice dentro da página): reindexar ou incluir
    novos PDFs não altera os IDs dos chunks já existentes.
    """
    if overlap >= chunk_size:
        raise ValueError("overlap deve ser menor que chunk_size")

    chunks: List[Dict[str, Any]] = []
    step = chunk_size - overlap

    for page_info in extracted_pages:
        doc = parse_document_name(page_info["file_name"])
        text = page_info["text"]
        start = 0
        index_in_page = 0

        while start < len(text):
            end = start + chunk_size
            chunk_text = text[start:end].strip()

            if chunk_text:
                index_in_page += 1
                chunks.append({
                    "chunk_id": f"{page_info['file_name']}_p{page_info['page']}_c{index_in_page}",
                    "text": chunk_text,
                    "metadata": {
                        "source": page_info["file_name"],
                        "file_path": page_info["path"],
                        "page": page_info["page"],
                        "doc_code": doc.doc_code,
                        "department": doc.department,
                        "doc_title": doc.title,
                        "file_type": Path(page_info["file_name"]).suffix.lstrip(".").lower(),
                        "char_length": len(chunk_text),
                    },
                })

            if end >= len(text):
                break
            start += step

    return chunks
