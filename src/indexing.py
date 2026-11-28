import re
from typing import List, Dict, Any, Optional, Tuple
import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

from src.config import EMBEDDING_MODEL_NAME, ROLE_PERMISSIONS
from src.database import get_db_connection

def tokenize_text(text: str) -> List[str]:
    """Tokenizes text for BM25 indexing."""
    return re.findall(r"\b\w+\b", text.lower())

class HybridSearchEngine:
    """
    Hybrid Retrieval Engine combining Lexical Search (BM25) and Dense Semantic Vectors
    with Reciprocal Rank Fusion (RRF) and pre-retrieval Role-Based Access Control (RBAC).
    """

    def __init__(self, db_conn=None):
        self.conn = db_conn or get_db_connection()
        try:
            self.embedder = SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
        except Exception:
            self.embedder = SentenceTransformer(EMBEDDING_MODEL_NAME)
        self.documents: List[Dict[str, Any]] = []
        self.bm25: Optional[BM25Okapi] = None
        self.doc_embeddings: Optional[np.ndarray] = None
        self.build_index()

    def build_index(self):
        """Constructs BM25 and Dense Vector indices over emails and attachments."""
        cur = self.conn.cursor()
        self.documents.clear()

        # 1. Index Emails
        cur.execute("""
            SELECT email_id, thread_id, sender, recipients, subject, timestamp,
                   cleaned_body, security_level, COALESCE(user_id, 'demo') AS user_id
            FROM emails
            ORDER BY timestamp ASC
        """)
        for em in cur.fetchall():
            doc_text = f"Subject: {em['subject']}. Sender: {em['sender']}. Body: {em['cleaned_body']}"
            self.documents.append({
                "doc_id": em["email_id"],
                "email_id": em["email_id"],
                "thread_id": em["thread_id"],
                "subject": em["subject"],
                "text": doc_text,
                "raw_body": em["cleaned_body"],
                "security_level": em["security_level"],
                "user_id": em["user_id"],
                "is_attachment": False,
                "filename": None
            })

        # 2. Index Attachments
        cur.execute("""
            SELECT a.filename, a.file_type, a.raw_content, a.email_id, e.thread_id, e.security_level,
                   COALESCE(e.user_id, 'demo') AS user_id
            FROM attachments a
            JOIN emails e ON a.email_id = e.email_id
        """)
        for att in cur.fetchall():
            doc_text = f"Attachment: {att['filename']} (linked to email {att['email_id']}). Content:\n{att['raw_content']}"
            self.documents.append({
                "doc_id": f"ATT:{att['filename']}",
                "email_id": att["email_id"],
                "thread_id": att["thread_id"],
                "subject": f"Attachment: {att['filename']}",
                "text": doc_text,
                "raw_body": att["raw_content"],
                "security_level": att["security_level"],
                "user_id": att["user_id"],
                "is_attachment": True,
                "filename": att["filename"]
            })

        # 3. Fit BM25
        tokenized_corpus = [tokenize_text(doc["text"]) for doc in self.documents]
        self.bm25 = BM25Okapi(tokenized_corpus)

        # 4. Dense Embeddings
        all_texts = [doc["text"] for doc in self.documents]
        embed_tensors = self.embedder.encode(all_texts, show_progress_bar=False, convert_to_tensor=True)
        self.doc_embeddings = embed_tensors.cpu().numpy()

        # Normalize dense vectors
        norms = np.linalg.norm(self.doc_embeddings, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self.doc_embeddings = self.doc_embeddings / norms

    def hybrid_search(self, query: str, top_k: int = 5, role: str = "admin", user_id: str = "demo") -> List[Dict[str, Any]]:
        """
        Executes pre-retrieval RBAC & multi-tenant user_id filtering followed by
        Reciprocal Rank Fusion of BM25 and Dense search.
        """
        allowed_security = ROLE_PERMISSIONS.get(role.lower(), ["public"])

        # Eligible candidate indices matching role permissions and tenant user_id
        eligible_indices = [
            i for i, doc in enumerate(self.documents)
            if doc["security_level"] in allowed_security and doc.get("user_id", "demo") == user_id
        ]

        if not eligible_indices:
            return []

        # 1. BM25 Scores
        query_tokens = tokenize_text(query)
        bm25_scores = self.bm25.get_scores(query_tokens)

        # Rank eligible by BM25
        bm25_ranked = sorted(eligible_indices, key=lambda idx: bm25_scores[idx], reverse=True)
        bm25_rank_map = {idx: rank for rank, idx in enumerate(bm25_ranked, start=1)}

        # 2. Dense Vector Scores
        q_vec = self.embedder.encode([query], show_progress_bar=False)[0]
        q_norm = np.linalg.norm(q_vec)
        if q_norm > 0:
            q_vec = q_vec / q_norm
        dense_scores = np.dot(self.doc_embeddings, q_vec)

        # Rank eligible by Dense
        dense_ranked = sorted(eligible_indices, key=lambda idx: dense_scores[idx], reverse=True)
        dense_rank_map = {idx: rank for rank, idx in enumerate(dense_ranked, start=1)}

        # 3. Reciprocal Rank Fusion (RRF)
        rrf_scores = {}
        k_const = 60
        for idx in eligible_indices:
            r_bm25 = bm25_rank_map[idx]
            r_dense = dense_rank_map[idx]
            rrf_score = (1.0 / (k_const + r_bm25)) + (1.0 / (k_const + r_dense))
            rrf_scores[idx] = rrf_score

        top_indices = sorted(rrf_scores.keys(), key=lambda idx: rrf_scores[idx], reverse=True)[:top_k]

        results = []
        for idx in top_indices:
            doc = dict(self.documents[idx])
            doc["score"] = float(rrf_scores[idx])
            doc["bm25_score"] = float(bm25_scores[idx])
            doc["dense_score"] = float(dense_scores[idx])
            results.append(doc)

        return results

if __name__ == "__main__":
    engine = HybridSearchEngine()
    res = engine.hybrid_search("CNC machine procurement Vendor B", top_k=3)
    for r in res:
        print(f"[{r['doc_id']}] (Score: {r['score']:.4f}) {r['text'][:120]}...")
