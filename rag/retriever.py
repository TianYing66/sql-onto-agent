"""
混合检索器 (Hybrid Retriever)

结合本体语义推理与向量相似度检索，实现更精准的知识获取：
1. 向量检索：从知识库中召回相关文档
2. 本体增强：根据本体推理结果扩充/过滤检索结果
3. 重排序：综合向量相似度与语义匹配度
"""

import logging
from typing import List, Dict, Any, Optional, Set

from .embeddings import get_embedding_manager, EmbeddingManager
from ontology import get_ontology, DBOpsOntology
from config import RAG_CONFIG

logger = logging.getLogger(__name__)


class HybridRetriever:
    """
    混合检索器
    """

    def __init__(self):
        self.embedding_manager = get_embedding_manager()
        self.ontology = get_ontology()

    def retrieve_for_sql_diagnosis(
        self, query: str, symptoms: List[str], db_system: str = "MySQL"
    ) -> Dict[str, Any]:
        """
        面向 SQL 诊断的混合检索

        Args:
            query: 用户查询
            symptoms: 提取的症状描述
            db_system: 目标数据库系统

        Returns:
            {
                "ontology_reasoning": {...},    # 本体推理结果
                "vector_results": [...],        # 向量检索结果
                "fused_knowledge": str,         # 融合后的知识文本
                "matched_faults": [...],        # 匹配的故障模式
            }
        """
        # 1. 本体推理
        from ontology import DbSystem
        db_enum = DbSystem.MYSQL if "mysql" in db_system.lower() else DbSystem.POSTGRESQL
        reasoning = self.ontology.reason_about_query(symptoms, db_enum)

        # 2. 向量检索（从多个知识库）
        vector_results = []
        for collection in ["sql_optimization", "fault_diagnosis", "best_practices"]:
            try:
                results = self.embedding_manager.search(
                    collection, query, top_k=3,
                )
                for r in results:
                    if r["similarity"] >= RAG_CONFIG["similarity_threshold"]:
                        r["source_collection"] = collection
                        vector_results.append(r)
            except Exception:
                pass  # 集合可能不存在

        # 按相似度排序
        vector_results.sort(key=lambda x: x["similarity"], reverse=True)

        # 3. 融合知识
        fused_parts = []

        # 本体推理结果
        if reasoning["matched_issues"]:
            fused_parts.append("### 本体推理：识别的问题类型")
            for issue_name, severity, desc in reasoning["matched_issues"]:
                fused_parts.append(f"- **{issue_name}** [{severity}]: {desc}")

        if reasoning["recommended_strategies"]:
            fused_parts.append("\n### 本体推理：推荐的优化策略")
            for s_name, effectiveness, desc, sql_tpl in reasoning["recommended_strategies"]:
                fused_parts.append(f"- **{s_name}** [{effectiveness}]: {desc}")
                if sql_tpl:
                    fused_parts.append(f"  ```sql\n  {sql_tpl}\n  ```")

        # 向量检索结果
        if vector_results:
            fused_parts.append("\n### 相关知识库")
            seen = set()
            for r in vector_results[:5]:
                content_preview = r["content"][:200]
                if content_preview not in seen:
                    seen.add(content_preview)
                    fused_parts.append(f"- [{r['source_collection']}] (相似度: {r['similarity']}) {content_preview}")

        fused_knowledge = "\n".join(fused_parts) if fused_parts else "(未找到相关知识)"

        # 4. 故障模式匹配
        matched_faults = self.ontology.get_fault_patterns_by_symptom(symptoms + [query])

        return {
            "ontology_reasoning": reasoning,
            "vector_results": vector_results[:5],
            "fused_knowledge": fused_knowledge,
            "matched_faults": [(f.name, f.severity.value, f.description) for f in matched_faults[:3]],
        }

    def retrieve_for_sql_optimization(
        self, sql: str, explain_output: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        面向 SQL 优化的混合检索
        """
        symptoms = self._extract_symptoms_from_sql(sql, explain_output or "")
        return self.retrieve_for_sql_diagnosis(
            query=f"SQL: {sql}\nEXPLAIN: {explain_output or ''}",
            symptoms=symptoms,
        )

    def _extract_symptoms_from_sql(self, sql: str, explain_output: str) -> List[str]:
        """从 SQL 和执行计划中提取症状关键词"""
        symptoms = []
        sql_upper = sql.upper()
        explain_upper = explain_output.upper() if explain_output else ""

        # SQL 模式检测
        if "SELECT *" in sql_upper:
            symptoms.append("SELECT *")
        if "LIKE '%" in sql_upper or "LIKE '%" in sql:
            symptoms.append("前缀模糊查询")
        if "OR" in sql_upper and "UNION" not in sql_upper:
            symptoms.append("OR条件可能无法使用索引")
        if "IN (SELECT" in sql_upper or "= (SELECT" in sql_upper:
            symptoms.append("子查询嵌套")
        if "JOIN" in sql_upper and "ON" not in sql_upper:
            symptoms.append("笛卡尔积风险")
        if "ORDER BY" in sql_upper and "LIMIT" in sql_upper:
            symptoms.append("大偏移量分页")
        if "GROUP BY" in sql_upper:
            symptoms.append("GROUP BY聚合操作")
        if "NOT IN" in sql_upper or "NOT EXISTS" in sql_upper:
            symptoms.append("NOT子查询")

        # EXPLAIN 输出解析
        if explain_output:
            if "ALL" in explain_upper and "type" in explain_upper.lower():
                symptoms.append("全表扫描 type=ALL")
            if "filesort" in explain_upper.lower():
                symptoms.append("Using filesort 文件排序")
            if "temporary" in explain_upper.lower():
                symptoms.append("Using temporary 临时表")
            if "index" not in explain_upper.lower():
                symptoms.append("未使用索引 key=NULL")
            if "DEPENDENT SUBQUERY" in explain_upper:
                symptoms.append("关联子查询 DEPENDENT SUBQUERY")

        return symptoms


# 全局单例
_hybrid_retriever: Optional[HybridRetriever] = None


def get_hybrid_retriever() -> HybridRetriever:
    global _hybrid_retriever
    if _hybrid_retriever is None:
        _hybrid_retriever = HybridRetriever()
    return _hybrid_retriever
