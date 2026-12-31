/**
 * Exact integer minor-unit money helpers.
 * Monetary math NEVER uses floating-point arithmetic.
 */

export function formatMoney(minorUnits, currency = "KES", opts = {}) {
  const n = Number.isFinite(Number(minorUnits)) ? Math.trunc(Number(minorUnits)) : 0;
  const negative = n < 0;
  const abs = Math.abs(n);
  const whole = Math.floor(abs / 100);
  const cents = abs % 100;
  const wholeStr = whole.toLocaleString("en-KE");
  const showDecimals = opts.alwaysDecimals || cents !== 0;
  const formatted = showDecimals
    ? `${wholeStr}.${String(cents).padStart(2, "0")}`
    : wholeStr;
  const sign = negative ? "-" : opts.showPlus && n > 0 ? "+" : "";
  return `${sign}${currency} ${formatted}`;
}

export function parseMajorToMinor(input) {
  if (typeof input === "number") {
    if (!Number.isFinite(input) || input < 0) return 0;
    return Math.round(input * 100);
  }
  const clean = String(input || "")
    .replace(/,/g, "")
    .replace(/[A-Za-z\s]/g, "")
    .trim();
  if (!clean) return 0;
  const match = clean.match(/^(\d+)(?:\.(\d{0,2})\d*)?$/);
  if (!match) return 0;
  const major = parseInt(match[1], 10);
  const fracRaw = match[2] || "";
  const minor = parseInt(fracRaw.padEnd(2, "0"), 10);
  return major * 100 + minor;
}

export function minorToMajorInput(minorUnits) {
  const n = Number.isFinite(Number(minorUnits)) ? Math.trunc(Number(minorUnits)) : 0;
  const whole = Math.floor(Math.abs(n) / 100);
  const cents = Math.abs(n) % 100;
  return cents === 0 ? String(whole) : `${whole}.${String(cents).padStart(2, "0")}`;
}
