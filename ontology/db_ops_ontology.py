"""
数据库运维领域本体 (DB-Ops Ontology)

基于 RDF/OWL 建模数据库运维领域的核心概念与语义关系，
支撑 SQL 优化诊断过程中的语义推理与知识增强。

本体核心概念：
  - 数据库对象 (Table, Index, Column, View)
  - 查询问题 (SlowQuery, MissingIndex, TableScan, LockContention, Deadlock, ...)
  - 优化策略 (CreateIndex, RewriteQuery, PartitionTable, UpdateStatistics, ...)
  - 故障模式 (ReplicationLag, ConnectionExhaustion, BufferPoolThrashing, ...)
  - 数据库系统 (MySQL, PostgreSQL)

语义关系：
  - hasIssue:      Query -> QueryIssue
  - recommends:    QueryIssue -> OptimizationStrategy
  - affects:       FaultPattern -> DatabaseObject
  - causedBy:      FaultPattern -> QueryIssue
  - relatedTo:     QueryIssue -> QueryIssue
  - appliesTo:     OptimizationStrategy -> DatabaseSystem
"""

import logging
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple, Any
from dataclasses import dataclass, field
from enum import Enum

from rdflib import Graph, Namespace, RDF, RDFS, OWL, XSD, URIRef, Literal, BNode
from rdflib.namespace import DC, FOAF
import networkx as nx

from config import ONTOLOGY_CONFIG

logger = logging.getLogger(__name__)

# ============================================================
# 命名空间定义
# ============================================================
DBO = Namespace(ONTOLOGY_CONFIG["namespace"])
EX = Namespace("http://example.org/")

# 标准前缀
NAMESPACES = {
    "dbo": DBO,
    "rdf": RDF,
    "rdfs": RDFS,
    "owl": OWL,
    "xsd": XSD,
    "ex": EX,
}


# ============================================================
# 枚举定义
# ============================================================
class Severity(str, Enum):
    """问题严重程度"""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class DbSystem(str, Enum):
    """支持的数据库系统"""
    MYSQL = "MySQL"
    POSTGRESQL = "PostgreSQL"
    BOTH = "Both"


# ============================================================
# 领域数据类
# ============================================================
@dataclass
class DatabaseObject:
    """数据库对象基类"""
    uri: str
    name: str
    db_system: DbSystem
    description: str = ""


@dataclass
class Table(DatabaseObject):
    """数据表"""
    columns: List["Column"] = field(default_factory=list)
    row_count: int = 0
    engine: str = "InnoDB"


@dataclass
class Column(DatabaseObject):
    """数据列"""
    data_type: str = "VARCHAR"
    nullable: bool = True
    is_indexed: bool = False
    is_primary_key: bool = False
    cardinality: int = 0


@dataclass
class Index(DatabaseObject):
    """索引"""
    table_name: str = ""
    columns: List[str] = field(default_factory=list)
    index_type: str = "BTREE"
    is_unique: bool = False


@dataclass
class QueryIssue:
    """查询问题基类"""
    uri: str
    name: str
    severity: Severity = Severity.MEDIUM
    description: str = ""
    typical_symptoms: List[str] = field(default_factory=list)
    applicable_db: DbSystem = DbSystem.BOTH


@dataclass
class OptimizationStrategy:
    """优化策略"""
    uri: str
    name: str
    description: str = ""
    sql_template: str = ""  # 示例 SQL 模板
    applicable_db: DbSystem = DbSystem.BOTH
    effectiveness: str = "high"  # high, medium, low
    prerequisites: List[str] = field(default_factory=list)


@dataclass
class FaultPattern:
    """故障模式"""
    uri: str
    name: str
    severity: Severity = Severity.HIGH
    description: str = ""
    root_causes: List[str] = field(default_factory=list)
    diagnosis_steps: List[str] = field(default_factory=list)
    related_issues: List[str] = field(default_factory=list)


# ============================================================
# 本体引擎
# ============================================================
class DBOpsOntology:
    """
    数据库运维领域本体引擎

    提供：
    1. 本体的构建与序列化（Turtle/OWL）
    2. 语义推理（基于规则的推理引擎）
    3. 概念查询与关系遍历
    """

    def __init__(self):
        self.graph = Graph()
        self._bind_namespaces()

        # 推理图（用于快速语义查询）
        self.reasoning_graph = nx.DiGraph()

        # 知识索引
        self._query_issues: Dict[str, QueryIssue] = {}
        self._optimization_strategies: Dict[str, OptimizationStrategy] = {}
        self._fault_patterns: Dict[str, FaultPattern] = {}
        self._tables: Dict[str, Table] = {}

        # 语义规则
        self._inference_rules: List[Tuple[str, str, str]] = []

        self._built = False

    def _bind_namespaces(self):
        """绑定命名空间前缀"""
        for prefix, ns in NAMESPACES.items():
            self.graph.bind(prefix, ns)

    # --------------------------------------------------------
    # 本体构建
    # --------------------------------------------------------
    def build(self) -> "DBOpsOntology":
        """构建完整的领域本体"""
        logger.info("🏗️  构建数据库运维领域本体...")

        self._define_classes()
        self._define_properties()
        self._populate_query_issues()
        self._populate_optimization_strategies()
        self._populate_fault_patterns()
        self._build_inference_rules()
        self._build_reasoning_graph()

        self._built = True
        logger.info(
            f"✅ 本体构建完成: "
            f"{len(self._query_issues)} 类查询问题, "
            f"{len(self._optimization_strategies)} 条优化策略, "
            f"{len(self._fault_patterns)} 种故障模式, "
            f"{len(self._inference_rules)} 条推理规则"
        )
        return self

    def _define_classes(self):
        """定义本体核心类"""
        classes = [
            # 数据库对象层次
            (DBO.DatabaseObject, None),
            (DBO.Table, DBO.DatabaseObject),
            (DBO.Index, DBO.DatabaseObject),
            (DBO.Column, DBO.DatabaseObject),
            (DBO.View, DBO.DatabaseObject),
            # 查询问题层次
            (DBO.QueryIssue, None),
            (DBO.SlowQuery, DBO.QueryIssue),
            (DBO.MissingIndex, DBO.QueryIssue),
            (DBO.FullTableScan, DBO.QueryIssue),
            (DBO.LockContention, DBO.QueryIssue),
            (DBO.CartesianJoin, DBO.QueryIssue),
            (DBO.ImplicitConversion, DBO.QueryIssue),
            (DBO.SuboptimalJoinOrder, DBO.QueryIssue),
            (DBO.StatisticsOutdated, DBO.QueryIssue),
            (DBO.CorrelatedSubquery, DBO.QueryIssue),
            # 优化策略层次
            (DBO.OptimizationStrategy, None),
            (DBO.CreateIndex, DBO.OptimizationStrategy),
            (DBO.RewriteQuery, DBO.OptimizationStrategy),
            (DBO.PartitionTable, DBO.OptimizationStrategy),
            (DBO.UpdateStatistics, DBO.OptimizationStrategy),
            (DBO.AddQueryHint, DBO.OptimizationStrategy),
            (DBO.DenormalizeTable, DBO.OptimizationStrategy),
            (DBO.AdjustSchema, DBO.OptimizationStrategy),
            # 故障模式层次
            (DBO.FaultPattern, None),
            (DBO.ReplicationLag, DBO.FaultPattern),
            (DBO.ConnectionExhaustion, DBO.FaultPattern),
            (DBO.Deadlock, DBO.FaultPattern),
            (DBO.BufferPoolThrashing, DBO.FaultPattern),
            (DBO.DiskIOBottleneck, DBO.FaultPattern),
            # 数据库系统
            (DBO.DatabaseSystem, None),
            (DBO.MySQL, DBO.DatabaseSystem),
            (DBO.PostgreSQL, DBO.DatabaseSystem),
        ]
        for cls, parent in classes:
            self.graph.add((cls, RDF.type, OWL.Class))
            if parent:
                self.graph.add((cls, RDFS.subClassOf, parent))

    def _define_properties(self):
        """定义本体属性（语义关系）"""
        properties = [
            # 对象属性
            (DBO.hasIssue, RDF.type, OWL.ObjectProperty),
            (DBO.recommends, RDF.type, OWL.ObjectProperty),
            (DBO.affects, RDF.type, OWL.ObjectProperty),
            (DBO.causedBy, RDF.type, OWL.ObjectProperty),
            (DBO.relatedTo, RDF.type, OWL.ObjectProperty),
            (DBO.appliesTo, RDF.type, OWL.ObjectProperty),
            (DBO.hasColumn, RDF.type, OWL.ObjectProperty),
            (DBO.belongsToTable, RDF.type, OWL.ObjectProperty),
            # 数据属性
            (DBO.severity, RDF.type, OWL.DatatypeProperty),
            (DBO.effectiveness, RDF.type, OWL.DatatypeProperty),
            (DBO.symptom, RDF.type, OWL.DatatypeProperty),
        ]
        for prop_triple in properties:
            self.graph.add(prop_triple)

        # 属性 domain/range
        self.graph.add((DBO.hasIssue, RDFS.domain, DBO.DatabaseObject))
        self.graph.add((DBO.hasIssue, RDFS.range, DBO.QueryIssue))
        self.graph.add((DBO.recommends, RDFS.domain, DBO.QueryIssue))
        self.graph.add((DBO.recommends, RDFS.range, DBO.OptimizationStrategy))
        self.graph.add((DBO.causedBy, RDFS.domain, DBO.FaultPattern))
        self.graph.add((DBO.causedBy, RDFS.range, DBO.QueryIssue))
        self.graph.add((DBO.affects, RDFS.domain, DBO.FaultPattern))
        self.graph.add((DBO.affects, RDFS.range, DBO.DatabaseObject))
        self.graph.add((DBO.appliesTo, RDFS.domain, DBO.OptimizationStrategy))
        self.graph.add((DBO.appliesTo, RDFS.range, DBO.DatabaseSystem))
        self.graph.add((DBO.severity, RDFS.range, XSD.string))
        self.graph.add((DBO.effectiveness, RDFS.range, XSD.string))

    # --------------------------------------------------------
    # 知识注入：查询问题
    # --------------------------------------------------------
    def _populate_query_issues(self):
        """注入查询问题知识"""

        issues_data = [
            ("MissingIndex", "缺失索引", Severity.HIGH, DbSystem.BOTH,
             "查询因缺少合适的索引而导致全表扫描或索引扫描效率低下。full table scan, no index used, key is NULL",
             ["查询响应时间随数据量增长而线性变慢", "EXPLAIN 输出显示 type=ALL（全表扫描）",
              "rows_examined 远大于 rows_sent", "Extra 列显示 Using filesort / Using temporary",
              "full table scan", "type=ALL", "no index", "key=NULL", "slow query", "ORDER BY排序", "文件排序"]),

            ("FullTableScan", "全表扫描", Severity.HIGH, DbSystem.BOTH,
             "查询未使用索引，扫描整张表的所有行，在大表上性能极差。full table scan, table scan, sequential scan",
             ["WHERE 条件列无索引", "JOIN 缺少关联条件或索引",
              "数据量大时查询时间超过秒级", "CPU 使用率飙升",
              "full table scan", "table scan", "seq scan", "WHERE", "JOIN关联查询"]),

            ("LockContention", "锁竞争", Severity.CRITICAL, DbSystem.BOTH,
             "多个事务竞争同一资源的锁，导致事务等待或超时。lock contention, lock wait, deadlock",
             ["大量事务处于 Lock wait 状态", "应用日志出现 Lock wait timeout 错误",
              "TPS 突然下降", "information_schema.innodb_trx 显示长时间未提交事务",
              "lock wait", "lock timeout", "deadlock", "dead lock"]),

            ("CartesianJoin", "笛卡尔积连接", Severity.HIGH, DbSystem.BOTH,
             "JOIN 缺少 ON 条件，产生笛卡尔积，结果集爆炸。cartesian join, cross join without ON, missing join condition",
             ["结果集行数异常大", "查询耗时远超预期",
              "EXPLAIN 中 rows 列出现超大数值", "内存使用急剧上升",
              "cartesian", "cross join", "no ON condition", "missing join condition", "笛卡尔积", "缺少ON条件"]),

            ("ImplicitConversion", "隐式类型转换", Severity.MEDIUM, DbSystem.BOTH,
             "WHERE 条件中字段类型与比较值类型不一致，导致索引失效。implicit type conversion, type mismatch, index失效",
             ["varchar 字段用数字条件查询走全表扫描", "EXPLAIN key 列为 NULL",
              "查询本应很快但实际很慢", "字符集不一致导致索引失效",
              "implicit conversion", "type conversion", "type mismatch", "数据类型不匹配"]),

            ("SuboptimalJoinOrder", "非最优连接顺序", Severity.MEDIUM, DbSystem.BOTH,
             "优化器选择的 JOIN 顺序非最优，导致中间结果集过大。suboptimal join order, bad join plan",
             ["多表 JOIN 时中间结果集膨胀",
              "使用 STRAIGHT_JOIN 指定顺序后性能显著提升",
              "MySQL 的 join_buffer_size 不够用",
              "JOIN order", "join optimization", "多表JOIN", "JOIN关联查询"]),

            ("StatisticsOutdated", "统计信息过期", Severity.MEDIUM, DbSystem.BOTH,
             "表的统计信息未及时更新，导致优化器做出错误的执行计划选择。outdated statistics, stale stats",
             ["数据变更量很大但从未执行 ANALYZE TABLE",
              "EXPLAIN 显示的 rows 估算值与实际严重不符",
              "强制使用某索引（FORCE INDEX）后性能反而变好",
              "ANALYZE TABLE", "stale statistics", "outdated stats"]),

            ("CorrelatedSubquery", "关联子查询", Severity.MEDIUM, DbSystem.BOTH,
             "子查询引用了外部查询的列，导致每行都要执行一次子查询。correlated subquery, dependent subquery",
             ["EXPLAIN 中出现 DEPENDENT SUBQUERY",
              "改写为 JOIN 后性能大幅提升", "子查询执行次数等于外层结果集行数",
              "DEPENDENT SUBQUERY", "correlated subquery", "子查询", "subquery", "IN (SELECT", "NOT IN"]),
        ]

        for cls_name, label, severity, db_sys, desc, symptoms in issues_data:
            uri = DBO[label]
            issue = QueryIssue(
                uri=str(uri), name=label,
                severity=severity, description=desc,
                typical_symptoms=symptoms, applicable_db=db_sys,
            )
            self._query_issues[label] = issue

            # 写入 RDF 图
            cls_uri = DBO[cls_name]
            self.graph.add((uri, RDF.type, cls_uri))
            self.graph.add((uri, RDFS.label, Literal(label)))
            self.graph.add((uri, DBO.severity, Literal(severity.value)))
            self.graph.add((uri, RDFS.comment, Literal(desc)))
            for symptom in symptoms:
                self.graph.add((uri, DBO.symptom, Literal(symptom)))

        logger.info(f"   📋 注入 {len(issues_data)} 类查询问题")

    # --------------------------------------------------------
    # 知识注入：优化策略
    # --------------------------------------------------------
    def _populate_optimization_strategies(self):
        """注入优化策略知识"""

        strategies_data = [
            ("CreateIndex", "创建索引", DbSystem.BOTH, "high",
             "为查询的过滤列和 JOIN 列创建合适的索引，优先考虑高选择性的列",
             "CREATE INDEX idx_{table}_{col} ON {table}({col});",
             []),

            ("CompositeIndex", "创建复合索引", DbSystem.BOTH, "high",
             "创建覆盖 WHERE、JOIN、ORDER BY 的多列复合索引，遵循高选择性列在前、范围查询列在后的原则",
             "CREATE INDEX idx_{table}_{cols} ON {table}({col1}, {col2});",
             ["了解查询的列使用顺序"]),

            ("CoveringIndex", "创建覆盖索引", DbSystem.BOTH, "high",
             "在索引中包含 SELECT 的所有列，避免回表查询，实现索引覆盖",
             "CREATE INDEX idx_{table}_cover ON {table}({filter_col}, {select_col1}, {select_col2});",
             ["SELECT 列不宜过多"]),

            ("RewriteSubqueryToJoin", "子查询改写为 JOIN", DbSystem.BOTH, "high",
             "将关联子查询改写为 JOIN 或派生表，避免逐行执行子查询",
             "-- 改写前\nSELECT * FROM t1 WHERE col IN (SELECT col FROM t2 WHERE t2.id = t1.id)\n"
             "-- 改写后\nSELECT t1.* FROM t1 JOIN t2 ON t1.col = t2.col AND t1.id = t2.id",
             ["确认改写后语义等价"]),

            ("AddQueryHint", "查询提示", DbSystem.MYSQL, "medium",
             "使用 optimizer hint 引导优化器选择正确的索引或 JOIN 顺序",
             "SELECT /*+ JOIN_ORDER(t1, t2, t3) INDEX(t1 idx_t1_col) */ ...",
             ["仅在确认优化器选择错误时使用", "hint 语法因数据库而异"]),

            ("PartitionTable", "分区表", DbSystem.BOTH, "medium",
             "对大表按时间或业务键进行分区，缩小扫描范围",
             "ALTER TABLE {table} PARTITION BY RANGE (TO_DAYS({date_col})) (\n"
             "  PARTITION p2023 VALUES LESS THAN (TO_DAYS('2024-01-01')),\n"
             "  PARTITION p2024 VALUES LESS THAN (TO_DAYS('2025-01-01'))\n);",
             ["评估分区键的选择", "确认查询条件能利用分区裁剪"]),

            ("UpdateStatistics", "更新统计信息", DbSystem.BOTH, "high",
             "更新表的统计信息，使优化器能做出更准确的代价估算",
             "ANALYZE TABLE {table};  -- MySQL\nANALYZE {table};        -- PostgreSQL",
             []),

            ("RewriteOrToUnion", "OR 改写为 UNION", DbSystem.BOTH, "high",
             "将 OR 条件拆分为 UNION ALL，每个分支独立使用最优索引",
             "SELECT * FROM t WHERE a = 1 OR b = 2\n-- 改写为\nSELECT * FROM t WHERE a = 1\nUNION ALL\nSELECT * FROM t WHERE b = 2 AND a != 1",
             ["确认改写后结果集语义正确", "各分支条件互斥时用 UNION ALL"]),

            ("LimitOptimization", "分页优化", DbSystem.BOTH, "medium",
             "大偏移量分页改为基于索引的延迟关联或游标分页",
             "-- 延迟关联改写\nSELECT t.* FROM {table} t\n"
             "JOIN (SELECT id FROM {table} ORDER BY id LIMIT {offset}, {size}) tmp\n"
             "ON t.id = tmp.id;",
             ["确认排序键有索引"]),

            ("AdjustMySQLConfig", "调整 MySQL 配置", DbSystem.MYSQL, "medium",
             "调整 MySQL 核心参数以提升查询性能",
             "SET GLOBAL innodb_buffer_pool_size = {size};\nSET GLOBAL join_buffer_size = {size};\n"
             "SET GLOBAL sort_buffer_size = {size};",
             ["了解服务器硬件配置", "需要数据库管理员权限"]),
        ]

        for strategy in strategies_data:
            name, label, db_sys, effectiveness, desc, sql_tpl, prereqs = strategy
            s_name = name
            uri = DBO[f"Strategy_{s_name}"]
            strategy_obj = OptimizationStrategy(
                uri=str(uri), name=label,
                description=desc, sql_template=sql_tpl,
                applicable_db=db_sys, effectiveness=effectiveness,
                prerequisites=prereqs,
            )
            self._optimization_strategies[s_name] = strategy_obj

            strategy_cls_name = s_name.replace("Strategy_", "")
            try:
                cls_uri = DBO[strategy_cls_name]
            except (KeyError, AttributeError):
                cls_uri = DBO.OptimizationStrategy
            self.graph.add((uri, RDF.type, cls_uri if cls_uri != DBO.OptimizationStrategy else DBO.OptimizationStrategy))
            self.graph.add((uri, RDFS.label, Literal(label)))
            self.graph.add((uri, DBO.effectiveness, Literal(effectiveness)))
            self.graph.add((uri, RDFS.comment, Literal(desc)))

        logger.info(f"   🔧 注入 {len(strategies_data)} 条优化策略")

    # --------------------------------------------------------
    # 知识注入：故障模式
    # --------------------------------------------------------
    def _populate_fault_patterns(self):
        """注入故障模式知识"""

        faults_data = [
            ("ReplicationLag", "主从复制延迟", Severity.HIGH,
             "主库写入后，从库数据同步延迟过大，导致读写分离场景读到过期数据",
             ["主库大事务", "从库硬件性能不足", "网络带宽瓶颈", "从库并行复制未开启"],
             ["检查 Seconds_Behind_Master", "查看 relay log 消费速度",
              "确认 slave_parallel_workers 配置", "检查是否有长时间未提交的事务"],
             ["SlowQuery", "LockContention"]),

            ("ConnectionExhaustion", "连接数耗尽", Severity.CRITICAL,
             "数据库连接数达到上限，新连接被拒绝，应用服务不可用",
             ["连接池配置过大", "慢查询堆积占满连接", "应用未正确释放连接", "max_connections 设置过低"],
             ["查看 SHOW PROCESSLIST", "检查 max_connections 和当前连接数",
              "分析长时间 Running 的连接", "检查应用连接池配置"],
             ["SlowQuery", "LockContention"]),

            ("Deadlock", "死锁", Severity.CRITICAL,
             "两个或多个事务相互等待对方持有的锁，形成循环等待",
             ["事务以不同顺序访问同一组表", "大事务持锁时间长",
              "间隙锁（Gap Lock）冲突", "外键未加索引"],
             ["查看 SHOW ENGINE INNODB STATUS 的 LATEST DETECTED DEADLOCK 段",
              "分析死锁日志中的事务 SQL", "检查事务加锁顺序", "确认外键列有无索引"],
             ["LockContention"]),

            ("BufferPoolThrashing", "缓冲池抖动", Severity.HIGH,
             "InnoDB Buffer Pool 频繁换页，命中率低，大量磁盘 I/O",
             ["Buffer Pool 小于热数据集", "大量全表扫描污染缓存",
              "临时表操作过多", "排序/聚合操作超出内存"],
             ["查看 Innodb_buffer_pool_read_requests vs reads",
              "计算 Buffer Pool 命中率", "检查是否有大查询做全表扫描"],
             ["FullTableScan", "MissingIndex"]),

            ("DiskIOBottleneck", "磁盘 I/O 瓶颈", Severity.CRITICAL,
             "磁盘 I/O 成为瓶颈，数据库操作大量等待磁盘读写",
             ["磁盘类型为 HDD", "Redo log 与数据文件共用磁盘",
              "大量随机 I/O", "binlog 写入频繁"],
             ["iostat 查看磁盘 util%", "检查 InnoDB IO 相关状态变量",
              "分析慢查询日志中的 I/O 等待", "确认 innodb_io_capacity 配置"],
             ["BufferPoolThrashing", "SlowQuery"]),
        ]

        for fault in faults_data:
            name, label, severity, desc, causes, diag_steps, related = fault
            uri = DBO[f"Fault_{name}"]
            fault_obj = FaultPattern(
                uri=str(uri), name=label,
                severity=severity, description=desc,
                root_causes=causes, diagnosis_steps=diag_steps,
                related_issues=related,
            )
            self._fault_patterns[name] = fault_obj

            cls_uri = DBO[name]
            self.graph.add((uri, RDF.type, cls_uri))
            self.graph.add((uri, RDFS.label, Literal(label)))
            self.graph.add((uri, DBO.severity, Literal(severity.value)))
            self.graph.add((uri, RDFS.comment, Literal(desc)))
            for cause in causes:
                self.graph.add((uri, DBO.symptom, Literal(f"根因: {cause}")))

        logger.info(f"   🚨 注入 {len(faults_data)} 种故障模式")

    # --------------------------------------------------------
    # 推理规则构建
    # --------------------------------------------------------
    def _build_inference_rules(self):
        """构建语义推理规则（基于模式的推理）"""

        # 问题 → 策略 推理规则
        self._inference_rules = [
            # (条件类型, 条件值, 推荐策略)

            # 缺失索引 → 创建索引
            ("MissingIndex", "通用", "CreateIndex"),
            ("MissingIndex", "多列过滤/排序", "CompositeIndex"),
            ("MissingIndex", "回表查询过多", "CoveringIndex"),

            # 全表扫描 → 创建索引或分区
            ("FullTableScan", "存在过滤条件", "CreateIndex"),
            ("FullTableScan", "大表+时间过滤", "PartitionTable"),

            # 关联子查询 → 改写 JOIN
            ("CorrelatedSubquery", "通用", "RewriteSubqueryToJoin"),

            # 隐式转换 → 修改 SQL 或索引
            ("ImplicitConversion", "字段类型不匹配", "RewriteQuery"),

            # 非最优 JOIN → hint
            ("SuboptimalJoinOrder", "通用", "AddQueryHint"),

            # 统计信息过期 → 更新统计
            ("StatisticsOutdated", "通用", "UpdateStatistics"),

            # 笛卡尔积 → 添加 JOIN 条件
            ("CartesianJoin", "通用", "RewriteQuery"),

            # 锁竞争 → 索引优化 + SQL 优化
            ("LockContention", "MySQL", "CreateIndex"),
            ("LockContention", "通用", "RewriteQuery"),

            # 分页 → 延迟关联
            ("FullTableScan", "大偏移量分页", "LimitOptimization"),

            # 复杂 OR → UNION
            ("FullTableScan", "OR条件无法使用索引", "RewriteOrToUnion"),
        ]

        logger.info(f"   🧠 构建 {len(self._inference_rules)} 条推理规则")

    def _build_reasoning_graph(self):
        """构建 NetworkX 推理图，用于快速查询"""
        G = self.reasoning_graph

        # 添加节点：各类问题
        for name, issue in self._query_issues.items():
            G.add_node(f"Issue:{name}", type="Issue", label=issue.name,
                       severity=issue.severity.value, desc=issue.description)

        # 添加节点：各类优化策略
        for name, strategy in self._optimization_strategies.items():
            G.add_node(f"Strategy:{name}", type="Strategy", label=strategy.name,
                       effectiveness=strategy.effectiveness, desc=strategy.description,
                       sql_template=strategy.sql_template)

        # 添加节点：各类故障模式
        for name, fault in self._fault_patterns.items():
            G.add_node(f"Fault:{name}", type="Fault", label=fault.name,
                       severity=fault.severity.value, desc=fault.description,
                       causes="; ".join(fault.root_causes))

        # 添加推理边
        for issue_type, condition, strategy_name in self._inference_rules:
            G.add_edge(f"Issue:{issue_type}", f"Strategy:{strategy_name}",
                       relation="recommends", condition=condition)

        # 添加故障关联边
        for name, fault in self._fault_patterns.items():
            for related in fault.related_issues:
                if related in self._query_issues:
                    G.add_edge(f"Fault:{name}", f"Issue:{related}",
                               relation="causedBy")

    # --------------------------------------------------------
    # 查询接口
    # --------------------------------------------------------
    def get_strategies_for_issue(self, issue_name: str) -> List[OptimizationStrategy]:
        """根据问题类型获取推荐策略"""
        strategies = []
        for issue_type, _, strategy_name in self._inference_rules:
            if issue_type == issue_name:
                if strategy_name in self._optimization_strategies:
                    strategies.append(self._optimization_strategies[strategy_name])
        return strategies

    def get_fault_patterns_by_symptom(self, symptom_keywords: List[str]) -> List[FaultPattern]:
        """根据症状关键词匹配故障模式"""
        matches = []
        for name, fault in self._fault_patterns.items():
            all_text = fault.description + " " + " ".join(fault.root_causes) + " " + " ".join(fault.diagnosis_steps)
            score = sum(1 for kw in symptom_keywords if kw.lower() in all_text.lower())
            if score > 0:
                matches.append((score, fault))
        matches.sort(key=lambda x: x[0], reverse=True)
        return [f for _, f in matches]

    def get_issue_by_name(self, name: str) -> Optional[QueryIssue]:
        """按名称获取问题定义"""
        return self._query_issues.get(name)

    def get_all_issues(self) -> Dict[str, QueryIssue]:
        """获取所有查询问题"""
        return self._query_issues

    def get_all_strategies(self) -> Dict[str, OptimizationStrategy]:
        """获取所有优化策略"""
        return self._optimization_strategies

    def get_all_faults(self) -> Dict[str, FaultPattern]:
        """获取所有故障模式"""
        return self._fault_patterns

    def reason_about_query(self, symptoms: List[str], db_system: DbSystem = DbSystem.BOTH) -> Dict[str, Any]:
        """
        对查询问题进行语义推理

        输入症状列表，通过本体推理输出：
        - 匹配的问题类型
        - 推荐的优化策略
        - 可能的故障模式
        """
        matched_issues = []
        for name, issue in self._query_issues.items():
            if db_system != DbSystem.BOTH and issue.applicable_db != DbSystem.BOTH and issue.applicable_db != db_system:
                continue
            all_text = " ".join(issue.typical_symptoms + [issue.description])
            score = sum(1 for s in symptoms if s.lower() in all_text.lower())
            if score > 0:
                matched_issues.append((score, issue))

        matched_issues.sort(key=lambda x: x[0], reverse=True)

        # 推理优化策略
        recommendations = []
        seen = set()
        for _, issue in matched_issues[:5]:
            class_name = self._get_issue_class_name(issue)
            if class_name:
                # 用类名匹配推理规则
                for issue_type, condition, strategy_name in self._inference_rules:
                    if issue_type == class_name:
                        if strategy_name not in seen:
                            strategy = self._optimization_strategies.get(strategy_name)
                            if strategy:
                                recommendations.append(strategy)
                                seen.add(strategy_name)

        return {
            "matched_issues": [(issue.name, issue.severity.value, issue.description) for _, issue in matched_issues[:5]],
            "recommended_strategies": [(s.name, s.effectiveness, s.description, s.sql_template) for s in recommendations[:5]],
            "reasoning_path": [f"Issue:{issue.name} --recommends--> Strategy:{s.name}"
                               for _, issue in matched_issues[:3]
                               for s in self.get_strategies_for_issue(self._get_issue_class_name(issue))],
        }

    def _get_issue_class_name(self, issue: QueryIssue) -> str:
        """从QueryIssue实例获取分类类名"""
        # 根据 issue 的 name 反查
        for cls_name, i in self._query_issues.items():
            if i.name == issue.name:
                return cls_name
        issue_name_map = {
            "缺失索引": "MissingIndex",
            "全表扫描": "FullTableScan",
            "锁竞争": "LockContention",
            "笛卡尔积连接": "CartesianJoin",
            "隐式类型转换": "ImplicitConversion",
            "非最优连接顺序": "SuboptimalJoinOrder",
            "统计信息过期": "StatisticsOutdated",
            "关联子查询": "CorrelatedSubquery",
        }
        return issue_name_map.get(issue.name, issue.name)

    def _get_issue_class_name_by_label(self, label: str) -> str:
        """根据中文标签获取问题分类类名（供外部调用）"""
        issue_name_map = {
            "缺失索引": "MissingIndex",
            "全表扫描": "FullTableScan",
            "锁竞争": "LockContention",
            "笛卡尔积连接": "CartesianJoin",
            "隐式类型转换": "ImplicitConversion",
            "非最优连接顺序": "SuboptimalJoinOrder",
            "统计信息过期": "StatisticsOutdated",
            "关联子查询": "CorrelatedSubquery",
        }
        # 先尝试直接匹配
        if label in issue_name_map:
            return issue_name_map[label]
        # 尝试通过 issue.name 匹配
        for cls_name, issue in self._query_issues.items():
            if issue.name == label:
                return cls_name
        # 尝试模糊匹配
        for cls_name, issue in self._query_issues.items():
            if label in issue.name or issue.name in label:
                return cls_name
        return label

    def serialize(self, filepath: Optional[str] = None) -> str:
        """将本体序列化为 Turtle 格式"""
        if filepath is None:
            filepath = ONTOLOGY_CONFIG["owl_file"]
        self.graph.serialize(destination=filepath, format="turtle")
        logger.info(f"💾 本体已序列化至: {filepath}")
        return filepath

    def get_stats(self) -> Dict[str, Any]:
        """获取本体统计信息"""
        return {
            "total_triples": len(self.graph),
            "query_issue_types": {name: issue.description for name, issue in self._query_issues.items()},
            "optimization_strategies": {name: s.description for name, s in self._optimization_strategies.items()},
            "fault_patterns": {name: f.description for name, f in self._fault_patterns.items()},
            "inference_rules_count": len(self._inference_rules),
            "reasoning_graph_nodes": self.reasoning_graph.number_of_nodes(),
            "reasoning_graph_edges": self.reasoning_graph.number_of_edges(),
        }


# ============================================================
# 全局单例
# ============================================================
_ontology_instance: Optional[DBOpsOntology] = None


def get_ontology() -> DBOpsOntology:
    """获取本体引擎单例"""
    global _ontology_instance
    if _ontology_instance is None:
        _ontology_instance = DBOpsOntology().build()
    return _ontology_instance
