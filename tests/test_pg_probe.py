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
