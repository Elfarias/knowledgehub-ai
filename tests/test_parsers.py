"""
Testes da leitura multiformato (Fase 2.5).

Os arquivos são criados na hora, em pasta temporária, com as mesmas bibliotecas
usadas na leitura. O modelo de visão é substituído por um dublê.
"""

import json
from types import SimpleNamespace

import fitz
import pytest
from docx import Document
from openpyxl import Workbook
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

from app.services.parsers import SUPPORTED_EXTENSIONS, extract_document, table_to_lines
from app.services.pdf_processor import create_chunks
from app.services.vision_parser import VisionParser


class FakeVision:
    def __init__(self, text="Fluxograma: etapa 1, etapa 2."):
        self.text = text
        self.calls = []

    def __call__(self, image_bytes, mime):
        self.calls.append(mime)
        return self.text


# ---------- table_to_lines ----------

def test_tabela_repete_cabecalho_em_cada_linha():
    rows = [["Item", "Valor"], ["Diária", "380"], ["", ""], ["Km", "1,35"]]
    assert table_to_lines(rows) == ["Item: Diária; Valor: 380.", "Item: Km; Valor: 1,35."]


def test_tabela_omite_celulas_vazias_e_aceita_so_cabecalho():
    assert table_to_lines([["A", "B"], ["x", ""]]) == ["A: x."]
    assert table_to_lines([["Só", "cabeçalho"]]) == ["Só; cabeçalho."]
    assert table_to_lines([]) == []


# ---------- formatos ----------

def test_excel_uma_pagina_por_aba_com_numeros_brasileiros(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Quilometragem"
    ws.append(["Item", "Valor"])
    ws.append(["Reembolso por km", 1.35])
    ws.append(["Limite mensal", 1500.0])
    wb.create_sheet("Vazia")
    path = tmp_path / "FIN-009 - Tabela.xlsx"
    wb.save(path)

    pages = extract_document(path)
    assert len(pages) == 1  # aba vazia descartada
    assert pages[0]["page"] == 1
    assert pages[0]["text"] == ("Planilha Quilometragem. Item: Reembolso por km; Valor: 1,35. "
                                "Item: Limite mensal; Valor: 1500.")


def test_word_paragrafos_e_tabelas_na_ordem(tmp_path):
    doc = Document()
    doc.add_heading("Guia de VPN", level=1)
    doc.add_paragraph("Antes da tabela")
    table = doc.add_table(rows=2, cols=2)
    for r, row in enumerate([("Código", "Significado"), ("E-403", "Sem perfil")]):
        for c, value in enumerate(row):
            table.cell(r, c).text = value
    doc.add_paragraph("Depois da tabela.")
    path = tmp_path / "TI-009 - Guia.docx"
    doc.save(path)

    [page] = extract_document(path)
    assert page["text"] == "Guia de VPN. Antes da tabela. Código: E-403; Significado: Sem perfil. Depois da tabela."


def test_powerpoint_uma_pagina_por_slide_com_tabela_e_notas(tmp_path):
    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[1])
    s1.shapes.title.text = "Programa Padrinho"
    s1.placeholders[1].text = "Dura 90 dias"
    s1.notes_slide.notes_text_frame.text = "Não substitui o gestor."
    s2 = prs.slides.add_slide(prs.slide_layouts[5])
    s2.shapes.title.text = "Contatos"
    shape = s2.shapes.add_table(2, 2, Inches(1), Inches(2), Inches(6), Inches(1))
    for r, row in enumerate([("Área", "Ramal"), ("RH", "2100")]):
        for c, value in enumerate(row):
            shape.table.cell(r, c).text = value
    path = tmp_path / "RH-009 - Integração.pptx"
    prs.save(path)

    pages = extract_document(path)
    assert [p["page"] for p in pages] == [1, 2]
    assert pages[0]["text"] == "Slide 1. Programa Padrinho. Dura 90 dias. Notas do apresentador: Não substitui o gestor."
    assert pages[1]["text"] == "Slide 2. Contatos. Área: RH; Ramal: 2100."


def test_texto(tmp_path):
    path = tmp_path / "QUA-009 - Glossário.txt"
    path.write_text("PPAP — aprovação de peça.\n\nKaizen — melhoria.", encoding="utf-8")
    [page] = extract_document(path)
    assert page == {"file_name": path.name, "path": str(path.resolve()), "page": 1,
                    "text": "PPAP — aprovação de peça. Kaizen — melhoria."}


def test_imagem_usa_modelo_de_visao(tmp_path):
    path = tmp_path / "PRD-009 - Fluxo.png"
    Image.new("RGB", (40, 40), "white").save(path)
    vision = FakeVision()

    [page] = extract_document(path, describe_image=vision)
    assert page["text"] == "Fluxograma: etapa 1, etapa 2."
    assert vision.calls == ["image/png"]


def test_imagem_sem_modelo_de_visao_e_ignorada(tmp_path):
    path = tmp_path / "PRD-009 - Fluxo.jpg"
    Image.new("RGB", (40, 40), "white").save(path)
    assert extract_document(path) == []


def _pdf(path, pages):
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    doc.save(path)
    doc.close()


def test_pdf_escaneado_vai_para_a_visao_e_pdf_com_texto_nao(tmp_path):
    path = tmp_path / "COM-009 - Misto.pdf"
    _pdf(path, ["Pagina com texto suficiente para nao ser escaneada.", None])
    vision = FakeVision("Checklist digitalizado: tolerância de 2%.")

    pages = extract_document(path, describe_image=vision)
    assert [p["page"] for p in pages] == [1, 2]
    assert pages[0]["text"].startswith("Pagina com texto")
    assert pages[1]["text"] == "Checklist digitalizado: tolerância de 2%."
    assert vision.calls == ["image/png"]  # só a página sem texto


def test_pdf_escaneado_sem_visao_descarta_a_pagina(tmp_path):
    path = tmp_path / "COM-009 - Escaneado.pdf"
    _pdf(path, [None])
    assert extract_document(path) == []


def test_formato_nao_suportado_e_arquivo_inexistente(tmp_path):
    path = tmp_path / "planilha.csv"
    path.write_text("a,b", encoding="utf-8")
    with pytest.raises(ValueError):
        extract_document(path)
    with pytest.raises(FileNotFoundError):
        extract_document(tmp_path / "nao-existe.pdf")


def test_metadados_do_chunk_indicam_o_formato(tmp_path):
    path = tmp_path / "TI-009 - Guia de VPN.docx"
    doc = Document()
    doc.add_paragraph("A VPN desconecta após 30 minutos sem atividade.")
    doc.save(path)

    [chunk] = create_chunks(extract_document(path))
    assert chunk["metadata"]["file_type"] == "docx"
    assert chunk["metadata"]["doc_code"] == "TI-009"
    assert chunk["chunk_id"] == "TI-009 - Guia de VPN.docx_p1_c1"


def test_extensoes_suportadas():
    assert SUPPORTED_EXTENSIONS >= {".pdf", ".docx", ".pptx", ".xlsx", ".txt", ".md", ".png", ".jpg", ".jpeg"}


# ---------- VisionParser ----------

class FakeOpenAIClient:
    def __init__(self, text):
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        self.text = text

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.text))])


def test_visao_envia_imagem_como_data_uri_e_usa_cache(tmp_path):
    cache = tmp_path / "cache.json"
    client = FakeOpenAIClient("  Texto transcrito.  ")
    vision = VisionParser(model_name="modelo-vl", cache_path=cache, client=client)

    assert vision(b"\x89PNG-bytes", "image/png") == "Texto transcrito."
    assert vision(b"\x89PNG-bytes", "image/png") == "Texto transcrito."
    assert len(client.requests) == 1  # a 2ª leitura veio do cache

    content = client.requests[0]["messages"][0]["content"]
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert client.requests[0]["model"] == "modelo-vl"

    # o cache persiste em disco e é reaproveitado por outra instância
    assert list(json.loads(cache.read_text(encoding="utf-8")).values()) == ["Texto transcrito."]
    other = VisionParser(model_name="modelo-vl", cache_path=cache, client=FakeOpenAIClient("outro"))
    assert other(b"\x89PNG-bytes", "image/png") == "Texto transcrito."


def test_visao_resposta_vazia_e_erro(tmp_path):
    vision = VisionParser(model_name="m", cache_path=tmp_path / "c.json", client=FakeOpenAIClient(""))
    with pytest.raises(ValueError):
        vision(b"img", "image/png")
