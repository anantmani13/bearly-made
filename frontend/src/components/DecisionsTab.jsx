import { useState, useEffect } from 'react';
import { Clock, GitBranch, CheckCircle2, RefreshCw } from 'lucide-react';
import { api } from '../api';

export default function DecisionsTab({ userId }) {
  const [dates, setDates] = useState([]);
  const [sliderIdx, setSliderIdx] = useState(0);
  const [decisions, setDecisions] = useState([]);
  const [selectedThread, setSelectedThread] = useState('');
  const [showMap, setShowMap] = useState(false);

  const loadDecisions = async (cutoff = '2099-12-31') => {
    try {
      const res = await api.getDecisions(userId, cutoff);
      setDates(res.dates || []);
      setDecisions(res.decisions || []);
      if (cutoff === '2099-12-31') {
        setSliderIdx((res.dates || []).length);
      }
      if (res.decisions?.length && !selectedThread) {
        setSelectedThread(res.decisions[0].thread_id);
      }
    } catch {}
  };

  useEffect(() => {
    setSelectedThread('');
    loadDecisions('2099-12-31');
  }, [userId]);

  const handleSliderChange = (idx) => {
    setSliderIdx(idx);
    const cutoff = idx >= dates.length ? '2099-12-31' : dates[idx];
    loadDecisions(cutoff);
  };

  const threadMap = {};
  decisions.forEach((d) => {
    if (!threadMap[d.thread_id]) {
      threadMap[d.thread_id] = d.thread_subject || d.topic || d.thread_id;
    }
  });
  const threadKeys = Object.keys(threadMap);
  const activeThreadId = threadMap[selectedThread] ? selectedThread : threadKeys[0] || '';
  const visibleDecs = decisions.filter((d) => d.thread_id === activeThreadId);

  const currentLabel =
    sliderIdx >= dates.length ? 'Latest (All Dates)' : dates[sliderIdx] || 'Latest';

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-white">How Decisions Evolved Over Time</h2>
            <p className="text-sm text-slate-400 mt-1">
              Use the Time-Travel Slider to see what was active at any point in history.
            </p>
          </div>
          <button
            onClick={() => setShowMap(!showMap)}
            className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm font-medium text-indigo-300 flex items-center gap-2 transition"
          >
            <GitBranch className="w-4 h-4" />
            {showMap ? 'Hide Decision Map' : 'Show Visual Decision Map'}
          </button>
        </div>

        {dates.length > 0 && (
          <div className="bg-slate-950/70 border border-slate-800 rounded-lg p-4 space-y-2">
            <div className="flex items-center justify-between text-sm">
              <span className="flex items-center gap-2 font-medium text-indigo-300">
                <Clock className="w-4 h-4" />
                Time-Travel As Of:
              </span>
              <span className="font-semibold text-white px-2.5 py-0.5 rounded bg-indigo-600/30 border border-indigo-500/40">
                {currentLabel}
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={dates.length}
              value={sliderIdx}
              onChange={(e) => handleSliderChange(Number(e.target.value))}
              className="w-full accent-indigo-500 cursor-pointer"
            />
          </div>
        )}

        {threadKeys.length > 0 ? (
          <>
            <select
              value={activeThreadId}
              onChange={(e) => setSelectedThread(e.target.value)}
              className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3.5 py-2.5 text-sm text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              {threadKeys.map((tid) => (
                <option key={tid} value={tid}>{threadMap[tid]}</option>
              ))}
            </select>

            <div className="space-y-4">
              {visibleDecs.map((d) => (
                <div
                  key={d.decision_id}
                  className={`rounded-xl border p-5 space-y-3 ${
                    d.is_replaced_as_of
                      ? 'border-rose-900/60 bg-rose-950/15'
                      : 'border-emerald-900/60 bg-emerald-950/15'
                  }`}
                >
                  <div className="flex flex-wrap items-center gap-3">
                    <span
                      className={`inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-full ${
                        d.is_replaced_as_of
                          ? 'bg-rose-500/20 text-rose-300 border border-rose-500/30'
                          : 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                      }`}
                    >
                      {d.is_replaced_as_of ? (
                        <><RefreshCw className="w-3.5 h-3.5" /> REPLACED BY NEWER DECISION</>
                      ) : (
                        <><CheckCircle2 className="w-3.5 h-3.5" /> ACTIVE AS OF SELECTED DATE</>
                      )}
                    </span>
                    <h3 className="text-base font-semibold text-white">{d.decision_text}</h3>
                  </div>

                  <div className="grid sm:grid-cols-3 gap-3 text-sm">
                    <div className="bg-slate-950/50 rounded-lg p-3 border border-slate-800/70">
                      <div className="text-xs text-slate-400">Approved / Handled By</div>
                      <div className="font-medium text-slate-100 mt-0.5">{d.approver_or_owner || 'Department Office'}</div>
                    </div>
                    <div className="bg-slate-950/50 rounded-lg p-3 border border-slate-800/70">
                      <div className="text-xs text-slate-400">Budget / Scope</div>
                      <div className="font-medium text-slate-100 mt-0.5">{d.amount_or_limit || 'Standard Scope'}</div>
                    </div>
                    <div className="bg-slate-950/50 rounded-lg p-3 border border-slate-800/70">
                      <div className="text-xs text-slate-400">Effective Date</div>
                      <div className="font-medium text-slate-100 mt-0.5">{d.effective_date}</div>
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    {d.source_badges?.map((b, i) => (
                      <span key={i} className="text-xs px-2.5 py-0.5 rounded bg-slate-800 text-indigo-300">
                        {b}
                      </span>
                    ))}
                  </div>
                  <p className="text-xs italic text-slate-400">&ldquo;{d.source_sentences}&rdquo;</p>
                </div>
              ))}
            </div>
          </>
        ) : (
          <p className="text-sm text-slate-400">No decisions recorded for this mailbox yet.</p>
        )}
      </div>

      {/* Visual Decision Map */}
      {showMap && decisions.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
          <h3 className="font-semibold text-white">Visual Decision Map ({currentLabel})</h3>
          <div className="grid md:grid-cols-2 gap-3">
            {decisions.map((d) => (
              <div
                key={d.decision_id}
                className="flex items-center gap-3 bg-slate-950/70 border border-slate-800 rounded-lg p-3"
              >
                <div className="px-3 py-2 rounded-lg bg-indigo-500/20 border border-indigo-500/40 text-xs font-semibold text-indigo-200 shrink-0 max-w-[140px] truncate">
                  {d.approver_or_owner || 'Office'}
                </div>
                <div className="text-xs text-slate-400 shrink-0">
                  {d.is_replaced_as_of ? '⇢ Replaced ⇢' : '→ Approved →'}
                </div>
                <div
                  className={`px-3 py-2 rounded-lg border text-xs flex-1 ${
                    d.is_replaced_as_of
                      ? 'bg-rose-500/15 border-rose-500/40 text-rose-200 border-dashed'
                      : 'bg-emerald-500/15 border-emerald-500/40 text-emerald-200'
                  }`}
                >
                  <div className="font-semibold truncate">{d.thread_subject || d.topic}</div>
                  <div className="opacity-80 truncate">{d.decision_text}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
