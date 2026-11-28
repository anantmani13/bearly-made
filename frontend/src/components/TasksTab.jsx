import { useState, useEffect } from 'react';
import { CheckCircle2, Clock, Mail, Calendar, Activity, Copy, Check } from 'lucide-react';
import { api } from '../api';

export default function TasksTab({ userId }) {
  const [actions, setActions] = useState([]);
  const [calendar, setCalendar] = useState([]);
  const [sla, setSla] = useState([]);
  const [selectedActionId, setSelectedActionId] = useState('');
  const [draft, setDraft] = useState('');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    Promise.all([
      api.getActions(userId),
      api.getCalendar(userId),
      api.getSla(userId),
    ]).then(([aRes, cRes, sRes]) => {
      const acts = aRes.actions || [];
      setActions(acts);
      if (acts.length) setSelectedActionId(String(acts[0].action_id));
      setCalendar(cRes.events || []);
      setSla(sRes.sla || []);
    }).catch(() => {});
  }, [userId]);

  const generateDraft = () => {
    const act = actions.find((a) => String(a.action_id) === String(selectedActionId));
    if (!act) return;
    const topic = act.thread_subject || 'Official Matter';
    const meta = act.source_meta || {};
    setDraft(
`Subject: Follow-Up: ${act.task_description} (${topic})

Dear ${act.owner || 'Team'},

This is a polite reminder regarding the following item from "${topic}":

• Task: ${act.task_description}
• Expected Timeline: ${act.deadline || 'At the earliest'}
• Last Noted Update: Email from ${meta.role || 'Team'} on ${meta.date || 'recent thread'}

Could you please share the latest status or confirm once completed?

Thank you,
Administration Office`
    );
    setCopied(false);
  };

  return (
    <div className="space-y-6">
      {/* Pending Tasks */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
        <h2 className="text-xl font-bold text-white">Pending Tasks & Action Items</h2>
        {actions.length > 0 ? (
          <div className="divide-y divide-slate-800">
            {actions.map((act) => (
              <div key={act.action_id} className="py-3.5 flex flex-wrap items-center justify-between gap-4">
                <div className="space-y-0.5 max-w-xl">
                  <div className="font-medium text-slate-100">{act.task_description}</div>
                  {act.thread_subject && (
                    <div className="text-xs text-slate-400">Topic: {act.thread_subject}</div>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-4 text-xs">
                  <span className="text-slate-300">Owner: <strong>{act.owner || 'Office'}</strong></span>
                  <span className="text-slate-400">Due: {act.deadline || 'No fixed deadline'}</span>
                  <span
                    className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full font-semibold ${
                      act.status === 'COMPLETED'
                        ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                        : 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                    }`}
                  >
                    {act.status === 'COMPLETED' ? <CheckCircle2 className="w-3.5 h-3.5" /> : <Clock className="w-3.5 h-3.5" />}
                    {act.status === 'COMPLETED' ? 'Completed' : 'Pending'}
                  </span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-sm text-slate-400">No action items found yet in this mailbox.</p>
        )}
      </div>

      {/* Follow-up Drafter */}
      {actions.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
          <h3 className="font-semibold text-white flex items-center gap-2">
            <Mail className="w-4 h-4 text-indigo-400" />
            Quick Follow-Up Email Drafter
          </h3>
          <div className="flex flex-wrap gap-3">
            <select
              value={selectedActionId}
              onChange={(e) => setSelectedActionId(e.target.value)}
              className="flex-1 min-w-[240px] rounded-lg bg-slate-950 border border-slate-800 px-3.5 py-2 text-sm text-slate-200"
            >
              {actions.map((a) => (
                <option key={a.action_id} value={a.action_id}>
                  {a.task_description} — {a.owner || 'Team'}
                </option>
              ))}
            </select>
            <button
              onClick={generateDraft}
              className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-semibold transition"
            >
              Draft Reminder Email
            </button>
          </div>
          {draft && (
            <div className="relative">
              <pre className="bg-slate-950 border border-slate-800 rounded-lg p-4 text-xs text-slate-200 whitespace-pre-wrap font-mono">
                {draft}
              </pre>
              <button
                onClick={() => {
                  navigator.clipboard.writeText(draft);
                  setCopied(true);
                }}
                className="absolute top-3 right-3 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1"
              >
                {copied ? <><Check className="w-3.5 h-3.5 text-emerald-400" /> Copied</> : <><Copy className="w-3.5 h-3.5" /> Copy</>}
              </button>
            </div>
          )}
        </div>
      )}

      {/* Calendar */}
      {calendar.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
          <h3 className="font-semibold text-white flex items-center gap-2">
            <Calendar className="w-4 h-4 text-indigo-400" />
            Campus Events & Deadlines Calendar
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="text-xs text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-4">Date</th>
                  <th className="py-2 pr-4">Event / Milestone</th>
                  <th className="py-2 pr-4">Category</th>
                  <th className="py-2 pr-4">Owner</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {calendar.map((ev, i) => (
                  <tr key={i}>
                    <td className="py-2.5 pr-4 text-indigo-300 font-medium whitespace-nowrap">{ev['Display Date']}</td>
                    <td className="py-2.5 pr-4 text-slate-100">{ev['Event / Milestone']}</td>
                    <td className="py-2.5 pr-4 text-slate-400">{ev.Category}</td>
                    <td className="py-2.5 pr-4 text-slate-300">{ev.Owner}</td>
                    <td className="py-2.5 text-slate-200 whitespace-nowrap">{ev.Status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* SLA Turnaround */}
      {sla.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
          <h3 className="font-semibold text-white flex items-center gap-2">
            <Activity className="w-4 h-4 text-indigo-400" />
            Approval Bottleneck & Turnaround Tracker
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="text-xs text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-4">Conversation</th>
                  <th className="py-2 pr-4">Messages</th>
                  <th className="py-2 pr-4">Days</th>
                  <th className="py-2 pr-4">Stage</th>
                  <th className="py-2">Health</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {sla.map((row) => (
                  <tr key={row.thread_id}>
                    <td className="py-2.5 pr-4 text-slate-100">{row.Conversation}</td>
                    <td className="py-2.5 pr-4 text-slate-300">{row.Messages}</td>
                    <td className="py-2.5 pr-4 text-slate-300">{row['Turnaround (Days)']}</td>
                    <td className="py-2.5 pr-4 text-slate-300">{row['Current Stage']}</td>
                    <td className="py-2.5 text-slate-200 whitespace-nowrap">{row['SLA Health']}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
