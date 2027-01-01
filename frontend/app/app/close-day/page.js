"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  Flame,
  MoonStar,
  Send,
  Share2,
  Sparkles,
  Users,
  Wallet,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney } from "@/lib/money";

export default function DailyClosePage() {
  const { activeBusiness, activeBusinessId, lang, pendingOps, refreshTick, showToast, triggerRefresh } = useApp();
  const [data, setData] = useState(null);
  const [goals, setGoals] = useState(null);
  const [loading, setLoading] = useState(true);
  const [step, setStep] = useState(1);

  // Step 2 cash count state
  const [selectedAccountId, setSelectedAccountId] = useState("");
  const [countedMajor, setCountedMajor] = useState("");
  const [countNote, setCountNote] = useState("");
  const [postingCount, setPostingCount] = useState(false);
  const [countDone, setCountDone] = useState(null);

  // Step 3 dispatch state
  const [channel, setChannel] = useState("sms"); // sms | email
  const [recipientPhone, setRecipientPhone] = useState("");
  const [recipientEmail, setRecipientEmail] = useState("");
  const [sendingSummary, setSendingSummary] = useState(false);
  const [sendResult, setSendResult] = useState(null);

  const cur = activeBusiness?.currency || "KES";

  const loadCloseSummary = useCallback(async () => {
    if (!activeBusinessId) return;
    setLoading(true);
    try {
      const [res, g] = await Promise.all([
        apiRequest(`/businesses/${activeBusinessId}/daily-close?language=${lang}`),
        apiRequest(`/businesses/${activeBusinessId}/goals`).catch(() => null),
      ]);
      setData(res);
      setGoals(g);
      const list = res?.accounts_checklist || [];
      const cashAcct = list.find((a) => a.account_type === "cash") || list[0];
      if (cashAcct) {
        setSelectedAccountId(cashAcct.account_id);
        setCountedMajor(String((cashAcct.expected_balance_minor || 0) / 100));
      }
      if (activeBusiness?.phone && !recipientPhone) setRecipientPhone(activeBusiness.phone);
      if (activeBusiness?.email && !recipientEmail) setRecipientEmail(activeBusiness.email);
    } catch (err) {
      showToast(err.message || "Could not load daily close summary", "error");
    } finally {
      setLoading(false);
    }
  }, [activeBusinessId, activeBusiness?.phone, activeBusiness?.email, lang, recipientEmail, recipientPhone, showToast]);

  useEffect(() => {
    loadCloseSummary();
  }, [loadCloseSummary, refreshTick]);

  const activeAccount = (data?.accounts_checklist || []).find((a) => a.account_id === selectedAccountId) || null;
  const expectedMinor = activeAccount?.expected_balance_minor || 0;
  const countedMinor = Math.round(Number(countedMajor || 0) * 100);
  const varianceMinor = countedMinor - expectedMinor;

  function handleAccountChange(nextId) {
    setSelectedAccountId(nextId);
    const found = (data?.accounts_checklist || []).find((a) => a.account_id === nextId);
    if (found) setCountedMajor(String((found.expected_balance_minor || 0) / 100));
  }

  async function handleConfirmCashCount(e) {
    e.preventDefault();
    if (!activeBusinessId || !selectedAccountId) return;
    setPostingCount(true);
    try {
      const rec = await apiRequest(`/businesses/${activeBusinessId}/reconciliations`, {
        method: "POST",
        body: {
          account_id: selectedAccountId,
          counted_balance_minor: countedMinor,
          notes: countNote.trim() || "Evening Daily Close count",
        },
      });
      const completed = await apiRequest(`/businesses/${activeBusinessId}/reconciliations/${rec.id}/complete`, {
        method: "POST",
        body: { notes: countNote.trim() || "Completed via Guided Daily Close" },
      });
      setCountDone(completed);
      triggerRefresh();
      showToast("Cash count confirmed and posted cleanly to your ledger!");
      setStep(3);
    } catch (err) {
      showToast(err.message || "Could not complete cash count", "error");
    } finally {
      setPostingCount(false);
    }
  }

  async function handleSendEveningSummary() {
    if (!activeBusinessId) return;
    setSendingSummary(true);
    try {
      const res = await apiRequest(`/businesses/${activeBusinessId}/daily-close/send-summary`, {
        method: "POST",
        body: {
          channel,
          language: lang,
          recipient_phone: recipientPhone.trim(),
          recipient_email: recipientEmail.trim(),
        },
      });
      setSendResult(res);
      showToast(`Evening summary queued via ${channel.toUpperCase()}!`);
    } catch (err) {
      showToast(err.message || "Could not dispatch evening summary", "error");
    } finally {
      setSendingSummary(false);
    }
  }

  const offlineWaitingCount = pendingOps.filter((o) => o.status !== "confirmed").length;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-forest-soft px-3 py-1 text-xs font-bold text-forest">
            <MoonStar className="h-3.5 w-3.5" />
            {lang === "sw" ? "Ratiba ya Kufunga Duka · Dakika 2" : "Guided 2-Minute Daily Close Ritual"}
          </div>
          <h1 className="mt-2 text-2xl font-extrabold tracking-tight text-ink">
            {lang === "sw" ? "Funga Siku kwa Uhakika" : "Close Your Shop Day Cleanly"}
          </h1>
          <p className="text-sm text-stone-500">
            Review today&apos;s totals, verify your physical cash drawer, and send yourself tomorrow&apos;s action plan.
          </p>
        </div>
        {goals?.current_streak_days > 0 && (
          <div className="flex items-center gap-2 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-2.5">
            <Flame className="h-5 w-5 text-amber-600" />
            <div>
              <div className="text-xs font-bold text-amber-900">{goals.current_streak_days}-Day Recording Streak</div>
              <div className="text-[11px] text-amber-700">Consistent daily books = sharper forecasts</div>
            </div>
          </div>
        )}
      </div>

      {/* Offline Pending Warning */}
      {offlineWaitingCount > 0 && (
        <div className="flex items-start gap-3 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
          <div>
            <div className="font-bold">
              {offlineWaitingCount} offline transaction(s) are still pending sync on this device
            </div>
            <p className="mt-0.5 text-xs text-amber-800">
              Sync pending offline entries before finalizing your cash drawer count so expected cash matches your till.
            </p>
          </div>
        </div>
      )}

      {/* Calm 3-Step Stepper */}
      <div className="grid grid-cols-3 gap-2">
        {[
          { n: 1, title: lang === "sw" ? "1. Muhtasari wa Leo" : "1. Review Today" },
          { n: 2, title: lang === "sw" ? "2. Hesabu Cash" : "2. Count Cash Box" },
          { n: 3, title: lang === "sw" ? "3. Mpango wa Kesho" : "3. Tomorrow & Send" },
        ].map((s) => (
          <button
            key={s.n}
            type="button"
            onClick={() => setStep(s.n)}
            className={`rounded-2xl border px-3 py-3 text-left text-xs font-bold transition sm:text-sm ${
              step === s.n
                ? "border-forest bg-forest text-white shadow-sm"
                : step > s.n
                ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                : "border-stone-200 bg-white text-stone-500 hover:bg-stone-50"
            }`}
          >
            {s.title}
          </button>
        ))}
      </div>

      {loading || !data ? (
        <div className="card p-10 text-center text-sm text-stone-500">Preparing today&apos;s closing checklist...</div>
      ) : (
        <>
          {/* STEP 1: TODAY'S SUMMARY */}
          {step === 1 && (
            <div className="space-y-5">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="card p-4">
                  <div className="text-xs font-bold uppercase tracking-wider text-stone-400">Received Today</div>
                  <div className="mt-1 tabular-nums text-2xl font-extrabold text-forest">
                    {formatMoney(data.today?.money_received_minor || 0, cur)}
                  </div>
                  <div className="mt-1 text-xs text-stone-500">Cash &amp; M-Pesa inflows</div>
                </div>
                <div className="card p-4">
                  <div className="text-xs font-bold uppercase tracking-wider text-stone-400">Shop Spend Today</div>
                  <div className="mt-1 tabular-nums text-2xl font-extrabold text-ink">
                    {formatMoney(data.today?.money_spent_minor || 0, cur)}
                  </div>
                  <div className="mt-1 text-xs text-stone-500">
                    Personal drawings: {formatMoney(data.today?.personal_withdrawals_minor || 0, cur)}
                  </div>
                </div>
                <div className="card p-4">
                  <div className="text-xs font-bold uppercase tracking-wider text-stone-400">Actual Cash &amp; M-Pesa</div>
                  <div className="mt-1 tabular-nums text-2xl font-extrabold text-ink">
                    {formatMoney(data.available_cash_minor || 0, cur)}
                  </div>
                  <div className="mt-1 text-xs text-stone-500">
                    Shop Health: {data.health?.score}/100 ({data.health?.rating})
                  </div>
                </div>
                <div className="card p-4">
                  <div className="text-xs font-bold uppercase tracking-wider text-stone-400">Safe to Spend Now</div>
                  <div className="mt-1 tabular-nums text-2xl font-extrabold text-forest">
                    {formatMoney(data.safe_to_spend_minor || 0, cur)}
                  </div>
                  <div className="mt-1 text-xs text-stone-500">After bills &amp; reserve</div>
                </div>
              </div>

              {/* Per-Staff Activity Today */}
              <div className="card p-5">
                <div className="flex items-center justify-between">
                  <h2 className="flex items-center gap-2 text-sm font-extrabold text-ink">
                    <Users className="h-4 w-4 text-forest" />
                    Staff Activity Today
                  </h2>
                  <Link href="/app/team" className="text-xs font-semibold text-forest hover:underline">
                    30-Day Staff Accountability →
                  </Link>
                </div>
                {data.staff_today?.length > 0 ? (
                  <div className="mt-3 divide-y divide-stone-100">
                    {data.staff_today.map((st) => (
                      <div key={st.user_id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                        <div>
                          <div className="font-semibold text-ink">
                            {st.full_name}{" "}
                            <span className="rounded bg-stone-100 px-1.5 py-0.5 text-[10px] font-bold uppercase text-stone-600">
                              {st.role}
                            </span>
                          </div>
                          <div className="text-xs text-stone-500">
                            {st.sales_count} sale(s) · Cash {formatMoney(st.cash_collected_minor, cur)} · M-Pesa{" "}
                            {formatMoney(st.mpesa_collected_minor, cur)}
                          </div>
                        </div>
                        <div className="tabular-nums font-extrabold text-forest">
                          {formatMoney(st.sales_total_minor, cur)}
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="mt-2 text-xs text-stone-500">No staff transactions posted yet today.</p>
                )}
              </div>

              <div className="flex justify-end">
                <button type="button" onClick={() => setStep(2)} className="btn-primary px-6 py-3">
                  Next: Count Cash Box
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}

          {/* STEP 2: 1-MINUTE CASH DRAWER COUNT */}
          {step === 2 && (
            <div className="card p-5 sm:p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-forest">
                  <Wallet className="h-5 w-5" />
                  <h2 className="text-base font-extrabold text-ink">Count Physical Cash or M-Pesa Till</h2>
                </div>
                {data.all_reconciled_today && (
                  <span className="rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-bold text-emerald-800">
                    All accounts counted today ✓
                  </span>
                )}
              </div>
              <p className="mt-1 text-xs text-stone-500">
                Choose the account you are counting right now. DukaPilot compares your actual count against the ledger
                and posts any adjustment cleanly.
              </p>

              {/* Account Selector Pills */}
              <div className="mt-4 flex flex-wrap gap-2">
                {(data.accounts_checklist || []).map((acc) => (
                  <button
                    key={acc.account_id}
                    type="button"
                    onClick={() => handleAccountChange(acc.account_id)}
                    className={`rounded-xl border px-3 py-2 text-xs font-bold transition ${
                      selectedAccountId === acc.account_id
                        ? "border-forest bg-forest text-white"
                        : "border-stone-200 bg-white text-stone-700 hover:bg-stone-50"
                    }`}
                  >
                    {acc.name} {acc.reconciled_today ? "✓" : ""}
                  </button>
                ))}
              </div>

              <form onSubmit={handleConfirmCashCount} className="mt-5 space-y-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="rounded-2xl bg-stone-50 p-4">
                    <div className="text-xs font-bold uppercase tracking-wider text-stone-400">
                      Ledger Expected Balance
                    </div>
                    <div className="mt-1 tabular-nums text-2xl font-extrabold text-ink">
                      {formatMoney(expectedMinor, cur)}
                    </div>
                  </div>
                  <div>
                    <label className="label-text">Actual Counted Balance ({cur})</label>
                    <input
                      type="number"
                      step="0.01"
                      required
                      value={countedMajor}
                      onChange={(e) => setCountedMajor(e.target.value)}
                      className="input-field text-lg font-extrabold tabular-nums"
                    />
                  </div>
                </div>

                {/* Live Variance Indicator */}
                <div
                  className={`rounded-2xl border p-4 ${
                    varianceMinor === 0
                      ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                      : varianceMinor < 0
                      ? "border-red-200 bg-red-50 text-red-900"
                      : "border-amber-200 bg-amber-50 text-amber-900"
                  }`}
                >
                  <div className="text-xs font-bold uppercase">Live Count Check</div>
                  <div className="mt-1 flex items-baseline justify-between gap-2">
                    <span className="text-sm font-semibold">
                      {varianceMinor === 0
                        ? "Exact match — balances to the shilling!"
                        : varianceMinor < 0
                        ? "Drawer is short compared to ledger"
                        : "Drawer has extra cash compared to ledger"}
                    </span>
                    <span className="tabular-nums text-lg font-extrabold">
                      {varianceMinor > 0 ? "+" : ""}
                      {formatMoney(varianceMinor, cur)}
                    </span>
                  </div>
                </div>

                <div>
                  <label className="label-text">Closing Note (optional)</label>
                  <input
                    type="text"
                    value={countNote}
                    onChange={(e) => setCountNote(e.target.value)}
                    placeholder="e.g. Verified with evening cashier before locking up"
                    className="input-field"
                  />
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
                  <button type="button" onClick={() => setStep(3)} className="btn-secondary text-xs">
                    Skip Count for Now →
                  </button>
                  <button
                    type="submit"
                    disabled={postingCount || !selectedAccountId}
                    className="btn-primary px-6 py-3"
                  >
                    <ClipboardCheck className="h-4 w-4" />
                    {postingCount ? "Recording Count..." : "Confirm Count & Continue"}
                  </button>
                </div>
              </form>
            </div>
          )}

          {/* STEP 3: TOMORROW'S PLAN & EVENING WHATSAPP/SMS SUMMARY */}
          {step === 3 && (
            <div className="space-y-5">
              {countDone && (
                <div className="flex items-center gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-sm font-semibold text-emerald-900">
                  <CheckCircle2 className="h-5 w-5 text-emerald-700" />
                  <span>
                    Cash count saved ({countDone.status}) — variance {formatMoney(countDone.variance_minor || 0, cur)}.
                  </span>
                </div>
              )}

              <div className="grid gap-5 lg:grid-cols-2">
                {/* Tomorrow's Priorities */}
                <div className="card p-5">
                  <h2 className="flex items-center gap-2 text-base font-extrabold text-ink">
                    <Sparkles className="h-4 w-4 text-forest" />
                    Tomorrow&apos;s Priorities
                  </h2>
                  <ul className="mt-3 space-y-2.5">
                    {(data.tomorrow_priorities || []).map((item, idx) => (
                      <li
                        key={idx}
                        className="flex items-start gap-2.5 rounded-xl bg-stone-50 p-3 text-xs font-medium text-stone-700"
                      >
                        <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-forest text-[10px] font-bold text-white">
                          {idx + 1}
                        </span>
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                {/* Owner Evening Summary Preview + WhatsApp / SMS */}
                <div className="card p-5">
                  <h2 className="text-base font-extrabold text-ink">
                    {lang === "sw" ? "Muhtasari wa Jioni (WhatsApp / SMS)" : "Owner Evening Summary"}
                  </h2>
                  <pre className="mt-3 whitespace-pre-wrap rounded-xl border border-stone-200 bg-paper p-3.5 font-sans text-xs leading-relaxed text-ink">
                    {data.summary_text}
                  </pre>

                  <div className="mt-4 flex flex-wrap gap-2">
                    <a
                      href={data.whatsapp_summary_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn-primary flex-1 text-xs"
                    >
                      <Share2 className="h-4 w-4" />
                      Send on WhatsApp (1 Tap)
                    </a>
                  </div>

                  <div className="mt-4 space-y-2 border-t border-stone-100 pt-4">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-stone-500">Or queue via SMS / Email</span>
                      <div className="flex gap-1">
                        {["sms", "email"].map((ch) => (
                          <button
                            key={ch}
                            type="button"
                            onClick={() => setChannel(ch)}
                            className={`rounded-lg px-2.5 py-1 text-[11px] font-bold uppercase ${
                              channel === ch ? "bg-forest text-white" : "bg-stone-100 text-stone-600"
                            }`}
                          >
                            {ch}
                          </button>
                        ))}
                      </div>
                    </div>
                    {channel === "sms" ? (
                      <input
                        type="text"
                        value={recipientPhone}
                        onChange={(e) => setRecipientPhone(e.target.value)}
                        placeholder="+2547..."
                        className="input-field py-2 text-xs"
                      />
                    ) : (
                      <input
                        type="email"
                        value={recipientEmail}
                        onChange={(e) => setRecipientEmail(e.target.value)}
                        placeholder="owner@shop.co.ke"
                        className="input-field py-2 text-xs"
                      />
                    )}
                    <button
                      type="button"
                      disabled={sendingSummary}
                      onClick={handleSendEveningSummary}
                      className="btn-secondary w-full text-xs"
                    >
                      <Send className="h-3.5 w-3.5" />
                      {sendingSummary ? "Queueing Summary..." : `Queue ${channel.toUpperCase()} Evening Summary`}
                    </button>
                    {sendResult && (
                      <div className="rounded-xl bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-900">
                        Evening summary recorded! Status: <strong>{sendResult.status}</strong> ({sendResult.channel})
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
