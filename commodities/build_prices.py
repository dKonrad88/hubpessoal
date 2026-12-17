"""Atualiza os PREÇOS do boletim de commodities, sem IA.

Roda no GitHub Actions (workflow commodities-daily), 2 vezes por dia útil:
de manhã, antes da edição do Claude, e à noite, depois do fechamento nos EUA.

Fonte: Yahoo Finance (contrato contínuo, 1º vencimento) e câmbio BRL=X.
Só cobre os 8 ativos que o Yahoo tem. Os outros 6 (Etanol B3, Amendoim,
Palma, Palmiste, Leite NZ, Manteiga) ficam com o último preço conhecido;
o campo `priceDate` de cada ativo diz de quando é o preço.

Grava:
- commodities/daily.json: fechamento diário em R$/kg dos últimos 12 meses
  (a página junta como `dailyKgBRL` pelo `ticker`);
- commodities/data.json, só nestes campos dos 8 ativos: price, priceKg,
  chg, chgDir, orig, priceDate, tech e o último ponto (ou o mês novo) de
  monthly e monthlyKgBRL; e, na raiz, pricesAt.
Notícias, tendências, El Niño e safra ficam com a edição do Claude.
"""
import json, os, sys, time, urllib.request
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
DAILY = os.path.join(HERE, "daily.json")
DATA = os.path.join(HERE, "data.json")
BRT = timezone(timedelta(hours=-3))

# ticker -> (símbolo Yahoo, divisor p/ US$, kg por unidade, unidade, casas no price, energia?, unidade crua)
ASSETS = {
    "CL1!": ("CL=F", 1, 136.0, "bbl", 2, True, "US$/bbl"),
    "NG1!": ("NG=F", 1, 19.3, "MMBtu", 3, True, "US$/MMBtu"),
    "ZC1!": ("ZC=F", 100, 25.4012, "bu", 4, False, "US¢/bu"),
    "ZS1!": ("ZS=F", 100, 27.2155, "bu", 4, False, "US¢/bu"),
    "ZW1!": ("ZW=F", 100, 27.2155, "bu", 4, False, "US¢/bu"),
    "KE1!": ("KE=F", 100, 27.2155, "bu", 4, False, "US¢/bu"),
    "SB1!": ("SB=F", 100, 0.453592, "lb", 4, False, "US¢/lb"),
    "CC1!": ("CC=F", 1, 1000.0, "t", 0, False, "US$/t"),
}


def fetch(symbol, rng="1y"):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=1d" % (symbol, rng)
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (commodities-daily)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                j = json.load(r)
            res = j["chart"]["result"][0]
            out = {}
            for t, c in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]):
                if c is None:
                    continue
                out[datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")] = float(c)
            # o preço do momento (pregão em curso) entra como ponto do dia
            meta = res.get("meta", {})
            rp, rt = meta.get("regularMarketPrice"), meta.get("regularMarketTime")
            if rp and rt:
                out[datetime.fromtimestamp(rt, timezone.utc).strftime("%Y-%m-%d")] = float(rp)
            if not out:
                raise ValueError("sem pontos")
            return out
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("%s: %s" % (symbol, last))


def br(x, d):
    s = f"{x:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def fx_on(fx, days, day):
    """câmbio do dia ou do último dia anterior com cotação"""
    best = None
    for d in days:
        if d <= day:
            best = d
        else:
            break
    return fx[best if best else days[0]]


def ddmm(day):
    return day[8:10] + "/" + day[5:7]


def month_add(ym, n):
    y, m = int(ym[:4]), int(ym[5:7]) + n
    while m > 12:
        y, m = y + 1, m - 12
    while m < 1:
        y, m = y - 1, m + 12
    return "%04d-%02d" % (y, m)


def months_between(a, b):
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])


def main():
    fx = fetch("BRL=X")
    fx_days = sorted(fx)
    data = json.load(open(DATA, encoding="utf-8"))
    by_ticker = {a.get("ticker"): a for a in data["assets"]}
    old_daily = {}
    if os.path.exists(DAILY):
        try:
            old_daily = json.load(open(DAILY, encoding="utf-8")).get("series", {})
        except Exception:  # noqa: BLE001
            old_daily = {}

    series, problems, prev_days = {}, [], []
    for ticker, (sym, div, kg, unit, dec, energy, raw_unit) in ASSETS.items():
        try:
            px = fetch(sym)
        except Exception as e:  # noqa: BLE001
            problems.append(str(e))
            if ticker in old_daily:
                series[ticker] = old_daily[ticker]
            continue
        days = sorted(px)
        # série diária em R$/kg
        pts = [[d, round(px[d] / div * fx_on(fx, fx_days, d) / kg, 4)] for d in days if d >= fx_days[0]]
        if len(pts) >= 20:
            series[ticker] = pts

        a = by_ticker.get(ticker)
        if not a or len(days) < 2:
            continue
        last_d, prev_d = days[-1], days[-2]
        last_raw, prev_raw = px[last_d], px[prev_d]
        usd = last_raw / div
        brl = fx_on(fx, fx_days, last_d)
        kgp = usd / kg * brl
        chg = (last_raw / prev_raw - 1) * 100
        r = round(chg, 1)
        if abs(r) < 0.05:
            a["chg"], a["chgDir"] = "► 0,0%", "flat"
        elif r > 0:
            a["chg"], a["chgDir"] = "▲ +" + br(r, 1) + "%", "up"
        else:
            a["chg"], a["chgDir"] = "▼ −" + br(-r, 1) + "%", "down"
        a["price"] = "US$ " + br(usd, dec) + "/" + unit
        a["priceKg"] = ("≈ " if energy else "") + "R$ " + br(kgp, 3 if kgp < 0.1 else 2) + "/kg"
        a["orig"] = "Original: %s %s em %s · variação contra %s · dólar R$ %s (Yahoo Finance)" % (
            br(last_raw, 2), raw_unit, ddmm(last_d), ddmm(prev_d), br(brl, 4))
        a["priceDate"] = last_d
        a["chgFrom"] = prev_d
        prev_days.append(prev_d)
        # médias móveis (em moeda de origem) para a regra de tendência
        closes = [px[d] for d in days]
        tech = {"last": round(last_raw, 4)}
        if len(closes) >= 50:
            tech["sma50"] = round(sum(closes[-50:]) / 50, 4)
            if len(closes) >= 70:
                tech["sma50_20dAgo"] = round(sum(closes[-70:-20]) / 50, 4)
        if len(closes) >= 200:
            tech["sma200"] = round(sum(closes[-200:]) / 200, 4)
        a["tech"] = tech

        # séries mensais: dentro do mês, só o último ponto muda
        cur_m = last_d[:7]
        start = a.get("monthlyStart")
        mon, monk = a.get("monthly") or [], a.get("monthlyKgBRL") or []
        if start and mon and len(mon) == len(monk):
            last_m = month_add(start, len(mon) - 1)
            gap = months_between(last_m, cur_m)
            if gap >= 1:
                # fecha o mês que acabou com o último fechamento dele
                end_days = [d for d in days if d[:7] == last_m]
                if end_days:
                    ed = end_days[-1]
                    mon[-1] = round(px[ed] / div, 4 if px[ed] / div < 100 else 2)
                    monk[-1] = round(px[ed] / div / kg * fx_on(fx, fx_days, ed), 2)
                for k in range(1, gap):  # meses sem dado (não deve ocorrer): repete
                    mon.append(mon[-1]); monk.append(monk[-1])
                mon.append(0); monk.append(0)
                while len(mon) > 61:
                    mon.pop(0); monk.pop(0)
                    start = month_add(start, 1)
                a["monthlyStart"] = start
            mon[-1] = round(usd, 4 if usd < 100 else 2)
            monk[-1] = round(kgp, 2)
            a["monthly"], a["monthlyKgBRL"] = mon, monk

    if prev_days:
        common = max(set(prev_days), key=prev_days.count)
        data["chgShort"] = "desde " + ddmm(common)
    data["pricesAt"] = datetime.now(BRT).strftime("%d/%m/%Y às %H:%M")

    with open(DAILY, "w", encoding="utf-8") as f:
        json.dump({"updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "source": "Yahoo Finance (contrato contínuo) + BRL=X",
                   "series": series}, f, ensure_ascii=False, separators=(",", ":"))
    with open(DATA, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("ativos atualizados:", sorted(t for t in ASSETS if t in series))
    if problems:
        print("PROBLEMAS:", *problems, sep="\n  ")
    if len(series) < 4:
        sys.exit(1)


if __name__ == "__main__":
    main()
