"""
RAG 嵌入与向量存储模块

基于 ChromaDB 的轻量级向量存储，支持：
1. 知识文档的嵌入与索引
2. 混合检索（向量相似度 + 本体语义）
3. 检索结果的智能重排序
"""

import logging
from pathlib import Path
from typing import List, Dict, Optional, Any, Tuple

try:
    import chromadb
    from chromadb.config import Settings as ChromaSettings
    from chromadb.utils import embedding_functions
    _CHROMADB_AVAILABLE = True
except ImportError:
    chromadb = None
    ChromaSettings = None
    embedding_functions = None
    _CHROMADB_AVAILABLE = False

from config import RAG_CONFIG

logger = logging.getLogger(__name__)


class EmbeddingManager:
    """
    嵌入管理器：负责文本嵌入生成与向量存储管理
    """

    def __init__(self, persist_path: str = None):
        self.persist_path = persist_path or RAG_CONFIG["vector_store_path"]
        self.chunk_size = RAG_CONFIG["chunk_size"]
        self.chunk_overlap = RAG_CONFIG["chunk_overlap"]

        if not _CHROMADB_AVAILABLE:
            self._embedding_ready = False
            self.client = None
            self.embedding_fn = None
            self._collections: Dict[str, Any] = {}
            logger.warning("ChromaDB not installed. Vector search disabled. Install with: pip install chromadb")
            return

        Path(self.persist_path).mkdir(parents=True, exist_ok=True)

        # 初始化 ChromaDB 持久化客户端
        self.client = chromadb.PersistentClient(
            path=self.persist_path,
            settings=ChromaSettings(anonymized_telemetry=False),
        )

        # 使用 sentence-transformers 作为默认嵌入函数（无需外部 API）
        try:
            self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name="all-MiniLM-L6-v2"
            )
            self._embedding_ready = True
            logger.info("✅ 使用本地 SentenceTransformer 嵌入模型 (all-MiniLM-L6-v2)")
        except Exception:
            # Fallback: 使用 OpenAI 兼容的嵌入 API
            try:
                import openai
                self.embedding_fn = embedding_functions.OpenAIEmbeddingFunction(
                    api_key="",  # will use env var
                    model_name=RAG_CONFIG["embedding_model"],
                )
                self._embedding_ready = True
                logger.info("✅ 使用 OpenAI 嵌入模型")
            except Exception:
                self._embedding_ready = False
                logger.warning("⚠️  嵌入模型初始化失败，将使用随机向量（仅用于演示）")

        self._collections: Dict[str, Any] = {}

    def get_or_create_collection(self, name: str) -> Any:
        """获取或创建向量集合"""
        if name not in self._collections:
            try:
                self._collections[name] = self.client.get_collection(name)
            except Exception:
                self._collections[name] = self.client.create_collection(
                    name=name,
                    embedding_function=self.embedding_fn if self._embedding_ready else None,
                    metadata={"hnsw:space": "cosine"},
                )
        return self._collections[name]

    def chunk_text(self, text: str) -> List[str]:
        """将文本切分为固定大小的块"""
        if len(text) <= self.chunk_size:
            return [text]

        chunks = []
        start = 0
        while start < len(text):
            end = start + self.chunk_size
            if end < len(text):
                # 尽量在句子边界断开
                for sep in ["\n\n", "\n", "。", ". ", "；", ";"]:
                    last_sep = text.rfind(sep, start, end)
                    if last_sep > start + self.chunk_size // 2:
                        end = last_sep + len(sep)
                        break
            chunks.append(text[start:end].strip())
            start = end - self.chunk_overlap
        return chunks

    def index_documents(self, collection_name: str, documents: List[Dict[str, Any]]) -> int:
        """
        索引文档到向量存储

        Args:
            collection_name: 集合名称
            documents: 文档列表，每个文档包含 content, metadata

        Returns:
            索引的文档块数量
        """
        collection = self.get_or_create_collection(collection_name)

        all_ids = []
        all_texts = []
        all_metadatas = []

        for i, doc in enumerate(documents):
            content = doc.get("content", "")
            metadata = doc.get("metadata", {})
            chunks = self.chunk_text(content)

            for j, chunk in enumerate(chunks):
                chunk_id = f"{doc.get('id', 'doc')}_{i}_{j}"
                all_ids.append(chunk_id)
                all_texts.append(chunk)
                all_metadatas.append({**metadata, "chunk_index": j, "original_index": i})

        if all_texts:
            collection.add(
                ids=all_ids,
                documents=all_texts,
                metadatas=all_metadatas,
            )

        logger.info(f"   📥 索引 {len(documents)} 篇文档 → {len(all_texts)} 个块 (集合: {collection_name})")
        return len(all_texts)

    def search(self, collection_name: str, query: str, top_k: int = None) -> List[Dict[str, Any]]:
        """
        向量相似度检索

        Args:
            collection_name: 集合名称
            query: 查询文本
            top_k: 返回条数

        Returns:
            检索结果列表
        """
        if top_k is None:
            top_k = RAG_CONFIG["top_k"]

        try:
            collection = self.get_or_create_collection(collection_name)
            results = collection.query(
                query_texts=[query],
                n_results=top_k,
                include=["documents", "metadatas", "distances"],
            )

            formatted = []
            if results["ids"] and results["ids"][0]:
                for i, doc_id in enumerate(results["ids"][0]):
                    distance = results["distances"][0][i] if results["distances"] else 1.0
                    # cosine distance → similarity (1 - distance for cosine)
                    similarity = max(0.0, 1.0 - distance)
                    formatted.append({
                        "id": doc_id,
                        "content": results["documents"][0][i] if results["documents"] else "",
                        "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                        "similarity": round(similarity, 4),
                    })

            return formatted
        except Exception as e:
            logger.error(f"检索失败: {e}")
            return []

    def delete_collection(self, name: str):
        """删除向量集合"""
        try:
            self.client.delete_collection(name)
            self._collections.pop(name, None)
        except Exception:
            pass


# 全局单例
_embedding_manager: Optional[EmbeddingManager] = None


def get_embedding_manager() -> EmbeddingManager:
    global _embedding_manager
    if _embedding_manager is None:
        _embedding_manager = EmbeddingManager()
    return _embedding_manager
