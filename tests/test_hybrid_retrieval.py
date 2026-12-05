"""Testes da busca esparsa (BM25), da fusão RRF e do HybridRetriever."""

import pytest

from app.services.bm25_service import BM25Index, tokenize
from app.services.hybrid_retrieval import HybridRetriever, reciprocal_rank_fusion


def chunk(chunk_id, text, doc_title=""):
    return {"id": chunk_id, "text": text, "metadata": {"source": f"{chunk_id}.pdf", "doc_title": doc_title}}


CORPUS = [
    chunk("qualidade", "A meta de NPS para 2025 é 75 pontos.", "Política da Qualidade"),
    chunk("ferias", "As férias podem ser divididas em até três períodos.", "Manual do Colaborador"),
    chunk("homeoffice", "O home office exige 90 dias de experiência.", "Política de Home Office"),
    chunk("viagens", "Diárias de viagem são reembolsadas mediante nota fiscal.", "Política de Viagens"),
]


# ---------- tokenize ----------

def test_tokenize_minusculas_sem_acento_e_sem_stopwords():
    assert tokenize("Política de Férias (RH-001)") == ["politica", "ferias", "rh", "001"]


def test_tokenize_pergunta_so_com_stopwords_fica_vazia():
    assert tokenize("o que é de para") == []


# ---------- BM25Index ----------

def test_bm25_acha_sigla_exata():
    results = BM25Index(CORPUS).search("Qual é a meta de NPS?", top_k=3)
    assert results[0][0]["id"] == "qualidade"


def test_bm25_ignora_acentos_na_pergunta():
    results = BM25Index(CORPUS).search("ferias divididas", top_k=3)
    assert results[0][0]["id"] == "ferias"


def test_bm25_usa_titulo_do_documento():
    # "reembolso" não aparece no texto, mas "viagens" está no título
    results = BM25Index(CORPUS).search("política de viagens", top_k=3)
    assert results[0][0]["id"] == "viagens"


def test_bm25_descarta_chunks_com_score_zero():
    results = BM25Index(CORPUS).search("NPS", top_k=10)
    assert [c["id"] for c, _ in results] == ["qualidade"]


def test_bm25_corpus_ou_pergunta_vazios():
    assert BM25Index([]).search("NPS") == []
    assert BM25Index(CORPUS).search("de o a") == []


# ---------- reciprocal_rank_fusion ----------

def test_rrf_premia_quem_aparece_bem_nas_duas_listas():
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["b", "c", "a"]], k=60)
    assert [cid for cid, _ in fused][0] == "b"


def test_rrf_formula():
    fused = dict(reciprocal_rank_fusion([["a", "b"], ["b"]], k=60))
    assert fused["a"] == pytest.approx(1 / 61)
    assert fused["b"] == pytest.approx(1 / 62 + 1 / 61)


def test_rrf_inclui_itens_de_uma_lista_so():
    fused = reciprocal_rank_fusion([["a"], ["z"]])
    assert {cid for cid, _ in fused} == {"a", "z"}


# ---------- HybridRetriever ----------

class FakeDenseStore:
    """Imita o ChromaManager no que o HybridRetriever usa, com um ranking denso fixo."""

    def __init__(self, chunks, dense_order, distances):
        self.chunks = {c["id"]: c for c in chunks}
        self.dense_order = dense_order
        self.distances = distances
        self.get_all_calls = 0

    def embed_query(self, query_text):
        return [1.0]

    def get_all_chunks(self):
        self.get_all_calls += 1
        return list(self.chunks.values())

    def query_by_embedding(self, query_embedding, n_results=3):
        return [{**self.chunks[cid], "distance": self.distances[cid]} for cid in self.dense_order[:n_results]]

    def distances_for_ids(self, query_embedding, ids):
        return {cid: self.distances[cid] for cid in ids}


@pytest.fixture
def store():
    # A busca densa erra a sigla: põe "qualidade" só em 4º lugar.
    return FakeDenseStore(
        CORPUS,
        dense_order=["homeoffice", "ferias", "viagens", "qualidade"],
        distances={"homeoffice": 0.15, "ferias": 0.16, "viagens": 0.17, "qualidade": 0.18},
    )


def test_hibrida_corrige_ranking_denso_com_bm25(store):
    results = HybridRetriever(store, candidates=4).query_similarity("meta de NPS", n_results=2)
    assert results[0]["id"] == "qualidade"
    assert results[0]["dense_rank"] == 4
    assert results[0]["sparse_rank"] == 1


def test_hibrida_mantem_formato_do_chroma_manager(store):
    results = HybridRetriever(store, candidates=4).query_similarity("meta de NPS", n_results=3)
    assert len(results) == 3
    for r in results:
        assert {"id", "text", "metadata", "distance", "rrf_score"} <= r.keys()
        assert r["distance"] is not None


def test_hibrida_calcula_distancia_de_chunk_que_so_o_bm25_achou(store):
    # com só 1 candidato denso, "qualidade" vem apenas do BM25
    results = HybridRetriever(store, candidates=1).query_similarity("meta de NPS", n_results=2)
    found = {r["id"]: r for r in results}
    assert found["qualidade"]["dense_rank"] is None
    assert found["qualidade"]["distance"] == pytest.approx(0.18)


def test_hibrida_monta_bm25_uma_vez_e_refresh_remonta(store):
    retriever = HybridRetriever(store)
    retriever.query_similarity("NPS")
    retriever.query_similarity("férias")
    assert store.get_all_calls == 1

    retriever.refresh()
    assert store.get_all_calls == 2
