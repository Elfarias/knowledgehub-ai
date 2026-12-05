"""Testes do gold dataset e das métricas de recuperação."""

import pytest

from app.core.config import settings
from app.services.parsers import SUPPORTED_EXTENSIONS
from app.services.pdf_processor import parse_document_name
from evaluation.metrics import first_relevant_rank, load_dataset, summarize_ranks


# ---------- gold dataset ----------

def test_gold_dataset_e_valido():
    questions = load_dataset()
    assert len(questions) >= 30
    assert any(q["category"] == "sem_resposta" for q in questions)


def test_documentos_esperados_existem_no_repositorio():
    """Evita gabaritos apontando para documentos renomeados ou removidos."""
    existing = {parse_document_name(p.name).doc_code for p in settings.docs_dir.iterdir()
                if p.suffix.lower() in SUPPORTED_EXTENSIONS}
    for q in load_dataset():
        missing = set(q["expected_doc_codes"]) - existing
        assert not missing, f"{q['id']}: documentos inexistentes {missing}"


def test_dataset_cobre_todos_os_departamentos():
    covered = {code.split("-")[0] for q in load_dataset() for code in q["expected_doc_codes"]}
    assert covered >= {"COM", "FIN", "JUR", "PRD", "QUA", "RH", "TI"}


def test_load_dataset_rejeita_ids_duplicados(tmp_path):
    path = tmp_path / "d.json"
    path.write_text('{"questions": ['
                    '{"id": "a", "category": "factual", "question": "?", "expected_answer": "", "expected_doc_codes": ["X-001"]},'
                    '{"id": "a", "category": "factual", "question": "?", "expected_answer": "", "expected_doc_codes": ["X-001"]}'
                    ']}', encoding="utf-8")
    with pytest.raises(ValueError, match="duplicados"):
        load_dataset(path)


def test_load_dataset_exige_documentos_so_nas_respondiveis(tmp_path):
    path = tmp_path / "d.json"
    path.write_text('{"questions": [{"id": "a", "category": "sem_resposta", "question": "?", '
                    '"expected_answer": "", "expected_doc_codes": ["X-001"]}]}', encoding="utf-8")
    with pytest.raises(ValueError, match="expected_doc_codes"):
        load_dataset(path)


# ---------- métricas ----------

def test_first_relevant_rank():
    retrieved = ["FIN-001", "RH-002", "RH-002", "TI-001"]
    assert first_relevant_rank(retrieved, ["RH-002"]) == 2
    assert first_relevant_rank(retrieved, ["TI-001", "RH-002"]) == 2  # qualquer esperado vale
    assert first_relevant_rank(retrieved, ["FIN-001"]) == 1
    assert first_relevant_rank(retrieved, ["QUA-001"]) is None


def test_summarize_ranks():
    summary = summarize_ranks([1, 2, None, 4])
    assert summary["hit@1"] == 0.25
    assert summary["hit@3"] == 0.5
    assert summary["hit@5"] == 0.75
    assert summary["mrr"] == pytest.approx((1 + 0.5 + 0 + 0.25) / 4, abs=1e-4)
    assert summary["n"] == 4


def test_summarize_ranks_vazio():
    assert summarize_ranks([])["n"] == 0


def test_dataset_cobre_os_novos_formatos():
    """Cada formato da Fase 2.5 tem ao menos uma pergunta cuja resposta só existe nele."""
    by_code = {parse_document_name(p.name).doc_code: p.suffix.lower() for p in settings.docs_dir.iterdir()}
    formats = {by_code[c] for q in load_dataset() if q["category"] == "multiformato" for c in q["expected_doc_codes"]}
    assert formats >= {".xlsx", ".pptx", ".docx", ".txt", ".png", ".pdf"}
