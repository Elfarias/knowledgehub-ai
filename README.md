# 🧠 KnowledgeHub AI — Assistente Corporativo de Conhecimento

> **Plataforma open-source de inteligência documental corporativa baseada em RAG (Retrieval-Augmented Generation), projetada para consulta em linguagem natural com rastreabilidade total de evidências.**

---

## 📌 Visão Geral do Projeto

O **KnowledgeHub AI** foi desenvolvido para resolver o desafio corporativo de localização rápida e precisa de informações em bases documentais extensas. O sistema extrai e indexa políticas, manuais e procedimentos internos de uma empresa fictícia (*ABC Indústria e Serviços Ltda.*), permitindo que colaboradores tirem dúvidas em linguagem natural.

Diferente de sistemas convencionais de chat sobre PDFs, o KnowledgeHub AI prioriza a **rastreabilidade e a transparência**: toda resposta gerada apresenta as **fontes exatas**, indicando o nome do documento original, o número da página e o trecho de evidência utilizado.

---

## 🏗️ Arquitetura da Solução

O sistema adota o padrão de **Monólito Modular (Modular Monolith)**, executado localmente via Docker Compose (PostgreSQL) e scripts Python. A arquitetura foi concebida sem frameworks de abstração "caixa-preta" (sem LangChain ou LlamaIndex), garantindo total visibilidade e controle sobre cada etapa do pipeline RAG.

```mermaid
flowchart TD
    USER[👤 Usuário / Colaborador]

    subgraph APP ["🏢 Ambiente Local (Python / Docker)"]
        direction TB
        FRONT[🖥️ Frontend Web — Streamlit]
        API[⚡ Backend REST API — FastAPI]
        
        subgraph MODULES ["⚙️ Módulos de Negócio (Backend)"]
            direction LR
            DOC[📁 Gestão Documental]
            ING[⚙️ Ingestão & Chunking]
            RAG[🧠 Motor RAG]
            CHAT[💬 Chat & Histórico]
        end
        
        subgraph STORAGE ["💾 Persistência & Embeddings"]
            direction LR
            PG[(🗄️ PostgreSQL<br/>Logs & Auditoria)]
            CH[(🔍 ChromaDB<br/>Banco Vetorial)]
            FS[(📄 Filesystem<br/>Documentos Originais)]
            EMB[🔤 Embeddings<br/>multilingual-e5-large]
        end
    end

    LLM[🤖 LLM via API compatível com OpenAI<br/>OpenRouter / Gemini]

    USER <--> FRONT
    FRONT <--> API
    API --> MODULES

    ING --> FS
    ING --> EMB
    ING --> CH

    RAG --> CH
    RAG --> LLM

    CHAT --> PG
    CHAT --> RAG

    classDef userStyle fill:#4A90E2,stroke:#1C5296,stroke-width:2px,color:#fff,font-weight:bold;
    classDef apiStyle fill:#2E7D32,stroke:#1B5E20,stroke-width:2px,color:#fff,font-weight:bold;
    classDef moduleStyle fill:#FFF3E0,stroke:#E65100,stroke-width:1px,color:#000;
    classDef dataStyle fill:#E1F5FE,stroke:#0288D1,stroke-width:1px,color:#000;
    classDef llmStyle fill:#7B1FA2,stroke:#4A148C,stroke-width:2px,color:#fff,font-weight:bold;

    class USER userStyle;
    class API apiStyle;
    class DOC,ING,RAG,CHAT moduleStyle;
    class PG,CH,FS,EMB dataStyle;
    class LLM llmStyle;
```

---

## 🛠️ Stack Tecnológica

| Camada | Tecnologia | Função no Sistema |
| :--- | :--- | :--- |
| **Backend & API** | Python 3.11 + FastAPI | API RESTful assíncrona responsável pela orquestração do pipeline RAG. |
| **Frontend Web** | Streamlit | Interface interativa de chat com painel de métricas e suporte a $Top-K$. |
| **Banco Vetorial** | ChromaDB (Local/Embedded) | Armazenamento persistente de embeddings e busca por similaridade de cosseno (`hnsw:space=cosine`). |
| **Embeddings** | `intfloat/multilingual-e5-large` | Modelo aberto de 1024 dimensões executado 100% localmente via PyTorch, com os prefixos `passage:`/`query:` exigidos pelo e5. |
| **Provedor LLM** | API compatível com OpenAI (OpenRouter por padrão; Gemini opcional) | Geração de respostas fundamentadas no contexto. Provedor e modelo configuráveis via `.env`. |
| **Banco Relacional** | PostgreSQL 16 | Auditoria assíncrona e registro de logs de consultas. |
| **Leitura de documentos** | PyMuPDF, python-docx, python-pptx, openpyxl | PDF, Word, PowerPoint, Excel, TXT/Markdown e imagens, com rastreabilidade por página (slide no PowerPoint, aba no Excel). |
| **Visão** | Mesmo LLM (modelo com entrada de imagem) | Transcreve imagens, fluxogramas e PDFs escaneados na ingestão; as transcrições ficam em cache. |

---

## ☁️ Execução Instantânea via GitHub Codespaces

Para experimentar o projeto imediatamente sem a necessidade de instalar Python, Docker ou dependências na sua máquina local, utilize o **GitHub Codespaces**:

1. Abra o repositório no Codespaces: [![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/Elfarias/knowledgehub-ai)
2. O ambiente é preparado automaticamente: contêiner Python 3.11, instalação do `requirements.txt`, criação do `.env` a partir do `.env.example`, subida do PostgreSQL e criação da tabela de auditoria (`alembic upgrade head`).
3. Edite o `.env` e preencha sua `LLM_API_KEY`.
4. No terminal, indexe os documentos e suba a API e a interface (dois terminais):
   ```bash
   cd backend && python ingest.py && uvicorn app.main:app --port 8000
   ```
   ```bash
   streamlit run frontend/app.py
   ```
5. As portas **8000** (API FastAPI) e **8501** (Interface Streamlit) são encaminhadas automaticamente para o navegador.

---

## 🗺️ Guia Sequencial de Construção por Fases (`GUIDES/`)

Para desenvolvedores e entusiastas que desejam entender ou reproduzir o processo de construção do KnowledgeHub AI, cada fase foi documentada em detalhes na pasta `GUIDES/`. A Fase 1 (MVP) foi construída em sete etapas, cada uma com seu guia; a Fase 2 tem um guia único, com as etapas 2.1 a 2.6:

| Fase | Etapa | Descrição | Documento de Guia Passo a Passo | Status |
| :---: | :---: | :--- | :--- | :---: |
| **1 — MVP** | 01 | Setup do Ambiente, Infraestrutura & Backend | 📜 [**PROJECT.md**](GUIDES/PROJECT.md) & ⚙️ [**TECHNOLOGY_STACK.md**](GUIDES/TECHNOLOGY_STACK.md) | 🟢 Concluída |
| **1 — MVP** | 02 | Ingestão, Extração de PDFs & Chunking | 📑 [**DOCUMENT_PROCESSING.md**](GUIDES/DOCUMENT_PROCESSING.md) | 🟢 Concluída |
| **1 — MVP** | 03 | Embeddings Locais & Motor de Recuperação | 🔍 [**Fase 3 — Motor de Recuperação**](GUIDES/PHASE-3-RETRIEVAL.md) | 🟢 Concluída |
| **1 — MVP** | 04 | Pipeline RAG & Integração LLM Gemini | 🤖 [**Geração RAG com Google Gemini**](GUIDES/Geração%20RAG%20com%20Google%20Gemini.md) | 🟢 Concluída |
| **1 — MVP** | 05 | Exposição via FastAPI Production-Grade | ⚡ [**Resumo de Execução - Fase 5: FastAPI**](GUIDES/PHASE_5_FastAPI.md) | 🟢 Concluída |
| **1 — MVP** | 06 e 07 | Interface Web (Streamlit) & Validação E2E | 🖥️ [**Fase 6 & 7 — Interface Web e Validação E2E**](GUIDES/PHASE%206_7.md) | 🟢 Concluída |
| **1.5 — Consolidação** | — | Dependências, configuração única, ingestão unificada, testes automatizados e CI | 📊 [**PROGRESS.md**](GUIDES/PROGRESS.md) | 🟢 Concluída |
| **2 — RAG Avançado** | 2.1 a 2.6 | Metadados e gold dataset, busca híbrida, avaliação com LLM como juiz, fallback e autocorreção, multiformato e filtro por departamento | 🗺️ [**Fase 2 - RAG Avaliacao Corporativa**](GUIDES/Fase%202%20-%20RAG%20Avaliacao%20Corporativa.md) | 🟢 Concluída |

---

## 🚀 Como Executar Localmente (Quick Start)

### 1. Pré-requisitos
* Python 3.11 ou 3.12 instalado.
* Docker Desktop ativo (para o PostgreSQL).
* Chave de API de um provedor compatível com OpenAI — por padrão [OpenRouter](https://openrouter.ai/keys) (há modelos gratuitos); Google Gemini também funciona.

### 2. Clonar o Repositório e Configurar o Ambiente Virtual
```bash
git clone https://github.com/Elfarias/knowledgehub-ai.git
cd knowledgehub-ai

# Criar e ativar o ambiente virtual
python -m venv venv
.\venv\Scripts\Activate.ps1      # Windows (PowerShell)
# source venv/bin/activate       # Linux / macOS

# Instalar dependências
pip install -r backend/requirements.txt
```

### 3. Configurar Variáveis de Ambiente
Copie `.env.example` para `.env` na raiz do projeto e preencha a chave do LLM:
```env
LLM_API_KEY=sua_chave_aqui
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=nvidia/nemotron-3.5-super-vl:free
DATABASE_URL=postgresql+asyncpg://postgres:postgrespassword@localhost:5432/knowledgehub
```
Toda a configuração é lida em um único lugar: [`backend/app/core/config.py`](backend/app/core/config.py). Para usar o Gemini, veja as linhas comentadas no `.env.example`.

### 4. Inicializar Serviços (Ordem Recomendada)
Execute os seguintes comandos em terminais distintos:

* **Terminal 1 — Banco de Dados (PostgreSQL) e tabela de auditoria:**
  ```bash
  docker compose up -d
  alembic upgrade head
  ```

* **Terminal 2 — Ingestão (popula o ChromaDB com os documentos de `backend/data/docs/`):**
  ```bash
  cd backend
  python ingest.py
  ```
  A ingestão reconstrói a coleção do zero a cada execução (na primeira vez também baixa o modelo de embeddings, ~2 GB).

  Formatos aceitos: `.pdf`, `.docx`, `.pptx`, `.xlsx`, `.txt`, `.md`, `.png`, `.jpg`/`.jpeg`. Imagens e páginas de PDF sem texto (escaneadas) são transcritas pelo modelo de visão, o que exige `LLM_API_KEY`; com `VISION_ENABLED=false` elas são ignoradas. As transcrições ficam em `backend/data/vision_cache.json`, então reindexar não chama o modelo de novo.

  Os documentos de exemplo nos outros formatos foram gerados por `python scripts/generate_sample_docs.py`.

* **Terminal 3 — Servidor API Backend (FastAPI):**
  ```bash
  cd backend
  uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
  ```

* **Terminal 4 — Interface Web (Streamlit):**
  ```bash
  streamlit run frontend/app.py
  ```

Acesse a interface no seu navegador em: **`http://localhost:8501`**

### 5. Testes e Qualidade de Código
Na raiz do projeto, com o ambiente virtual ativo:
```bash
pytest          # testes automatizados (pasta tests/)
ruff check .    # lint
```
Para medir a **qualidade da busca** contra o gold dataset (requer o ChromaDB indexado, não chama o LLM):
```bash
python -m evaluation.evaluate_retrieval                 # busca híbrida (padrão da API)
python -m evaluation.evaluate_retrieval --mode dense    # compara com a busca só por embeddings
```
Os resultados de referência estão no [guia da Fase 2](GUIDES/Fase%202%20-%20RAG%20Avaliacao%20Corporativa.md#-resultados-da-fase-22--busca-híbrida-bm25--rrf): a busca híbrida (embeddings + BM25) acerta o documento no 1º resultado em 95% das perguntas, contra 90% da busca vetorial pura.

Para avaliar as **respostas** com um LLM como juiz (chama o LLM: ~110 requisições por rodada completa, alguns minutos com o modelo gratuito):
```bash
python -m evaluation.evaluate_answers --limit 5     # teste rápido
python -m evaluation.evaluate_answers --save        # rodada completa (retome com --resume)
```
Na última rodada (Fase 2.5, 55 perguntas), [96% das respostas estavam corretas, sem nenhuma alucinação](GUIDES/Fase%202%20-%20RAG%20Avaliacao%20Corporativa.md#-resultados-da-fase-25--multiformato-e-imagens), todas as 10 perguntas sobre os formatos novos foram respondidas corretamente e as perguntas sem resposta nos documentos foram todas recusadas.

Os testes usam dublês para o ChromaDB, o LLM e o PostgreSQL: rodam em segundos, sem chave de API, banco ou download do modelo. O mesmo par de comandos roda no **GitHub Actions** ([.github/workflows/ci.yml](.github/workflows/ci.yml)) a cada push no `master` e em todo pull request.

---

## 🔮 Próximos Passos (Roadmap de Evolução — Fase 2)

Com a entrega do MVP funcional da Fase 1, a próxima etapa de desenvolvimento está detalhada no [**Fase 2 - RAG Avaliacao Corporativa.md**](GUIDES/Fase%202%20-%20RAG%20Avaliacao%20Corporativa.md), englobando as seguintes evoluções de engenharia:

1. ✅ **Busca Híbrida (Dense + Sparse Retrieval)** — concluída na Fase 2.2: Combinação do motor vetorial ChromaDB com busca por palavras-chave via **BM25** e fusão por *Reciprocal Rank Fusion (RRF)* para garantir recuperação exata de códigos e siglas corporativas.
2. ✅ **Filtros Dinâmicos por Metadados** — concluída na Fase 2.6: Filtragem pré-busca por departamento (ex: `RH`, `Financeiro`, `Jurídico`) garantindo isolamento de contexto.
3. ✅ **Avaliação Automatizada (*LLM as a Judge* / *Ragas*)** — concluída na Fase 2.3: Criação de dataset de teste de referência (*Gold Standard*) para medição contínua de fidelidade (*faithfulness*), relevância (*answer relevance*) e precisão de contexto.
4. ✅ **Auto-Correção e Fallback (Self-Corrective RAG)** — concluída na Fase 2.4: Verificação de limiares de relevância para acionamento de guardrails quando a base documental não contiver a resposta desejada.
5. ✅ **Ingestão Multiformato & RAG Multimodal** — concluída na Fase 2.5: Leitura de Word, PowerPoint, Excel, TXT/Markdown e imagens, com PDFs escaneados e imagens transcritos pelo modelo de visão do mesmo provedor do LLM (transcrições em cache).

Para conferir o plano detalhado de tarefas e códigos de implementação, consulte o [**GUIDES/Fase 2 - RAG Avaliacao Corporativa.md**](GUIDES/Fase%202%20-%20RAG%20Avaliacao%20Corporativa.md).

---

## 📚 Documentação Técnica Completa (`GUIDES/`)

* 📜 [**PROJECT.md**](GUIDES/PROJECT.md) — Visão do produto, problema de negócio e cenário corporativo fictício.
* 🏛️ [**ARCHITECTURE.md**](GUIDES/ARCHITECTURE.md) — Especificação arquitetural do Monólito Modular e diagramas de fluxo.
* ⚙️ [**TECHNOLOGY_STACK.md**](GUIDES/TECHNOLOGY_STACK.md) — Decisões e justificativas técnicas detalhadas da stack.
* 📊 [**PROGRESS.md**](GUIDES/PROGRESS.md) — Matriz de acompanhamento de progresso e histórico das entregas.
* 📑 [**DOCUMENT_PROCESSING.md**](GUIDES/DOCUMENT_PROCESSING.md) — Guia de capacidade e expansão da ingestão multiformato.
* 🚀 [**Guia de Execução & Troubleshooting**](GUIDES/Guia%20de%20Execução%20%26%20Troubleshooting%20—%20KnowledgeHub%20AI.md) — Resolução detalhada de erros comuns de execução.
* 🗺️ [**Fase 2 - RAG Avaliacao Corporativa.md**](GUIDES/Fase%202%20-%20RAG%20Avaliacao%20Corporativa.md) — Plano de execução auto-contido para a evolução RAG da Fase 2.

---

## 👨‍💻 Autor & Desenvolvimento

O **KnowledgeHub AI** foi concebido e implementado por **Elon de Farias Pereira**, com foco em engenharia de software aplicada, clareza arquitetural e domínio sobre o pipeline RAG.

A solução prioriza o controle explícito sobre todas as etapas do fluxo RAG (chunking, vetorização, prompt grounding e rastreabilidade de evidências), evitando dependências de frameworks de alta abstração.

---

## 📄 Licença

Este projeto é disponibilizado sob a licença [Apache License 2.0](LICENSE).