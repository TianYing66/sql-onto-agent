"""
API 请求/响应模型
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class DiagnoseRequest(BaseModel):
    """SQL 诊断请求"""
    sql: str = Field(..., description="待诊断的 SQL 语句", min_length=1)
    explain_output: Optional[str] = Field(None, description="EXPLAIN 命令输出")
    user_query: Optional[str] = Field(None, description="用户自然语言问题")
    db_system: str = Field("MySQL", description="目标数据库", pattern="^(MySQL|PostgreSQL)$")
    use_llm: bool = Field(False, description="是否启用 LLM 增强分析")


class QuickDiagnoseRequest(BaseModel):
    """快速诊断请求"""
    sql: str = Field(..., min_length=1)
    db_system: str = Field("MySQL", pattern="^(MySQL|PostgreSQL)$")


class ParseSQLRequest(BaseModel):
    """SQL 解析请求"""
    sql: str = Field(..., min_length=1)
    dialect: str = Field("mysql", pattern="^(mysql|postgresql)$")


class OntologyQueryRequest(BaseModel):
    """本体查询请求"""
    symptoms: List[str] = Field(..., min_items=1, description="症状描述列表")
    db_system: str = Field("MySQL", pattern="^(MySQL|PostgreSQL)$")


class DiagnoseResponse(BaseModel):
    """诊断响应"""
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class OntologyStatsResponse(BaseModel):
    """本体统计响应"""
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
