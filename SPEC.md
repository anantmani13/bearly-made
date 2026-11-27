# SPEC.md: AI-Powered Official Email Intelligence System
**Architecture, Data Schemas, Pipeline Design & Evaluation Specification**

---

## 1. Executive Summary & Problem Framing
College and institutional departments handle extensive, high-stakes email threads encompassing procurement, departmental approvals, equipment maintenance, syllabus and examination scheduling, student bonafides, and incident management. 

Traditional keyword search fails because:
1. Critical decisions evolve over time across multiple messages and attachments.
2. Earlier commitments or quotes are superseded by subsequent revisions ("ignore previous mail", revised vendor quote).
3. Thread structures break due to inconsistent email clients, subject alterations, or forwarding.
4. Hallucinations in institutional records carry severe operational and financial risks.

**Our Core Differentiator**: We model how a decision evolves across a conversation using a hybrid neural pipeline:
`Email Ingestion & Attachment Parsing` $\rightarrow$ `Topic & Thread Reconstruction` $\rightarrow$ `Custom Deep BiGRU Sentence Tagger` $\rightarrow$ `Thread-Status GRU` $\rightarrow$ `Temporal Decision Knowledge Graph with Supersession Tracking` $\rightarrow$ `Agentic Hybrid RAG with Verifier-backed inline citations`.

---

## 2. Dataset Exploration & Quality Audit

From our Phase 1 inspection of the `PRD/` benchmark dataset:
- **`emails.csv`**:
  - Total records: **52 emails** across **10 distinct threads** (`THR-001` to `THR-010`).
  - Column schema: `['email_id', 'thread_id', 'sender', 'recipients', 'subject', 'timestamp', 'body', 'in_reply_to', 'attachments']`.
  - Byte-Order Mark: Contains a UTF-8 BOM (`\ufeffemail_id`), requiring `utf-8-sig` decoding.
  - Nulls: 0 nulls in `email_id`, `thread_id`, `sender`, `recipients`, `subject`, `timestamp`, `body`.
  - Root emails: Exactly 10 emails have empty `in_reply_to`, correctly representing the 10 thread root messages. 42 emails have clean parent references.
  - Timestamps: Strict ISO-8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`), spanning 2026-08-18 to 2026-10-30.
  - Senders: 26 unique institutional personas (e.g. Dean Administration, HOD, Registrar, Accounts).
  - Language: 100% formal Indian institutional English (e.g., INR currency, Lakh amounts, Bonafide certificates, Requisitions, Purchase Orders).
- **Sentence Count Analysis**:
  - Total extracted sentences: **119 sentences** across all 52 emails (~2.28 sentences per email).
  - Sentence distribution across threads: `{'THR-001': 19, 'THR-002': 11, 'THR-003': 13, 'THR-004': 13, 'THR-005': 11, 'THR-006': 12, 'THR-007': 13, 'THR-008': 9, 'THR-009': 9, 'THR-010': 9}`.
  - **Critical Architectural Decision on Neural Tagger**: With only 119 sentences, training a deep neural network from scratch on randomized embeddings is mathematically destined to overfit or underperform. Consequently, our BiGRU sentence tagger will use **pretrained dense semantic embeddings** (or frozen transformer contextual representations) with class weighting and thread-split cross-validation to guarantee generalization.
- **`attachments/`**:
  - 11 files total (7 `.txt` and 4 `.csv`).
  - 100% referential integrity: All 11 referenced attachments in `emails.csv` exist on disk, with 0 unreferenced orphan files.
  - Contains pivotal numerical grounding (e.g., `cnc_purchase_order.txt` confirms INR 17.9L order value; `utm_repair_quote.txt` confirms INR 28,000 + INR 6,500 repair breakdown).
- **`sample_queries.csv` & `evaluation_cases.csv`**:
  - 15 gold query benchmarks testing: procurement approvals, bonafide metrics, venue scheduling changes, maintenance cost aggregation, budget planning scope limitations, and network incident root cause.
  - 9 structured extraction cases with expected decision, amount/limit, approver/owner, pending actions, and gold source email citations.

---

## 3. High-Level System Architecture

```mermaid
flowchart TD
    subgraph INGESTION["1. Ingestion & Preprocessing"]
        A[PRD/emails.csv + attachments] --> B[Data Cleaner & Attachment Parser]
        B --> C[(SQLite Database)]
    end

    subgraph THREADING["2. Thread & Topic Clustering"]
        C --> D[Thread Graph Builder in_reply_to + Subject Fallback]
        D --> E[Topic Clusterer HDBSCAN / Agglomerative]
    end

    subgraph TAGGER["3. Deep RNN Sentence Tagger & Status GRU"]
        B --> F[Sentence Splitter & Pretrained Embedder]
        F --> G[PyTorch BiGRU + Attention Tagging Head]
        G --> H[Sentence Labels: DECISION, APPROVAL, ACTION, DEADLINE, SUPERSEDES]
        H --> I[Thread-Status GRU: open / awaiting / decided / closed]
    end

    subgraph KNOWLEDGE_GRAPH["4. Temporal Knowledge Graph"]
        H --> J[Structured LLM Extractor with Grounding]
        J --> K[Supersession Engine & Temporal Graph Store]
        K --> L[(SQLite / NetworkX Graph)]
    end

    subgraph RETRIEVAL["5. Hybrid Index & Agentic RAG"]
        C --> M[BM25 Index]
        C --> N[Dense Vector Index]
        O[User Query] --> P[RBAC Enforcement Filter Admin/HOD/Faculty/Student]
        P --> Q[Tool-Calling Query Router]
        Q --> M
        Q --> N
        Q --> L
        M & N --> R[Reciprocal Rank Fusion Reranker]
    end

    subgraph GENERATION_VERIFICATION["6. Grounded Generation & Verifier"]
        R --> S[Context Builder with Exact Email & Sentence IDs]
        S --> T[Grounded Response Generator]
        T --> U[Verification Engine: Claim-to-Sentence Checker]
        U --> V[Final Verified Output with Inline Citations]
    end

    subgraph PRESENTATION["7. User Interface"]
        V --> W[Streamlit Multi-Pane App]
        L --> W
    end
```

---

## 4. Repository & Folder Structure

```
bearly-made/
├── PRD/                              # Benchmark dataset
│   ├── emails.csv
│   ├── attachments/
│   ├── sample_queries.csv
│   └── evaluation_cases.csv
├── data/                             # Persistent runtime data
│   ├── email_intel.db                # SQLite database (messages, attachments, tags, kg)
│   └── labeled_sentences.csv         # Weakly & hand-labeled sentence dataset
├── models/                           # Neural network artifacts
│   ├── tagger_bigru.pt               # Trained PyTorch BiGRU model weights
│   ├── thread_status_gru.pt          # Trained Thread Status GRU weights
│   └── tagger_metrics.json           # Evaluation metrics & confusion matrix
├── src/
│   ├── __init__.py
│   ├── config.py                     # Global configuration & environment loader
│   ├── database.py                   # SQLite schema definitions & connection pool
│   ├── ingestion.py                  # Email cleaner, attachment reader (.txt, .csv)
│   ├── threading.py                  # Thread tree reconstruction & semantic topic clustering
│   ├── tagger/
│   │   ├── __init__.py
│   │   ├── dataset.py                # PyTorch Dataset with thread-based split
│   │   ├── model.py                  # 2-layer BiGRU with Self-Attention head
│   │   ├── train.py                  # Training pipeline with class weights & early stopping
│   │   └── baseline.py               # Regex baseline & comparison benchmarks
│   ├── thread_status.py              # Sequence GRU predicting thread state over emails
│   ├── extraction.py                 # Structured decision & supersession extraction (LLM + schema)
│   ├── graph.py                      # Temporal Knowledge Graph (NetworkX + SQLite)
│   ├── indexing.py                   # Hybrid Search Engine (BM25 + Dense Vectors)
│   ├── rbac.py                       # Pre-retrieval Role-Based Access Control
│   ├── rag.py                        # Agentic tool-calling router & hybrid retrieval
│   ├── verifier.py                   # 2nd-pass claim-to-sentence grounding verifier
│   └── api.py                        # FastAPI REST API endpoints
├── ui/
│   └── app.py                        # Streamlit interactive application
├── evaluation/
│   ├── eval.py                       # Automated benchmark evaluation runner
│   └── reports/                      # Benchmark run outputs & accuracy scorecards
├── tests/
│   ├── test_threading.py             # Unit tests for thread reconstruction
│   └── test_extraction.py            # Unit tests for extraction & grounding
├── SPEC.md                           # This architecture and design document
├── README.md                         # Setup, usage, architecture, model metrics, security
├── requirements.txt                  # Python dependencies
└── .env.example                      # Environment variables template
```

---

## 5. Database Schema & Data Models

### 5.1 SQLite Tables
```sql
-- Core email storage
CREATE TABLE emails (
    email_id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL,
    sender TEXT NOT NULL,
    recipients TEXT NOT NULL,
    subject TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    body TEXT NOT NULL,
    in_reply_to TEXT,
    attachments TEXT,
    cleaned_body TEXT NOT NULL,
    security_level TEXT NOT NULL DEFAULT 'public', -- 'public', 'faculty', 'hod', 'admin'
    FOREIGN KEY(in_reply_to) REFERENCES emails(email_id)
);

-- Parsed attachments
CREATE TABLE attachments (
    attachment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    email_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL,
    raw_content TEXT NOT NULL,
    FOREIGN KEY(email_id) REFERENCES emails(email_id)
);

-- Segmented sentences and neural tags
CREATE TABLE sentences (
    sentence_id INTEGER PRIMARY KEY AUTOINCREMENT,
    email_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    sentence_idx INTEGER NOT NULL,
    text TEXT NOT NULL,
    tag TEXT, -- 'DECISION', 'APPROVAL', 'ACTION_ITEM', 'DEADLINE', 'QUESTION', 'SUPERSEDES_PREVIOUS', 'OTHER'
    confidence REAL,
    FOREIGN KEY(email_id) REFERENCES emails(email_id)
);

-- Extracted decisions and supersession links
CREATE TABLE decisions (
    decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id TEXT NOT NULL,
    topic TEXT NOT NULL,
    decision_text TEXT NOT NULL,
    amount_or_limit TEXT,
    approver_or_owner TEXT,
    status TEXT NOT NULL, -- 'PENDING', 'APPROVED', 'REJECTED', 'SUPERSEDED', 'COMPLETED'
    effective_date TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    superseded_by_id INTEGER,
    source_email_ids TEXT NOT NULL,
    source_sentence_ids TEXT NOT NULL,
    FOREIGN KEY(superseded_by_id) REFERENCES decisions(decision_id)
);

-- Pending Action items
CREATE TABLE action_items (
    action_id INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id TEXT NOT NULL,
    task_description TEXT NOT NULL,
    owner TEXT,
    deadline TEXT,
    status TEXT NOT NULL DEFAULT 'PENDING', -- 'PENDING', 'IN_PROGRESS', 'COMPLETED', 'SUPERSEDED'
    source_email_id TEXT NOT NULL,
    FOREIGN KEY(source_email_id) REFERENCES emails(email_id)
);

-- Knowledge Graph Nodes and Edges
CREATE TABLE kg_nodes (
    node_id TEXT PRIMARY KEY,
    node_type TEXT NOT NULL, -- 'PERSON', 'VENDOR', 'ITEM', 'DECISION', 'THREAD', 'ORGANIZATION'
    name TEXT NOT NULL,
    attributes_json TEXT
);

CREATE TABLE kg_edges (
    edge_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_node TEXT NOT NULL,
    target_node TEXT NOT NULL,
    relation TEXT NOT NULL, -- 'APPROVED_BY', 'ASSIGNED_TO', 'SUPERSEDES', 'MENTIONS', 'QUOTED_BY'
    valid_from TEXT,
    valid_to TEXT,
    evidence_email_id TEXT NOT NULL,
    FOREIGN KEY(source_node) REFERENCES kg_nodes(node_id),
    FOREIGN KEY(target_node) REFERENCES kg_nodes(node_id)
);
```

---

## 6. Extraction JSON Schemas (Pydantic)

```python
from typing import List, Optional
from pydantic import BaseModel, Field

class GroundedCitation(BaseModel):
    email_id: str = Field(description="Unique message ID supporting this claim, e.g. E005")
    sentence_text: str = Field(description="Exact sentence from the email body supporting this claim")

class ActionItemExtraction(BaseModel):
    task: str = Field(description="Description of the pending task or action item")
    owner: Optional[str] = Field(default=None, description="Person, role, or team assigned to this action")
    deadline: Optional[str] = Field(default=None, description="Deadline or target date if mentioned")
    status: str = Field(description="PENDING, COMPLETED, or CANCELLED")
    citations: List[GroundedCitation]

class DecisionExtraction(BaseModel):
    decision: str = Field(description="Clear summary of the decision, approval, or outcome")
    amount_or_limit: Optional[str] = Field(default=None, description="Currency amount or approved budget limit, e.g. 'INR 1,790,000'")
    approver: Optional[str] = Field(default=None, description="Designation or name of approver, e.g. 'Dean (Administration)'")
    is_superseded: bool = Field(default=False, description="True if an earlier decision or quote was superseded")
    supersedes_description: Optional[str] = Field(default=None, description="What previous decision was superseded")
    citations: List[GroundedCitation]

class ThreadSummaryExtraction(BaseModel):
    thread_id: str
    topic: str
    overall_status: str = Field(description="open | awaiting_approval | decided | closed")
    context_summary: str = Field(description="High-level narrative of the conversation background")
    latest_status_summary: str = Field(description="Summary of the current state as of the latest email")
    decisions: List[DecisionExtraction]
    pending_actions: List[ActionItemExtraction]
    all_cited_email_ids: List[str]
```

---

## 7. Custom Deep RNN Sentence Tagger & Thread Status Architecture

### 7.1 BiGRU Sentence Tagger
- **Inputs**: Tokenized sentence representation embedded via a high-performance semantic encoder (384-dimensional dense vectors) or fine-tuned sequence embeddings.
- **Backbone**:
  - 2-layer Bidirectional GRU (Hidden dimension = 128, Dropout = 0.3).
  - Self-Attention Pooling layer over hidden states:
    $$\alpha_t = \frac{\exp(w^T \tanh(W h_t + b))}{\sum_k \exp(w^T \tanh(W h_k + b))}, \quad c = \sum_t \alpha_t h_t$$
  - Classification Head: Linear(256 $\rightarrow$ 64) $\rightarrow$ ReLU $\rightarrow$ Dropout(0.2) $\rightarrow$ Linear(64 $\rightarrow$ 7 classes).
- **Target Classes**:
  1. `DECISION`: Statements enacting or adopting a choice.
  2. `APPROVAL`: Explicit sign-offs by authorities.
  3. `ACTION_ITEM`: Tasks delegated or requested.
  4. `DEADLINE`: Temporal targets or cut-offs.
  5. `QUESTION`: Inquiries requiring subsequent answers.
  6. `SUPERSEDES_PREVIOUS`: Messages modifying earlier quotes/decisions.
  7. `OTHER`: Routine pleasantries and status updates.
- **Validation Protocol**: Strict **Thread-Based Split** (e.g. 7 threads for train, 3 threads for val) to eliminate data leakage across conversational contexts.
- **Evaluation**: Per-class Precision, Recall, F1; compared against Regex baseline and Direct LLM zero-shot tagging.

### 7.2 Thread Status GRU
- **Inputs**: Chronologically ordered sequence of email embeddings in a thread.
- **Architecture**: Single-layer GRU (hidden dim = 64) mapping sequence $E_1, E_2, \dots, E_T$ to output state:
  $$\text{Softmax}(\text{Linear}(h_T)) \in \{\text{open}, \text{awaiting\_approval}, \text{decided}, \text{closed}\}$$

---

## 8. Temporal Knowledge Graph & Supersession Engine

1. **Entity Extraction**: Identified entities:
   - `Person`: e.g., "Dean (Administration)", "faculty.member@northbridge.edu"
   - `Vendor`: e.g., "Vendor A", "Vendor B", "OfficeTech"
   - `Equipment/Item`: e.g., "CNC turning centre", "UTM", "Network switch"
   - `Event/Topic`: e.g., "Annual Technical Fest", "National Materials Conference"
2. **Supersession Resolution Algorithm**:
   - When a sentence with tag `SUPERSEDES_PREVIOUS` or a revised quote/change is detected at time $t_2$:
   - Graph edge `(Target)-[:HAS_DECISION]->(Decision_1)` is updated with `valid_to = t_2`.
   - New edge `(Target)-[:HAS_DECISION]->(Decision_2)` is created with `valid_from = t_2` and `valid_to = NULL`.
   - Edge `(Decision_2)-[:SUPERSEDES]->(Decision_1)` is explicitly created.
3. **Temporal Querying**:
   - Supports queries: *"What was the approved venue as of 15 August 2026?"* vs *"What is the approved venue now?"*.

---

## 9. Hybrid Retrieval & Agentic RAG Architecture

1. **Hybrid Retrieval (RRF)**:
   - Lexical Search: BM25 on raw email text and parsed attachments.
   - Dense Semantic Search: Vector similarity (Cosine metric) on email chunks and summaries.
   - Reciprocal Rank Fusion:
     $$\text{RRF\_Score}(d) = \frac{1}{60 + \text{Rank}_{\text{BM25}}(d)} + \frac{1}{60 + \text{Rank}_{\text{Dense}}(d)}$$
2. **Agentic Tool Router**:
   - `semantic_search(query, k)`: Hybrid retrieval over all emails and attachments.
   - `filter_by_person_or_date(sender, recipient, date_start, date_end)`: SQL-based metadata filtering.
   - `get_thread(thread_id)`: Retrieves full chronological narrative of a conversation.
   - `list_pending_actions(owner, status)`: Queries actionable items.
   - `query_graph(entity, as_of_date)`: Traverses knowledge graph with temporal validity.
3. **Verification Engine (Second LLM Pass)**:
   - Every claim in the generated response must map to a cited `email_id` and sentence.
   - The verifier validates entailment: $\text{Claim} \subseteq \text{Source Evidence}$.
   - Unsupported assertions are flagged or excised. If no evidence exists, output strictly states: *"Not found in the emails"*.

---

## 10. Role-Based Access Control (RBAC) Specification

Access control is enforced **at retrieval time before LLM context construction**:
- **Roles & Permissions**:
  - `admin`: Unrestricted access across all threads, financial approvals, audits, and network incidents.
  - `hod`: Access to departmental procurements, academic affairs, equipment maintenance, and faculty leaves.
  - `faculty`: Access to academic notices, student certifications, travel reimbursement claims, and departmental seminars.
  - `student`: Access strictly restricted to public announcements, event schedules, and personal bonafide status.
- **Enforcement Pipeline**:
  ```python
  def filter_search_space(query_embedding, role: str):
      allowed_levels = ROLE_PERMISSIONS[role] # e.g. student -> ['public']
      sql_filter = "WHERE security_level IN ({})".format(allowed_levels)
      # BM25 and Vector indices filtered prior to ranking
  ```

---

## 11. User Interface Specification (Streamlit)

Multi-pane responsive interface:
1. **Header & Role Switcher**: Quick toggle between `Admin`, `HOD`, `Faculty`, `Student`.
2. **Left Sidebar - Knowledge Graph & Navigation**:
   - Topic Explorer (CNC Procurement, Fest Planning, UTM Repair, Bonafide Certificates).
   - Thread Status Badges (Decided, Closed, Open, Awaiting Approval).
3. **Center Main Panel - Natural Language Chat & Q&A**:
   - Conversational search with pre-populated sample queries.
   - Verified Answers with confidence score indicator.
   - Inline clickable citation chips (`[E005]`, `[E007]`).
   - Grounded Evidence Drawer: Clicking an inline citation opens the exact email with the supporting sentence highlighted in amber.
4. **Right Side Panel - Decision Timeline & Action Board**:
   - Decision Evolution Timeline showing chronological progress and supersessions.
   - Pending Action Items Kanban/table with overdue badges.

---

## 12. Automated Evaluation Framework (`eval.py`)

The evaluation script rigorously assesses performance against the dataset:
1. **Retrieval Metric**:
   - Mean Reciprocal Rank (MRR) and Citation Recall against `sample_queries.csv` gold `expected_email_ids`.
   - Target: $\ge 90\%$ citation coverage.
2. **Extraction Accuracy**:
   - Decision & Outcome match against `evaluation_cases.csv`.
   - Amount / Limit exact accuracy (e.g., INR 1,790,000, INR 34,500).
   - Approver / Owner designation match.
   - Pending Action extraction precision.
3. **Sentence Tagger Metric**:
   - Per-class Precision, Recall, F1 for the 7 sentence classes.
   - Comparison scorecard: Regex Baseline vs. BiGRU vs. LLM.

---

## 13. External APIs, Models & Tools Disclosure
- **Embeddings**: `all-MiniLM-L6-v2` (Sentence-Transformers / PyTorch, runs locally, 384-dim).
- **Custom Neural Models**: PyTorch 2-layer BiGRU with Self-Attention, Thread-Status GRU (trained locally, saved in `models/`).
- **LLM / Generation**: Google Gemini API / local fallback for weak labeling, structured extraction, and grounding verification.
- **Vector Search & Storage**: SQLite + In-memory vector cosine similarity + BM25Okapi (`rank_bm25`).
- **Graph Engine**: NetworkX + SQLite relational graph store.
- **Frontend & Backend**: Streamlit + FastAPI / Uvicorn.
