import { useState, useEffect } from 'react';
import {
  GraduationCap, MessageCircle, TrendingUp, CheckSquare, Wallet,
  UploadCloud, Mail, BarChart3, Download, RefreshCw, LogOut, Trash2, AlertCircle
} from 'lucide-react';
import { api } from './api';
import AskTab from './components/AskTab';
import DecisionsTab from './components/DecisionsTab';
import TasksTab from './components/TasksTab';
import BudgetTab from './components/BudgetTab';
import LiveTab from './components/LiveTab';
import ConversationsTab from './components/ConversationsTab';
import OverviewTab from './components/OverviewTab';

const ROLES = [
  { value: 'admin', label: 'Administrator (Full Access)', desc: 'Full visibility across finances, procurements, and IT operations.' },
  { value: 'hod', label: 'Head of Department', desc: 'Department purchases, lab repairs, and academic approvals.' },
  { value: 'faculty', label: 'Faculty Member', desc: 'Academic circulars, student requests, and travel claims.' },
  { value: 'student', label: 'Student', desc: 'Public exam schedules, seminar notices, and bonafide updates.' },
];

const TABS = [
  { id: 'ask', label: 'Ask a Question', icon: MessageCircle },
  { id: 'decisions', label: 'Decision History', icon: TrendingUp },
  { id: 'tasks', label: 'Tasks, Calendar & SLA', icon: CheckSquare },
  { id: 'budget', label: 'Budget & Vendors', icon: Wallet },
  { id: 'live', label: 'Live Upload & Sync', icon: UploadCloud },
  { id: 'conversations', label: 'Conversations', icon: Mail },
  { id: 'overview', label: 'System Overview', icon: BarChart3 },
];

export default function App() {
  const [activeTab, setActiveTab] = useState('ask');
  const [mailboxMode, setMailboxMode] = useState('demo'); // demo | google | imap
  const [loggedUserId, setLoggedUserId] = useState(() => localStorage.getItem('cma_user_id') || '');
  const [userStatus, setUserStatus] = useState(null);
  const [hasGoogleCreds, setHasGoogleCreds] = useState(false);

  const [role, setRole] = useState('admin');
  const [imapEmail, setImapEmail] = useState('');
  const [imapPw, setImapPw] = useState('');
  const [imapHost, setImapHost] = useState('');
  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState('');
  const [stalledThreads, setStalledThreads] = useState([]);
  const [refreshTick, setRefreshTick] = useState(0);

  const activeUserId = mailboxMode === 'demo' ? 'demo' : (loggedUserId || 'demo');
  const activeRole = activeUserId === 'demo' ? role : 'admin';

  useEffect(() => {
    api.googleStatus().then((r) => setHasGoogleCreds(!!r.has_credentials)).catch(() => {});
  }, []);

  useEffect(() => {
    if (loggedUserId) {
      api.authStatus(loggedUserId)
        .then(setUserStatus)
        .catch(() => {
          localStorage.removeItem('cma_user_id');
          setLoggedUserId('');
          setUserStatus(null);
        });
    } else {
      setUserStatus(null);
    }
  }, [loggedUserId, refreshTick]);

  useEffect(() => {
    api.getBriefing(activeRole, activeUserId)
      .then((b) => setStalledThreads(b.stalled || []))
      .catch(() => setStalledThreads([]));
  }, [activeRole, activeUserId, refreshTick]);

  // Auto-refresh every 25s when tracking a live logged-in mailbox
  useEffect(() => {
    if (activeUserId === 'demo') return;
    const timer = setInterval(() => setRefreshTick((t) => t + 1), 25000);
    return () => clearInterval(timer);
  }, [activeUserId]);

  const handleGoogleLogin = async () => {
    setAuthLoading(true);
    setAuthError('');
    try {
      const res = await api.googleLogin();
      localStorage.setItem('cma_user_id', res.user_id);
      setLoggedUserId(res.user_id);
      setRefreshTick((t) => t + 1);
    } catch (e) {
      setAuthError(e.message);
    } finally {
      setAuthLoading(false);
    }
  };

  const handleImapLogin = async (e) => {
    e.preventDefault();
    setAuthLoading(true);
    setAuthError('');
    try {
      const res = await api.imapLogin(imapEmail, imapPw, imapHost);
      localStorage.setItem('cma_user_id', res.user_id);
      setLoggedUserId(res.user_id);
      setImapPw('');
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setAuthError(err.message);
    } finally {
      setAuthLoading(false);
    }
  };

  const handleSyncNow = async () => {
    if (!loggedUserId) return;
    setAuthLoading(true);
    try {
      await api.syncNow(loggedUserId);
      setRefreshTick((t) => t + 1);
    } finally {
      setAuthLoading(false);
    }
  };

  const handleLogout = async () => {
    if (loggedUserId) await api.logout(loggedUserId).catch(() => {});
    localStorage.removeItem('cma_user_id');
    setLoggedUserId('');
    setUserStatus(null);
  };

  const handleWipe = async () => {
    if (loggedUserId) await api.wipeData(loggedUserId).catch(() => {});
    localStorage.removeItem('cma_user_id');
    setLoggedUserId('');
    setUserStatus(null);
    setRefreshTick((t) => t + 1);
  };

  const handleDownloadReport = async () => {
    const md = await api.exportReport(activeRole, activeUserId);
    const blob = new Blob([md], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `mail_decisions_${activeUserId}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="min-h-screen flex bg-slate-950 text-slate-100">
      {/* Sidebar */}
      <aside className="w-80 shrink-0 border-r border-slate-800 bg-slate-900/50 p-5 flex flex-col gap-5 overflow-y-auto">
        <div>
          <div className="flex items-center gap-2.5 text-white font-bold text-lg">
            <GraduationCap className="w-6 h-6 text-indigo-400" />
            Campus Mail Assistant
          </div>
          <p className="text-xs text-slate-400 mt-1">
            Track decisions, approvals, and pending tasks from official emails.
          </p>
        </div>

        {/* Mailbox Mode */}
        <div className="space-y-2">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">Mailbox Mode</div>
          <div className="space-y-1.5 text-sm">
            {[
              { id: 'demo', label: 'Demo Campus Sandbox' },
              { id: 'google', label: 'Sign in with Google (Gmail)' },
              { id: 'imap', label: 'Connect via IMAP' },
            ].map((m) => (
              <button
                key={m.id}
                onClick={() => {
                  setMailboxMode(m.id);
                  setAuthError('');
                }}
                className={`w-full text-left px-3 py-2 rounded-lg border text-xs font-medium transition ${
                  mailboxMode === m.id
                    ? 'bg-indigo-600/20 border-indigo-500/60 text-indigo-200'
                    : 'bg-slate-950/50 border-slate-800 text-slate-300 hover:bg-slate-800/50'
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>

        {/* Auth Box */}
        {mailboxMode !== 'demo' && (
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-3">
            {loggedUserId && userStatus ? (
              <div className="space-y-3">
                <div className="text-xs text-emerald-300 font-semibold">
                  ● Real-Time Tracking Active
                </div>
                <div className="text-xs text-slate-200 break-all">{userStatus.email}</div>
                <div className="text-[11px] text-slate-400">
                  Last Sync: {userStatus.last_sync_at || 'Just now'}
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    onClick={handleSyncNow}
                    disabled={authLoading}
                    className="px-2.5 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-xs font-medium flex items-center justify-center gap-1"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${authLoading ? 'animate-spin' : ''}`} />
                    Sync
                  </button>
                  <button
                    onClick={handleLogout}
                    className="px-2.5 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs font-medium flex items-center justify-center gap-1"
                  >
                    <LogOut className="w-3.5 h-3.5" />
                    Log Out
                  </button>
                </div>
                <button
                  onClick={handleWipe}
                  className="w-full px-2.5 py-1.5 rounded bg-rose-950/60 hover:bg-rose-900/60 border border-rose-800/50 text-rose-200 text-xs flex items-center justify-center gap-1"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  Disconnect &amp; Wipe Data
                </button>
              </div>
            ) : mailboxMode === 'google' ? (
              <div className="space-y-2.5">
                {hasGoogleCreds ? (
                  <button
                    onClick={handleGoogleLogin}
                    disabled={authLoading}
                    className="w-full py-2.5 px-3 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold transition"
                  >
                    {authLoading ? 'Opening Google Login...' : 'Sign in with Google'}
                  </button>
                ) : (
                  <p className="text-xs text-amber-300">
                    Place <code>credentials.json</code> in the project root to enable Google OAuth2.
                  </p>
                )}
              </div>
            ) : (
              <form onSubmit={handleImapLogin} className="space-y-2.5">
                <input
                  type="email"
                  required
                  placeholder="Email Address"
                  value={imapEmail}
                  onChange={(e) => setImapEmail(e.target.value)}
                  className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs text-white"
                />
                <input
                  type="password"
                  required
                  placeholder="App Password"
                  value={imapPw}
                  onChange={(e) => setImapPw(e.target.value)}
                  className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs text-white"
                />
                <input
                  type="text"
                  placeholder="IMAP Host (optional)"
                  value={imapHost}
                  onChange={(e) => setImapHost(e.target.value)}
                  className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs text-white"
                />
                <button
                  type="submit"
                  disabled={authLoading}
                  className="w-full py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold"
                >
                  {authLoading ? 'Connecting...' : 'Connect & Sync'}
                </button>
              </form>
            )}
            {authError && <div className="text-xs text-rose-400">{authError}</div>}
          </div>
        )}

        {/* Role Selector (Demo mode) */}
        {activeUserId === 'demo' && (
          <div className="space-y-2">
            <label className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Who is viewing?
            </label>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value)}
              className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs text-white"
            >
              {ROLES.map((r) => (
                <option key={r.value} value={r.value}>{r.label}</option>
              ))}
            </select>
            <p className="text-[11px] text-slate-400 leading-snug">
              {ROLES.find((r) => r.value === role)?.desc}
            </p>
          </div>
        )}

        {/* Export */}
        <button
          onClick={handleDownloadReport}
          className="w-full py-2 px-3 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 flex items-center justify-center gap-2 transition"
        >
          <Download className="w-4 h-4 text-indigo-400" />
          Download Summary Report
        </button>

        {/* Needs Attention */}
        <div className="space-y-2 pt-2 border-t border-slate-800">
          <div className="text-xs font-semibold uppercase tracking-wider text-amber-400 flex items-center gap-1.5">
            <AlertCircle className="w-3.5 h-3.5" />
            Needs Attention
          </div>
          {stalledThreads.length > 0 ? (
            <div className="space-y-2">
              {stalledThreads.slice(0, 4).map((t) => (
                <div key={t.thread_id} className="rounded-lg bg-amber-950/25 border border-amber-900/40 p-2.5 text-xs">
                  <div className="font-medium text-amber-200">{t.subject}</div>
                  <div className="text-[11px] text-slate-400 mt-0.5 capitalize">
                    {t.predicted_status.replace('_', ' ')} • {t.email_count} emails
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-xs text-emerald-400">All conversations are up to date!</div>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 flex flex-col min-w-0">
        <header className="border-b border-slate-800 bg-slate-900/30 px-6 py-3 flex flex-wrap gap-2">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = activeTab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => setActiveTab(t.id)}
                className={`px-3.5 py-2 rounded-lg text-xs font-semibold flex items-center gap-2 transition ${
                  active
                    ? 'bg-indigo-600 text-white shadow-sm'
                    : 'text-slate-300 hover:bg-slate-800/70'
                }`}
              >
                <Icon className="w-4 h-4" />
                {t.label}
              </button>
            );
          })}
        </header>

        <div className="flex-1 p-6 max-w-6xl w-full mx-auto overflow-y-auto">
          {activeTab === 'ask' && <AskTab role={activeRole} userId={activeUserId} key={`ask-${refreshTick}`} />}
          {activeTab === 'decisions' && <DecisionsTab userId={activeUserId} key={`dec-${refreshTick}`} />}
          {activeTab === 'tasks' && <TasksTab userId={activeUserId} key={`tsk-${refreshTick}`} />}
          {activeTab === 'budget' && <BudgetTab role={activeRole} userId={activeUserId} key={`bdg-${refreshTick}`} />}
          {activeTab === 'live' && <LiveTab onRefresh={() => setRefreshTick((t) => t + 1)} />}
          {activeTab === 'conversations' && <ConversationsTab userId={activeUserId} key={`cnv-${refreshTick}`} />}
          {activeTab === 'overview' && <OverviewTab userId={activeUserId} key={`ovw-${refreshTick}`} />}
        </div>
      </main>
    </div>
  );
}
