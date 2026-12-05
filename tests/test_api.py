"""
Testes da API FastAPI.

O TestClient é usado sem `with`, então o lifespan (que carregaria o modelo de
embeddings e o ChromaDB reais) não roda: os dublês são colocados em app.state.
"""

import pytest
from fastapi.testclient import TestClient

from app import main
from app.core.database import get_db
from app.modules.chat.models import QueryLogModel
from app.services.rag_pipeline import NO_CONTEXT_ANSWER
from conftest import FakeLLM, FakeSession, FakeVectorStore, make_chunk


@pytest.fixture
def session():
    return FakeSession()


@pytest.fixture
def make_client(session):
    def _make(chunks=None, llm=None):
        main.app.state.vector_store = FakeVectorStore(chunks)
        main.app.state.retriever = main.app.state.vector_store
        main.app.state.llm = llm or FakeLLM()

        async def override_get_db():
            yield session

        main.app.dependency_overrides[get_db] = override_get_db
        return TestClient(main.app, raise_server_exceptions=False)

    yield _make
    main.app.dependency_overrides.clear()


# ---------- build_sources ----------

def test_build_sources_remove_paginas_repetidas_e_mantem_ordem(sample_chunks):
    sources = main.build_sources(sample_chunks)

    assert [(s["source"], s["page"]) for s in sources] == [
        ("RH-002 - Política de Home Office.pdf", 1),
        ("RH-001 - Manual do Colaborador.pdf", 2),
    ]
    # da página repetida fica o trecho mais relevante (o primeiro)
    assert sources[0]["excerpt"].startswith("Elegibilidade")
    assert sources[0]["score"] == pytest.approx(0.88)


def test_build_sources_corta_trechos_longos():
    sources = main.build_sources([make_chunk("X.pdf", 1, "a" * 1000)])
    assert len(sources[0]["excerpt"]) == main.EXCERPT_MAX_CHARS + 1  # +1 pelo "…"
    assert sources[0]["excerpt"].endswith("…")


# ---------- endpoints ----------

def test_health(make_client, sample_chunks):
    response = make_client(sample_chunks).get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["documents_indexed"] == 3
    assert body["llm_provider"] == FakeLLM.provider_label
    assert body["retrieval_mode"] in ("dense", "hybrid")


def test_cabecalhos_de_seguranca(make_client):
    headers = make_client().get("/").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"


def test_query_responde_com_fontes_e_grava_auditoria(make_client, sample_chunks, session):
    llm = FakeLLM()
    client = make_client(sample_chunks, llm)

    response = client.post("/api/v1/query", json={"query": "Quem pode fazer home office?", "top_k": 3})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == llm.answer
    assert body["answer_found"] is True
    assert body["context_expanded"] is False
    assert len(body["sources"]) == 2
    assert set(body["sources"][0]) == {"source", "page", "excerpt", "score"}

    # o LLM recebeu a pergunta e os chunks recuperados
    assert llm.calls[0][0] == "Quem pode fazer home office?"
    assert len(llm.calls[0][1]) == 3

    # auditoria gravada
    assert session.commits == 1
    log = session.added[0]
    assert isinstance(log, QueryLogModel)
    assert log.query == "Quem pode fazer home office?"
    assert log.answer == llm.answer
    assert log.sources == body["sources"]
    assert log.answer_found is True


def test_query_repassa_top_k_para_a_busca(make_client, sample_chunks):
    client = make_client(sample_chunks)
    client.post("/api/v1/query", json={"query": "pergunta", "top_k": 7})
    assert main.app.state.vector_store.calls == [("pergunta", 7)]


def test_query_usa_top_k_5_por_padrao(make_client, sample_chunks):
    # valor escolhido pela avaliação com LLM como juiz (Fase 2.3)
    client = make_client(sample_chunks)
    client.post("/api/v1/query", json={"query": "pergunta"})
    assert main.app.state.vector_store.calls == [("pergunta", 5)]


def test_query_sem_contexto_nao_chama_o_llm(make_client, session):
    llm = FakeLLM()
    response = make_client(chunks=[], llm=llm).post("/api/v1/query", json={"query": "algo"})

    assert response.status_code == 200
    assert response.json() == {"query": "algo", "answer": NO_CONTEXT_ANSWER, "sources": [],
                               "answer_found": False, "context_expanded": False, "departments": None}
    assert llm.calls == []
    assert session.commits == 1  # mesmo sem resposta, a consulta é auditada
    assert session.added[0].answer_found is False


def test_query_sem_resposta_remove_marcador_e_sinaliza(make_client, sample_chunks, session):
    llm = FakeLLM(answer="[SEM_RESPOSTA] Não possuo essa informação nos documentos internos.")
    response = make_client(sample_chunks, llm).post("/api/v1/query", json={"query": "Qual o valor do VR?"})

    body = response.json()
    assert body["answer"] == "Não possuo essa informação nos documentos internos."
    assert body["answer_found"] is False
    assert session.added[0].answer_found is False  # lacuna registrada na auditoria


@pytest.mark.parametrize("payload", [
    {"query": "a"},                        # pergunta curta demais
    {"query": "x" * 2001},                 # longa demais
    {"query": "pergunta", "top_k": 0},     # top_k fora do intervalo
    {"query": "pergunta", "top_k": 21},
    {"query": "pergunta", "departments": ["MARKETING"]},  # departamento inexistente
    {},                                    # sem pergunta
])
def test_query_valida_entrada(make_client, payload):
    assert make_client().post("/api/v1/query", json=payload).status_code == 422


# ---------- filtro por departamento (Fase 2.6) ----------

def test_query_sem_filtro_busca_na_base_toda(make_client, sample_chunks, session):
    body = make_client(sample_chunks).post("/api/v1/query", json={"query": "pergunta"}).json()
    assert main.app.state.vector_store.department_calls == [None]
    assert body["departments"] is None
    assert session.added[0].departments is None


def test_query_com_filtro_restringe_fontes_e_audita(make_client, sample_chunks, session):
    llm = FakeLLM()
    response = make_client(sample_chunks, llm).post(
        "/api/v1/query", json={"query": "Quantos períodos de férias?", "departments": [" rh ", "RH"]})

    body = response.json()
    assert response.status_code == 200
    assert body["departments"] == ["RH"]  # normalizado: maiúsculas, sem espaços, sem repetição
    assert main.app.state.vector_store.department_calls == [["RH"]]
    assert all(s["source"].startswith("RH-") for s in body["sources"])
    assert session.added[0].departments == ["RH"]


def test_query_com_lista_vazia_equivale_a_sem_filtro(make_client, sample_chunks):
    body = make_client(sample_chunks).post("/api/v1/query", json={"query": "pergunta", "departments": []}).json()
    assert body["departments"] is None
    assert main.app.state.vector_store.department_calls == [None]


def test_query_filtro_sem_documentos_nao_chama_o_llm(make_client, sample_chunks):
    llm = FakeLLM()
    body = make_client(sample_chunks, llm).post(
        "/api/v1/query", json={"query": "pergunta", "departments": ["TI"]}).json()
    assert body["answer_found"] is False
    assert body["sources"] == []
    assert llm.calls == []


def test_lista_departamentos(make_client, sample_chunks):
    response = make_client(sample_chunks).get("/api/v1/departments")
    assert response.status_code == 200
    assert response.json() == [{"code": "RH", "name": "Recursos Humanos", "documents": 2}]


def test_falha_no_llm_retorna_500_sem_vazar_detalhes(make_client, sample_chunks, session):
    llm = FakeLLM(error=RuntimeError("segredo interno: chave inválida"))
    response = make_client(sample_chunks, llm).post("/api/v1/query", json={"query": "pergunta"})

    assert response.status_code == 500
    assert "segredo" not in response.text
    assert session.commits == 0


def test_debug_bloqueado_fora_de_desenvolvimento(make_client, monkeypatch):
    monkeypatch.setattr(main.settings, "environment", "production")
    assert make_client().get("/api/v1/debug/chroma").status_code == 403
