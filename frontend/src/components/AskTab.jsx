import { useState, useEffect } from 'react';
import { Search, Shield, Sun, ChevronDown, ChevronUp, Sparkles, CheckCircle2, AlertTriangle, FileText } from 'lucide-react';
import { api } from '../api';

const SAMPLE_QUERIES = [
  "What was the final decision on the CNC machine procurement?",
  "Who approved the CNC machine purchase and what is still pending?",
  "CNC machine ka PO issue hua kya?",
  "AI seminar kab aur kahan hai?",
  "What documents are required for a bonafide certificate?",
  "How many bonafide applications were completed and how many are on hold?",
  "Which venues are approved for the annual technical fest on 16 November?",
  "What was the final cost to repair the UTM and when was it returned to service?",
  "What was the approved faculty travel reimbursement and payment status?",
  "Which printer vendor was selected and what was the total order value?",
  "Did the Manufacturing Processes examination date change?",
  "Does acceptance of the revised consumables plan authorize purchases?",
  "What caused the Engineering Block network outage and what is its status?",
];

function HighlightedBody({ text, highlights = [] }) {
  if (!text) return null;
  let parts = [{ text, mark: false }];
  for (const h of highlights) {
    if (!h || h.trim().length < 8) continue;
    const next = [];
    for (const p of parts) {
      if (p.mark) {
        next.push(p);
        continue;
      }
      const idx = p.text.indexOf(h.trim());
      if (idx === -1) {
        next.push(p);
      } else {
        if (idx > 0) next.push({ text: p.text.slice(0, idx), mark: false });
        next.push({ text: h.trim(), mark: true });
        if (idx + h.trim().length < p.text.length) {
          next.push({ text: p.text.slice(idx + h.trim().length), mark: false });
        }
      }
    }
    parts = next;
  }
  return (
    <div className="whitespace-pre-wrap text-sm leading-relaxed text-slate-200 bg-slate-900/70 border-l-4 border-indigo-500 p-4 rounded-r-lg">
      {parts.map((p, i) =>
        p.mark ? (
          <mark key={i} className="bg-amber-300/90 text-slate-950 px-1 py-0.5 rounded font-medium">
            {p.text}
          </mark>
        ) : (
          <span key={i}>{p.text}</span>
        )
      )}
    </div>
  );
}

export default function AskTab({ role, userId }) {
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [privacyDemo, setPrivacyDemo] = useState(false);
  const [result, setResult] = useState(null);
  const [privacyResult, setPrivacyResult] = useState(null);
  const [briefingOpen, setBriefingOpen] = useState(false);
  const [briefing, setBriefing] = useState(null);
  const [showFullText, setShowFullText] = useState(false);

  useEffect(() => {
    api.getBriefing(role, userId).then(setBriefing).catch(() => {});
  }, [role, userId]);

  const handleSearch = async (qOverride) => {
    const q = (qOverride ?? query).trim();
    if (!q) return;
    setLoading(true);
    setShowFullText(false);
    try {
      if (privacyDemo && userId === 'demo') {
        const [adm, stu] = await Promise.all([
          api.chat(q, 'admin', userId),
          api.chat(q, 'student', userId),
        ]);
        setPrivacyResult({ adm, stu });
        setResult(null);
      } else {
        const res = await api.chat(q, role, userId);
        setResult(res);
        setPrivacyResult(null);
      }
    } catch (e) {
      setResult({ is_verified: false, friendly_answer: e.message, citation_cards: [], sources: [] });
    } finally {
      setLoading(false);
    }
  };

  const allHighlights = result
    ? Object.values(result.highlight_sentences || {}).flat()
    : [];

  return (
    <div className="space-y-6">
      {/* Morning Briefing */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <button
          onClick={() => setBriefingOpen(!briefingOpen)}
          className="w-full flex items-center justify-between px-5 py-3.5 text-left hover:bg-slate-800/50 transition"
        >
          <span className="flex items-center gap-2 font-semibold text-amber-300">
            <Sun className="w-5 h-5" />
            Today&apos;s Morning Briefing
          </span>
          {briefingOpen ? <ChevronUp className="w-4 h-4 text-slate-400" /> : <ChevronDown className="w-4 h-4 text-slate-400" />}
        </button>
        {briefingOpen && briefing && (
          <div className="grid md:grid-cols-3 gap-4 p-5 border-t border-slate-800">
            <div className="rounded-lg bg-rose-950/30 border border-rose-900/50 p-4 space-y-2">
              <h4 className="text-sm font-semibold text-rose-300">Needs Approval / Active</h4>
              {briefing.stalled?.length ? (
                briefing.stalled.slice(0, 4).map((t) => (
                  <div key={t.thread_id} className="text-xs bg-slate-900/70 p-2.5 rounded border border-slate-800">
                    <div className="font-medium text-slate-100">{t.subject}</div>
                    <div className="text-slate-400 mt-0.5 capitalize">{t.predicted_status.replace('_', ' ')}</div>
                  </div>
                ))
              ) : (
                <p className="text-xs text-emerald-300">Nothing stalled!</p>
              )}
            </div>
            <div className="rounded-lg bg-amber-950/30 border border-amber-900/50 p-4 space-y-2">
              <h4 className="text-sm font-semibold text-amber-300">Pending Tasks</h4>
              {briefing.pending_actions?.length ? (
                briefing.pending_actions.slice(0, 4).map((a) => (
                  <div key={a.action_id} className="text-xs bg-slate-900/70 p-2.5 rounded border border-slate-800">
                    <div className="font-medium text-slate-100">{a.task_description}</div>
                    <div className="text-slate-400 mt-0.5">Owner: {a.owner}</div>
                  </div>
                ))
              ) : (
                <p className="text-xs text-emerald-300">No pending tasks!</p>
              )}
            </div>
            <div className="rounded-lg bg-emerald-950/30 border border-emerald-900/50 p-4 space-y-2">
              <h4 className="text-sm font-semibold text-emerald-300">Recently Completed</h4>
              {briefing.completed?.length ? (
                briefing.completed.slice(0, 4).map((t) => (
                  <div key={t.thread_id} className="text-xs bg-slate-900/70 p-2.5 rounded border border-slate-800">
                    <div className="font-medium text-slate-100">{t.subject}</div>
                    <div className="text-slate-400 mt-0.5 capitalize">{t.predicted_status}</div>
                  </div>
                ))
              ) : (
                <p className="text-xs text-slate-400">No completed items yet.</p>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Search Card */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
        <div>
          <h2 className="text-xl font-bold text-white">Ask Anything About Your Emails</h2>
          <p className="text-sm text-slate-400 mt-1">
            Ask in plain English <span className="text-indigo-300 font-medium">or Hinglish</span> (e.g., &ldquo;CNC machine ka PO issue hua kya?&rdquo;).
          </p>
        </div>

        {userId === 'demo' && (
          <select
            value=""
            onChange={(e) => {
              if (e.target.value) {
                setQuery(e.target.value);
                handleSearch(e.target.value);
              }
            }}
            className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3.5 py-2.5 text-sm text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          >
            <option value="">Try an example question...</option>
            {SAMPLE_QUERIES.map((sq) => (
              <option key={sq} value={sq}>{sq}</option>
            ))}
          </select>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSearch();
          }}
          className="flex gap-3"
        >
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask about decisions, approvals, deadlines, or attachments..."
              className="w-full rounded-lg bg-slate-950 border border-slate-800 pl-10 pr-4 py-2.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="px-5 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-sm font-semibold transition flex items-center gap-2"
          >
            <Sparkles className="w-4 h-4" />
            {loading ? 'Searching...' : 'Get Answer'}
          </button>
        </form>

        {userId === 'demo' && (
          <label className="flex items-center gap-2.5 text-sm text-slate-300 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={privacyDemo}
              onChange={(e) => setPrivacyDemo(e.target.checked)}
              className="rounded border-slate-700 bg-slate-950 text-indigo-500 focus:ring-indigo-500"
            />
            <Shield className="w-4 h-4 text-indigo-400" />
            Compare Administrator vs. Student View (Privacy Shield Demo)
          </label>
        )}
      </div>

      {/* Privacy Comparison View */}
      {privacyResult && (
        <div className="grid md:grid-cols-2 gap-4">
          <div className="rounded-xl border border-emerald-800/50 bg-emerald-950/20 p-5 space-y-3">
            <h3 className="font-semibold text-emerald-300">Administrator View (Full Access)</h3>
            <p className="text-sm text-slate-100 leading-relaxed">{privacyResult.adm.friendly_answer}</p>
            <div className="flex flex-wrap gap-2">
              {privacyResult.adm.citation_cards?.map((c) => (
                <span key={c.email_id} className="text-xs px-2.5 py-1 rounded-full bg-amber-500/20 text-amber-200 border border-amber-500/30">
                  {c.label}
                </span>
              ))}
            </div>
          </div>
          <div className="rounded-xl border border-rose-800/50 bg-rose-950/20 p-5 space-y-3">
            <h3 className="font-semibold text-rose-300">Student View (Restricted)</h3>
            <p className="text-sm text-slate-100 leading-relaxed">{privacyResult.stu.friendly_answer}</p>
            <div className="flex flex-wrap gap-2">
              {privacyResult.stu.citation_cards?.map((c) => (
                <span key={c.email_id} className="text-xs px-2.5 py-1 rounded-full bg-amber-500/20 text-amber-200 border border-amber-500/30">
                  {c.label}
                </span>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Standard Verified Answer */}
      {result && (
        <div className="space-y-4">
          <div
            className={`rounded-xl border p-6 space-y-4 ${
              result.is_verified
                ? 'border-emerald-800/60 bg-emerald-950/20'
                : 'border-amber-800/60 bg-amber-950/20'
            }`}
          >
            <div className="flex items-start justify-between gap-4">
              <div className="flex items-center gap-2.5">
                {result.is_verified ? (
                  <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
                ) : (
                  <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0" />
                )}
                <h3 className="font-semibold text-white">
                  {result.is_verified ? 'Verified Answer' : 'No Verified Match'}
                </h3>
              </div>
              {result.is_verified && (
                <span className="px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                  {Math.round((result.confidence || 0) * 100)}% Verified
                </span>
              )}
            </div>

            <p className="text-slate-100 leading-relaxed">{result.friendly_answer}</p>

            {result.citation_cards?.length > 0 && (
              <div className="pt-2 space-y-2">
                <div className="text-xs font-medium text-slate-400 uppercase tracking-wider">Based on Official Emails From</div>
                <div className="flex flex-wrap gap-2">
                  {result.citation_cards.map((c) => (
                    <span
                      key={c.email_id}
                      className="text-xs px-3 py-1 rounded-full bg-amber-500/15 text-amber-200 border border-amber-500/30 font-medium"
                    >
                      {c.label} — {c.subject}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>

          {result.sources?.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
              <button
                onClick={() => setShowFullText(!showFullText)}
                className="w-full flex items-center justify-between px-5 py-3.5 text-sm font-medium text-slate-200 hover:bg-slate-800/50 transition"
              >
                <span className="flex items-center gap-2">
                  <FileText className="w-4 h-4 text-indigo-400" />
                  Read Full Email & Attachment Text (Key Evidence Highlighted)
                </span>
                {showFullText ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              </button>
              {showFullText && (
                <div className="p-5 border-t border-slate-800 space-y-4">
                  {result.sources.map((src, i) => (
                    <div key={i} className="space-y-2">
                      <div className="text-xs font-semibold text-indigo-300">{src.subject}</div>
                      <HighlightedBody
                        text={src.raw_body}
                        highlights={result.highlight_sentences?.[src.email_id] || allHighlights}
                      />
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
