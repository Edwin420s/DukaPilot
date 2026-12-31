import { describe, expect, it } from "vitest";
import { formatMoney, minorToMajorInput, parseMajorToMinor } from "../lib/money.js";
import { TRANSLATIONS, getTranslation } from "../lib/i18n.js";

describe("Integer money utilities", () => {
  it("formats whole and fractional KES amounts accurately without float drift", () => {
    expect(formatMoney(1250000, "KES")).toBe("KES 12,500");
    expect(formatMoney(1250050, "KES")).toBe("KES 12,500.50");
    expect(formatMoney(-430000, "KES")).toBe("-KES 4,300");
    expect(formatMoney(5000, "KES", { showPlus: true })).toBe("+KES 50");
  });

  it("parses user string input cleanly into exact integer minor units", () => {
    expect(parseMajorToMinor("12,500.75")).toBe(1250075);
    expect(parseMajorToMinor("KES 340")).toBe(34000);
    expect(parseMajorToMinor("0.10")).toBe(10);
    expect(parseMajorToMinor("")).toBe(0);
    expect(minorToMajorInput(17550)).toBe("175.50");
    expect(minorToMajorInput(17500)).toBe("175");
  });
});

describe("English & Kiswahili localization completeness", () => {
  it("has complete key parity between en and sw", () => {
    const collectKeys = (obj, prefix = "") =>
      Object.entries(obj).flatMap(([k, v]) =>
        typeof v === "object" && v !== null ? collectKeys(v, `${prefix}${k}.`) : [`${prefix}${k}`]
      );
    const enKeys = collectKeys(TRANSLATIONS.en).sort();
    const swKeys = collectKeys(TRANSLATIONS.sw).sort();
    expect(swKeys).toEqual(enKeys);
    expect(getTranslation("sw", "dashboard.safeToSpend")).toContain("Salama");
  });
});
