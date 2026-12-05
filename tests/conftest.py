"""
Fixtures compartilhadas.

Os testes não carregam o modelo de embeddings, não acessam o ChromaDB real,
não chamam o LLM e não precisam do PostgreSQL: tudo isso é substituído por
dublês simples. Assim a suíte roda em segundos, inclusive no GitHub Actions.
"""

from typing import Any, Dict, List

import pytest


class FakeVectorStore:
    """Imita o ChromaManager: devolve chunks pré-definidos."""

    def __init__(self, chunks: List[Dict[str, Any]] | None = None):
        self.chunks = chunks or []
        self.calls: List[tuple] = []
        self.department_calls: List[Any] = []

    def query_similarity(self, query_text: str, n_results: int = 3, departments=None):
        self.calls.append((query_text, n_results))
        self.department_calls.append(departments)
        chunks = self.chunks
        if departments:
            chunks = [c for c in chunks if c["metadata"].get("department") in departments]
        return chunks[:n_results]

    def departments(self):
        docs: Dict[str, set] = {}
        for c in self.chunks:
            docs.setdefault(c["metadata"].get("department", "OUTROS"), set()).add(c["metadata"]["source"])
        return {d: len(s) for d, s in sorted(docs.items())}

    def get_chunks(self, ids):
        by_id = {c["id"]: c for c in self.chunks}
        return [by_id[i] for i in ids if i in by_id]

    def count(self) -> int:
        return len(self.chunks)

    @property
    def distance_metric(self) -> str:
        return "cosine"


class FakeLLM:
    """Imita o LLMService: registra as chamadas e devolve uma resposta fixa."""

    provider_label = "fake-model @ http://fake"

    def __init__(self, answer: str = "Resposta de teste [RH-002, Pág. 1]", error: Exception | None = None):
        self.answer = answer
        self.error = error
        self.calls: List[tuple] = []

    def generate_answer(self, query, context_chunks):
        self.calls.append((query, context_chunks))
        if self.error:
            raise self.error
        return self.answer


class FakeSession:
    """Imita a AsyncSession do SQLAlchemy só no que create_query_log usa."""

    def __init__(self):
        self.added: List[Any] = []
        self.commits = 0

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        pass


def make_chunk(source: str, page: int, text: str, distance: float = 0.2) -> Dict[str, Any]:
    return {
        "id": f"{source}_p{page}",
        "text": text,
        "metadata": {"source": source, "page": page, "department": source.split("-")[0]},
        "distance": distance,
    }


@pytest.fixture
def sample_chunks():
    return [
        make_chunk("RH-002 - Política de Home Office.pdf", 1, "Elegibilidade: período de experiência de 90 dias.", 0.12),
        make_chunk("RH-002 - Política de Home Office.pdf", 1, "Outro trecho da mesma página.", 0.15),
        make_chunk("RH-001 - Manual do Colaborador.pdf", 2, "Férias podem ser divididas em até 3 períodos.", 0.30),
    ]
