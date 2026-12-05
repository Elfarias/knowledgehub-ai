"""Testes da extração de PDFs e do chunking."""

import pytest

from app.core.config import settings
from app.services.pdf_processor import (
    DEPARTMENTS,
    clean_text,
    create_chunks,
    extract_text_with_metadata,
    parse_document_name,
)


def _page(text: str, page: int = 1, name: str = "DOC-001 - Teste.pdf"):
    return {"file_name": name, "path": f"/tmp/{name}", "page": page, "text": text}


def test_clean_text_colapsa_espacos_e_quebras():
    assert clean_text("  Política\n\nde   Home\tOffice  ") == "Política de Home Office"
    assert clean_text("") == ""
    assert clean_text(None) == ""


def test_texto_curto_gera_um_unico_chunk_com_metadados():
    chunks = create_chunks([_page("Texto curto.", page=3)], chunk_size=500, overlap=50)

    assert len(chunks) == 1
    assert chunks[0]["text"] == "Texto curto."
    assert chunks[0]["chunk_id"] == "DOC-001 - Teste.pdf_p3_c1"
    assert chunks[0]["metadata"] == {
        "source": "DOC-001 - Teste.pdf",
        "file_path": "/tmp/DOC-001 - Teste.pdf",
        "page": 3,
        "doc_code": "DOC-001",
        "department": "DOC",
        "doc_title": "Teste",
        "file_type": "pdf",
        "char_length": 12,
    }


def test_janelas_respeitam_tamanho_e_sobreposicao():
    text = "".join(str(i % 10) for i in range(250))
    chunks = create_chunks([_page(text)], chunk_size=100, overlap=20)

    # passo de 80 caracteres: janelas começando em 0, 80 e 160
    assert [len(c["text"]) for c in chunks] == [100, 100, 90]
    assert chunks[0]["text"][-20:] == chunks[1]["text"][:20]  # sobreposição
    assert "".join([chunks[0]["text"], chunks[1]["text"][20:], chunks[2]["text"][20:]]) == text


def test_ids_sao_estaveis_ao_incluir_outros_documentos():
    """Adicionar um PDF antes na lista não pode mudar os IDs dos chunks dos outros."""
    alvo = _page("a" * 300, name="B.pdf")
    ids_sozinho = [c["chunk_id"] for c in create_chunks([alvo], 100, 10)]
    ids_com_outro = [
        c["chunk_id"]
        for c in create_chunks([_page("x" * 500, name="A.pdf"), alvo], 100, 10)
        if c["metadata"]["source"] == "B.pdf"
    ]
    assert ids_sozinho == ids_com_outro


def test_ids_sao_unicos():
    pages = [_page("y" * 1200, page=p) for p in (1, 2)]
    ids = [c["chunk_id"] for c in create_chunks(pages, 500, 50)]
    assert len(ids) == len(set(ids))


def test_overlap_maior_ou_igual_ao_tamanho_e_rejeitado():
    with pytest.raises(ValueError):
        create_chunks([_page("abc")], chunk_size=50, overlap=50)


def test_extracao_de_pdf_real_do_repositorio():
    pdf = next(settings.docs_dir.glob("RH-002*.pdf"))
    pages = extract_text_with_metadata(pdf)

    assert [p["page"] for p in pages] == [1, 2]
    assert pages[0]["file_name"] == pdf.name
    assert "POLÍTICA DE HOME OFFICE" in pages[0]["text"]
    assert "\n" not in pages[0]["text"]  # texto já normalizado


def test_extracao_de_arquivo_inexistente(tmp_path):
    with pytest.raises(FileNotFoundError):
        extract_text_with_metadata(tmp_path / "nao_existe.pdf")


@pytest.mark.parametrize("file_name, expected", [
    ("RH-002 - Política de Home Office.pdf", ("RH-002", "RH", "Política de Home Office")),
    ("QUA-004 - Ações Corretivas e Preventivas.pdf", ("QUA-004", "QUA", "Ações Corretivas e Preventivas")),
    ("TI-001 - Política de Senhas.docx", ("TI-001", "TI", "Política de Senhas")),
    ("relatorio_solto.pdf", ("relatorio_solto", "OUTROS", "relatorio_solto")),
])
def test_parse_document_name(file_name, expected):
    assert tuple(parse_document_name(file_name)) == expected


def test_todos_os_documentos_do_repositorio_seguem_o_padrao():
    for pdf in settings.docs_dir.glob("*.pdf"):
        assert parse_document_name(pdf.name).department in DEPARTMENTS, pdf.name
