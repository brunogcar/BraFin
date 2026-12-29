"""data_sources/cvm/vlmo/sync_engine.py -- Download + parse VLMO ZIPs from CVM.

Downloads annual ZIP files, extracts CSVs, parses into SQLite.
Pattern follows DFP/ITR/FRE sync engines.

Supports:
  sync(year=2025)           -- sync single year
  sync(full_history=True)   -- sync all years from 2010 to current
"""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import datetime
from typing import Any

from data_sources.cvm._db import connect_vlmo, vlmo_db_path, cnpj_digits
from data_sources.cvm._incremental import (
    zip_unchanged, stamp_zip_hash, refresh_synced_at,
    stamp_rows_json, year_rows_json, rows_json_matches,
)
from data_sources.cvm.vlmo.catalog import ensure_schema


VLMO_BASE_URL = "http://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/VLMO/DADOS"

# CVM started VLMO filings in 2017 (first full year of data)
VLMO_FIRST_YEAR = 2017


def _download_zip(url: str) -> bytes:
    """Download a ZIP file from CVM. Returns bytes.

    [1.0.0.49] rides the ONE shared CVM downloader (cvm/_download.py)
    — browser headers + the 403/429 retry ladder (the boot pass's
    anti-burst ask; a bare-UA 403 recovers inside the same sync)."""
    from data_sources.cvm._download import download_zip
    return download_zip(url, timeout=120, log_prefix="vlmo")


def sync(
    year: int = 0,
    force: bool = False,
    full_history: bool = False,
) -> dict:
    """Download + parse VLMO data from CVM into vlmo.db.

    Args:
        year: Year to sync (e.g., 2025). 0 = current year.
        force: Re-download even if already synced today.
        full_history: Sync all years from VLMO_FIRST_YEAR to current.

    Returns:
        {status, years_synced, years_skipped, total_rows, ...}
    """
    current_year = datetime.now().year

    if full_history:
        return _sync_full_history(force=force)

    if year == 0:
        year = current_year

    return _sync_single_year(year, force=force)


def _sync_full_history(force: bool = False) -> dict:
    """Sync all years from VLMO_FIRST_YEAR to current."""
    current_year = datetime.now().year
    years_synced = []
    years_skipped = []
    total_rows = 0
    errors = []

    for yr in range(VLMO_FIRST_YEAR, current_year + 1):
        result = _sync_single_year(yr, force=force)
        if result.get("status") == "ok":
            years_synced.append(yr)
            total_rows += result.get("movement_rows", 0)
        elif result.get("status") == "skipped":
            years_skipped.append(yr)
        else:
            errors.append(f"{yr}: {result.get('error', '')}")

    return {
        "status": "ok",
        "years_synced": years_synced,
        "years_skipped": years_skipped,
        "total_movement_rows": total_rows,
        "errors": errors,
    }


def _sync_single_year(year: int, force: bool = False) -> dict:
    """Download + parse a single year of VLMO data."""
    # [1.0.0.46] THE RAPINA-STYLE CONTENT DOOR — the old same-day
    # gate only fired with force=False, and the registry passed
    # force=True (a plain "Sincronizar" re-parsed the whole year);
    # the door now compares the downloaded ZIP's sha256 against the
    # LAST SUCCESSFUL parse — an unchanged file skips the parse, a
    # changed one parses whole. force=True keeps the re-parse.
    zip_data = None
    if not force:
        # [1.0.0.47] THE DOOR'S OWN THREE FIXES (openai's P2-2 + z.ai's
        # F3 + deepseek's P2-1/P2-2, all repro'd on the 46 round):
        #   (a) the read connection stays OPEN through the hash
        #       comparison — the 46 shape closed it first, so
        #       zip_unchanged swallowed a closed-handle error and
        #       answered False (the door that never fires);
        #   (b) the ROW-COUNT GUARD rides the hash — the hash proves
        #       the ZIP was parsed, never that the rows it wrote are
        #       still there; a hand-deleted or partially restored
        #       year re-parses instead of skipping over missing data;
        #   (c) a verified-unchanged check IS a successful sync —
        #       synced_at moves with it (the frozen stamp called a
        #       verified year "desatualizado" and the boot re-fired
        #       it every day).
        conn = None
        try:
            conn = connect_vlmo(read_only=True)
            # [1.0.0.48] deepseek's P2-1 — the NEWEST VERDICT
            # row, read by the STAMP (never rowid: the external
            # layer translates rowid to ctid, and ctid moves on
            # every UPDATE — exactly what this door's own
            # refresh does), hash-carrying rows only
            row = conn.execute(
                "SELECT synced_at, rows_synced FROM sync_state "
                "WHERE year=? AND zip_hash IS NOT NULL "
                "AND zip_hash != '' "
                "ORDER BY synced_at DESC, zip_hash DESC LIMIT 1",
                (year,),
            ).fetchone()
            if row and row["synced_at"]:
                url = f"{VLMO_BASE_URL}/vlmo_cia_aberta_{year}.zip"
                zip_data = _download_zip(url)
                if (zip_data and zip_unchanged(conn, None, year, zip_data)
                        and _vlmo_year_rows_match(conn, year,
                                                   row["rows_synced"])):
                    checked_at = datetime.now().isoformat()
                    try:
                        wconn = connect_vlmo(read_only=False)
                        try:
                            refresh_synced_at(wconn, None, year,
                                              checked_at)
                            wconn.commit()
                        finally:
                            wconn.close()
                    except Exception:
                        pass    # best-effort — the skip verdict stands
                    return {"status": "skipped",
                            "reason": "o arquivo do CVM não mudou desde o último sync",
                            "year": year, "synced_at": checked_at}
        except FileNotFoundError:
            pass
        except Exception as e:
            # a failed content check must never block the sync —
            # fall through to the full download below
            print(f"[vlmo] content-check failed ({e}) — syncing anyway")
            zip_data = None
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

# Download ZIP (skipped when the content door already fetched it)
    url = f"{VLMO_BASE_URL}/vlmo_cia_aberta_{year}.zip"
    if zip_data is None:
        print(f"[vlmo] Downloading {url}...")
        try:
            zip_data = _download_zip(url)
        except Exception as e:
            return {"status": "error", "error": f"Download failed: {e}", "url": url}

    if not zip_data:
        return {"status": "error", "error": "Empty download", "url": url}

    # Parse ZIP
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_data))
    except zipfile.BadZipFile as e:
        return {"status": "error", "error": f"Bad ZIP: {e}", "url": url}

    # Find CSV files — CVM names them with year suffix:
    #   vlmo_cia_aberta_YYYY.csv      (documents)
    #   vlmo_cia_aberta_con_YYYY.csv  (movements)
    # Match by prefix, not exact name.
    doc_file = None
    mov_file = None
    for name in zf.namelist():
        lower = name.lower()
        if lower.endswith(".csv"):
            if "vlmo_cia_aberta_con" in lower:
                mov_file = name
            elif "vlmo_cia_aberta" in lower:
                doc_file = name

    if not mov_file:
        return {"status": "error",
                "error": f"movements CSV not found in ZIP. Files: {zf.namelist()}"}

    # Parse + insert
    conn = connect_vlmo(read_only=False)
    try:
        ensure_schema(conn)

        # Delete existing data for this year before re-inserting
        # We filter by Data_Referencia year (VLMO has a Data_Referencia column)
        year_prefix = str(year)
        conn.execute(
            "DELETE FROM vlmo_movements WHERE substr(Data_Referencia, 1, 4) = ?",
            (year_prefix,),
        )
        conn.execute(
            "DELETE FROM vlmo_documents WHERE substr(Data_Referencia, 1, 4) = ?",
            (year_prefix,),
        )

        doc_rows = 0
        mov_rows = 0

        # Parse documents CSV (if present)
        if doc_file:
            doc_rows = _parse_and_insert_csv(
                conn, zf, doc_file, "vlmo_documents",
                ["Categoria", "CNPJ_Companhia", "Codigo_CVM", "Data_Entrega",
                 "Data_Referencia", "Link_Download", "Nome_Companhia",
                 "Protocolo_Entrega", "Tipo", "Tipo_Apresentacao", "Versao",
                 "Motivo_Reapresentacao"]
            )

        # Parse movements CSV (the valuable one)
        mov_rows = _parse_and_insert_csv(
            conn, zf, mov_file, "vlmo_movements",
            ["CNPJ_Companhia", "Data_Referencia", "Nome_Companhia",
             "Preco_Unitario", "Tipo_Ativo", "Versao",
             "Descricao_Movimentacao", "Intermediario", "Tipo_Cargo",
             "Empresa", "Data_Movimentacao", "Tipo_Movimentacao",
             "Quantidade", "Caracteristica_Valor_Mobiliario",
             "Volume", "Tipo_Empresa", "Tipo_Operacao"]
        )

        # Record sync state
        # [1.0.0.47] openai's P1 — A VALID-BUT-EMPTY REQUIRED CSV MUST
        # NEVER ERASE THE YEAR: the 46 shape deleted the year's rows
        # BEFORE parsing, a header-only valor_mobiliario (movimentações) CSV parsed to
        # zero rows, the engine stamped the ZIP and committed — the
        # year was gone and the door would skip over its own damage
        # forever. The whole replacement rides ONE transaction and
        # this is the gate: the required CSV either carries rows or
        # the sync refuses (the rollback preserves the old year, the
        # old hash and the old stamp — the error names it).
        if mov_rows == 0:
            raise ValueError(
                "o CSV valor_mobiliario (movimentações) do CVM veio sem nenhuma linha "
                f"({year}) — o ano foi PRESERVADO (o ZIP pode estar "
                "incompleto no servidor; tente de novo ou use force)")
        # [1.0.0.46] the content stamp rides the same write —
        # [1.0.0.47] AFTER the state row (openai's P2-2: the 46 order
        # stamped BEFORE the INSERT, so a FIRST sync had no row to
        # update and every pass re-parsed; the stamp follows the
        # INSERT it belongs to) and rows_synced carries the WHOLE
        # year (movimentos + documentos) — the row-count guard compares against
        # every table the parse wrote
        conn.execute(
            "INSERT INTO sync_state (synced_at, year, rows_synced) VALUES (?, ?, ?)",
            (datetime.now().isoformat(), year, doc_rows + mov_rows),
        )
        stamp_zip_hash(conn, None, year, zip_data)
        # [1.0.0.48] openai's P2-2 + z.ai's F9 — the PER-TABLE
        # stamp, read with the guard's own filtered predicate
        # (stamp and guard read ONE definition, per table)
        stamp_rows_json(conn, None, year, _year_counts(conn, year))
        conn.commit()

        return {
            "status": "ok",
            "year": year,
            "document_rows": doc_rows,
            "movement_rows": mov_rows,
            "total_rows": doc_rows + mov_rows,
            "synced_at": datetime.now().isoformat(),
        }
    except Exception as e:
        conn.rollback()
        return {"status": "error", "error": str(e)}
    finally:
        conn.close()


def _year_counts(conn, year: int) -> dict[str, int]:
    """[1.0.0.48] The year's per-table counts, the GUARD'S OWN
    predicate — the stamp and the guard read ONE definition."""
    out: dict[str, int] = {}
    for t in ("vlmo_movements", "vlmo_documents"):
        out[t] = int(conn.execute(
            f"SELECT COUNT(*) FROM {t} "
            "WHERE substr(Data_Referencia, 1, 4) = ?",
            (str(year),)).fetchone()[0])
    return out


def _vlmo_year_rows_match(conn, year: int, stamped) -> bool:
    """[1.0.0.47] THE ROW-COUNT GUARD — the hash proves the ZIP
    was parsed, never that the rows survived; a hand-deleted or
    partially restored year re-parses (open to the parse — the
    self-healing direction). [1.0.0.48] openai's P2-2 — PER-TABLE
    FIRST: the JSON stamp fails the guard when one table is
    damaged and another compensates; the legacy total stays the
    pre-48 fallback."""
    try:
        counts = _year_counts(conn, year)
        stamped_json = year_rows_json(conn, None, year)
        if stamped_json is not None:
            return rows_json_matches(counts, stamped_json)
        return int(stamped or 0) == sum(counts.values())
    except Exception:
        return False



def _parse_and_insert_csv(
    conn, zf, csv_name: str, table: str, columns: list[str]
) -> int:
    """Parse a CSV from the ZIP and insert into the given table.

    Returns: number of rows inserted.
    """
    data = zf.read(csv_name)
    text = data.decode("latin-1")  # CVM uses latin-1 encoding

    reader = csv.DictReader(io.StringIO(text), delimiter=";")

    # Build INSERT statement
    placeholders = ",".join(["?"] * len(columns))
    col_names = ",".join(columns)
    insert_sql = f"INSERT INTO {table} ({col_names}) VALUES ({placeholders})"

    batch = []
    batch_size = 5000
    rows_inserted = 0

    for row in reader:
        values = []
        for col in columns:
            val = row.get(col, "")
            if val == "" or val is None:
                values.append(None)
            else:
                if col in ("Preco_Unitario", "Quantidade", "Volume"):
                    try:
                        val = val.replace(",", ".")
                        values.append(float(val))
                    except (ValueError, AttributeError):
                        values.append(None)
                elif col in ("Versao",):
                    try:
                        values.append(int(val))
                    except (ValueError, TypeError):
                        values.append(None)
                elif col == "CNPJ_Companhia":
                    # [v1.1] Normalize CNPJ to 14 plain digits
                    values.append(cnpj_digits(val) or None)
                else:
                    values.append(val)
        batch.append(values)

        if len(batch) >= batch_size:
            conn.executemany(insert_sql, batch)
            rows_inserted += len(batch)
            batch = []

    if batch:
        conn.executemany(insert_sql, batch)
        rows_inserted += len(batch)

    print(f"[vlmo] {table}: {rows_inserted} rows inserted")
    return rows_inserted
