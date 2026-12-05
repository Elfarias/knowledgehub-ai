"""Testes do LLM como juiz (evaluation/judge.py): prompt, leitura do JSON e métricas. Sem chamar LLM."""

import pytest

from evaluation.judge import build_judge_prompt, has_citation, parse_judgment, summarize_judgments


# ---------- has_citation ----------

@pytest.mark.parametrize("answer", [
    "O prazo é de 15 dias [COM-001 - Compras.pdf, Pág. 1].",
    "Conforme o RH-002, são 90 dias.",
    "Veja a página 3 do manual.",
    "Fonte: manual.pdf",
])
def test_has_citation_reconhece_formatos_de_fonte(answer):
    assert has_citation(answer)


def test_has_citation_sem_fonte():
    assert not has_citation("O prazo é de 15 dias.")
    assert not has_citation("")


# ---------- build_judge_prompt ----------

def test_prompt_do_juiz_traz_todas_as_partes(sample_chunks):
    prompt = build_judge_prompt("Quem pode?", "Após 90 dias.", sample_chunks, "Quem tem 90 dias.")
    for part in ("Quem pode?", "Após 90 dias.", "Quem tem 90 dias.", "RH-002 - Política de Home Office.pdf", "Elegibilidade"):
        assert part in prompt


def test_prompt_do_juiz_sem_contexto():
    assert "(nenhum trecho recuperado)" in build_judge_prompt("P?", "R.", [], "Não sei.")


# ---------- parse_judgment ----------

def test_parse_json_puro():
    j = parse_judgment('{"correcao": "correta", "fidelidade": "fiel", "recusou": false, "justificativa": "ok"}')
    assert j == {"correcao": "correta", "fidelidade": "fiel", "recusou": False, "justificativa": "ok"}


def test_parse_tolera_bloco_markdown_e_texto_em_volta():
    text = 'Segue a avaliação:\n```json\n{"correcao": "Parcial", "fidelidade": "INFIEL", "recusou": "false"}\n```'
    j = parse_judgment(text)
    assert (j["correcao"], j["fidelidade"], j["recusou"]) == ("parcial", "infiel", False)


def test_parse_recusou_como_texto():
    j = parse_judgment('{"correcao": "correta", "fidelidade": "fiel", "recusou": "true"}')
    assert j["recusou"] is True


@pytest.mark.parametrize("text", [
    "não sei avaliar",
    '{"correcao": "mais ou menos", "fidelidade": "fiel", "recusou": false}',
    '{"correcao": "correta", "fidelidade": "talvez", "recusou": false}',
])
def test_parse_rejeita_respostas_invalidas(text):
    with pytest.raises(ValueError):
        parse_judgment(text)


# ---------- summarize_judgments ----------

def result(category, correcao, fidelidade="fiel", recusou=False, cites=True):
    return {
        "category": category,
        "cites_source": cites,
        "judgment": {"correcao": correcao, "fidelidade": fidelidade, "recusou": recusou, "justificativa": ""},
    }


def test_resumo_separa_respondiveis_e_sem_resposta():
    results = [
        result("factual", "correta"),
        result("factual", "parcial", fidelidade="parcial", cites=False),
        result("codigo", "incorreta", recusou=True),
        result("sem_resposta", "correta", recusou=True),
        result("sem_resposta", "incorreta", fidelidade="infiel"),
        {"category": "factual", "error": "timeout"},
    ]
    s = summarize_judgments(results)

    assert s["avaliadas"] == 5 and s["erros"] == 1
    r = s["respondiveis"]
    assert r["n"] == 3
    assert r["corretas"] == pytest.approx(1 / 3, abs=1e-4)
    assert r["correcao_media"] == pytest.approx(0.5)  # (1 + 0.5 + 0) / 3
    assert r["fidelidade_media"] == pytest.approx(0.8333, abs=1e-4)
    assert r["recusas_indevidas"] == pytest.approx(1 / 3, abs=1e-4)
    assert r["citam_fonte"] == pytest.approx(2 / 3, abs=1e-4)
    assert set(s["por_categoria"]) == {"factual", "codigo"}

    u = s["sem_resposta"]
    assert u["n"] == 2
    assert u["recusas_corretas"] == pytest.approx(0.5)
    assert u["fidelidade_media"] == pytest.approx(0.5)


def test_resumo_vazio():
    s = summarize_judgments([])
    assert s["respondiveis"] == {"n": 0}
    assert s["sem_resposta"]["recusas_corretas"] is None


def test_resumo_mede_marcador_e_segunda_tentativa():
    def r(answer_found, recusou, expanded=False):
        item = result("factual", "correta", recusou=recusou)
        item.update(answer_found=answer_found, context_expanded=expanded)
        return item

    s = summarize_judgments([
        r(True, False),                  # respondeu e o juiz concorda
        r(False, True, expanded=True),   # marcou sem resposta, juiz concorda, 2ª tentativa não resolveu
        r(True, False, expanded=True),   # resgatada pela 2ª tentativa
        r(True, True),                   # recusou sem marcador: discordância
    ])
    assert s["deteccao_sem_resposta"] == pytest.approx(0.75)
    assert s["segundas_tentativas"] == 2
    assert s["resgatadas"] == 1


def test_resumo_sem_campos_da_fase_2_4():
    s = summarize_judgments([result("factual", "correta")])
    assert s["deteccao_sem_resposta"] is None
    assert s["segundas_tentativas"] == 0
