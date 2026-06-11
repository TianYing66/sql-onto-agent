#!/usr/bin/env python3
"""
SQL-Onto-Agent 项目入口

用法：
  # 命令行诊断模式
  python run.py diagnose --sql "SELECT * FROM users WHERE ..."

  # 启动 Web 服务
  python run.py web

  # 查看本体知识库统计
  python run.py ontology-stats

  # 运行演示
  python run.py demo
"""

import argparse
import sys
import json
from pathlib import Path

# 修复 Windows 控制台编码问题
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# 确保项目根目录在 Python Path 中
sys.path.insert(0, str(Path(__file__).parent))


def cmd_diagnose(args):
    """命令行诊断"""
    from agent import create_agent

    sql = args.sql
    if not sql:
        # 从文件中读取
        if args.file:
            sql = Path(args.file).read_text(encoding="utf-8")
        else:
            print("❌ 请提供 --sql 或 --file 参数")
            sys.exit(1)

    print(f"🔍 正在诊断 SQL... (数据库: {args.db})")
    print()

    agent = create_agent(use_llm=args.llm)
    report = agent.diagnose(
        sql=sql,
        explain_output=args.explain,
        user_query=args.query,
        db_system=args.db,
    )

    print(report.to_markdown())

    # 可选导出 JSON
    if args.output:
        output_path = Path(args.output)
        output_path.write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"📄 已导出 JSON: {output_path}")


def cmd_web(args):
    """启动 Web 服务"""
    import uvicorn
    print("🚀 启动 SQL-Onto-Agent Web 服务...")
    print(f"📍 地址: http://localhost:{args.port}")
    print(f"📖 API 文档: http://localhost:{args.port}/api/docs")
    print()
    uvicorn.run(
        "api.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )


def cmd_ontology_stats(args):
    """查看本体统计"""
    from ontology import get_ontology

    onto = get_ontology()
    stats = onto.get_stats()

    print("=" * 60)
    print("🧠 数据库运维本体 (DB-Ops Ontology) 统计")
    print("=" * 60)
    print(f"RDF 三元组数量: {stats['total_triples']}")
    print(f"推理规则数量: {stats['inference_rules_count']}")
    print(f"推理图节点数: {stats['reasoning_graph_nodes']}")
    print(f"推理图边数: {stats['reasoning_graph_edges']}")
    print()

    print("📋 查询问题类型:")
    for name, desc in stats["query_issue_types"].items():
        print(f"  - {name}: {desc}")

    print()
    print("🔧 优化策略:")
    for name, desc in stats["optimization_strategies"].items():
        print(f"  - {name}: {desc}")

    print()
    print("🚨 故障模式:")
    for name, desc in stats["fault_patterns"].items():
        print(f"  - {name}: {desc}")

    # 可选序列化
    if args.export:
        onto.serialize(args.export)
        print(f"\n💾 本体已导出至: {args.export}")


def cmd_demo(args):
    """运行演示"""
    from agent import create_agent, parse_sql

    print("=" * 60)
    print("🧠 SQL-Onto-Agent 演示")
    print("=" * 60)
    print()

    # 加载示例 SQL
    samples_file = Path(__file__).parent / "data" / "samples" / "sample_queries.sql"
    samples_text = samples_file.read_text(encoding="utf-8")

    # 按注释分割
    queries = []
    current_comment = ""
    current_sql = []

    for line in samples_text.split("\n"):
        if line.startswith("-- ") and not line.startswith("-- ="):
            if current_sql and current_sql[0].strip():
                queries.append((current_comment, "\n".join(current_sql)))
            current_comment = line[3:]
            current_sql = []
        elif not line.startswith("--"):
            current_sql.append(line)

    if current_sql and current_sql[0].strip():
        queries.append((current_comment, "\n".join(current_sql)))

    # 演示前 N 条
    demo_count = min(args.count, len(queries))
    agent = create_agent(use_llm=False)

    for i, (comment, sql) in enumerate(queries[:demo_count], 1):
        sql = sql.strip()
        if not sql or sql == ";":
            continue

        print(f"\n{'=' * 60}")
        print(f"📋 示例 {i}/{demo_count}: {comment}")
        print(f"{'=' * 60}")
        print()

        # 快速诊断
        result = agent.quick_diagnose(sql=sql)

        print(f"严重程度: {result['severity'].upper()}")
        print(f"发现问题: {len(result['issues'])} 个")
        for issue in result["issues"]:
            print(f"  • {issue['type']}: {issue['description'][:100]}...")
        print(f"推荐策略: {len(result['recommendations'])} 条")
        for rec in result["recommendations"]:
            print(f"  • {rec['name']}")

        if i < demo_count:
            input("\n按 Enter 继续下一个示例...")

    print("\n✅ 演示完成！")


def main():
    parser = argparse.ArgumentParser(
        description="SQL-Onto-Agent - 基于本体的智能 SQL 诊断助手",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # diagnose
    p_diag = subparsers.add_parser("diagnose", help="命令行 SQL 诊断")
    p_diag.add_argument("--sql", type=str, help="待诊断的 SQL 语句")
    p_diag.add_argument("--file", type=str, help="从文件读取 SQL")
    p_diag.add_argument("--explain", type=str, default=None, help="EXPLAIN 输出")
    p_diag.add_argument("--query", type=str, default=None, help="用户问题描述")
    p_diag.add_argument("--db", type=str, default="MySQL", choices=["MySQL", "PostgreSQL"])
    p_diag.add_argument("--llm", action="store_true", help="启用 LLM 增强分析")
    p_diag.add_argument("--output", type=str, help="导出 JSON 报告路径")

    # web
    p_web = subparsers.add_parser("web", help="启动 Web 服务")
    p_web.add_argument("--host", type=str, default="0.0.0.0")
    p_web.add_argument("--port", type=int, default=8000)
    p_web.add_argument("--reload", action="store_true", default=False)

    # ontology-stats
    p_stats = subparsers.add_parser("ontology-stats", help="查看本体统计")
    p_stats.add_argument("--export", type=str, help="导出 Turtle 文件路径")

    # demo
    p_demo = subparsers.add_parser("demo", help="运行演示")
    p_demo.add_argument("--count", type=int, default=5, help="演示示例数量")

    args = parser.parse_args()

    if args.command == "diagnose":
        cmd_diagnose(args)
    elif args.command == "web":
        cmd_web(args)
    elif args.command == "ontology-stats":
        cmd_ontology_stats(args)
    elif args.command == "demo":
        cmd_demo(args)
    else:
        parser.print_help()
        print("\n💡 快速开始: python run.py demo")


if __name__ == "__main__":
    main()
