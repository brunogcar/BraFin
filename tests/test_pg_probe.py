"""tests/test_pg_probe.py — [1.0.0.40] the PostgreSQL readiness
probe's own pins (the user is standing up a server — the probe is
what they can verify TODAY, before the migration phase ships).
"""
from __future__ import annotations

import pytest


def test_the_url_shapes():
    from core.pg_probe import _parse_url

    p = _parse_url("postgresql://brafin:t@192.168.1.12:5432/brafin")
    assert p == {"user": "brafin", "host": "192.168.1.12",
                 "port": 5432, "db": "brafin"}
    # the port defaults
    p2 = _parse_url("postgresql://u:p@host/db")
    assert p2["port"] == 5432
    with pytest.raises(ValueError):
        _parse_url("mysql://u:p@host/db")
    with pytest.raises(ValueError):
        _parse_url("not a url")


def test_the_credentials_never_echo(capsys):
    from core.pg_probe import _mask, main

    url = "postgresql://brafin:teclado1@192.168.1.12:5432/brafin"
    assert "teclado1" not in _mask(url)
    assert "@192.168.1.12:5432/brafin" in _mask(url)

    # the CLI path itself: the URL's password never lands on stdout
    assert main([url]) in (0, 1)
    out = capsys.readouterr().out
    assert "teclado1" not in out


def test_the_no_url_hint():
    from core.pg_probe import main
    assert main([]) == 2


def test_the_tcp_leg_names_its_target(capsys):
    """An unreachable host (the TEST-NET block never answers) exits 1
    with the host:port named — the next report self-diagnoses."""
    from core.pg_probe import main
    rc = main(["postgresql://u:p@192.0.2.1:5432/brafin"])
    assert rc == 1
    out = capsys.readouterr().out
    assert "192.0.2.1:5432" in out
    assert "inalcançável" in out


def test_the_psycopg2_branch_never_crashes_after_auth(monkeypatch):
    """[1.0.0.41] z.ai P1-1, RAN with a DBAPI-faithful stub: the
    psycopg2 branch chained .fetchone() on cursor.execute()'s None
    (only psycopg v3 returns a chainable cursor) — a raw
    AttributeError right after '✓ conexão: autenticado', for exactly
    the users the runbook sent here. The probe holds the cursor and
    fetches from it now; this pin replays the crash shape with a
    faithful psycopg2 stub and asserts the probe LINES answer."""
    import types
    import core.pg_probe as pp

    class _Cur:
        def __init__(self):
            self.executed: list[str] = []

        def execute(self, sql):
            self.executed.append(sql)
            return None           # psycopg2's documented shape

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def fetchone(self):
            # version(), current_database(), current_user()
            return ("PostgreSQL 17.12 (Debian)", "brafin", "brafin")

    class _Conn:
        def cursor(self):
            return _Cur()

        def commit(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(
        pp, "_driver", lambda: "psycopg2", raising=True)
    monkeypatch.setattr(
        pp.httpx if hasattr(pp, "httpx") else pp, "post", None,
        raising=False)
    import httpx as _httpx
    monkeypatch.setattr(
        _httpx, "post",
        lambda *a, **kw: types.SimpleNamespace(
            status_code=200, content=b"ok"), raising=True)

    # a URL with a resolvable-by-stub target: the TCP leg needs a
    # listening socket — use the loopback probe-free path by pointing
    # at a port we open ourselves
    import socket
    import threading
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]

    def _accept():
        try:
            c, _ = srv.accept()
            c.close()
        except OSError:
            pass

    threading.Thread(target=_accept, daemon=True).start()
    url = f"postgresql://u:p@127.0.0.1:{port}/db"
    monkeypatch.setattr(
        pp, "_driver", lambda: "psycopg2", raising=True)
    # psycopg2.connect(dsn) → the stub connection
    import sys
    fake_mod = types.ModuleType("psycopg2_fake")
    fake_mod.connect = lambda dsn: _Conn()
    monkeypatch.setitem(sys.modules, "psycopg2", fake_mod)

    rc = pp.main([url])
    srv.close()
    assert rc == 0
