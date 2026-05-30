# -*- coding: utf-8 -*-
"""Milvus 向量数据库封装（第三周完成）"""
import logging
from typing import Optional, List
from app.core.base_module import BaseModule

logger = logging.getLogger("milvus_store")


class MilvusStore(BaseModule):
    """Milvus 向量数据库封装：支持大规模知识库的持久化向量检索"""

    def __init__(self, host: str = "localhost", port: int = 19530):
        super().__init__(module_id="MilvusStore")
        self._host = host
        self._port = port
        self._collection_name = "water_knowledge"
        self._dimension = 768
        self._connected = False
        self._client = None

    def initialize(self) -> bool:
        try:
            from pymilvus import connections, Collection
            connections.connect(host=self._host, port=self._port)
            self._client = Collection(self._collection_name)
            self._connected = True
            self.set_status("ready")
            self._logger.info("Milvus connected: %s:%d, collection: %s",
                            self._host, self._port, self._collection_name)
            return True
        except ImportError:
            self._logger.warning("pymilvus not installed, using fallback memory store")
            self._connected = False
            return self._init_fallback()
        except Exception as e:
            self._logger.warning("Failed to connect to Milvus: %s, using fallback", e)
            self._connected = False
            return self._init_fallback()

    def _init_fallback(self) -> bool:
        self._fallback_store = []
        self._logger.info("Using in-memory vector store as fallback")
        return True

    def shutdown(self) -> None:
        if self._connected:
            try:
                from pymilvus import connections
                connections.disconnect()
            except Exception:
                pass
        self.set_status("idle")

    def upsert(self, doc_id: str, text: str, vector: List[float],
               metadata: dict = None) -> bool:
        """插入或更新向量数据"""
        if self._connected:
            try:
                from pymilvus import Collection, FieldSchema, CollectionSchema, DataType, utility
                data = [[doc_id], [text], [vector], [str(metadata or {})]]
                self._client.insert(data)
                self._client.flush()
                return True
            except Exception as e:
                self._logger.error("Milvus upsert failed: %s", e)
                return False
        else:
            for i, item in enumerate(self._fallback_store):
                if item["doc_id"] == doc_id:
                    self._fallback_store[i] = {"doc_id": doc_id, "text": text, "vector": vector, "metadata": metadata or {}}
                    return True
            self._fallback_store.append({"doc_id": doc_id, "text": text, "vector": vector, "metadata": metadata or {}})
            return True

    def search(self, query_vec: List[float], top_k: int = 20,
               filters: dict = None) -> List:
        """向量相似度检索"""
        if self._connected:
            try:
                from pymilvus import Collection, AnnSearchRequest,Hits
                search_params = {"metric_type": "L2", "params": {"nprobe": 10}}
                results = self._client.search(
                    data=[query_vec],
                    anns_field="vector",
                    param=search_params,
                    limit=top_k,
                    output_fields=["doc_id", "text", "metadata"]
                )
                return [{"doc_id": r.entity.get("doc_id"),
                        "text": r.entity.get("text"),
                        "score": r.distance,
                        "metadata": r.entity.get("metadata")}
                       for r in results[0]]
            except Exception as e:
                self._logger.error("Milvus search failed: %s", e)
                return self._fallback_search(query_vec, top_k)
        else:
            return self._fallback_search(query_vec, top_k)

    def _fallback_search(self, query_vec: List[float], top_k: int) -> List:
        """内存向量存储的简单检索"""
        if not hasattr(self, "_fallback_store"):
            return []

        scores = []
        for item in self._fallback_store:
            from app.utils.helpers import cosine_similarity
            score = cosine_similarity(query_vec, item["vector"])
            scores.append((item, score))

        scores.sort(key=lambda x: x[1], reverse=True)
        return [{"doc_id": item["doc_id"], "text": item["text"],
                 "score": score, "metadata": item.get("metadata", {})}
                for item, score in scores[:top_k]]

    def health_check(self) -> bool:
        if self._connected:
            try:
                from pymilvus import utility
                return utility.get_connection().is_alive()
            except Exception:
                return False
        return True

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def collection_name(self) -> str:
        return self._collection_name

    @property
    def dimension(self) -> int:
        return self._dimension