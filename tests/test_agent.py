"""
SQL-Onto-Agent 测试
"""

import sys
from pathlib import Path

# 确保项目根在 sys.path 中
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

from ontology import get_ontology, DBOpsOntology
from agent.tools import parse_sql, analyze_explain, diagnose_issue, check_fault_patterns
from agent.sql_agent import SQLDiagnosisAgent, AgentMode


# ============================================================
# Ontology Tests
# ============================================================

class TestOntology:
    """本体引擎测试"""

    @classmethod
    def setup_class(cls):
        cls.onto = get_ontology()

    def test_ontology_built(self):
        """测试本体正确构建"""
        assert self.onto._built
        stats = self.onto.get_stats()
        assert stats["total_triples"] > 0
        assert stats["inference_rules_count"] > 0

    def test_query_issues_loaded(self):
        """测试查询问题知识加载"""
        issues = self.onto.get_all_issues()
        assert len(issues) >= 5
        assert "缺失索引" in [i.name for i in issues.values()]
        assert "全表扫描" in [i.name for i in issues.values()]

    def test_optimization_strategies_loaded(self):
        """测试优化策略加载"""
        strategies = self.onto.get_all_strategies()
        assert len(strategies) >= 5
        assert "CreateIndex" in strategies

    def test_fault_patterns_loaded(self):
        """测试故障模式加载"""
        faults = self.onto.get_all_faults()
        assert len(faults) >= 3
        assert "ReplicationLag" in faults

    def test_reasoning_for_missing_index(self):
        """测试缺失索引推理"""
        symptoms = ["全表扫描", "type=ALL", "未使用索引"]
        result = self.onto.reason_about_query(symptoms)
        assert len(result["matched_issues"]) > 0
        assert len(result["recommended_strategies"]) > 0

    def test_reasoning_for_lock_contention(self):
        """测试锁竞争推理"""
        symptoms = ["锁等待", "无法获取锁", "事务超时"]
        result = self.onto.reason_about_query(symptoms)
        assert len(result["matched_issues"]) > 0

    def test_reasoning_no_match(self):
        """测试无匹配症状"""
        symptoms = ["xyz不存在的症状abc"]
        result = self.onto.reason_about_query(symptoms)
        assert len(result["matched_issues"]) == 0

    def test_fault_pattern_matching(self):
        """测试故障模式匹配"""
        faults = self.onto.get_fault_patterns_by_symptom(["死锁", "锁等待", "事务"])
        assert len(faults) > 0

    def test_serialize_ontology(self):
        """测试本体序列化"""
        import tempfile, os
        fd, path = tempfile.mkstemp(suffix=".ttl")
        os.close(fd)
        try:
            result = self.onto.serialize(path)
            assert Path(result).exists()
            assert Path(result).stat().st_size > 0
        finally:
            Path(path).unlink(missing_ok=True)

    def test_reasoning_graph(self):
        """测试推理图构建"""
        assert self.onto.reasoning_graph.number_of_nodes() > 10
        assert self.onto.reasoning_graph.number_of_edges() > 10


# ============================================================
# Tools Tests
# ============================================================

class TestSQLParser:
    """SQL 解析工具测试"""

    def test_parse_simple_select(self):
        result = parse_sql("SELECT id, name FROM users WHERE status = 'active'")
        assert result.statement_type == "SELECT"
        assert "users" in result.tables
        assert result.complexity_score >= 0

    def test_parse_select_star(self):
        result = parse_sql("SELECT * FROM orders WHERE create_time > '2024-01-01'")
        assert "SELECT *" in str(result.potential_issues) or len(result.potential_issues) > 0

    def test_parse_multiple_joins(self):
        sql = """
        SELECT o.*, u.name, p.title
        FROM orders o
        JOIN users u ON o.user_id = u.id
        JOIN products p ON o.product_id = p.id
        WHERE o.create_time > '2024-01-01'
        """
        result = parse_sql(sql)
        assert len(result.tables) >= 3
        assert len(result.join_structure) >= 2

    def test_parse_cartesian_join_detection(self):
        sql = "SELECT * FROM orders o, users u"
        result = parse_sql(sql)
        issues_text = " ".join(result.potential_issues)
        assert "笛卡尔积" in issues_text

    def test_parse_large_offset_pagination(self):
        sql = "SELECT * FROM users ORDER BY id LIMIT 20 OFFSET 50000"
        result = parse_sql(sql)
        issues_text = " ".join(result.potential_issues)
        assert "OFFSET" in issues_text

    def test_parse_pg_dialect(self):
        result = parse_sql("SELECT * FROM users LIMIT 10", dialect="postgresql")
        assert result.statement_type == "SELECT"

    def test_parse_subquery(self):
        sql = "SELECT * FROM users WHERE id IN (SELECT user_id FROM orders)"
        result = parse_sql(sql)
        assert len(result.subqueries) > 0

    def test_parse_not_in(self):
        sql = "SELECT * FROM users WHERE id NOT IN (SELECT user_id FROM blacklist)"
        result = parse_sql(sql)
        issues_text = " ".join(result.potential_issues)
        assert "NOT IN" in issues_text


class TestExplainAnalyzer:
    """EXPLAIN 分析工具测试"""

    def test_analyze_full_table_scan(self):
        explain = "id | select_type | table | type | key | rows | Extra\n1 | SIMPLE | orders | ALL | NULL | 500000 | Using where"
        result = analyze_explain(explain)
        assert len(result["warnings"]) > 0
        assert any("ALL" in str(w) for w in result["warnings"])

    def test_analyze_filesort(self):
        explain = "id | select_type | table | type | key | rows | Extra\n1 | SIMPLE | users | index | idx_name | 10000 | Using filesort"
        result = analyze_explain(explain)
        assert any("filesort" in str(w).lower() for w in result["warnings"])

    def test_analyze_temporary(self):
        explain = "1 | SIMPLE | t | ALL | NULL | 10000 | Using temporary; Using filesort"
        result = analyze_explain(explain)
        assert any("temporary" in str(w).lower() for w in result["warnings"])

    def test_analyze_dependent_subquery(self):
        explain = "1 | PRIMARY | u | ALL | NULL | 1000 | \n2 | DEPENDENT SUBQUERY | o | ref | idx_uid | 5 | Using where"
        result = analyze_explain(explain)
        assert any("DEPENDENT" in str(w).upper() for w in result["warnings"])


class TestOntologyTools:
    """本体诊断工具测试"""

    def test_diagnose_issue(self):
        result = diagnose_issue(["全表扫描", "type=ALL", "Using filesort"])
        assert result["diagnosis"]["matched_issues"]
        assert len(result["diagnosis"]["matched_issues"]) > 0

    def test_check_fault_patterns(self):
        result = check_fault_patterns(["死锁", "锁等待"])
        assert len(result) > 0

    def test_get_optimization_strategy(self):
        from agent.tools import get_optimization_strategy
        result = get_optimization_strategy("MissingIndex")
        assert len(result) > 0
        assert any("索引" in s["name"] for s in result)


# ============================================================
# Agent Tests
# ============================================================

class TestSQLDiagnosisAgent:
    """诊断智能体测试"""

    @classmethod
    def setup_class(cls):
        cls.agent = SQLDiagnosisAgent(mode=AgentMode.TOOLCHAIN)

    def test_diagnose_simple_sql(self):
        report = self.agent.diagnose(
            sql="SELECT * FROM orders WHERE create_time > '2024-01-01'",
            db_system="MySQL",
        )
        assert report.original_sql
        assert report.overall_severity in ("critical", "high", "medium", "low")
        assert report.parsed_info

    def test_diagnose_with_explain(self):
        report = self.agent.diagnose(
            sql="SELECT * FROM orders o JOIN users u ON o.user_id = u.id WHERE o.status = 'pending'",
            explain_output="1 | SIMPLE | o | ALL | NULL | 500000 | Using where; Using filesort\n1 | SIMPLE | u | eq_ref | PRIMARY | 1 | NULL",
            db_system="MySQL",
        )
        assert report.explain_analysis
        assert report.explain_analysis["warnings"]

    def test_diagnose_complex_sql(self):
        sql = """
        SELECT u.*, (SELECT COUNT(*) FROM orders o WHERE o.user_id = u.id) as cnt
        FROM users u
        WHERE u.create_time > '2024-01-01'
        """
        report = self.agent.diagnose(sql=sql)
        assert len(report.issues_found) > 0

    def test_quick_diagnose(self):
        result = self.agent.quick_diagnose(
            sql="SELECT * FROM orders WHERE create_time > '2024-01-01' ORDER BY amount DESC LIMIT 100 OFFSET 50000"
        )
        assert "severity" in result
        assert "issues" in result
        assert "recommendations" in result

    def test_report_to_dict(self):
        report = self.agent.diagnose(sql="SELECT * FROM orders")
        d = report.to_dict()
        assert "original_sql" in d
        assert "overall_severity" in d

    def test_report_to_markdown(self):
        report = self.agent.diagnose(sql="SELECT * FROM orders")
        md = report.to_markdown()
        assert "诊断报告" in md
        assert "SELECT" in md

    def test_aggregate_issues(self):
        sql = "SELECT * FROM products WHERE category_id = 5 OR price < 100"
        report = self.agent.diagnose(sql=sql)
        assert len(report.issues_found) > 0
        # 应该检测到 OR 条件问题
        issues_text = " ".join(
            i.get("description", "") for i in report.issues_found
        )
        assert any(kw in issues_text for kw in ["OR", "索引", "UNION"])

    def test_multiple_issues_detection(self):
        sql = """
        SELECT * FROM orders o, users u
        WHERE o.user_id = u.id
          AND o.create_time > '2024-01-01'
          AND u.status = 'active'
        ORDER BY o.amount DESC
        LIMIT 50 OFFSET 10000
        """
        report = self.agent.diagnose(sql=sql)
        assert len(report.issues_found) >= 1


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
