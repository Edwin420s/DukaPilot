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

