"""Vercel entry point: serves /admin/* and /api/enquiry with the Flask admin app."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from admin_app import create_app  # noqa: E402

app = create_app()
