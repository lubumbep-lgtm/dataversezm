# DataVerseZM Admin (`/admin`)

The team's private workspace lives on the same site, at **https://dataversezm.com/admin**. It has:

- **Today**: your tasks that are due or overdue, today's appointments, and how many new website requests are waiting.
- **Tasks**: create tasks, assign them to each other, set due dates and priority.
- **Calendar**: a month view of appointments.
- **Website requests**: every message sent through the contact form on `/contact/` lands here, with a status (new, contacted, proposal, won, lost) and an owner. Requests from phone, WhatsApp or email can be logged by hand.
- **Finances** (admins only): income and expenses, yearly totals, a monthly chart and spending by category.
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
