"""Entry point for gunicorn: ``gunicorn m70serialnumbers.wsgi:app``."""

from .app import create_app

app = create_app()
