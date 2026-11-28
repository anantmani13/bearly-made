import { useState } from 'react';
import { Upload, Zap, RefreshCw } from 'lucide-react';
import { api } from '../api';

export default function LiveTab({ onRefresh }) {
  const [sender, setSender] = useState('hod.mech@college.edu');
  const [subject, setSubject] = useState('Approval: 3D Printer Filament Purchase');
  const [securityLevel, setSecurityLevel] = useState('internal');
  const [body, setBody] = useState(
    'Approved purchase of 10 spools of PLA+ filament from MakerSupply for INR 18,500. Purchase Section must issue the order by 15 November 2026.'
  );
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [simMsg, setSimMsg] = useState('');

  const handleUpload = async (e) => {
    e.preventDefault();
    setLoading(true);
    setResult(null);
    try {
      const fd = new FormData();
      fd.append('sender', sender);
      fd.append('subject', subject);
      fd.append('body', body);
      fd.append('security_level', securityLevel);
      if (file) fd.append('file', file);
      const res = await api.liveIngest(fd);
      setResult(res);
      if (onRefresh) onRefresh();
    } catch (err) {
      setSimMsg(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleSimulate = async () => {
    setLoading(true);
    try {
      const res = await api.simulateSync();
      setSimMsg(res.message);
      if (onRefresh) onRefresh();
    } catch (err) {
      setSimMsg(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-5">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Upload className="w-5 h-5 text-indigo-400" />
            Drop-In New Email or Attachment
          </h2>
          <p className="text-sm text-slate-400 mt-1">
            Paste any email or upload a PDF, Word (.docx), Excel (.xlsx), or Text file to watch the PyTorch BiGRU tagger process and index it live.
          </p>
        </div>

        <form onSubmit={handleUpload} className="space-y-4">
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Sender Email</label>
              <input
                type="text"
                value={sender}
                onChange={(e) => setSender(e.target.value)}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3.5 py-2 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Access Level</label>
              <select
                value={securityLevel}
                onChange={(e) => setSecurityLevel(e.target.value)}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3.5 py-2 text-sm text-white"
              >
                <option value="public">Public</option>
                <option value="internal">Internal</option>
                <option value="hod">HOD</option>
                <option value="admin">Admin</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Email Subject</label>
              <input
                type="text"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3.5 py-2 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Attachment (PDF, DOCX, XLSX, TXT)</label>
              <input
                type="file"
                accept=".pdf,.docx,.xlsx,.txt,.csv"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-1.5 text-xs text-slate-300"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1">Email Body</label>
            <textarea
              rows={4}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3.5 py-2.5 text-sm text-white"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="px-5 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-sm font-semibold flex items-center gap-2 transition"
          >
            <Zap className="w-4 h-4" />
            {loading ? 'Processing...' : 'Process & Index Email Live'}
          </button>
        </form>

        {result && (
          <div className="rounded-lg border border-emerald-800/60 bg-emerald-950/20 p-4 space-y-3">
            <div className="text-sm font-semibold text-emerald-300">
              Processed &ldquo;{result.subject}&rdquo; — Tagged {result.sentences_tagged} sentences!
            </div>
            {result.tags?.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-1.5 pr-3">Sentence</th>
                      <th className="py-1.5 pr-3">BiGRU Tag</th>
                      <th className="py-1.5">Confidence</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {result.tags.map(([sent, tag, conf], i) => (
                      <tr key={i}>
                        <td className="py-1.5 pr-3 text-slate-200">{sent}</td>
                        <td className="py-1.5 pr-3 font-semibold text-indigo-300">{tag}</td>
                        <td className="py-1.5 text-slate-400">{Math.round(conf * 100)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-3">
        <h3 className="font-semibold text-white flex items-center gap-2">
          <RefreshCw className="w-4 h-4 text-indigo-400" />
          Demo Inbox Sync Simulator
        </h3>
        <p className="text-sm text-slate-400">
          For your real Gmail inbox, use <strong>Sign in with Google</strong> in the left sidebar. Or click below to simulate a fresh incoming email in the Demo Sandbox.
        </p>
        <button
          onClick={handleSimulate}
          disabled={loading}
          className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm font-medium text-white transition"
        >
          Simulate Live Inbox Sync
        </button>
        {simMsg && <div className="text-sm text-emerald-300">{simMsg}</div>}
      </div>
    </div>
  );
}
