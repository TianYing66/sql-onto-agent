"""
API 路由
"""

import logging
from fastapi import APIRouter, HTTPException

from .schemas import (
    DiagnoseRequest,
    QuickDiagnoseRequest,
    ParseSQLRequest,
    OntologyQueryRequest,
    DiagnoseResponse,
    OntologyStatsResponse,
)
from agent import create_agent, parse_sql, diagnose_issue, check_fault_patterns
from ontology import get_ontology

logger = logging.getLogger(__name__)

router = APIRouter()

# 懒加载 agent
_agent = None


def get_agent(use_llm: bool = False):
    global _agent
    if _agent is None or _agent.mode.value != ("llm" if use_llm else "toolchain"):
        _agent = create_agent(use_llm=use_llm)
    return _agent


@router.post("/diagnose", response_model=DiagnoseResponse)
async def diagnose(req: DiagnoseRequest):
    """
    完整的 SQL 诊断：
    解析 SQL → 提取症状 → 本体推理 → 故障匹配 → 策略推荐 → (可选 LLM 增强)
    """
    try:
        agent = get_agent(use_llm=req.use_llm)
        report = agent.diagnose(
            sql=req.sql,
            explain_output=req.explain_output,
            user_query=req.user_query,
            db_system=req.db_system,
        )
        return DiagnoseResponse(success=True, data=report.to_dict())
    except Exception as e:
        logger.error(f"诊断失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/quick-diagnose", response_model=DiagnoseResponse)
async def quick_diagnose(req: QuickDiagnoseRequest):
    """快速诊断（仅工具链）"""
    try:
        agent = get_agent(use_llm=False)
        result = agent.quick_diagnose(sql=req.sql)
        return DiagnoseResponse(success=True, data=result)
    except Exception as e:
        logger.error(f"快速诊断失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/parse-sql", response_model=DiagnoseResponse)
async def parse_sql_endpoint(req: ParseSQLRequest):
    """仅解析 SQL 结构"""
    try:
        result = parse_sql(req.sql, req.dialect)
        return DiagnoseResponse(
            success=True,
            data={
                "statement_type": result.statement_type,
                "tables": result.tables,
                "columns": result.columns,
                "join_structure": result.join_structure,
                "subqueries": result.subqueries,
                "where_conditions": result.where_conditions,
                "potential_issues": result.potential_issues,
                "complexity_score": result.complexity_score,
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ontology/diagnose", response_model=DiagnoseResponse)
async def ontology_diagnose(req: OntologyQueryRequest):
    """基于本体进行推理诊断"""
    try:
        result = diagnose_issue(req.symptoms, req.db_system)
        return DiagnoseResponse(success=True, data=result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ontology/faults", response_model=DiagnoseResponse)
async def ontology_faults(req: OntologyQueryRequest):
    """匹配故障模式"""
    try:
        result = check_fault_patterns(req.symptoms)
        return DiagnoseResponse(success=True, data=[f for f in result])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ontology/stats", response_model=OntologyStatsResponse)
async def ontology_stats():
    """获取本体统计信息"""
    try:
        stats = get_ontology().get_stats()
        return OntologyStatsResponse(success=True, data=stats)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health")
async def health():
    """健康检查"""
    return {"status": "ok", "service": "SQL-Onto-Agent"}
