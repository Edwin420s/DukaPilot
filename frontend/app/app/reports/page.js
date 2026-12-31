"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Download, FileSpreadsheet, FileText, Upload } from "lucide-react";
import { apiRequest, downloadFileFromApi } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import StatusBadge from "@/components/ui/StatusBadge";

const REPORTS = [
  { id: "daily_cash", label: "Daily Cash Report", desc: "Opening cash, receipts, spending, withdrawals & closing cash" },
  { id: "income_statement", label: "Income Statement (Profit & Loss)", desc: "Sales revenue, COGS, gross profit, shop expenses & net profit" },
  { id: "cash_flow", label: "Cash-Flow Statement", desc: "Operating cash vs. owner contributions & personal withdrawals" },
  { id: "balance_sheet", label: "Balance Sheet", desc: "Assets, liabilities & owner equity verified to balance" },
  { id: "trial_balance", label: "Trial Balance", desc: "Complete account debit & credit verification" },
  { id: "customer_debt", label: "Customer Debt Report", desc: "Outstanding receivables, overdue balances & priority" },
  { id: "supplier_payable", label: "Supplier Payables Report", desc: "Amounts owed to suppliers and upcoming due dates" },
  { id: "inventory_valuation", label: "Inventory Valuation", desc: "Weighted-average cost value & retail value of all stock" },
  { id: "expense_report", label: "Expense Breakdown", desc: "Shop operating expenses by category vs. personal drawings" },
  { id: "product_profitability", label: "Product Profitability", desc: "Units sold, revenue, cost of goods & gross margin per item" },
  { id: "reconciliation_report", label: "Cash Reconciliation Report", desc: "History of physical cash counts and any variances" },
];

export default function ReportsPage() {
  const { activeBusinessId, refreshTick, triggerRefresh, showToast } = useApp();
  const [section, setSection] = useState("statements"); // statements | import
  const [selectedReport, setSelectedReport] = useState("income_statement");
  const [periodStart, setPeriodStart] = useState(() => new Date(Date.now() - 29 * 86400000).toISOString().slice(0, 10));
  const [periodEnd, setPeriodEnd] = useState(() => new Date().toISOString().slice(0, 10));
  const [reportData, setReportData] = useState(null);
  const [exportsList, setExportsList] = useState([]);
  const [exporting, setExporting] = useState("");

  // CSV Import Wizard state
  const [importType, setImportType] = useState("products");
  const [csvText, setCsvText] = useState("");
  const [preview, setPreview] = useState(null);
  const [importing, setImporting] = useState(false);

  useEffect(() => {
    if (!activeBusinessId || section !== "statements") return;
    let alive = true;
    async function load() {
      const [live, exps] = await Promise.all([
        apiRequest(`/businesses/${activeBusinessId}/reports/live/${selectedReport}?period_start=${periodStart}&period_end=${periodEnd}`),
        apiRequest(`/businesses/${activeBusinessId}/reports`),
      ]);
      if (!alive) return;
      setReportData(live);
      setExportsList(exps || []);
    }
    load();
    return () => { alive = false; };
  }, [activeBusinessId, selectedReport, periodStart, periodEnd, section, refreshTick]);

  async function handleExport(fmt) {
    setExporting(fmt);
    try {
      const created = await apiRequest(`/businesses/${activeBusinessId}/reports`, {
        method: "POST",
        body: {
          report_type: selectedReport,
          export_format: fmt,
          period_start: periodStart,
          period_end: periodEnd,
        },
      });
      await downloadFileFromApi(created.download_url, `dukapilot_${selectedReport}_${periodEnd}.${fmt}`);
      triggerRefresh();
      showToast(`Downloaded ${fmt.toUpperCase()} report.`);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setExporting("");
    }
  }

  async function handleLoadSampleTemplate() {
    try {
      const res = await fetch(`/api/v1/imports/csv/templates/${importType}`);
      const text = await res.text();
      setCsvText(text);
      setPreview(null);
    } catch {
      showToast("Could not load template.", "error");
    }
  }

  async function handleFileSelect(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    setCsvText(text);
    setPreview(null);
  }

  async function handlePreviewCsv() {
    if (!csvText.trim()) return;
    try {
      const res = await apiRequest(`/businesses/${activeBusinessId}/imports/csv/preview`, {
        method: "POST",
        body: { import_type: importType, csv_content: csvText },
      });
      setPreview(res);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleCommitCsv() {
    setImporting(true);
    try {
      const res = await apiRequest(`/businesses/${activeBusinessId}/imports/csv/commit`, {
        method: "POST",
        body: { import_type: importType, csv_content: csvText },
      });
      setPreview(null);
      setCsvText("");
      triggerRefresh();
      showToast(`Imported ${res.imported_count} ${importType} record(s) successfully.`);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setImporting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-ink">Financial Reports &amp; CSV Import</h1>
          <p className="text-sm text-stone-500">
            All 11 statements are generated directly from your verified accounting ledger — ready to print or share in PDF, Excel, or CSV.
          </p>
        </div>
        <div className="inline-flex rounded-xl border border-stone-200 bg-white p-1">
          <button
            type="button"
            onClick={() => setSection("statements")}
            className={`rounded-lg px-4 py-2 text-xs font-bold ${section === "statements" ? "bg-forest text-white" : "text-stone-600"}`}
          >
            Financial Statements (11)
          </button>
          <button
            type="button"
            onClick={() => setSection("import")}
            className={`rounded-lg px-4 py-2 text-xs font-bold ${section === "import" ? "bg-forest text-white" : "text-stone-600"}`}
          >
            Import from CSV / Excel
          </button>
        </div>
      </div>

      {section === "statements" ? (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Report Selector List */}
          <div className="space-y-1.5 lg:col-span-4">
            {REPORTS.map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => setSelectedReport(r.id)}
                className={`w-full rounded-2xl border p-3.5 text-left transition ${
                  selectedReport === r.id
                    ? "border-forest bg-forest-soft text-forest shadow-sm"
                    : "border-stone-200 bg-white text-ink hover:bg-stone-50"
                }`}
              >
                <div className="text-sm font-bold">{r.label}</div>
                <div className="mt-0.5 text-[11px] text-stone-500">{r.desc}</div>
              </button>
            ))}
          </div>

          {/* Live Statement Viewer & Exporters */}
          <div className="space-y-5 lg:col-span-8">
            <div className="card p-6">
              <div className="flex flex-wrap items-end justify-between gap-4 border-b border-stone-200 pb-4">
                <div>
                  <h2 className="text-lg font-extrabold text-ink">{reportData?.title || "Loading report..."}</h2>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-stone-500">
                    <span>Verified from accounting records</span>
                    {reportData?.summary?.is_balanced === true && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 font-bold text-emerald-800 border border-emerald-200">
                        <CheckCircle2 className="h-3 w-3" /> Balanced
                      </span>
                    )}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <input type="date" value={periodStart} onChange={(e) => setPeriodStart(e.target.value)} className="input-field w-auto py-1.5 text-xs" />
                  <span className="text-xs text-stone-400">to</span>
                  <input type="date" value={periodEnd} onChange={(e) => setPeriodEnd(e.target.value)} className="input-field w-auto py-1.5 text-xs" />
                </div>
              </div>

              {/* Export Buttons */}
              <div className="mt-4 flex flex-wrap gap-2">
                <button type="button" onClick={() => handleExport("pdf")} disabled={!!exporting} className="btn-primary text-xs">
                  <FileText className="h-3.5 w-3.5" /> {exporting === "pdf" ? "Generating PDF..." : "Download PDF"}
                </button>
                <button type="button" onClick={() => handleExport("xlsx")} disabled={!!exporting} className="btn-secondary text-xs">
                  <FileSpreadsheet className="h-3.5 w-3.5" /> {exporting === "xlsx" ? "Generating..." : "Download Excel (.xlsx)"}
                </button>
                <button type="button" onClick={() => handleExport("csv")} disabled={!!exporting} className="btn-secondary text-xs">
                  <Download className="h-3.5 w-3.5" /> {exporting === "csv" ? "Generating..." : "Download CSV"}
                </button>
              </div>

              {/* Table */}
              {reportData && (
                <div className="mt-5 overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="border-b border-stone-200 bg-paper text-xs uppercase text-stone-500">
                        {reportData.columns.map((col, idx) => (
                          <th key={idx} className={`px-3 py-2.5 ${idx === reportData.columns.length - 1 ? "text-right" : ""}`}>
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-stone-100">
                      {reportData.rows.length === 0 ? (
                        <tr><td colSpan={reportData.columns.length} className="py-8 text-center text-stone-500">No entries recorded for this period.</td></tr>
                      ) : (
                        reportData.rows.map((row, rIdx) => {
                          const isHeading = row[0] && ["ASSETS", "LIABILITIES", "OWNER EQUITY"].includes(row[0]);
                          const isTotal = row[0]?.startsWith("Total") || row[0]?.startsWith("Net ") || row[1] === "TOTAL";
                          return (
                            <tr key={rIdx} className={isHeading ? "bg-stone-100 font-bold" : isTotal ? "bg-forest-soft/60 font-bold" : ""}>
                              {row.map((cell, cIdx) => (
                                <td
                                  key={cIdx}
                                  className={`px-3 py-2.5 tabular-nums ${cIdx === row.length - 1 ? "text-right font-semibold" : ""}`}
                                >
                                  {cell}
                                </td>
                              ))}
                            </tr>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

