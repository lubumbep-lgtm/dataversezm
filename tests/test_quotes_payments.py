from datetime import date, timedelta

from admin_app.models import Client, Invoice, InvoiceItem, Payment, Quote, Transaction, User, db


def _client(app, browser):
    browser.login("boss@example.com")
    browser.post("/admin/clients/new", {"name": "Banda Farms", "email": "b@example.com"})
    with app.app_context():
        return Client.query.one().id


def _invoice(app, browser, cid, total="1000"):
    browser.post("/admin/finances/invoices/new", {
        "client_id": cid, "due_date": (date.today() + timedelta(days=14)).isoformat(),
        "item_description": ["Consulting"], "item_quantity": ["1"], "item_price": [total],
    })
    with app.app_context():
        iid = Invoice.query.order_by(Invoice.id.desc()).first().id
    browser.post(f"/admin/finances/invoices/{iid}/status", {"status": "sent"})
    return iid


def test_quote_to_invoice(app, browser):
    cid = _client(app, browser)
    browser.post("/admin/finances/quotes/new", {
        "client_id": cid, "valid_until": (date.today() + timedelta(days=30)).isoformat(),
        "item_description": ["Nkuku annual licence", "Training day"], "item_quantity": ["1", "2"],
        "item_price": ["6,000", "1,500"], "notes": "Includes setup",
    })
    with app.app_context():
        q = Quote.query.one()
        assert q.number == f"QUO-{date.today().year}-0001" and q.total_cents == 900000
        qid = q.id
    page = browser.get(f"/admin/finances/quotes/{qid}/print").get_data(as_text=True)
    assert "QUOTATION" in page and "9,000.00" in page and "Valid until" in page
    # Can't convert before it's accepted
    browser.post(f"/admin/finances/quotes/{qid}/convert")
    with app.app_context():
        assert Invoice.query.count() == 0
    browser.post(f"/admin/finances/quotes/{qid}/status", {"status": "sent"})
    browser.post(f"/admin/finances/quotes/{qid}/status", {"status": "accepted"})
    r = browser.post(f"/admin/finances/quotes/{qid}/convert")
    with app.app_context():
        inv = Invoice.query.one()
        assert inv.status == "draft" and inv.total_cents == 900000 and len(inv.items) == 2
        assert "QUO-" in inv.notes and db.session.get(Quote, qid).invoice_id == inv.id
        assert r.headers["Location"].endswith(f"/admin/finances/invoices/{inv.id}")
    # Converting twice doesn't make a second invoice
    browser.post(f"/admin/finances/quotes/{qid}/convert")
    with app.app_context():
        assert Invoice.query.count() == 1


def test_expired_quote(app, browser):
    cid = _client(app, browser)
    browser.post("/admin/finances/quotes/new", {
        "client_id": cid, "issue_date": (date.today() - timedelta(days=40)).isoformat(),
        "valid_until": (date.today() - timedelta(days=10)).isoformat(),
        "item_description": ["X"], "item_quantity": ["1"], "item_price": ["10"],
    })
    with app.app_context():
        qid = Quote.query.one().id
    browser.post(f"/admin/finances/quotes/{qid}/status", {"status": "sent"})
    with app.app_context():
        assert db.session.get(Quote, qid).display_status == "expired"


def test_partial_payments(app, browser):
    cid = _client(app, browser)
    iid = _invoice(app, browser, cid, "1000")
    browser.post(f"/admin/finances/invoices/{iid}/payments", {"amount": "400", "method": "mobile money", "reference": "AM123"})
    with app.app_context():
        inv = db.session.get(Invoice, iid)
        assert inv.display_status == "partially paid" and inv.balance_cents == 60000
        assert Transaction.query.one().amount_cents == 40000
    page = browser.get(f"/admin/finances/invoices/{iid}/print").get_data(as_text=True)
    assert "Balance due" in page and "600.00" in page
    # Overpaying is refused
    browser.post(f"/admin/finances/invoices/{iid}/payments", {"amount": "700"})
    with app.app_context():
        assert Payment.query.count() == 1
    browser.post(f"/admin/finances/invoices/{iid}/payments", {"amount": "600"})
    with app.app_context():
        inv = db.session.get(Invoice, iid)
        assert inv.status == "paid" and inv.balance_cents == 0 and Transaction.query.count() == 2
        pid = inv.payments[-1].id
    # Removing a payment reopens the invoice and removes its income
    browser.post(f"/admin/finances/invoices/{iid}/payments/{pid}/delete")
    with app.app_context():
        inv = db.session.get(Invoice, iid)
        assert inv.status == "sent" and inv.balance_cents == 60000 and Transaction.query.count() == 1


def test_no_payments_on_drafts_and_no_cancel_with_payments(app, browser):
    cid = _client(app, browser)
    browser.post("/admin/finances/invoices/new", {
        "client_id": cid, "item_description": ["X"], "item_quantity": ["1"], "item_price": ["100"]})
    with app.app_context():
        iid = Invoice.query.one().id
    browser.post(f"/admin/finances/invoices/{iid}/payments", {"amount": "50"})
    with app.app_context():
        assert Payment.query.count() == 0
    browser.post(f"/admin/finances/invoices/{iid}/status", {"status": "sent"})
    browser.post(f"/admin/finances/invoices/{iid}/payments", {"amount": "50"})
    browser.post(f"/admin/finances/invoices/{iid}/status", {"status": "cancelled"})
    with app.app_context():
        assert db.session.get(Invoice, iid).status == "sent"


def test_old_paid_invoices_get_a_payment(app):
    from admin_app import _backfill_payments

    with app.app_context():
        boss = User.query.filter_by(email="boss@example.com").one()
        c = Client(name="Old client")
        db.session.add(c)
        db.session.flush()
        t = Transaction(kind="income", amount_cents=50000, category="Invoices", date=date.today(), created_by_id=boss.id)
        db.session.add(t)
        db.session.flush()
        inv = Invoice(number="INV-2026-0099", client_id=c.id, status="paid", paid_on=date.today(),
                      transaction_id=t.id, created_by_id=boss.id,
                      items=[InvoiceItem(description="Old work", quantity=1, unit_price_cents=50000)])
        db.session.add(inv)
        db.session.commit()
        _backfill_payments()
        _backfill_payments()  # running twice must not double up
        inv = Invoice.query.filter_by(number="INV-2026-0099").one()
        assert len(inv.payments) == 1 and inv.payments[0].transaction_id == t.id
        assert inv.balance_cents == 0 and inv.status == "paid" and Transaction.query.count() == 1


def test_quotes_admin_only(browser):
    browser.login("emp@example.com")
    assert browser.get("/admin/finances/quotes/").status_code == 403
