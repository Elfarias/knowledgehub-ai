"""
Teste manual do pipeline RAG completo (recuperação + LLM), sem passar pela API.

Uso (na raiz do projeto):
    python scripts/test_rag.py "Quais os requisitos de homologação de fornecedores?"
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.services.llm_service import LLMService  # noqa: E402
from app.vectorstore.chroma_manager import ChromaManager  # noqa: E402


def main():
    query = sys.argv[1] if len(sys.argv) > 1 else "Quais os requisitos de homologação de fornecedores?"
    store = ChromaManager()
    llm = LLMService()

    chunks = store.query_similarity(query, n_results=3)
    print(f"Pergunta: {query}")
    print(f"{len(chunks)} chunks recuperados | LLM: {llm.provider_label}\n" + "=" * 70)
    print(llm.generate_answer(query, chunks))


if __name__ == "__main__":
    main()
