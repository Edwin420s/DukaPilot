"use client";

export default function HealthScoreRing({
  score = 0,
  rating = "Steady",
  size = 96,
  strokeWidth = 8,
  darkBg = false,
}) {
  const clamped = Math.max(0, Math.min(100, Number(score) || 0));
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  const ringColor =
    clamped >= 80
      ? "#10B981"
      : clamped >= 62
      ? "#14B8A6"
      : clamped >= 42
      ? "#F59E0B"
      : "#EF4444";

  const trackColor = darkBg ? "rgba(255,255,255,0.16)" : "#E7ECE9";

  return (
    <div className="relative inline-flex shrink-0 items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={trackColor}
          strokeWidth={strokeWidth}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={ringColor}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          style={{ transition: "stroke-dashoffset 0.7s cubic-bezier(0.22, 1, 0.36, 1)" }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        <span
          className={`font-extrabold leading-none tabular-nums ${
            size >= 90 ? "text-2xl" : "text-lg"
          } ${darkBg ? "text-white" : "text-ink"}`}
        >
          {clamped}
        </span>
        <span
          className={`mt-0.5 text-[10px] font-bold uppercase tracking-wide ${
            darkBg ? "text-emerald-200" : "text-stone-500"
          }`}
        >
          {rating}
        </span>
      </div>
    </div>
  );
}
