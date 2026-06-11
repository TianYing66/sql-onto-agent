"""
SQL-Onto-Agent 全局配置
基于本体与国产大模型的智能 SQL 优化与诊断助手
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()

# 项目根目录
PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data"
KNOWLEDGE_DIR = DATA_DIR / "knowledge"
SAMPLE_DIR = DATA_DIR / "samples"
PROMPT_DIR = DATA_DIR / "prompts"

# ============================================================
# LLM 配置（默认使用 DeepSeek，兼容 OpenAI 接口）
# ============================================================
LLM_CONFIG = {
    "api_key": os.getenv("DEEPSEEK_API_KEY", os.getenv("OPENAI_API_KEY", "")),
    "base_url": os.getenv("DEEPSEEK_BASE_URL", os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com")),
    "model": os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
    "temperature": 0.1,   # 低温度保证 SQL 建议的确定性
    "max_tokens": 4096,
    "timeout": 60,
}

# ============================================================
# Ontology 配置
# ============================================================
ONTOLOGY_CONFIG = {
    "namespace": "http://sql-onto-agent.org/db-ops#",
    "owl_file": str(PROJECT_ROOT / "ontology" / "db_ops_ontology.ttl"),
    "format": "turtle",  # RDF 序列化格式
}

# ============================================================
# RAG 配置
# ============================================================
RAG_CONFIG = {
    "vector_store_path": str(PROJECT_ROOT / "data" / "chroma_db"),
    "embedding_model": "text-embedding-3-small",  # 默认用 OpenAI embedding
    "chunk_size": 512,
    "chunk_overlap": 64,
    "top_k": 5,  # 检索返回条数
    "similarity_threshold": 0.7,
}

# ============================================================
# Agent 配置
# ============================================================
AGENT_CONFIG = {
    "max_tool_calls": 10,
    "max_history_turns": 20,
    "verbose": True,
}

# ============================================================
# 数据库 Demo 配置（可连接真实数据库演示）
# ============================================================
DEMO_DB_CONFIG = {
    "mysql": {
        "host": os.getenv("DEMO_MYSQL_HOST", "localhost"),
        "port": int(os.getenv("DEMO_MYSQL_PORT", "3306")),
        "user": os.getenv("DEMO_MYSQL_USER", "root"),
        "password": os.getenv("DEMO_MYSQL_PASSWORD", ""),
        "database": os.getenv("DEMO_MYSQL_DATABASE", "demo"),
    },
    "postgresql": {
        "host": os.getenv("DEMO_PG_HOST", "localhost"),
        "port": int(os.getenv("DEMO_PG_PORT", "5432")),
        "user": os.getenv("DEMO_PG_USER", "postgres"),
        "password": os.getenv("DEMO_PG_PASSWORD", ""),
        "database": os.getenv("DEMO_PG_DATABASE", "demo"),
    },
}
