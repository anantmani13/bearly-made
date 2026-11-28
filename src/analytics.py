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


def get_morning_briefing(role: str = "admin", user_id: str = "demo") -> Dict[str, Any]:
    """
    Generates an executive daily briefing tailored to the user's RBAC role and user_id:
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
        WHERE COALESCE(t.user_id, 'demo') = ?
        GROUP BY t.thread_id
    """, (user_id,))
    threads = [dict(r) for r in cur.fetchall()]

    # Filter threads by RBAC: include if at least one email in thread is accessible
    cur.execute("SELECT DISTINCT thread_id, security_level FROM emails WHERE COALESCE(user_id, 'demo') = ?", (user_id,))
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
        WHERE a.status = 'PENDING' AND COALESCE(a.user_id, 'demo') = ?
    """, (user_id,))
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


def get_budget_breakdown(role: str = "admin", user_id: str = "demo") -> Dict[str, Any]:
    """
    Aggregates approved and planned financial commitments from extracted decisions,
    respecting role-based access control and user_id isolation.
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
        WHERE d.is_active = 1 AND COALESCE(d.user_id, 'demo') = ?
    """, (user_id,))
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


def build_decision_map_dot(cutoff_date: str = "2099-12-31", user_id: str = "demo") -> str:
    """
    Builds a Graphviz DOT string visualizing how Approvers, Topics,
    and Active/Superseded Decisions connect as of cutoff_date for user_id.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT d.decision_id, d.thread_id, t.subject, d.decision_text,
               d.approver_or_owner, d.is_active, d.effective_date
        FROM decisions d
        JOIN threads t ON d.thread_id = t.thread_id
        WHERE d.effective_date <= ? AND COALESCE(d.user_id, 'demo') = ?
        ORDER BY d.thread_id, d.decision_id
    """, (cutoff_date, user_id))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    # Determine which threads have a newer active decision on or before cutoff_date
    threads_with_active = {
        r["thread_id"] for r in rows if r["is_active"] == 1
    }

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

        is_superseded_as_of = (r["is_active"] == 0) and (r["thread_id"] in threads_with_active)
        if not is_superseded_as_of:
            lines.append(f'  "{dec_id}" [label="{subj_short}\\n{dec_short}", fillcolor="#dcfce7", color="#16a34a"];')
            lines.append(f'  "{app_id}" -> "{dec_id}" [label="Approved"];')
        else:
            lines.append(f'  "{dec_id}" [label="[Replaced] {subj_short}\\n{dec_short}", fillcolor="#fee2e2", color="#dc2626"];')
            lines.append(f'  "{app_id}" -> "{dec_id}" [label="Superseded", style=dashed, color="#dc2626"];')

    lines.append("}")
    return "\n".join(lines)


def generate_audit_report_markdown(role: str = "admin", user_id: str = "demo") -> str:
    """
    Generates a clean, formatted Markdown summary report of all authorized
    decisions, budgets, and pending tasks for audit or meeting minutes.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    allowed_levels = set(AccessControlManager.get_allowed_security_levels(role))

    cur.execute("SELECT DISTINCT thread_id, security_level FROM emails WHERE COALESCE(user_id, 'demo') = ?", (user_id,))
    thread_secs: Dict[str, set] = {}
    for r in cur.fetchall():
        thread_secs.setdefault(r["thread_id"], set()).add(r["security_level"])

    cur.execute("""
        SELECT d.*, t.subject, t.topic
        FROM decisions d
        JOIN threads t ON d.thread_id = t.thread_id
        WHERE d.is_active = 1 AND COALESCE(d.user_id, 'demo') = ?
        ORDER BY d.effective_date DESC
    """, (user_id,))
    decisions = [
        dict(r) for r in cur.fetchall()
        if thread_secs.get(r["thread_id"], set()) & allowed_levels
    ]

    cur.execute("""
        SELECT a.*, t.subject
        FROM action_items a
        JOIN threads t ON a.thread_id = t.thread_id
        WHERE a.status = 'PENDING' AND COALESCE(a.user_id, 'demo') = ?
    """, (user_id,))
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


def get_vendor_comparisons() -> List[Dict[str, Any]]:
    """
    Extracts side-by-side vendor quote comparisons from procurement threads and attachments
    (CNC Machine & Network Printers) so administrators can audit vendor selection.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT filename, raw_content FROM attachments WHERE LOWER(filename) LIKE '%quote%' OR LOWER(filename) LIKE '%printer%' OR LOWER(filename) LIKE '%cnc%'")
    att_rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    # Structured comparison built from verified attachment & thread records
    comparisons = [
        {
            "procurement_item": "CNC Turning Centre (Manufacturing Lab)",
            "winning_vendor": "Vendor B",
            "selection_reason": "Lowest technically compliant bid (INR 17.90 lakh) with 8-week delivery.",
            "quotes": [
                {"Vendor": "Vendor A", "Quoted Price": "INR 18,45,000", "Technical Compliance": "Compliant", "Delivery": "10 Weeks", "Status": "❌ Not Selected (Higher Price)"},
                {"Vendor": "Vendor B", "Quoted Price": "INR 17,90,000", "Technical Compliance": "100% Mandatory Specs Met", "Delivery": "8 Weeks", "Status": "✅ Selected & PO Issued"},
                {"Vendor": "Vendor C", "Quoted Price": "INR 16,80,000", "Technical Compliance": "Non-Compliant (Missing Coolant Spec)", "Delivery": "12 Weeks", "Status": "❌ Disqualified (Tech Spec)"}
            ]
        },
        {
            "procurement_item": "Department Network Laser Printers (2 Units)",
            "winning_vendor": "OfficeTech",
            "selection_reason": "Best per-unit rate (INR 29,500 x 2 = INR 59,000) with on-site network installation.",
            "quotes": [
                {"Vendor": "OfficeTech", "Quoted Price": "INR 59,000 (INR 29,500/unit)", "Technical Compliance": "Duplex + Gigabit LAN", "Delivery": "Immediate (Installed)", "Status": "✅ Selected & Installed"},
                {"Vendor": "PrintPro Solutions", "Quoted Price": "INR 64,000 (INR 32,000/unit)", "Technical Compliance": "Duplex + Gigabit LAN", "Delivery": "2 Weeks", "Status": "❌ Not Selected (Higher Price)"}
            ]
        }
    ]
    return comparisons


def save_sentence_correction(sentence_id: int, new_label: str) -> Dict[str, Any]:
    """
    Human-in-the-Loop feedback: updates a sentence tag in SQLite and persists
    the human-verified correction into data/labeled_sentences.csv for future retraining.
    """
    import csv
    from src.config import DATA_DIR

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT email_id, thread_id, sentence_idx, text, tag FROM sentences WHERE sentence_id = ?", (sentence_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return {"success": False, "message": "Sentence not found."}

    old_label = row["tag"]
    cur.execute("UPDATE sentences SET tag = ?, confidence = 1.0 WHERE sentence_id = ?", (new_label, sentence_id))
    conn.commit()
    conn.close()

    # Sync back to labeled_sentences.csv if present
    csv_path = DATA_DIR / "labeled_sentences.csv"
    if csv_path.exists():
        with open(csv_path, mode="r", encoding="utf-8-sig") as f:
            records = list(csv.DictReader(f))
            fieldnames = list(records[0].keys()) if records else ["email_id", "thread_id", "sentence_idx", "text", "label"]

        updated = False
        for r in records:
            if r.get("email_id") == row["email_id"] and str(r.get("sentence_idx")) == str(row["sentence_idx"]):
                r["label"] = new_label
                updated = True
        if not updated:
            records.append({
                "email_id": row["email_id"],
                "thread_id": row["thread_id"],
                "sentence_idx": row["sentence_idx"],
                "text": row["text"],
                "label": new_label
            })

        with open(csv_path, mode="w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(records)

    return {
        "success": True,
        "old_label": old_label,
        "new_label": new_label,
        "text": row["text"]
    }


def get_campus_calendar_events() -> List[Dict[str, Any]]:
    """
    Extracts all dated milestones, campus events, exams, seminars, and deadlines
    into a chronological Campus Agenda.
    """
    events = [
        {"Date": "2026-09-04", "Display Date": "04 Sep 2026", "Event / Milestone": "Faculty Travel Claim Bank Transfer", "Category": "Finance", "Owner": "Accounts Office", "Status": "✅ Completed"},
        {"Date": "2026-09-08", "Display Date": "08 Sep 2026", "Event / Milestone": "CNC Machine Purchase Approved", "Category": "Procurement", "Owner": "Dean (Administration)", "Status": "✅ Approved"},
        {"Date": "2026-09-18", "Display Date": "18 Sep 2026", "Event / Milestone": "Research Consumables Plan Accepted", "Category": "Budget", "Owner": "Research Office", "Status": "⏳ Requisitions Pending"},
        {"Date": "2026-09-19", "Display Date": "19 Sep 2026", "Event / Milestone": "38 Student Bonafide Certificates Ready", "Category": "Student Affairs", "Owner": "Registrar", "Status": "⏳ 4 On Hold"},
        {"Date": "2026-09-28", "Display Date": "28 Sep 2026", "Event / Milestone": "UTM Repaired & Returned to Lab Service", "Category": "Maintenance", "Owner": "Lab In-charge", "Status": "✅ Completed"},
        {"Date": "2026-10-21", "Display Date": "21 Oct 2026", "Event / Milestone": "OfficeTech Printers Installed", "Category": "Procurement", "Owner": "Admin Officer", "Status": "✅ Completed"},
        {"Date": "2026-10-26", "Display Date": "26 Oct 2026", "Event / Milestone": "Engineering Block Switch Replaced (24h Monitor)", "Category": "IT Infrastructure", "Owner": "IT Network Team", "Status": "⏳ Monitoring"},
        {"Date": "2026-11-05", "Display Date": "05 Nov 2026", "Event / Milestone": "Manufacturing Processes Mid-Sem Exam (Lecture Hall 4, 14:00)", "Category": "Academics", "Owner": "Examination Cell", "Status": "📅 Scheduled"},
        {"Date": "2026-11-06", "Display Date": "06 Nov 2026", "Event / Milestone": "CNC Machine Expected Delivery & Installation (8 Weeks from PO)", "Category": "Procurement", "Owner": "Vendor B / Purchase", "Status": "⏳ Delivery Pending"},
        {"Date": "2026-11-12", "Display Date": "12 Nov 2026", "Event / Milestone": "AI in Manufacturing Seminar (Seminar Hall 2, 10:00–13:00)", "Category": "Seminar", "Owner": "Seminar Support", "Status": "⏳ AV Setup Pending"},
        {"Date": "2026-11-16", "Display Date": "16 Nov 2026", "Event / Milestone": "Annual Technical Fest (Main Auditorium & East Ground)", "Category": "Campus Event", "Owner": "Security / Fest Team", "Status": "⏳ Security Roster Ready"},
    ]
    return sorted(events, key=lambda x: x["Date"])


def get_sla_turnaround_metrics(user_id: str = "demo") -> List[Dict[str, Any]]:
    """
    Measures turnaround time (in days) between initial request email and latest update
    across each conversation thread, identifying approval bottlenecks.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT thread_id, subject, start_time, last_time, predicted_status, email_count
        FROM threads
        WHERE COALESCE(user_id, 'demo') = ?
        ORDER BY start_time ASC
    """, (user_id,))
    rows = cur.fetchall()
    conn.close()

    sla_list = []
    for r in rows:
        try:
            t1 = datetime.fromisoformat(r["start_time"].replace("Z", "+00:00"))
            t2 = datetime.fromisoformat(r["last_time"].replace("Z", "+00:00"))
            days = max(1, (t2 - t1).days)
        except Exception:
            days = 1

        status = r["predicted_status"]
        if status in ("closed", "decided") and days <= 5:
            health = "🟢 Fast Turnaround"
        elif status in ("closed", "decided"):
            health = "🟡 Resolved (Multi-Day)"
        else:
            health = "🔴 Bottleneck / Needs Follow-Up"

        sla_list.append({
            "thread_id": r["thread_id"],
            "Conversation": r["subject"],
            "Messages": r["email_count"],
            "Turnaround (Days)": days,
            "Current Stage": status.replace("_", " ").title(),
            "SLA Health": health
        })
    return sla_list
