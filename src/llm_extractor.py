import os
import re
import json
import urllib.request
import urllib.error
from typing import List, Dict, Any, Optional


def _call_gemini_json(prompt: str, api_key: str) -> Optional[Dict[str, Any]]:
    """Calls Gemini 2.5 Flash REST API requesting JSON output."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json"
        }
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
    except Exception:
        return None


def _call_gemini_text(prompt: str, api_key: str) -> Optional[str]:
    """Calls Gemini 2.5 Flash REST API for grounded natural-language synthesis."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2}
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None


def extract_general_intelligence(
    subject: str,
    sender: str,
    body: str,
    tagged_sentences: List[Dict[str, Any]],
    date_str: str
) -> Dict[str, Any]:
    """
    Extracts structured decisions, amounts/scopes, approvers, and action items
    for arbitrary user emails using Gemini API (when GEMINI_API_KEY is set)
    with a deterministic BiGRU-guided fallback.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    key_sents = [s for s in tagged_sentences if s["tag"] in ("DECISION", "APPROVAL", "ACTION_ITEM", "DEADLINE", "SUPERSEDES_PREVIOUS")]

    if api_key:
        sent_summary = "\n".join(f"- [{s['tag']}] {s['text']}" for s in (key_sents or tagged_sentences[:8]))
        prompt = f"""
You are an email intelligence extractor. Analyze this email and return ONLY valid JSON with keys:
"decisions": list of {{"decision_text": str, "amount_or_limit": str, "approver_or_owner": str, "status": "APPROVED"|"COMPLETED"|"SUPERSEDED", "is_superseded": bool, "source_sentence": str}},
"actions": list of {{"task_description": str, "owner": str, "deadline": str|null, "status": "PENDING"|"COMPLETED"}}.

Subject: {subject}
Sender: {sender}
Date: {date_str}
BiGRU Highlighted Sentences:
{sent_summary}

Full Text:
{body[:2500]}
"""
        llm_res = _call_gemini_json(prompt, api_key)
        if isinstance(llm_res, dict) and ("decisions" in llm_res or "actions" in llm_res):
            return {
                "decisions": llm_res.get("decisions", []),
                "actions": llm_res.get("actions", []),
                "engine": "gemini-2.5-flash"
            }

    # Deterministic BiGRU-guided local fallback
    decisions = []
    actions = []
    amount_match = re.search(r"((?:INR|Rs\.?|₹|\$|USD)\s?[\d,]+(?:\.\d+)?(?:\s*(?:lakh|crore|k|million))?)", body, re.IGNORECASE)
    amt_str = amount_match.group(1) if amount_match else "General Correspondence"
    sender_name = sender.split("<")[0].strip() or sender.split("@")[0].replace(".", " ").title()

    dec_sents = [s["text"] for s in tagged_sentences if s["tag"] in ("DECISION", "APPROVAL", "SUPERSEDES_PREVIOUS")]
    if dec_sents:
        is_sup = any(s["tag"] == "SUPERSEDES_PREVIOUS" for s in tagged_sentences)
        decisions.append({
            "decision_text": dec_sents[0][:160],
            "amount_or_limit": amt_str,
            "approver_or_owner": sender_name,
            "status": "SUPERSEDED" if is_sup else "APPROVED",
            "is_superseded": is_sup,
            "source_sentence": " ".join(dec_sents[:2])
        })

    act_sents = [s["text"] for s in tagged_sentences if s["tag"] in ("ACTION_ITEM", "DEADLINE")]
    for act in act_sents[:2]:
        dl_match = re.search(r"\b(?:by|before|on|due)\s+([A-Za-z0-9 ,/-]{4,25})", act, re.IGNORECASE)
        actions.append({
            "task_description": act[:160],
            "owner": sender_name,
            "deadline": dl_match.group(1).strip() if dl_match else None,
            "status": "PENDING"
        })

    return {
        "decisions": decisions,
        "actions": actions,
        "engine": "bigru-local-fallback"
    }


def synthesize_user_qa(query: str, retrieved_docs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Synthesizes a grounded answer with inline [email_id] citations from a user's
    retrieved emails using Gemini API if available, or clean local sentence synthesis.
    """
    if not retrieved_docs:
        return {"answer": "Not found in the emails.", "cited_email_ids": []}

    top_docs = retrieved_docs[:4]
    cited_ids = list(dict.fromkeys(d["email_id"] for d in top_docs))
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if api_key:
        context_block = "\n\n".join(
            f"[{d['email_id']}] Subject: {d['subject']}\nBody: {d['raw_body'][:900]}"
            for d in top_docs
        )
        prompt = f"""
Answer the user's question strictly using ONLY the emails below.
Cite every factual claim inline using the exact bracketed ID like [E_USR_001].
If the emails do not contain the answer, reply exactly: "Not found in the emails."

Question: {query}

Emails:
{context_block}
"""
        ans = _call_gemini_text(prompt, api_key)
        if ans:
            found_cites = [eid for eid in cited_ids if f"[{eid}]" in ans]
            if "not found in the emails" in ans.lower():
                return {"answer": "Not found in the emails.", "cited_email_ids": []}
            return {"answer": ans, "cited_email_ids": found_cites or cited_ids[:2]}

    # Local grounded sentence synthesis
    q_words = {w for w in re.findall(r"[a-zA-Z0-9]{3,}", query.lower())}
    best_snippets = []
    used_ids = []
    for d in top_docs[:3]:
        sents = re.split(r"(?<=[.!?])\s+", d["raw_body"].strip())
        scored = sorted(
            sents,
            key=lambda s: sum(1 for w in q_words if w in s.lower()),
            reverse=True
        )
        chosen = scored[0] if scored else d["raw_body"][:160]
        best_snippets.append(f"{chosen.strip()} [{d['email_id']}]")
        used_ids.append(d["email_id"])

    return {
        "answer": " ".join(best_snippets),
        "cited_email_ids": list(dict.fromkeys(used_ids))
    }
