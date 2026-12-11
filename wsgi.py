"""WSGI entry point for gunicorn (used when the app runs in Docker or on a host).

Local use does not need this file: run `python run.py` instead.
"""

from app.mockchat import bp as mockchat_bp
from app.web import create_app

app = create_app()
app.register_blueprint(mockchat_bp)
