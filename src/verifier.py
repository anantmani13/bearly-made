import re
from typing import List, Dict, Any, Tuple
from src.database import get_db_connection

class GroundingVerifier:
    """
    Second-pass verification engine that audits every claim in a generated response
    against its cited email sentences to eliminate hallucinations.
    """

    def __init__(self, db_conn=None):
        self.conn = db_conn or get_db_connection()

    def get_email_sentences(self, email_ids: List[str]) -> Dict[str, List[str]]:
        """Retrieves raw sentences for given email IDs from the database."""
        if not email_ids:
            return {}
        conn = get_db_connection()
        cur = conn.cursor()
        placeholders = ",".join("?" for _ in email_ids)
        cur.execute(f"SELECT email_id, text FROM sentences WHERE email_id IN ({placeholders})", email_ids)
        mapping = {}
        for r in cur.fetchall():
            mapping.setdefault(r["email_id"], []).append(r["text"])
        conn.close()
        return mapping

    def verify_response(self, response_text: str, cited_email_ids: List[str]) -> Dict[str, Any]:
        """
        Parses response into individual claims, verifies overlap against cited emails,
        and computes verification confidence.
        """
        if not cited_email_ids:
            return {
                "verified": False,
                "verified_text": "Not found in the emails.",
                "confidence": 0.0,
                "unsupported_claims": ["No citations provided."]
            }

        sentences_map = self.get_email_sentences(cited_email_ids)
        all_evidence_words = set()
        for e_id, s_list in sentences_map.items():
            for s in s_list:
                all_evidence_words.update(re.findall(r"\b\w{3,}\b", s.lower()))

        # Split response into statements
        claims = [c.strip() for c in re.split(r'(?<=[.!?])\s+', response_text) if len(c.strip()) > 5]
        if not claims:
            return {
                "verified": True,
                "verified_text": response_text,
                "confidence": 1.0,
                "unsupported_claims": []
            }

        verified_claims = []
        unsupported = []

        for claim in claims:
            # Check overlap between claim words and evidence
            claim_words = set(re.findall(r"\b\w{3,}\b", claim.lower()))
            # Remove citation tags from words
            clean_words = {w for w in claim_words if not re.match(r"^e\d+$", w)}
            if not clean_words:
                verified_claims.append(claim)
                continue

            overlap = len(clean_words & all_evidence_words) / len(clean_words)
            if overlap >= 0.25: # At least 25% grounded overlap
                verified_claims.append(claim)
            else:
                unsupported.append(claim)

        confidence = len(verified_claims) / max(len(claims), 1)

        if confidence < 0.3:
            final_text = "Not found in the emails."
            is_verified = False
        else:
            final_text = " ".join(verified_claims)
            is_verified = True

        return {
            "verified": is_verified,
            "verified_text": final_text,
            "confidence": round(confidence, 3),
            "unsupported_claims": unsupported,
            "total_claims": len(claims),
            "verified_claims_count": len(verified_claims)
        }
