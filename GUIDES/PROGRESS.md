# Registro de Progresso — KnowledgeHub AI

## 1. Visão Geral do Status

* **Status Atual:** MVP consolidado — Fases 1 a 7 + Fase 1.5 (consolidação) concluídas.
* **Última Atualização:** 04/12/2026.
* **Próxima Etapa:** Fase 2 concluída (2.1 a 2.5). Evoluções sugeridas na seção 4.

## 2. Histórico de Entregas Realizadas

### Sprint 1 — Preparação Documental e Planejamento
* Status: **Concluída em 04/11/2026**
* [x] Definição do cenário corporativo fictício (ABC Indústria e Serviços Ltda.).
* [x] Organização da base documental inicial.
* [x] Elaboração do manifesto da visão do projeto (`docs/PROJECT.md`).
* [x] Definição da arquitetura de monólito modular (`docs/ARCHITECTURE.md`).
* [x] Documentação da stack tecnológica e justificativa das escolhas (`docs/TECHNOLOGY-STACK.md`).
* [x] Elaboração do plano sequencial de implementação em 7 fases (`docs/IMPLEMENTATION-PLAN.md`).
* [x] Definição das diretrizes de trabalho e mentoria do agente de IA (`docs/AGENT-GUIDELINES.md`).
* [x] Definição da estratégia de testes, critérios de aceite e rastreabilidade (`docs/VALIDATION.md`).

### Sprint 2 — Backend, Ingestão & RAG Pipeline (Fases 1–5)
* Status: **Concluída em 05/11/2026**
* [x] **Fase 1:** Setup da infraestrutura FastAPI, PostgreSQL (`docker-compose.yml`) e rotas base (`/health`).
* [x] **Fase 2:** Implementação do script de ingestão e fatiamento documental de PDFs corporativos em `data/docs/`.
* [x] **Fase 3:** Indexação vetorial com o modelo `intfloat/multilingual-e5-large` e armazenamento persistente no ChromaDB (`knowledgehub_docs`).
* [x] **Fase 4:** Modelagem e implementação de auditoria assíncrona em PostgreSQL via SQLAlchemy na tabela `public.query_logs`.
* [x] **Fase 5:** Orquestração do pipeline RAG na rota `POST /api/v1/query` integrada ao LLM Gemini com citação explícita de fontes (documento e página).

### Sprint 3 — Interface Web & Validação E2E (Fases 6–7)
* Status: **Concluída em 05/11/2026**
* [x] **Fase 6:** Interface web interativa construída em Streamlit com suporte a seleção de $Top-K$, monitoramento de status de saúde e renderização de cartões de evidência.
* [x] **Fase 7:** Correção de alinhamento de diretórios absolutos (`__file__`), testes de integração de ponta a ponta (E2E) e validação final da persistência do log no PostgreSQL.

### Sprint 4 — Fase 1.5: Consolidação do MVP
* Status: **Concluída em 04/12/2026**
* [x] `requirements.txt` completo (SQLAlchemy, asyncpg, Alembic, cliente OpenAI, Streamlit): o projeto instala a partir de um clone limpo.
* [x] Configuração centralizada em `backend/app/core/config.py` (pydantic-settings); `.env.example`, `docker-compose.yml`, Alembic e README alinhados.
* [x] LLM desacoplado do provedor: `LLMService` com `LLM_BASE_URL`/`LLM_MODEL` (OpenRouter por padrão, Gemini opcional).
* [x] Correção dos prefixos do e5 (`passage:` na indexação, `query:` na busca), embeddings normalizados e coleção com métrica cosseno.
* [x] Pipeline de ingestão único (`pdf_processor` + `ChromaManager`), IDs de chunk estáveis e reconstrução completa da coleção (30 PDFs → 219 chunks).
* [x] API com `lifespan`, chamadas bloqueantes fora do event loop (`run_in_threadpool`) e fontes deduplicadas com trecho de evidência e score.
* [x] Remoção de código morto (router de chat simulado, router RAG quebrado, cópias de arquivo) e da pasta `Docs/` duplicada.
* [x] Suíte de testes com pytest (30 testes: chunking, configuração, LLMService e endpoints da API com dublês de ChromaDB/LLM/PostgreSQL).
* [x] CI no GitHub Actions (`ruff check` + `pytest`) a cada push no `master` e em pull requests.
* [x] Correção de compatibilidade revelada pelos testes: `numpy<2` (exigido pelo ChromaDB 0.4.x) e `httpx<0.28` (TestClient do Starlette 0.36).
* [x] Codespaces automatizado (`.env`, PostgreSQL e migração na criação do ambiente) e guias antigos sinalizados com nota de atualização.

### Sprint 5 — Fase 2.1: Metadados & Gold Dataset
* Status: **Concluída em 04/12/2026**
* [x] Metadados `doc_code`, `department`, `doc_title` e `file_type` extraídos do nome do arquivo (padrão do QUA-002) e gravados em cada chunk.
* [x] Gold dataset com 45 perguntas (`evaluation/gold_dataset.json`): 36 factuais, 3 citando o código do documento, 1 multi-documento e 5 sem resposta, cobrindo os 7 departamentos.
* [x] Script `evaluation/evaluate_retrieval.py` com Hit@1/3/5 e MRR, por categoria, e distribuição dos scores para calibrar o fallback.
* [x] Linha de base registrada: Hit@1 90%, Hit@3 98%, MRR 0,940. Detalhes no guia da Fase 2.

### Sprint 6 — Fase 2.2: Busca Híbrida (BM25 + RRF)
* Status: **Concluída em 04/12/2026**
* [x] `bm25_service.py`: índice BM25 em memória, montado a partir dos chunks do ChromaDB (tokenização sem acentos e sem stopwords).
* [x] `hybrid_retrieval.py`: fusão por Reciprocal Rank Fusion (k=60, 20 candidatos por busca), com a mesma interface do `ChromaManager`.
* [x] API usa a busca híbrida por padrão (`RETRIEVAL_MODE=hybrid`; `dense` volta à busca vetorial pura). `/health` informa o modo.
* [x] Avaliação com `--mode dense|sparse|hybrid`: a híbrida chegou a Hit@1 95%, Hit@3 100%, MRR 0,975 (densa: 90% / 98% / 0,940).

### Sprint 7 — Fase 2.3: Avaliação das Respostas (LLM como Juiz)
* Status: **Concluída em 04/12/2026**
* [x] `evaluation/judge.py`: prompt do juiz (correção, fidelidade, recusa), leitura tolerante do JSON e métricas agregadas; citação de fonte verificada por regex.
* [x] `evaluation/evaluate_answers.py`: roda busca + geração + juiz para as 45 perguntas, salva a cada pergunta e retoma com `--resume`.
* [x] `LLMService.chat()` genérico, usado pela geração e pelo juiz; `JUDGE_MODEL` opcional no `.env`.
* [x] Resultado com `top_k=3`: 88% corretas, fidelidade 1,00. Os erros vinham de o trecho com a resposta ficar fora dos 3 primeiros.
* [x] `top_k` padrão da API e da interface passou para 5: 98% corretas, 0% de recusas indevidas, perguntas sem resposta continuam 100% recusadas.

### Sprint 8 — Fase 2.4: Fallback e Autocorreção
* Status: **Concluída em 04/12/2026**
* [x] Marcador `[SEM_RESPOSTA]` no prompt; a API o remove e devolve `answer_found` e `context_expanded`.
* [x] `RAGPipeline`: sem resposta na 1ª tentativa → 2ª com 10 trechos + vizinhos (teto de 15). Configurável com `CORRECTIVE_RAG`.
* [x] Interface: aviso quando a informação não está nos documentos; fontes viram "documentos relacionados".
* [x] Auditoria: coluna `answer_found` em `query_logs` (migração Alembic `b7d41c2e9a10`), para listar as lacunas da base.
* [x] Avaliação: marcador concorda com o juiz em 100%; 0% de recusas indevidas; sem resposta 100% recusadas com fidelidade 1,00; com `top_k=3`, a 2ª tentativa resgata q20 e q21.

### Sprint 9 — Fase 2.5: Ingestão Multiformato e Imagens
* Status: **Concluída em 04/12/2026**
* [x] `parsers.py`: leitores de Word (parágrafos e tabelas na ordem), PowerPoint (página = slide, com notas), Excel (página = aba, cabeçalhos repetidos por linha), TXT/Markdown, imagens e PDF escaneado.
* [x] `vision_parser.py`: imagens e páginas sem texto transcritas pelo mesmo LLM (modelo com entrada de imagem), com cache por hash. `VISION_ENABLED` e `VISION_MODEL` no `.env`.
* [x] `ingest.py` aceita todos os formatos; arquivo com erro não interrompe a ingestão.
* [x] `scripts/generate_sample_docs.py`: seis documentos fictícios, um por formato; gold dataset 1.1 com 10 perguntas `multiformato`.
* [x] Avaliação (55 perguntas): as 10 `multiformato` acham o documento em 1º lugar e têm 100% de respostas corretas, com fidelidade 1,00. No geral: 96% corretas, Hit@3 100%. O Hit@1 das perguntas antigas caiu de 95% para 90% porque os documentos novos competem com os antigos.

## 3. Matriz de Acompanhamento do `IMPLEMENTATION-PLAN.md`

| Fase | Descrição | Status | Data de Conclusão |
| :--- | :--- | :---: | :---: |
| **Fase 1** | Setup do Ambiente & Estrutura Backend | **Concluída** | 04/11/2026 |
| **Fase 2** | Processamento de PDF & Chunking Estruturado | **Concluída** | 05/11/2026 |
| **Fase 3** | Embeddings Locais & Banco Vetorial ChromaDB | **Concluída** | 05/11/2026 |
| **Fase 4** | Persistência Relacional de Metadados (PostgreSQL) | **Concluída** | 05/11/2026 |
| **Fase 5** | Pipeline RAG & Integração com Gemini API | **Concluída** | 05/11/2026 |
| **Fase 6** | Interface Web (Streamlit Dashboard & Chat) | **Concluída** | 05/11/2026 |
| **Fase 7** | Testes, Validação Final & Portfólio | **Concluída** | 05/11/2026 |

## 4. Próximos Passos Sugeridos (Evoluções Futuras)

Com o MVP completamente validado e operacional, as etapas futuras de evolução do produto englobam:

1. ~~**Busca Híbrida:** Combinação de busca semântica vetorial com BM25 (keyword search).~~ Concluída na Fase 2.2.
2. **Filtros por Departamento:** Restrição de consulta por metadados de acesso de usuários.
3. ~~**Métricas RAG:** Avaliação quantitativa de qualidade de recuperação (e.g., Ragas, TruLens).~~ Concluída nas Fases 2.1 a 2.3 (Hit@k/MRR e LLM como juiz).
