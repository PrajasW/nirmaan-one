"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ArrowUp, Bot, Loader2, RotateCcw, Sparkles, Square, X } from "lucide-react";

import type { Role } from "@/lib/rbac";

type Msg = { role: "user" | "assistant"; content: string; tools?: string[]; error?: boolean };

const STAFF_SUGGESTIONS = [
  "Who is eligible for Impact Hiring right now?",
  "Which program has the highest dropout rate?",
  "Show me the journey of a beneficiary named Priya",
  "How many people moved from School Adoption to Skill Development?",
];

const VIEWER_SUGGESTIONS = [
  "Show me my current journey and progress",
  "Am I eligible for the next program?",
  "What programs does Nirmaan offer?",
  "How many learners has Nirmaan supported?",
];

const APP_LINK = /^\/(beneficiaries|programs|eligibility|reports|organization|map|match-review|settings|users)(\/[\w-]+)?\/?(\?.*)?$|^\/$/;

export function Assistant({ userId, userName, userRole }: { userId: string; userName: string; userRole: Role }) {
  const storageKey = `nirmaan-assistant-v1:${userId}`;
  const suggestions = userRole === "viewer" ? VIEWER_SUGGESTIONS : STAFF_SUGGESTIONS;
  const [open, setOpen] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Restore conversation scoped to this signed-in user.
  useEffect(() => {
    try {
      sessionStorage.removeItem("nirmaan-assistant-v1");
      const saved = sessionStorage.getItem(storageKey);
      setMsgs(saved ? JSON.parse(saved) : []);
    } catch {
      setMsgs([]);
    }
  }, [storageKey]);
  useEffect(() => {
    try {
      sessionStorage.setItem(storageKey, JSON.stringify(msgs.slice(-40)));
    } catch {}
    endRef.current?.scrollIntoView({ block: "end" });
  }, [msgs, storageKey]);

  // Ctrl/Cmd + J toggles the assistant; custom event lets other UI open it.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "j") {
        e.preventDefault();
        setOpen((o) => !o);
      }
      if (e.key === "Escape") setOpen(false);
    };
    const onOpen = () => setOpen(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener("open-assistant", onOpen);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("open-assistant", onOpen);
    };
  }, []);
  useEffect(() => {
    if (open) setTimeout(() => inputRef.current?.focus(), 50);
  }, [open]);

  const send = useCallback(
    async (text: string) => {
      const q = text.trim();
      if (!q || busy) return;
      setInput("");
      const history: Msg[] = [...msgs.filter((m) => !m.error), { role: "user", content: q }];
      setMsgs([...history, { role: "assistant", content: "", tools: [] }]);
      setBusy(true);
      const ac = new AbortController();
      abortRef.current = ac;

      const patch = (fn: (m: Msg) => Msg) =>
        setMsgs((all) => {
          const copy = [...all];
          copy[copy.length - 1] = fn(copy[copy.length - 1]);
          return copy;
        });

      try {
        const res = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ messages: history.filter((m) => m.content).map(({ role, content }) => ({ role, content })) }),
          signal: ac.signal,
        });
        if (!res.ok || !res.body) throw new Error(res.status === 401 ? "Your session expired — please sign in again." : `Request failed (${res.status})`);
        const reader = res.body.getReader();
        const dec = new TextDecoder();
        let buf = "";
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          let nl: number;
          while ((nl = buf.indexOf("\n")) >= 0) {
            const line = buf.slice(0, nl).trim();
            buf = buf.slice(nl + 1);
            if (!line) continue;
            const ev = JSON.parse(line) as { t: string; v?: string; label?: string };
            if (ev.t === "text") patch((m) => ({ ...m, content: m.content + ev.v }));
            else if (ev.t === "tool") patch((m) => ({ ...m, tools: [...(m.tools ?? []), ev.label!] }));
            else if (ev.t === "error") patch((m) => ({ ...m, content: (m.content ? m.content + "\n\n" : "") + ev.v, error: true }));
          }
        }
      } catch (e) {
        if ((e as Error).name !== "AbortError") patch((m) => ({ ...m, content: (e as Error).message, error: true }));
      } finally {
        setBusy(false);
        abortRef.current = null;
      }
    },
    [busy, msgs],
  );

  return (
    <>
      {!open && (
        <button
          onClick={() => setOpen(true)}
          className="fixed right-5 bottom-5 z-40 flex items-center gap-2 rounded-full bg-brand-700 py-3 pr-5 pl-4 text-sm font-medium text-white shadow-lg shadow-brand-900/20 transition hover:bg-brand-800 hover:shadow-xl md:hidden"
          style={{ marginBottom: "env(safe-area-inset-bottom, 0px)" }}
        >
          <Sparkles size={18} /> Ask Nirmaan AI
          <kbd className="ml-1 hidden rounded bg-white/15 px-1.5 py-0.5 text-[10px] sm:inline">Ctrl J</kbd>
        </button>
      )}

      {open && (
        <div className="fixed inset-0 z-50 flex flex-col bg-white sm:inset-auto sm:right-5 sm:bottom-5 sm:h-[min(640px,calc(100vh-40px))] sm:w-[420px] sm:rounded-2xl sm:border sm:border-line sm:shadow-2xl">
          <header className="flex items-center gap-3 border-b border-line px-4 py-3">
            <span className="grid size-8 place-items-center rounded-full bg-brand-700 text-white"><Bot size={17} /></span>
            <div className="flex-1">
              <div className="text-sm font-semibold">Nirmaan AI</div>
              <div className="text-[11px] text-muted">Answers from your live Nirmaan One data</div>
            </div>
            {msgs.length > 0 && (
              <button onClick={() => { abortRef.current?.abort(); setMsgs([]); }} className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100" title="New chat">
                <RotateCcw size={16} />
              </button>
            )}
            <button onClick={() => setOpen(false)} className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100" title="Close (Esc)">
              <X size={18} />
            </button>
          </header>

          <div className="flex-1 space-y-4 overflow-y-auto px-4 py-4">
            {msgs.length === 0 && (
              <div className="pt-4">
                <p className="text-sm text-slate-700">
                  Hi {userName.split(" ")[0]} 👋{" "}
                  {userRole === "viewer"
                    ? "Ask me about your journey, Nirmaan's programs, or organization impact."
                    : "Ask me anything about beneficiaries, programs, eligibility or outcomes."}
                </p>
                <div className="mt-4 space-y-2">
                  {suggestions.map((s) => (
                    <button key={s} onClick={() => send(s)} className="block w-full rounded-lg border border-line px-3 py-2 text-left text-sm text-slate-700 transition hover:border-brand-500 hover:bg-brand-50">
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {msgs.map((m, i) =>
              m.role === "user" ? (
                <div key={i} className="flex justify-end">
                  <div className="max-w-[85%] rounded-2xl rounded-br-md bg-brand-700 px-3.5 py-2 text-sm whitespace-pre-wrap text-white">{m.content}</div>
                </div>
              ) : (
                <div key={i} className="max-w-full">
                  {!!m.tools?.length && (
                    <div className="mb-1.5 flex flex-wrap gap-1">
                      {[...new Set(m.tools)].map((t) => (
                        <span key={t} className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">
                          {busy && i === msgs.length - 1 && !m.content ? <Loader2 size={10} className="animate-spin" /> : "✓"} {t}
                        </span>
                      ))}
                    </div>
                  )}
                  {m.content ? (
                    <div className={`chat-md text-sm leading-relaxed ${m.error ? "rounded-lg bg-amber-50 px-3 py-2 text-amber-900" : "text-slate-800"}`}>
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        components={{
                          a: ({ href, children }) =>
                            // Only render links to real app pages; anything else becomes plain text.
                            href && !APP_LINK.test(href) ? (
                              <span className="font-medium">{children}</span>
                            ) : href?.startsWith("/") ? (
                              <Link href={href} className="font-medium text-brand-700 underline decoration-brand-200 underline-offset-2 hover:decoration-brand-700">{children}</Link>
                            ) : (
                              <a href={href} target="_blank" rel="noreferrer" className="text-brand-700 underline">{children}</a>
                            ),
                          table: ({ children }) => <div className="my-2 overflow-x-auto"><table className="w-full text-xs">{children}</table></div>,
                        }}
                      >
                        {m.content}
                      </ReactMarkdown>
                    </div>
                  ) : busy && i === msgs.length - 1 ? (
                    <div className="flex items-center gap-2 text-sm text-muted"><Loader2 size={14} className="animate-spin" /> Thinking…</div>
                  ) : null}
                </div>
              ),
            )}
            <div ref={endRef} />
          </div>

          <form
            onSubmit={(e) => { e.preventDefault(); send(input); }}
            className="border-t border-line p-3"
            style={{ paddingBottom: "calc(0.75rem + env(safe-area-inset-bottom, 0px))" }}
          >
            <div className="flex items-end gap-2 rounded-xl border border-line px-3 py-2 focus-within:border-brand-600 focus-within:ring-2 focus-within:ring-brand-100">
              <textarea
                ref={inputRef}
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input); }
                }}
                placeholder="Ask about a beneficiary, program, eligibility…"
                className="max-h-32 flex-1 resize-none bg-transparent text-sm outline-none placeholder:text-slate-400"
              />
              {busy ? (
                <button type="button" onClick={() => abortRef.current?.abort()} className="grid size-8 place-items-center rounded-lg bg-slate-800 text-white" title="Stop">
                  <Square size={12} fill="currentColor" />
                </button>
              ) : (
                <button type="submit" disabled={!input.trim()} className="grid size-8 place-items-center rounded-lg bg-brand-700 text-white disabled:opacity-40" title="Send">
                  <ArrowUp size={16} />
                </button>
              )}
            </div>
            <p className="mt-1.5 text-center text-[10px] text-slate-400">AI can make mistakes — verify important details on the profile page.</p>
          </form>
        </div>
      )}
    </>
  );
}
