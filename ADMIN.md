# DataVerseZM Admin (`/admin`)

The team's private workspace lives on the same site, at **https://dataversezm.com/admin**. It has:

- **Today**: your tasks that are due or overdue, today's appointments, and how many new website requests are waiting.
- **Tasks**: create tasks, assign them to each other, set due dates and priority.
- **Calendar** and **Appointments**: a month view, plus a list of upcoming and past appointments.
- **Website requests**: every message from the contact form on `/contact/` and from the **Enquire** buttons on `/products/` lands here, with a status, an owner, and an **Email** box to reply to the client (through Resend). One click turns a request into a client, and another books an appointment with them.
- **Clients**: contact details, which products or services each client uses, and subscription start and end dates. Subscriptions ending within 30 days are highlighted here and on Today.
- **Zogulitsa, Antchito, Nkuku**: one page per product with its enquiries, its own tasks and a notes board.
- **Finances** (admins only): income and expenses, yearly totals, a monthly chart and spending by category.
- **Quotations** (admins only): quotes for clients with line items and a valid-until date. Each one moves through draft, sent, accepted or declined, and shows as expired once its date passes. You can print it or save it as a PDF, and turn an accepted quote into a draft invoice with one click.
- **Invoices** (admins only): invoices for clients with line items and due dates. You can record full or partial payments with a date, method and reference. Each invoice shows its balance due and moves through draft, sent, partially paid and paid, and shows as overdue after its due date. Every payment is added to income automatically, and removing a payment removes its income entry.
- **Team**: each employee has their own login. Admins add people, reset passwords and disable accounts.

The public pages are unchanged static HTML. Only `/admin/*` and `/api/enquiry` run code: a small Python (Flask) app in `admin_app/`, deployed by Vercel as a serverless function (`api/index.py`, routed in `vercel.json`).

## One-time setup on Vercel

1. **Add a database.** In the Vercel project, open **Storage**, create a Postgres database (Neon) and connect it to this project. That adds `DATABASE_URL` (or `POSTGRES_URL`) automatically.
2. **Add environment variables** under **Settings > Environment Variables**:
   - `SECRET_KEY`: a long random string, e.g. from `python -c "import secrets; print(secrets.token_hex(32))"`
   - `ADMIN_EMAIL` and `ADMIN_PASSWORD` (8+ characters): your first admin login. It is created automatically the first time the app starts with an empty database.
   - `ADMIN_NAME` (optional): your display name.
3. **Redeploy**, then open `/admin` and sign in.
4. Add the rest of the team under **Team**. Each person gets a temporary password to share privately, and can change it under their name in the sidebar.

### Sending email to clients (Resend)

1. Create a free account at [resend.com](https://resend.com).
2. In Resend, open **Domains > Add domain** and enter `dataversezm.com`. Resend shows a few DNS records (TXT and MX). Add them where your domain's DNS is managed (if the domain is on Vercel: Vercel dashboard > **Domains** > dataversezm.com > **DNS Records**). Wait until Resend shows the domain as **Verified** (usually minutes, sometimes a few hours).
3. In Resend, open **API Keys > Create API key** with **Sending access** and copy it (it starts with `re_`).
4. In Vercel > **Settings > Environment Variables**, add these, ticking **Production and Preview**:
   - `RESEND_API_KEY`: the key from step 3
   - `RESEND_FROM` (optional): the sender, typed without quotes, e.g. `DataVerseZM <hello@dataversezm.com>` (any address at the verified domain). If it's missing or unreadable, the admin uses `DataVerseZM <hello@dataversezm.com>`. The email form shows which sender will be used.
5. Redeploy. Replies from clients go to the email of the team member who sent the message.

Optional: `CURRENCY` sets the currency label on invoices and finances (default `ZMW`).

Until the database and `SECRET_KEY` are set, `/admin` returns an error, and the contact form falls back to opening an email to dataversezm@gmail.com, as it did before.

## Run it locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # set SECRET_KEY; leave DATABASE_URL empty to use SQLite
FLASK_APP=run_admin.py flask seed-demo     # optional sample data (admin@example.com / demo-password)
python run_admin.py         # http://127.0.0.1:5000/admin
pytest                      # tests
```

## Security notes

- Admin pages send `noindex` headers and `/admin` is disallowed in `robots.txt`.
- Passwords are hashed, sessions use secure cookies, and every admin form has CSRF protection.
- The contact form endpoint is public by nature. It only takes short plain fields and drops bot submissions that fill a hidden honeypot field.
