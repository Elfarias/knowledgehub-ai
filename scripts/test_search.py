"""
Teste manual de recuperação: mostra os chunks mais relevantes para uma pergunta.

Uso (na raiz do projeto):
    python scripts/test_search.py "Quais são as regras de home office?"
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.vectorstore.chroma_manager import ChromaManager  # noqa: E402


def main():
    query = sys.argv[1] if len(sys.argv) > 1 else "Quais são as diretrizes de segurança da informação?"
    store = ChromaManager()
    print(f"Coleção: {store.count()} chunks | métrica: {store.distance_metric}")
    print(f"Pergunta: {query}\n" + "=" * 70)

    for i, chunk in enumerate(store.query_similarity(query, n_results=5), start=1):
        meta = chunk["metadata"]
        print(f"[{i}] similaridade={1 - chunk['distance']:.4f} | {meta.get('source')} (pág. {meta.get('page')})")
        print(f"    {chunk['text'][:300]}")
        print("-" * 70)


if __name__ == "__main__":
    main()
