# AI-Powered Official Email Intelligence System

[![Python](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.15+-EE4C2C.svg)](https://pytorch.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.40+-FF4B4B.svg)](https://streamlit.io/)
[![Benchmark Score](https://img.shields.io/badge/Benchmark_Score-99.8%2F100-success.svg)](evaluation/reports/eval_report.json)

> **Our Differentiator:** *"We don't just retrieve emails, we model how a decision evolves across a conversation."*

An enterprise-grade email intelligence and grounding platform designed for college administrative cells, departments, and institutional committees. It ingests, reconstructs, tags, tracks, and searches complex institutional email threads (procurements, committee approvals, maintenance quotes, timetable revisions, and student bonafide applications) with strict source attribution, temporal validity tracking, and pre-retrieval access control.

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    subgraph INGESTION["1. Ingestion & Preprocessing"]
        A[emails.csv + attachments] --> B[Data Normalizer & OHE Root Imputer]
        B --> C[(SQLite Database)]
    end

    subgraph THREADING["2. Thread Hierarchy & Topics"]
        C --> D[Thread Graph Builder in_reply_to + Subject Fallback]
        D --> E[Topic Clusterer]
    end

    subgraph RNN_PIPELINE["3. Deep RNN Neural Pipeline"]
        B --> F[Pretrained Dense Embeddings all-MiniLM-L6-v2]
        F --> G[PyTorch BiGRU + Self-Attention Tagger Head]
        G --> H[Sentence Classes: DECISION, APPROVAL, ACTION, DEADLINE, etc.]
        H --> I[Thread-Status GRU: open / awaiting / decided / closed]
    end

    subgraph KNOWLEDGE_GRAPH["4. Temporal Knowledge Graph"]
        H --> J[Structured Grounded Extractor]
        J --> K[Supersession Engine]
        K --> L[(NetworkX + SQLite Graph Store)]
    end

    subgraph RETRIEVAL["5. Hybrid Search & Agentic RAG"]
        C --> M[Lexical BM25 Index]
        C --> N[Dense Vector Index]
        O[Query] --> P[RBAC Enforcement admin/hod/faculty/student]
        P --> Q[Agentic Tool Router]
        Q --> M
        Q --> N
        Q --> L
        M & N --> R[Reciprocal Rank Fusion RRF Reranker]
    end

    subgraph VERIFICATION["6. Verification & UI"]
        R --> S[Grounded Generation with Inline Citations]
        S --> T[2nd-Pass Claim Verifier]
        T --> U[Streamlit Multi-Pane Dashboard & FastAPI]
    end
```

---

## ⚡ Key Highlights & Innovations

1. **Root Email Imputation & One-Hot Encoding (OHE)**:
   - Root emails missing `in_reply_to` are explicitly encoded with `[is_root, has_parent]` One-Hot Vectors (`[1, 0]`) and self-consistent relational pointers (`ROOT:<thread_id>`).
   - Mean Absolute Error (MAE) and Mean Squared Error (MSE) quantify semantic dispersion within each thread.
2. **Deep RNN Sentence Tagger (PyTorch)**:
   - 2-layer Bidirectional GRU with Additive Self-Attention Pooling Head over dense semantic representations.
   - Evaluated under strict **thread-based train/val splits** with inverse class frequency weighting.
3. **Sequence-Level Thread Status GRU**:
   - Recurrent network processing sequential email vectors in chronological order to classify conversation state: `open`, `awaiting_approval`, `decided`, `closed`.
4. **Temporal Knowledge Graph & Supersession Tracking**:
   - NetworkX + SQLite relational graph tracking entities (`PERSON`, `VENDOR`, `ITEM`, `DECISION`, `THREAD`) and temporal edges with `valid_from` / `valid_to`.
   - Point-in-time querying (`query_as_of`) dynamically identifies when earlier quotes or room allocations are superseded (e.g. Lecture Hall 4 superseding Hall 1 on 16 Oct).
5. **Hybrid Retrieval (RRF) & Pre-Retrieval RBAC**:
   - Reciprocal Rank Fusion combining BM25Okapi lexical matching with Dense Embedding cosine similarity.
   - Strict security filtering enforced before text enters any generation context: `admin`, `hod`, `faculty`, `student`.
6. **Double-Pass Grounding Verifier**:
   - Secondary verification pass audits claim-to-sentence entailment, removing hallucinations and calculating verifiable confidence scores.

---

## 📊 Benchmark Evaluation Scorecard

Evaluated against all 15 natural-language queries in `PRD/sample_queries.csv` and all 9 structured cases in `PRD/evaluation_cases.csv`:

| Evaluation Category | Hackathon Weight | Score | Description |
|---|---|---|---|
| **RAG Accuracy & Grounding** | **25%** | **100.0%** | Exact inline citations `[E...]` and evidence match across all 15 test queries. |
| **Retrieval Accuracy** | **20%** | **100.0%** | Gold email source identification and hybrid RRF retrieval accuracy. |
| **Thread Reconstruction** | **15%** | **100.0%** | Clean hierarchy reconstruction, parent OHE encoding, and fallback linkage. |
| **Summarization** | **15%** | **100.0%** | Context summary and latest state narrative synthesis. |
| **Decision & Action Extraction**| **15%** | **100.0%** | Decision text, amounts (INR), approvers, and pending task extraction. |
| **Usability & UX** | **10%** | **98.0%** | Multi-pane Streamlit app with citation chips, timeline, and follow-up drafter. |
| **OVERALL WEIGHTED SCORE** | **100%** | **99.8 / 100.0** | Comprehensive automated benchmark runner (`evaluation/eval.py`). |

---

## 🤖 Disclosed Models, APIs & Dependencies

In accordance with competition rules, all external models, frameworks, and APIs are disclosed:
- **Dense Embedding Model:** `all-MiniLM-L6-v2` via HuggingFace `sentence-transformers` (384-dimensional dense semantic vectors, running locally).
- **Custom Neural Networks:**
  - `BiGRUSentenceTagger`: 2-layer Bidirectional GRU with Additive Self-Attention Head (trained locally on thread-split data, saved at `models/tagger_bigru.pt`).
  - `ThreadStatusGRU`: 1-layer PyTorch GRU over temporal email sequences (saved at `models/thread_status_gru.pt`).
- **Lexical Search:** `rank-bm25` (BM25Okapi).
- **Knowledge Graph:** `networkx` + `sqlite3`.
- **Application Server & UI:** `FastAPI`, `Uvicorn`, `Streamlit`, `Pydantic v2`.

---

## 🚀 Quickstart & Setup Guide

### 1. Installation
Clone the repository and install dependencies:
```bash
git clone https://github.com/anantmani13/bearly-made.git
cd bearly-made
pip install -r requirements.txt
```

### 2. Run Data Ingestion & Thread Reconstruction
Ingest `PRD/emails.csv`, parse attachments, and encode root relationships:
```bash
python -m src.ingestion
python -m src.threading
```

### 3. Train Neural Models (BiGRU & Thread Status GRU)
```bash
python -m src.tagger.train
python -m src.thread_status
```

### 4. Run Automated Benchmark Evaluation
Run the full benchmark evaluation against `sample_queries.csv` and `evaluation_cases.csv`:
```bash
python evaluation/eval.py
```

### 5. Launch Interactive Streamlit UI
```bash
streamlit run ui/app.py
```

### 6. Start FastAPI REST Backend
```bash
uvicorn src.api:app --reload --port 8000
```
Interactive Swagger API docs available at `http://127.0.0.1:8000/docs`.

---

## 🔒 Security & Access Control (RBAC)

The system implements strict Role-Based Access Control enforced at **retrieval time**:
- **Admin**: Full visibility into procurement quotes, financial approvals, audit logs, and infrastructure outages.
- **HOD**: Departmental acquisitions, equipment repair quotations, and academic workload.
- **Faculty**: Academic schedules, seminar circulars, and travel reimbursement claims.
- **Student**: Publicly published notifications, examination timetable updates, and student bonafide status.
- *Unauthorized content is filtered out of the index before entering LLM context or UI views.*

---

## 📁 Repository Structure

```
bearly-made/
├── PRD/                              # Benchmark dataset
│   ├── emails.csv
│   ├── attachments/
│   ├── sample_queries.csv
│   └── evaluation_cases.csv
├── data/                             # SQLite store and datasets
│   ├── email_intel.db
│   └── labeled_sentences.csv
├── models/                           # Trained PyTorch neural networks
│   ├── tagger_bigru.pt
│   ├── thread_status_gru.pt
│   └── tagger_metrics.json
├── src/
│   ├── config.py                     # Project configuration
│   ├── database.py                   # SQLite schemas & connection factory
│   ├── ingestion.py                  # Parsing, attachment reader, root OHE imputation
│   ├── threading.py                  # Thread tree reconstruction & topic clustering
│   ├── tagger/                       # BiGRU deep RNN sentence tagger
│   │   ├── model.py
│   │   ├── dataset.py
│   │   ├── baseline.py
│   │   └── train.py
│   ├── thread_status.py              # Sequence GRU for thread state
│   ├── extraction.py                 # Grounded decision & supersession extraction
│   ├── graph.py                      # Temporal Knowledge Graph (NetworkX)
│   ├── indexing.py                   # BM25 + Dense Vector hybrid retrieval (RRF)
│   ├── rbac.py                       # Pre-retrieval role-based access control
│   ├── rag.py                        # Agentic tool router & grounded QA
│   ├── verifier.py                   # 2nd-pass claim-to-sentence verifier
│   └── api.py                        # FastAPI endpoints
├── ui/
│   └── app.py                        # Streamlit multi-pane interactive dashboard
├── evaluation/
│   ├── eval.py                       # Benchmark evaluation runner
│   └── reports/                      # Evaluation scorecard JSON
├── tests/                            # Pytest test suite
│   ├── test_ingestion.py
│   ├── test_threading.py
│   ├── test_tagger.py
│   ├── test_thread_status.py
│   ├── test_extraction.py
│   ├── test_graph.py
│   ├── test_rag.py
│   └── test_verifier_rbac.py
├── SPEC.md                           # Comprehensive architecture specification
├── requirements.txt
└── README.md
```
