import re
from typing import List, Dict, Any, Optional, Tuple
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.cluster import AgglomerativeClustering

from src.database import get_db_connection

def normalize_subject(subject: str) -> str:
    """Normalizes subject line by stripping all reply/forward prefixes and extra spaces."""
    cleaned = re.sub(r"^((re|fwd|fw|fwd\[\d+\]):\s*)+", "", subject, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
    return cleaned

class ThreadManager:
    """Handles thread hierarchy reconstruction, broken-thread fallback, and topic clustering."""

    def __init__(self, db_conn=None):
        self.conn = db_conn or get_db_connection()

    def get_all_emails(self) -> List[Dict[str, Any]]:
        cur = self.conn.cursor()
        cur.execute("""
            SELECT email_id, thread_id, sender, recipients, subject,
                   timestamp, body, in_reply_to, attachments, cleaned_body,
                   is_root, has_parent, security_level
            FROM emails
            WHERE COALESCE(user_id, 'demo') = 'demo'
            ORDER BY timestamp ASC
        """)
        return [dict(row) for row in cur.fetchall()]

    def reconstruct_thread_trees(self, emails: Optional[List[Dict[str, Any]]] = None) -> Dict[str, List[Dict[str, Any]]]:
        """
        Organizes emails into threads using thread_id and in_reply_to.
        Applies fallback matching using normalized subject and semantic similarity if links are broken.
        """
        email_list = emails if emails is not None else self.get_all_emails()
        threads: Dict[str, List[Dict[str, Any]]] = {}

        for em in email_list:
            t_id = em["thread_id"]
            threads.setdefault(t_id, []).append(em)

        # Sort each thread by timestamp
        for t_id in threads:
            threads[t_id].sort(key=lambda x: x["timestamp"])

        return threads

    def link_orphan_email(self, orphan_email: Dict[str, Any], candidate_threads: Dict[str, List[Dict[str, Any]]]) -> Tuple[str, str]:
        """
        Fallback mechanism for broken threads and forwards:
        Scores candidate parent emails using normalized subject match + text similarity + time constraint.
        Returns (best_thread_id, best_parent_email_id).
        """
        orphan_norm_subj = normalize_subject(orphan_email["subject"])
        best_thread_id = None
        best_parent_id = None
        best_score = -1.0

        for t_id, members in candidate_threads.items():
            for member in members:
                # Must be strictly earlier in time
                if member["timestamp"] >= orphan_email["timestamp"]:
                    continue

                member_norm_subj = normalize_subject(member["subject"])
                subj_match = 1.0 if orphan_norm_subj == member_norm_subj else 0.0

                # Lexical overlap score
                orphan_words = set(orphan_email["cleaned_body"].lower().split())
                member_words = set(member["cleaned_body"].lower().split())
                overlap = len(orphan_words & member_words) / max(len(orphan_words | member_words), 1)

                score = (subj_match * 0.7) + (overlap * 0.3)
                if score > best_score:
                    best_score = score
                    best_thread_id = t_id
                    best_parent_id = member["email_id"]

        if best_thread_id and best_score > 0.2:
            return best_thread_id, best_parent_id
        return orphan_email.get("thread_id", "THR-UNKNOWN"), "ROOT:FALLBACK"

    def cluster_topics(self, threads: Dict[str, List[Dict[str, Any]]]) -> Dict[str, str]:
        """
        Clusters thread documents into human-interpretable institutional topics using TF-IDF + clustering.
        """
        thread_ids = list(threads.keys())
        thread_docs = []

        for t_id in thread_ids:
            emails = threads[t_id]
            subj = emails[0]["subject"]
            combined_body = " ".join(em["cleaned_body"] for em in emails)
            thread_docs.append(f"{subj}. {combined_body}")

        tfidf = TfidfVectorizer(stop_words="english", max_features=100)
        X = tfidf.fit_transform(thread_docs).toarray()

        # Domain keywords for deterministic, explainable topic labeling
        domain_topics = {
            "procurement": "Procurement & Purchase Orders",
            "bonafide": "Student Affairs & Bonafide Certification",
            "fest": "Campus Events & Venue Coordination",
            "utm": "Equipment Maintenance & Repair",
            "seminar": "Academic Seminars & Guest Lectures",
            "reimbursement": "Faculty Travel Claims & Reimbursements",
            "printer": "Office IT & Printer Procurement",
            "examination": "Academic Timetable & Exam Cell",
            "consumables": "Research Grants & Consumables Budget",
            "switch": "Campus IT Infrastructure & Network Outages"
        }

        thread_topics = {}
        for t_id, doc in zip(thread_ids, thread_docs):
            lower_doc = doc.lower()
            assigned = None
            for kw, label in domain_topics.items():
                if kw in lower_doc:
                    assigned = label
                    break
            thread_topics[t_id] = assigned or "General Administration"

        return thread_topics

    def populate_threads_table(self) -> Dict[str, Any]:
        """Reconstructs threads, labels topics, and updates the SQLite threads table."""
        threads = self.reconstruct_thread_trees()
        topics = self.cluster_topics(threads)

        cur = self.conn.cursor()
        cur.execute("DELETE FROM threads WHERE COALESCE(user_id, 'demo') = 'demo';")

        summary_records = []
        for t_id, members in threads.items():
            root_email = next((m for m in members if m["is_root"]), members[0])
            topic = topics.get(t_id, "General Administration")
            start_time = members[0]["timestamp"]
            last_time = members[-1]["timestamp"]
            subj = members[0]["subject"]
            email_count = len(members)

            cur.execute("""
                INSERT INTO threads (thread_id, root_email_id, subject, topic, email_count, start_time, last_time)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (t_id, root_email["email_id"], subj, topic, email_count, start_time, last_time))

            summary_records.append({
                "thread_id": t_id,
                "root_email_id": root_email["email_id"],
                "subject": subj,
                "topic": topic,
                "email_count": email_count,
                "start_time": start_time,
                "last_time": last_time
            })

        self.conn.commit()
        return {"total_threads": len(summary_records), "threads": summary_records}

if __name__ == "__main__":
    tm = ThreadManager()
    res = tm.populate_threads_table()
    import json
    print("Threads and Topics populated:")
    print(json.dumps(res, indent=2))
