"use client";

import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatMoney } from "@/lib/money";

export default function CashTrajectoryChart({
  history = [],
  forecast = [],
  reserveFloorMinor = 0,
  currency = "KES",
  height = 240,
  compact = false,
}) {
  // Stitch last historical point into first forecast point so the trajectory line connects seamlessly
  const lastHist = history.length > 0 ? history[history.length - 1] : null;
  const chartData = [
    ...history.map((pt, idx) => {
      const isBridge = idx === history.length - 1;
      const major = Math.round((pt.actual_cash_minor || 0) / 100);
      return {
        label: pt.label,
        date: pt.date,
        actual: major,
        projected: isBridge ? major : null,
        optimistic: isBridge ? major : null,
        conservative: isBridge ? major : null,
        dueBills: 0,
        isForecast: false,
      };
    }),
    ...forecast.map((pt) => ({
      label: pt.label,
      date: pt.date,
      actual: null,
      projected: Math.round((pt.expected_cash_minor || 0) / 100),
      optimistic: Math.round((pt.optimistic_cash_minor || 0) / 100),
      conservative: Math.round((pt.conservative_cash_minor || 0) / 100),
      dueBills: Math.round((pt.scheduled_supplier_bills_minor || 0) / 100),
      isForecast: true,
    })),
  ];

  const reserveMajor = Math.round((reserveFloorMinor || 0) / 100);

  if (chartData.length === 0) {
    return (
      <div className="flex items-center justify-center rounded-2xl bg-paper text-xs text-stone-500" style={{ height }}>
        Record sales or opening cash to visualize your cash trajectory.
      </div>
    );
  }

  return (
    <div style={{ width: "100%", height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={chartData} margin={compact ? { top: 8, right: 6, left: -18, bottom: 0 } : { top: 10, right: 12, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="actualCashFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#114B3A" stopOpacity={0.22} />
              <stop offset="95%" stopColor="#114B3A" stopOpacity={0.01} />
            </linearGradient>
            <linearGradient id="forecastBandFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#10B981" stopOpacity={0.18} />
              <stop offset="95%" stopColor="#10B981" stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="#E8ECEA" vertical={false} />
          <XAxis
            dataKey="label"
            tick={{ fontSize: compact ? 10 : 11, fill: "#64746D" }}
            axisLine={false}
            tickLine={false}
            interval={compact ? 2 : "preserveStartEnd"}
          />
          <YAxis
            tick={{ fontSize: compact ? 10 : 11, fill: "#64746D" }}
            axisLine={false}
            tickLine={false}
            tickFormatter={(v) => (Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(0)}k` : `${v}`)}
          />
          <Tooltip
            content={({ active, payload }) => {
              if (!active || !payload || !payload.length) return null;
              const row = payload[0].payload;
              return (
                <div className="rounded-xl border border-stone-200 bg-white/95 px-3.5 py-2.5 text-xs shadow-elevated backdrop-blur">
                  <div className="flex items-center justify-between gap-3 font-bold text-ink">
                    <span>{row.label}</span>
                    <span className={`rounded-full px-2 py-0.5 text-[10px] ${row.isForecast ? "bg-emerald-50 text-emerald-700" : "bg-stone-100 text-stone-600"}`}>
                      {row.isForecast ? "ML Forecast" : "Actual"}
                    </span>
                  </div>
                  {row.actual !== null && (
                    <div className="mt-1.5 text-stone-700">
                      Actual Cash: <strong className="tabular-nums text-ink">{formatMoney(row.actual * 100, currency)}</strong>
                    </div>
                  )}
                  {row.isForecast && row.projected !== null && (
                    <div className="mt-1.5 space-y-0.5 text-stone-700">
                      <div>
                        Expected: <strong className="tabular-nums text-forest">{formatMoney(row.projected * 100, currency)}</strong>
                      </div>
                      <div className="text-[11px] text-stone-500 tabular-nums">
                        Range: {formatMoney(row.conservative * 100, currency)} – {formatMoney(row.optimistic * 100, currency)}
                      </div>
                      {row.dueBills > 0 && (
                        <div className="text-[11px] font-semibold text-amber-700 tabular-nums">
                          Supplier bill due: &minus;{formatMoney(row.dueBills * 100, currency)}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            }}
          />
          {reserveMajor > 0 && (
            <ReferenceLine
              y={reserveMajor}
              stroke="#D97706"
              strokeDasharray="4 4"
              strokeWidth={1.5}
              label={
                compact
                  ? undefined
                  : { value: "Safety Reserve", position: "insideTopRight", fill: "#B45309", fontSize: 10, fontWeight: 700 }
              }
            />
          )}
          {lastHist && (
            <ReferenceLine x={lastHist.label} stroke="#94A3B8" strokeDasharray="2 3" strokeWidth={1} />
          )}
          <Area
            type="monotone"
            dataKey="optimistic"
            stroke="none"
            fill="url(#forecastBandFill)"
            connectNulls
            isAnimationActive={false}
          />
          <Area
            type="monotone"
            dataKey="actual"
            stroke="#114B3A"
            strokeWidth={2.5}
            fill="url(#actualCashFill)"
            dot={false}
            activeDot={{ r: 4, fill: "#114B3A" }}
          />
          <Line
            type="monotone"
            dataKey="projected"
            stroke="#059669"
            strokeWidth={2.5}
            strokeDasharray="5 4"
            dot={false}
            activeDot={{ r: 4, fill: "#059669" }}
          />
          <Line
            type="monotone"
            dataKey="conservative"
            stroke="#6EE7B7"
            strokeWidth={1.2}
            strokeDasharray="2 3"
            dot={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
