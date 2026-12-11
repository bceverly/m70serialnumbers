"""Model helpers, and that the migrations build exactly the models' schema."""

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from m70serialnumbers.models import Base, Pistol
from tests.conftest import alembic_config


def test_masked_serial():
    """Unknown digits are shown as x; a letter gets a dash."""
    assert (
        Pistol(
            serial_letter="D", serial_first3="240", serial_digit_count=6
        ).masked_serial
        == "D-240xxx"
    )
    assert (
        Pistol(
            serial_letter=None, serial_first3="012", serial_digit_count=3
        ).masked_serial
        == "012"
    )


def test_photo_name():
    """Only left and right exist."""
    pistol = Pistol(left_photo="l.jpg", right_photo=None)
    assert pistol.photo_name("left") == "l.jpg"
    assert pistol.photo_name("right") is None
    assert pistol.photo_name("top") is None


def test_migrations_match_models(tmp_path):
    """No difference between the migrated database and the models."""
    url = f"sqlite:///{tmp_path / 'm.db'}"
    command.upgrade(alembic_config(url), "head")
    engine = create_engine(url)
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()
    assert not diff


def test_downgrade_and_upgrade_again(tmp_path):
    """The chain can be walked down to nothing and back up."""
    url = f"sqlite:///{tmp_path / 'm.db'}"
    config = alembic_config(url)
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    engine = create_engine(url)
    assert "pistols" not in inspect(engine).get_table_names()
    command.upgrade(config, "head")
    assert "pistols" in inspect(engine).get_table_names()
    engine.dispose()


def test_migrations_read_the_settings_file(tmp_path, monkeypatch):
    """Without an explicit URL, env.py uses the database in config.yaml."""
    from tests.conftest import write_config  # pylint: disable=import-outside-toplevel

    monkeypatch.setenv("M70_CONFIG", str(write_config(tmp_path)))
    config = alembic_config("")
    config.attributes.pop("database_url")
    command.upgrade(config, "head")
    assert (tmp_path / "m70.db").is_file()
