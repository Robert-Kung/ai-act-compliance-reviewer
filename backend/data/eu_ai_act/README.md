# EU AI Act Source Data

## Source
- **Regulation (EU) 2024/1689** — The EU Artificial Intelligence Act
- Official Journal URL: https://eur-lex.europa.eu/eli/reg/2024/1689/oj/eng
- CELEX: 32024R1689

## Download Instructions

EUR-Lex uses JavaScript WAF protection, so automated download requires a browser.

### Option 1: Manual Download
1. Open https://eur-lex.europa.eu/eli/reg/2024/1689/oj/eng in a browser
2. Save the HTML page as `eu_ai_act_2024_1689.html` in this directory
3. Alternatively, download the PDF version and save as `eu_ai_act_2024_1689.pdf`

### Option 2: Use the download script (requires browser automation)
```bash
cd backend/scripts
python download_eu_ai_act.py
```

## File Structure (after download)
```
eu_ai_act_2024_1689.html   # Full HTML text from EUR-Lex
```

## Processing Pipeline
The ingestion pipeline (`backend/app/rag/ingestion.py`) will:
1. Parse the HTML/PDF into structured sections
2. Apply hierarchical chunking (Chapter → Article → Paragraph → Point)
3. Extract entities and cross-references for the knowledge graph
4. Generate embeddings and store in Qdrant

**Note:** Do NOT run ingestion until the chunking strategy has been validated against the actual document structure.
