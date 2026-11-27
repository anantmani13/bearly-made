import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from typing import List, Dict, Any, Optional
from fastapi import FastAPI, Query, HTTPException, Depends
from pydantic import BaseModel
from src.rag import AgenticRAG
from src.verifier import GroundingVerifier
from src.rbac import AccessControlManager
from src.database import get_db_connection

app = FastAPI(
    title="AI-Powered Official Email Intelligence System",
    description="Institutional email intelligence, decision tracking, and grounded RAG API.",
    version="1.0.0"
)

# Global engines
rag_engine = AgenticRAG()
verifier = GroundingVerifier()

class SearchRequest(BaseModel):
    query: str
    role: str = "admin"
    top_k: int = 5

class ChatRequest(BaseModel):
    query: str
    role: str = "admin"

@app.get("/health")
def health_check():
    return {"status": "ok", "service": "Email Intelligence System"}

@app.post("/api/search")
def hybrid_search_endpoint(req: SearchRequest):
    results = rag_engine.tool_semantic_search(query=req.query, top_k=req.top_k, role=req.role)
    return {"query": req.query, "role": req.role, "count": len(results), "results": results}

@app.post("/api/chat")
def chat_endpoint(req: ChatRequest):
    raw_res = rag_engine.answer_query(req.query, role=req.role)
    # Run second-pass verifier
    verification = verifier.verify_response(raw_res["answer"], raw_res["cited_email_ids"])
    return {
        "query": req.query,
        "answer": verification["verified_text"],
        "confidence": verification["confidence"],
        "is_verified": verification["verified"],
        "cited_email_ids": raw_res["cited_email_ids"],
        "sources": raw_res["sources"]
    }

@app.get("/api/threads")
def list_threads(role: str = "admin"):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM threads ORDER BY last_time DESC")
    threads = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {"threads": threads}

@app.get("/api/threads/{thread_id}")
def get_thread_details(thread_id: str, role: str = "admin"):
    details = rag_engine.tool_get_thread(thread_id)
    if "error" in details:
        raise HTTPException(status_code=404, detail=details["error"])
    return details

@app.get("/api/actions/pending")
def list_pending_actions(owner: Optional[str] = None, status: Optional[str] = None):
    actions = rag_engine.tool_list_pending_actions(owner=owner, status=status)
    return {"actions": actions}

@app.get("/api/graph")
def get_graph():
    kg = rag_engine.kg
    nodes = [{"id": n, **data} for n, data in kg.graph.nodes(data=True)]
    edges = [{"source": u, "target": v, **data} for u, v, data in kg.graph.edges(data=True)]
    return {"nodes": nodes, "edges": edges}
