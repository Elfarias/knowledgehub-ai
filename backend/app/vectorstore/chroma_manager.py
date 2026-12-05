"""
Gerenciador do banco vetorial ChromaDB.

Ponto único de acesso ao ChromaDB e ao modelo de embeddings, usado tanto pela
ingestão (backend/ingest.py) quanto pela API.

Sobre o modelo e5: o `multilingual-e5-large` foi treinado com prefixos —
"passage: " para os documentos indexados e "query: " para as perguntas.
Usar os prefixos nos dois lados melhora a qualidade da recuperação.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import chromadb
import numpy as np
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer

from app.core.config import settings
from app.services.pdf_processor import UNKNOWN_DEPARTMENT

PASSAGE_PREFIX = "passage: "
QUERY_PREFIX = "query: "
DISTANCE_METRIC = "cosine"


def department_filter(departments: Optional[Sequence[str]]) -> Optional[Dict[str, Any]]:
    """Cláusula `where` do ChromaDB para restringir a busca a departamentos (Fase 2.6). None = sem filtro."""
    if not departments:
        return None
    departments = list(departments)
    if len(departments) == 1:
        return {"department": departments[0]}
    return {"department": {"$in": departments}}


class ChromaManager:
    def __init__(
        self,
        persist_directory: Optional[str | Path] = None,
        collection_name: Optional[str] = None,
        model_name: Optional[str] = None,
    ):
        self.persist_directory = Path(persist_directory or settings.chroma_dir)
        self.collection_name = collection_name or settings.collection_name
        self.model_name = model_name or settings.embedding_model

        self.persist_directory.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(
            path=str(self.persist_directory),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.embedding_model = SentenceTransformer(self.model_name)
        self.collection = self._get_or_create_collection()

    def _get_or_create_collection(self):
        return self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={
                "hnsw:space": DISTANCE_METRIC,
                "description": "KnowledgeHub AI Corporate Documents Collection",
            },
        )

    @property
    def distance_metric(self) -> str:
        return (self.collection.metadata or {}).get("hnsw:space", "l2")

    def reset_collection(self) -> None:
        """Apaga e recria a coleção (necessário, por exemplo, para trocar a métrica de distância)."""
        try:
            self.client.delete_collection(self.collection_name)
        except ValueError:
            pass  # coleção ainda não existia
        self.collection = self._get_or_create_collection()

    def count(self) -> int:
        return self.collection.count()

    def embed_passages(self, texts: List[str], show_progress_bar: bool = False) -> List[List[float]]:
        return self.embedding_model.encode(
            [PASSAGE_PREFIX + t for t in texts],
            normalize_embeddings=True,
            show_progress_bar=show_progress_bar,
        ).tolist()

    def embed_query(self, query_text: str) -> List[float]:
        return self.embedding_model.encode(
            QUERY_PREFIX + query_text,
            normalize_embeddings=True,
        ).tolist()

    def add_chunks(self, chunks: List[Dict[str, Any]], show_progress_bar: bool = True) -> int:
        """Vetoriza os chunks e grava (upsert) no ChromaDB. Devolve quantos foram gravados."""
        if not chunks:
            return 0

        embeddings = self.embed_passages([c["text"] for c in chunks], show_progress_bar)
        self.collection.upsert(
            ids=[c["chunk_id"] for c in chunks],
            documents=[c["text"] for c in chunks],
            embeddings=embeddings,
            metadatas=[c["metadata"] for c in chunks],
        )
        return len(chunks)

    def get_all_chunks(self) -> List[Dict[str, Any]]:
        """Todos os chunks da coleção, sem embeddings: [{"id", "text", "metadata"}, ...]. Usado pelo índice BM25."""
        results = self.collection.get(include=["documents", "metadatas"])
        return [
            {"id": i, "text": d or "", "metadata": m or {}}
            for i, d, m in zip(results["ids"], results["documents"], results["metadatas"])
        ]

    def get_chunks(self, ids: List[str]) -> List[Dict[str, Any]]:
        """Chunks pelos IDs, na ordem pedida; IDs inexistentes são ignorados. Sem "distance"."""
        if not ids:
            return []
        results = self.collection.get(ids=ids, include=["documents", "metadatas"])
        found = {
            i: {"id": i, "text": d or "", "metadata": m or {}}
            for i, d, m in zip(results["ids"], results["documents"], results["metadatas"])
        }
        return [found[i] for i in ids if i in found]

    def distances_for_ids(self, query_embedding: List[float], ids: List[str]) -> Dict[str, float]:
        """
        Distância cosseno entre a pergunta e chunks específicos.

        A busca híbrida usa isto para dar um score semântico aos chunks que só o
        BM25 encontrou. Os embeddings são normalizados, então cosseno = produto escalar.
        """
        if not ids:
            return {}
        results = self.collection.get(ids=ids, include=["embeddings"])
        query = np.asarray(query_embedding)
        return {
            i: float(1 - np.dot(query, np.asarray(emb)))
            for i, emb in zip(results["ids"], results["embeddings"])
        }

    def departments(self) -> Dict[str, int]:
        """Departamentos presentes na coleção e quantos documentos cada um tem."""
        docs_by_dept: Dict[str, set] = {}
        for meta in self.collection.get(include=["metadatas"])["metadatas"]:
            meta = meta or {}
            docs_by_dept.setdefault(meta.get("department", UNKNOWN_DEPARTMENT), set()).add(meta.get("source"))
        return {dept: len(docs) for dept, docs in sorted(docs_by_dept.items())}

    def query_similarity(
        self, query_text: str, n_results: int = 3, departments: Optional[Sequence[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Busca semântica. Devolve uma lista de chunks:
        [{"id", "text", "metadata", "distance"}, ...] do mais para o menos relevante.
        Com `departments`, só considera chunks desses departamentos.
        """
        return self.query_by_embedding(self.embed_query(query_text), n_results, departments)

    def query_by_embedding(
        self, query_embedding: List[float], n_results: int = 3, departments: Optional[Sequence[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Como query_similarity, mas com o embedding da pergunta já calculado."""
        # O filtro é aplicado dentro da busca do ChromaDB (pré-filtragem), não depois:
        # assim os n_results vêm todos dos departamentos pedidos.
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=department_filter(departments),
            include=["documents", "metadatas", "distances"],
        )

        ids = results.get("ids", [[]])[0]
        docs = (results.get("documents") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]
        dists = (results.get("distances") or [[]])[0]

        return [
            {"id": i, "text": d, "metadata": m or {}, "distance": dist}
            for i, d, m, dist in zip(ids, docs, metas, dists)
        ]
