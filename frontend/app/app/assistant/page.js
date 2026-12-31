"use client";

import { useEffect, useState } from "react";
import { Check, Lightbulb, MessageSquareText, Send, ShieldCheck, X } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney } from "@/lib/money";
import StatusBadge from "@/components/ui/StatusBadge";

const SUGGESTED_QUESTIONS = {
  en: [
    "How much can I safely spend on restocking?",
    "Who owes me money right now?",
    "Did my shop make real profit in the last 30 days?",
    "Where are my biggest expenses going?",
    "What should I focus on tomorrow?",
  ],
  sw: [
    "Ninaweza kutumia kiasi gani kwa usalama kununua mzigo?",
    "Ni wateja gani wanaonidai sasa hivi?",
    "Je, duka langu limepata faida mwezi huu?",
    "Matumizi yangu makubwa yanaenda wapi?",
    "Nifanye nini kesho ili kuboresha biashara?",
  ],
};

export default function AssistantPage() {
  const { activeBusiness, activeBusinessId, lang, refreshTick, showToast } = useApp();
  const [recs, setRecs] = useState([]);
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [asking, setAsking] = useState(false);

  useEffect(() => {
    if (!activeBusinessId) return;
    let alive = true;
    async function load() {
      const [r, hist] = await Promise.all([
        apiRequest(`/businesses/${activeBusinessId}/ai/recommendations`),
        apiRequest(`/businesses/${activeBusinessId}/ai/history`).catch(() => []),
      ]);
      if (!alive) return;
      setRecs(r || []);
      if (hist?.length && messages.length === 0) {
        setMessages(
          hist
            .slice(0, 5)
            .reverse()
            .map((h) => ({
              id: h.id,
              question: h.question,
              answer: h.answer,
              provider: h.provider,
              evidence: [],
              warnings: [],
            }))
        );
      }
    }
    load();
    return () => { alive = false; };
  }, [activeBusinessId, refreshTick]);

  const curr = activeBusiness?.currency || "KES";

  async function askQuestion(qText) {
    const clean = (qText || question).trim();
    if (!clean || !activeBusinessId) return;
    setAsking(true);
    setQuestion("");
    try {
      const res = await apiRequest(`/businesses/${activeBusinessId}/ai/ask`, {
        method: "POST",
        body: { question: clean, language: lang },
      });
      setMessages((prev) => [
        ...prev,
        {
          id: res.run_id || Date.now(),
          question: clean,
          answer: res.answer,
          provider: res.provider,
          blocked: res.blocked,
          evidence: res.supporting_evidence || [],
          warnings: res.data_completeness_warnings || [],
        },
      ]);
    } catch (err) {
      showToast(err.message || "Could not answer right now.", "error");
    } finally {
      setAsking(false);
    }
  }

  async function updateRecStatus(recId, status) {
    try {
      await apiRequest(`/businesses/${activeBusinessId}/ai/recommendations/${recId}`, {
        method: "PATCH",
        body: { status },
      });
      setRecs((prev) => prev.filter((r) => r.id !== recId));
      showToast(status === "resolved" ? "Action marked as completed." : "Action dismissed.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-ink">
          {lang === "sw" ? "Mshauri wa Biashara na Hatua za Leo" : "Business Advisor & Action Plan"}
        </h1>
        <p className="text-sm text-stone-500">
          Every answer and action plan is grounded strictly in your verified shop records — zero guesswork, zero fabricated numbers.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Prioritized Action Plan */}
        <div className="space-y-4 lg:col-span-5">
          <div className="flex items-center gap-2">
            <Lightbulb className="h-4 w-4 text-forest" />
            <h2 className="text-base font-bold text-ink">Prioritized Actions ({recs.length})</h2>
          </div>

          {recs.length === 0 ? (
            <div className="card p-6 text-sm text-stone-600">
              No urgent issues detected. Your cash, stock, and customer credit are in good shape!
            </div>
          ) : (
            recs.map((r) => (
              <div key={r.id} className="card p-5">
                <div className="flex items-start justify-between gap-2">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-stone-400">
                    {r.category.replace("_", " ")}
                  </span>
                  <StatusBadge status={r.priority} />
                </div>
                <h3 className="mt-1.5 text-sm font-bold text-ink">{r.title}</h3>
                <p className="mt-1.5 text-xs leading-relaxed text-stone-600">{r.explanation}</p>

                {r.financial_impact_minor != null && r.financial_impact_minor > 0 && (
                  <div className="mt-3 rounded-xl bg-paper px-3 py-2 text-xs">
                    <span className="text-stone-500">Financial impact: </span>
                    <strong className="text-ink tabular-nums">{formatMoney(r.financial_impact_minor, curr)}</strong>
                    <span className="ml-2 text-stone-400">· Confidence: {r.confidence}</span>
                  </div>
                )}

                <div className="mt-3 rounded-xl bg-forest-soft px-3 py-2 text-xs font-semibold text-forest">
                  Recommended step: {r.required_user_action}
                </div>

                <div className="mt-3 flex items-center justify-between text-[11px] text-stone-400">
                  <span>{r.reassessment_condition}</span>
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      onClick={() => updateRecStatus(r.id, "resolved")}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-50 px-2 py-1 font-bold text-emerald-800 hover:bg-emerald-100"
                    >
                      <Check className="h-3 w-3" /> Done
                    </button>
                    <button
                      type="button"
                      onClick={() => updateRecStatus(r.id, "dismissed")}
                      className="inline-flex items-center gap-1 rounded-lg bg-stone-100 px-2 py-1 font-semibold text-stone-600 hover:bg-stone-200"
                    >
                      <X className="h-3 w-3" /> Hide
                    </button>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>

        {/* Right: Grounded Business Q&A */}
        <div className="card flex flex-col p-6 lg:col-span-7">
          <div className="flex items-center justify-between border-b border-stone-200 pb-4">
            <div className="flex items-center gap-2">
              <MessageSquareText className="h-5 w-5 text-forest" />
              <div>
                <h2 className="text-base font-bold text-ink">
                  {lang === "sw" ? "Uliza Kuhusu Biashara Yako" : "Ask About Your Shop"}
                </h2>
                <p className="text-xs text-stone-500">
                  Answers read strictly from your shop&apos;s verified records. Read-only &amp; private.
                </p>
              </div>
            </div>
            <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-forest-soft px-2.5 py-1 text-[11px] font-bold text-forest">
              <ShieldCheck className="h-3.5 w-3.5" /> Grounded
            </span>
          </div>

          {/* 1-Tap Suggested Questions */}
          <div className="mt-4 flex flex-wrap gap-2">
            {(SUGGESTED_QUESTIONS[lang] || SUGGESTED_QUESTIONS.en).map((q) => (
              <button
                key={q}
                type="button"
                disabled={asking}
                onClick={() => askQuestion(q)}
                className="rounded-full border border-stone-200 bg-paper px-3 py-1.5 text-xs font-semibold text-stone-700 transition hover:border-forest hover:bg-forest-soft hover:text-forest"
              >
                {q}
              </button>
            ))}
          </div>

          {/* Conversation Thread */}
          <div className="mt-5 flex-1 space-y-4 overflow-y-auto max-h-[460px] pr-1">
            {messages.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-stone-200 bg-paper p-8 text-center text-sm text-stone-500">
                Tap any question above or type your own below to get an instant explanation backed by your shop numbers.
              </div>
            ) : (
              messages.map((m) => (
                <div key={m.id} className="space-y-2.5">
                  <div className="ml-auto max-w-[85%] rounded-2xl rounded-tr-sm bg-forest px-4 py-2.5 text-sm font-medium text-white">
                    {m.question}
                  </div>
                  <div className={`max-w-[95%] rounded-2xl rounded-tl-sm border p-4 text-sm leading-relaxed ${m.blocked ? "border-red-200 bg-red-50 text-red-900" : "border-stone-200 bg-paper text-ink"}`}>
                    <div className="whitespace-pre-line">{m.answer.replace(/\*\*/g, "")}</div>
                    {m.evidence?.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-2 border-t border-stone-200/80 pt-3">
                        {m.evidence.map((ev, idx) => (
                          <span key={idx} className="rounded-lg bg-white px-2.5 py-1 text-[11px] border border-stone-200">
                            <span className="text-stone-500">{ev.label}: </span>
                            <strong className="text-ink tabular-nums">{ev.value}</strong>
                          </span>
                        ))}
                      </div>
                    )}
                    {m.warnings?.length > 0 && (
                      <div className="mt-2.5 text-[11px] font-medium text-amber-800">
                        Note: {m.warnings.join(" ")}
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>

          {/* Input Bar */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              askQuestion();
            }}
            className="mt-4 flex gap-2 border-t border-stone-200 pt-4"
          >
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={lang === "sw" ? "Andika swali kuhusu pesa, madeni au stoo..." : "Ask about your cash, profit, stock, or customer debts..."}
              className="input-field flex-1"
            />
            <button type="submit" disabled={asking || !question.trim()} className="btn-primary px-5">
              <Send className="h-4 w-4" />
              <span>{asking ? "Checking..." : "Ask"}</span>
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
