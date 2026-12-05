"""
Leitura de documentos em vários formatos (Fase 2.5).

Cada leitor devolve a mesma estrutura do leitor de PDF, uma entrada por "página":
    [{"file_name": "...", "path": "...", "page": 1, "text": "..."}, ...]
e o restante da ingestão (chunking, metadados, embeddings) não muda.

O que é "página" em cada formato (é o número citado nas respostas):
- PDF: a página do arquivo. Página sem texto (escaneada) é lida pelo modelo de visão.
- PowerPoint: o número do slide.
- Excel: a ordem da planilha (aba) no arquivo; o nome da aba vai no texto.
- Word, texto e imagem: sempre 1 (o formato não tem páginas fixas).

Tabelas (Word e Excel) viram uma linha de texto por linha da tabela, repetindo os
cabeçalhos ("Categoria: Capitais; Diária: 380"). Assim cada trecho continua
compreensível sozinho, mesmo se o chunking separar a linha do cabeçalho.
"""

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import fitz  # PyMuPDF

from app.services.pdf_processor import clean_text

IMAGE_MIME_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
TEXT_EXTENSIONS = {".txt", ".md"}
OFFICE_EXTENSIONS = {".docx", ".pptx", ".xlsx"}
SUPPORTED_EXTENSIONS = {".pdf"} | OFFICE_EXTENSIONS | TEXT_EXTENSIONS | set(IMAGE_MIME_TYPES)

# Página de PDF com menos texto que isto é tratada como escaneada (imagem).
MIN_PDF_PAGE_CHARS = 30
SCAN_RENDER_DPI = 150


def _page(path: Path, page: int, text: str) -> Optional[Dict[str, Any]]:
    text = clean_text(text)
    if not text:
        return None
    return {"file_name": path.name, "path": str(path.resolve()), "page": page, "text": text}


def _format_cell(value: Any) -> str:
    """Números no formato brasileiro (380.0 -> "380"; 1.35 -> "1,35")."""
    if value is None:
        return ""
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else f"{value:g}".replace(".", ",")
    return str(value).strip()


def table_to_lines(rows: List[List[str]]) -> List[str]:
    """
    Primeira linha = cabeçalho. Cada linha seguinte vira "Cabeçalho: valor; ...".
    Células vazias são omitidas; linhas totalmente vazias, descartadas.
    """
    rows = [[c.strip() for c in row] for row in rows if any(c.strip() for c in row)]
    if not rows:
        return []
    header, body = rows[0], rows[1:]
    if not body:
        return ["; ".join(c for c in header if c) + "."]

    lines = []
    for row in body:
        pairs = [f"{h}: {v}" if h else v for h, v in zip(header, row) if v]
        if pairs:
            lines.append("; ".join(pairs) + ".")
    return lines


# ---------- leitores por formato ----------

def read_pdf(path: Path, describe_image: Optional[Callable[[bytes, str], str]] = None) -> List[Dict[str, Any]]:
    pages = []
    with fitz.open(path) as doc:
        for index, page in enumerate(doc, start=1):
            text = page.get_text("text")
            if len(clean_text(text)) < MIN_PDF_PAGE_CHARS and describe_image:
                # página escaneada: renderiza como imagem e pede a transcrição ao modelo de visão
                png = page.get_pixmap(dpi=SCAN_RENDER_DPI).tobytes("png")
                text = describe_image(png, "image/png")
            entry = _page(path, index, text)
            if entry:
                pages.append(entry)
    return pages


def read_docx(path: Path) -> List[Dict[str, Any]]:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(path)
    parts = []
    # percorre o corpo na ordem original, intercalando parágrafos e tabelas
    for element in doc.element.body.iterchildren():
        tag = element.tag.rsplit("}", 1)[-1]
        if tag == "p":
            text = Paragraph(element, doc).text.strip()
            if text:
                parts.append(text if text[-1] in ".:;!?" else text + ".")
        elif tag == "tbl":
            table = Table(element, doc)
            rows = []
            for row in table.rows:
                cells = []
                for cell in row.cells:  # células mescladas se repetem: guarda uma vez
                    if not cells or cell.text.strip() != cells[-1]:
                        cells.append(cell.text.strip())
                rows.append(cells)
            parts.extend(table_to_lines(rows))
    entry = _page(path, 1, "\n".join(parts))
    return [entry] if entry else []


def read_pptx(path: Path) -> List[Dict[str, Any]]:
    from pptx import Presentation

    pages = []
    for number, slide in enumerate(Presentation(path).slides, start=1):
        parts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    text = "".join(run.text for run in paragraph.runs).strip()
                    if text:
                        parts.append(text if text[-1] in ".:;!?" else text + ".")
            elif getattr(shape, "has_table", False) and shape.has_table:
                rows = [[cell.text for cell in row.cells] for row in shape.table.rows]
                parts.extend(table_to_lines(rows))
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                parts.append(f"Notas do apresentador: {notes}")
        entry = _page(path, number, f"Slide {number}. " + " ".join(parts)) if parts else None
        if entry:
            pages.append(entry)
    return pages


def read_xlsx(path: Path) -> List[Dict[str, Any]]:
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)  # data_only: valor calculado das fórmulas
    pages = []
    try:
        for number, sheet in enumerate(workbook.worksheets, start=1):
            rows = [[_format_cell(v) for v in row] for row in sheet.iter_rows(values_only=True)]
            lines = table_to_lines(rows)
            if lines:
                entry = _page(path, number, f"Planilha {sheet.title}. " + " ".join(lines))
                if entry:
                    pages.append(entry)
    finally:
        workbook.close()
    return pages


def read_text(path: Path) -> List[Dict[str, Any]]:
    entry = _page(path, 1, path.read_text(encoding="utf-8", errors="replace"))
    return [entry] if entry else []


def read_image(path: Path, describe_image: Optional[Callable[[bytes, str], str]] = None) -> List[Dict[str, Any]]:
    if not describe_image:
        return []
    entry = _page(path, 1, describe_image(path.read_bytes(), IMAGE_MIME_TYPES[path.suffix.lower()]))
    return [entry] if entry else []


def extract_document(path: str | Path, describe_image: Optional[Callable[[bytes, str], str]] = None) -> List[Dict[str, Any]]:
    """
    Lê qualquer formato suportado. `describe_image(bytes, mime) -> texto` é o modelo
    de visão (ver vision_parser.py); sem ele, imagens e páginas escaneadas são ignoradas.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return read_pdf(path, describe_image)
    if suffix == ".docx":
        return read_docx(path)
    if suffix == ".pptx":
        return read_pptx(path)
    if suffix == ".xlsx":
        return read_xlsx(path)
    if suffix in TEXT_EXTENSIONS:
        return read_text(path)
    if suffix in IMAGE_MIME_TYPES:
        return read_image(path, describe_image)
    raise ValueError(f"Formato não suportado: {suffix}")
