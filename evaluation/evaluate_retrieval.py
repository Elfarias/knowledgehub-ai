"""
Avalia a recuperação (busca) do KnowledgeHub AI contra o gold dataset.

Não chama o LLM: mede apenas se os chunks certos chegam ao topo da busca.
É rápido, gratuito e determinístico, então serve de régua para comparar
mudanças na recuperação (busca híbrida, chunking, reranking...).

Uso (na raiz do projeto, com o ChromaDB já indexado):
    python -m evaluation.evaluate_retrieval                      # busca híbrida (padrão)
    python -m evaluation.evaluate_retrieval --mode dense         # só embeddings
    python -m evaluation.evaluate_retrieval --mode sparse        # só BM25
    python -m evaluation.evaluate_retrieval --mode hybrid --save # grava reports/hybrid_rrf.json
    python -m evaluation.evaluate_retrieval --filter-department  # cada pergunta filtrada pelo
                                                                 # departamento do gabarito (Fase 2.6)
"""

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.services.bm25_service import BM25Index  # noqa: E402
from app.services.hybrid_retrieval import HybridRetriever  # noqa: E402
from app.services.pdf_processor import parse_document_name  # noqa: E402
from app.vectorstore.chroma_manager import ChromaManager  # noqa: E402
from evaluation.metrics import first_relevant_rank, load_dataset, summarize_ranks  # noqa: E402

REPORTS_DIR = Path(__file__).resolve().parent / "reports"
MODES = ("dense", "sparse", "hybrid")
DEFAULT_LABELS = {"dense": "dense", "sparse": "sparse_bm25", "hybrid": "hybrid_rrf"}


def doc_code_of(chunk) -> str:
    meta = chunk["metadata"]
    return meta.get("doc_code") or parse_document_name(meta.get("source", "")).doc_code


def build_search(mode: str):
    """Devolve uma função (pergunta, n_results, departments) -> chunks para o modo escolhido."""
    store = ChromaManager()
    if mode == "dense":
        return store.query_similarity
    if mode == "hybrid":
        return HybridRetriever(store).query_similarity
    bm25 = BM25Index(store.get_all_chunks())
    return lambda question, n_results, departments=None: [
        chunk for chunk, _score in bm25.search(question, n_results, departments)]


def expected_departments(q) -> list:
    """Departamentos dos documentos do gabarito ("RH-002" -> "RH"), como um usuário que sabe a área escolheria."""
    return sorted({parse_document_name(f"{code} - x").department for code in q["expected_doc_codes"]})


def run(k: int, mode: str, filter_department: bool = False):
    questions = load_dataset()
    search = build_search(mode)

    details = []
    for q in questions:
        # sem resposta não tem gabarito, então não tem departamento: busca na base toda
        departments = expected_departments(q) if filter_department and q["expected_doc_codes"] else None
        chunks = search(q["question"], n_results=k, departments=departments)
        retrieved = [doc_code_of(c) for c in chunks]
        # só BM25 não tem distância cosseno; nos outros modos é a similaridade do 1º chunk
        top_score = round(1 - chunks[0]["distance"], 4) if chunks and chunks[0].get("distance") is not None else None
        rank = first_relevant_rank(retrieved, q["expected_doc_codes"]) if q["expected_doc_codes"] else None
        details.append({
            "id": q["id"],
            "category": q["category"],
            "question": q["question"],
            "expected": q["expected_doc_codes"],
            "departments": departments,
            "retrieved": retrieved,
            "rank": rank,
            "top_score": top_score,
        })
    return details


def build_report(details, k: int, label: str, mode: str, filter_department: bool = False):
    answerable = [d for d in details if d["expected"]]
    by_category = defaultdict(list)
    for d in answerable:
        by_category[d["category"]].append(d["rank"])

    unanswerable_scores = [d["top_score"] for d in details if not d["expected"] and d["top_score"] is not None]
    answerable_scores = [d["top_score"] for d in answerable if d["top_score"] is not None]

    return {
        "label": label,
        "mode": mode,
        "filter_department": filter_department,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "k": k,
        "overall": summarize_ranks([d["rank"] for d in answerable]),
        "by_category": {cat: summarize_ranks(ranks) for cat, ranks in sorted(by_category.items())},
        # Base para calibrar o limiar de fallback (Fase 2.4): se as perguntas sem
        # resposta tiverem score de topo menor que as respondíveis, um limiar separa as duas.
        "top_score": {
            "respondiveis": {"min": min(answerable_scores), "media": round(mean(answerable_scores), 4)},
            "sem_resposta": {"max": max(unanswerable_scores), "media": round(mean(unanswerable_scores), 4)},
        } if unanswerable_scores and answerable_scores else {},
        "details": details,
    }


def print_report(report):
    print(f"\n{'ID':4} {'CATEGORIA':12} {'RANK':>4} {'SCORE':>6}  ESPERADO -> TOP 3 RECUPERADOS")
    print("-" * 100)
    for d in report["details"]:
        rank = "—" if not d["expected"] else (str(d["rank"]) if d["rank"] else "FORA")
        marker = "  " if not d["expected"] or (d["rank"] and d["rank"] <= 3) else "✗ "
        score = "—" if d["top_score"] is None else d["top_score"]
        print(f"{d['id']:4} {d['category']:12} {rank:>4} {score:>6}  "
              f"{marker}{','.join(d['expected']) or '(sem resposta)'} -> {', '.join(d['retrieved'][:3])}")

    def fmt(s):
        return f"Hit@1 {s['hit@1']:.0%} | Hit@3 {s['hit@3']:.0%} | Hit@5 {s['hit@5']:.0%} | MRR {s['mrr']:.3f} (n={s['n']})"

    print("\n" + "=" * 100)
    print(f"[{report['label']}] GERAL       {fmt(report['overall'])}")
    for cat, s in report["by_category"].items():
        print(f"{'':{len(report['label']) + 3}}{cat:11} {fmt(s)}")
    if report["top_score"]:
        ts = report["top_score"]
        print(f"\nScore de topo  respondíveis: mín {ts['respondiveis']['min']} / média {ts['respondiveis']['media']}"
              f"  |  sem resposta: máx {ts['sem_resposta']['max']} / média {ts['sem_resposta']['media']}")


def main():
    # o console do Windows usa cp1252 por padrão e não imprime "✗" nem "—"
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--k", type=int, default=10, help="quantos chunks recuperar por pergunta (padrão 10)")
    parser.add_argument("--mode", choices=MODES, default="hybrid", help="tipo de busca (padrão: hybrid)")
    parser.add_argument("--label", help="nome do experimento, usado no relatório (padrão: depende do modo)")
    parser.add_argument("--filter-department", action="store_true",
                        help="restringe cada pergunta ao(s) departamento(s) do gabarito (Fase 2.6)")
    parser.add_argument("--save", action="store_true", help=f"salva o relatório JSON em {REPORTS_DIR.name}/<label>.json")
    args = parser.parse_args()

    label = args.label or DEFAULT_LABELS[args.mode] + ("_dept" if args.filter_department else "")
    report = build_report(run(args.k, args.mode, args.filter_department), args.k, label, args.mode,
                          args.filter_department)
    print_report(report)

    if args.save:
        REPORTS_DIR.mkdir(exist_ok=True)
        path = REPORTS_DIR / f"{label}.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nRelatório salvo em {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
