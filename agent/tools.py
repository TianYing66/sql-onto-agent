"""
Agent 工具集

提供给智能体调用的工具函数，用于 SQL 解析、执行计划分析、
本体推理和优化建议生成。

工具设计遵循 Function Calling 规范，每个工具返回结构化结果。
"""

import logging
import re
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError
import sqlparse

from ontology import get_ontology, DBOpsOntology, DbSystem
try:
    from rag import get_hybrid_retriever, HybridRetriever
    _RAG_AVAILABLE = True
except ImportError:
    get_hybrid_retriever = None
    HybridRetriever = None
    _RAG_AVAILABLE = False

logger = logging.getLogger(__name__)


# ============================================================
# SQL 解析工具
# ============================================================

@dataclass
class ParsedSQL:
    """SQL 解析结果"""
    original_sql: str
    formatted_sql: str
    statement_type: str = "UNKNOWN"
    tables: List[str] = field(default_factory=list)
    columns: List[str] = field(default_factory=list)
    join_structure: List[Dict[str, str]] = field(default_factory=list)
    subqueries: List[str] = field(default_factory=list)
    where_conditions: List[str] = field(default_factory=list)
    order_by: List[str] = field(default_factory=list)
    has_limit: bool = False
    potential_issues: List[str] = field(default_factory=list)
    complexity_score: int = 0


def parse_sql(sql: str, dialect: str = "mysql") -> ParsedSQL:
    """
    解析 SQL 语句，提取结构化信息并检测潜在问题

    Args:
        sql: 原始 SQL 语句
        dialect: 数据库方言 (mysql, postgresql)

    Returns:
        ParsedSQL 解析结果
    """
    result = ParsedSQL(
        original_sql=sql,
        formatted_sql=sqlparse.format(sql, reindent=True, keyword_case="upper"),
    )

    try:
        # 使用 sqlglot 进行深度解析
        parsed = sqlglot.parse(sql, read=dialect)
        if not parsed:
            result.potential_issues.append("SQL 解析失败：语句为空或语法错误")
            return result

        for statement in parsed:
            result.statement_type = statement.key.upper() if statement.key else "UNKNOWN"

            # 提取表名
            for table in statement.find_all(exp.Table):
                table_name = table.name
                if table_name and table_name not in result.tables:
                    result.tables.append(table_name)

            # 提取列名
            for col in statement.find_all(exp.Column):
                col_name = col.name
                if col_name and col_name not in result.columns:
                    result.columns.append(col_name)

            # 分析 JOIN 结构
            for join in statement.find_all(exp.Join):
                join_info = {
                    "type": join.kind or "INNER",
                    "table": "",
                    "on_condition": "",
                }
                join_expr = join.this
                if isinstance(join_expr, exp.Table):
                    join_info["table"] = join_expr.name or "unknown"
                on_clause = join.args.get("on")
                if on_clause:
                    join_info["on_condition"] = on_clause.sql()
                result.join_structure.append(join_info)

                # 检测笛卡尔积
                if not on_clause and join.kind != "CROSS":
                    result.potential_issues.append(
                        f"⚠️  JOIN {join_info['table']} 缺少 ON 条件，可能产生笛卡尔积"
                    )
                    result.complexity_score += 3

            # 提取子查询
            for subq in statement.find_all(exp.Subquery):
                subq_sql = subq.sql()[:200]
                if subq_sql not in result.subqueries:
                    result.subqueries.append(subq_sql)

            # 提取 WHERE 条件
            where = statement.find(exp.Where)
            if where:
                for cond in where.find_all(exp.Condition):
                    result.where_conditions.append(cond.sql())

            # ORDER BY
            for order in statement.find_all(exp.Order):
                for expr in order.expressions:
                    result.order_by.append(expr.sql())

            # 检测 LIMIT
            if statement.find(exp.Limit):
                result.has_limit = True

            # 检测潜在问题
            _detect_issues(result, statement)

        # 计算复杂度
        result.complexity_score += (
            len(result.tables) * 2
            + len(result.join_structure) * 2
            + len(result.subqueries) * 3
            + len(result.where_conditions)
        )

        result.complexity_score = min(result.complexity_score, 10)

    except ParseError as e:
        result.potential_issues.append(f"SQL 解析错误: {str(e)}")
    except Exception as e:
        result.potential_issues.append(f"解析异常: {str(e)}")

    return result


def _detect_issues(result: ParsedSQL, statement: exp.Expression):
    """检测 SQL 中的潜在性能问题"""

    sql_upper = result.original_sql.upper()

    # SELECT * 检测
    if "SELECT *" in sql_upper:
        if len(result.tables) > 1:
            result.potential_issues.append(
                "❌ SELECT * 在多表 JOIN 中应明确列出所需列，避免不必要的数据传输"
            )
        else:
            result.potential_issues.append(
                "⚠️  SELECT * 可能导致不必要的数据传输，建议明确列出所需列"
            )
        result.complexity_score += 1

    # 子查询检测
    if result.subqueries:
        result.potential_issues.append(
            f"📌 包含 {len(result.subqueries)} 个子查询，请检查是否存在关联子查询（性能杀手）"
        )
        result.complexity_score += 2

    # OR 条件（可能无法使用索引）
    if re.search(r'\bOR\b', sql_upper) and 'UNION' not in sql_upper:
        for cond in result.where_conditions:
            if ' OR ' in cond.upper():
                result.potential_issues.append(
                    "⚠️  WHERE 中使用 OR 可能导致索引失效，考虑改为 UNION ALL"
                )
                result.complexity_score += 1
                break

    # NOT IN 检测
    if "NOT IN" in sql_upper:
        result.potential_issues.append(
            "⚠️  NOT IN 在子查询返回 NULL 时会产生意外结果，且性能较差，考虑改为 NOT EXISTS"
        )
        result.complexity_score += 1

    # LIKE 前导通配符
    if re.search(r"LIKE\s+['\"]%", sql_upper):
        result.potential_issues.append(
            "❌ LIKE 前导通配符 '%...' 导致索引完全失效"
        )
        result.complexity_score += 2

    # 函数包裹列（索引失效）
    for pattern in [
        r"DATE\(\w+\)", r"YEAR\(\w+\)", r"MONTH\(\w+\)",
        r"LOWER\(\w+\)", r"UPPER\(\w+\)", r"TRIM\(\w+\)",
        r"CONVERT\(\w+", r"CAST\(\w+",
    ]:
        if re.search(pattern, sql_upper):
            result.potential_issues.append(
                f"⚠️  列上使用了函数（{pattern}），可能导致索引失效"
            )
            result.complexity_score += 1
            break

    # 隐式类型转换
    # 简单启发：查找 varchar 列与数字比较
    result.potential_issues.append(
        "💡 请检查 WHERE 条件是否存在隐式类型转换（varchar 列与数字比较会使索引失效）"
    )

    # GROUP BY + ORDER BY 不同列
    if "GROUP BY" in sql_upper and "ORDER BY" in sql_upper:
        result.potential_issues.append(
            "💡 同时使用 GROUP BY 和 ORDER BY 可能产生临时表和文件排序"
        )

    # 大表 JOIN
    if len(result.tables) >= 4:
        result.potential_issues.append(
            f"⚠️  涉及 {len(result.tables)} 张表的 JOIN，建议检查 JOIN 顺序和索引"
        )
        result.complexity_score += 2

    # LIMIT + 大 OFFSET
    limit_match = re.search(r'LIMIT\s+(\d+)\s*(?:OFFSET\s+(\d+))?', sql_upper)
    if limit_match:
        offset = int(limit_match.group(2)) if limit_match.group(2) else 0
        if offset > 1000:
            result.potential_issues.append(
                f"❌ 大偏移量分页（OFFSET {offset}），建议改为游标分页或延迟关联"
            )
            result.complexity_score += 2


# ============================================================
# EXPLAIN 分析工具
# ============================================================

def analyze_explain(explain_output: str, dialect: str = "mysql") -> Dict[str, Any]:
    """
    解析 EXPLAIN 输出，提取关键指标

    Args:
        explain_output: EXPLAIN 命令输出
        dialect: 数据库方言

    Returns:
        结构化分析结果
    """
    analysis = {
        "scans": [],
        "index_usage": [],
        "warnings": [],
        "rows_estimated": [],
        "extra_info": [],
        "overall_assessment": "",
    }

    # 解析 tabular EXPLAIN 输出（MySQL 格式）
    mysql_pattern = r"(\S+)\s+\|\s+(\S+)\s+\|\s+(\S+)\s+\|\s+(\S+)\s+\|\s+(\S+)\s+\|\s+(\S+)\s+\|\s+(\S+)"
    pg_pattern = r"(\S+\s+Scan)\s+on\s+(\S+)\s+\(cost=(\S+)"

    lines = explain_output.strip().split("\n")
    explain_upper = explain_output.upper()

    # 检测问题
    if "ALL" in explain_upper:
        analysis["warnings"].append({
            "type": "FullTableScan",
            "severity": "high",
            "message": "存在全表扫描（type=ALL），大表场景下性能极差，建议创建索引",
        })

    if "INDEX" in explain_upper and "ALL" not in explain_upper:
        analysis["warnings"].append({
            "type": "IndexFullScan",
            "severity": "medium",
            "message": "索引全扫描（type=index），虽然是索引扫描但扫描了整个索引",
        })

    if "FILESORT" in explain_upper:
        analysis["warnings"].append({
            "type": "FileSort",
            "severity": "medium",
            "message": "Using filesort — 文件排序操作，无法利用索引顺序，考虑创建覆盖 ORDER BY 的索引",
        })

    if "TEMPORARY" in explain_upper:
        analysis["warnings"].append({
            "type": "TempTable",
            "severity": "medium",
            "message": "Using temporary — 使用了临时表，GROUP BY/DISTINCT 可能未利用索引",
        })

    if "WHERE" in explain_upper:
        analysis["extra_info"].append("Using where — 在存储引擎层之外进行额外过滤")

    if "INDEX CONDITION" in explain_upper:
        analysis["extra_info"].append("Using index condition — 使用了 ICP 优化")

    if "DEPENDENT SUBQUERY" in explain_upper:
        analysis["warnings"].append({
            "type": "DependentSubquery",
            "severity": "high",
            "message": "关联子查询 — 外层每行都触发一次子查询执行，建议改写为 JOIN",
        })

    if "UNCACHEABLE SUBQUERY" in explain_upper:
        analysis["warnings"].append({
            "type": "UncacheableSubquery",
            "severity": "high",
            "message": "不可缓存的子查询 — 每行重新计算，性能极差",
        })

    if "NO" in explain_upper and "KEY" in explain_upper:
        analysis["index_usage"].append("possible_keys 或 key 为 NULL — 未使用任何索引")

    # 评估
    critical_count = sum(1 for w in analysis["warnings"] if w["severity"] == "high")
    if critical_count >= 2:
        analysis["overall_assessment"] = "🔴 严重：存在多个高危问题，建议立即优化"
    elif critical_count == 1:
        analysis["overall_assessment"] = "🟡 警告：存在高危问题，建议尽快优化"
    elif analysis["warnings"]:
        analysis["overall_assessment"] = "🟢 可改进：存在优化空间但非紧急"
    else:
        analysis["overall_assessment"] = "✅ 良好：未检测到明显性能问题"

    return analysis


# ============================================================
# 本体诊断工具
# ============================================================

def diagnose_issue(symptoms: List[str], db_system: str = "MySQL") -> Dict[str, Any]:
    """
    基于本体推理引擎进行问题诊断

    Args:
        symptoms: 症状描述列表
        db_system: 数据库系统

    Returns:
        诊断结果
    """
    ontology = get_ontology()
    from ontology import DbSystem as DBS

    db_enum = DBS.MYSQL if "mysql" in db_system.lower() else DBS.POSTGRESQL
    reasoning = ontology.reason_about_query(symptoms, db_enum)

    return {
        "diagnosis": reasoning,
        "symptom_count": len(symptoms),
        "timestamp": "",  # 实际使用中可添加
    }


def check_fault_patterns(symptoms: List[str]) -> List[Dict[str, Any]]:
    """
    根据症状匹配已知故障模式
    """
    ontology = get_ontology()
    matched = ontology.get_fault_patterns_by_symptom(symptoms)
    return [
        {
            "name": f.name,
            "severity": f.severity.value,
            "description": f.description,
            "root_causes": f.root_causes,
            "diagnosis_steps": f.diagnosis_steps,
        }
        for f in matched
    ]


def get_optimization_strategy(issue_name: str) -> List[Dict[str, Any]]:
    """
    根据问题类型获取对应的优化策略
    """
    ontology = get_ontology()
    strategies = ontology.get_strategies_for_issue(issue_name)
    return [
        {
            "name": s.name,
            "description": s.description,
            "sql_template": s.sql_template,
            "effectiveness": s.effectiveness,
            "prerequisites": s.prerequisites,
            "applicable_db": s.applicable_db.value,
        }
        for s in strategies
    ]


# ============================================================
# 工具元数据（供 LLM Function Calling 使用）
# ============================================================

TOOLS_METADATA = [
    {
        "type": "function",
        "function": {
            "name": "parse_sql",
            "description": "解析 SQL 语句，提取表名、列名、JOIN 结构、子查询，并检测潜在性能问题（SELECT *、笛卡尔积、OR 索引失效、大偏移量分页等）",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "待解析的 SQL 语句",
                    },
                    "dialect": {
                        "type": "string",
                        "enum": ["mysql", "postgresql"],
                        "description": "数据库方言，默认 mysql",
                    },
                },
                "required": ["sql"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_explain",
            "description": "分析 EXPLAIN 执行计划输出，识别全表扫描、索引失效、文件排序、临时表、关联子查询等问题，并给出整体评估",
            "parameters": {
                "type": "object",
                "properties": {
                    "explain_output": {
                        "type": "string",
                        "description": "EXPLAIN 命令的原始输出",
                    },
                    "dialect": {
                        "type": "string",
                        "enum": ["mysql", "postgresql"],
                        "description": "数据库方言",
                    },
                },
                "required": ["explain_output"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "diagnose_issue",
            "description": "基于数据库运维本体的语义推理引擎，对症状进行语义匹配，识别查询问题类型并推荐优化策略",
            "parameters": {
                "type": "object",
                "properties": {
                    "symptoms": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "症状描述列表，如 ['全表扫描', 'Using filesort', 'OR条件']",
                    },
                    "db_system": {
                        "type": "string",
                        "enum": ["MySQL", "PostgreSQL"],
                        "description": "目标数据库系统",
                    },
                },
                "required": ["symptoms"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_fault_patterns",
            "description": "根据症状匹配数据库已知故障模式（死锁、主从复制延迟、连接耗尽、缓冲池抖动、磁盘I/O瓶颈等）",
            "parameters": {
                "type": "object",
                "properties": {
                    "symptoms": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "症状关键词，如 ['连接超时', 'TPS下降', '锁等待']",
                    },
                },
                "required": ["symptoms"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_optimization_strategy",
            "description": "根据问题类型（MissingIndex, FullTableScan, LockContention, CorrelatedSubquery 等）获取对应的优化策略详情和示例 SQL",
            "parameters": {
                "type": "object",
                "properties": {
                    "issue_name": {
                        "type": "string",
                        "description": "问题类型名称，如 MissingIndex, FullTableScan, LockContention, CorrelatedSubquery, ImplicitConversion, SuboptimalJoinOrder, CartesianJoin, StatisticsOutdated",
                    },
                },
                "required": ["issue_name"],
            },
        },
    },
]
