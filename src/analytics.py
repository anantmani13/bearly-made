import html
import re
from datetime import datetime
from typing import List, Dict, Any
from src.database import get_db_connection
from src.rbac import AccessControlManager


def highlight_text_html(raw_text: str, highlight_sentences: List[str]) -> str:
    """
    Escapes HTML in raw_text and wraps matching key evidence sentences
    in bright yellow <mark> tags for instant visual verification.
    """
    escaped = html.escape(raw_text or "")
    for sent in highlight_sentences:
        clean_sent = (sent or "").strip()
        if len(clean_sent) < 8:
            continue
        esc_sent = html.escape(clean_sent)
        if esc_sent in escaped:
            escaped = escaped.replace(
                esc_sent,
                f'<mark style="background-color: #fef08a; color: #1f2937; padding: 2px 5px; border-radius: 4px; font-weight: 500;">{esc_sent}</mark>'
            )
    return escaped.replace("\n", "<br>")


def get_morning_briefing(role: str = "admin") -> Dict[str, Any]:
    """
    Generates an executive daily briefing tailored to the user's RBAC role:
    - Needs attention / awaiting approval
    - Pending tasks
    - Recently completed items
    """
    conn = get_db_connection()
    cur = conn.cursor()
    allowed_levels = set(AccessControlManager.get_allowed_security_levels(role))

    cur.execute("""
        SELECT t.thread_id, t.subject, t.topic, t.predicted_status, t.email_count,
               MAX(e.security_level) as max_sec
        FROM threads t
        JOIN emails e ON t.thread_id = e.thread_id
        GROUP BY t.thread_id
    """)
    threads = [dict(r) for r in cur.fetchall()]

    # Filter threads by RBAC: include if at least one email in thread is accessible
    cur.execute("SELECT DISTINCT thread_id, security_level FROM emails")
    thread_secs: Dict[str, set] = {}
    for r in cur.fetchall():
        thread_secs.setdefault(r["thread_id"], set()).add(r["security_level"])

    accessible_threads = [
        t for t in threads
        if thread_secs.get(t["thread_id"], set()) & allowed_levels
    ]
    accessible_ids = {t["thread_id"] for t in accessible_threads}

    stalled = [t for t in accessible_threads if t["predicted_status"] in ("open", "awaiting_approval")]
    completed = [t for t in accessible_threads if t["predicted_status"] in ("closed", "decided")]

    cur.execute("""
        SELECT a.*, t.subject as thread_subject
        FROM action_items a
        LEFT JOIN threads t ON a.thread_id = t.thread_id
        WHERE a.status = 'PENDING'
    """)
    pending_actions = [
        dict(r) for r in cur.fetchall()
        if r["thread_id"] in accessible_ids
    ]

    conn.close()
    return {
        "stalled": stalled,
        "pending_actions": pending_actions,
        "completed": completed,
        "accessible_count": len(accessible_threads)
    }


def get_budget_breakdown(role: str = "admin") -> Dict[str, Any]:
    """
    Aggregates approved and planned financial commitments from extracted decisions,
    respecting role-based access control.
    """
    if role.lower() == "student":
        return {"restricted": True, "items": [], "total_committed": 0, "total_planned": 0}

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT d.thread_id, t.subject, t.topic, d.decision_text, d.amount_or_limit,
               d.approver_or_owner, d.status, d.effective_date
        FROM decisions d
        JOIN threads t ON d.thread_id = t.thread_id
        WHERE d.is_active = 1
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    financial_items = []
    total_committed = 0
    total_planned = 0

    for r in rows:
        amt_str = r["amount_or_limit"] or ""
        # Match INR amounts
        if "INR" not in amt_str:
            continue
        nums = re.findall(r"[\d,]+", amt_str)
        if not nums:
            continue
        primary_val = int(nums[0].replace(",", ""))
        is_planned_only = "planned" in amt_str.lower() or "planning" in r["decision_text"].lower()
        if is_planned_only:
            total_planned += primary_val
            category = "Planned Budget"
        else:
            total_committed += primary_val
            category = "Committed / Approved"

        financial_items.append({
            "Item / Topic": r["subject"],
            "Category": category,
            "Amount (INR)": primary_val,
            "Formatted Amount": f"₹{primary_val:,}",
            "Approved / Reviewed By": r["approver_or_owner"] or "Department Office",
            "Status": r["status"].title(),
            "Date": r["effective_date"]
        })

    return {
        "restricted": False,
        "items": financial_items,
        "total_committed": total_committed,
        "total_planned": total_planned
    }


def detect_conflicts_and_clashes() -> List[Dict[str, Any]]:
    """
    Detects schedule/venue clashes, superseded plans, and budget guardrails
    across conversations so administrators can verify resolution.
    """
    conn = get_db_connection()
    cur = conn.cursor()

    conflicts = []

    # 1. Detect superseded decisions (clashes that were caught and resolved)
    cur.execute("""
        SELECT d.thread_id, t.subject, d.decision_text, d.source_sentences, d.effective_date
        FROM decisions d
        JOIN threads t ON d.thread_id = t.thread_id
        WHERE d.is_active = 0
    """)
    for row in cur.fetchall():
        # Find the replacement active decision
        cur.execute("""
            SELECT decision_text, effective_date, approver_or_owner
            FROM decisions
            WHERE thread_id = ? AND is_active = 1
            LIMIT 1
        """, (row["thread_id"],))
        replacement = cur.fetchone()
        conflicts.append({
            "title": f"Schedule / Venue Clash: {row['subject']}",
            "severity": "Resolved",
            "issue": f"Initial plan ({row['decision_text']}) had to be changed. Original note: {row['source_sentences']}",
            "resolution": replacement["decision_text"] if replacement else "Updated in later email",
            "resolved_by": replacement["approver_or_owner"] if replacement else "Department Office",
            "date": replacement["effective_date"] if replacement else row["effective_date"]
        })

    # 2. Detect budget / authorization guardrails
    cur.execute("""
        SELECT d.thread_id, t.subject, d.decision_text, d.amount_or_limit, d.approver_or_owner, d.effective_date
        FROM decisions d
        JOIN threads t ON d.thread_id = t.thread_id
        WHERE d.is_active = 1 AND LOWER(d.decision_text) LIKE '%planning only%'
    """)
    for row in cur.fetchall():
        conflicts.append({
            "title": f"Spending Guardrail: {row['subject']}",
            "severity": "Guardrail Active",
            "issue": "Budget plan acceptance does NOT authorize immediate purchasing.",
            "resolution": "Individual purchase requisitions must be submitted and approved before ordering.",
            "resolved_by": row["approver_or_owner"] or "Accounts Office",
            "date": row["effective_date"]
        })

    conn.close()
    return conflicts


def build_decision_map_dot() -> str:
    """
    Builds a Graphviz DOT string visualizing how Approvers, Topics,
    and Active/Superseded Decisions connect across the department.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT d.decision_id, d.thread_id, t.subject, d.decision_text,
               d.approver_or_owner, d.is_active
        FROM decisions d
        JOIN threads t ON d.thread_id = t.thread_id
        ORDER BY d.thread_id, d.decision_id
    """)
    rows = cur.fetchall()
    conn.close()

    lines = [
        'digraph DecisionMap {',
        '  rankdir=LR;',
        '  node [fontname="Arial", fontsize=10, style="filled,rounded", shape=box];',
        '  edge [fontname="Arial", fontsize=9, color="#64748b"];'
    ]

    approvers_added = set()
    for r in rows:
        app = (r["approver_or_owner"] or "Department Office").replace('"', "'")
        app_id = f'app_{abs(hash(app)) % 100000}'
        if app_id not in approvers_added:
            lines.append(f'  "{app_id}" [label="{app}", fillcolor="#dbeafe", color="#3b82f6"];')
            approvers_added.add(app_id)

        dec_short = r["decision_text"][:42].replace('"', "'") + ("..." if len(r["decision_text"]) > 42 else "")
        subj_short = r["subject"][:28].replace('"', "'")
        dec_id = f'dec_{r["decision_id"]}'

        if r["is_active"]:
            lines.append(f'  "{dec_id}" [label="{subj_short}\\n{dec_short}", fillcolor="#dcfce7", color="#16a34a"];')
            lines.append(f'  "{app_id}" -> "{dec_id}" [label="Approved"];')
        else:
            lines.append(f'  "{dec_id}" [label="[Replaced] {subj_short}\\n{dec_short}", fillcolor="#fee2e2", color="#dc2626"];')
            lines.append(f'  "{app_id}" -> "{dec_id}" [label="Superseded", style=dashed, color="#dc2626"];')

    lines.append("}")
    return "\n".join(lines)


def generate_audit_report_markdown(role: str = "admin") -> str:
    """
    Generates a clean, formatted Markdown summary report of all authorized
    decisions, budgets, and pending tasks for audit or meeting minutes.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    allowed_levels = set(AccessControlManager.get_allowed_security_levels(role))

    cur.execute("SELECT DISTINCT thread_id, security_level FROM emails")
    thread_secs: Dict[str, set] = {}
    for r in cur.fetchall():
        thread_secs.setdefault(r["thread_id"], set()).add(r["security_level"])

    cur.execute("""
        SELECT d.*, t.subject, t.topic
        FROM decisions d
        JOIN threads t ON d.thread_id = t.thread_id
        WHERE d.is_active = 1
        ORDER BY d.effective_date DESC
    """)
    decisions = [
        dict(r) for r in cur.fetchall()
        if thread_secs.get(r["thread_id"], set()) & allowed_levels
    ]

    cur.execute("""
        SELECT a.*, t.subject
        FROM action_items a
        JOIN threads t ON a.thread_id = t.thread_id
        WHERE a.status = 'PENDING'
    """)
    pending = [
        dict(r) for r in cur.fetchall()
        if thread_secs.get(r["thread_id"], set()) & allowed_levels
    ]
    conn.close()

    now_str = datetime.now().strftime("%d %b %Y, %H:%M")
    md = [
        "# Official Department Decision & Action Summary",
        f"**Generated On:** {now_str}  ",
        f"**Access Role:** {role.title()}",
        "",
        "---",
        "",
        "## 1. Current Active Decisions",
        ""
    ]

    for idx, d in enumerate(decisions, 1):
        scope = d["amount_or_limit"] if d["amount_or_limit"] and d["amount_or_limit"].upper() != "N/A" else "Standard Scope"
        md.append(f"### {idx}. {d['subject']} ({d['topic']})")
        md.append(f"- **Decision:** {d['decision_text']}")
        md.append(f"- **Approved / Handled By:** {d['approver_or_owner'] or 'Department Office'}")
        md.append(f"- **Budget / Scope:** {scope}")
        md.append(f"- **Effective Date:** {d['effective_date']}")
        md.append(f"- **Supporting Quote:** *\"{d['source_sentences']}\"*")
        md.append("")

    md.extend([
        "---",
        "",
        "## 2. Open & Pending Action Items",
        ""
    ])
    if pending:
        for p in pending:
            md.append(f"- **{p['task_description']}** (*{p['subject']}*) — Assigned to: **{p['owner']}** | Due: {p['deadline'] or 'As soon as possible'}")
    else:
        md.append("- No pending action items found for your access level.")

    return "\n".join(md)
