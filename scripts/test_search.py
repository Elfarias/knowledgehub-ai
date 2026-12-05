"""
Teste manual de recuperação: mostra os chunks mais relevantes para uma pergunta.

Uso (na raiz do projeto):
    python scripts/test_search.py "Qual é a meta de NPS?"           # busca híbrida
    python scripts/test_search.py "Qual é a meta de NPS?" --dense   # só embeddings

Na busca híbrida, cada resultado mostra a posição que teve na busca densa e no
BM25 ("—" = não apareceu entre os candidatos daquela busca).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.services.hybrid_retrieval import HybridRetriever  # noqa: E402
from app.vectorstore.chroma_manager import ChromaManager  # noqa: E402


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dense_only = "--dense" in sys.argv
    query = args[0] if args else "Quais são as diretrizes de segurança da informação?"

    store = ChromaManager()
    retriever = store if dense_only else HybridRetriever(store)
    print(f"Coleção: {store.count()} chunks | busca: {'densa' if dense_only else 'híbrida (densa + BM25)'}")
    print(f"Pergunta: {query}\n" + "=" * 70)

    for i, chunk in enumerate(retriever.query_similarity(query, n_results=5), start=1):
        meta = chunk["metadata"]
        ranks = ""
        if not dense_only:
            fmt = lambda r: "—" if r is None else r  # noqa: E731
            ranks = f" | densa #{fmt(chunk['dense_rank'])} · BM25 #{fmt(chunk['sparse_rank'])}"
        print(f"[{i}] similaridade={1 - chunk['distance']:.4f}{ranks} | {meta.get('source')} (pág. {meta.get('page')})")
        print(f"    {chunk['text'][:300]}")
        print("-" * 70)


if __name__ == "__main__":
    main()
