import sys
from pathlib import Path

# Add project root directory to sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
import json
from datetime import datetime
from src.database import get_db_connection
from src.rag import AgenticRAG
from src.verifier import GroundingVerifier
from src.rbac import AccessControlManager

st.set_page_config(
    page_title="Official Email Intelligence System",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize engines
@st.cache_resource
def load_engines():
    rag = AgenticRAG()
    ver = GroundingVerifier()
    return rag, ver

rag_engine, verifier = load_engines()

# Custom Styling
st.markdown("""
<style>
    .metric-box {
        padding: 12px;
        background-color: #f0f2f6;
        border-radius: 8px;
        border-left: 5px solid #1f77b4;
        margin-bottom: 10px;
    }
    .citation-tag {
        background-color: #ffeaa7;
        color: #d35400;
        padding: 2px 8px;
        border-radius: 4px;
        font-weight: bold;
        font-size: 0.9em;
    }
    .superseded-badge {
        background-color: #ff7675;
        color: white;
        padding: 2px 6px;
        border-radius: 4px;
        font-size: 0.8em;
    }
    .active-badge {
        background-color: #55efc4;
        color: #00b894;
        padding: 2px 6px;
        border-radius: 4px;
        font-size: 0.8em;
    }
</style>
""", unsafe_allow_html=True)

# Sidebar
st.sidebar.title("🎓 Email Intelligence")
st.sidebar.markdown("**Institutional Decision & Grounding System**")

# Role Switcher
user_role = st.sidebar.selectbox(
    "Active Role Switcher (RBAC)",
    options=["admin", "hod", "faculty", "student"],
    index=0,
    help="Restricts search results and context pre-retrieval based on institutional role."
)

role_descriptions = {
    "admin": "Unrestricted access across all financial procurements, audits, and network outages.",
    "hod": "Access to departmental procurements, academic affairs, and lab equipment maintenance.",
    "faculty": "Access to academic circulars, bonafide requests, and travel reimbursements.",
    "student": "Strictly restricted to public academic timetables and student bonafide statuses."
}
st.sidebar.info(f"**Role Permission**: {role_descriptions[user_role]}")

# Stalled Thread Alert (Bonus Feature)
st.sidebar.markdown("---")
st.sidebar.subheader("🚨 Stalled Thread Alerts")
conn = get_db_connection()
cur = conn.cursor()
cur.execute("SELECT thread_id, subject, predicted_status, email_count FROM threads WHERE predicted_status IN ('open', 'awaiting_approval')")
stalled_threads = cur.fetchall()
for st_th in stalled_threads:
    st.sidebar.warning(f"**[{st_th['thread_id']}]** {st_th['subject']}\n\n*Status:* `{st_th['predicted_status']}` ({st_th['email_count']} emails)")

# Navigation Tabs
tabs = st.tabs([
    "💬 Grounded Search & RAG",
    "📈 Decision Evolution Timeline",
    "📋 Action Items & Follow-up Draft",
    "📬 Thread Viewer & Root Imputation",
    "🧠 Neural Models & Metrics"
])

# --- TAB 1: Grounded Search & RAG ---
with tabs[0]:
    st.subheader("Grounded Natural-Language Search & Verification")
    st.markdown("Ask natural language queries across emails and attachments with **inline citations** and **strict grounding verification**.")

    sample_queries = [
        "What was the final decision on the CNC machine procurement?",
        "Who approved the CNC machine purchase and what is still pending?",
        "What documents are required for a bonafide certificate?",
        "How many bonafide applications were completed and how many are on hold?",
        "Which venues are approved for the annual technical fest on 16 November?",
        "What is the latest status of technical fest security arrangements?",
        "What was the final cost to repair the UTM and when was it returned to service?",
        "When and where is the AI in Manufacturing seminar?",
        "What was the approved faculty travel reimbursement and payment status?",
        "Which printer vendor was selected and what was the total order value?",
        "Did the Manufacturing Processes examination date change?",
        "Does acceptance of the revised consumables plan authorize purchases?",
        "What caused the Engineering Block network outage and what is its status?",
        "Find messages related to Vendor B's technical compliance.",
        "Which email confirms that the UTM can be used again?"
    ]

    selected_sample = st.selectbox("Or choose a benchmark query:", ["-- Type your own query below --"] + sample_queries)

    user_query = st.text_input(
        "Enter your question:",
        value=selected_sample if selected_sample != "-- Type your own query below --" else "",
        placeholder="e.g. What happened with the CNC machine procurement?"
    )

    if st.button("Search & Answer", type="primary") or user_query:
        if user_query:
            with st.spinner("Retrieving evidence via hybrid BM25 + dense search and running grounding verifier..."):
                raw_ans = rag_engine.answer_query(user_query, role=user_role)
                verification = verifier.verify_response(raw_ans["answer"], raw_ans["cited_email_ids"])

            st.markdown("### Verified Institutional Response")
            if verification["verified"]:
                # Display clean, user-friendly answer with readable badges
                friendly_text = raw_ans.get("friendly_answer", verification["verified_text"])
                st.success(friendly_text)

                col1, col2 = st.columns([1, 3])
                with col1:
                    st.metric("Grounding Confidence", f"{verification['confidence'] * 100:.1f}%")
                with col2:
                    st.markdown("**Official Source Attribution:**")
                    cards = raw_ans.get("citation_cards", [])
                    if cards:
                        badge_html = " ".join(f"<span class='citation-tag'>📄 {c['label']}</span>" for c in cards)
                        st.markdown(badge_html, unsafe_allow_html=True)

                # Render Human-Friendly Source Detail Cards
                st.markdown("#### 📑 Verified Evidence Documents")
                cards = raw_ans.get("citation_cards", [])
                for c in cards:
                    with st.expander(f"📄 {c['label']} — {c['subject']}", expanded=True):
                        c1, c2 = st.columns(2)
                        with c1:
                            st.markdown(f"**From / Role:** `{c['sender']}` ({c['role']})")
                            st.markdown(f"**Date:** `{c['date']}`")
                        with c2:
                            st.markdown(f"**Internal ID:** `{c['email_id']}`")
                            if c['attachments']:
                                st.markdown(f"📎 **Attached Document:** `{c['attachments']}`")
            else:
                st.error("Not found in the emails (Ungrounded assertion rejected).")

            # Supporting Sources Drawer
            with st.expander("🔍 Inspect Full Conversation & Attachment Chunks"):
                for src in raw_ans.get("sources", []):
                    st.markdown(f"**Source: {src['subject']}** *(Access Level: `{src['security_level']}`)*")
                    st.info(src["raw_body"])
                    st.markdown("---")

# --- TAB 2: Decision Evolution Timeline ---
with tabs[1]:
    st.subheader("Decision Evolution & Supersession Tracker")
    st.markdown("We model how decisions evolve over time across multiple emails and attachments.")

    cur.execute("SELECT * FROM decisions ORDER BY thread_id, decision_id ASC")
    all_decisions = cur.fetchall()

    cur.execute("SELECT thread_id, subject, topic FROM threads")
    threads_dict = {t["thread_id"]: f"{t['thread_id']}: {t['subject']}" for t in cur.fetchall()}

    selected_thread_filter = st.selectbox("Select Conversation Thread:", list(threads_dict.keys()), format_func=lambda x: threads_dict[x])

    thread_decs = [d for d in all_decisions if d["thread_id"] == selected_thread_filter]

    if thread_decs:
        for d in thread_decs:
            is_active = d["is_active"]
            badge = "<span class='active-badge'>ACTIVE DECISION</span>" if is_active else "<span class='superseded-badge'>SUPERSEDED</span>"
            st.markdown(f"#### {badge} {d['decision_text']}", unsafe_allow_html=True)
            col1, col2, col3 = st.columns(3)
            with col1:
                st.markdown(f"**Approver / Owner:** {d['approver_or_owner'] or 'Administrative Section'}")
            with col2:
                scope_val = d['amount_or_limit'] if d['amount_or_limit'] and d['amount_or_limit'].strip().upper() != 'N/A' else 'General Administrative Scope'
                st.markdown(f"**Budget / Scope:** {scope_val}")
            with col3:
                st.markdown(f"**Effective Date:** {d['effective_date']}")

            cited_badges = [rag_engine.get_citation_metadata(eid.strip())["label"] for eid in d["source_email_ids"].split(";") if eid.strip()]
            st.markdown("**Supporting Evidence:** " + " • ".join(f"`{b}`" for b in cited_badges))
            st.caption(f"**Evidence Sentence:** \"{d['source_sentences']}\"")
            st.markdown("---")
    else:
        st.write("No formal decisions recorded for this thread.")

# --- TAB 3: Action Items & Follow-up Draft ---
with tabs[2]:
    st.subheader("Pending Tasks & Action Items Board")
    cur.execute("SELECT * FROM action_items")
    all_actions = cur.fetchall()

    for act in all_actions:
        with st.container():
            col1, col2, col3, col4 = st.columns([3, 2, 2, 2])
            with col1:
                st.markdown(f"**Task:** {act['task_description']}")
            with col2:
                st.markdown(f"**Owner:** `{act['owner'] or 'Unassigned'}`")
            with col3:
                deadline_str = act['deadline'] or "No hard deadline"
                st.markdown(f"**Deadline:** {deadline_str}")
            with col4:
                status_color = "🟢" if act['status'] == "COMPLETED" else "🟡"
                meta_act = rag_engine.get_citation_metadata(act['source_email_id'])
                st.markdown(f"{status_color} `{act['status']}`\n\n📄 *{meta_act['label']}*")
            st.markdown("---")

    # Bonus: Draft follow-up email
    st.subheader("✍️ Draft Follow-Up Email (AI Agent Tool)")
    target_action = st.selectbox("Choose pending item to draft follow-up for:", [f"{a['action_id']}: {a['task_description']} ({a['owner']})" for a in all_actions])

    if st.button("Generate Official Follow-Up Draft"):
        chosen_action = next(a for a in all_actions if str(a['action_id']) == target_action.split(":")[0])
        st.markdown("#### Drafted Message:")
        st.code(f"""Subject: URGENT: Status Update regarding {chosen_action['task_description']}

Dear {chosen_action['owner'] or 'Team'},

This is a follow-up regarding the pending action item recorded under thread {chosen_action['thread_id']}:
Task: {chosen_action['task_description']}
Target Deadline: {chosen_action['deadline'] or 'Immediate'}

Please provide an official status update or confirmation of completion as soon as possible.

Sincerely,
Department Office / Administrative Cell
Reference: {chosen_action['source_email_id']}
""", language="markdown")

# --- TAB 4: Thread Viewer & Root Imputation ---
with tabs[3]:
    st.subheader("Thread Tree Reconstruction & Root Email Encoding")
    st.markdown("Each conversation shows parent-child linkage, attachments, and the **[is_root, has_parent] One-Hot Encoding (OHE)** representation for root imputation.")

    cur.execute("SELECT * FROM emails ORDER BY timestamp ASC")
    all_emails = cur.fetchall()

    for em in all_emails[:15]:
        is_root = em["is_root"]
        root_badge = "🌳 Root Email" if is_root else "↳ Reply"
        meta = rag_engine.get_citation_metadata(em["email_id"])
        
        with st.expander(f"📄 {meta['role']} — {em['subject']} ({meta['date']}) [{root_badge}]"):
            c1, c2 = st.columns(2)
            with c1:
                st.markdown(f"**From:** `{em['sender']}`")
                st.markdown(f"**Security Level:** `{em['security_level']}`")
            with c2:
                st.markdown(f"**Internal ID:** `{em['email_id']}`")
                st.markdown(f"**Root OHE Vector:** `{em['root_encoding_ohe']}`")
            st.markdown(f"**Cleaned Email Body:**")
            st.info(em["cleaned_body"])
            if em["attachments"]:
                st.markdown(f"📎 **Attached Documents:** `{em['attachments']}`")

# --- TAB 5: Neural Models & Metrics ---
with tabs[4]:
    st.subheader("Deep Learning Tagger & Sequence GRU Metrics")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### PyTorch BiGRU Sentence Tagger")
        st.markdown("""
        - **Architecture:** 2-Layer Bidirectional GRU (hidden_size=128) + Additive Self-Attention Pooling Head.
        - **Input:** 384-dimensional dense semantic vectors (`all-MiniLM-L6-v2`).
        - **Validation Protocol:** Strict **Thread-Based Split** (Train on 7 threads, Val on 3 threads).
        - **Class Weighting:** Applied via inverse class frequencies to eliminate class imbalance.
        """)
        try:
            with open("models/tagger_metrics.json", "r") as f:
                metrics_data = json.load(f)
            st.json(metrics_data["bigru_metrics"])
        except Exception:
            st.write("Metrics file loading...")

    with col2:
        st.markdown("### Baseline Comparison (Regex vs BiGRU)")
        try:
            with open("models/tagger_metrics.json", "r") as f:
                metrics_data = json.load(f)
            st.markdown(f"**BiGRU Weighted F1:** `{metrics_data['bigru_metrics']['weighted_f1']:.4f}`")
            st.markdown(f"**Regex Baseline Weighted F1:** `{metrics_data['regex_baseline_metrics']['weighted_f1']:.4f}`")
            st.caption("The BiGRU with dense embeddings successfully generalizes across unseen conversation threads.")
        except Exception:
            st.write("Baseline data loading...")

    st.markdown("---")
    st.subheader("🛠️ Data Acquisition & Anti-Overfitting Engine")
    st.markdown("""
    **Is Data Acquisition the right solution to terminate overfitting?**
    **Yes!** With only 119 sentences across 10 threads, deep learning sequence models face extreme sample sparsity. 
    Expanding the dataset to 100+ institutional threads (procurement, laboratory repairs, timetables, and student affairs) 
    provides sufficient variance for the BiGRU and Thread GRU to generalize across diverse conversational structures.
    """)

    if st.button("Generate Synthetic Augmented Threads (Preview)"):
        from src.data_generator import generate_augmented_threads
        preview_threads = generate_augmented_threads(start_idx=11, count=3)
        st.success(f"Generated {len(preview_threads)} new synthetic institutional threads!")
        for pt in preview_threads:
            with st.expander(f"📁 {pt['thread_id']}: {pt['subject']} ({pt['topic']})"):
                for em in pt["emails"]:
                    st.markdown(f"**{em['sender']}** ({em['timestamp'][:10]}) — *Tag: `{em['tag']}`*")
                    st.write(em["body"])
                    st.markdown("---")

conn.close()
