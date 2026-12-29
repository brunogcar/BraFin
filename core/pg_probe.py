"""core/pg_probe.py — [1.0.0.40] THE POSTGRESQL READINESS PROBE.

    python -m core.pg_probe "postgresql://brafin:…@192.168.1.12:5432/brafin"

The user is standing up a PostgreSQL server for BraFin's data
("im setting up a server… postgresql://brafin:…@192.168.1.12:5432/
brafin — i want to make sure brafin already supports it… after that
i will migrate the db from file to that postgresql server"). The
honest status (SPINOFF.md §9b): the external READ path arrives with
the migration phase — `WEBUI_DB_SOURCE=external` refuses to start by
design, so the flag can never lie. What CAN be verified today, on
the user's own machine, against the user's own server:

  1. the URL's shape (postgresql://user:pass@host:port/db);
  2. TCP reachability (a socket connect — no driver needed);
  3. with a driver (psycopg v3 · psycopg2 · pg8000 — whichever is
     importable; none is a hard dependency of BraFin):
       · connect + authenticate (the exact URL's user/pass);
       · the server's version + the connected database + user;
       · the DDL rights the migration needs: CREATE TABLE, INSERT,
         SELECT, DROP TABLE (on a throwaway `brafin_probe_*`
         table, cleaned up after itself);
  4. a checklist of what happens next (the POSTGRES.md runbook).

The output is PT-BR, credentials are masked everywhere (the same
db_url_masked the launcher uses), and the exit code is 0 only when
every leg it could run answered green.
"""
from __future__ import annotations

import argparse
import os
import re
import socket
import sys
from datetime import datetime, timezone
from urllib.parse import urlsplit


# [1.0.0.42] THE URL DOOR IS THE REAL PARSER NOW (openai's P2 +
# z.ai's P3-7, both on the 41 probe): the hand-rolled regex rejected
# query strings (``?sslmode=require``), IPv6 hosts, and a password
# carrying ``@`` — a VALID URL answered the misleading "URL
# inválida". ``urlsplit`` parses all three; the scheme verdict keeps
# the same fail-loud PT-BR message, and an ``@`` in the password now
# reads the honest hint instead (libpq wants it percent-encoded —
# %40).
_URL_SCHEMES = ("postgresql", "postgres")

# [1.0.0.50] the TCP leg's own timeout — a module constant so the
# pins drive an unreachable host WITHOUT paying the 8s connect wait
# (the user's own `pytest -W error` run burned 16s on the two
# unreachable-host pins; the CLI keeps the same 8s the runbook
# promises)
_TCP_TIMEOUT = 8.0


def _mask(url: str) -> str:
    from data_sources._base.catalog import db_url_masked
    return db_url_masked(url)


def _parse_url(url: str) -> dict:
    try:
        s = urlsplit(url or "")
    except ValueError as e:
        raise ValueError(
            f"URL inválida ({e}) — use postgresql://usuário:senha@"
            "host:porta/banco") from None
    if (s.scheme not in _URL_SCHEMES
            and not s.scheme.startswith("postgresql+")):
        raise ValueError(
            "URL inválida — use postgresql://usuário:senha@host:porta/"
            "banco (o driver é PostgreSQL, §9b)")
    if not s.hostname:
        raise ValueError(
            "URL inválida — falta o host (postgresql://usuário:senha@"
            "host:porta/banco)")
    try:
        port = s.port or 5432
    except ValueError as e:
        raise ValueError(f"URL inválida — porta ilegal ({e})") from None
    if not s.path.lstrip("/"):
        raise ValueError(
            "URL inválida — falta o banco (postgresql://usuário:senha@"
            "host:porta/banco)")
    return {"user": s.username or "", "host": s.hostname,
            "port": port, "db": s.path.lstrip("/")}


def _scrub(e: BaseException) -> str:
    """[1.0.0.41 → 1.0.0.42] A driver message for stdout, with ANY
    credential fragment masked (deepseek P3-5 — psycopg errors
    normally omit the password, but a driver can echo host/user/db;
    the DSN itself is never printed). [1.0.0.42] z.ai P3-7/openai
    P2: URL-shaped credentials are masked too — a traceback echoing
    ``postgresql://user:pass@host/db`` never reaches stdout, and
    pg8000's raw dict reprs ride the same mask."""
    out = re.sub(r"password=\S+", "password=…", str(e))
    out = re.sub(
        r"(postgres(?:ql)?(?:\+[a-z0-9]+)?://)[^:/@\s]+(?::[^@\s/]+)?@",
        r"\1…@", out)
    return out


def _driver():
    """The first importable PostgreSQL driver (none is a hard dep)."""
    for name in ("psycopg", "psycopg2", "pg8000.native"):
        try:
            __import__(name)
            return name
        except ImportError:
            continue
    return None


def main(argv: list[str] | None = None) -> int:
    # the same CP1252 discipline the other CLIs ride (a stock Windows
    # console must never die over a glyph)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")   # type: ignore[attr-defined]
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        prog="core.pg_probe",
        description=("Testa a conexão e os direitos que a migração "
                     "BraFin → PostgreSQL precisa (docs/webui/"
                     "POSTGRES.md)."))
    parser.add_argument(
        "url", nargs="?", default="",
        help="postgresql://usuário:senha@host:porta/banco "
             "(padrão: WEBUI_DB_URL do .env/ambiente)")
    args = parser.parse_args(argv)

    url = (args.url or os.environ.get("WEBUI_DB_URL") or "").strip()
    if not url:
        print("informe a URL: python -m core.pg_probe "
              "postgresql://usuário:senha@host:porta/banco")
        return 2

    print(f"probe — {_mask(url)}")

    # 1 · the URL shape
    try:
        parts = _parse_url(url)
    except ValueError as e:
        print(f"  ✗ URL: {e}")
        return 1
    print(f"  ✓ URL: usuário {parts['user']} · host {parts['host']}:"
          f"{parts['port']} · banco {parts['db']}")

    # 2 · TCP reachability (no driver needed)
    try:
        with socket.create_connection((parts["host"], parts["port"]),
                                       timeout=_TCP_TIMEOUT):
            print(f"  ✓ TCP: {parts['host']}:{parts['port']} responde")
    except OSError as e:
        print(f"  ✗ TCP: {parts['host']}:{parts['port']} inalcançável "
              f"({e})")
        return 1

    # 3 · the driver
    driver = _driver()
    if not driver:
        print("  ⚠ driver: nenhum instalado — instale um deles para o "
              "teste completo (a migração vai pedir o mesmo):")
        print("      pip install \"psycopg[binary]\"   # psycopg v3 "
              "(recomendado)")
        print("    a TCP acima já prova que o servidor aceita conexões "
              "da sua máquina.")
        print("\npróximos passos: docs/webui/POSTGRES.md")
        return 0

    print(f"  ✓ driver: {driver}")

    # 4 · connect + the DDL/DML rights
    dsn = url
    try:
        if driver == "pg8000.native":
            import pg8000.native as pg
            # pg8000 wants its own kwargs, not a URL ([1.0.0.42] the
            # password reads through the same real parser)
            pw = urlsplit(url).password or ""
            conn = pg.Connection(
                parts["user"], host=parts["host"], port=parts["port"],
                database=parts["db"], password=pw)
            cur = conn.run
        else:
            mod = __import__(driver)
            conn = mod.connect(dsn)
            cur = conn.cursor().execute
    except Exception as e:
        # [1.0.0.41] deepseek P3-5 — the same scrub: a driver message
        # may echo credentials; they never land on stdout.
        print(f"  ✗ conexão/autenticação: {_scrub(e)}")
        return 1
    print("  ✓ conexão: autenticado")

    ok = True
    try:
        if driver == "pg8000.native":
            ver = cur("SELECT version()")[0][0]
            db = cur("SELECT current_database()")[0][0]
            who = cur("SELECT current_user")[0][0]
        else:
            # [1.0.0.41] z.ai P1-1: the psycopg2 branch chained
            # .fetchone() on cursor.execute()'s None (only psycopg v3
            # returns a chainable cursor) — the probe CRASHED with a
            # raw AttributeError right after a successful auth, for
            # exactly the users the runbook sent here. One shape for
            # both drivers now: hold the cursor, fetch from it.
            _c = conn.cursor()
            _c.execute("SELECT version(), current_database(), "
                       "current_user")
            ver, db, who = _c.fetchone()
        print(f"  ✓ servidor: {str(ver).split(',')[0]} · banco {db} "
              f"· usuário {who}")

        # the migration's own rights, on a throwaway table
        table = f"brafin_probe_{datetime.now(timezone.utc):%Y%m%d%H%M%S}"
        steps = [
            (f"CREATE TABLE {table} (k TEXT PRIMARY KEY, v REAL)",
             "CREATE TABLE (direito de criar schema)"),
            (f"INSERT INTO {table} VALUES ('probe', 1.5)",
             "INSERT (direito de gravar)"),
            ("SELECT v FROM " + table + " WHERE k = 'probe'",
             "SELECT (direito de ler)"),
            (f"DROP TABLE {table}", "DROP TABLE (direito de limpar)"),
        ]
        for sql, label in steps:
            try:
                if driver == "pg8000.native":
                    cur(sql)
                else:
                    with conn.cursor() as c:
                        c.execute(sql)
                    conn.commit()
                print(f"  ✓ {label}")
            except Exception as e:
                ok = False
                # [1.0.0.41] deepseek P3-5: a driver's message may
                # echo credentials — the text is scrubbed of any
                # password= fragment before it lands on stdout.
                print(f"  ✗ {label}: {_scrub(e)}")
                # best-effort cleanup of the half-made table
                try:
                    if driver == "pg8000.native":
                        cur(f"DROP TABLE IF EXISTS {table}")
                    else:
                        with conn.cursor() as c:
                            c.execute(f"DROP TABLE IF EXISTS {table}")
                        conn.commit()
                except Exception:
                    pass
                break
    except Exception as e:
        # [1.0.0.41] the whole driver block answers as probe LINES —
        # nothing in step 4 ever escapes as a raw traceback.
        ok = False
        print(f"  ✗ servidor: {_scrub(e)}")
    finally:
        try:
            conn.close()
        except Exception:
            pass

    print()
    if ok:
        print("tudo verde — o servidor está pronto para a migração "
              "(a leitura externa chega com a fase de migração: "
              "WEBUI_DB_SOURCE=external ainda recusa iniciar por "
              "design, SPINOFF.md §9b).")
        print("próximos passos: docs/webui/POSTGRES.md")
        return 0
    print("veja o ✗ acima — a migração precisa dele verde "
          "(docs/webui/POSTGRES.md).")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
