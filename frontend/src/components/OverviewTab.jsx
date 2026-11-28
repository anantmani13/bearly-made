import { useState, useEffect } from 'react';
import { BarChart3, Cpu } from 'lucide-react';
import { api } from '../api';

export default function OverviewTab({ userId }) {
  const [overview, setOverview] = useState(null);

  useEffect(() => {
    api.getOverview(userId).then(setOverview).catch(() => {});
  }, [userId]);

  if (!overview) return <div className="text-sm text-slate-400">Loading system overview...</div>;

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-5">
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <BarChart3 className="w-5 h-5 text-indigo-400" />
          System Overview &amp; Health
        </h2>

        <div className="grid sm:grid-cols-4 gap-4">
          <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-4">
            <div className="text-xs text-slate-400">Emails Indexed</div>
            <div className="text-2xl font-bold text-white mt-1">{overview.total_emails}</div>
          </div>
          <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-4">
            <div className="text-xs text-slate-400">Conversations</div>
            <div className="text-2xl font-bold text-white mt-1">{overview.total_threads}</div>
          </div>
          <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-4">
            <div className="text-xs text-slate-400">Attachments</div>
            <div className="text-2xl font-bold text-white mt-1">{overview.total_attachments}</div>
          </div>
          <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-4">
            <div className="text-xs text-slate-400">Verification Accuracy</div>
            <div className="text-2xl font-bold text-emerald-400 mt-1">{overview.accuracy}</div>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-5 space-y-2 text-sm text-slate-300">
          <h3 className="font-semibold text-white">How This Assistant Keeps Information Accurate</h3>
          <ul className="list-disc pl-5 space-y-1.5">
            <li><strong>Real-Time Multi-User Sync:</strong> Connects via 1-click Google OAuth2 or encrypted IMAP with incremental syncing.</li>
            <li><strong>Conversation Reconstruction:</strong> Automatically groups scattered replies and forwards into unified topics.</li>
            <li><strong>Decision Supersession Tracking:</strong> Recognizes when quotes, dates, or venues are updated over time.</li>
            <li><strong>Strict Grounding Verifier:</strong> Checks every claim against original email sentences before displaying.</li>
          </ul>
        </div>

        <details className="rounded-lg border border-slate-800 bg-slate-950/50 p-4">
          <summary className="text-sm font-semibold text-indigo-300 cursor-pointer flex items-center gap-2 select-none">
            <Cpu className="w-4 h-4" />
            Technical Details (For Developers &amp; Judges)
          </summary>
          <div className="mt-3 space-y-2 text-xs text-slate-300">
            <p><strong>Sentence Tagger:</strong> 2-Layer PyTorch Bidirectional GRU with Additive Self-Attention over <code>all-MiniLM-L6-v2</code> embeddings.</p>
            <p><strong>Thread Status Model:</strong> Sequence-level GRU predicting open, awaiting_approval, decided, and closed.</p>
            <p><strong>Retrieval:</strong> Multi-tenant Hybrid BM25 + Cosine Vector Search with Reciprocal Rank Fusion &amp; Temporal Knowledge Graph.</p>
            {overview.model_metrics?.bigru_metrics && (
              <div className="grid sm:grid-cols-2 gap-3 pt-2">
                <div className="bg-slate-900 p-3 rounded border border-slate-800">
                  <div className="text-slate-400">BiGRU Tagger Weighted F1</div>
                  <div className="text-lg font-bold text-emerald-400">
                    {overview.model_metrics.bigru_metrics.weighted_f1.toFixed(4)}
                  </div>
                </div>
                <div className="bg-slate-900 p-3 rounded border border-slate-800">
                  <div className="text-slate-400">Keyword Baseline Weighted F1</div>
                  <div className="text-lg font-bold text-amber-400">
                    {overview.model_metrics.regex_baseline_metrics.weighted_f1.toFixed(4)}
                  </div>
                </div>
              </div>
            )}
          </div>
        </details>
      </div>
    </div>
  );
}
