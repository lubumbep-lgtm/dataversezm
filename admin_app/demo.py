"""`flask seed-demo` fills an empty database with sample data to try the app."""

from datetime import date, datetime, time, timedelta

import click

from .models import Appointment, Task, Transaction, User, WebsiteRequest, db


def register(app):
    @app.cli.command("seed-demo")
    def seed_demo():
        """Add demo users and sample data (only into an empty database)."""
        if User.query.first():
            raise click.ClickException("Database already has users; demo data is only for an empty one.")
        people = []
        for name, email, admin in [
            ("Demo Admin", "admin@example.com", True),
            ("Sam Rivera", "sam@example.com", False),
            ("Jordan Lee", "jordan@example.com", False),
        ]:
            u = User(name=name, email=email, is_admin=admin)
            u.set_password("demo-password")
            db.session.add(u)
            people.append(u)
        db.session.flush()
        a, s, j = people
        today = date.today()
        for title, who, due, pr in [
            ("Send proposal to Northwind", a, today, "high"),
            ("Review churn model results", a, today - timedelta(days=1), "normal"),
            ("Prepare workshop slides", s, today + timedelta(days=2), "normal"),
            ("Clean Q4 sales dataset", j, today, "normal"),
            ("Invoice Contoso for November", a, None, "low"),
        ]:
            db.session.add(Task(title=title, assignee_id=who.id, created_by_id=a.id, due_date=due, priority=pr))
        for title, d, h, who in [
            ("Discovery call: Fabrikam", 0, 10, a), ("Team standup", 0, 9, None),
            ("Model review with client", 2, 14, s), ("Quarterly planning", 6, 13, a),
        ]:
            db.session.add(Appointment(title=title, start=datetime.combine(today + timedelta(days=d), time(h)),
                                       owner_id=who.id if who else None, created_by_id=a.id))
        for name, company, msg, st in [
            ("Maria Gomez", "Fabrikam", "We want to forecast demand across 40 stores.", "new"),
            ("Tom Becker", "Litware", "Looking for help building a churn model.", "new"),
            ("Priya Nair", "Adatum", "Can you run a data literacy workshop?", "contacted"),
        ]:
            db.session.add(WebsiteRequest(name=name, company=company, email=f"{name.split()[0].lower()}@example.com",
                                          message=msg, status=st,
                                          service="training" if "workshop" in msg else "data science consulting"))
        for m in range(1, today.month + 1):
            db.session.add(Transaction(kind="income", amount_cents=1_800_000 + m * 95_000, category="Consulting",
                                       description="Client retainers", date=date(today.year, m, 5), created_by_id=a.id))
            db.session.add(Transaction(kind="expense", amount_cents=620_000, category="Payroll",
                                       description="Salaries", date=date(today.year, m, 25), created_by_id=a.id))
            db.session.add(Transaction(kind="expense", amount_cents=85_000 + m * 4_000, category="Software",
                                       description="Cloud and licences", date=date(today.year, m, 12), created_by_id=a.id))
        db.session.commit()
        click.echo("Demo data added. Sign in as admin@example.com / demo-password")
