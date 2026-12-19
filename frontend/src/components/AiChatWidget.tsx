import React, { useState, useRef, useEffect } from "react";
import { MessageCircleQuestion, Send, X } from "lucide-react";
import { askAssistant } from "@/lib/api";

interface Message {
  role: "user" | "assistant";
  text: string;
}

const QUESTIONS = ["Neden bu karar verildi?", "Risk ne kadar?", "Onay şansımı nasıl artırırım?"];

/** Remounted (via key) for every evaluation, so the conversation always matches the result. */
export default function AiChatWidget({ applicationId }: { applicationId?: number }) {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [waiting, setWaiting] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (open) endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages, open]);

  const ask = async (question: string) => {
    const text = question.trim();
    if (!text || waiting) return;
    setMessages((m) => [...m, { role: "user", text }]);
    setInput("");
    setWaiting(true);
    let answer: string;
    try {
      answer = (await askAssistant(text, applicationId)).answer;
    } catch (err: unknown) {
      answer = err instanceof Error ? err.message : "Yanıt alınamadı. Lütfen tekrar deneyin.";
    }
    setMessages((m) => [...m, { role: "assistant", text: answer }]);
    setWaiting(false);
  };

  return (
    <div className="fixed bottom-5 right-5 z-40 print:hidden flex flex-col items-end">
      {open && (
        <div role="dialog" aria-label="Yardım" className="mb-3 w-[min(360px,calc(100vw-2.5rem))] bg-white dark:bg-dark-800 rounded-2xl border border-slate-200 dark:border-dark-700 shadow-2xl overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 dark:border-dark-700 flex justify-between items-center">
            <h3 className="font-bold text-slate-800 dark:text-white">Sonucu Sor</h3>
            <button onClick={() => setOpen(false)} aria-label="Kapat" className="p-1 rounded text-slate-500 hover:bg-slate-100 dark:hover:bg-dark-700"><X size={18} /></button>
          </div>
          <div className="h-[300px] p-4 overflow-y-auto space-y-3 text-sm" aria-live="polite">
            <p className="text-slate-600 dark:text-slate-300">
              {applicationId ? "Sonuçla ilgili bir soru seçin veya yazın:" : "Önce bir başvuruyu değerlendirin, ardından sonucu burada sorabilirsiniz."}
            </p>
            {messages.map((m, i) => (
              <div key={i} className={`p-3 rounded-xl max-w-[90%] w-fit ${m.role === "user" ? "ml-auto bg-brand-600 text-white" : "bg-slate-100 dark:bg-dark-900 text-slate-800 dark:text-slate-200"}`}>
                {m.text}
              </div>
            ))}
            {applicationId && !waiting && (
              <div className="flex flex-wrap gap-2">
                {QUESTIONS.map((q) => (
                  <button key={q} onClick={() => ask(q)} className="px-3 py-1.5 rounded-full border border-brand-300 dark:border-brand-700 text-brand-700 dark:text-brand-300 hover:bg-brand-50 dark:hover:bg-brand-900/20">{q}</button>
                ))}
              </div>
            )}
            <div ref={endRef} />
          </div>
          <form onSubmit={(e) => { e.preventDefault(); ask(input); }} className="p-3 border-t border-slate-200 dark:border-dark-700 flex gap-2">
            <input value={input} onChange={(e) => setInput(e.target.value)} aria-label="Sorunuz" placeholder="Sorunuzu yazın" maxLength={300} className="flex-1 min-w-0 px-3 py-2 rounded-lg bg-slate-50 dark:bg-dark-900 border border-slate-300 dark:border-dark-600 text-sm text-slate-900 dark:text-white focus:ring-2 focus:ring-brand-500 outline-none" />
            <button type="submit" disabled={!input.trim() || waiting} aria-label="Gönder" className="px-3 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-50 text-white"><Send size={16} /></button>
          </form>
        </div>
      )}
      <button onClick={() => setOpen(!open)} aria-expanded={open} className="flex items-center gap-2 px-4 py-3 rounded-full bg-brand-600 hover:bg-brand-700 text-white font-semibold shadow-xl transition">
        {open ? <X size={20} /> : <MessageCircleQuestion size={20} />} {open ? "Kapat" : "Soru Sor"}
      </button>
    </div>
  );
}
