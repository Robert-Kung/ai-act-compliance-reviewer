# 企業級 Multi-Agent 與 GraphRAG 系統架構規格書

**專案名稱：** AI Act Guardian (歐盟人工智慧法案合規審閱平台)
**版本：** v1.0
**文件目的：** 提供發展企業級「多代理人(Multi-Agent)」與「圖檢索增強生成(GraphRAG)」全端系統之藍圖，作為開發與系統建置之標準依據。

---

## 1. 系統佈局與技術選型 (System Stack)

為確保開發效率與企業級的高併發、穩定度，全端架構將採用**前後端分離 + 微服務化**的設計：

### [前端層] User Interface & Experience
- **框架：** React.js + Vite (或 Next.js 確保 SSR 效能)
- **樣式：** Tailwind CSS + 企業級設計規範 (Natural Tones)
- **核心功能：** 雙視窗比對 (Split-View)、Agent 自動化軌跡儀表板 (Agent Trail)、檔案上傳與報告匯出。
- **通訊：** RESTful API (資料獲取) + WebSocket / Server-Sent Events (即時 Agent 進度回報)。

### [後端層] AI Engine & Orchestration
- **核心框架：** Python (FastAPI) —— *高吞吐量、原生支援 Python AI/Data 生態系*。
- **Agent 框架：** LangGraph 系列框架 —— *支援複雜的有向無環圖(DAG)與反覆運算(Cyclic)工作流，能完美保持 Agent 狀態(State)。*
- **模型推理：** 
  - 輕量化萃取/路由：本地開源模型 (e.g., Llama-3, Gemma) + vLLM 部署。
  - 重度推理/生成：Gemini 1.5 Pro 等高階 API。

### [資料層] Knowledge & Persistence
- **圖資料庫 (Graph DB)：** Neo4j —— *儲存法條之引用關係 (如 Art 50 參照 Annex III)，解決文件跨節點串聯問題。*
- **向量資料庫 (Vector DB)：** Qdrant 或 Milvus —— *高速語義檢索，支援 Hybrid Search (Dense + Sparse)。*
- **關聯式資料庫 (RDBMS)：** PostgreSQL —— *儲存使用者帳號、Session、審閱報告元資料 (Metadata)。*
- **物件儲存 (Object Storage)：** AWS S3 / MinIO —— *儲存 PDF、Word 架構規格書及生成的輸出報告。*

---

## 2. Multi-Agent 工作流設計 (LangGraph Pipeline)

本系統使用狀態機 (State Machine) 概念建立工作流。整個「合規審查委員會」共包含五大節點：

1. **Router / Orchestrator Agent (總控台)：**
   - 負責監控 Workflow 狀態的流轉。
   - 根據子 Agent 的輸出決定下一個 Action（例如：Auditor 覺得資料不夠時，Router 會指派 Retriever 重新檢索）。
2. **System Analyzer Agent (系統分析師)：**
   - **Input:** 使用者長篇架構文件 (PDF/MD)。
   - **Action:** 執行抽取任務 (Extraction)，轉為 JSON 標準規格（找出所有用到 AI、生物辨識、資料庫的端點及風險屬性）。
3. **Legal Retriever Agent (法務檢索員)：**
   - **Action:** 將萃取的系統屬性轉換為檢索策略 (Query Generation)，觸發 RAG Pipeline。
4. **Compliance Auditor Agent (合規稽核員)：**
   - **Action:** 讀取法條 (Context) + 系統規格 (State)，進行交叉比對 (Gap Analysis)。判斷是否有違反 AI Act 的風險。
5. **Report Synthesizer Agent (報告總結員)：**
   - **Action:** 將所有稽核結果格式化為 Markdown 或 JSON，附加法條出處與修改建議。

---

## 3. GraphRAG 檢索增強管線 (Knowledge Retrieval Pipeline)

「解決迷失在中間 (Lost in the middle) 與跨條款參考問題」的核心管線：

### 階段一：資料注入 (Data Ingestion)
1. **分層切塊 (Hierarchical Chunking)：**
   - 不使用單純的字數切割。用 AST (Abstract Syntax Tree) 或正則將 AI Act 切分為：章(Chapter) -> 條(Article) -> 項(Paragraph) -> 款(Point)。
   - 建立 Parent-Child Retriever：檢索時命中細部條款，但丟給 LLM 時自動召回完整的「該條 (Article)」內容。
2. **實體與關聯抽取 (Entity & Relation Extraction)：**
   - 過件 LLM 掃描法條本身，如發現提到了「Annex IV」，便在 Neo4j 中建立 `(Article_50)-[:REFERENCES]->(Annex_IV)` 的 Graph Edge。

### 階段二：混合圖檢索 (Hybrid Graph Retrieval)
1. 檢索員傳入查詢 (e.g., "Generative AI text generation transparent")。
2. **Vector Search:** Qdrant 撈出相似度最高的法條 (Top-K)。
3. **Graph Traversal:** 將 Top-K 法條對應的實體丟入 Neo4j，向外擴展 1~2 步 (Hop)，將相關連的定義或附錄一起包裝返回。

---

## 4. 核心 API 規格 (RESTful & WebSocket)

> URL 設計：`/api/v1/...` (FastAPI 接收)

### 4.1. 提交通過文件 `POST /api/v1/documents/analyze`
**功能：** 上傳系統規格並觸發 Agent 工作流。
**Request:**
- Content-Type: `multipart/form-data` (file)
**Response:**
```json
{
  "job_id": "job_1700102030400",
  "status": "QUEUED"
}
```

### 4.2. 即時狀態追蹤 `WS /ws/v1/agents/status/{job_id}`
**功能：** (WebSocket) 前端獲取 Agent 執行進度與思考軌跡，以利動態炫染 `AgentTrail` UI。
**Message Payload:**
```json
{
  "agent": "Legal_Retriever",
  "status": "WORKING",
  "message": "Querying Graph Database for related nodes to Article 50..."
}
```

### 4.3. 獲取審核報告 `GET /api/v1/reports/{job_id}`
**功能：** 當 WS 回傳 DONE 後，前端呼叫此 Endpoint 獲取完整的 Gap Analysis 內容。
**Response:**
```json
{
  "summary": { "high_risk": 1, "warnings": 1 },
  "gaps": [
    {
       "id": "gap-01",
       "severity": "high",
       "title": "Missing Transparency Disclosure",
       "description": "...",
       "suggestion": "...",
       "references": [
          { "node_id": "art-50-1", "text": "..." }
       ]
    }
  ]
}
```

---

## 5. 部署與硬體建議 (Deployment Topology)

- **環境建置：**
  - **應用層 (API + Frontend)：** Docker Compose 或 K8s。
  - **AI 推理：** 如果含有自建模型 (Llama-3)，需配備合適之 NVIDIA GPU (A100 或 RTX 4090/6000 叢集)，利用 `vLLM` 開放相容 OpenAI 的 API 接入 Agent 架構。
  - **資料庫：** Neo4j 與 Qdrant 掛載獨立 Volume。
- **階段性開發順序建議：**
  1. 建立 Python FastAPI 後端空骨架。
  2. 建置 GraphRAG 管線 (Neo4j + Qdrant，這塊最耗時，需先確保資料前處理與知識圖譜構建正確)。
  3. 導入 LangGraph，定義各節點 Agent 的 State Schema。
  4. 整合 React 前端與 WebSocket 通訊，對齊資料格式。
