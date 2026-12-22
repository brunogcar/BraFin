"""tests/webui/test_insiders.py — the insider surfaces' COMPACT
suite ([1.0.0.1] the reduction: the 65-test governança battery is
retired; what lives here is the volume-color vocabulary — the side
colors, the NEGATIVE inversion, the zero plain — the monthly chart's
gross bars + negative sold + cumulative line, and the monthly table's
{text, cls} cells).

Run:  python -m pytest tests/webui/test_insiders.py -q"""

from __future__ import annotations

from tests.webui.conftest import TEST, _bridge
from data_sources.cvm.vlmo.catalog import SCHEMA_SQL as VLMO_SCHEMA


def _recent_vlmo_root(tmp_path, monkeypatch, months_back):
    """A VLMO db whose rows sit INSIDE the last 24 calendar months
    (dynamic dates — the window test would rot with hardcoded ones):
    two months with two-sided activity — month1 buys R$ 10.000 + sells
    R$ 9.500 (the NETTING case the chart used to hide), month2 a clean
    buy."""
    import sqlite3
    from datetime import date
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)
    cvm = tmp_path / "cvm"
    cvm.mkdir(parents=True, exist_ok=True)
    _bridge(tmp_path, [("TEST4", TEST)])
    v = sqlite3.connect(str(cvm / "vlmo.db"))
    v.executescript(VLMO_SCHEMA)
    m0 = (date.today().replace(day=1))
    from datetime import timedelta
    m1 = (m0 - timedelta(days=1)).replace(day=10)   # the previous month
    m2 = (m0 - timedelta(days=40)).replace(day=5)   # two months back
    rows = [
        # month1: bought 10.000 AND sold 9.500 — net reads a quiet
        # 500; the gross bars must tell the real activity
        (m1.isoformat(), "Diretor ou Vinculado", "Compra à vista",
         "AÇÕES", 1000, 10.0, 10000.0),
        (m1.isoformat(), "Diretor ou Vinculado", "Venda à vista",
         "AÇÕES", 500, 19.0, 9500.0),
        (m2.isoformat(), "Diretor ou Vinculado", "Compra à vista",
         "AÇÕES", 200, 10.5, 2100.0),
    ]
    for dt, cargo, tipo, ativo, qty, price, vol in rows:
        v.execute("""INSERT INTO vlmo_movements (CNPJ_Companhia,
                     Data_Movimentacao, Tipo_Cargo, Tipo_Movimentacao,
                     Tipo_Ativo, Quantidade, Preco_Unitario, Volume)
                     VALUES (?,?,?,?,?,?,?,?)""",
                  (TEST, dt, cargo, tipo, ativo, qty, price, vol))
    v.commit()
    v.close()
    return tmp_path


def test_monthly_chart_gross_bars_plus_net_line(tmp_path, monkeypatch):
    """[v2.1.11] openai 1.2 + mistral 8 + deepseek 2 (all three right):
    the chart used to plot ONLY net_volume — a R$ 10.000-bought /
    R$ 9.500-sold month read as a quiet R$ 500. The honest chart is
    Vol Comprado (teal bars) + Vol Vendido (red bars) + the NET line.
    [v2.2.2.4-fix1] the user's read: the SOLD bars ride NEGATIVE (the
    bar goes DOWN) and the line is the CUMULATIVE running net — the
    title/legend renamed to "acumulado"."""
    _recent_vlmo_root(tmp_path, monkeypatch, 2)
    from webui.services.empresa.insiders import InsiderService
    out = InsiderService().monthly("TEST4")
    assert out["status"] == "ok"
    charts = [s for s in out["sections"] if s.get("type") == "chart"]
    mc = [c for c in charts
          if "comprado" in c.get("title", "").lower()
          and "acumulado" in c.get("title", "").lower()][0]
    ds = {d["label"]: d for d in mc["chart_data"]["data"]["datasets"]}
    # the three series: gross bought + gross sold (bars) + the
    # CUMULATIVE running-net LINE (renamed from Líquido)
    assert set(ds) == {"Vol Comprado (R$)", "Vol Vendido (R$)",
                       "Acumulado (R$)"}
    assert ds["Vol Comprado (R$)"]["type"] == "bar"
    assert ds["Vol Vendido (R$)"]["type"] == "bar"
    assert ds["Acumulado (R$)"]["type"] == "line"
    # the netting month: bought 10.000 / sold 9.500 / net 500 — ALL
    # three numbers visible (the old chart showed only the 500)
    bought = ds["Vol Comprado (R$)"]["data"]
    sold = ds["Vol Vendido (R$)"]["data"]
    cum = ds["Acumulado (R$)"]["data"]
    assert 10000.0 in bought
    # [v2.2.2.4-fix1] the sold bars ride NEGATIVE (the user's ask:
    # "make vol vendido as negative so the bar will go down instead")
    assert -9500.0 in sold
    # the line = the values ADDING UP: the older month (2100) reads
    # its own net, the recent two-sided month reads 2100 + 500 = 2600
    # — never a lone per-month net
    i = bought.index(10000.0)
    assert sold[i] == -9500.0
    assert cum == [2100.0, 2600.0]
    assert cum[i] == 2600.0
    # the description tells the gross + cumulative story
    assert "COMPRADO" in mc["description"]
    assert "ACUMULADO" in mc["description"]
    assert "NEGATIVAS" in mc["description"]


def test_the_volume_cells_wear_the_side_color(tmp_path, monkeypatch):
    """The user's asks: "volume colum, if its compra make font green if
    venda make font red" (Movimentações) + "same color for fonts to vol
    comprado, vol vendido and net volume" (the Mensal table) — the
    {text, cls} cells carry val-pos/val-neg, the generic renderer's own
    class contract."""
    from webui.services.empresa.insiders import InsiderService
    svc = InsiderService()
    movs = [
        {"Data_Movimentacao": "2026-12-01", "Tipo_Cargo": "Diretor",
         "Tipo_Movimentacao": "Compra à vista", "Tipo_Ativo": "AÇÕES",
         "Quantidade": 100, "Preco_Unitario": 10.0, "Volume": 1000.0},
        {"Data_Movimentacao": "2026-12-02", "Tipo_Cargo": "Diretor",
         "Tipo_Movimentacao": "Venda à vista", "Tipo_Ativo": "AÇÕES",
         "Quantidade": 50, "Preco_Unitario": 20.0, "Volume": 1000.0},
        {"Data_Movimentacao": "2026-12-03", "Tipo_Cargo": "Diretor",
         "Tipo_Movimentacao": "Posse", "Tipo_Ativo": "AÇÕES",
         "Quantidade": None, "Preco_Unitario": None, "Volume": None},
    ]
    rows = svc._tx_rows(movs)
    # the compra row's Volume cell: green; the venda row: red; the
    # posse row (no volume): the plain string, no cls
    assert rows[0][6] == {"text": "R$ 1.000,00", "cls": "val-pos"}
    assert rows[1][6] == {"text": "R$ 1.000,00", "cls": "val-neg"}
    assert rows[2][6] == "—"

    # the Mensal table's three volume columns: comprado green ·
    # vendido red · net by its sign (the _signed_vol_cell contract)
    from webui.services.empresa.insiders import _signed_vol_cell
    assert _signed_vol_cell(10.0) == {"text": "R$ 10,00",
                                       "cls": "val-pos"}
    assert _signed_vol_cell(-4.5) == {"text": "R$ -4,50",
                                      "cls": "val-neg"}
    assert _signed_vol_cell(0.0) == "R$ 0,00"
    assert _signed_vol_cell(None) == "—"


def test_the_monthly_table_volume_columns_carry_the_cls_cells(
        tmp_path, monkeypatch):
    """The Mensal table's rows ship the {text, cls} cells for Vol
    Comprado / Vol Vendido / Net Volume (the renderer wraps them in
    their own spans — the fonts the user asked to color)."""
    _recent_vlmo_root(tmp_path, monkeypatch, 2)
    from webui.services.empresa.insiders import InsiderService
    out = InsiderService().monthly("TEST4")
    tbl = [s for s in out["sections"] if s.get("type") == "table"][0]
    assert tbl["columns"] == ["Mês", "Transações", "Qtd Comprada",
                              "Qtd Vendida", "Vol Comprado",
                              "Vol Vendido", "Net Volume"]
    # the netting month (bought 10.000 / sold 9.500 / net 500)
    row = next(r for r in tbl["rows"]
               if r[4]["text"] == "R$ 10.000,00")
    assert row[4] == {"text": "R$ 10.000,00", "cls": "val-pos"}
    assert row[5] == {"text": "R$ 9.500,00", "cls": "val-neg"}
    assert row[6] == {"text": "R$ 500,00", "cls": "val-pos"}


def test_the_zero_volume_cells_wear_no_color():
    """[v2.2.2.5] the user's zero rule ("vol comprado and vol vendido
    when the value is 0 dont color font"): a R$ 0,00 volume reads the
    PLAIN string on every insider surface — the side color rides the
    VALUE, not the column (_side_vol_cell).
    [v2.2.2.6] the NEGATIVE twin (the user's mensal ask: "vol comprado
    is value is negative, font red / vol vendido if value is negative
    font green — its the oposite of the regular rule for this case
    makes sense, keep current rules as well"): a negative volume
    INVERTS the side colors — comprado negativo → RED, vendido
    negativo → GREEN — while the positive rules and the plain zero
    stay untouched."""
    from webui.services.empresa.insiders import _side_vol_cell
    assert _side_vol_cell(0.0, "compra") == "R$ 0,00"
    assert _side_vol_cell(0.0, "venda") == "R$ 0,00"
    assert _side_vol_cell(10.0, "compra") == {
        "text": "R$ 10,00", "cls": "val-pos"}
    assert _side_vol_cell(10.0, "venda") == {
        "text": "R$ 10,00", "cls": "val-neg"}
    # [v2.2.2.6] the inverted negative colors
    assert _side_vol_cell(-10.0, "compra") == {
        "text": "R$ -10,00", "cls": "val-neg"}
    assert _side_vol_cell(-10.0, "venda") == {
        "text": "R$ -10,00", "cls": "val-pos"}
    assert _side_vol_cell(None, "compra") == "—"
    # the Movimentações rows: a ZERO-volume compra reads plain
    from webui.services.empresa.insiders import InsiderService
    svc = InsiderService()
    movs = [
        {"Data_Movimentacao": "2026-12-01", "Tipo_Cargo": "Diretor",
         "Tipo_Movimentacao": "Compra à vista", "Tipo_Ativo": "AÇÕES",
         "Quantidade": 100, "Preco_Unitario": 0.0, "Volume": 0.0},
    ]
    rows = svc._tx_rows(movs)
    assert rows[0][6] == "R$ 0,00"        # no cls on the zero


def test_the_movimentacao_tooltip_vocabulary_matches_the_skills_twin():
    """[1.0.0.27] THE DRIFT PIN (the skills round's audit): the webui
    copy and skills/cvm/insider/report.py used to "mirror" each other
    only by comment — the webui copy grew "posse"/"desligamento" and
    the skills copy lagged two rounds behind. The two vocabularies
    answer the SAME key set now, and this pin holds it (a key added to
    one home without the other fails HERE)."""
    import webui.services.empresa.insiders as webui_mod
    import skills.cvm.insider.report as skills_mod
    assert set(webui_mod._MOVIMENTACAO_TOOLTIPS) == \
        set(skills_mod._MOVIMENTACAO_TOOLTIPS)
    assert webui_mod._MOVIMENTACAO_TOOLTIPS == \
        skills_mod._MOVIMENTACAO_TOOLTIPS
