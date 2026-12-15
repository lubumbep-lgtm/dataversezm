import json
from datetime import date, timedelta
from unittest.mock import patch

from admin_app.models import (
    Appointment, Client, EmailMessage, Invoice, ProductNote, Subscription, Task, Transaction, User, WebsiteRequest, db,
)


def _login_admin(browser):
    browser.login("boss@example.com")


def test_product_enquiry_lands_on_product_page(app, browser):
    r = browser.c.post("/api/enquiry", json={"name": "Mwila Banda", "email": "mwila@example.com", "product": "nkuku",
                                             "company": "Banda Farms", "message": "2,000 birds"})
    assert r.status_code == 201
    with app.app_context():
        req = WebsiteRequest.query.one()
        assert req.product == "nkuku" and req.service == "product enquiry"
    browser.login("emp@example.com")
    page = browser.get("/admin/products/nkuku").get_data(as_text=True)
    assert "Mwila Banda" in page
    assert "Mwila Banda" not in browser.get("/admin/products/antchito").get_data(as_text=True)
    assert browser.get("/admin/products/unknown").status_code == 404


def test_unknown_product_is_ignored(app, browser):
    browser.c.post("/api/enquiry", json={"name": "A", "email": "a@example.com", "product": "<script>"})
    with app.app_context():
        assert WebsiteRequest.query.one().product is None


def test_product_tasks_and_notes(app, browser):
    browser.login("emp@example.com")
    browser.post("/admin/tasks/new", {"title": "Fix stock report", "product": "zogulitsa"})
    browser.post("/admin/products/zogulitsa/notes", {"body": "Client asked for barcode scanning"})
    page = browser.get("/admin/products/zogulitsa").get_data(as_text=True)
    assert "Fix stock report" in page and "barcode scanning" in page
    assert "Fix stock report" not in browser.get("/admin/products/nkuku").get_data(as_text=True)
    with app.app_context():
        assert Task.query.one().product == "zogulitsa" and ProductNote.query.count() == 1


def test_appointments_list(app, browser):
    browser.login("emp@example.com")
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    r = browser.post("/admin/calendar/new", {"title": "Demo for Banda Farms", "start": f"{tomorrow}T09:30", "back": "list"})
    assert r.headers["Location"].endswith("/admin/calendar/appointments")
    assert "Demo for Banda Farms" in browser.get("/admin/calendar/appointments").get_data(as_text=True)
    assert "Demo for Banda Farms" not in browser.get("/admin/calendar/appointments?show=past").get_data(as_text=True)


def test_email_client_without_resend_config(app, browser, monkeypatch):
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    browser.c.post("/api/enquiry", json={"name": "Ada", "email": "ada@example.com"})
    browser.login("emp@example.com")
    with app.app_context():
        rid = WebsiteRequest.query.one().id
    page = browser.get(f"/admin/requests/{rid}").get_data(as_text=True)
    assert "Email isn" in page
    browser.post(f"/admin/requests/{rid}/email", {"subject": "Hi", "body": "Hello"})
    with app.app_context():
        assert EmailMessage.query.one().status == "failed"


def test_email_client_via_resend(app, browser, monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setenv("RESEND_FROM", "DataVerseZM <hello@dataversezm.com>")
    browser.c.post("/api/enquiry", json={"name": "Ada", "email": "ada@example.com"})
    browser.login("emp@example.com")
    with app.app_context():
        rid = WebsiteRequest.query.one().id
    sent = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"id": "msg_123"}'

    def fake_urlopen(req, timeout=0):
        sent["url"] = req.full_url
        sent["auth"] = req.headers["Authorization"]
        sent["body"] = json.loads(req.data)
        return Resp()

    with patch("admin_app.emailer.urllib.request.urlopen", fake_urlopen):
        browser.post(f"/admin/requests/{rid}/email", {"subject": "Your enquiry", "body": "Hello Ada"})
    assert sent["url"] == "https://api.resend.com/emails" and sent["auth"] == "Bearer re_test"
    assert sent["body"]["to"] == ["ada@example.com"] and sent["body"]["reply_to"] == "emp@example.com"
    with app.app_context():
        m = EmailMessage.query.one()
        assert m.status == "sent" and m.provider_id == "msg_123"
        assert db.session.get(WebsiteRequest, rid).status == "contacted"


def test_client_from_request_and_subscription_ending(app, browser):
    browser.c.post("/api/enquiry", json={"name": "Chanda", "email": "chanda@example.com", "product": "antchito"})
    browser.login("emp@example.com")
    with app.app_context():
        rid = WebsiteRequest.query.one().id
    r = browser.post(f"/admin/clients/from-request/{rid}")
    with app.app_context():
        c = Client.query.one()
        assert db.session.get(WebsiteRequest, rid).client_id == c.id
        sub = Subscription.query.one()
        assert sub.service == "antchito"
        cid, sid = c.id, sub.id
    end = (date.today() + timedelta(days=10)).isoformat()
    browser.post(f"/admin/clients/{cid}/subscriptions/{sid}", {"end_date": end, "action": "renew"})
    assert "Subscriptions ending soon" in browser.get("/admin/").get_data(as_text=True)
    page = browser.get("/admin/clients/?show=ending").get_data(as_text=True)
    assert "Chanda" in page and "10 days left" in page
    # Same email again links to the same client, not a duplicate
    browser.c.post("/api/enquiry", json={"name": "Chanda M", "email": "CHANDA@example.com"})
    with app.app_context():
        rid2 = WebsiteRequest.query.filter_by(name="Chanda M").one().id
    browser.post(f"/admin/clients/from-request/{rid2}")
    with app.app_context():
        assert Client.query.count() == 1


def test_invoice_lifecycle(app, browser):
    _login_admin(browser)
    browser.post("/admin/clients/new", {"name": "Banda Farms", "email": "b@example.com"})
    with app.app_context():
        cid = Client.query.one().id
    r = browser.post("/admin/finances/invoices/new", {
        "client_id": cid, "issue_date": date.today().isoformat(), "due_date": (date.today() - timedelta(days=1)).isoformat(),
        "item_description": ["Nkuku annual licence", "Setup", ""], "item_quantity": ["1", "2", "1"],
        "item_price": ["1,500.00", "250", ""],
    })
    with app.app_context():
        inv = Invoice.query.one()
        assert inv.number == f"INV-{date.today().year}-0001" and inv.total_cents == 200000 and len(inv.items) == 2
        iid = inv.id
    browser.post(f"/admin/finances/invoices/{iid}/status", {"status": "sent"})
    with app.app_context():
        assert db.session.get(Invoice, iid).display_status == "overdue"
    assert b"2,000.00" in browser.get(f"/admin/finances/invoices/{iid}/print").data
    browser.post(f"/admin/finances/invoices/{iid}/status", {"status": "paid"})
    with app.app_context():
        t = Transaction.query.one()
        assert t.kind == "income" and t.amount_cents == 200000 and t.category == "Invoices"
    browser.post(f"/admin/finances/invoices/{iid}/status", {"status": "sent"})
    with app.app_context():
        assert Transaction.query.count() == 0


def test_invoices_admin_only(browser):
    browser.login("emp@example.com")
    assert browser.get("/admin/finances/invoices/").status_code == 403


def test_old_database_gets_new_columns(tmp_path, monkeypatch):
    import sqlite3

    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.executescript("""
      CREATE TABLE user (id INTEGER PRIMARY KEY, email VARCHAR(255), name VARCHAR(120), password_hash VARCHAR(255),
        is_admin BOOLEAN, active BOOLEAN, created_at DATETIME);
      CREATE TABLE task (id INTEGER PRIMARY KEY, title VARCHAR(200), notes TEXT, due_date DATE, status VARCHAR(20),
        priority VARCHAR(10), assignee_id INTEGER, created_by_id INTEGER, created_at DATETIME);
      CREATE TABLE website_request (id INTEGER PRIMARY KEY, name VARCHAR(200), email VARCHAR(255), company VARCHAR(200),
        phone VARCHAR(50), service VARCHAR(60), message TEXT, status VARCHAR(20), assignee_id INTEGER, received_at DATETIME);
      INSERT INTO website_request (name, email, status, service) VALUES ('Old', 'old@example.com', 'new', 'other');
    """)
    con.commit()
    con.close()
    from admin_app import create_app

    app = create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{path}", "SECRET_KEY": "t"})
    with app.app_context():
        r = WebsiteRequest.query.one()
        assert r.name == "Old" and r.product is None and r.client_id is None
