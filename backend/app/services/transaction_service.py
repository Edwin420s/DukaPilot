from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.permissions import CASHIER_ALLOWED_TX_TYPES
from app.models.entities import (
    Business,
    BusinessTransaction,
    CreditSale,
    Customer,
    CustomerPayment,
    ExpenseCategory,
    FinancialAccount,
    MpesaTransaction,
    Product,
    StockMovement,
    Supplier,
    SupplierInvoice,
    SupplierPayment,
)
from app.services.audit_service import record_audit
from app.services.inventory_service import apply_stock_change
from app.services.ledger_service import (
    get_system_account,
    post_balanced_entry,
    reverse_journal_entry,
)


def _generate_ref(prefix: str, tx_date: date) -> str:
    stamp = datetime.now(timezone.utc).strftime("%H%M%S%f")[:10]
    return f"{prefix}-{tx_date.strftime('%Y%m%d')}-{stamp}"


def _resolve_payment_account(
    db: Session,
    business_id: str,
    account_id: str | None,
    payment_method: str,
) -> FinancialAccount:
    if account_id:
        acc = (
            db.query(FinancialAccount)
            .filter(FinancialAccount.id == account_id, FinancialAccount.business_id == business_id)
            .first()
        )
        if not acc:
            raise HTTPException(status_code=404, detail="Selected payment account was not found.")
        return acc

    code_map = {"cash": "1000", "mpesa": "1010", "bank": "1020"}
    return get_system_account(db, business_id, code_map.get(payment_method, "1000"))


def serialize_transaction(db: Session, tx: BusinessTransaction) -> dict:
    acc = db.get(FinancialAccount, tx.account_id) if tx.account_id else None
    c_acc = db.get(FinancialAccount, tx.counter_account_id) if tx.counter_account_id else None
    exp_cat = db.get(ExpenseCategory, tx.expense_category_id) if tx.expense_category_id else None
    cust = db.get(Customer, tx.customer_id) if tx.customer_id else None
    sup = db.get(Supplier, tx.supplier_id) if tx.supplier_id else None
    prod = db.get(Product, tx.product_id) if tx.product_id else None

    return {
        "id": tx.id,
        "reference": tx.reference,
        "tx_type": tx.tx_type,
        "amount_minor": tx.amount_minor,
        "currency": tx.currency,
        "tx_date": tx.tx_date.isoformat(),
        "payment_method": tx.payment_method,
        "account_id": tx.account_id,
        "account_name": acc.name if acc else None,
        "counter_account_id": tx.counter_account_id,
        "counter_account_name": c_acc.name if c_acc else None,
        "expense_category_id": tx.expense_category_id,
        "expense_category_name": exp_cat.name if exp_cat else None,
        "customer_id": tx.customer_id,
        "customer_name": cust.name if cust else None,
        "supplier_id": tx.supplier_id,
        "supplier_name": sup.name if sup else None,
        "product_id": tx.product_id,
        "product_name": prod.name if prod else None,
        "quantity": tx.quantity,
        "description": tx.description,
        "mpesa_reference": tx.mpesa_reference,
        "verification_status": tx.verification_status,
        "status": tx.status,
        "source": tx.source,
        "client_operation_id": tx.client_operation_id,
        "journal_entry_id": tx.journal_entry_id,
        "reversal_reason": tx.reversal_reason,
        "created_by": tx.created_by,
        "created_at": tx.created_at.isoformat(),
    }


def record_business_transaction(
    db: Session,
    *,
    business: Business,
    user_id: str,
    user_role: str,
    payload,
    commit: bool = True,
) -> BusinessTransaction:
    """High-level retail transaction processor with atomic double-entry posting."""
    tx_type = payload.tx_type
    if user_role == "cashier" and tx_type not in CASHIER_ALLOWED_TX_TYPES:
        raise HTTPException(
            status_code=403,
            detail=f"Cashiers can record sales, customer payments, and expenses, but cannot record '{tx_type}'.",
        )

    eff_date = payload.tx_date or datetime.now(timezone.utc).date()
    amount = int(payload.amount_minor)
    if amount <= 0:
        raise HTTPException(status_code=422, detail="Amount must be greater than zero.")

    ref = (payload.reference or "").strip() or _generate_ref(tx_type[:4].upper(), eff_date)
    description = (payload.description or "").strip() or tx_type.replace("_", " ").title()

    lines: list[dict] = []
    used_account_id: str | None = None
    counter_account_id: str | None = None
    exp_cat_id: str | None = None
    customer: Customer | None = None
    supplier: Supplier | None = None
    product: Product | None = None
    stock_delta_pending: tuple[str, int, int | None] | None = None

    if payload.product_id:
        prod_q = db.query(Product).filter(Product.id == payload.product_id, Product.business_id == business.id)
        bind = db.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            prod_q = prod_q.with_for_update()
        product = prod_q.first()
        if not product:
            raise HTTPException(status_code=404, detail="Selected product was not found.")

    if payload.customer_id:
        customer = (
            db.query(Customer)
            .filter(Customer.id == payload.customer_id, Customer.business_id == business.id)
            .first()
        )
        if not customer:
            raise HTTPException(status_code=404, detail="Selected customer was not found.")

    if payload.supplier_id:
        supplier = (
            db.query(Supplier)
            .filter(Supplier.id == payload.supplier_id, Supplier.business_id == business.id)
            .first()
        )
        if not supplier:
            raise HTTPException(status_code=404, detail="Selected supplier was not found.")

    # Build double-entry lines for each business transaction type
    if tx_type == "cash_sale":
        pay_acc = _resolve_payment_account(db, business.id, payload.account_id, payload.payment_method)
        sales_acc = get_system_account(db, business.id, "4000")
        used_account_id = pay_acc.id
        lines.extend([
            {"account_id": pay_acc.id, "debit_minor": amount, "credit_minor": 0, "memo": description},
            {"account_id": sales_acc.id, "debit_minor": 0, "credit_minor": amount, "memo": description},
        ])
        if product and payload.quantity:
            stock_delta_pending = ("sale", -int(payload.quantity), product.purchase_cost_minor)

    elif tx_type == "credit_sale":
        if not customer:
            raise HTTPException(status_code=422, detail="Please choose which customer is buying on credit.")
        # Enforce credit limit if configured (> 0)
        if customer.credit_limit_minor > 0:
            open_sales = (
                db.query(CreditSale)
                .filter(
                    CreditSale.business_id == business.id,
                    CreditSale.customer_id == customer.id,
                    CreditSale.status.in_(["unpaid", "partial", "disputed"]),
                )
                .all()
            )
            current_owed = sum(max(s.total_minor - s.paid_minor, 0) for s in open_sales)
            if current_owed + amount > customer.credit_limit_minor:
                raise HTTPException(
                    status_code=422,
                    detail=f"This credit sale exceeds {customer.name}'s credit limit. Current balance: {current_owed / 100:.2f}, limit: {customer.credit_limit_minor / 100:.2f}.",
                )
        ar_acc = get_system_account(db, business.id, "1100")
        sales_acc = get_system_account(db, business.id, "4000")
        used_account_id = ar_acc.id
        lines.extend([
            {"account_id": ar_acc.id, "debit_minor": amount, "credit_minor": 0, "memo": f"Credit sale: {customer.name}"},
            {"account_id": sales_acc.id, "debit_minor": 0, "credit_minor": amount, "memo": description},
        ])
        if product and payload.quantity:
            stock_delta_pending = ("sale", -int(payload.quantity), product.purchase_cost_minor)

    elif tx_type == "customer_payment":
        if not customer:
            raise HTTPException(status_code=422, detail="Please choose which customer made this repayment.")
        pay_acc = _resolve_payment_account(db, business.id, payload.account_id, payload.payment_method)
        ar_acc = get_system_account(db, business.id, "1100")
        used_account_id = pay_acc.id
        lines.extend([
            {"account_id": pay_acc.id, "debit_minor": amount, "credit_minor": 0, "memo": f"Payment from {customer.name}"},
            {"account_id": ar_acc.id, "debit_minor": 0, "credit_minor": amount, "memo": f"Debt repayment: {customer.name}"},
        ])

    elif tx_type == "stock_purchase":
        inv_acc = get_system_account(db, business.id, "1200")
        if payload.payment_method == "credit":
            if not supplier:
                raise HTTPException(status_code=422, detail="Please select a supplier for stock bought on credit.")
            ap_acc = get_system_account(db, business.id, "2000")
            used_account_id = ap_acc.id
            lines.extend([
                {"account_id": inv_acc.id, "debit_minor": amount, "credit_minor": 0, "memo": description},
                {"account_id": ap_acc.id, "debit_minor": 0, "credit_minor": amount, "memo": f"Supplier credit: {supplier.name}"},
            ])
        else:
            pay_acc = _resolve_payment_account(db, business.id, payload.account_id, payload.payment_method)
            used_account_id = pay_acc.id
            lines.extend([
                {"account_id": inv_acc.id, "debit_minor": amount, "credit_minor": 0, "memo": description},
                {"account_id": pay_acc.id, "debit_minor": 0, "credit_minor": amount, "memo": description},
            ])
        if product and payload.quantity:
            unit_cost = payload.unit_cost_minor if payload.unit_cost_minor is not None else (amount // int(payload.quantity))
            stock_delta_pending = ("purchase", int(payload.quantity), unit_cost)

    elif tx_type == "supplier_payment":
        if not supplier:
            raise HTTPException(status_code=422, detail="Please select which supplier you are paying.")
        pay_acc = _resolve_payment_account(db, business.id, payload.account_id, payload.payment_method)
        ap_acc = get_system_account(db, business.id, "2000")
        used_account_id = pay_acc.id
        lines.extend([
            {"account_id": ap_acc.id, "debit_minor": amount, "credit_minor": 0, "memo": f"Paid supplier: {supplier.name}"},
            {"account_id": pay_acc.id, "debit_minor": 0, "credit_minor": amount, "memo": f"Supplier payment: {supplier.name}"},
        ])

    elif tx_type == "expense":
        pay_acc = _resolve_payment_account(db, business.id, payload.account_id, payload.payment_method)
        used_account_id = pay_acc.id
        exp_cat = None
        if payload.expense_category_id:
            exp_cat = (
                db.query(ExpenseCategory)
                .filter(ExpenseCategory.id == payload.expense_category_id, ExpenseCategory.business_id == business.id)
                .first()
            )
            if not exp_cat:
                raise HTTPException(status_code=404, detail="Expense category not found.")
        else:
            exp_cat = (
                db.query(ExpenseCategory)
                .filter_by(business_id=business.id, name="Other operating expenses")
                .first()
            )
        exp_acc_id = exp_cat.account_id if exp_cat else get_system_account(db, business.id, "6100").id
        exp_cat_id = exp_cat.id if exp_cat else None
        lines.extend([
            {"account_id": exp_acc_id, "debit_minor": amount, "credit_minor": 0, "memo": description},
            {"account_id": pay_acc.id, "debit_minor": 0, "credit_minor": amount, "memo": description},
        ])

    elif tx_type == "owner_withdrawal":
        # CRITICAL ACCOUNTING RULE: Personal withdrawals are Owner Drawings (3100), NEVER operating expenses!
        pay_acc = _resolve_payment_account(db, business.id, payload.account_id, payload.payment_method)
        drawings_acc = get_system_account(db, business.id, "3100")
        used_account_id = pay_acc.id
        lines.extend([
            {"account_id": drawings_acc.id, "debit_minor": amount, "credit_minor": 0, "memo": description},
            {"account_id": pay_acc.id, "debit_minor": 0, "credit_minor": amount, "memo": description},
        ])

    elif tx_type == "owner_contribution":
        # CRITICAL ACCOUNTING RULE: Owner contributions are Owner Capital (3000), NEVER revenue!
        pay_acc = _resolve_payment_account(db, business.id, payload.account_id, payload.payment_method)
        capital_acc = get_system_account(db, business.id, "3000")
        used_account_id = pay_acc.id
        lines.extend([
            {"account_id": pay_acc.id, "debit_minor": amount, "credit_minor": 0, "memo": description},
            {"account_id": capital_acc.id, "debit_minor": 0, "credit_minor": amount, "memo": description},
        ])

    elif tx_type == "account_transfer":
        src_acc = _resolve_payment_account(db, business.id, payload.account_id, payload.payment_method)
        if not payload.counter_account_id:
            raise HTTPException(status_code=422, detail="Please choose the destination account for this transfer.")
        dst_acc = (
            db.query(FinancialAccount)
            .filter(FinancialAccount.id == payload.counter_account_id, FinancialAccount.business_id == business.id)
            .first()
        )
        if not dst_acc:
            raise HTTPException(status_code=404, detail="Destination account not found.")
        if src_acc.id == dst_acc.id:
            raise HTTPException(status_code=422, detail="Source and destination accounts must be different.")
        used_account_id = src_acc.id
        counter_account_id = dst_acc.id
        lines.extend([
            {"account_id": dst_acc.id, "debit_minor": amount, "credit_minor": 0, "memo": f"Transfer from {src_acc.name}"},
            {"account_id": src_acc.id, "debit_minor": 0, "credit_minor": amount, "memo": f"Transfer to {dst_acc.name}"},
        ])

    elif tx_type == "other_income":
        pay_acc = _resolve_payment_account(db, business.id, payload.account_id, payload.payment_method)
        other_inc = get_system_account(db, business.id, "4100")
        used_account_id = pay_acc.id
        lines.extend([
            {"account_id": pay_acc.id, "debit_minor": amount, "credit_minor": 0, "memo": description},
            {"account_id": other_inc.id, "debit_minor": 0, "credit_minor": amount, "memo": description},
        ])

    # If this sale involves tracked inventory, compute COGS and append COGS/Inventory lines atomically
    cogs_cost_minor = 0
    if stock_delta_pending and product:
        mtype, delta, u_cost = stock_delta_pending
        if mtype == "sale":
            # Verify stock availability before posting journal
            if product.quantity_on_hand + delta < 0 and not business.allow_negative_stock:
                raise HTTPException(
                    status_code=422,
                    detail=f"Not enough stock for '{product.name}'. Only {product.quantity_on_hand} {product.unit} left.",
                )
            cogs_cost_minor = abs(delta) * (u_cost or 0)
            if cogs_cost_minor > 0:
                cogs_acc = get_system_account(db, business.id, "5000")
                inv_acc = get_system_account(db, business.id, "1200")
                lines.extend([
                    {"account_id": cogs_acc.id, "debit_minor": cogs_cost_minor, "credit_minor": 0, "memo": f"COGS: {product.name}"},
                    {"account_id": inv_acc.id, "debit_minor": 0, "credit_minor": cogs_cost_minor, "memo": f"Stock sold: {product.name}"},
                ])

    entry = post_balanced_entry(
        db,
        business_id=business.id,
        user_id=user_id,
        reference=ref,
        description=description,
        currency=business.currency,
        lines=lines,
        entry_date=eff_date,
        source_type="transaction",
        commit=False,
    )

    # Determine verification status cleanly (M-Pesa manual refs are NEVER falsely marked provider_verified!)
    ver_status = payload.verification_status
    if not ver_status:
        if payload.payment_method == "mpesa" and payload.mpesa_reference:
            ver_status = "manually_recorded"
        else:
            ver_status = "confirmed"

    tx = BusinessTransaction(
        business_id=business.id,
        reference=ref,
        tx_type=tx_type,
        amount_minor=amount,
        currency=business.currency,
        tx_date=eff_date,
        payment_method=payload.payment_method,
        account_id=used_account_id,
        counter_account_id=counter_account_id,
        expense_category_id=exp_cat_id,
        customer_id=customer.id if customer else None,
        supplier_id=supplier.id if supplier else None,
        product_id=product.id if product else None,
        quantity=payload.quantity,
        description=description,
        mpesa_reference=(payload.mpesa_reference or "").strip() or None,
        verification_status=ver_status,
        status="confirmed",
        source=payload.source or "web",
        client_operation_id=payload.client_operation_id,
        journal_entry_id=entry.id,
        created_by=user_id,
    )
    db.add(tx)
    db.flush()
    entry.source_id = tx.id

    # Apply inventory stock movement linked to transaction
    if stock_delta_pending and product:
        mtype, delta, u_cost = stock_delta_pending
        apply_stock_change(
            db,
            business=business,
            product=product,
            user_id=user_id,
            movement_type=mtype,
            quantity_delta=delta,
            unit_cost_minor=u_cost,
            supplier_id=supplier.id if supplier else None,
            transaction_id=tx.id,
            movement_date=eff_date,
            notes=description,
        )

    # Sub-ledger tracking for Customer Credit / Repayments / Supplier Invoices / Payments
    if tx_type == "credit_sale" and customer:
        due = payload.due_date or (eff_date + timedelta(days=7))
        db.add(
            CreditSale(
                business_id=business.id,
                customer_id=customer.id,
                transaction_id=tx.id,
                reference=ref,
                total_minor=amount,
                paid_minor=0,
                due_date=due,
                status="unpaid",
            )
        )

    elif tx_type == "customer_payment" and customer:
        db.add(
            CustomerPayment(
                business_id=business.id,
                customer_id=customer.id,
                credit_sale_id=payload.credit_sale_id,
                transaction_id=tx.id,
                amount_minor=amount,
                payment_method=payload.payment_method,
                account_id=used_account_id,
                payment_date=eff_date,
                notes=description[:300],
                created_by=user_id,
            )
        )
        # Apply repayment to specified credit sale or oldest unpaid credit sales (FIFO)
        remaining = amount
        if payload.credit_sale_id:
            target = (
                db.query(CreditSale)
                .filter(
                    CreditSale.id == payload.credit_sale_id,
                    CreditSale.business_id == business.id,
                    CreditSale.customer_id == customer.id,
                )
                .first()
            )
            sales_to_settle = [target] if target else []
        else:
            sales_to_settle = (
                db.query(CreditSale)
                .filter(
                    CreditSale.business_id == business.id,
                    CreditSale.customer_id == customer.id,
                    CreditSale.status.in_(["unpaid", "partial", "disputed"]),
                )
                .order_by(CreditSale.due_date.asc(), CreditSale.created_at.asc())
                .all()
            )
        for cs in sales_to_settle:
            if remaining <= 0:
                break
            owed = max(cs.total_minor - cs.paid_minor, 0)
            applied = min(owed, remaining)
            if applied > 0:
                cs.paid_minor += applied
                remaining -= applied
                cs.status = "paid" if cs.paid_minor >= cs.total_minor else "partial"

    elif tx_type == "stock_purchase" and payload.payment_method == "credit" and supplier:
        due = payload.due_date or (eff_date + timedelta(days=14))
        inv_num = (payload.invoice_number or "").strip() or ref
        db.add(
            SupplierInvoice(
                business_id=business.id,
                supplier_id=supplier.id,
                transaction_id=tx.id,
                invoice_number=inv_num,
                total_minor=amount,
                paid_minor=0,
                due_date=due,
                status="unpaid",
                notes=description,
            )
        )

    elif tx_type == "supplier_payment" and supplier:
        db.add(
            SupplierPayment(
                business_id=business.id,
                supplier_id=supplier.id,
                supplier_invoice_id=payload.supplier_invoice_id,
                transaction_id=tx.id,
                amount_minor=amount,
                payment_method=payload.payment_method,
                account_id=used_account_id,
                payment_date=eff_date,
                notes=description[:300],
                created_by=user_id,
            )
        )
        remaining = amount
        if payload.supplier_invoice_id:
            target = (
                db.query(SupplierInvoice)
                .filter(
                    SupplierInvoice.id == payload.supplier_invoice_id,
                    SupplierInvoice.business_id == business.id,
                    SupplierInvoice.supplier_id == supplier.id,
                )
                .first()
            )
            invoices = [target] if target else []
        else:
            invoices = (
                db.query(SupplierInvoice)
                .filter(
                    SupplierInvoice.business_id == business.id,
                    SupplierInvoice.supplier_id == supplier.id,
                    SupplierInvoice.status.in_(["unpaid", "partial"]),
                )
                .order_by(SupplierInvoice.due_date.asc(), SupplierInvoice.created_at.asc())
                .all()
            )
        for inv in invoices:
            if remaining <= 0:
                break
            owed = max(inv.total_minor - inv.paid_minor, 0)
            applied = min(owed, remaining)
            if applied > 0:
                inv.paid_minor += applied
                remaining -= applied
                inv.status = "paid" if inv.paid_minor >= inv.total_minor else "partial"

    # Log M-Pesa reference into MpesaTransaction log when provided
    if tx.mpesa_reference:
        existing_mp = (
            db.query(MpesaTransaction)
            .filter_by(business_id=business.id, mpesa_receipt=tx.mpesa_reference)
            .first()
        )
        if existing_mp:
            existing_mp.matched_transaction_id = tx.id
            tx.verification_status = existing_mp.verification_status
        else:
            db.add(
                MpesaTransaction(
                    business_id=business.id,
                    mpesa_receipt=tx.mpesa_reference,
                    amount_minor=amount,
                    tx_type="c2b_till" if tx_type in ("cash_sale", "customer_payment", "other_income") else "b2c_payout",
                    verification_status=ver_status if ver_status != "confirmed" else "manually_recorded",
                    matched_transaction_id=tx.id,
                )
            )

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action=f"transaction.{tx_type}.recorded",
        resource_type="business_transaction",
        resource_id=tx.id,
        detail=f"ref={tx.reference}; amount_minor={amount}; method={tx.payment_method}",
        resulting_state={"tx_type": tx_type, "amount_minor": amount, "status": "confirmed"},
    )

    if commit:
        db.commit()
        db.refresh(tx)
        from app.services.ml_forecasting_service import invalidate_story_cache

        invalidate_story_cache(business.id)
    return tx


def reverse_business_transaction(
    db: Session,
    *,
    business: Business,
    user_id: str,
    tx_id: str,
    reason: str,
) -> dict:
    tx = (
        db.query(BusinessTransaction)
        .filter(BusinessTransaction.id == tx_id, BusinessTransaction.business_id == business.id)
        .first()
    )
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    if tx.status == "reversed":
        raise HTTPException(status_code=409, detail="This transaction has already been reversed.")

    # Guard sub-ledgers before reversing
    if tx.tx_type == "credit_sale":
        cs = db.query(CreditSale).filter_by(transaction_id=tx.id, business_id=business.id).first()
        if cs:
            if cs.paid_minor > 0:
                raise HTTPException(
                    status_code=422,
                    detail="Cannot reverse a credit sale that already has repayments applied. Reverse the customer repayment first.",
                )
            cs.status = "reversed"

    elif tx.tx_type == "customer_payment":
        # Restore open credit balance proportionally from most recently paid credit sales
        to_restore = tx.amount_minor
        cp = db.query(CustomerPayment).filter_by(transaction_id=tx.id, business_id=business.id).first()
        if cp and cp.credit_sale_id:
            cs = db.get(CreditSale, cp.credit_sale_id)
            if cs:
                dec = min(cs.paid_minor, to_restore)
                cs.paid_minor -= dec
                cs.status = "unpaid" if cs.paid_minor == 0 else "partial"
                to_restore -= dec
        if to_restore > 0 and tx.customer_id:
            paid_sales = (
                db.query(CreditSale)
                .filter(
                    CreditSale.business_id == business.id,
                    CreditSale.customer_id == tx.customer_id,
                    CreditSale.paid_minor > 0,
                    CreditSale.status != "reversed",
                )
                .order_by(CreditSale.created_at.desc())
                .all()
            )
            for cs in paid_sales:
                if to_restore <= 0:
                    break
                dec = min(cs.paid_minor, to_restore)
                cs.paid_minor -= dec
                cs.status = "unpaid" if cs.paid_minor == 0 else "partial"
                to_restore -= dec

    elif tx.tx_type == "stock_purchase" and tx.payment_method == "credit":
        inv = db.query(SupplierInvoice).filter_by(transaction_id=tx.id, business_id=business.id).first()
        if inv:
            if inv.paid_minor > 0:
                raise HTTPException(
                    status_code=422,
                    detail="Cannot reverse a supplier invoice that already has payments applied. Reverse the supplier payment first.",
                )
            inv.status = "reversed"

    elif tx.tx_type == "supplier_payment":
        to_restore = tx.amount_minor
        sp = db.query(SupplierPayment).filter_by(transaction_id=tx.id, business_id=business.id).first()
        if sp and sp.supplier_invoice_id:
            inv = db.get(SupplierInvoice, sp.supplier_invoice_id)
            if inv:
                dec = min(inv.paid_minor, to_restore)
                inv.paid_minor -= dec
                inv.status = "unpaid" if inv.paid_minor == 0 else "partial"
                to_restore -= dec
        if to_restore > 0 and tx.supplier_id:
            paid_invs = (
                db.query(SupplierInvoice)
                .filter(
                    SupplierInvoice.business_id == business.id,
                    SupplierInvoice.supplier_id == tx.supplier_id,
                    SupplierInvoice.paid_minor > 0,
                    SupplierInvoice.status != "reversed",
                )
                .order_by(SupplierInvoice.created_at.desc())
                .all()
            )
            for inv in paid_invs:
                if to_restore <= 0:
                    break
                dec = min(inv.paid_minor, to_restore)
                inv.paid_minor -= dec
                inv.status = "unpaid" if inv.paid_minor == 0 else "partial"
                to_restore -= dec

    # Reverse any stock movements linked to this transaction
    movements = (
        db.query(StockMovement)
        .filter_by(transaction_id=tx.id, business_id=business.id)
        .all()
    )
    for mv in movements:
        prod = db.get(Product, mv.product_id)
        if prod:
            apply_stock_change(
                db,
                business=business,
                product=prod,
                user_id=user_id,
                movement_type="adjustment",
                quantity_delta=-mv.quantity_delta,
                unit_cost_minor=mv.unit_cost_minor,
                notes=f"Reversal of {tx.reference}: {reason}",
            )

    reversal_entry = reverse_journal_entry(
        db,
        business_id=business.id,
        user_id=user_id,
        entry_id=tx.journal_entry_id,
        reason=reason,
        commit=False,
    )

    tx.status = "reversed"
    tx.reversed_by_tx_id = reversal_entry.id
    tx.reversal_reason = reason

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="transaction.reversed",
        resource_type="business_transaction",
        resource_id=tx.id,
        detail=f"ref={tx.reference}; reversal_entry={reversal_entry.id}; reason={reason}",
        previous_state={"status": "confirmed"},
        resulting_state={"status": "reversed", "reversal_reason": reason},
    )
    db.commit()
    from app.services.ml_forecasting_service import invalidate_story_cache

    invalidate_story_cache(business.id)
    return {
        "transaction_id": tx.id,
        "status": "reversed",
        "reversal_journal_entry_id": reversal_entry.id,
        "reason": reason,
    }
