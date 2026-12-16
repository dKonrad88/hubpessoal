"""Gera commodities/daily.json: fechamento diário em R$/kg dos últimos 12 meses.

Roda no GitHub Actions (workflow commodities-daily). Fonte: Yahoo Finance,
contrato contínuo (1º vencimento) e câmbio BRL=X. Só cobre os ativos que o
Yahoo tem; os outros continuam só com a série mensal do data.json.
A página junta este arquivo ao data.json pelo campo `ticker`.
"""
import json, os, sys, time, urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "daily.json")

# ticker do data.json -> (símbolo Yahoo, divisor para US$, kg por unidade)
ASSETS = {
    "CL1!": ("CL=F", 1, 136.0),        # US$/bbl; ~136 kg por barril (mesma conversão do bot)
    "NG1!": ("NG=F", 1, 19.2),         # US$/MMBtu; ~19,2 kg de GNL por MMBtu
    "ZC1!": ("ZC=F", 100, 25.401),     # US¢/bu; 1 bu de milho = 25,401 kg
    "ZS1!": ("ZS=F", 100, 27.2155),    # US¢/bu
    "ZW1!": ("ZW=F", 100, 27.2155),    # US¢/bu
    "KE1!": ("KE=F", 100, 27.2155),    # US¢/bu
    "SB1!": ("SB=F", 100, 0.45359237), # US¢/lb
    "CC1!": ("CC=F", 1, 1000.0),       # US$/t
}


def fetch(symbol):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=1y&interval=1d" % symbol
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (commodities-daily)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                j = json.load(r)
            res = j["chart"]["result"][0]
            ts = res["timestamp"]
            closes = res["indicators"]["quote"][0]["close"]
            out = {}
            for t, c in zip(ts, closes):
                if c is None:
                    continue
                day = datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")
                out[day] = float(c)
            if not out:
                raise ValueError("sem pontos")
            return out
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("%s: %s" % (symbol, last))


def main():
    old = {}
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding="utf-8")).get("series", {})
        except Exception:  # noqa: BLE001
            old = {}
    fx = fetch("BRL=X")
    fx_days = sorted(fx)
    series, problems = {}, []
    for ticker, (sym, div, kg) in ASSETS.items():
        try:
            px = fetch(sym)
        except Exception as e:  # noqa: BLE001
            problems.append(str(e))
            if ticker in old:
                series[ticker] = old[ticker]
            continue
        pts, i = [], 0
        for day in sorted(px):
            while i + 1 < len(fx_days) and fx_days[i + 1] <= day:
                i += 1
            if fx_days[i] > day:
                continue
            v = px[day] / div * fx[fx_days[i]] / kg
            pts.append([day, round(v, 4)])
        if len(pts) >= 20:
            series[ticker] = pts
        else:
            problems.append("%s: poucos pontos (%d)" % (sym, len(pts)))
            if ticker in old:
                series[ticker] = old[ticker]
    if not series:
        print("Nada baixado:", problems, file=sys.stderr)
        sys.exit(1)
    data = {
        "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "Yahoo Finance, contrato contínuo (1º vencimento), convertido com BRL=X do mesmo dia",
        "series": series,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    for t, s in series.items():
        print(t, len(s), s[-1])
    if problems:
        print("Avisos:", problems)


if __name__ == "__main__":
    main()
