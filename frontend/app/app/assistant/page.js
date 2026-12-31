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

