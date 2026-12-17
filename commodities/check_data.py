"""Confere commodities/data.json antes de publicar. Sai com erro se algo quebrar o app.

Uso: python3 commodities/check_data.py
"""
import json, os, re, sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")
GROUPS = {"Energia", "Grãos", "Softs", "Óleos", "Lácteos"}
ROOT = ["updatedAt", "date", "weekday", "period", "newsDate", "prevNewsDates", "asOf", "chgShort",
        "chgFrom", "panorama", "assets", "elNinoLead", "elNinoGauge", "elNino", "sources", "footnote"]
ASSET = ["name", "ticker", "group", "price", "priceKg", "chg", "chgDir", "sub", "safraMundo", "safraBrasil",
         "orig", "bullets", "prevNews", "why", "trends", "changed", "monthlyStart", "monthly", "monthlyKgBRL"]
GAUGE = ["now", "nowLabel", "nowNote", "forecast", "forecastLabel", "forecastNote", "record", "recordLabel",
         "elNinoFrom", "strongFrom", "max"]


def num(s):
    m = re.search(r"R\$\s*([\d.]+,\d+)", s or "")
    return float(m.group(1).replace(".", "").replace(",", ".")) if m else None


def main():
    err = []
    d = json.load(open(P, encoding="utf-8"))
    for k in ROOT:
        if k not in d:
            err.append("raiz sem " + k)
    if not re.match(r"\d{2}/\d{2}/\d{4} às \d{2}:\d{2}", d.get("updatedAt", "")):
        err.append("updatedAt fora do formato DD/MM/AAAA às HH:MM")
    for k in GAUGE:
        if k not in d.get("elNinoGauge", {}):
            err.append("elNinoGauge sem " + k)
    if len(d.get("assets", [])) != 14:
        err.append("esperava 14 ativos, há %d" % len(d.get("assets", [])))
    for a in d.get("assets", []):
        n = a.get("name", "?")
        for k in ASSET:
            if k not in a:
                err.append("%s: sem %s" % (n, k))
        if a.get("group") not in GROUPS:
            err.append("%s: grupo inválido" % n)
        if a.get("chgDir") not in ("up", "down", "flat"):
            err.append("%s: chgDir inválido" % n)
        if not isinstance(a.get("why"), str):
            err.append("%s: why tem de ser texto único" % n)
        t = a.get("trends", [])
        if len(t) != 4 or any(x not in ("A", "N", "Q") for x in t):
            err.append("%s: trends tem de ter 4 de A/N/Q" % n)
        if not (1 <= len(a.get("bullets", [])) <= 4):
            err.append("%s: bullets fora de 1 a 4" % n)
        if len(a.get("prevNews", [])) > 2:
            err.append("%s: prevNews com mais de 2 listas" % n)
        m, k = a.get("monthly", []), a.get("monthlyKgBRL", [])
        if len(m) != len(k) or len(k) < 12:
            err.append("%s: monthly e monthlyKgBRL com tamanhos diferentes" % n)
        pk = num(a.get("priceKg"))
        if pk is None:
            err.append("%s: priceKg sem valor em R$" % n)
        elif k and abs(k[-1] - pk) > 0.011:
            err.append("%s: último ponto de monthlyKgBRL (%s) ≠ priceKg (%s)" % (n, k[-1], pk))
    if len(d.get("prevNewsDates", [])) > 2:
        err.append("prevNewsDates com mais de 2 datas")
    if err:
        print("ERROS:", *err, sep="\n  ")
        sys.exit(1)
    print("data.json ok: %d ativos" % len(d["assets"]))


if __name__ == "__main__":
    main()
