import express from "express";
import path from "path";
import { createServer as createViteServer } from "vite";
import multer from "multer";
import { createProxyMiddleware } from "http-proxy-middleware";

async function startServer() {
  const app = express();
  const PORT = 3000;

  const BACKEND_URL = process.env.VITE_PROXY_TARGET || "http://localhost:8000";

  // Proxy /api/v1 and /ws/v1 to FastAPI backend (mount at root so path is not stripped)
  app.use(
    createProxyMiddleware({
      pathFilter: ["/api/v1", "/ws/v1"],
      target: BACKEND_URL,
      changeOrigin: true,
      ws: true,
    })
  );

  // Use JSON parsing for body payloads
  app.use(express.json());

  const ALLOWED_MIME_TYPES = new Set([
    "application/pdf",
    "text/plain",
    "text/markdown",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  ]);

  const upload = multer({
    storage: multer.memoryStorage(),
    limits: { fileSize: 10 * 1024 * 1024, files: 1 },
    fileFilter: (_req, file, cb) => {
      if (ALLOWED_MIME_TYPES.has(file.mimetype)) {
        cb(null, true);
      } else {
        cb(new Error(`Unsupported file type: ${file.mimetype}`));
      }
    },
  });

  // -------------------------------------------------------------
  // API Specifications & Architectures 
  // -------------------------------------------------------------

  // 1. Health & Status
  app.get("/api/health", (req, res) => {
    res.json({ status: "ok", message: "AI Act Compliance Backend Online" });
  });

  // 2. Document Upload Gateway
  // Used by the Multi-Agent system to ingest System Architecture docs
  app.post("/api/documents/upload", upload.single("file"), async (req, res) => {
    try {
      if (!req.file) {
        return res.status(400).json({ error: "No document specified" });
      }
      
      // TODO: Pass file buffer to System Analyzer Agent / Document Parser
      // For now, return simulated success
      res.json({
        success: true,
        documentId: `doc_${Date.now()}`,
        filename: req.file.originalname,
        size: req.file.size,
        status: "queued_for_analysis"
      });
    } catch (err) {
      res.status(500).json({ error: "Upload failed" });
    }
  });

  // 3. Multi-Agent Workflow Orchestration
  app.post("/api/agents/analyze", async (req, res) => {
    const { documentId } = req.body;
    // TODO: Trigger LangGraph or CrewAI workflow
    // 1. System Analyzer Extract metadata
    // 2. Legal Retriever fetches vector + graph data
    // 3. Compliance Auditor evaluates rules
    // 4. Report Synthesizer formatting
    res.json({
      success: true,
      jobId: `job_${Date.now()}`,
      status: "running"
    });
  });

  // 4. Advanced RAG Interfacing (Vector DB)
  // Queries the Qdrant/Milvus store
  app.post("/api/rag/query", async (req, res) => {
    const { query, keywords } = req.body;
    // TODO: Vector Similarity Search
    res.json({
      success: true,
      results: [
        { id: "art-50", content: "Transparency obligations...", score: 0.94 }
      ]
    });
  });

  // 5. Knowledge Graph Interfacing (Neo4j)
  // Queries cross-references and entities
  app.post("/api/graph/query", async (req, res) => {
    const { entityId } = req.body;
    // TODO: Cypher query to Neo4j to pull related Nodes
    res.json({
      success: true,
      nodes: [
        { id: "art-50", type: "Article" },
        { id: "annex-iv", type: "Annex", relation: "REFERENCED_BY" }
      ]
    });
  });

  // 6. LLM Generation Gateway (Gemini API / Local Models)
  app.post("/api/llm/generate", async (req, res) => {
    const { prompt, systemPrompt, model } = req.body;
    // TODO: Integrate @google/genai or local vLLM endpoint
    // const ai = new GoogleGenAI({ apiKey: process.env.GEMINI_API_KEY });
    // const response = await ai.models.generateContent({ ... });
    res.json({
      success: true,
      content: "Simulated LLM response..."
    });
  });

  // -------------------------------------------------------------
  // Vite Middleware Setup for Frontend
  // -------------------------------------------------------------
  if (process.env.NODE_ENV !== "production") {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: "spa",
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.join(process.cwd(), "dist");
    app.use(express.static(distPath));
    // Provide SPA fallback
    app.get("*all", (req, res) => {
      res.sendFile(path.join(distPath, "index.html"));
    });
  }

  app.listen(PORT, "0.0.0.0", () => {
    console.log(`Server running on port ${PORT}`);
  });
}

startServer();
