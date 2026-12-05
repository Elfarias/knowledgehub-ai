"""
Busca esparsa (palavras-chave) com BM25.

Embeddings capturam o sentido, mas lidam mal com termos exatos: siglas (NPS, LGPD),
códigos de documento (RH-002) e números. O BM25 pontua cada chunk pela frequência
dos termos da pergunta, ponderada pela raridade do termo no acervo, e cobre
justamente essa lacuna. A fusão com a busca densa fica em hybrid_retrieval.py.

O índice vive em memória e é montado a partir dos chunks já gravados no ChromaDB:
com algumas centenas de chunks isso leva milissegundos e evita um segundo
armazenamento para manter sincronizado.
"""

import re
import unicodedata
from typing import Any, Dict, List, Optional, Sequence, Tuple

from rank_bm25 import BM25Okapi

# Palavras muito frequentes que não ajudam a distinguir um chunk de outro.
# Já sem acento, porque a tokenização remove os acentos antes de comparar.
STOPWORDS = frozenset("""
a ao aos as ate com como da das de dela dele do dos e ela ele em entre era essa esse
esta este eu foi ha isso isto ja la lhe mais mas me meu minha na nas nem no nos o os
ou para pela pelas pelo pelos por qual quais quando que quem se sem ser seu sua sao
tem um uma umas uns voce voces nao sim sobre ter pode posso devo deve preciso
""".split())

_TOKEN_PATTERN = re.compile(r"\w+")


def strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def tokenize(text: str) -> List[str]:
    """Minúsculas, sem acentos e sem stopwords. "Política de Férias (RH-001)" -> ["politica", "ferias", "rh", "001"]."""
    tokens = _TOKEN_PATTERN.findall(strip_accents(text.lower()))
    return [t for t in tokens if t not in STOPWORDS]


class BM25Index:
    """Índice BM25 sobre chunks no formato {"id", "text", "metadata"}."""

    def __init__(self, chunks: List[Dict[str, Any]]):
        self.chunks = list(chunks)
        # O título do documento entra no texto indexado: perguntas costumam citar
        # o assunto ("política de viagens") e não só o conteúdo do trecho.
        corpus = [tokenize(f"{c['metadata'].get('doc_title', '')} {c['text']}") for c in self.chunks]
        # BM25Okapi não aceita corpus vazio
        self._bm25 = BM25Okapi(corpus) if corpus else None

    def __len__(self) -> int:
        return len(self.chunks)

    def search(
        self, query: str, top_k: int = 10, departments: Optional[Sequence[str]] = None,
    ) -> List[Tuple[Dict[str, Any], float]]:
        """
        Devolve até top_k pares (chunk, score), do maior para o menor score. Ignora score zero.
        Com `departments`, só considera chunks desses departamentos.
        """
        query_tokens = tokenize(query)
        if self._bm25 is None or not query_tokens:
            return []

        scores = self._bm25.get_scores(query_tokens)
        candidates = range(len(scores))
        if departments:
            # As estatísticas do BM25 (raridade de cada termo) continuam sendo as do acervo
            # inteiro; o filtro só decide quais chunks podem entrar no resultado.
            allowed = set(departments)
            candidates = [i for i in candidates if self.chunks[i]["metadata"].get("department") in allowed]
        ranked = sorted(candidates, key=lambda i: scores[i], reverse=True)[:top_k]
        return [(self.chunks[i], float(scores[i])) for i in ranked if scores[i] > 0]
