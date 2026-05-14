"""EU AI Act ingestion pipeline — hierarchical chunking + entity extraction.

NOTE: Do NOT run until the chunking strategy has been validated against
the actual downloaded document structure. See backend/data/eu_ai_act/README.md.
"""

# Placeholder — implementation deferred until EU AI Act document is available
# and chunking strategy is confirmed.
#
# Pipeline steps:
# 1. Parse HTML/PDF → structured text
# 2. Hierarchical chunking: Chapter → Article → Paragraph → Point
# 3. Entity & relation extraction (LLM-based)
# 4. Vector embedding generation
# 5. Qdrant bulk insert
# 6. Neo4j node/edge creation
