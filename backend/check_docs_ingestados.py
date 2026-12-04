"""Lista os documentos já indexados no ChromaDB. Uso (pasta backend/): python check_docs_ingestados.py"""

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import settings

client = chromadb.PersistentClient(path=str(settings.chroma_dir), settings=ChromaSettings(anonymized_telemetry=False))
collection = client.get_or_create_collection(name=settings.collection_name)

metadatas = collection.get(include=["metadatas"]).get("metadatas", [])
documentos = sorted({m.get("source") for m in metadatas if m})

print(f"Total de chunks no ChromaDB: {collection.count()}")
print(f"Métrica de distância: {(collection.metadata or {}).get('hnsw:space', 'l2')}")
print(f"Total de documentos únicos: {len(documentos)}\n")
for doc in documentos:
    print(f"  - {doc}")
