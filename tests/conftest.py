import re

import pytest

from admin_app import create_app
from admin_app.models import User, db


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
        "SECRET_KEY": "test",
    })
    with app.app_context():
        db.create_all()
        for email, admin in [("boss@example.com", True), ("emp@example.com", False)]:
            u = User(email=email, name=email.split("@")[0].title(), is_admin=admin)
            u.set_password("password123")
            db.session.add(u)
        db.session.commit()
    return app


class Browser:
    def __init__(self, client):
        self.c = client

    def csrf(self):
        r = self.c.get("/admin/login")
        if r.status_code == 302:  # already signed in
            r = self.c.get("/admin/account")
        page = r.get_data(as_text=True)
        m = re.search(r'name="_csrf" value="([^"]+)"', page)
        return m.group(1)

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def post(self, url, data=None, **kw):
        data = dict(data or {})
        data["_csrf"] = self.csrf()
        return self.c.post(url, data=data, **kw)

    def login(self, email):
        return self.post("/admin/login", {"email": email, "password": "password123"})


@pytest.fixture
def browser(app):
    return Browser(app.test_client())
