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

