from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

# ============================================================================
# AUTH & IDENTITY
# ============================================================================

class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(default="", max_length=40)
    password: str = Field(min_length=8, max_length=128)
    preferred_language: Literal["en", "sw"] = "en"


class LoginIn(BaseModel):
    email: EmailStr
    password: str
    mfa_code: str | None = None
    device_label: str = Field(default="Web Browser", max_length=120)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    mfa_required: bool = False
    user: dict[str, Any] | None = None


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=8)
    new_password: str = Field(min_length=8, max_length=128)


class VerifyEmailIn(BaseModel):
    token: str = Field(min_length=8)


class MfaVerifyIn(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class UserProfilePatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    preferred_language: Literal["en", "sw"] | None = None


# ============================================================================
# BUSINESS & TEAM
# ============================================================================

class BusinessIn(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    business_type: str = Field(default="Minimart / Duka", max_length=80)
    location: str = Field(default="Nairobi, Kenya", max_length=180)
    phone: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=255)
    country_code: str = Field(default="KE", min_length=2, max_length=2)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    timezone: str = Field(default="Africa/Nairobi", max_length=64)


class BusinessPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    business_type: str | None = Field(default=None, max_length=80)
    location: str | None = Field(default=None, max_length=180)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    allow_negative_stock: bool | None = None
    awc_receivable_eligibility_pct: int | None = Field(default=None, ge=0, le=100)
    awc_payable_window_days: int | None = Field(default=None, ge=1, le=90)
    awc_protected_reserve_minor: int | None = Field(default=None, ge=0)
    awc_protected_reserve_pct: int | None = Field(default=None, ge=0, le=90)
    weekly_sales_goal_minor: int | None = Field(default=None, ge=0)
    weekly_profit_goal_minor: int | None = Field(default=None, ge=0)
    kra_pin: str | None = Field(default=None, max_length=32)
    benchmark_opt_in: bool | None = None
    onboarding_completed: bool | None = None


class MemberInviteIn(BaseModel):
    email: EmailStr
    full_name: str = Field(default="", max_length=160)
    role: Literal["owner", "manager", "cashier", "accountant", "viewer"] = "cashier"
    temporary_password: str | None = Field(default=None, min_length=8, max_length=128)


class MemberRolePatch(BaseModel):
    role: Literal["owner", "manager", "cashier", "accountant", "viewer"]


class AccountingPeriodIn(BaseModel):
    name: str = Field(min_length=3, max_length=40)
    start_date: date
    end_date: date


# ============================================================================
# FINANCE, ACCOUNTS, LEDGER & TRANSACTIONS
# ============================================================================

class AccountIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    account_type: Literal["cash", "mobile_money", "bank", "clearing", "other"] = "cash"
    provider_name: str = Field(default="", max_length=80)
    account_ref: str = Field(default="", max_length=80)
    opening_balance_minor: int = Field(default=0, ge=0)


class OpeningBalanceItem(BaseModel):
    account_id: str
    amount_minor: int = Field(ge=0)


class OpeningBalancesIn(BaseModel):
    as_of_date: date | None = None
    balances: list[OpeningBalanceItem] = Field(min_length=1)


class JournalLineIn(BaseModel):
    account_id: str
    debit_minor: int = Field(default=0, ge=0)
    credit_minor: int = Field(default=0, ge=0)
    memo: str = Field(default="", max_length=255)


class JournalEntryIn(BaseModel):
    reference: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=2, max_length=500)
    entry_date: date | None = None
    currency: str = Field(default="KES", min_length=3, max_length=3)
    lines: list[JournalLineIn] = Field(min_length=2, max_length=30)


class ReverseIn(BaseModel):
    reason: str = Field(min_length=3, max_length=400)


class TransactionIn(BaseModel):
    tx_type: Literal[
        "cash_sale",
        "credit_sale",
        "customer_payment",
        "stock_purchase",
        "supplier_payment",
        "expense",
        "owner_withdrawal",
        "owner_contribution",
        "account_transfer",
        "other_income",
    ]
    amount_minor: int = Field(gt=0)
    tx_date: date | None = None
    payment_method: Literal["cash", "mpesa", "bank", "credit", "other"] = "cash"
    account_id: str | None = None
    counter_account_id: str | None = None
    expense_category_id: str | None = None
    customer_id: str | None = None
    credit_sale_id: str | None = None
    supplier_id: str | None = None
    supplier_invoice_id: str | None = None
    product_id: str | None = None
    quantity: int | None = Field(default=None, gt=0)
    unit_cost_minor: int | None = Field(default=None, ge=0)
    due_date: date | None = None
    invoice_number: str | None = Field(default=None, max_length=80)
    mpesa_reference: str | None = Field(default=None, max_length=64)
    verification_status: Literal["confirmed", "manually_recorded", "customer_confirmed", "provider_verified"] | None = None
    description: str = Field(default="", max_length=500)
    reference: str | None = Field(default=None, max_length=80)
    source: str = Field(default="web", max_length=30)
    client_operation_id: str | None = Field(default=None, max_length=80)


class ReconciliationStartIn(BaseModel):
    account_id: str
    counted_balance_minor: int
    reconciliation_date: date | None = None
    notes: str = Field(default="", max_length=500)


class ReconciliationCompleteIn(BaseModel):
    notes: str = Field(default="", max_length=500)
    post_adjustment: bool = False


# ============================================================================
# CUSTOMERS & CREDIT
# ============================================================================

class CustomerIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    phone: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=255)
    credit_limit_minor: int = Field(default=0, ge=0)
    notes: str = Field(default="", max_length=500)


class CustomerPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    credit_limit_minor: int | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)


class CreditSaleIn(BaseModel):
    customer_id: str
    amount_minor: int = Field(gt=0)
    due_date: date
    tx_date: date | None = None
    product_id: str | None = None
    quantity: int | None = Field(default=None, gt=0)
    description: str = Field(default="Credit sale", max_length=500)
    reference: str | None = Field(default=None, max_length=80)


class CreditDisputeIn(BaseModel):
    dispute_note: str = Field(min_length=2, max_length=500)
    status: Literal["disputed", "unpaid", "partial"] = "disputed"


class CustomerPaymentIn(BaseModel):
    customer_id: str
    amount_minor: int = Field(gt=0)
    account_id: str
    payment_method: Literal["cash", "mpesa", "bank", "other"] = "cash"
    credit_sale_id: str | None = None
    payment_date: date | None = None
    mpesa_reference: str | None = Field(default=None, max_length=64)
    notes: str = Field(default="Customer debt repayment", max_length=300)


class ReminderIn(BaseModel):
    channel: Literal["sms", "email", "in_app"] = "sms"
    custom_message: str | None = Field(default=None, max_length=400)


# ============================================================================
# SUPPLIERS & PAYABLES
# ============================================================================

class SupplierIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    phone: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=255)
    category: str = Field(default="General Wholesale", max_length=80)
    notes: str = Field(default="", max_length=500)


class SupplierInvoiceIn(BaseModel):
    supplier_id: str
    amount_minor: int = Field(gt=0)
    due_date: date
    invoice_number: str = Field(min_length=1, max_length=80)
    tx_date: date | None = None
    product_id: str | None = None
    quantity: int | None = Field(default=None, gt=0)
    notes: str = Field(default="", max_length=500)


class SupplierPaymentIn(BaseModel):
    supplier_id: str
    amount_minor: int = Field(gt=0)
    account_id: str
    payment_method: Literal["cash", "mpesa", "bank", "other"] = "mpesa"
    supplier_invoice_id: str | None = None
    payment_date: date | None = None
    mpesa_reference: str | None = Field(default=None, max_length=64)
    notes: str = Field(default="Supplier payment", max_length=300)


# ============================================================================
# INVENTORY & EXPENSES
# ============================================================================

class ProductIn(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    sku: str = Field(default="", max_length=60)
    barcode: str = Field(default="", max_length=80)
    category: str = Field(default="General", max_length=80)
    unit: str = Field(default="pcs", max_length=30)
    purchase_cost_minor: int = Field(default=0, ge=0)
    selling_price_minor: int = Field(default=0, ge=0)
    quantity_on_hand: int = Field(default=0, ge=0)
    low_stock_threshold: int = Field(default=5, ge=0)


class ProductPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    sku: str | None = Field(default=None, max_length=60)
    barcode: str | None = Field(default=None, max_length=80)
    category: str | None = Field(default=None, max_length=80)
    unit: str | None = Field(default=None, max_length=30)
    purchase_cost_minor: int | None = Field(default=None, ge=0)
    selling_price_minor: int | None = Field(default=None, ge=0)
    low_stock_threshold: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class StockMovementIn(BaseModel):
    product_id: str
    movement_type: Literal["purchase", "sale", "adjustment", "return_in", "return_out", "damaged", "transfer"]
    quantity: int  # positive for increases, or signed for adjustment
    unit_cost_minor: int | None = Field(default=None, ge=0)
    supplier_id: str | None = None
    payment_account_id: str | None = None
    movement_date: date | None = None
    notes: str = Field(default="", max_length=300)


class ExpenseCategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)


# ============================================================================
# INTELLIGENCE, REPORTS, SYNC, MPESA, BILLING, CONTACT
# ============================================================================

class AiAskIn(BaseModel):
    question: str = Field(min_length=2, max_length=800)
    language: Literal["en", "sw"] = "en"


class SimulateWhatIfIn(BaseModel):
    horizon_days: int = Field(default=14, ge=7, le=30)
    planned_stock_spend_minor: int = Field(default=0, ge=0)
    expected_credit_collected_minor: int = Field(default=0, ge=0)


class RecommendationPatch(BaseModel):
    status: Literal["active", "acknowledged", "resolved", "dismissed"]


class ReportRequestIn(BaseModel):
    report_type: Literal[
        "daily_cash",
        "income_statement",
        "cash_flow",
        "balance_sheet",
        "trial_balance",
        "customer_debt",
        "supplier_payable",
        "inventory_valuation",
        "expense_report",
        "product_profitability",
        "reconciliation_report",
    ]
    export_format: Literal["json", "csv", "xlsx", "pdf"] = "pdf"
    period_start: date | None = None
    period_end: date | None = None


class CsvImportCommitIn(BaseModel):
    import_type: Literal["products", "transactions", "customers", "suppliers"]
    csv_content: str = Field(min_length=5)
    default_account_id: str | None = None


class SyncItemIn(BaseModel):
    client_operation_id: str = Field(min_length=3, max_length=80)
    operation_type: Literal["transaction"] = "transaction"
    payload: dict[str, Any]


class SyncBatchIn(BaseModel):
    operations: list[SyncItemIn] = Field(min_length=1, max_length=100)


class MpesaRecordIn(BaseModel):
    mpesa_receipt: str = Field(min_length=4, max_length=64)
    phone_number: str = Field(default="", max_length=32)
    payer_name: str = Field(default="", max_length=140)
    amount_minor: int = Field(gt=0)
    tx_type: Literal["c2b_till", "stk_push", "b2c_payout"] = "c2b_till"
    verification_status: Literal["manually_recorded", "customer_confirmed"] = "manually_recorded"
    matched_transaction_id: str | None = None


class MpesaWebhookIn(BaseModel):
    business_id: str
    mpesa_receipt: str = Field(min_length=4, max_length=64)
    phone_number: str = ""
    payer_name: str = ""
    amount_minor: int = Field(gt=0)
    tx_type: Literal["c2b_till", "stk_push", "b2c_payout"] = "c2b_till"
    conversation_id: str = ""


class NotificationPrefPatch(BaseModel):
    daily_summary_enabled: bool | None = None
    low_stock_alerts: bool | None = None
    overdue_debt_alerts: bool | None = None
    supplier_due_alerts: bool | None = None
    email_enabled: bool | None = None
    sms_enabled: bool | None = None


class SubscriptionChangeIn(BaseModel):
    plan_code: Literal["free", "starter", "growth", "business"]
    payment_method: Literal["mpesa", "card", "invoice"] = "mpesa"
    payer_phone: str = Field(default="", max_length=32)


class BillingWebhookIn(BaseModel):
    invoice_number: str = Field(min_length=4, max_length=60)
    amount_minor: int = Field(gt=0)
    payment_reference: str = Field(min_length=3, max_length=120)
    status: Literal["paid", "failed", "cancelled"] = "paid"
    payer_phone: str = Field(default="", max_length=32)


class AdminInvoiceConfirmIn(BaseModel):
    payment_reference: str = Field(min_length=3, max_length=120)
    amount_minor: int | None = Field(default=None, gt=0)
    notes: str = Field(default="", max_length=300)


class ContactInquiryIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    phone: str = Field(default="", max_length=40)
    shop_name: str = Field(default="", max_length=180)
    message: str = Field(min_length=10, max_length=2000)


class BusinessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    business_type: str
    location: str
    country_code: str
    currency: str
    timezone: str


# ============================================================================
# QUICK-SELL POS, M-PESA SMS/STATEMENT PARSER & DAILY CLOSE
# ============================================================================

class PosBasketItemIn(BaseModel):
    product_id: str | None = None
    label: str = Field(default="", max_length=160)
    quantity: int = Field(default=1, ge=1, le=100000)
    unit_price_minor: int = Field(gt=0)


class PosCheckoutIn(BaseModel):
    items: list[PosBasketItemIn] = Field(min_length=1, max_length=50)
    payment_method: Literal["cash", "mpesa", "bank", "credit"] = "cash"
    account_id: str | None = None
    customer_id: str | None = None
    due_date: date | None = None
    mpesa_reference: str | None = Field(default=None, max_length=64)
    discount_minor: int = Field(default=0, ge=0)
    notes: str = Field(default="", max_length=300)
    client_operation_id: str | None = Field(default=None, max_length=80)


class MpesaSmsParseIn(BaseModel):
    sms_text: str = Field(min_length=10, max_length=1500)


class MpesaStatementIn(BaseModel):
    csv_content: str = Field(min_length=10)
    account_id: str | None = None


class DailyCloseSummarySendIn(BaseModel):
    channel: Literal["whatsapp_only", "sms", "email"] = "whatsapp_only"
    recipient_phone: str = Field(default="", max_length=40)
    recipient_email: str = Field(default="", max_length=255)
    language: Literal["en", "sw"] = "en"
