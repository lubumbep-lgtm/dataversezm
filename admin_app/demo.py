"""`flask seed-demo` fills an empty database with sample data to try the app."""

from datetime import date, datetime, time, timedelta

import click

from .models import (
    Appointment, Client, Invoice, InvoiceItem, Payment, ProductNote, Quote, QuoteItem, Subscription, Task, Transaction,
    User, WebsiteRequest, db,
)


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
        for name, company, prod, msg in [
            ("Mwila Banda", "Banda Poultry Farms", "nkuku", "We keep about 2,000 layers and want early disease warnings."),
            ("Grace Phiri", "Phiri Hardware", "zogulitsa", "Three branches, need stock tracking and daily sales reports."),
            ("Joseph Tembo", "Tembo Logistics", "antchito", "Payroll for 45 staff including NAPSA and NHIMA."),
        ]:
            db.session.add(WebsiteRequest(name=name, company=company, email=f"{name.split()[0].lower()}@example.com",
                                          service="product enquiry", product=prod, message=msg))
        db.session.add(Task(title="Prepare Nkuku demo for Banda Farms", assignee_id=s.id, created_by_id=a.id,
                            due_date=today + timedelta(days=1), product="nkuku"))
        db.session.add(Task(title="Add barcode scanning to stock screen", assignee_id=j.id, created_by_id=a.id,
                            product="zogulitsa", priority="high"))
        db.session.add(ProductNote(product="zogulitsa", author_id=a.id,
                                   body="Two hardware shops asked for barcode scanning. Worth prioritising for Q1."))
        clients = []
        for name, company, email, subs in [
            ("Grace Phiri", "Phiri Hardware", "grace@example.com", [("zogulitsa", "3 branches, monthly", 85000, -200, 12)]),
            ("Joseph Tembo", "Tembo Logistics", "joseph@example.com", [("antchito", "45 staff, annual", 1800000, -340, 25)]),
            ("Mwila Banda", "Banda Poultry Farms", "mwila@example.com", [("nkuku", "Annual licence", 600000, -100, 265)]),
            ("Priya Nair", "Adatum", "priya@example.com", [("Training", "Data literacy workshop", 450000, -20, 40),
                                                           ("Data science consulting", "Retainer", 2500000, -60, 120)]),
        ]:
            c = Client(name=name, company=company, email=email, phone="+260 97 000 0000", address="Lusaka, Zambia")
            db.session.add(c)
            db.session.flush()
            clients.append(c)
            for service, plan, cents, start, end in subs:
                db.session.add(Subscription(client_id=c.id, service=service, plan=plan, amount_cents=cents,
                                            start_date=today + timedelta(days=start), end_date=today + timedelta(days=end)))
        for n, (c, status, items, issued) in enumerate([
            (clients[0], "sent", [("Zogulitsa monthly subscription (3 branches)", 1, 85000)], -20),
            (clients[1], "paid", [("Antchito annual licence (45 staff)", 1, 1800000), ("Onboarding and data import", 1, 250000)], -40),
            (clients[3], "draft", [("Data literacy workshop, 1 day", 1, 450000), ("Workshop materials", 12, 2500)], 0),
            (clients[2], "partial", [("Nkuku annual licence", 1, 600000), ("On-farm setup and training", 1, 150000)], -10),
        ], start=1):
            inv = Invoice(number=f"INV-{today.year}-{n:04d}", client_id=c.id, status=status, created_by_id=a.id,
                          issue_date=today + timedelta(days=issued), due_date=today + timedelta(days=issued + 14),
                          notes="Bank: Zanaco, Account 0000000000, Branch Cairo Road.\nThank you for your business.")
            inv.items = [InvoiceItem(position=i, description=d, quantity=q, unit_price_cents=p) for i, (d, q, p) in enumerate(items)]
            if status == "partial":
                inv.status = "sent"
                inv.payments = [Payment(amount_cents=300000, paid_on=today - timedelta(days=4), method="mobile money",
                                        reference="Airtel 88213", created_by_id=a.id)]
            if status == "paid":
                inv.paid_on = today + timedelta(days=issued + 5)
                inv.payments = [Payment(amount_cents=inv.total_cents, paid_on=inv.paid_on, method="bank transfer",
                                        created_by_id=a.id)]
            db.session.add(inv)
        for n, (c, status, items, valid) in enumerate([
            (clients[0], "sent", [("Zogulitsa: add 2 more branches (annual)", 2, 420000), ("Barcode scanners", 2, 95000)], 20),
            (clients[3], "accepted", [("Customer churn model", 1, 2800000), ("Dashboard and handover", 1, 600000)], 25),
        ], start=1):
            db.session.add(Quote(number=f"QUO-{today.year}-{n:04d}", client_id=c.id, status=status, created_by_id=a.id,
                                 issue_date=today - timedelta(days=5), valid_until=today + timedelta(days=valid),
                                 notes="Prices exclude VAT. Valid for the period shown.",
                                 items=[QuoteItem(position=i, description=d, quantity=q, unit_price_cents=p)
                                        for i, (d, q, p) in enumerate(items)]))
        db.session.commit()
        click.echo("Demo data added. Sign in as admin@example.com / demo-password")
