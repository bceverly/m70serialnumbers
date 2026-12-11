"""Alembic environment: the database comes from the application settings."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from m70serialnumbers.config import load_settings
from m70serialnumbers.models import Base

config = context.config
if config.config_file_name is not None and config.attributes.get(
    "configure_logger", True
):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def database_url() -> str:
    """URL given by the caller (tests), else the one in the settings file."""
    url = config.attributes.get("database_url")
    if url:
        return url
    settings = load_settings()
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    return settings.database_url


def run_offline() -> None:
    """Emit SQL instead of running it."""
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    """Run the migrations against the database."""
    engine = create_engine(database_url())
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
