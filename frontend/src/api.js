const API_BASE = '';

async function request(url, options = {}) {
  const res = await fetch(`${API_BASE}${url}`, options);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (err.detail) detail = err.detail;
    } catch {}
    throw new Error(detail);
  }
  const ctype = res.headers.get('content-type') || '';
  if (ctype.includes('application/json')) return res.json();
  return res.text();
}

export const api = {
  chat: (query, role = 'admin', userId = 'demo') =>
    request('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, role, user_id: userId }),
    }),
  getBriefing: (role = 'admin', userId = 'demo') =>
    request(`/api/briefing?role=${encodeURIComponent(role)}&user_id=${encodeURIComponent(userId)}`),
  getDecisions: (userId = 'demo', cutoffDate = '2099-12-31') =>
    request(`/api/decisions?user_id=${encodeURIComponent(userId)}&cutoff_date=${encodeURIComponent(cutoffDate)}`),
  getActions: (userId = 'demo') =>
    request(`/api/actions/pending?user_id=${encodeURIComponent(userId)}`),
  getCalendar: (userId = 'demo') =>
    request(`/api/calendar?user_id=${encodeURIComponent(userId)}`),
  getSla: (userId = 'demo') =>
    request(`/api/sla?user_id=${encodeURIComponent(userId)}`),
  getBudget: (role = 'admin', userId = 'demo') =>
    request(`/api/budget?role=${encodeURIComponent(role)}&user_id=${encodeURIComponent(userId)}`),
  getConversations: (userId = 'demo') =>
    request(`/api/conversations?user_id=${encodeURIComponent(userId)}`),
  correctSentence: (sentenceId, newLabel) =>
    request(`/api/sentences/${sentenceId}/correct`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ new_label: newLabel }),
    }),
  liveIngest: (formData) =>
    request('/api/live/ingest', { method: 'POST', body: formData }),
  simulateSync: () =>
    request('/api/live/simulate', { method: 'POST' }),
  getOverview: (userId = 'demo') =>
    request(`/api/overview?user_id=${encodeURIComponent(userId)}`),
  exportReport: (role = 'admin', userId = 'demo') =>
    request(`/api/export?role=${encodeURIComponent(role)}&user_id=${encodeURIComponent(userId)}`),
  googleStatus: () => request('/api/auth/google/status'),
  googleLogin: () => request('/api/auth/google/login', { method: 'POST' }),
  imapLogin: (email, appPassword, imapHost) =>
    request('/api/auth/imap/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, app_password: appPassword, imap_host: imapHost || null }),
    }),
  authStatus: (userId) => request(`/api/auth/status/${encodeURIComponent(userId)}`),
  syncNow: (userId) => request(`/api/auth/sync/${encodeURIComponent(userId)}`, { method: 'POST' }),
  logout: (userId) => request(`/api/auth/logout/${encodeURIComponent(userId)}`, { method: 'POST' }),
  wipeData: (userId) => request(`/api/auth/wipe/${encodeURIComponent(userId)}`, { method: 'DELETE' }),
};
