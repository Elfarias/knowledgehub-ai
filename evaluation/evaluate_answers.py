"""
Avalia as respostas do KnowledgeHub AI contra o gold dataset, com um LLM como juiz.

Para cada pergunta, roda o mesmo pipeline da API (RAGPipeline: busca, geração e,
se o LLM não achar a resposta, nova tentativa com mais contexto) e pede ao juiz
que compare a resposta com o gabarito e com o contexto usado. Ver judge.py.

Diferente da avaliação da recuperação, esta CHAMA O LLM: duas chamadas por
pergunta (resposta + juiz), ~90 por rodada completa. Com um modelo gratuito do
OpenRouter leva alguns minutos e consome a cota diária de requisições gratuitas.

Uso (na raiz do projeto, com o ChromaDB indexado e LLM_API_KEY no .env):
    python -m evaluation.evaluate_answers --limit 5            # teste rápido
    python -m evaluation.evaluate_answers --save               # rodada completa
    python -m evaluation.evaluate_answers --save --resume      # continua uma rodada interrompida
    python -m evaluation.evaluate_answers --ids q20 q41        # perguntas específicas
    python -m evaluation.evaluate_answers --top-k 3 --save     # compara com outro top_k
    python -m evaluation.evaluate_answers --no-correction      # sem a 2ª tentativa (Fase 2.4)
"""

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import settings  # noqa: E402
from app.services.hybrid_retrieval import HybridRetriever  # noqa: E402
from app.services.llm_service import LLMService  # noqa: E402
from app.services.rag_pipeline import RAGPipeline  # noqa: E402
from app.vectorstore.chroma_manager import ChromaManager  # noqa: E402
from evaluation.evaluate_retrieval import doc_code_of  # noqa: E402
from evaluation.judge import (  # noqa: E402
    JUDGE_SYSTEM_PROMPT,
    build_judge_prompt,
    has_citation,
    parse_judgment,
    summarize_judgments,
)
from evaluation.metrics import load_dataset  # noqa: E402

REPORTS_DIR = Path(__file__).resolve().parent / "reports"
MAX_ATTEMPTS = 4


def with_retry(fn, what: str):
    """Repete chamadas que falham por limite de taxa, timeout ou JSON inválido do juiz."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 — qualquer falha do provedor merece nova tentativa
            if attempt == MAX_ATTEMPTS:
                raise
            wait = 10 * attempt
            print(f"    ! {what} falhou ({type(exc).__name__}: {str(exc)[:120]}). Nova tentativa em {wait}s...")
            time.sleep(wait)


def evaluate_question(q, pipeline: RAGPipeline, judge: LLMService, top_k: int):
    def generate():
        result = pipeline.answer(q["question"], top_k)
        if not result.answer.strip():
            raise ValueError("resposta vazia")
        return result

    result = with_retry(generate, "geração")
    chunks, answer = result.chunks, result.answer
    retrieved = [doc_code_of(c) for c in chunks]
    prompt = build_judge_prompt(q["question"], q["expected_answer"], chunks, answer)
    judgment = with_retry(lambda: parse_judgment(judge.chat(JUDGE_SYSTEM_PROMPT, prompt, temperature=0.0)), "juiz")

    return {
        "id": q["id"],
        "category": q["category"],
        "question": q["question"],
        "expected_answer": q["expected_answer"],
        "expected_docs": q["expected_doc_codes"],
        "retrieved_docs": retrieved,
        # o documento certo chegou ao LLM? separa erro de busca de erro de geração
        "context_has_expected": bool(set(retrieved) & set(q["expected_doc_codes"])) if q["expected_doc_codes"] else None,
        "answer": answer,
        "answer_found": result.answer_found,          # marcador [SEM_RESPOSTA] ausente?
        "context_expanded": result.context_expanded,  # houve 2ª tentativa?
        "cites_source": has_citation(answer),
        "judgment": judgment,
    }


def build_report(details, label: str, top_k: int, corrective: bool, llm: LLMService, judge: LLMService):
    return {
        "label": label,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "retrieval_mode": settings.retrieval_mode,
        "top_k": top_k,
        "corrective_rag": corrective,
        "llm_model": llm.model_name,
        "judge_model": judge.model_name,
        "summary": summarize_judgments(details),
        "details": details,
    }


def pct(value):
    return "—" if value is None else f"{value:.0%}"


def print_summary(report):
    s = report["summary"]
    r, u = s["respondiveis"], s["sem_resposta"]
    print("\n" + "=" * 100)
    print(f"[{report['label']}] LLM: {report['llm_model']} | juiz: {report['judge_model']} | "
          f"busca: {report['retrieval_mode']} top_k={report['top_k']} autocorreção={report['corrective_rag']}")
    print(f"Avaliadas: {s['avaliadas']} | erros: {s['erros']}")
    if s.get("deteccao_sem_resposta") is not None:
        print(f"Marcador [SEM_RESPOSTA] concorda com o juiz em {pct(s['deteccao_sem_resposta'])} | "
              f"2ª tentativa: {s['segundas_tentativas']} perguntas, {s['resgatadas']} passaram a ter resposta")
    if r["n"]:
        print(f"Respondíveis (n={r['n']}): corretas {pct(r['corretas'])} | correção média {r['correcao_media']:.2f} | "
              f"fidelidade {r['fidelidade_media']:.2f} | citam fonte {pct(r['citam_fonte'])} | "
              f"recusas indevidas {pct(r['recusas_indevidas'])}")
        for cat, c in s["por_categoria"].items():
            print(f"    {cat:10} (n={c['n']}): corretas {pct(c['corretas'])} | fidelidade {c['fidelidade_media']:.2f}")
    if u["n"]:
        print(f"Sem resposta (n={u['n']}): recusas corretas {pct(u['recusas_corretas'])} | "
              f"fidelidade {u['fidelidade_media']:.2f}")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--top-k", type=int, default=5, help="chunks enviados ao LLM (padrão 5, o mesmo da API)")
    parser.add_argument("--limit", type=int, help="avalia só as N primeiras perguntas")
    parser.add_argument("--ids", nargs="+", help="avalia só estas perguntas (ex.: q20 q41)")
    parser.add_argument("--delay", type=float, default=1.0, help="pausa em segundos entre perguntas (padrão 1)")
    parser.add_argument("--judge-model", help="modelo do juiz (padrão: JUDGE_MODEL do .env ou o mesmo LLM_MODEL)")
    parser.add_argument("--no-correction", action="store_true", help="desliga a 2ª tentativa com mais contexto")
    parser.add_argument("--label", help="nome do relatório (padrão: answers_judge_k<top_k>_crag ou _simples)")
    parser.add_argument("--save", action="store_true", help="grava reports/<label>.json a cada pergunta")
    parser.add_argument("--resume", action="store_true", help="pula as perguntas já avaliadas no relatório salvo")
    args = parser.parse_args()

    questions = load_dataset()
    if args.ids:
        questions = [q for q in questions if q["id"] in set(args.ids)]
    if args.limit:
        questions = questions[: args.limit]

    corrective = not args.no_correction
    args.label = args.label or f"answers_judge_k{args.top_k}_{'crag' if corrective else 'simples'}"
    report_path = REPORTS_DIR / f"{args.label}.json"
    details = []
    if args.resume and report_path.exists():
        details = [d for d in json.loads(report_path.read_text(encoding="utf-8"))["details"] if d.get("judgment")]
        done = {d["id"] for d in details}
        questions = [q for q in questions if q["id"] not in done]
        print(f"Retomando: {len(done)} perguntas já avaliadas, {len(questions)} restantes.")

    store = ChromaManager()
    retriever = HybridRetriever(store) if settings.retrieval_mode == "hybrid" else store
    llm = LLMService()
    pipeline = RAGPipeline(retriever, store, llm, corrective=corrective)
    judge = LLMService(model_name=args.judge_model or settings.judge_model or None)
    if judge.model_name == llm.model_name:
        print(f"Aviso: o juiz usa o mesmo modelo que gera as respostas ({llm.model_name}). "
              "Um modelo diferente reduz o viés de autoavaliação (--judge-model).")

    for i, q in enumerate(questions, start=1):
        print(f"[{i}/{len(questions)}] {q['id']} {q['question'][:70]}")
        try:
            result = evaluate_question(q, pipeline, judge, args.top_k)
        except Exception as exc:  # noqa: BLE001
            print(f"    ✗ erro: {type(exc).__name__}: {str(exc)[:200]}")
            result = {"id": q["id"], "category": q["category"], "question": q["question"], "error": str(exc)[:500]}
        else:
            j = result["judgment"]
            extra = " [2ª tentativa]" if result["context_expanded"] else ""
            print(f"    correção={j['correcao']} fidelidade={j['fidelidade']} recusou={j['recusou']} "
                  f"achou={result['answer_found']} cita={result['cites_source']}{extra} | {j['justificativa'][:80]}")
        details.append(result)

        if args.save:
            REPORTS_DIR.mkdir(exist_ok=True)
            report_path.write_text(
                json.dumps(build_report(details, args.label, args.top_k, corrective, llm, judge), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        time.sleep(args.delay)

    report = build_report(details, args.label, args.top_k, corrective, llm, judge)
    print_summary(report)
    if args.save:
        print(f"\nRelatório salvo em {report_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
