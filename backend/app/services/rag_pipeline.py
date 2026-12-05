"""
Pipeline RAG com fallback e autocorreção (Fase 2.4, *Corrective RAG*).

Fluxo de uma pergunta:

1. Busca os top_k trechos e pede a resposta ao LLM.
2. Se o LLM responder com o marcador [SEM_RESPOSTA], não desiste de imediato:
   a avaliação da Fase 2.3 mostrou que, quase sempre, o documento certo estava
   no contexto, mas o trecho com a resposta tinha ficado de fora (em 4º ou 5º
   lugar, ou cortado ao meio pelo chunking). Então tenta uma segunda vez com o
   contexto ampliado: mais trechos da busca e os vizinhos (trecho anterior e
   seguinte da mesma página) dos mais relevantes.
3. Se mesmo assim não houver resposta, devolve answer_found=False. A interface
   avisa o usuário, e a auditoria registra a pergunta como lacuna da base.

Por que não um limiar de score (o plano original): na Fase 2.1 vimos que as
faixas de score das perguntas com e sem resposta se sobrepõem, e na 2.3 que o
próprio LLM recusa corretamente as perguntas sem resposta. Quem decide se o
contexto responde à pergunta é o LLM, que lê o texto; o score só mede semelhança.
"""

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from app.services.llm_service import split_no_answer

logger = logging.getLogger(__name__)

NO_CONTEXT_ANSWER = (
    "Não possuo informações relevantes nos documentos internos para responder a esta solicitação."
)
RETRY_TOP_K = 10           # trechos da busca na segunda tentativa
NEIGHBORS_OF_TOP = 5       # quantos dos trechos mais relevantes ganham vizinhos
MAX_RETRY_CHUNKS = 15      # teto do contexto ampliado (~7.500 caracteres)

_CHUNK_ID_PATTERN = re.compile(r"^(?P<prefix>.+_p\d+_c)(?P<index>\d+)$")


def neighbor_ids(chunk_id: str) -> List[str]:
    """IDs do trecho anterior e do seguinte na mesma página ("X.pdf_p1_c3" -> c2 e c4)."""
    match = _CHUNK_ID_PATTERN.match(chunk_id)
    if not match:
        return []
    prefix, index = match["prefix"], int(match["index"])
    return [f"{prefix}{i}" for i in (index - 1, index + 1) if i >= 0]


@dataclass
class RAGResult:
    answer: str
    chunks: List[Dict[str, Any]] = field(default_factory=list)
    answer_found: bool = True
    context_expanded: bool = False  # houve segunda tentativa, com contexto ampliado?


class RAGPipeline:
    def __init__(self, retriever, store, llm, corrective: bool = True):
        self.retriever = retriever  # HybridRetriever ou ChromaManager
        self.store = store          # ChromaManager, para buscar vizinhos por ID
        self.llm = llm
        self.corrective = corrective

    def _generate(self, query: str, chunks: List[Dict[str, Any]]):
        return split_no_answer(self.llm.generate_answer(query, chunks))

    def expand_context(
        self, query: str, first_chunks: List[Dict[str, Any]], departments: Optional[Sequence[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Mais trechos da busca + vizinhos dos mais relevantes, sem repetição, cada vizinho logo após o seu trecho.
        Os vizinhos são da mesma página, então respeitam o filtro de departamento automaticamente.
        """
        retrieved = self.retriever.query_similarity(
            query, max(RETRY_TOP_K, len(first_chunks)), departments=departments)

        wanted = []
        for c in first_chunks[:NEIGHBORS_OF_TOP]:
            wanted.extend(neighbor_ids(c["id"]))
        neighbors = {c["id"]: c for c in self.store.get_chunks(list(dict.fromkeys(wanted)))}

        expanded, seen = [], set()

        def add(chunk):
            if chunk["id"] not in seen and len(expanded) < MAX_RETRY_CHUNKS:
                seen.add(chunk["id"])
                expanded.append(chunk)

        top_ids = {c["id"] for c in first_chunks[:NEIGHBORS_OF_TOP]}
        for chunk in retrieved:
            add(chunk)
            if chunk["id"] in top_ids:
                for nid in neighbor_ids(chunk["id"]):
                    if nid in neighbors:
                        add(neighbors[nid])
        return expanded

    def answer(self, query: str, top_k: int = 5, departments: Optional[Sequence[str]] = None) -> RAGResult:
        """`departments` restringe a busca a esses departamentos (Fase 2.6); None = toda a base."""
        chunks = self.retriever.query_similarity(query, top_k, departments=departments)
        if not chunks:
            return RAGResult(NO_CONTEXT_ANSWER, [], answer_found=False)

        found, text = self._generate(query, chunks)
        if found or not self.corrective:
            return RAGResult(text, chunks, answer_found=found)

        expanded = self.expand_context(query, chunks, departments)
        if not {c["id"] for c in expanded} - {c["id"] for c in chunks}:
            return RAGResult(text, chunks, answer_found=False)  # nada novo para mostrar ao LLM

        logger.info("Sem resposta com %d trechos; nova tentativa com %d.", len(chunks), len(expanded))
        found, retry_text = self._generate(query, expanded)
        if found:
            return RAGResult(retry_text, expanded, answer_found=True, context_expanded=True)
        # Continua sem resposta: devolve o texto da 1ª tentativa, escrito a partir dos
        # mesmos trechos que serão mostrados como fontes. O da 2ª tentativa citaria
        # trechos (dos 15) que o usuário não vê (a avaliação da 2.4 pegou exatamente isso).
        return RAGResult(text, chunks, answer_found=False, context_expanded=True)
