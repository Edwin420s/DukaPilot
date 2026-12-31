"use client";

import { formatMoney } from "@/lib/money";

export default function MoneyCompositionBar({ slices = [], currency = "KES", compact = false }) {
  const active = slices.filter((s) => s.amount_minor > 0);
  if (active.length === 0) {
    return (
      <div className="rounded-xl bg-paper px-3 py-2.5 text-xs text-stone-500">
        Record sales, restocks, and expenses to see where every shilling flows.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {/* Proportional stacked horizontal flow bar */}
      <div className={`flex w-full overflow-hidden rounded-full bg-stone-100 ${compact ? "h-2.5" : "h-3.5"}`}>
        {active.map((s) => (
          <div
            key={s.key}
            style={{ width: `${Math.max(s.pct, 3)}%`, backgroundColor: s.color }}
            className="h-full transition-all duration-500 first:rounded-l-full last:rounded-r-full"
            title={`${s.label}: ${formatMoney(s.amount_minor, currency)} (${s.pct}%)`}
          />
        ))}
      </div>

      {/* Clear non-technical legend */}
      <div className={`grid gap-2 ${compact ? "grid-cols-2" : "grid-cols-2 sm:grid-cols-4"}`}>
        {slices.map((s) => (
          <div key={s.key} className="flex items-start gap-2 rounded-xl bg-paper/80 px-2.5 py-2">
            <span className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: s.color }} />
            <div className="min-w-0">
              <div className="truncate text-[11px] font-medium text-stone-500">{s.label}</div>
              <div className="text-xs font-bold text-ink tabular-nums">
                {formatMoney(s.amount_minor, currency)}
                <span className="ml-1 text-[10px] font-semibold text-stone-400">({s.pct}%)</span>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
