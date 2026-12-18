-- PostgreSQL + pgvector initialization script for VERITAS
CREATE EXTENSION IF NOT EXISTS vector;

-- Note: Application tables are automatically created via SQLAlchemy metadata on startup.
-- This script ensures pgvector is enabled before SQLAlchemy connects and can also be
-- extended with custom IVFFlat/HNSW indexes once source rows accumulate:
-- CREATE INDEX IF NOT EXISTS idx_sources_embedding ON sources USING hnsw (embedding vector_cosine_ops);
-- CREATE INDEX IF NOT EXISTS idx_evidence_embedding ON evidence_items USING hnsw (embedding vector_cosine_ops);
