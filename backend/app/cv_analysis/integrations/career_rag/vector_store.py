from __future__ import annotations
import os
from typing import Any
import numpy as np
from nano_vectordb import NanoVectorDB

class LocalVectorStore:
    def __init__(
        self,
        path: str,
        dimension: int = 1024, # BGE-M3 dimension
    ):
        self._db = NanoVectorDB(dimension, storage_file=os.path.join(path, "career_chunks_vdb.json"))

    def add_documents(self, ids: list[str], embeddings: list[list[float]], documents: list[str], metadatas: list[dict] | None = None) -> None:
        data = []
        for i, doc_id in enumerate(ids):
            data.append({
                "__id__": doc_id,
                "__vector__": np.array(embeddings[i]),
                "content": documents[i],
                "metadata": metadatas[i] if metadatas else {},
            })
        if data:
            self._db.upsert(data)

    def query(self, query_embedding: list[float], n_results: int = 5, where: dict | None = None) -> dict[str, list[Any]]:
        # NanoVectorDB query returns list of dicts
        results = self._db.query(np.array(query_embedding), top_k=n_results)
        
        # Filter manually if 'where' is provided (simple metadata filter)
        if where:
            filtered_results = []
            for r in results:
                match = True
                for k, v in where.items():
                    if r.get("metadata", {}).get(k) != v:
                        match = False
                        break
                if match:
                    filtered_results.append(r)
            results = filtered_results

        return {
            "documents": [r.get("content", "") for r in results],
            "metadatas": [r.get("metadata", {}) for r in results],
            "scores": [float(r.get("__distance__", 0.0)) for r in results],
        }
