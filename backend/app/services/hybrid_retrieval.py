"""
Busca híbrida: densa (embeddings no ChromaDB) + esparsa (BM25), unidas por
Reciprocal Rank Fusion (RRF).

Por que RRF: os scores das duas buscas não são comparáveis (similaridade cosseno
fica entre 0 e 1; o score BM25 não tem teto). O RRF ignora os valores e usa só a
posição de cada chunk em cada ranking:

    RRF(chunk) = soma, sobre os rankings, de 1 / (k + posição)

Um chunk bem colocado nas duas listas sobe; um que aparece em só uma delas ainda
pode entrar no resultado se estiver no topo dela. O k (60, valor do artigo
original) suaviza a diferença entre as primeiras posições.
"""

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.services.bm25_service import BM25Index

logger = logging.getLogger(__name__)

RRF_K = 60
CANDIDATES_PER_RETRIEVER = 20


def reciprocal_rank_fusion(rankings: Sequence[Sequence[str]], k: int = RRF_K) -> List[Tuple[str, float]]:
    """Funde rankings de IDs (cada um do mais para o menos relevante). Devolve [(id, score_rrf)] em ordem decrescente."""
    scores: Dict[str, float] = {}
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + position)
    # empate: mantém a ordem de primeira aparição (sorted é estável), o que favorece a busca densa
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)


class HybridRetriever:
    """
    Mesma interface do ChromaManager para consulta (`query_similarity`), então a API
    e o script de avaliação trocam um pelo outro sem mudar mais nada.

    Cada chunk devolvido mantém "distance" (distância cosseno à pergunta, também para
    os que só o BM25 encontrou), usada como score das fontes, e ganha "rrf_score",
    "dense_rank" e "sparse_rank" para diagnóstico.
    """

    def __init__(self, store, candidates: int = CANDIDATES_PER_RETRIEVER, rrf_k: int = RRF_K):
        self.store = store
        self.candidates = candidates
        self.rrf_k = rrf_k
        self._bm25: Optional[BM25Index] = None

    @property
    def bm25(self) -> BM25Index:
        # Montado na primeira consulta: a API pode subir antes da ingestão.
        if self._bm25 is None:
            self.refresh()
        return self._bm25

    def refresh(self) -> None:
        """Remonta o índice BM25 a partir do ChromaDB (chamar depois de reindexar os documentos)."""
        self._bm25 = BM25Index(self.store.get_all_chunks())
        logger.info("Índice BM25 montado com %d chunks.", len(self._bm25))

    def query_similarity(
        self, query_text: str, n_results: int = 3, departments: Optional[Sequence[str]] = None,
    ) -> List[Dict[str, Any]]:
        pool = max(self.candidates, n_results)
        query_embedding = self.store.embed_query(query_text)

        # o filtro por departamento vale para as duas buscas, antes da fusão
        dense = self.store.query_by_embedding(query_embedding, pool, departments)
        sparse = self.bm25.search(query_text, pool, departments)

        dense_rank = {c["id"]: pos for pos, c in enumerate(dense, start=1)}
        sparse_rank = {c["id"]: pos for pos, (c, _score) in enumerate(sparse, start=1)}
        by_id = {c["id"]: c for c, _score in sparse}
        by_id.update({c["id"]: c for c in dense})

        fused = reciprocal_rank_fusion([list(dense_rank), list(sparse_rank)], k=self.rrf_k)[:n_results]

        missing = [cid for cid, _ in fused if by_id[cid].get("distance") is None]
        distances = self.store.distances_for_ids(query_embedding, missing)

        results = []
        for chunk_id, rrf_score in fused:
            chunk = by_id[chunk_id]
            results.append({
                "id": chunk_id,
                "text": chunk["text"],
                "metadata": chunk["metadata"],
                "distance": chunk.get("distance", distances.get(chunk_id)),
                "rrf_score": round(rrf_score, 6),
                "dense_rank": dense_rank.get(chunk_id),
                "sparse_rank": sparse_rank.get(chunk_id),
            })
        return results
