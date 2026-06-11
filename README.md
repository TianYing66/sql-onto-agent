# 🧠 SQL-Onto-Agent

## 基于本体与国产大模型的智能 SQL 优化与诊断助手

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![License MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![RDF/OWL](https://img.shields.io/badge/ontology-RDF%2FOWL-orange)](https://www.w3.org/TR/owl2-overview/)
[![DeepSeek](https://img.shields.io/badge/LLM-DeepSeek-purple)](https://www.deepseek.com/)

**SQL-Onto-Agent** 是一个融合**本体论（Ontology）**、**RAG 检索增强**和**国产开源大模型**的智能数据库运维诊断系统。它能够自动解析 SQL 语句、分析执行计划、利用领域本体进行语义推理，精准定位性能瓶颈并给出可执行的优化方案。

> 🎯 本项目对应**辽宁移动专家人才进项目**第 16 项：
> *"基于本体与国产开源大模型的运营商数据运维智能体关键技术研究"*

---

## 📸 效果预览

启动 Web 服务后，在浏览器中打开 `http://localhost:8000`：

```
🚀 启动 SQL-Onto-Agent Web 服务...
📍 地址: http://localhost:8000
📖 API 文档: http://localhost:8000/api/docs
```

Web 界面支持：
- 输入 SQL + EXPLAIN 输出，一键生成诊断报告
- 6 个预设示例 SQL，涵盖常见性能问题模式
- 本体推理路径可视化
- 切换 MySQL/PostgreSQL
- 可选启用 LLM 深度分析

---

## 🏗️ 系统架构

```
┌──────────────────────────────────────────────────────────┐
│                    Web UI (HTML/CSS/JS)                   │
│                     FastAPI REST API                      │
├──────────────────────────────────────────────────────────┤
│              SQL Diagnosis Agent (核心引擎)               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────┐  │
│  │  SQL Parser  │  │  EXPLAIN    │  │  Ontology       │  │
│  │  (sqlglot)   │  │  Analyzer   │  │  Reasoner       │  │
│  └──────┬───────┘  └──────┬──────┘  └────────┬────────┘  │
│         │                 │                  │           │
│         └─────────────────┼──────────────────┘           │
│                           │                              │
│              ┌────────────┴────────────┐                 │
│              │   Hybrid Retriever      │                 │
│              │  (本体推理 + 向量检索)    │                 │
│              └────────────┬────────────┘                 │
│                           │                              │
│    ┌──────────────────────┼──────────────────────┐      │
│    │                      │                      │      │
│  ┌─┴──────────┐  ┌───────┴──────┐  ┌───────────┴───┐  │
│  │  Ontology   │  │  ChromaDB    │  │  LLM (DeepSeek│  │
│  │  (RDF/OWL)  │  │  (Vector DB) │  │  / Qwen / ...)│  │
│  └─────────────┘  └──────────────┘  └───────────────┘  │
└──────────────────────────────────────────────────────────┘
```

---

## 🧠 领域本体设计

本项目核心创新点：**定义了数据库运维领域本体（DB-Ops Ontology）**，使用 RDF/OWL 进行语义建模。

### 本体核心概念

| 层级 | 概念 | 示例 |
|------|------|------|
| **数据库对象** | Table, Index, Column, View | `orders` 表, `idx_user_id` 索引 |
| **查询问题** (8 类) | MissingIndex, FullTableScan, LockContention, CartesianJoin, ImplicitConversion, SuboptimalJoinOrder, StatisticsOutdated, CorrelatedSubquery | 全表扫描导致查询超时 |
| **优化策略** (10 种) | CreateIndex, RewriteQuery, PartitionTable, UpdateStatistics, AddQueryHint, DenormalizeTable, ... | 创建复合索引消除文件排序 |
| **故障模式** (5 种) | ReplicationLag, ConnectionExhaustion, Deadlock, BufferPoolThrashing, DiskIOBottleneck | 主从复制延迟导致读到过期数据 |
| **数据库系统** | MySQL, PostgreSQL | 针对不同数据库的优化策略差异 |

### 语义关系

```
Query --hasIssue--> QueryIssue
QueryIssue --recommends--> OptimizationStrategy
FaultPattern --causedBy--> QueryIssue
FaultPattern --affects--> DatabaseObject
OptimizationStrategy --appliesTo--> DatabaseSystem
```

### 推理规则示例

```text
缺失索引 + 多列过滤排序  →  创建复合索引
关联子查询                →  改写为 JOIN 或派生表
OR 条件无法使用索引       →  改写为 UNION ALL
隐式类型转换              →  确保比较两侧类型一致
非最优 JOIN 顺序          →  使用 optimizer hint 干预
统计信息过期              →  执行 ANALYZE TABLE
```

共内置 **15+ 条推理规则**，支持基于症状的自动策略推荐。

---

## 🔍 功能特性

### 1. SQL 智能解析（sqlglot 多方言支持）
- 自动提取表名、列名、JOIN 结构、子查询
- 检测 **8 类常见性能陷阱**（SELECT *、笛卡尔积、OR 索引失效、大偏移量分页、隐式类型转换等）
- 计算 SQL 复杂度评分

### 2. EXPLAIN 执行计划分析
- 识别全表扫描（type=ALL）、索引全扫描（type=index）
- 检测 Using filesort、Using temporary、关联子查询
- 输出分级的警告信息和整体评估

### 3. 本体语义推理
- 基于 **RDF/OWL 领域本体** 进行语义匹配
- 15+ 条推理规则，自动从症状推导优化策略
- NetworkX 推理图支持路径可视化

### 4. 故障模式智能匹配
- 5 种常见数据库故障模式（死锁、复制延迟、连接耗尽等）
- 每种故障包含根因分析 + 排查步骤

### 5. LLM 增强分析（可选）
- 支持 **DeepSeek** 等国产大模型（OpenAI SDK 兼容）
- 融合本体推理结果作为 RAG 上下文增强
- 支持 Function Calling 工具调用

### 6. Web UI
- 左右分栏式界面，输入即诊断
- 内置 6 个典型示例 SQL
- 结构化诊断报告（Markdown 渲染）

---

## 🚀 快速开始

### 环境要求

- Python 3.10+
- （可选）DeepSeek API Key（用于 LLM 增强模式）

### 安装

```bash
# 1. 克隆项目
git clone https://github.com/TianYing66/sql-onto-agent.git
cd sql-onto-agent

# 2. 安装依赖
pip install -r requirements.txt

# 3. （可选）配置 LLM
cp .env.example .env
# 编辑 .env，填入你的 DeepSeek API Key
```

### 使用方式

```bash
# 方式 1：命令行演示（无需 LLM，立即可用）
python run.py demo

# 方式 2：查看本体知识库统计
python run.py ontology-stats

# 方式 3：命令行诊断单条 SQL
python run.py diagnose --sql "SELECT * FROM orders WHERE create_time > '2024-01-01' ORDER BY amount DESC LIMIT 100 OFFSET 50000"

# 方式 4：带 EXPLAIN 输出诊断
python run.py diagnose --sql "SELECT ..." --explain "1 | SIMPLE | orders | ALL | NULL | 500000 | Using filesort"

# 方式 5：启用 LLM 增强
python run.py diagnose --sql "SELECT ..." --llm

# 方式 6：启动 Web 服务
python run.py web

# 方式 7：从文件读取 SQL
python run.py diagnose --file data/samples/sample_queries.sql --output report.json
```

### Web 界面

```bash
python run.py web
```

浏览器打开 `http://localhost:8000`，即可使用完整的可视化诊断工具。

API 文档：`http://localhost:8000/api/docs`

---

## 📡 API 接口

### `POST /api/diagnose` — 完整 SQL 诊断

```json
{
  "sql": "SELECT * FROM orders WHERE status = 'pending' ORDER BY create_time DESC LIMIT 100",
  "explain_output": "1 | SIMPLE | orders | ALL | NULL | 500000 | Using where; Using filesort",
  "user_query": "这条查询很慢，请帮我诊断",
  "db_system": "MySQL",
  "use_llm": false
}
```

返回完整的诊断报告，包含：
- 解析的 SQL 结构信息
- 发现的问题列表（带严重程度）
- 本体推理结果（匹配的问题类型 + 推荐策略）
- 匹配的故障模式
- EXPLAIN 执行计划分析

### `POST /api/quick-diagnose` — 快速诊断

```json
{
  "sql": "SELECT * FROM big_table ORDER BY id LIMIT 20 OFFSET 50000"
}
```

### `GET /api/ontology/stats` — 本体统计

返回本体知识库的三元组数量、问题类型、优化策略、故障模式等信息。

---

## 📁 项目结构

```
sql-onto-agent/
├── ontology/                    # 🧠 本体论模块（核心创新）
│   ├── db_ops_ontology.py      #    领域本体定义、RDF/OWL 建模、推理引擎
│   └── __init__.py
├── rag/                         # 📚 RAG 检索增强生成
│   ├── embeddings.py            #    ChromaDB 向量存储、文本嵌入
│   ├── retriever.py             #    混合检索器（本体+向量）
│   └── __init__.py
├── agent/                       # 🤖 智能体核心
│   ├── sql_agent.py             #    主诊断引擎、LLM 编排
│   ├── tools.py                 #    SQL 解析、EXPLAIN 分析、本体诊断、故障匹配
│   ├── prompts.py               #    融合本体知识的提示词模板
│   └── __init__.py
├── api/                         # 🌐 Web 服务
│   ├── main.py                  #    FastAPI 应用
│   ├── routes.py                #    API 路由
│   ├── schemas.py               #    Pydantic 数据模型
│   └── __init__.py
├── web/                         # 🎨 前端界面
│   ├── index.html               #    单页应用
│   ├── style.css                #    Dark theme 样式
│   └── app.js                   #    前端交互逻辑
├── data/                        # 📦 数据资源
│   ├── knowledge/               #    知识库 JSON 文件
│   │   ├── sql_best_practices.json    # SQL 最佳实践 (12 篇)
│   │   ├── common_faults.json         # 常见故障模式 (6 种)
│   │   └── optimization_rules.json    # 优化规则 (10 条)
│   ├── samples/                 #    示例 SQL
│   │   └── sample_queries.sql         # 10 条演示 SQL
│   └── prompts/                 #    提示词模板
│       └── diagnosis_prompts.yaml
├── tests/                       # 🧪 测试
│   └── test_agent.py            #    完整的单元测试 (30+ 用例)
├── run.py                       # 🚀 项目入口
├── config.py                    # ⚙️ 全局配置
├── requirements.txt             # 📋 依赖清单
├── .env.example                 # 🔑 API Key 模板
└── README.md                    # 📖 本文档
```

---

## 🧪 运行测试

```bash
# 运行全部测试
python -m pytest tests/ -v

# 运行特定测试
python -m pytest tests/test_agent.py::TestOntology -v
python -m pytest tests/test_agent.py::TestSQLParser -v
python -m pytest tests/test_agent.py::TestSQLDiagnosisAgent -v
```

测试覆盖：
- ✅ 本体构建与推理 (9 个用例)
- ✅ SQL 解析与问题检测 (8 个用例)
- ✅ EXPLAIN 分析 (4 个用例)
- ✅ 本体诊断工具 (3 个用例)
- ✅ 完整 Agent 诊断流程 (8 个用例)

---

## 🔬 技术亮点

### 1. 本体论工程化
不同于常见的"知识库 + LLM"方案，本项目构建了完整的 **RDF/OWL 领域本体**，使用 NetworkX 实现推理图，支持：
- 语义推理路径可追溯
- 规则可扩展（只需添加推理规则三元组）
- 本体可序列化为标准 Turtle 格式

### 2. 混合检索架构
- **本体语义推理**：精确匹配（基于规则）
- **向量相似度检索**：模糊匹配（基于 ChromaDB + SentenceTransformer）
- 两者互补：本体确保精准性，向量确保覆盖度

### 3. 国产大模型兼容
- 默认使用 DeepSeek API（OpenAI SDK 兼容）
- 可在 `config.py` 中一键切换到通义千问、ChatGLM 等
- 即使无 LLM，工具链模式仍可完整运行

### 4. 可扩展的工具链
- Agent 工具集统一采用 Function Calling 规范
- 新增工具只需在 `tools.py` 添加函数 + 在 `TOOLS_METADATA` 注册

---

## 📊 与项目申报的对应关系

| 项目申报关键词 | 本项目的实现 |
|---------------|-------------|
| **多源异构数据汇聚与治理** | 本体融合数据库、执行计划、故障手册等多源知识 |
| **本体技术构建语义化数据底座** | `ontology/db_ops_ontology.py` — RDF/OWL 领域本体 |
| **运维数据资产统一管控** | ChromaDB 向量存储 + 本体知识索引 |
| **融合本体知识的动态提示词** | `agent/prompts.py` + `data/prompts/` |
| **国产大模型 SQL 优化** | DeepSeek API 集成，Function Calling 工具调用 |
| **故障根因分析** | 本体推理引擎 + 故障模式匹配 |
| **数据隐私与模型安全** | 架构设计中预留了安全中间件扩展点 |
| **多运维智能体协同** | Agent 架构支持多工具协同调用 |

---

## 🗺️ 后续规划

- [ ] 接入真实的 MySQL/PostgreSQL 数据库连接
- [ ] 多智能体协同诊断（DBA Agent + 计费 Agent + 网络 Agent）
- [ ] SQL 向量化 + 历史慢查询知识库自学习
- [ ] 数据隐私防护中间件（SQL 敏感字段自动脱敏）
- [ ] Grafana/Prometheus 监控集成告警
- [ ] 支持更多国产大模型（通义千问、ChatGLM、文心一言）

---

## 📄 License

MIT License © 2024

---

## 🤝 致谢

本项目是为**辽宁移动"专家人才进项目"**第 16 项课题准备的技术展示项目。

技术栈致谢：
- [RDFLib](https://github.com/RDFLib/rdflib) — Python RDF 库
- [sqlglot](https://github.com/tobymao/sqlglot) — 多方言 SQL 解析器
- [ChromaDB](https://www.trychroma.com/) — 向量数据库
- [SentenceTransformers](https://www.sbert.net/) — 文本嵌入
- [FastAPI](https://fastapi.tiangolo.com/) — Web 框架
- [DeepSeek](https://www.deepseek.com/) — 国产大模型
