"""Database engine and per-request sessions."""

from __future__ import annotations

from flask import Flask, current_app, g
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

EXTENSION_KEY = "m70_sessionmaker"


def make_engine(url: str) -> Engine:
    """Create an engine; SQLite gets foreign keys and WAL turned on."""
    engine = create_engine(url)

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record):  # pragma: no branch
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    return engine


def init_app(app: Flask, url: str) -> None:
    """Attach a session factory to the app and close sessions per request."""
    app.extensions[EXTENSION_KEY] = sessionmaker(
        bind=make_engine(url), expire_on_commit=False
    )
    app.teardown_appcontext(_close_session)


def dispose(app: Flask) -> None:
    """Close every pooled connection (used at shutdown and in tests)."""
    maker = app.extensions.get(EXTENSION_KEY)
    if maker is not None:
        maker.kw["bind"].dispose()


def get_session() -> Session:
    """The session for the current request."""
    if "db_session" not in g:
        g.db_session = current_app.extensions[EXTENSION_KEY]()
    return g.db_session


def _close_session(_exc: BaseException | None) -> None:
    session = g.pop("db_session", None)
    if session is not None:
        session.close()
