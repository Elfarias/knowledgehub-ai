"""
Métricas de recuperação (retrieval), calculadas sobre o gold dataset.

Para cada pergunta respondível, olhamos a lista ordenada de chunks recuperados e
achamos a posição (rank, começando em 1) do primeiro chunk que pertence a um dos
documentos esperados. A partir dos ranks:

- Hit@k: fração das perguntas em que um documento esperado aparece entre os k
  primeiros chunks. É o que importa para o LLM: com top_k=3 na API, Hit@3 diz
  quantas vezes o contexto certo chegou até ele.
- MRR (Mean Reciprocal Rank): média de 1/rank (0 quando não encontrado).
  Recompensa achar o documento certo mais perto do topo.
"""

import json
from pathlib import Path
from statistics import mean
from typing import Dict, Iterable, List, Optional, Sequence

VALID_CATEGORIES = {"factual", "codigo", "multi_doc", "multiformato", "sem_resposta"}
DEFAULT_DATASET = Path(__file__).resolve().parent / "gold_dataset.json"


def load_dataset(path: Path = DEFAULT_DATASET) -> List[Dict]:
    """Carrega e valida o gold dataset."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    questions = data["questions"]

    ids = [q["id"] for q in questions]
    if len(ids) != len(set(ids)):
        raise ValueError("IDs duplicados no gold dataset")

    for q in questions:
        if q["category"] not in VALID_CATEGORIES:
            raise ValueError(f"{q['id']}: categoria inválida '{q['category']}'")
        answerable = q["category"] != "sem_resposta"
        if answerable != bool(q["expected_doc_codes"]):
            raise ValueError(f"{q['id']}: perguntas respondíveis (e só elas) devem ter expected_doc_codes")
    return questions


def first_relevant_rank(retrieved_doc_codes: Sequence[str], expected: Iterable[str]) -> Optional[int]:
    """Posição (1-based) do primeiro chunk de um documento esperado, ou None."""
    expected = set(expected)
    for position, code in enumerate(retrieved_doc_codes, start=1):
        if code in expected:
            return position
    return None


def summarize_ranks(ranks: Sequence[Optional[int]], ks: Sequence[int] = (1, 3, 5)) -> Dict[str, float]:
    """Hit@k e MRR para uma lista de ranks (None = não encontrado)."""
    if not ranks:
        return {**{f"hit@{k}": 0.0 for k in ks}, "mrr": 0.0, "n": 0}

    summary = {f"hit@{k}": mean(1.0 if r is not None and r <= k else 0.0 for r in ranks) for k in ks}
    summary["mrr"] = mean(1.0 / r if r else 0.0 for r in ranks)
    summary["n"] = len(ranks)
    return {key: round(value, 4) if isinstance(value, float) else value for key, value in summary.items()}
