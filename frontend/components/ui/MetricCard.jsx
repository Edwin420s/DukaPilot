"use client";

export default function MetricCard({ title, value, subtitle, icon: Icon, tone = "default", badge, onClick }) {
  const tones = {
    default: "bg-white border-stone-200/90",
    forest: "bg-forest text-white border-forest-dark",
    warm: "bg-amber-50/70 border-amber-200/80",
    danger: "bg-red-50/70 border-red-200/80",
    sage: "bg-forest-soft/70 border-emerald-200/70",
  };
  const isDark = tone === "forest";

  return (
    <div
      onClick={onClick}
      className={`rounded-2xl border p-5 shadow-card transition ${tones[tone] || tones.default} ${
        onClick ? "cursor-pointer hover:border-forest/50" : ""
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className={`text-xs font-semibold uppercase tracking-wide ${isDark ? "text-emerald-100" : "text-stone-500"}`}>
          {title}
        </div>
        {Icon && (
          <div className={`rounded-xl p-2 ${isDark ? "bg-white/10 text-emerald-100" : "bg-stone-100 text-forest"}`}>
            <Icon className="h-4 w-4" />
          </div>
        )}
      </div>
      <div className={`mt-2.5 text-2xl font-bold tracking-tight tabular-nums ${isDark ? "text-white" : "text-ink"}`}>
        {value}
      </div>
      {(subtitle || badge) && (
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
          {subtitle && (
            <p className={`text-xs leading-relaxed ${isDark ? "text-emerald-100/90" : "text-stone-500"}`}>
              {subtitle}
            </p>
          )}
          {badge}
        </div>
      )}
    </div>
  );
}
