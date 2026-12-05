"""Testes do fallback e da autocorreção (Fase 2.4): marcador [SEM_RESPOSTA] e RAGPipeline."""

import pytest

from app.services.llm_service import NO_ANSWER_MARKER, SYSTEM_PROMPT, split_no_answer
from app.services.rag_pipeline import NO_CONTEXT_ANSWER, RAGPipeline, neighbor_ids

# ---------- split_no_answer ----------


@pytest.mark.parametrize("text", [
    "[SEM_RESPOSTA] Não possuo essa informação.",
    "**[SEM_RESPOSTA]** Não possuo essa informação.",
    "  [sem resposta]: Não possuo essa informação.",
    "[SEM_RESPOSTA]\n\nNão possuo essa informação.",
])
def test_split_reconhece_o_marcador(text):
    assert split_no_answer(text) == (False, "Não possuo essa informação.")


def test_split_resposta_normal():
    assert split_no_answer("  O prazo é de 15 dias.  ") == (True, "O prazo é de 15 dias.")


def test_split_so_considera_marcador_no_inicio():
    found, text = split_no_answer("O prazo é de 15 dias. [SEM_RESPOSTA]")
    assert found is True


def test_prompt_do_sistema_instrui_o_marcador():
    assert NO_ANSWER_MARKER in SYSTEM_PROMPT
    assert "{NO_ANSWER_MARKER}" not in SYSTEM_PROMPT


# ---------- neighbor_ids ----------

def test_vizinhos_na_mesma_pagina():
    assert neighbor_ids("QUA-001 - Manual.pdf_p1_c3") == ["QUA-001 - Manual.pdf_p1_c2", "QUA-001 - Manual.pdf_p1_c4"]


def test_vizinhos_do_primeiro_trecho_e_id_fora_do_padrao():
    assert neighbor_ids("X.pdf_p2_c0") == ["X.pdf_p2_c1"]
    assert neighbor_ids("id-qualquer") == []


# ---------- RAGPipeline ----------

def chunk(cid, text="..."):
    return {"id": cid, "text": text, "metadata": {"source": cid.split("_p")[0], "page": 1}, "distance": 0.2}


class FakeRetriever:
    def __init__(self, ranking):
        self.ranking = ranking
        self.calls = []

    def query_similarity(self, query, n_results=3, departments=None):
        self.calls.append(n_results)
        self.departments = departments
        return self.ranking[:n_results]


class FakeStore:
    def __init__(self, chunks):
        self.by_id = {c["id"]: c for c in chunks}

    def get_chunks(self, ids):
        return [self.by_id[i] for i in ids if i in self.by_id]


class ScriptedLLM:
    """Devolve as respostas na ordem dada e guarda os contextos recebidos."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.contexts = []

    def generate_answer(self, query, chunks):
        self.contexts.append([c["id"] for c in chunks])
        return self.answers.pop(0)


# Ranking: o trecho com a resposta (A_p1_c4) está em 6º, fora do top_k=5,
# e é vizinho do 1º colocado (A_p1_c3), como a tabela do NPS na Fase 2.3.
RANKING = [chunk(c) for c in ("A.pdf_p1_c3", "B.pdf_p1_c0", "C.pdf_p1_c0", "D.pdf_p1_c0", "E.pdf_p1_c0", "F.pdf_p1_c0")]
ANSWER_CHUNK = chunk("A.pdf_p1_c4", "Índice de Satisfação (NPS) ≥ 85%")


@pytest.fixture
def store():
    return FakeStore(RANKING + [ANSWER_CHUNK, chunk("A.pdf_p1_c2")])


def test_resposta_na_primeira_tentativa_nao_amplia(store):
    llm = ScriptedLLM("A meta é 85% [A.pdf, Pág. 1].")
    result = RAGPipeline(FakeRetriever(RANKING), store, llm).answer("meta NPS?", top_k=5)

    assert result.answer_found is True
    assert result.context_expanded is False
    assert len(llm.contexts) == 1
    assert len(result.chunks) == 5


def test_sem_resposta_tenta_de_novo_com_vizinhos_e_mais_trechos(store):
    llm = ScriptedLLM(f"{NO_ANSWER_MARKER} Não encontrei.", "A meta é NPS ≥ 85% [A.pdf, Pág. 1].")
    retriever = FakeRetriever(RANKING)
    result = RAGPipeline(retriever, store, llm).answer("meta NPS?", top_k=5)

    assert result.answer_found is True
    assert result.context_expanded is True
    assert result.answer == "A meta é NPS ≥ 85% [A.pdf, Pág. 1]."
    second_context = llm.contexts[1]
    # vizinhos entram logo depois do trecho de origem
    assert second_context[:3] == ["A.pdf_p1_c3", "A.pdf_p1_c2", "A.pdf_p1_c4"]
    assert "F.pdf_p1_c0" in second_context  # mais trechos da busca
    assert result.chunks[0]["id"] == "A.pdf_p1_c3"  # fontes = contexto ampliado


def test_sem_resposta_nas_duas_tentativas(store):
    llm = ScriptedLLM(f"{NO_ANSWER_MARKER} Não encontrei.", f"{NO_ANSWER_MARKER} Os documentos não tratam disso.")
    result = RAGPipeline(FakeRetriever(RANKING), store, llm).answer("cotação do dólar?", top_k=5)

    assert result.answer_found is False
    assert result.context_expanded is True
    # texto e fontes da 1ª tentativa: a resposta só cita o que o usuário vê nas fontes
    assert result.answer == "Não encontrei."
    assert len(result.chunks) == 5


def test_sem_autocorrecao_nao_tenta_de_novo(store):
    llm = ScriptedLLM(f"{NO_ANSWER_MARKER} Não encontrei.")
    result = RAGPipeline(FakeRetriever(RANKING), store, llm, corrective=False).answer("meta NPS?", top_k=5)

    assert result.answer_found is False
    assert result.context_expanded is False
    assert len(llm.contexts) == 1


def test_nao_repete_se_o_contexto_ampliado_nao_traz_nada_novo():
    ranking = RANKING[:2]
    llm = ScriptedLLM(f"{NO_ANSWER_MARKER} Não encontrei.")
    result = RAGPipeline(FakeRetriever(ranking), FakeStore(ranking), llm).answer("algo", top_k=5)

    assert result.answer_found is False
    assert result.context_expanded is False
    assert len(llm.contexts) == 1


def test_contexto_ampliado_tem_teto(store):
    many = [chunk(f"Z{i}.pdf_p1_c0") for i in range(30)]
    llm = ScriptedLLM(f"{NO_ANSWER_MARKER} Não.", "Achei.")
    pipeline = RAGPipeline(FakeRetriever(many), FakeStore(many), llm)
    pipeline.answer("algo", top_k=5)
    assert len(llm.contexts[1]) <= 15


def test_filtro_de_departamento_chega_as_duas_buscas(store):
    llm = ScriptedLLM(f"{NO_ANSWER_MARKER} Não encontrei.", "Achei.")
    retriever = FakeRetriever(RANKING)
    RAGPipeline(retriever, store, llm).answer("meta NPS?", top_k=5, departments=["QUA"])
    # a segunda tentativa (contexto ampliado) também respeita o filtro
    assert retriever.calls == [5, 10]
    assert retriever.departments == ["QUA"]


def test_busca_vazia_nao_chama_o_llm():
    llm = ScriptedLLM()
    result = RAGPipeline(FakeRetriever([]), FakeStore([]), llm).answer("algo")

    assert result.answer == NO_CONTEXT_ANSWER
    assert result.answer_found is False
    assert llm.contexts == []
