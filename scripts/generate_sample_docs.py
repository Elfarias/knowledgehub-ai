"""
Gera os documentos fictícios de exemplo em outros formatos (Fase 2.5).

A ABC Indústria e Serviços Ltda é uma empresa fictícia. Estes arquivos completam os
PDFs existentes sem contradizê-los (por exemplo, a FIN-005 é a "tabela interna" de
limites citada na FIN-001), e cada um traz fatos que só existem nele, para que o
gold dataset possa medir se a ingestão do formato funcionou.

    FIN-005 (.xlsx)  tabela de limites de reembolso
    RH-006  (.pptx)  apresentação de integração do primeiro dia
    TI-006  (.docx)  guia de acesso remoto (VPN), com tabela de códigos de erro
    QUA-007 (.txt)   glossário da qualidade
    PRD-005 (.png)   fluxograma de liberação de lote (só imagem)
    COM-005 (.pdf)   checklist de recebimento digitalizado (página só com imagem, sem texto)

Uso (na raiz do projeto):
    python scripts/generate_sample_docs.py
"""

import io
import random
import sys
from pathlib import Path

import fitz  # PyMuPDF
from docx import Document
from docx.shared import Pt
from openpyxl import Workbook
from openpyxl.styles import Font
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pptx import Presentation
from pptx.util import Inches
from pptx.util import Pt as PptPt

DOCS_DIR = Path(__file__).resolve().parent.parent / "backend" / "data" / "docs"
COMPANY = "ABC INDÚSTRIA E SERVIÇOS LTDA"


def font(size: int, bold: bool = False):
    candidates = (["arialbd.ttf", "DejaVuSans-Bold.ttf"] if bold else ["arial.ttf", "DejaVuSans.ttf"])
    for name in candidates:
        for folder in ("C:/Windows/Fonts", "/usr/share/fonts/truetype/dejavu", ""):
            try:
                return ImageFont.truetype(str(Path(folder) / name) if folder else name, size)
            except OSError:
                continue
    return ImageFont.load_default(size=size)


# ---------- FIN-005 (Excel) ----------

def make_fin005(path: Path):
    wb = Workbook()
    sheets = {
        "Hospedagem": [
            ["Categoria de município", "Exemplos", "Diária máxima (R$)", "Observação"],
            ["Capitais e regiões metropolitanas", "São Paulo, Rio de Janeiro, Belo Horizonte, Brasília", 380,
             "Reserva obrigatória pela agência corporativa"],
            ["Interior", "Demais municípios", 250, "Reserva obrigatória pela agência corporativa"],
        ],
        "Alimentação em viagem": [
            ["Situação da viagem", "Limite diário (R$)", "Observação"],
            ["Com pernoite em capital", 120, "Almoço e jantar; exclui bebidas alcoólicas"],
            ["Com pernoite no interior", 90, "Almoço e jantar; exclui bebidas alcoólicas"],
            ["Sem pernoite (ida e volta no mesmo dia)", 55, "Somente almoço"],
        ],
        "Quilometragem": [
            ["Item", "Valor", "Unidade"],
            ["Reembolso por km rodado com veículo próprio", 1.35, "R$/km"],
            ["Limite mensal sem aprovação do Diretor da Área", 1500, "km"],
        ],
        "Controle": [
            ["Campo", "Informação"],
            ["Código", "FIN-005"],
            ["Documento", "Tabela de Limites de Reembolso — complementa a FIN-001 (Política de Reembolsos)"],
            ["Vigência", "2026; os valores são revisados anualmente em janeiro"],
            ["Aprovação", "Diretoria Financeira"],
        ],
    }
    first = True
    for title, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet()
        ws.title = title
        first = False
        for row in rows:
            ws.append(row)
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for column in ws.columns:
            ws.column_dimensions[column[0].column_letter].width = max(len(str(c.value or "")) for c in column) + 2
    wb.save(path)


# ---------- RH-006 (PowerPoint) ----------

def make_rh006(path: Path):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    title_slide = prs.slides.add_slide(prs.slide_layouts[0])
    title_slide.shapes.title.text = "Bem-vindo à ABC Indústria e Serviços"
    title_slide.placeholders[1].text = "RH-006 · Apresentação de Integração · Complementa o RH-004 (Processo de Admissão)"

    def bullets(title, items, notes=None):
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = title
        frame = slide.placeholders[1].text_frame
        frame.text = items[0]
        for item in items[1:]:
            frame.add_paragraph().text = item
        if notes:
            slide.notes_slide.notes_text_frame.text = notes

    def table(title, rows):
        slide = prs.slides.add_slide(prs.slide_layouts[5])
        slide.shapes.title.text = title
        shape = slide.shapes.add_table(len(rows), len(rows[0]), Inches(0.6), Inches(1.6), Inches(12.1), Inches(0.5) * len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                cell = shape.table.cell(r, c)
                cell.text = value
                cell.text_frame.paragraphs[0].runs[0].font.size = PptPt(16)

    table("Agenda do primeiro dia", [
        ["Horário", "Atividade", "Local"],
        ["08:00", "Recepção e credenciamento", "Portaria principal"],
        ["08:30", "Café de boas-vindas com o RH", "Sala de Treinamento 1"],
        ["09:00", "Apresentação institucional: história, missão e valores", "Auditório"],
        ["10:30", "Tour pelas instalações fabris (óculos de proteção e calçado de segurança, entregues na portaria)", "Fábrica"],
        ["12:00", "Almoço", "Refeitório"],
        ["14:00", "Entrega de notebook, crachá e acessos", "Service Desk (TI)"],
        ["15:30", "Reunião de alinhamento com o gestor", "Área do colaborador"],
    ])
    bullets("Programa Padrinho", [
        "Todo novo colaborador recebe um padrinho: um colega experiente da mesma área, indicado pelo gestor.",
        "O padrinho acompanha o novo colaborador durante os primeiros 90 dias (período de experiência).",
        "Encontros semanais no primeiro mês e quinzenais no segundo e terceiro meses.",
    ], notes="Reforçar que o padrinho apoia a adaptação, mas não substitui o gestor nas decisões e avaliações.")
    bullets("Treinamentos das duas primeiras semanas", [
        "Integração de Segurança e Meio Ambiente (SMS), Código de Conduta e LGPD, e SGQ, conforme o RH-004.",
        "Os cursos ficam na plataforma de ensino a distância Academia ABC.",
        "O certificado de SMS é obrigatório para circular sem acompanhante nas áreas fabris.",
    ])
    table("Contatos úteis", [
        ["Área", "Ramal", "Atendimento"],
        ["Recursos Humanos", "2100", "Segunda a sexta, 8h às 17h"],
        ["Service Desk (TI)", "2500", "Segunda a sexta, 7h às 19h"],
        ["Segurança do Trabalho", "2300", "24 horas (emergências)"],
        ["Portaria", "2000", "24 horas"],
    ])
    bullets("Seus primeiros 30 dias", [
        "Reuniões de feedback com o gestor e o RH aos 30, 60 e 90 dias.",
        "Aos 30 dias, responda à Pesquisa de Satisfação de Integração: sua opinião melhora o programa.",
    ])
    prs.save(path)


# ---------- TI-006 (Word) ----------

def make_ti006(path: Path):
    doc = Document()
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_heading("TI-006 — Guia de Acesso Remoto (VPN)", level=0)
    doc.add_paragraph(f"{COMPANY} · Código: TI-006 · Versão: 1.0 · Vigência: 2026 · Complementa o TI-001 e o TI-002")

    doc.add_heading("1. Quem pode usar a VPN", level=1)
    doc.add_paragraph("Colaboradores elegíveis ao home office (RH-002) e colaboradores em viagem a trabalho. "
                      "Por ser um acesso de criticidade Alta (TI-002), a liberação é solicitada pelo gestor no "
                      "Service Desk e aprovada pelo Comitê de TI & Segurança da Informação")

    doc.add_heading("2. Primeiro acesso", level=1)
    for step in (
        "Instale o cliente VPN corporativo pelo Portal de Software da empresa (não use instaladores de outras fontes)",
        "Cadastre o segundo fator de autenticação (MFA) no aplicativo autenticador, obrigatório conforme o TI-001",
        "Abra o cliente VPN, informe o endereço do servidor recebido no chamado de liberação e entre com seu usuário de rede",
        "Aprove a notificação de MFA no celular para concluir a conexão",
    ):
        doc.add_paragraph(step, style="List Number")

    doc.add_heading("3. Regras da sessão", level=1)
    for rule in (
        "A sessão VPN dura no máximo 10 horas contínuas; depois disso é preciso conectar de novo",
        "A conexão cai automaticamente após 30 minutos sem atividade",
        "Em redes Wi-Fi públicas (hotéis, aeroportos), conecte a VPN antes de abrir qualquer sistema corporativo",
    ):
        doc.add_paragraph(rule, style="List Bullet")

    doc.add_heading("4. Códigos de erro mais comuns", level=1)
    rows = [
        ("Código", "Significado", "O que fazer"),
        ("E-401", "Usuário ou senha inválidos", "Confira as credenciais ou redefina a senha no portal de autoatendimento"),
        ("E-403", "Usuário sem perfil de acesso à VPN", "Peça ao gestor que abra um chamado no Service Desk solicitando o perfil"),
        ("E-408", "Tempo de conexão esgotado", "Verifique a internet e tente de novo; se persistir, ligue no ramal 2500"),
        ("E-412", "MFA não confirmado", "Aprove a notificação no aplicativo autenticador em até 60 segundos"),
    ]
    table = doc.add_table(rows=len(rows), cols=3)
    table.style = "Light Grid Accent 1"
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            table.cell(r, c).text = value

    doc.add_heading("5. Suporte", level=1)
    doc.add_paragraph("Service Desk: ramal 2500, de segunda a sexta, das 7h às 19h")
    doc.save(path)


# ---------- QUA-007 (texto) ----------

GLOSSARY = f"""{COMPANY}
QUA-007 — GLOSSÁRIO DA QUALIDADE
Versão 1.0 · Vigência 2026 · Termos usados nos procedimentos do Sistema de Gestão da Qualidade (SGQ)

5W2H — Ferramenta de plano de ação: o quê, por quê, onde, quando, quem, como e quanto custa. Usada nas ações corretivas (QUA-004).
FMEA — Análise de Modos de Falha e Efeitos (Failure Mode and Effects Analysis). Identifica falhas potenciais de produto ou processo e prioriza ações preventivas. Na ABC, o FMEA de cada processo é revisado a cada 12 meses ou sempre que houver mudança de processo.
IPQC — Inspeção em Processo: controle das características críticas ao longo das estações de fabricação (PRD-002).
IQC — Inspeção de Recebimento: verificação de matérias-primas e componentes antes da entrada no estoque.
IQF — Índice de Qualidade do Fornecedor, calculado semestralmente (COM-003).
Kaizen — Evento de melhoria contínua com equipe multifuncional, com duração padrão de 5 dias, focado em um único processo.
MSA — Análise do Sistema de Medição. Avalia se um instrumento mede de forma confiável. No estudo de R&R, até 10% é aceitável; entre 10% e 30%, aceitação condicional aprovada pela Qualidade; acima de 30%, o sistema de medição é reprovado.
NPS — Net Promoter Score, indicador de satisfação dos clientes (meta no QUA-001).
NQA — Nível de Qualidade Aceitável usado nos planos de amostragem (NBR 5426).
OQC — Inspeção Final: última verificação antes da expedição (PRD-004).
OTD — On Time Delivery: percentual de pedidos entregues no prazo.
Poka-Yoke — Dispositivo ou método à prova de erros, que impede ou sinaliza a falha no momento em que ela ocorreria.
PPAP — Processo de Aprovação de Peça de Produção (Production Part Approval Process). Submissão obrigatória do fornecedor antes do primeiro fornecimento de uma peça nova ou alterada; sem PPAP aprovado, o lote não é aceito no recebimento.
RNC — Registro de Não Conformidade (QUA-003).
SAM — Solicitação de Ação de Melhoria, registro que abre uma ação corretiva ou preventiva (QUA-004).
SGQ — Sistema de Gestão da Qualidade, certificado na norma ISO 9001.
"""


# ---------- PRD-005 (imagem: fluxograma) ----------

def make_prd005(path: Path):
    W, H = 1400, 1900
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    f_title, f_box, f_small = font(34, bold=True), font(26), font(22)

    d.text((W // 2, 50), "PRD-005 — Fluxograma de Liberação de Lote para Expedição", font=f_title, fill="black", anchor="mm")
    d.text((W // 2, 95), f"{COMPANY} · Versão 1.0 · Vigência 2026 · Complementa o PRD-004", font=f_small, fill="#444", anchor="mm")

    def box(cx, cy, text, w=620, h=110, fill="#e8f0fe"):
        d.rounded_rectangle((cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2), radius=18, fill=fill, outline="black", width=3)
        d.multiline_text((cx, cy), text, font=f_box, fill="black", anchor="mm", align="center", spacing=6)

    def arrow(x1, y1, x2, y2, label=None):
        d.line((x1, y1, x2, y2), fill="black", width=4)
        if y2 != y1:
            s = 1 if y2 > y1 else -1
            d.polygon([(x2, y2), (x2 - 12, y2 - 20 * s), (x2 + 12, y2 - 20 * s)], fill="black")
        else:
            s = 1 if x2 > x1 else -1
            d.polygon([(x2, y2), (x2 - 20 * s, y2 - 12), (x2 - 20 * s, y2 + 12)], fill="black")
        if label:
            d.text(((x1 + x2) // 2 + 14, (y1 + y2) // 2 - 4), label, font=f_box, fill="#b00020" if label == "Não" else "#0b6e2e", anchor="lm")

    L, R = 450, 1080
    box(L, 210, "1. Lote aprovado na Inspeção\nem Processo (IPQC)")
    arrow(L, 265, L, 330)
    box(L, 400, "2. Testes finais OQC: segurança\nelétrica, desempenho, estética")
    arrow(L, 455, L, 530)
    d.polygon([(L, 530), (L + 170, 630), (L, 730), (L - 170, 630)], fill="#fff4ce", outline="black", width=3)
    d.text((L, 630), "Aprovado?", font=f_box, fill="black", anchor="mm")
    arrow(L, 730, L, 820, "Sim")
    box(L, 890, "3. Embalagem e lacre verde\nde aprovação na caixa")
    arrow(L, 945, L, 1020)
    box(L, 1100, "4. Inspetor registra a liberação\nno ERP em até 2 horas\napós a aprovação", h=140)
    arrow(L, 1170, L, 1250)
    box(L, 1320, "5. Expedição autorizada:\nemissão da nota fiscal", fill="#e6f4ea")

    arrow(L + 170, 630, R - 230, 630, "Não")
    box(R, 630, "A. Etiqueta vermelha\n\"LOTE RETIDO — QUALIDADE\"", w=460, fill="#fde7e9")
    arrow(R, 685, R, 790)
    box(R, 860, "B. Reinspeção 100%\ne retrabalho", w=460, fill="#fde7e9")
    d.line((R, 915, R, 1000, R + 260, 1000, R + 260, 400, L + 310, 400), fill="black", width=4)
    d.polygon([(L + 310, 400), (L + 330, 388), (L + 330, 412)], fill="black")
    d.text((R + 140, 1030), "volta ao OQC", font=f_small, fill="#444", anchor="mm")

    d.rectangle((150, 1480, W - 150, 1640), outline="#b00020", width=3)
    d.multiline_text((W // 2, 1560), "Atenção: lote retido por mais de 48 horas deve ser\nescalado para o Gerente da Qualidade.",
                     font=f_box, fill="#b00020", anchor="mm", align="center", spacing=8)
    d.text((W // 2, 1820), "Documento controlado conforme QUA-002", font=f_small, fill="#666", anchor="mm")
    img.save(path)


# ---------- COM-005 (PDF digitalizado, sem camada de texto) ----------

def make_com005(path: Path):
    W, H = 1240, 1754  # A4 a 150 dpi
    img = Image.new("RGB", (W, H), "#fbfaf5")
    d = ImageDraw.Draw(img)
    f_title, f_text, f_small = font(32, bold=True), font(25), font(21)

    y = 90
    d.text((W // 2, y), COMPANY, font=f_title, fill="black", anchor="mm")
    y += 50
    d.text((W // 2, y), "COM-005 — CHECKLIST DE RECEBIMENTO DE MATERIAIS", font=f_title, fill="black", anchor="mm")
    y += 45
    d.text((W // 2, y), "Versão 1.0 · Vigência 2026 · Complementa o COM-001", font=f_small, fill="#333", anchor="mm")
    y += 70
    d.text((90, y), "Horário de recebimento no almoxarifado: segunda a sexta-feira, das 7h às 16h.", font=f_text, fill="black")
    y += 70

    items = [
        "Conferir a nota fiscal contra a Ordem de Compra (quantidade, valor e especificação).",
        "Tolerância de quantidade: aceitar divergência de até ±2% do pedido. Acima disso,\nrecusar a entrega ou consultar o comprador responsável.",
        "Inspecionar a embalagem: avarias, umidade e lacres violados.",
        "Materiais críticos: encaminhar à Inspeção de Recebimento (IQC, PRD-002) antes do aceite.",
        "Peça nova ou alterada: exigir o PPAP aprovado do fornecedor.",
        "Divergência ou avaria: registrar RNC em até 24 horas (QUA-003).",
        "Dar entrada do material no ERP no mesmo dia útil do recebimento.",
    ]
    for number, item in enumerate(items, start=1):
        d.rectangle((90, y + 2, 120, y + 32), outline="black", width=3)
        d.multiline_text((145, y), f"{number}. {item}", font=f_text, fill="black", spacing=8)
        y += 60 + 34 * item.count("\n")
    y += 60
    d.text((90, y), "Conferente: ______________________________     Data: ____/____/______", font=f_text, fill="black")
    d.text((W // 2, H - 80), "COM-005 Checklist de Recebimento — Página 1 de 1", font=f_small, fill="#333", anchor="mm")

    # aparência de digitalização: leve rotação, ruído e desfoque
    rng = random.Random(5)
    img = img.rotate(0.6, expand=False, fillcolor="#fbfaf5", resample=Image.BICUBIC)
    noise = ImageDraw.Draw(img)
    for _ in range(2500):
        x, yy = rng.randrange(W), rng.randrange(H)
        noise.point((x, yy), fill=(rng.randrange(150, 220),) * 3)
    img = img.filter(ImageFilter.GaussianBlur(0.6)).convert("L")

    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=80)
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4 em pontos
    page.insert_image(page.rect, stream=buffer.getvalue())
    doc.save(path)
    doc.close()


def main():
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    outputs = {
        "FIN-005 - Tabela de Limites de Reembolso.xlsx": make_fin005,
        "RH-006 - Apresentação de Integração.pptx": make_rh006,
        "TI-006 - Guia de Acesso Remoto VPN.docx": make_ti006,
        "QUA-007 - Glossário da Qualidade.txt": lambda p: p.write_text(GLOSSARY, encoding="utf-8"),
        "PRD-005 - Fluxograma de Liberação de Lote.png": make_prd005,
        "COM-005 - Checklist de Recebimento.pdf": make_com005,
    }
    for name, make in outputs.items():
        make(DOCS_DIR / name)
        print(f"gerado: {name}")


if __name__ == "__main__":
    sys.exit(main())
