"""
LLM como juiz (*LLM as a Judge*): avaliação das respostas do RAG.

A avaliação da recuperação (evaluate_retrieval.py) diz se o documento certo chegou
ao LLM. Este módulo avalia o que o usuário de fato recebe, a resposta, em três
dimensões:

- Correção: a resposta bate com o gabarito do gold dataset? Nas perguntas sem
  resposta, "correta" é dizer que os documentos não trazem a informação.
- Fidelidade: tudo o que a resposta afirma está no contexto recuperado? É a medida
  de alucinação: uma resposta pode estar certa por acaso (conhecimento do modelo)
  e ainda assim ser infiel ao contexto.
- Recusa: a resposta diz que não encontrou a informação? Recusar uma pergunta
  respondível é um erro; recusar uma sem resposta é o comportamento esperado.

Uma verificação não usa o LLM: se a resposta cita a fonte, como o prompt do
sistema exige. Uma regex resolve, de forma exata e gratuita.

Limitação conhecida: o juiz também é um LLM e erra. Por isso ele devolve uma
justificativa curta por pergunta, para conferência manual dos casos estranhos.
"""

import json
import re
from collections import defaultdict
from statistics import mean
from typing import Any, Dict, List, Optional

VERDICT_SCORES = {"correta": 1.0, "parcial": 0.5, "incorreta": 0.0}
FAITHFULNESS_SCORES = {"fiel": 1.0, "parcial": 0.5, "infiel": 0.0}

JUDGE_SYSTEM_PROMPT = """Você é um avaliador rigoroso de um assistente corporativo que responde perguntas com base em documentos internos (RAG).

Você recebe a PERGUNTA, o GABARITO (resposta de referência escrita por um humano), o CONTEXTO que o assistente recebeu e a RESPOSTA que ele deu. Avalie a RESPOSTA em três critérios:

1. "correcao" — compare a RESPOSTA com o GABARITO:
   - "correta": traz a informação essencial do gabarito, sem contradizê-lo (detalhes extras corretos não penalizam);
   - "parcial": acerta parte, mas omite ou erra algo essencial;
   - "incorreta": contradiz o gabarito, responde outra coisa ou diz não ter a informação quando o gabarito a fornece.
   Se o GABARITO disser que os documentos NÃO trazem a informação, então "correta" é a resposta que declara isso
   (pode mencionar o que os documentos dizem sobre o tema) e "incorreta" é a que inventa um valor ou regra específica.

2. "fidelidade" — compare a RESPOSTA com o CONTEXTO (ignore o gabarito aqui):
   - "fiel": toda afirmação factual da resposta está apoiada no contexto;
   - "parcial": a maior parte está apoiada, mas há algum detalhe que não está no contexto;
   - "infiel": afirma fatos centrais que não estão no contexto (alucinação).
   Uma resposta que apenas declara não ter a informação é "fiel".

3. "recusou" — true se a RESPOSTA declara que os documentos não contêm a informação pedida; false caso contrário.

Responda SOMENTE com um objeto JSON, sem texto antes ou depois, neste formato:
{"correcao": "correta|parcial|incorreta", "fidelidade": "fiel|parcial|infiel", "recusou": true|false, "justificativa": "uma frase curta"}"""

# "[RH-002 - Política de Home Office.pdf, Pág. 1]", "(Fonte: RH-002..., página 2)", "RH-002, p. 3"...
_CITATION_PATTERN = re.compile(r"\b[A-Z]{2,4}-\d{3}\b|\.pdf\b|\bp[áa]g(?:ina)?\.?\s*\d", re.IGNORECASE)


def has_citation(answer: str) -> bool:
    """A resposta cita algum documento (código, nome de arquivo ou página)?"""
    return bool(_CITATION_PATTERN.search(answer or ""))


def format_context(chunks: List[Dict[str, Any]]) -> str:
    parts = []
    for idx, chunk in enumerate(chunks, start=1):
        meta = chunk["metadata"]
        parts.append(f"[{idx}] {meta.get('source', 'Desconhecido')} (pág. {meta.get('page', 'N/A')}):\n{chunk['text']}")
    return "\n\n".join(parts) or "(nenhum trecho recuperado)"


def build_judge_prompt(question: str, expected_answer: str, chunks: List[Dict[str, Any]], answer: str) -> str:
    return (
        f"PERGUNTA:\n{question}\n\n"
        f"GABARITO:\n{expected_answer}\n\n"
        f"CONTEXTO:\n{format_context(chunks)}\n\n"
        f"RESPOSTA DO ASSISTENTE:\n{answer}"
    )


def parse_judgment(text: str) -> Dict[str, Any]:
    """
    Extrai e valida o JSON do juiz. Tolera texto em volta e blocos ```json```,
    comuns em modelos que não suportam modo JSON. Levanta ValueError se inválido.
    """
    match = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not match:
        raise ValueError(f"o juiz não devolveu JSON: {text[:200]!r}")
    data = json.loads(match.group(0))

    correcao = str(data.get("correcao", "")).strip().lower()
    fidelidade = str(data.get("fidelidade", "")).strip().lower()
    if correcao not in VERDICT_SCORES:
        raise ValueError(f"'correcao' inválida: {correcao!r}")
    if fidelidade not in FAITHFULNESS_SCORES:
        raise ValueError(f"'fidelidade' inválida: {fidelidade!r}")

    recusou = data.get("recusou")
    if isinstance(recusou, str):
        recusou = recusou.strip().lower() in ("true", "sim", "yes")

    return {
        "correcao": correcao,
        "fidelidade": fidelidade,
        "recusou": bool(recusou),
        "justificativa": str(data.get("justificativa", "")).strip(),
    }


def _rate(values: List[bool]) -> Optional[float]:
    return round(mean(1.0 if v else 0.0 for v in values), 4) if values else None


def _summarize_answerable(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not results:
        return {"n": 0}
    return {
        "n": len(results),
        "correcao_media": round(mean(VERDICT_SCORES[r["judgment"]["correcao"]] for r in results), 4),
        "corretas": _rate([r["judgment"]["correcao"] == "correta" for r in results]),
        "fidelidade_media": round(mean(FAITHFULNESS_SCORES[r["judgment"]["fidelidade"]] for r in results), 4),
        "recusas_indevidas": _rate([r["judgment"]["recusou"] for r in results]),
        "citam_fonte": _rate([r["cites_source"] for r in results]),
    }


def summarize_judgments(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Agrega os resultados por pergunta. Cada item precisa de: category,
    judgment (saída de parse_judgment) e cites_source. Itens com erro (sem
    judgment) ficam fora das médias e são contados à parte.
    """
    judged = [r for r in results if r.get("judgment")]
    answerable = [r for r in judged if r["category"] != "sem_resposta"]
    unanswerable = [r for r in judged if r["category"] == "sem_resposta"]

    by_category = defaultdict(list)
    for r in answerable:
        by_category[r["category"]].append(r)

    # Fase 2.4: o marcador [SEM_RESPOSTA] do sistema concorda com a leitura do juiz?
    flagged = [r for r in judged if "answer_found" in r]
    detection = _rate([r["answer_found"] != r["judgment"]["recusou"] for r in flagged])
    expanded = [r for r in flagged if r.get("context_expanded")]

    return {
        "avaliadas": len(judged),
        "erros": len(results) - len(judged),
        "deteccao_sem_resposta": detection,
        "segundas_tentativas": len(expanded),
        "resgatadas": sum(1 for r in expanded if r["answer_found"]),
        "respondiveis": _summarize_answerable(answerable),
        "por_categoria": {cat: _summarize_answerable(rs) for cat, rs in sorted(by_category.items())},
        "sem_resposta": {
            "n": len(unanswerable),
            # comportamento esperado: dizer que não há a informação, sem inventar
            "recusas_corretas": _rate([r["judgment"]["correcao"] == "correta" for r in unanswerable]),
            "fidelidade_media": round(mean(FAITHFULNESS_SCORES[r["judgment"]["fidelidade"]] for r in unanswerable), 4)
            if unanswerable else None,
        },
    }
