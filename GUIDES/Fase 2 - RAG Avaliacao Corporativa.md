# 🗺️ Roadmap de Implantação — Fase 2: RAG Avançado, Multimodal & Avaliação Corporativa

> **Especificação Técnica e Guia de Implementação Auto-contido para a evolução da arquitetura do KnowledgeHub AI para Production-Grade.**

---

## 📌 Visão Geral da Fase 2

A **Fase 1 (MVP)** entregou um monólito modular com pipeline RAG vetorial completo (PyMuPDF, ChromaDB, `multilingual-e5-large`, FastAPI e Streamlit) com rastreabilidade de evidências.

A **Fase 2** expande os limites do sistema tratando 5 grandes pilares:

1. **Perda de precisão em termos exatos e siglas** $\rightarrow$ Busca Híbrida (Dense + Sparse / BM25) com fusão via RRF.
2. **Ruído de contexto interdepartamental** $\rightarrow$ Filtros dinâmicos por metadados de departamento.
3. **Falta de métricas quantitativas de qualidade** $\rightarrow$ Framework de Avaliação Automatizada (*LLM as a Judge*).
4. **Respostas inconsistentes sem contexto** $\rightarrow$ Guardrails, Limiares de Relevância e Auto-Correção.
5. **Restrição a PDFs textuais** $\rightarrow$ Ingestão Multiformato (`.docx`, `.pptx`, `.xlsx`) e RAG Multimodal/OCR (`.png`, `.jpg`, PDFs escaneados).

---

## 🏗️ Arquitetura da Fase 2

```mermaid
flowchart TD
    subgraph INGESTION ["📥 Ingestão Multiformato & Multimodal (Fase 2.5)"]
        DOCS[📄 PDFs, DOCX, PPTX, XLSX]
        IMAGES[🖼️ PNG, JPG, PDFs Escaneados]
        OCR[👁️ Gemini Vision / Tesseract OCR]
        PARSER[⚙️ Multi-Format Parser]
        
        DOCS --> PARSER
        IMAGES --> OCR --> PARSER
    end

    subgraph RETRIEVAL ["🔍 Motor de Recuperação Híbrida (Fases 2.1 & 2.2)"]
        CHROMA[(🔍 ChromaDB\nDense Embeddings)]
        BM25[(🔤 BM25 Index\nSparse Keywords)]
        RRF[⚡ Reciprocal Rank Fusion\nRRF]
        FILTER[🛡️ Metadata Filter\nDept / DocCode]

        PARSER --> CHROMA
        PARSER --> BM25

        FILTER --> CHROMA
        FILTER --> BM25
        CHROMA --> RRF
        BM25 --> RRF
    end

    subgraph RAG_AGENT ["🧠 Pipeline RAG & Guardrails (Fase 2.4)"]
        THRESH{Score >= Limiar?}
        GEMINI[🤖 Gemini 1.5 Flash]
        FALLBACK[⚠️ Resposta Segura / Fallback]

        RRF --> THRESH
        THRESH -- Sim --> GEMINI
        THRESH -- Não --> FALLBACK
    end

    subgraph EVALUATION ["📊 Suite de Avaliação (Fase 2.3)"]
        GOLD[(🎯 Gold Dataset\nPerguntas / Gabarito)]
        JUDGE[⚖️ LLM as a Judge / Ragas]
        REPORTS[📈 Relatórios de Relevância & Fidelidade]

        GOLD --> JUDGE
        GEMINI --> JUDGE
        JUDGE --> REPORTS
    end

    classDef ingStyle fill:#E1F5FE,stroke:#0288D1,stroke-width:1px,color:#000;
    classDef retStyle fill:#FFF3E0,stroke:#E65100,stroke-width:1px,color:#000;
    classDef ragStyle fill:#E8F5E9,stroke:#2E7D32,stroke-width:1px,color:#000;
    classDef evalStyle fill:#F3E5F5,stroke:#7B1FA2,stroke-width:1px,color:#000;

    class DOCS,IMAGES,OCR,PARSER ingStyle;
    class CHROMA,BM25,RRF,FILTER retStyle;
    class THRESH,GEMINI,FALLBACK ragStyle;
    class GOLD,JUDGE,REPORTS evalStyle;
```

---

## 🚀 Detalhamento Técnico das Fases de Implementação

---

### 🟢 Fase 2.1: Estruturação de Metadados & Dataset de Teste (Gold Standard)

#### 🎯 Objetivo
Garantir o enriquecimento de metadados em todos os chunks e criar o conjunto de teste de referência (*Gold Dataset*) para validar o sistema quantitativamente.

#### 🔧 Como Implementar:

1. **Atualização do Modelo de Ingestão (`backend/app/schemas/document.py` e `backend/ingest.py`):**
   Garantir a inclusão de metadados durante a criação dos vetores:
   ```python
   metadata = {
       "source": file_name,
       "department": file_name.split("-")[0],  # Ex: 'COM' -> Compras
       "doc_code": file_name.split(".")[0],    # Ex: 'COM-001'
       "page_number": page_num,
       "file_type": file_extension
   }
   ```

2. **Criação do Dataset Ouro (`tests/gold_dataset.json`):**
   Estruturar um JSON com 25 a 30 perguntas representativas contendo o gabarito de respostas e trechos esperados:
   ```json
   [
     {
       "id": "q1",
       "question": "Qual o prazo limite para prestação de contas de reembolso viagem?",
       "expected_answer": "O prazo limite para prestação de contas é de 5 dias úteis após o término da viagem.",
       "expected_doc_code": "FIN-001",
       "expected_department": "FIN"
     }
   ]
   ```

---

### 🟢 Fase 2.2: Busca Híbrida (Dense + Sparse / BM25) com RRF

#### 🎯 Objetivo
Unir a precisão semântica (ChromaDB + embeddings) com a precisão por palavras-chave exatas (BM25) para tratar buscas por siglas, termos de leis e códigos de documentos.

#### 🔧 Como Implementar:

1. **Instalar Dependência:**
   ```bash
   pip install rank-bm25
   ```

2. **Criar Módulo BM25 (`backend/app/services/bm25_service.py`):**
   ```python
   from rank_bm25 import BM25Okapi
   import re

   class BM25SearchService:
       def __init__(self):
           self.corpus = []
           self.doc_ids = []
           self.bm25 = None

       def tokenize(self, text: str):
           return re.findall(r'\w+', text.lower())

       def index_documents(self, documents: list[dict]):
           """Indexa lista de dicts com 'id' e 'content'."""
           self.doc_ids = [doc['id'] for doc in documents]
           self.corpus = [doc['content'] for doc in documents]
           tokenized_corpus = [self.tokenize(text) for text in self.corpus]
           self.bm25 = BM25Okapi(tokenized_corpus)

       def search(self, query: str, top_k: int = 10) -> list[tuple[str, float]]:
           tokenized_query = self.tokenize(query)
           scores = self.bm25.get_scores(tokenized_query)
           ranked_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]
           return [(self.doc_ids[i], float(scores[i])) for i in ranked_indices]
   ```

3. **Fusão por Reciprocal Rank Fusion (`backend/app/services/hybrid_retrieval.py`):**
   Combinar os rankings Dense (ChromaDB) e Sparse (BM25) pela fórmula RRF ($k=60$):

   $$
   \text{RRF\_Score}(d) = \sum_{m \in M} \frac{1}{k + r_m(d)}
   $$

   ```python
   def reciprocal_rank_fusion(dense_ranks: list[str], sparse_ranks: list[str], k: int = 60, top_n: int = 5):
       scores = {}
       
       for rank, doc_id in enumerate(dense_ranks):
           scores[doc_id] = scores.get(doc_id, 0) + 1.0 / (k + rank + 1)
           
       for rank, doc_id in enumerate(sparse_ranks):
           scores[doc_id] = scores.get(doc_id, 0) + 1.0 / (k + rank + 1)

       sorted_docs = sorted(scores.items(), key=lambda item: item[1], reverse=True)
       return sorted_docs[:top_n]
   ```

---

### 🟢 Fase 2.3: Framework de Avaliação Automatizada (*LLM as a Judge*)

#### 🎯 Objetivo
Avaliar quantitativamente as métricas de **Faithfulness** (Fidelidade), **Context Precision** (Precisão de Recuperação) e **Answer Relevance** (Relevância da Resposta).

#### 🔧 Como Implementar:

1. **Criar Script de Avaliação (`scripts/evaluate_rag.py`):**
   Utilizar a LLM Gemini em modo JSON estruturado como juiz do pipeline RAG:
   ```python
   import json
   import google.generativeai as genai

   PROMPT_JUDGE = """
   Você é um avaliador especialista em sistemas RAG corporativos.
   Avalie a resposta gerada com base na pergunta e no contexto fornecido.

   Pergunta: {question}
   Contexto Recuperado: {context}
   Resposta Gerada: {answer}

   Retorne um JSON com a seguinte estrutura:
   {{
       "faithfulness_score": <float de 0.0 a 1.0>,
       "answer_relevance_score": <float de 0.0 a 1.0>,
       "justification": "<explicação suscinta>"
   }}
   """

   def evaluate_response(question: str, context: str, answer: str) -> dict:
       model = genai.GenerativeModel("gemini-1.5-flash")
       prompt = PROMPT_JUDGE.format(question=question, context=context, answer=answer)
       response = model.generate_content(
           prompt,
           generation_config={"response_mime_type": "application/json"}
       )
       return json.loads(response.text)
   ```

---

### 🟢 Fase 2.4: Raciocínio, Fallback e Auto-Correção (Self-Corrective RAG)

#### 🎯 Objetivo
Prevenir alucinações quando os documentos recuperados forem irrelevantes ou de baixa similaridade.

#### 🔧 Como Implementar:

1. **Adicionar Limiar de Relevância (Score Thresholding):**
   No serviço RAG (`backend/app/services/rag_service.py`):
   ```python
   SCORE_THRESHOLD = 0.015  # Limiar mínimo RRF para considerar o contexto válido

   def generate_rag_response(query: str, department: str = None):
       docs = hybrid_search(query, department=department)
       max_score = docs[0]['rrf_score'] if docs else 0.0

       if max_score < SCORE_THRESHOLD:
           return {
               "answer": "Não foi possível localizar essa informação nas políticas e manuais internos da empresa.",
               "sources": [],
               "fallback_triggered": True
           }
       
       # Caso contrário, executa o prompt grounding padrão com Gemini
       ...
   ```

---

### 🟢 Fase 2.5: Ingestão Multiformato & RAG Multimodal (Visão & OCR)

#### 🎯 Objetivo
Permitir a leitura nativa de documentos Office (`.docx`, `.pptx`, `.xlsx`) e o fatiamento multimodal de imagens/PDFs escaneados (`.png`, `.jpg`, PDFs sem camada de texto).

#### 🔧 Como Implementar:

1. **Instalar Dependências de Parsing:**
   ```bash
   pip install python-docx python-pptx openpyxl pypdfium2 pillow
   ```

2. **Implementação do Extrator Multiformato (`backend/app/services/parsers.py`):**
   ```python
   from docx import Document
   from pptx import Presentation
   import openpyxl

   def parse_docx(file_path: str) -> str:
       doc = Document(file_path)
       return "\n".join([p.text for p in doc.paragraphs if p.text.strip()])

   def parse_pptx(file_path: str) -> str:
       prs = Presentation(file_path)
       text = []
       for slide in prs.slides:
           for shape in slide.shapes:
               if hasattr(shape, "text"):
                   text.append(shape.text)
       return "\n".join(text)

   def parse_xlsx(file_path: str) -> str:
       wb = openpyxl.load_workbook(file_path, data_only=True)
       text = []
       for sheet in wb.sheetnames:
           ws = wb[sheet]
           for row in ws.iter_rows(values_only=True):
               row_text = " | ".join([str(cell) for cell in row if cell is not None])
               if row_text:
                   text.append(row_text)
       return "\n".join(text)
   ```

3. **Leitura Multimodal de Imagens e Diagramas via Gemini Vision (`backend/app/services/vision_parser.py`):**
   Para arquivos de imagem ou diagramas complexos em PDFs:
   ```python
   import google.generativeai as genai
   from PIL import Image

   def extract_text_from_image(image_path: str) -> str:
       model = genai.GenerativeModel("gemini-1.5-flash")
       img = Image.open(image_path)
       prompt = "Descreva detalhadamente o conteúdo textual, tabelas e diagramas presentes nesta imagem corporativa para indexação em um sistema de busca."
       response = model.generate_content([prompt, img])
       return response.text
   ```

---

## 📈 Resultados da Fase 2.1 — Linha de Base da Recuperação

Gerado com `python -m evaluation.evaluate_retrieval --label baseline_dense --save` (busca vetorial pura, e5 + cosseno, chunks de 500 caracteres). Relatório completo: [`evaluation/reports/baseline_dense.json`](../evaluation/reports/baseline_dense.json).

| Recorte | Hit@1 | Hit@3 | Hit@5 | MRR | n |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Geral** | 90% | 98% | 98% | 0,940 | 40 |
| Factual | 92% | 97% | 97% | 0,947 | 36 |
| Código do documento | 67% | 100% | 100% | 0,833 | 3 |
| Multi-documento | 100% | 100% | 100% | 1,000 | 1 |

**Leitura dos resultados:**

1. **A busca densa já é forte** neste corpus pequeno e bem estruturado. A busca híbrida (2.2) precisa superar estes números para se justificar.
2. **A única falha real é a q20** ("meta de NPS"): o QUA-001 aparece só na 10ª posição. Siglas são um ponto fraco conhecido de embeddings e o caso de uso clássico do BM25.
3. **Perguntas citando o código** (QUA-004, TI-002, FIN-002) acertam no top-3, mas nem sempre no top-1 (Hit@1 de 67%): outro alvo do BM25.
4. **Um limiar simples de similaridade não separa perguntas sem resposta.** O score de topo das perguntas respondíveis vai de 0,825 a 0,885 (média 0,856); o das sem resposta, de 0,803 a 0,853 (média 0,830). As faixas se sobrepõem: o e5 comprime todos os scores entre ~0,80 e ~0,89. **Impacto na 2.4:** o `SCORE_THRESHOLD` precisa ser calibrado com estes dados e provavelmente combinado com outra verificação (por exemplo, o próprio LLM avaliando se o contexto responde à pergunta), em vez de um limiar fixo isolado.

---

## 📈 Resultados da Fase 2.2 — Busca Híbrida (BM25 + RRF)

Gerado com `python -m evaluation.evaluate_retrieval --mode <dense|sparse|hybrid> --save`, mesmo gold dataset e mesmo índice da linha de base. Relatórios: [`sparse_bm25.json`](../evaluation/reports/sparse_bm25.json) e [`hybrid_rrf.json`](../evaluation/reports/hybrid_rrf.json).

| Busca | Hit@1 | Hit@3 | Hit@5 | MRR | Hit@1 (código) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Densa (linha de base) | 90% | 98% | 98% | 0,940 | 67% |
| Só BM25 | 80% | 90% | 92% | 0,868 | 67% |
| **Híbrida (RRF, k=60)** | **95%** | **100%** | **100%** | **0,975** | **100%** |

**Como funciona:** cada busca traz 20 candidatos; o RRF soma `1 / (60 + posição)` de cada chunk nas duas listas e fica com os melhores. Chunks que só o BM25 encontrou recebem a similaridade cosseno calculada à parte, para que a API continue mostrando um score de fonte coerente.

**Leitura dos resultados:**

1. **A híbrida supera as duas buscas isoladas.** O BM25 sozinho é pior que a densa (erra perguntas parafraseadas, como q11, q29 e q33), mas os erros dos dois não coincidem, e a fusão aproveita o melhor de cada um.
2. **A q20 (NPS) foi de 10º para 1º lugar**, e as perguntas por código chegaram a 100% de Hit@1: exatamente os casos previstos na 2.1.
3. **Restam duas perguntas em 2º lugar** (q16 e q33), ambas com o documento certo logo atrás de um vizinho de assunto. Nada ficou fora do top-3.
4. **Não houve ajuste fino de parâmetros** (k=60 e 20 candidatos são os valores-padrão da literatura). Ajustá-los olhando para estas 40 perguntas seria sobreajustar ao gold dataset.
5. **O fallback continua sem solução por limiar.** Com a híbrida, o score de topo das respondíveis vai de 0,815 a 0,885 e o das sem resposta chega a 0,853: a sobreposição da 2.1 permanece.

---

## 📈 Resultados da Fase 2.3 — Avaliação das Respostas (LLM como Juiz)

Gerado com `python -m evaluation.evaluate_answers --top-k <3|5> --save`: para cada pergunta do gold dataset, o pipeline completo (busca híbrida + geração) responde, e um LLM juiz compara a resposta com o gabarito e com o contexto recuperado. Relatórios: [`answers_judge_k3.json`](../evaluation/reports/answers_judge_k3.json) e [`answers_judge_k5.json`](../evaluation/reports/answers_judge_k5.json).

**Critérios do juiz:** *correção* (bate com o gabarito?), *fidelidade* (tudo está no contexto, ou houve alucinação?) e *recusa* (disse que não tem a informação?). A presença de citação é verificada por regex, sem LLM.

| Configuração | Corretas | Correção média | Fidelidade | Recusas indevidas | Citam fonte | Sem resposta recusadas |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Híbrida, `top_k=3` | 88% | 0,90 | 1,00 | 8% | 100% | 100% |
| **Híbrida, `top_k=5`** (novo padrão) | **98%** | **0,99** | **1,00** | **0%** | **100%** | **100%** |

*Respondíveis: n=40; sem resposta: n=5. LLM e juiz: `nvidia/nemotron-3.5-super-vl:free` via OpenRouter.*

**Leitura dos resultados:**

1. **Nenhuma alucinação.** Fidelidade 1,00 nas 90 respostas avaliadas: quando o contexto não tem a resposta, o modelo diz que não sabe em vez de inventar. As 5 perguntas sem resposta foram todas recusadas corretamente.
2. **Os erros com `top_k=3` eram de contexto, não de geração.** Nas 3 recusas indevidas (q20, q21, q37) o documento certo estava no topo, mas o *trecho* com a resposta ficou em 4º ou 5º lugar. No caso da q20, o chunking de 500 caracteres partiu a tabela do QUA-001 ao meio ("Índice de Satisfação" num chunk, "(NPS) ≥ 85%" no seguinte). O Hit@k da 2.1/2.2 não enxerga isso porque mede por documento.
3. **Com `top_k=5`, 4 dos 5 erros somem** e nenhuma pergunta sem resposta passa a ser respondida com invenção. Por isso o padrão da API e da interface passou para 5.
4. **Resta a q37** ("O que diz o procedimento QUA-004?"), parcial: perguntas que pedem o resumo de um documento inteiro precisam de mais trechos do que uma busca por similaridade entrega. Candidatos futuros: chunks maiores ou que respeitem seções/tabelas, ou buscar o documento inteiro quando a pergunta cita só o código.
5. **Impacto na 2.4:** o próprio LLM já recusa corretamente as perguntas sem resposta (100%), algo que o limiar de score não conseguiu separar (ver 2.1). O fallback pode se apoiar nessa recusa em vez de num `SCORE_THRESHOLD` fixo.

**Limitações:** o juiz é o mesmo modelo que gera as respostas (viés de autoavaliação; use `--judge-model` ou `JUDGE_MODEL` para outro modelo), as justificativas foram conferidas manualmente nos casos de erro, e 45 perguntas dão uma estimativa com margem de erro de alguns pontos percentuais.

---

## 📈 Resultados da Fase 2.4 — Fallback e Autocorreção

**Por que não um limiar de score:** a 2.1 mostrou que os scores de perguntas com e sem resposta se sobrepõem, e a 2.3 que o próprio LLM já recusa corretamente as perguntas sem resposta. Quem lê o texto (o LLM) decide se o contexto responde; o score só mede semelhança.

**Como funciona:**
1. O prompt instrui o LLM a começar com `[SEM_RESPOSTA]` quando o contexto não traz a informação. A API remove o marcador e devolve `answer_found: false`.
2. Antes de desistir, uma 2ª tentativa com o contexto ampliado: 10 trechos da busca + o trecho anterior e o seguinte de cada um dos 5 primeiros (recupera tabelas cortadas pelo chunking), até 15 trechos.
3. Se ainda não houver resposta, a interface mostra um aviso e lista as fontes como "documentos relacionados"; a auditoria grava `answer_found = false`, o que permite listar as lacunas da base documental.

Gerado com `python -m evaluation.evaluate_answers --save` (relatório: [`answers_judge_k5_crag.json`](../evaluation/reports/answers_judge_k5_crag.json)):

| Configuração | Corretas | Fidelidade | Recusas indevidas | Sem resposta recusadas | Marcador = juiz |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 2.3: `top_k=5` | 98% | 1,00 | 0% | 100% | — |
| **2.4: `top_k=5` + autocorreção** | **95%** | **1,00** | **0%** | **100%** | **100%** |

**Leitura dos resultados:**

1. **O marcador é confiável:** em 45 de 45 perguntas, `answer_found` concordou com a leitura do juiz. A interface e a auditoria podem confiar nele.
2. **A 2ª tentativa funciona quando há o que resgatar.** Com `top_k=5` ela só disparou nas 5 perguntas sem resposta e, corretamente, não inventou nada. Para ver o resgate, rodamos com `top_k=3`, que reproduz as falhas da 2.3: **q20 (NPS) e q21 (24 meses), antes recusadas, passaram a ser respondidas corretamente** na 2ª tentativa. Com o `top_k=5` padrão ela fica como rede de segurança, ao custo de uma chamada extra ao LLM só quando não há resposta.
3. **A queda de 98% para 95% não vem da 2.4:** são as perguntas q30 e q37, parciais, nenhuma das quais passou pela 2ª tentativa (o código delas é idêntico ao da 2.3). A q30 alterna entre correta e parcial de uma rodada para outra: é a variação do próprio modelo, e cada pergunta vale 2,5 pontos.
4. **A avaliação pegou um bug durante o desenvolvimento:** quando a 2ª tentativa também falhava, a primeira versão devolvia o texto escrito com 15 trechos junto das fontes da 1ª tentativa (5 trechos), e a resposta citava coisas que o usuário não via (fidelidade 0,70 nas perguntas sem resposta). Corrigido: nesse caso vale o texto da 1ª tentativa, coerente com as fontes mostradas (fidelidade 1,00).

---

## 📊 Matriz Comparativa de Capacidades

| Recurso / Funcionalidade | Fase 1 (MVP Atual) | Fase 2 (Evolução Completa) |
| :--- | :--- | :--- |
| **Arquivos Suportados** | Apenas PDFs textuais (`PyMuPDF`) | **PDFs, DOCX, PPTX, XLSX, PNG, JPG e PDFs Escaneados** |
| **Algoritmo de Recuperação** | Busca Vetorial Pura (ChromaDB) | **Busca Híbrida (Dense ChromaDB + Sparse BM25 via RRF)** |
| **Capacidade Multimodal** | Nenhuma | **Extração de Diagramas/Tabelas via Gemini 1.5 Flash Vision** |
| **Filtro de Contexto** | Busca global | **Filtragem por Metadados (Departamento, Código do Doc)** |
| **Qualidade & Métricas** | Validação manual ad-hoc | **Avaliação Automatizada (LLM as a Judge / Faithfulness)** |
| **Prevenção de Alucinação** | Prompt simples | **Score Thresholding + Guardrails de Fallback** |

---

## 🛠️ Checklist de Execução

- [x] **2.1.1** Criar o gold dataset com 25+ pares de pergunta e resposta → [`evaluation/gold_dataset.json`](../evaluation/gold_dataset.json) (45 perguntas).
- [x] **2.1.2** Injetar `department` e `doc_code` (e `doc_title`, `file_type`) nos metadados do ChromaDB.
- [x] **2.1.3** Script de avaliação da recuperação (Hit@k / MRR) e linha de base registrada (ver *Resultados da Fase 2.1*).
- [x] **2.2.1** Instalar `rank-bm25` e criar `backend/app/services/bm25_service.py` (tokenização sem acentos e sem stopwords; título do documento entra no índice).
- [x] **2.2.2** Implementar a fusão RRF em `backend/app/services/hybrid_retrieval.py` e usá-la na API (`RETRIEVAL_MODE=hybrid`, padrão). Resultado: ver *Resultados da Fase 2.2*.
- [x] **2.3.1** Avaliação das respostas com LLM como juiz → [`evaluation/evaluate_answers.py`](../evaluation/evaluate_answers.py) e [`evaluation/judge.py`](../evaluation/judge.py), usando o mesmo cliente OpenAI-compatível do sistema (qualquer provedor, não só Gemini). Resultado: ver *Resultados da Fase 2.3*.
- [x] **2.3.2** `top_k` padrão da API e da interface ajustado de 3 para 5, com base na avaliação.
- [x] **2.4.1** Fallback com resposta segura → em vez de `SCORE_THRESHOLD` (descartado pelos dados da 2.1 e 2.3), o LLM marca `[SEM_RESPOSTA]` e a API devolve `answer_found`; aviso na interface e coluna `answer_found` na auditoria (migração Alembic).
- [x] **2.4.2** Autocorreção (*Corrective RAG*) em [`backend/app/services/rag_pipeline.py`](../backend/app/services/rag_pipeline.py): sem resposta na 1ª tentativa → 2ª com contexto ampliado (10 trechos + vizinhos, teto de 15). Resultado: ver *Resultados da Fase 2.4*.
- [ ] **2.5.1** Instalar `python-docx`, `python-pptx`, `openpyxl`, `Pillow`.
- [ ] **2.5.2** Criar os parsers multiformato em `backend/app/services/parsers.py`.
- [ ] **2.5.3** Criar o extrator multimodal de imagens em `backend/app/services/vision_parser.py`.