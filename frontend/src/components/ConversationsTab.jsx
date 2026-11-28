import { useState, useEffect } from 'react';
import { MessageSquare, Tag, Paperclip } from 'lucide-react';
import { api } from '../api';

export default function ConversationsTab({ userId }) {
  const [threads, setThreads] = useState([]);
  const [classes, setClasses] = useState([]);
  const [selectedTid, setSelectedTid] = useState('');
  const [feedbackMsg, setFeedbackMsg] = useState('');

  const load = () => {
    api.getConversations(userId).then((res) => {
      const ths = res.threads || [];
      setThreads(ths);
      setClasses(res.sentence_classes || []);
      if (ths.length && !ths.find((t) => t.thread_id === selectedTid)) {
        setSelectedTid(ths[0].thread_id);
      }
    }).catch(() => {});
  };

  useEffect(() => {
    setSelectedTid('');
    load();
  }, [userId]);

  const activeThread = threads.find((t) => t.thread_id === selectedTid) || threads[0];

  const handleCorrect = async (sentenceId, newLabel) => {
    try {
      const res = await api.correctSentence(sentenceId, newLabel);
      if (res.success) {
        setFeedbackMsg(`Saved! Updated ${res.old_label} → ${res.new_label}`);
        load();
      }
    } catch {}
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <MessageSquare className="w-5 h-5 text-indigo-400" />
            Browse Email Conversations
          </h2>
          <p className="text-sm text-slate-400 mt-1">
            View complete email chains in chronological order and teach the AI by verifying sentence tags.
          </p>
        </div>

        {feedbackMsg && (
          <div className="text-xs px-3 py-2 rounded-lg bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
            {feedbackMsg}
          </div>
        )}

        {threads.length > 0 ? (
          <>
            <select
              value={activeThread?.thread_id || ''}
              onChange={(e) => setSelectedTid(e.target.value)}
              className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3.5 py-2.5 text-sm text-slate-200"
            >
              {threads.map((t) => (
                <option key={t.thread_id} value={t.thread_id}>
                  {t.subject} ({t.predicted_status.replace('_', ' ')})
                </option>
              ))}
            </select>

            <div className="space-y-4">
              {activeThread?.emails?.map((em, idx) => (
                <div key={em.email_id} className="rounded-xl border border-slate-800 bg-slate-950/60 p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-indigo-300">
                      {idx === 0 ? 'Started Conversation' : 'Reply'} • {em.meta?.role} ({em.meta?.date})
                    </span>
                    <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 uppercase text-[10px]">
                      {em.security_level}
                    </span>
                  </div>
                  <div className="text-sm font-medium text-white">{em.subject}</div>
                  <div className="text-xs text-slate-400">From: {em.sender}</div>
                  <div className="text-sm text-slate-200 bg-slate-900/80 p-3.5 rounded-lg border border-slate-800/80 whitespace-pre-wrap">
                    {em.cleaned_body}
                  </div>
                  {em.attachments && (
                    <div className="text-xs text-amber-300 flex items-center gap-1.5">
                      <Paperclip className="w-3.5 h-3.5" />
                      {em.attachments}
                    </div>
                  )}

                  {em.sentences?.length > 0 && (
                    <details className="pt-1">
                      <summary className="text-xs text-indigo-400 cursor-pointer flex items-center gap-1.5 select-none">
                        <Tag className="w-3.5 h-3.5" />
                        Teach the AI (Verify / Fix Sentence Tags)
                      </summary>
                      <div className="mt-3 space-y-2">
                        {em.sentences.map((s) => (
                          <div key={s.sentence_id} className="flex flex-wrap items-center justify-between gap-2 bg-slate-900 p-2.5 rounded border border-slate-800 text-xs">
                            <span className="text-slate-300 flex-1">{s.text}</span>
                            <select
                              value={s.tag || 'OTHER'}
                              onChange={(e) => handleCorrect(s.sentence_id, e.target.value)}
                              className="rounded bg-slate-950 border border-slate-700 px-2 py-1 text-indigo-300 font-medium"
                            >
                              {classes.map((cls) => (
                                <option key={cls} value={cls}>{cls}</option>
                              ))}
                            </select>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                </div>
              ))}
            </div>
          </>
        ) : (
          <p className="text-sm text-slate-400">No conversations found in this mailbox yet.</p>
        )}
      </div>
    </div>
  );
}
