"""
Leitura de imagens com um modelo de visão (Fase 2.5): fotos, diagramas,
fluxogramas e páginas de PDF escaneadas.

O modelo transcreve o texto visível e descreve a estrutura (tabelas linha a linha,
etapas e decisões de um fluxograma). Essa descrição é indexada como um texto comum,
então a busca e a geração não precisam saber que a origem era uma imagem.

Usa o mesmo provedor do LLM (API compatível com OpenAI, imagem enviada como data
URI). O modelo padrão do projeto no OpenRouter, nemotron-3.5-super-vl, aceita imagens.

As descrições ficam num cache em disco, indexado pelo conteúdo da imagem: reindexar
não repete chamadas (nem custo), e a mesma imagem sempre gera o mesmo texto.
"""

import base64
import hashlib
import json
import logging
from pathlib import Path
from typing import Optional

from openai import OpenAI

from app.core.config import settings

logger = logging.getLogger(__name__)

VISION_PROMPT = """Você está digitalizando um documento corporativo para um sistema de busca. Converta a imagem em texto, em português:

1. Transcreva fielmente TODO o texto visível (títulos, rótulos, números, notas), sem resumir.
2. Tabelas e checklists: uma linha por item, com os cabeçalhos repetidos ("Item: ...; Critério: ...").
3. Fluxogramas e diagramas: descreva as etapas na ordem do fluxo, incluindo cada decisão e para onde leva cada saída ("Se aprovado: ...; se reprovado: ...").
4. Não invente nada que não esteja na imagem. Responda só com o conteúdo, sem comentários sobre a imagem."""


class VisionParser:
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model_name: Optional[str] = None,
        cache_path: Optional[str | Path] = None,
        client=None,
    ):
        self.model_name = model_name or settings.vision_model or settings.llm_model
        self.cache_path = Path(cache_path or settings.vision_cache_path)
        self._cache = json.loads(self.cache_path.read_text(encoding="utf-8")) if self.cache_path.exists() else {}

        if client is not None:
            self.client = client
        else:
            key = (api_key or settings.llm_api_key).strip()
            if not key:
                raise ValueError("Leitura de imagens requer LLM_API_KEY no arquivo .env.")
            self.client = OpenAI(base_url=base_url or settings.llm_base_url, api_key=key,
                                 timeout=max(settings.llm_timeout_seconds, 120))

    def _cache_key(self, image_bytes: bytes) -> str:
        return hashlib.sha256(self.model_name.encode() + b"\0" + image_bytes).hexdigest()

    def describe(self, image_bytes: bytes, mime: str = "image/png") -> str:
        key = self._cache_key(image_bytes)
        if key in self._cache:
            return self._cache[key]

        data_uri = f"data:{mime};base64,{base64.b64encode(image_bytes).decode()}"
        response = self.client.chat.completions.create(
            model=self.model_name,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": VISION_PROMPT},
                    {"type": "image_url", "image_url": {"url": data_uri}},
                ],
            }],
            temperature=0.0,
            extra_headers={"X-Title": "KnowledgeHub AI"},
        )
        text = (response.choices[0].message.content or "").strip()
        if not text:
            raise ValueError("o modelo de visão devolveu uma resposta vazia")

        self._cache[key] = text
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(self._cache, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info("Imagem descrita pelo modelo de visão (%d caracteres).", len(text))
        return text

    # permite passar a instância direto como `describe_image` para os leitores
    __call__ = describe
