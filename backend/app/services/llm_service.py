"""
Serviço de integração com o LLM.

Usa o cliente `openai`, que fala com qualquer provedor de API compatível com OpenAI
(OpenRouter, Google Gemini, Ollama, etc.). O provedor é escolhido pelas variáveis
LLM_BASE_URL e LLM_MODEL no .env.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

from openai import OpenAI

from app.core.config import settings

# Marcador que o LLM coloca no início da resposta quando o contexto não permite
# responder. A API o remove do texto e devolve answer_found=False (Fase 2.4).
NO_ANSWER_MARKER = "[SEM_RESPOSTA]"
_NO_ANSWER_PATTERN = re.compile(r"^[\s*_>#]*\[\s*SEM[_ ]RESPOSTA\s*\][\s*_:.\-–—]*", re.IGNORECASE)

SYSTEM_PROMPT = """Você é o KnowledgeHub AI, um assistente especialista em responder dúvidas corporativas com base estrita nos documentos fornecidos.

DIRETRIZES OBRIGATÓRIAS:
1. Responda à pergunta do usuário utilizando APENAS as informações presentes no CONTEXTO.
2. Para cada afirmação principal, cite a fonte exata e a página (exemplo: [Nome_do_Arquivo.pdf, Pág. X]).
3. Se o contexto não contiver a informação pedida, comece a resposta EXATAMENTE com "{NO_ANSWER_MARKER}" e, em seguida, declare em uma ou duas frases que não possui essa informação nos documentos internos (pode citar o que os documentos dizem de relacionado). Nunca invente valores, prazos ou regras.
4. Mantenha um tom profissional, direto e conciso.""".replace("{NO_ANSWER_MARKER}", NO_ANSWER_MARKER)


def split_no_answer(text: str) -> Tuple[bool, str]:
    """
    Separa o marcador de "sem resposta" do texto do LLM.
    Devolve (answer_found, texto_sem_marcador). Tolera markdown em volta ("**[SEM_RESPOSTA]**").
    """
    match = _NO_ANSWER_PATTERN.match(text or "")
    if not match:
        return True, (text or "").strip()
    return False, text[match.end():].strip()


class LLMService:
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model_name: Optional[str] = None,
    ):
        resolved_key = (api_key or settings.llm_api_key).strip()
        if not resolved_key:
            raise ValueError(
                "Chave do LLM não encontrada. Defina LLM_API_KEY (ou OPENROUTER_API_KEY) no arquivo .env."
            )

        self.base_url = base_url or settings.llm_base_url
        self.model_name = model_name or settings.llm_model
        self.client = OpenAI(
            base_url=self.base_url,
            api_key=resolved_key,
            timeout=settings.llm_timeout_seconds,
        )

    @property
    def provider_label(self) -> str:
        return f"{self.model_name} @ {self.base_url}"

    @staticmethod
    def build_user_prompt(query: str, context_chunks: List[Dict[str, Any]]) -> str:
        formatted_context = ""
        for idx, chunk in enumerate(context_chunks, start=1):
            source = chunk["metadata"].get("source", "Desconhecido")
            page = chunk["metadata"].get("page", "N/A")
            formatted_context += (
                f"--- DOCUMENTO [{idx}] ---\n"
                f"Fonte: {source} (Página {page})\n"
                f"Conteúdo:\n{chunk['text']}\n\n"
            )

        return (
            f"CONTEXTO RECUPERADO:\n{formatted_context}\n"
            f"PERGUNTA DO USUÁRIO:\n{query}\n\n"
            "RESPOSTA FUNDAMENTADA:"
        )

    def chat(self, system_prompt: str, user_prompt: str, temperature: float = 0.1) -> str:
        """Uma chamada de chat (system + user). Base da geração RAG e do juiz da avaliação (Fase 2.3)."""
        response = self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            extra_headers={"X-Title": "KnowledgeHub AI"},
        )
        return response.choices[0].message.content or ""

    def generate_answer(self, query: str, context_chunks: List[Dict[str, Any]]) -> str:
        return self.chat(SYSTEM_PROMPT, self.build_user_prompt(query, context_chunks), temperature=0.1)
