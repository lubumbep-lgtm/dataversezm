"""Run the admin locally: `python run_admin.py`, then open http://127.0.0.1:5000/admin"""

from admin_app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
