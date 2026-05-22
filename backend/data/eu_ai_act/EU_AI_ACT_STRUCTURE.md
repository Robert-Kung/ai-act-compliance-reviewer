# EU AI Act — Legal Structure Reference

> Source: Regulation (EU) 2024/1689 (AI Act)
> File: `backend/data/eu_ai_act/eu_ai_act_oj.xhtml`
> Origin: EUR-Lex Official Journal XHTML — `OJ:L_202401689`
> Stats: 13 Chapters, 113 Articles, 509 Paragraphs, 180 Recitals, 13 Annexes (~90,000 words)

---

## Document Hierarchy

```
Regulation (EU) 2024/1689
├── Preamble
│   └── Recitals 1–180                (立法考量 / 解釋型)
│
├── CHAPTER I — General Provisions
│   ├── Art. 1   Subject matter                             (2p)
│   ├── Art. 2   Scope                                     (12p)
│   ├── Art. 3   Definitions                               (79 definitions, table-based)
│   └── Art. 4   AI literacy                               (single paragraph)
│
├── CHAPTER II — Prohibited AI Practices
│   └── Art. 5   Prohibited AI practices                   (8p)
│
├── CHAPTER III — High-Risk AI Systems
│   ├── Section 1: Classification
│   │   ├── Art. 6   Classification rules                  (8p)
│   │   └── Art. 7   Amendments to Annex III               (3p)
│   ├── Section 2: Requirements
│   │   ├── Art. 8   Compliance with requirements          (2p)
│   │   ├── Art. 9   Risk management system                (10p) ★
│   │   ├── Art. 10  Data and data governance              (6p) ★
│   │   ├── Art. 11  Technical documentation               (3p)
│   │   ├── Art. 12  Record-keeping                        (3p)
│   │   ├── Art. 13  Transparency & info to deployers      (3p)
│   │   ├── Art. 14  Human oversight                       (5p) ★
│   │   └── Art. 15  Accuracy, robustness, cybersecurity   (5p) ★
│   ├── Section 3: Obligations of providers and others
│   │   ├── Art. 16  Provider obligations                  (12 items, list-based)
│   │   ├── Art. 17  Quality management system             (4p)
│   │   ├── Art. 18  Documentation keeping                 (3p)
│   │   ├── Art. 19  Automatically generated logs          (2p)
│   │   ├── Art. 20  Corrective actions                    (2p)
│   │   ├── Art. 21  Cooperation with authorities          (3p)
│   │   ├── Art. 22  Authorised representatives            (4p)
│   │   ├── Art. 23  Importer obligations                  (7p)
│   │   ├── Art. 24  Distributor obligations               (6p)
│   │   ├── Art. 25  Responsibilities in AI value chain    (5p)
│   │   ├── Art. 26  Deployer obligations                  (12p) ★
│   │   └── Art. 27  Fundamental rights impact assessment  (5p) ★
│   ├── Section 4: Notified bodies
│   │   ├── Art. 28–38 (Notification, requirements, operations)
│   │   └── Art. 39  Conformity bodies of third countries  (short)
│   └── Section 5: Standards, conformity, registration
│       ├── Art. 40–42 (Standards, specifications, presumption)
│       ├── Art. 43  Conformity assessment                 (6p)
│       ├── Art. 44–46 (Certificates, derogations)
│       ├── Art. 47  EU declaration of conformity          (5p)
│       ├── Art. 48  CE marking                            (5p)
│       └── Art. 49  Registration                          (5p)
│
├── CHAPTER IV — Transparency Obligations
│   └── Art. 50  Transparency obligations                  (7p) ★
│
├── CHAPTER V — General-Purpose AI Models (GPAI)
│   ├── Art. 51  Classification (systemic risk)            (3p)
│   ├── Art. 52  Procedure                                 (6p)
│   ├── Art. 53  GPAI provider obligations                 (7p) ★
│   ├── Art. 54  Authorised representatives (GPAI)         (6p)
│   ├── Art. 55  Systemic risk obligations                 (3p) ★
│   └── Art. 56  Codes of practice                         (9p)
│
├── CHAPTER VI — Innovation
│   ├── Art. 57  AI regulatory sandboxes                   (17p)
│   ├── Art. 58  Sandbox arrangements                      (4p)
│   ├── Art. 59  Personal data in sandboxes                (3p)
│   ├── Art. 60  Real-world testing                        (9p)
│   ├── Art. 61  Informed consent                          (2p)
│   ├── Art. 62  Measures for SMEs/start-ups               (3p)
│   └── Art. 63  Derogations for specific operators        (2p)
│
├── CHAPTER VII — Governance
│   ├── Art. 64  AI Office                                 (2p)
│   ├── Art. 65  European AI Board                         (8p)
│   ├── Art. 66  Tasks of the Board                        (22 items, list-based)
│   ├── Art. 67  Advisory forum                            (10p)
│   ├── Art. 68  Scientific panel                          (5p)
│   ├── Art. 69  Access to experts by Member States        (3p)
│   └── Art. 70  National competent authorities            (9p)
│
├── CHAPTER VIII — EU Database
│   └── Art. 71  EU database for high-risk AI              (6p)
│
├── CHAPTER IX — Post-Market Monitoring & Surveillance
│   ├── Art. 72  Post-market monitoring                    (4p)
│   ├── Art. 73  Serious incident reporting                (11p)
│   ├── Art. 74  Market surveillance                       (14p)
│   ├── Art. 75–78 (Mutual assistance, testing, fundamental rights, confidentiality)
│   ├── Art. 79  National procedure for risky AI           (9p)
│   ├── Art. 80  Non-high-risk reclassification            (8p)
│   ├── Art. 81–84 (Safeguard, compliant-but-risky, non-compliance, testing)
│   ├── Art. 85  Right to complain                         (short)
│   ├── Art. 86  Right to explanation                      (3p)
│   ├── Art. 87  Reporting infringements                   (short)
│   ├── Art. 88–93 (GPAI enforcement, monitoring, evaluations)
│   └── Art. 94  Procedural rights (GPAI operators)        (short)
│
├── CHAPTER X — Codes of Conduct & Guidelines
│   ├── Art. 95  Voluntary codes of conduct                (4p)
│   └── Art. 96  Commission guidelines                     (2p)
│
├── CHAPTER XI — Delegation & Committee
│   ├── Art. 97  Exercise of delegation                    (6p)
│   └── Art. 98  Committee procedure                       (2p)
│
├── CHAPTER XII — Penalties
│   ├── Art. 99  Penalties                                 (11p) ★
│   ├── Art. 100 Fines on EU institutions                  (7p)
│   └── Art. 101 Fines for GPAI providers                  (6p)
│
├── CHAPTER XIII — Final Provisions
│   ├── Art. 102–110 (Amendments to other regulations)
│   ├── Art. 111 Transitional provisions                   (3p)
│   ├── Art. 112 Evaluation and review                     (13p)
│   └── Art. 113 Entry into force                          (list-based)
│
└── ANNEXES
    ├── Annex I    — Union harmonisation legislation list
    ├── Annex II   — Criminal offences (Art.5 ref)
    ├── Annex III  — High-risk AI categories ★
    ├── Annex IV   — Technical documentation template ★
    ├── Annex V    — EU declaration of conformity
    ├── Annex VI   — Conformity (internal control)
    ├── Annex VII  — QMS assessment procedure
    ├── Annex VIII — Registration info (high-risk)
    ├── Annex IX   — Real-world testing registration
    ├── Annex X    — Large-scale IT systems
    ├── Annex XI   — GPAI technical documentation ★
    ├── Annex XII  — GPAI transparency info ★
    └── Annex XIII — GPAI systemic risk criteria
```

> ★ = High-priority for compliance analysis (most cited in audits)

---

## XHTML Element Structure

| Element | ID Pattern | Count | Content Type |
|---------|-----------|-------|-------------|
| Chapter | `cpt_I` … `cpt_XIII` | 13 | Container with title |
| Section | `cpt_III.sct_1` … | ~6 | Sub-container in Ch.III |
| Article | `art_1` … `art_113` | 113 | Legal provisions |
| Paragraph | `NNN.NNN` (e.g. `050.001`) | 509 | Numbered paragraphs |
| Recital | `rct_1` … `rct_180` | 180 | Legislative rationale |
| Annex | `anx_I` … `anx_XIII` | 13 | Supplementary schedules |

### Article Internal Variants

| Type | Articles | Structure | Chunking Strategy |
|------|----------|-----------|-------------------|
| Standard numbered | 99 articles | `<div id="NNN.NNN">` per paragraph | Split into paragraph chunks |
| Definitions | Art. 3 | 79 `<table>` elements | Each table → Definition node |
| Obligation list | Art. 16, 66 | 12–22 `<table>` elements | Each table → list-item chunk |
| Short single | Art. 4, 32, 39, 87, 94, 102–104 | 1–2 `<p class="oj-normal">` | Article-level chunk only |
| Timeline list | Art. 110, 113 | 1–3 `<table>` + `<p>` | Article-level chunk only |

---

## Neo4j Graph Schema

```
Nodes:
  (:Chapter {id, title})
  (:Article {id, title, text})
  (:Paragraph {id, article_id, text})
  (:Definition {id, term, meaning, article_id})     ← NEW: from Art.3
  (:Concept {name})
  (:Actor {name})

Edges:
  (:Chapter)-[:CONTAINS]->(:Article)
  (:Article)-[:CONTAINS]->(:Paragraph)
  (:Article)-[:REFERENCES]->(:Article)              ← cross-citations
  (:Article)-[:REGULATES]->(:Concept)
  (:Article)-[:IMPOSES_OBLIGATION_ON]->(:Actor)
  (:Article)-[:DEFINES]->(:Definition)              ← NEW: Art.3 → terms
```

### Known Actors (obligation targets)
Provider, Deployer, Importer, Distributor, Authorised Representative,
Notified Body, Market Surveillance Authority, AI Office, European Commission, User

### Known Concepts (regulated domains)
High-Risk AI System, Prohibited AI Practice, General-Purpose AI Model,
Systemic Risk, Biometric Identification, Remote Biometric Identification,
Emotion Recognition, Conformity Assessment, Risk Management System,
Transparency Obligation, Human Oversight, Accuracy and Robustness,
Fundamental Rights, CE Marking, Post-Market Monitoring

---

## Qdrant Vector Collection Design

**Collection**: `eu_ai_act_chunks`

| Payload Field | Type | Purpose |
|---------------|------|---------|
| `chunk_id` | string | Unique ID (e.g. `art-50-p3`) |
| `article_id` | string | Parent article ref |
| `chapter_id` | string | Parent chapter ref |
| `title` | string | Human label |
| `level` | string | `chapter` / `article` / `paragraph` / `definition` / `annex` |
| `text` | string | Chunk text (≤2000 chars) |
| `actors` | string[] | Detected actors in text |
| `concepts` | string[] | Detected concepts in text |

**Embedding**: nomic-embed-text-v2-moe (local) or text-embedding-3-small (OpenAI), 768-dim

**Chunking granularity** (for vector search):
- Paragraph-level chunks are the primary search targets (~100–400 tokens each)
- Article-level chunks provide broader context (retrieved via graph expansion)
- Definition chunks enable term resolution

---

## Retrieval Strategy

```
User query: "Does our facial recognition system comply with the AI Act?"
         │
         ▼
┌──────────────────────────────┐
│  1. Vector Search (Qdrant)   │  → Top 5 paragraph chunks
│     e.g. Art.5-p1, Art.6-p1, │    by cosine similarity
│     Art.50-p1, Art.9-p2,     │
│     Art.26-p5                │
└──────────────┬───────────────┘
               ▼
┌──────────────────────────────┐
│  2. Graph Expand (Neo4j)     │  → 2-hop traversal per hit
│     Art.5  → REFERENCES →    │    Art.3 (definitions)
│     Art.6  → REGULATES →     │    "Biometric Identification"
│             → same concept → │    Art.50, Art.26
│     Art.50 → OBLIGATION →    │    "Provider" "Deployer"
│             → same actor →   │    Art.16, Art.23
└──────────────┬───────────────┘
               ▼
┌──────────────────────────────┐
│  3. Merge + Dedup + Rank     │  → ~10–15 relevant chunks
│     Original hits: full score│
│     Graph-expanded: 0.8x     │
└──────────────┬───────────────┘
               ▼
         LLM Gap Analysis
```

---

## Application Timeline (Art. 113)

| Date | What applies |
|------|-------------|
| 2 Feb 2025 | Chapter I (General), Chapter II (Prohibitions) |
| 2 Aug 2025 | Chapter III §4 (Notified bodies), Chapter V (GPAI), Chapter VII (Governance), Chapter XII (Penalties), Art. 78 |
| 2 Aug 2026 | **Full regulation** (default) |
| 2 Aug 2027 | Art. 6(1) — classification obligations for products under harmonised legislation |
