"""`planning-server teardown` (roadmap step 10: "There is no teardown command, and stopping a second server isn't
covered."): stops the server this config started (its pid file) and drops the config's database."""
from __future__ import annotations

import subprocess
import sys
import time

from sqlalchemy import create_engine, text

from planning_system.configuration import ConfigSection
from planning_system.server.bootstrap import PostgresDatabaseSetup
from planning_system.server.server_pid_file import ServerPidFile
from tests.planning_system.postgres_test_database import dsn, throwaway_database


def test_the_pid_file_names_the_running_server_and_stop_ends_it(tmp_path):
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
    pid_file = ServerPidFile(tmp_path / "run", 8901)
    pid_file.write(process.pid)
    assert pid_file.path == tmp_path / "run" / "server-8901.pid"
    assert pid_file.stop(timeout_seconds=10) == process.pid
    assert process.wait(5) is not None and not pid_file.path.exists()


def test_stop_without_a_pid_file_or_with_a_dead_pid_stops_nothing(tmp_path):
    pid_file = ServerPidFile(tmp_path, 8902)
    assert pid_file.stop() is None
    pid_file.write(2 ** 22 + 12345)                  # no such process
    assert pid_file.stop() is None and not pid_file.path.exists()


def test_drop_database_removes_the_configured_database_even_with_open_connections():
    with throwaway_database() as url:
        section = ConfigSection("storage", {"dsn": dsn(url)})
        engine = create_engine(url)
        connection = engine.connect()                # a server still connected must not block the drop
        try:
            assert PostgresDatabaseSetup(section).drop_database() is True
            assert PostgresDatabaseSetup(section).drop_database() is False
        finally:
            try:
                connection.close()
            except Exception:  # noqa: BLE001 - the drop terminated it
                pass
            engine.dispose()
        admin = create_engine(url.set(database="postgres"))
        with admin.connect() as conn:
            assert conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database}).first() \
                is None
        admin.dispose()
