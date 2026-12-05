WATCHLIST = {
    "llm_agent_framework": ["langchain", "langchain-core", "langgraph", "llama-index", "crewai", "pydantic-ai",
                            "autogen-agentchat", "smolagents", "dspy", "haystack-ai", "agno", "mcp", "fastmcp"],
    "model_sdk": ["mistralai", "openai", "anthropic", "google-genai", "litellm", "transformers", "vllm"],
    "observability_eval": ["langfuse", "ragas", "deepeval", "arize-phoenix", "opentelemetry-sdk", "logfire"],
    "dataframe_engine": ["polars", "duckdb", "pyarrow", "pandas", "ibis-framework", "dlt", "sqlmesh", "daft",
                         "datafusion", "pyiceberg", "deltalake"],
    "vector_retrieval": ["chromadb", "qdrant-client", "lancedb", "pymilvus", "weaviate-client", "pgvector",
                         "pinecone"],
    "clickhouse": ["clickhouse-connect", "clickhouse-driver", "chdb", "clickhouse-sqlalchemy"],
    "dev_tooling": ["uv", "ruff", "pyright", "marimo"],
}

# Competitive set used for the "where are we losing to competitors" analysis.
CLICKHOUSE_PACKAGES = ["clickhouse-connect", "clickhouse-driver", "chdb"]
COMPETITOR_PACKAGES = ["duckdb", "polars", "snowflake-connector-python", "google-cloud-bigquery",
                       "databricks-sql-connector", "psycopg", "psycopg2-binary", "pymongo", "elasticsearch"]


def watchlist_rows():
    return [(pkg, cat) for cat, pkgs in WATCHLIST.items() for pkg in pkgs]


def all_watch_packages():
    pkgs = [p for _, p in ((c, p) for c, ps in WATCHLIST.items() for p in ps)]
    return sorted(set(pkgs) | set(CLICKHOUSE_PACKAGES) | set(COMPETITOR_PACKAGES))
