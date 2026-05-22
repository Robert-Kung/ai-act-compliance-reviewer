QDRANT_UPSERT_BATCH_SIZE = 100

_ANNEX_III_DOMAINS: frozenset[str] = frozenset({
    "biometrics", "critical_infrastructure", "education", "employment",
    "essential_services", "law_enforcement", "migration_border", "justice_democracy",
})

# Concurrency limits — LLM API and retrieval DB are separate resource pools
MAX_CONCURRENT_LLM_CALLS = 5
MAX_CONCURRENT_RETRIEVAL_CALLS = 5

# Auditor chunk limits
MAX_CHUNK_CHARS = 400
MAX_LEGAL_CHARS = 6_000

# Synthesizer report limits
MAX_GAPS_IN_REPORT = 20
MAX_SUGGESTION_CHARS = 80
