"""
SQL-Onto-Agent 核心智能体

融合本体知识增强的 SQL 诊断与优化智能体。
支持两种运行模式：
1. 工具链模式（无 LLM）：纯本体推理 + 规则引擎，适合快速诊断和离线场景
2. LLM 增强模式：调用大模型进行深度分析和交互式诊断（需要 API Key）
"""

import json
import logging
import re
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum

from .tools import (
    parse_sql,
    analyze_explain,
    diagnose_issue,
    check_fault_patterns,
    get_optimization_strategy,
    ParsedSQL,
    TOOLS_METADATA,
)
from .prompts import (
    SQL_DIAGNOSIS_SYSTEM,
    DIAGNOSIS_PROMPT_TEMPLATE,
    OPTIMIZATION_PROMPT_TEMPLATE,
    EXPLAIN_ANALYSIS_PROMPT,
)
from ontology import get_ontology, DBOpsOntology
from rag import get_hybrid_retriever, HybridRetriever

logger = logging.getLogger(__name__)


class AgentMode(str, Enum):
    TOOLCHAIN = "toolchain"  # 纯工具链，不需要 LLM
    LLM_ENHANCED = "llm"     # LLM 增强模式


@dataclass
class DiagnosisReport:
    """诊断报告"""
    original_sql: str
    parsed_info: Dict[str, Any]
    issues_found: List[Dict[str, Any]]
    ontology_reasoning: Dict[str, Any]
    fault_patterns: List[Dict[str, Any]]
    recommended_strategies: List[Dict[str, Any]]
    explain_analysis: Optional[Dict[str, Any]] = None
    llm_analysis: Optional[str] = None
    overall_severity: str = "medium"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "original_sql": self.original_sql,
            "parsed_info": self.parsed_info,
            "issues_found": self.issues_found,
            "ontology_reasoning": self.ontology_reasoning,
            "fault_patterns": self.fault_patterns,
            "recommended_strategies": self.recommended_strategies,
            "explain_analysis": self.explain_analysis,
            "llm_analysis": self.llm_analysis,
            "overall_severity": self.overall_severity,
        }

    def to_markdown(self) -> str:
        """生成 Markdown 格式的诊断报告"""
        lines = []
        lines.append("# 🔍 SQL 诊断报告\n")

        # 原始 SQL
        lines.append("## 📝 原始 SQL\n")
        lines.append(f"```sql\n{self.original_sql}\n```\n")

        # 总体严重程度
        severity_emoji = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}
        emoji = severity_emoji.get(self.overall_severity, "⚪")
        lines.append(f"## 总体评估: {emoji} **{self.overall_severity.upper()}**\n")

        # 发现问题
        if self.issues_found:
            lines.append("## ⚠️ 发现的问题\n")
            for i, issue in enumerate(self.issues_found, 1):
                lines.append(f"**{i}. {issue.get('type', '未知问题')}** [{issue.get('severity', 'unknown')}]")
                lines.append(f"> {issue.get('description', '')}")
                if issue.get("suggestion"):
                    lines.append(f"💡 建议: {issue['suggestion']}")
                lines.append("")

        # 本体推理
        if self.ontology_reasoning:
            lines.append("## 🧠 本体推理结果\n")
            reasoning = self.ontology_reasoning
            if reasoning.get("matched_issues"):
                lines.append("### 匹配的问题类型")
                for name, severity, desc in reasoning["matched_issues"]:
                    lines.append(f"- **{name}** [{severity}]: {desc}")
            if reasoning.get("recommended_strategies"):
                lines.append("\n### 推荐的优化策略")
                for s_name, effectiveness, desc, sql_tpl in reasoning["recommended_strategies"]:
                    lines.append(f"- **{s_name}** [{effectiveness}]")
                    lines.append(f"  {desc}")
                    if sql_tpl:
                        lines.append(f"  ```sql\n  {sql_tpl}\n  ```")
            lines.append("")

        # 故障模式
        if self.fault_patterns:
            lines.append("## 🚨 匹配的故障模式\n")
            for fp in self.fault_patterns:
                lines.append(f"### {fp['name']} [{fp['severity']}]")
                lines.append(f"{fp.get('description', '')}")
                if fp.get("root_causes"):
                    lines.append("\n**可能根因：**")
                    for cause in fp["root_causes"]:
                        lines.append(f"- {cause}")
                if fp.get("diagnosis_steps"):
                    lines.append("\n**排查步骤：**")
                    for step in fp["diagnosis_steps"]:
                        lines.append(f"1. {step}")
                lines.append("")

        # LLM 增强分析
        if self.llm_analysis:
            lines.append("## 🤖 AI 深度分析\n")
            lines.append(self.llm_analysis)
            lines.append("")

        # EXPLAIN 分析
        if self.explain_analysis:
            lines.append("## 📊 执行计划分析\n")
            ea = self.explain_analysis
            if ea.get("warnings"):
                for w in ea["warnings"]:
                    lines.append(f"- ⚠️ [{w['type']}] {w['message']}")
            lines.append(f"\n> {ea.get('overall_assessment', '')}\n")

        return "\n".join(lines)


class SQLDiagnosisAgent:
    """
    SQL 诊断智能体

    融合本体知识图谱 + RAG + LLM 的智能 SQL 诊断与优化引擎。

    Usage:
        agent = SQLDiagnosisAgent()
        report = agent.diagnose(sql="SELECT * FROM ...", explain_output="...")
        print(report.to_markdown())
    """

    def __init__(self, mode: AgentMode = AgentMode.TOOLCHAIN):
        self.mode = mode
        self.ontology = get_ontology()
        self.retriever = get_hybrid_retriever()
        self._llm_client = None
        self._llm_ready = False

        if mode == AgentMode.LLM_ENHANCED:
            self._init_llm()

        self.tool_map: Dict[str, Callable] = {
            "parse_sql": self._tool_parse_sql,
            "analyze_explain": self._tool_analyze_explain,
            "diagnose_issue": self._tool_diagnose_issue,
            "check_fault_patterns": self._tool_check_fault_patterns,
            "get_optimization_strategy": self._tool_get_optimization_strategy,
        }

        logger.info(f"✅ SQLDiagnosisAgent 初始化完成 (模式: {mode.value})")

    def _init_llm(self):
        """初始化 LLM 客户端"""
        try:
            from openai import OpenAI
            from config import LLM_CONFIG

            self._llm_client = OpenAI(
                api_key=LLM_CONFIG["api_key"],
                base_url=LLM_CONFIG["base_url"],
                timeout=LLM_CONFIG["timeout"],
            )
            self._llm_model = LLM_CONFIG["model"]
            self._llm_temperature = LLM_CONFIG["temperature"]
            self._llm_max_tokens = LLM_CONFIG["max_tokens"]
            self._llm_ready = bool(LLM_CONFIG["api_key"])
            if self._llm_ready:
                logger.info(f"🤖 LLM 已就绪: {self._llm_model}")
            else:
                logger.warning("⚠️  未配置 LLM API Key，将降级为工具链模式")
                self.mode = AgentMode.TOOLCHAIN
        except ImportError:
            logger.warning("⚠️  openai 库未安装，将使用工具链模式")
            self.mode = AgentMode.TOOLCHAIN
        except Exception as e:
            logger.warning(f"⚠️  LLM 初始化失败: {e}，将使用工具链模式")
            self.mode = AgentMode.TOOLCHAIN

    # --------------------------------------------------------
    # 主入口：SQL 诊断
    # --------------------------------------------------------

    def diagnose(
        self,
        sql: str,
        explain_output: Optional[str] = None,
        user_query: Optional[str] = None,
        db_system: str = "MySQL",
    ) -> DiagnosisReport:
        """
        对 SQL 语句进行完整诊断

        Args:
            sql: 待诊断的 SQL 语句
            explain_output: EXPLAIN 命令输出（可选）
            user_query: 用户自然语言问题（可选）
            db_system: 目标数据库 (MySQL/PostgreSQL)

        Returns:
            DiagnosisReport 诊断报告
        """
        logger.info(f"🔍 开始诊断 SQL (数据库: {db_system})")

        # Step 1: 解析 SQL
        parsed = self._tool_parse_sql(sql, db_system.lower())

        # Step 2: 提取症状（增强版：将解析结果转为本体友好的症状描述）
        symptoms = self._enrich_symptoms(sql, parsed, explain_output)

        # Step 3: 本体推理
        reasoning = self._tool_diagnose_issue(symptoms, db_system)

        # Step 4: 故障模式匹配
        faults = self._tool_check_fault_patterns(symptoms)

        # Step 5: 检索推荐策略
        strategies = []
        if reasoning.get("diagnosis", {}).get("matched_issues"):
            for issue_name, _, _ in reasoning["diagnosis"]["matched_issues"]:
                # 将中文名映射回类名
                class_name = self.ontology._get_issue_class_name_by_label(issue_name)
                strategies.extend(self._tool_get_optimization_strategy(class_name))

        # Step 6: EXPLAIN 分析
        explain_analysis = None
        if explain_output:
            explain_analysis = self._tool_analyze_explain(explain_output, db_system.lower())

        # Step 7: 汇总 issues
        issues_found = self._aggregate_issues(parsed, reasoning, explain_analysis)

        # Step 8: 评估严重程度
        overall_severity = self._assess_severity(issues_found)

        # Step 9: LLM 增强分析（如果启用）
        llm_analysis = None
        if self.mode == AgentMode.LLM_ENHANCED and self._llm_ready:
            llm_analysis = self._llm_analyze(
                sql=sql,
                explain_output=explain_output,
                user_query=user_query,
                parsed=parsed,
                reasoning=reasoning,
                db_system=db_system,
            )

        report = DiagnosisReport(
            original_sql=sql,
            parsed_info=parsed,
            issues_found=issues_found,
            ontology_reasoning=reasoning.get("diagnosis", {}),
            fault_patterns=faults,
            recommended_strategies=strategies,
            explain_analysis=explain_analysis,
            llm_analysis=llm_analysis,
            overall_severity=overall_severity,
        )

        logger.info(f"✅ 诊断完成: 发现 {len(issues_found)} 个问题, 严重程度: {overall_severity}")
        return report

    def quick_diagnose(self, sql: str) -> Dict[str, Any]:
        """
        快速诊断（仅工具链，不调用 LLM）

        Returns:
            简要诊断结果字典
        """
        report = self.diagnose(sql=sql)
        return {
            "severity": report.overall_severity,
            "issues": [
                {"type": i.get("type"), "description": i.get("description")}
                for i in report.issues_found
            ],
            "recommendations": [
                {"name": s.get("name"), "description": s.get("description")}
                for s in report.recommended_strategies
            ],
        }

    # --------------------------------------------------------
    # 工具包装器
    # --------------------------------------------------------

    def _tool_parse_sql(self, sql: str, dialect: str = "mysql") -> Dict[str, Any]:
        """工具：解析 SQL"""
        result = parse_sql(sql, dialect)
        return {
            "statement_type": result.statement_type,
            "tables": result.tables,
            "columns": result.columns,
            "join_structure": result.join_structure,
            "subqueries": result.subqueries,
            "where_conditions": result.where_conditions,
            "order_by": result.order_by,
            "has_limit": result.has_limit,
            "potential_issues": result.potential_issues,
            "complexity_score": result.complexity_score,
        }

    def _tool_analyze_explain(self, explain_output: str, dialect: str = "mysql") -> Dict[str, Any]:
        """工具：分析执行计划"""
        return analyze_explain(explain_output, dialect)

    def _tool_diagnose_issue(self, symptoms: List[str], db_system: str = "MySQL") -> Dict[str, Any]:
        """工具：本体诊断"""
        return diagnose_issue(symptoms, db_system)

    def _tool_check_fault_patterns(self, symptoms: List[str]) -> List[Dict[str, Any]]:
        """工具：故障模式匹配"""
        return check_fault_patterns(symptoms)

    def _tool_get_optimization_strategy(self, issue_name: str) -> List[Dict[str, Any]]:
        """工具：获取优化策略"""
        if not issue_name:
            return []
        return get_optimization_strategy(issue_name)

    def call_tool(self, tool_name: str, **kwargs) -> Any:
        """统一工具调用接口（供 LLM Function Calling 使用）"""
        if tool_name not in self.tool_map:
            return {"error": f"未知工具: {tool_name}"}
        try:
            return self.tool_map[tool_name](**kwargs)
        except Exception as e:
            return {"error": f"工具执行失败: {str(e)}"}

    def _enrich_symptoms(
        self,
        sql: str,
        parsed: Dict[str, Any],
        explain_output: Optional[str],
    ) -> List[str]:
        """
        将 SQL 解析结果和 EXPLAIN 转换为本体引擎可理解的症状描述。

        生成的症状包含中英文关键词，确保能命中本体中的知识条目。
        """
        symptoms = []

        # 原始 SQL
        symptoms.append(sql)

        # EXPLAIN 中的技术指标
        if explain_output:
            symptoms.append(explain_output)
            explain_upper = explain_output.upper()
            if "ALL" in explain_upper:
                symptoms.append("全表扫描 type=ALL")
            if "FILESORT" in explain_upper:
                symptoms.append("Using filesort 文件排序")
            if "TEMPORARY" in explain_upper:
                symptoms.append("Using temporary 临时表")
            if "DEPENDENT SUBQUERY" in explain_upper:
                symptoms.append("关联子查询 DEPENDENT SUBQUERY")
            if "NO" in explain_upper and "KEY" in explain_upper:
                symptoms.append("未使用索引 key=NULL")

        # 从 SQL 解析结果中推断症状
        sql_upper = sql.upper()
        issues = parsed.get("potential_issues", [])

        # 包含已有的中文症状
        symptoms.extend(issues)

        # 补充结构化症状
        if "SELECT *" in sql_upper:
            symptoms.append("SELECT *")
        if "LIKE '%" in sql_upper:
            symptoms.append("前导通配符 LIKE '%...' 索引失效")
        if re.search(r"\bOR\b", sql_upper) and "UNION" not in sql_upper:
            symptoms.append("OR条件 可能无法使用索引")
        if re.search(r"LIMIT\s+\d+\s+OFFSET\s+\d+", sql_upper):
            symptoms.append("大偏移量分页 OFFSET")
        if "NOT IN" in sql_upper:
            symptoms.append("NOT IN子查询")
        if "IN (SELECT" in sql_upper or "= (SELECT" in sql_upper:
            symptoms.append("子查询")
        if "GROUP BY" in sql_upper:
            symptoms.append("GROUP BY聚合")
        if "ORDER BY" in sql_upper:
            symptoms.append("ORDER BY排序")
        if "JOIN" in sql_upper:
            symptoms.append("JOIN关联查询")
            join_count = len(parsed.get("join_structure", []))
            if join_count >= 2:
                symptoms.append("多表JOIN")
            # 检测无 ON 条件的 JOIN (笛卡尔积)
            has_no_on = False
            for join_info in parsed.get("join_structure", []):
                if not join_info.get("on_condition"):
                    has_no_on = True
                    break
            if has_no_on:
                symptoms.append("笛卡尔积 缺少ON条件")
        if re.search(r"\bWHERE\b", sql_upper):
            symptoms.append("有WHERE条件")

        return [s for s in symptoms if s]

    def _aggregate_issues(
        self,
        parsed: Dict[str, Any],
        reasoning: Dict[str, Any],
        explain_analysis: Optional[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """汇总所有发现的问题"""
        issues = []

        # 来自 SQL 解析的问题
        for issue_text in parsed.get("potential_issues", []):
            issues.append({
                "source": "sql_parser",
                "type": "SQL 解析发现",
                "severity": self._text_to_severity(issue_text),
                "description": issue_text,
            })

        # 来自本体推理的问题
        diagnosis = reasoning.get("diagnosis", {})
        for issue_name, severity, desc in diagnosis.get("matched_issues", []):
            issues.append({
                "source": "ontology",
                "type": issue_name,
                "severity": severity,
                "description": desc,
            })

        # 来自 EXPLAIN 分析的问题
        if explain_analysis:
            for w in explain_analysis.get("warnings", []):
                issues.append({
                    "source": "explain_analyzer",
                    "type": w.get("type", "未知"),
                    "severity": w.get("severity", "medium"),
                    "description": w.get("message", ""),
                })

        # 去重排序
        seen = set()
        unique_issues = []
        for issue in issues:
            key = issue["description"][:60]
            if key not in seen:
                seen.add(key)
                unique_issues.append(issue)

        severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        unique_issues.sort(key=lambda x: severity_order.get(x.get("severity", "low"), 99))

        return unique_issues

    def _assess_severity(self, issues: List[Dict[str, Any]]) -> str:
        """根据问题列表评估整体严重程度"""
        if not issues:
            return "low"
        severities = [i.get("severity", "low") for i in issues]
        if "critical" in severities:
            return "critical"
        if severities.count("high") >= 2:
            return "critical"
        if "high" in severities:
            return "high"
        if severities.count("medium") >= 3:
            return "high"
        if "medium" in severities:
            return "medium"
        return "low"

    def _text_to_severity(self, text: str) -> str:
        """根据文本中的 emoji 判断严重程度"""
        if "❌" in text:
            return "high"
        if "⚠️" in text:
            return "medium"
        if "📌" in text or "💡" in text:
            return "low"
        return "medium"

    def _llm_analyze(
        self,
        sql: str,
        explain_output: Optional[str],
        user_query: Optional[str],
        parsed: Dict[str, Any],
        reasoning: Dict[str, Any],
        db_system: str,
    ) -> Optional[str]:
        """调用 LLM 进行深度分析"""
        try:
            # 准备上下文
            ontology_knowledge = json.dumps(
                reasoning.get("diagnosis", {}), ensure_ascii=False, indent=2
            )

            prompt = DIAGNOSIS_PROMPT_TEMPLATE.format(
                user_query=user_query or "请分析这个 SQL 的性能问题",
                sql_content=sql,
                explain_output=explain_output or "(未提供)",
                ontology_knowledge=ontology_knowledge,
                knowledge_base_context="(使用内置本体知识库)",
                db_system=db_system,
            )

            # 构建 messages
            messages = [
                {"role": "system", "content": SQL_DIAGNOSIS_SYSTEM},
                {"role": "user", "content": prompt},
            ]

            # 调用 LLM
            response = self._llm_client.chat.completions.create(
                model=self._llm_model,
                messages=messages,
                temperature=10 * self._llm_temperature,
                max_tokens=self._llm_max_tokens,
                tools=TOOLS_METADATA if self.mode == AgentMode.LLM_ENHANCED else None,
            )

            # 处理可能的 tool calls
            message = response.choices[0].message
            if message.tool_calls:
                # 执行工具调用
                tool_results = []
                for tc in message.tool_calls:
                    tool_name = tc.function.name
                    tool_args = json.loads(tc.function.arguments)
                    result = self.call_tool(tool_name, **tool_args)
                    tool_results.append({
                        "tool": tool_name,
                        "result": str(result)[:500],
                    })

                # 将工具结果返回给 LLM 生成最终答案
                messages.append(message.model_dump())
                messages.append({
                    "role": "tool",
                    "content": json.dumps(tool_results, ensure_ascii=False),
                })
                final_response = self._llm_client.chat.completions.create(
                    model=self._llm_model,
                    messages=messages,
                    temperature=self._llm_temperature,
                    max_tokens=self._llm_max_tokens,
                )
                return final_response.choices[0].message.content

            return message.content

        except Exception as e:
            logger.error(f"LLM 分析失败: {e}")
            return f"(LLM 分析暂时不可用: {str(e)})"


# ============================================================
# 便捷函数
# ============================================================

def create_agent(use_llm: bool = False) -> SQLDiagnosisAgent:
    """创建诊断智能体实例"""
    mode = AgentMode.LLM_ENHANCED if use_llm else AgentMode.TOOLCHAIN
    return SQLDiagnosisAgent(mode=mode)
