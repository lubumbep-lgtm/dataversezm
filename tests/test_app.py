from datetime import date

from admin_app.models import Appointment, Task, Transaction, User, WebsiteRequest, db


def test_pages_need_login(browser):
    for url in ["/admin/", "/admin/tasks", "/admin/calendar/", "/admin/requests/", "/admin/team/"]:
        r = browser.get(url)
        assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_wrong_password(browser):
    r = browser.post("/admin/login", {"email": "emp@example.com", "password": "nope"})
    assert b"Wrong email or password" in r.data


def test_post_without_csrf_is_rejected(browser):
    r = browser.c.post("/admin/login", data={"email": "emp@example.com", "password": "password123"})
    assert r.status_code == 400


def test_assign_task_shows_on_assignees_today(app, browser):
    browser.login("boss@example.com")
    with app.app_context():
        emp = User.query.filter_by(email="emp@example.com").one()
    browser.post("/admin/tasks/new", {"title": "Call the client", "assignee_id": emp.id, "due_date": date.today().isoformat()})
    browser.post("/admin/logout")
    browser.login("emp@example.com")
    assert b"Call the client" in browser.get("/admin/").data
    with app.app_context():
        t = Task.query.one()
    browser.post(f"/admin/tasks/{t.id}/status", {"status": "done"})
    with app.app_context():
        assert db.session.get(Task, t.id).status == "done"


def test_calendar_appointment(app, browser):
    browser.login("emp@example.com")
    today = date.today()
    browser.post("/admin/calendar/new", {"title": "Kickoff", "start": f"{today.isoformat()}T10:00"})
    assert b"Kickoff" in browser.get(f"/admin/calendar/?year={today.year}&month={today.month}").data
    assert b"Kickoff" in browser.get("/admin/").data
    with app.app_context():
        assert Appointment.query.count() == 1


def test_contact_form_lands_in_inbox(app, browser):
    payload = {"name": "Ada", "email": "ada@example.com", "message": "Need a forecasting model"}
    assert browser.c.post("/api/enquiry", json=payload).status_code == 201
    assert browser.c.post("/api/enquiry", json={"name": "x", "email": "bad"}).status_code == 400
    # honeypot: bots that fill the hidden field are dropped silently
    assert browser.c.post("/api/enquiry", json={**payload, "name": "Bot", "website": "x"}).status_code == 201
    browser.login("emp@example.com")
    page = browser.get("/admin/requests/").data
    assert b"Ada" in page
    with app.app_context():
        assert WebsiteRequest.query.one().service == "data science consulting"


def test_finances_admin_only(app, browser):
    browser.login("emp@example.com")
    assert browser.get("/admin/finances/").status_code == 403
    browser.post("/admin/logout")
    browser.login("boss@example.com")
    browser.post("/admin/finances/new", {"kind": "income", "amount": "1,250.50", "category": "Consulting"})
    browser.post("/admin/finances/new", {"kind": "expense", "amount": "200", "category": "Software"})
    page = browser.get("/admin/finances/").get_data(as_text=True)
    assert "1,050.50" in page  # net
    with app.app_context():
        assert sorted(t.amount_cents for t in Transaction.query) == [20000, 125050]


def test_admin_creates_employee_who_can_log_in(app, browser):
    browser.login("boss@example.com")
    r = browser.post("/admin/team/new", {"name": "New Person", "email": "new@example.com"}, follow_redirects=True)
    import re
    pw = re.search(r"Temporary password: (\S+)", r.get_data(as_text=True)).group(1)
    browser.post("/admin/logout")
    r = browser.post("/admin/login", {"email": "new@example.com", "password": pw})
    assert r.status_code == 302 and r.headers["Location"] == "/admin/"


def test_employee_cannot_add_users(browser):
    browser.login("emp@example.com")
    assert browser.post("/admin/team/new", {"name": "X", "email": "x@example.com"}).status_code == 403


def test_admin_pages_are_noindex(browser):
    browser.login("emp@example.com")
    r = browser.get("/admin/")
    assert r.status_code == 200 and "noindex" in r.headers["X-Robots-Tag"]


def test_bare_admin_redirects_to_slash(browser):
    r = browser.get("/admin")
    assert r.status_code == 308 and r.headers["Location"].endswith("/admin/")


def test_bootstrap_admin_added_even_when_other_users_exist(app, monkeypatch):
    from admin_app import _bootstrap_admin
    from admin_app.models import User

    monkeypatch.setenv("ADMIN_EMAIL", " Owner@Example.com ")
    monkeypatch.setenv("ADMIN_PASSWORD", "longenough\n")
    with app.app_context():
        _bootstrap_admin()
        owner = User.query.filter_by(email="owner@example.com").one()
        assert owner.is_admin and owner.check_password("longenough")


def test_short_admin_password_is_not_used(app, monkeypatch):
    from admin_app import _bootstrap_admin
    from admin_app.models import User

    monkeypatch.setenv("ADMIN_EMAIL", "owner@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "short")
    with app.app_context():
        _bootstrap_admin()
        assert User.query.filter_by(email="owner@example.com").first() is None
