"""Testes do LLMService sem chamar a API real."""

from types import SimpleNamespace

import pytest

from app.services import llm_service
from app.services.llm_service import LLMService


def test_sem_chave_levanta_erro_claro(monkeypatch):
    monkeypatch.setattr(llm_service.settings, "llm_api_key", "")
    with pytest.raises(ValueError, match="LLM_API_KEY"):
        LLMService()


def test_prompt_inclui_fontes_paginas_e_pergunta(sample_chunks):
    prompt = LLMService.build_user_prompt("Quem pode fazer home office?", sample_chunks[:1])

    assert "DOCUMENTO [1]" in prompt
    assert "Fonte: RH-002 - Política de Home Office.pdf (Página 1)" in prompt
    assert "período de experiência de 90 dias" in prompt
    assert prompt.rstrip().endswith("RESPOSTA FUNDAMENTADA:")
    assert "Quem pode fazer home office?" in prompt


def test_generate_answer_envia_system_prompt_e_devolve_texto(sample_chunks):
    service = LLMService(api_key="chave-falsa", base_url="http://fake/v1", model_name="modelo-x")

    captured = {}

    def fake_create(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Resposta."))])

    service.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create)))

    assert service.generate_answer("Pergunta?", sample_chunks) == "Resposta."
    assert captured["model"] == "modelo-x"
    assert [m["role"] for m in captured["messages"]] == ["system", "user"]
    assert "APENAS" in captured["messages"][0]["content"]
    assert service.provider_label == "modelo-x @ http://fake/v1"
