# AI Intelligence Design & Safety Boundaries

## Core Principle

**Financial accuracy always comes before AI fluency.** All balances, profit figures, working-capital budgets, and financial statements are calculated deterministically from the double-entry ledger — never by an LLM.

## Architecture

1. **Permission & Tenant Validation**: Caller must hold active business membership with `ai.ask` permission.
2. **Prompt-Injection & Action Boundary Guardrail**: Blocks requests attempting to override instructions, query other organizations, reveal secrets, mutate the ledger, or trigger autonomous payments — logging every attempt to `security_events` and `model_runs`.
3. **Read-Only Verified Snapshot**: Builds structured aggregates strictly for the active `business_id` (cash balances, working capital breakdown, 30-day profit, top expenses, top products, overdue credit, low/slow stock, data completeness caveats).
4. **Provider Adapter + Zero-Downtime Fallback**:
   - When `ANTHROPIC_API_KEY` is configured, uses Claude with strict grounding instructions.
   - When unavailable or unconfigured, runs DukaPilot's **Deterministic Grounded Financial Analyst** supporting both English (`en`) and Kiswahili (`sw`), returning exact cited figures and completeness caveats.
5. **Auditability**: Every run is logged in `model_runs` with provider, latency, tokens, and status for cost and safety monitoring.
