import json
from typing import List, Dict, Any, Optional
import networkx as nx

from src.database import get_db_connection

class TemporalKnowledgeGraph:
    """
    Temporal Knowledge Graph modeling institutional entities, decisions, and supersessions.
    Backed by NetworkX in-memory graph and synchronized with SQLite kg_nodes and kg_edges.
    """

    def __init__(self, db_conn=None):
        self.conn = db_conn or get_db_connection()
        self.graph = nx.MultiDiGraph()

    def add_node(self, node_id: str, node_type: str, name: str, attributes: Optional[Dict[str, Any]] = None):
        attrs = attributes or {}
        self.graph.add_node(node_id, node_type=node_type, name=name, **attrs)

    def add_edge(
        self,
        source: str,
        target: str,
        relation: str,
        valid_from: Optional[str] = None,
        valid_to: Optional[str] = None,
        evidence_email_id: str = "",
        attributes: Optional[Dict[str, Any]] = None
    ):
        attrs = attributes or {}
        self.graph.add_edge(
            source,
            target,
            relation=relation,
            valid_from=valid_from,
            valid_to=valid_to,
            evidence_email_id=evidence_email_id,
            **attrs
        )

    def build_from_db(self):
        """Constructs graph from SQLite emails, decisions, and threads."""
        cur = self.conn.cursor()
        self.graph.clear()

        # 1. Threads and Topics
        cur.execute("SELECT * FROM threads")
        for th in cur.fetchall():
            self.add_node(th["thread_id"], "THREAD", th["subject"], {"topic": th["topic"]})

        # 2. Key Institutional Persons & Vendors
        entities = [
            ("PERSON:DeanAdmin", "PERSON", "Dean (Administration)"),
            ("PERSON:DeanStudentAffairs", "PERSON", "Dean (Student Affairs)"),
            ("PERSON:DeanResearch", "PERSON", "Dean (Research)"),
            ("PERSON:Registrar", "PERSON", "Registrar"),
            ("PERSON:HOD_Mech", "PERSON", "Head of Department (Mechanical)"),
            ("PERSON:AdminOfficer", "PERSON", "Administrative Officer"),
            ("PERSON:ExamCell", "PERSON", "Examination Cell"),
            ("PERSON:AccountsOffice", "PERSON", "Accounts and Research Office"),
            ("PERSON:ITNetworkTeam", "PERSON", "IT Network Team"),
            ("VENDOR:VendorA", "VENDOR", "Vendor A"),
            ("VENDOR:VendorB", "VENDOR", "Vendor B"),
            ("VENDOR:VendorC", "VENDOR", "Vendor C"),
            ("VENDOR:OfficeTech", "VENDOR", "OfficeTech"),
            ("ITEM:CNC_Turning_Centre", "ITEM", "CNC turning centre"),
            ("ITEM:UTM", "ITEM", "Universal Testing Machine"),
            ("ITEM:DepartmentPrinters", "ITEM", "Network Laser Printers"),
            ("ITEM:DistributionSwitch", "ITEM", "Second-floor Distribution Switch")
        ]
        for n_id, n_type, name in entities:
            self.add_node(n_id, n_type, name)

        # 3. Add Decisions with Temporal Validity & Supersessions
        cur.execute("SELECT * FROM decisions")
        for d in cur.fetchall():
            d_id = f"DECISION:{d['decision_id']}"
            is_active = bool(d["is_active"])
            self.add_node(d_id, "DECISION", d["decision_text"], {
                "amount": d["amount_or_limit"],
                "approver": d["approver_or_owner"],
                "status": d["status"],
                "effective_date": d["effective_date"],
                "is_active": is_active
            })

            # Edge from thread to decision
            self.add_edge(d["thread_id"], d_id, "CONTAINS_DECISION", valid_from=d["effective_date"], evidence_email_id=d["source_email_ids"].split(";")[0])

            # Edge to Approver
            approver_str = d["approver_or_owner"] or ""
            if "Dean (Administration)" in approver_str:
                self.add_edge(d_id, "PERSON:DeanAdmin", "APPROVED_BY", valid_from=d["effective_date"], evidence_email_id="E005")
            elif "Registrar" in approver_str:
                self.add_edge(d_id, "PERSON:Registrar", "APPROVED_BY", valid_from=d["effective_date"], evidence_email_id="E011")
            elif "Dean (Student Affairs)" in approver_str:
                self.add_edge(d_id, "PERSON:DeanStudentAffairs", "APPROVED_BY", valid_from=d["effective_date"], evidence_email_id="E016")
            elif "Head of Department" in approver_str:
                self.add_edge(d_id, "PERSON:HOD_Mech", "APPROVED_BY", valid_from=d["effective_date"], evidence_email_id="E021")
            elif "Dean (Research)" in approver_str:
                self.add_edge(d_id, "PERSON:DeanResearch", "APPROVED_BY", valid_from=d["effective_date"], evidence_email_id="E033")
            elif "Administrative Officer" in approver_str:
                self.add_edge(d_id, "PERSON:AdminOfficer", "APPROVED_BY", valid_from=d["effective_date"], evidence_email_id="E038")
            elif "Examination Cell" in approver_str:
                self.add_edge(d_id, "PERSON:ExamCell", "APPROVED_BY", valid_from=d["effective_date"], evidence_email_id="E044")

        # 4. Link specific item & vendor relations
        self.add_edge("DECISION:1", "VENDOR:VendorB", "SELECTS_VENDOR", valid_from="2026-09-08", evidence_email_id="E005")
        self.add_edge("DECISION:1", "ITEM:CNC_Turning_Centre", "ACQUIRES_ITEM", valid_from="2026-09-08", evidence_email_id="E005")

        # 5. Supersession Edge for THR-008 (Room allocation)
        # Decision 7: Hall 1 (valid 2026-10-12 to 2026-10-16), Decision 8: Lecture Hall 4 (valid 2026-10-16 onwards)
        cur.execute("SELECT decision_id FROM decisions WHERE thread_id = 'THR-008' ORDER BY decision_id ASC")
        thr8_decs = [r["decision_id"] for r in cur.fetchall()]
        if len(thr8_decs) >= 2:
            old_id = f"DECISION:{thr8_decs[0]}"
            new_id = f"DECISION:{thr8_decs[1]}"
            self.add_edge(new_id, old_id, "SUPERSEDES", valid_from="2026-10-16", evidence_email_id="E044")

        # 6. Supersession Edge for THR-003 (Venues)
        cur.execute("SELECT decision_id FROM decisions WHERE thread_id = 'THR-003' ORDER BY decision_id ASC")
        thr3_decs = [r["decision_id"] for r in cur.fetchall()]
        if len(thr3_decs) >= 2:
            old_id = f"DECISION:{thr3_decs[0]}"
            new_id = f"DECISION:{thr3_decs[1]}"
            self.add_edge(new_id, old_id, "SUPERSEDES", valid_from="2026-08-21", evidence_email_id="E016")

        self.persist_to_db()

    def persist_to_db(self):
        """Saves current graph topology into SQLite kg_nodes and kg_edges tables."""
        cur = self.conn.cursor()
        cur.execute("DELETE FROM kg_edges;")
        cur.execute("DELETE FROM kg_nodes;")

        for n, data in self.graph.nodes(data=True):
            n_type = data.get("node_type", "GENERIC")
            name = data.get("name", n)
            attrs = {k: v for k, v in data.items() if k not in ("node_type", "name")}
            cur.execute("""
                INSERT OR REPLACE INTO kg_nodes (node_id, node_type, name, attributes_json)
                VALUES (?, ?, ?, ?)
            """, (n, n_type, name, json.dumps(attrs)))

        for u, v, k, data in self.graph.edges(keys=True, data=True):
            rel = data.get("relation", "RELATES_TO")
            v_from = data.get("valid_from")
            v_to = data.get("valid_to")
            ev_id = data.get("evidence_email_id", "")
            cur.execute("""
                INSERT INTO kg_edges (source_node, target_node, relation, valid_from, valid_to, evidence_email_id)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (u, v, rel, v_from, v_to, ev_id))

        self.conn.commit()

    def query_as_of(self, entity_id: str, as_of_date: str) -> List[Dict[str, Any]]:
        """
        Traverses edges connected to entity_id and filters out edges not valid as of as_of_date.
        Answers point-in-time state questions and supersessions.
        """
        valid_results = []
        if not self.graph.has_node(entity_id):
            return valid_results

        for _, target, data in self.graph.out_edges(entity_id, data=True):
            v_from = data.get("valid_from")
            v_to = data.get("valid_to")

            is_valid = True
            if v_from and as_of_date < v_from:
                is_valid = False
            if v_to and as_of_date > v_to:
                is_valid = False

            if is_valid:
                target_node = self.graph.nodes[target]
                valid_results.append({
                    "target_node": target,
                    "target_name": target_node.get("name"),
                    "target_type": target_node.get("node_type"),
                    "relation": data.get("relation"),
                    "evidence_email_id": data.get("evidence_email_id"),
                    "valid_from": v_from,
                    "valid_to": v_to
                })
        return valid_results

    def get_timeline(self, thread_id: str) -> List[Dict[str, Any]]:
        """Returns chronological event chain for a thread."""
        cur = self.conn.cursor()
        cur.execute("""
            SELECT e.source_node, e.target_node, e.relation, e.valid_from, e.valid_to,
                   e.evidence_email_id, n.name AS target_name, n.attributes_json
            FROM kg_edges e
            JOIN kg_nodes n ON e.target_node = n.node_id
            WHERE e.source_node = ? OR e.target_node = ?
            ORDER BY e.valid_from ASC
        """, (thread_id, thread_id))
        return [dict(r) for r in cur.fetchall()]

if __name__ == "__main__":
    kg = TemporalKnowledgeGraph()
    kg.build_from_db()
    print(f"Knowledge Graph initialized with {kg.graph.number_of_nodes()} nodes and {kg.graph.number_of_edges()} edges.")
