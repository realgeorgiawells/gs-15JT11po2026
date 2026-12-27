"""One-off backtest: should games where a side had a player sent off count for less in team ratings?
Data: Football-Data.co.uk season files (HR/AR = red cards). Walk forward a week at a time per division,
fit ratings with Goalscraper's own model on the previous 400 days, forecast the next week, score W/D/L log loss."""
import sys, os, csv, io, json, math, time, urllib.request, collections
from datetime import datetime, timezone
sys.path.insert(0, os.getcwd())
import goalscraper as G

DIVS = "E0 E1 E2 E3 EC SC0 SC1 SC2 SC3 D1 D2 I1 I2 SP1 SP2 F1 F2 N1 B1 P1 T1 G1".split()
SEASONS = ["2223", "2324", "2425", "2526", "2627"]
ms = json.load(open("data/model_state.json"))
M = json.load(open("config/settings.json"))["model"]

def fetch(season, div):
    url = f"https://www.football-data.co.uk/mmz4281/{season}/{div}.csv"
    for a in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Goalscraper"}), timeout=60) as r:
                return r.read().decode("latin-1")
        except Exception as e:
            err = e; time.sleep(3)
    print("could not get", url, err); return ""

def parse_date(s):
    for f in ("%d/%m/%Y", "%d/%m/%y"):
        try: return int(datetime.strptime(s.strip(), f).replace(hour=15, tzinfo=timezone.utc).timestamp())
        except ValueError: pass
    return None

games = collections.defaultdict(list)
cards_missing = collections.Counter()
for div in DIVS:
    for s in SEASONS:
        txt = fetch(s, div)
        for row in csv.DictReader(io.StringIO(txt.lstrip("\ufeff"))):
            try:
                ts = parse_date(row.get("Date", "")); gh, ga = int(row["FTHG"]), int(row["FTAG"])
            except (KeyError, ValueError, TypeError):
                continue
            if ts is None: continue
            try: hr, ar = int(row.get("HR") or ""), int(row.get("AR") or "")
            except ValueError: hr = ar = None; cards_missing[div] += 1
            games[div].append((ts, row["HomeTeam"], row["AwayTeam"], gh, ga, hr, ar))
        time.sleep(0.5)

tot = sum(len(v) for v in games.values())
red = sum(1 for v in games.values() for g in v if g[5] or g[6])
print(f"games {tot}, with a red card {red} ({100*red/max(tot,1):.1f}%), card data missing {sum(cards_missing.values())} {dict(cards_missing)}")

def w_any(k):
    return lambda gh, ga, hr, ar: k if (hr or ar) else 1.0
def w_lopsided(k, margin=3):
    # the side that had a man sent off lost by `margin`+ goals
    def f(gh, ga, hr, ar):
        if hr and not ar and ga - gh >= margin: return k
        if ar and not hr and gh - ga >= margin: return k
        return 1.0
    return f
def w_lost(k):          # the side with the red card lost (any margin)
    def f(gh, ga, hr, ar):
        if hr and not ar and ga > gh: return k
        if ar and not hr and gh > ga: return k
        return 1.0
    return f

VARIANTS = {
    "baseline (no change)": lambda *a: 1.0,
    "any red-card game x0.75": w_any(0.75),
    "any red-card game x0.5": w_any(0.5),
    "red-card side lost x0.5": w_lost(0.5),
    "red-card side lost by 3+ x0.5": w_lopsided(0.5),
    "red-card side lost by 3+ x0.25": w_lopsided(0.25),
    "red-card side lost by 2+ x0.5": w_lopsided(0.5, 2),
}

START = int(datetime(2023, 8, 1, tzinfo=timezone.utc).timestamp())
END = int(time.time())
WEEK = 7 * 86400
res = {k: [] for k in VARIANTS}       # per-test-game log loss, same order for every variant
after = {k: [] for k in VARIANTS}     # games played by a team within 6 weeks after it won by 3+ against ten men
wf, hl = ms["form_weight"], ms["half_life"]
for div, rows in games.items():
    rows.sort()
    # winners of red-card thrashings, for the "next games" check
    flagged = [(g[0], g[1] if g[3] > g[4] else g[2]) for g in rows
               if ((g[6] and not g[5] and g[3] - g[4] >= 3) or (g[5] and not g[6] and g[4] - g[3] >= 3))]
    t = START
    while t < END:
        test = [g for g in rows if t <= g[0] < t + WEEK]
        train = [g for g in rows if t - 400 * 86400 <= g[0] < t]
        if test and len(train) >= 60:
            for name, wfun in VARIANTS.items():
                ms_ = [dict(ts=g[0], home=g[1], away=g[2], gh=g[3], ga=g[4],
                            w=(wfun(g[3], g[4], g[5], g[6]) if g[5] is not None else 1.0)) for g in train]
                L = G.fit_pool(ms_, {}, M["prior_spread"], hl, t)
                S = G.fit_pool(ms_, {k: (L["att"][k], L["def"][k]) for k in L["att"]}, M["form_spread"], M["form_half_life_days"], t, iters=25)
                mu = (1 - wf) * L["mu"] + wf * S["mu"]; hd = (1 - wf) * L["home"] + wf * S["home"]
                tm = lambda x: ((1 - wf) * L["att"][x] + wf * S["att"][x], (1 - wf) * L["def"][x] + wf * S["def"][x])
                for g in test:
                    if g[1] not in L["att"] or g[2] not in L["att"]:
                        res[name].append(None); continue
                    (ah, dh), (aa, da) = tm(g[1]), tm(g[2])
                    p = G.calibrated(math.exp(mu + hd + ah - da), math.exp(mu + aa - dh), "club", ms)
                    q = p["w"] if g[3] > g[4] else p["d"] if g[3] == g[4] else p["l"]
                    ll = -math.log(max(q, 1e-9))
                    res[name].append(ll)
                    if any(0 < g[0] - ft <= 42 * 86400 and tw in (g[1], g[2]) for ft, tw in flagged):
                        after[name].append(ll)
        t += WEEK

base = res["baseline (no change)"]
idx = [i for i, v in enumerate(base) if v is not None and all(res[k][i] is not None for k in res)]
n = len(idx)
print(f"\nForecast games scored: {n}  (Aug 2023 to now, {len(games)} divisions)")
print("Lower log loss = better forecasts. 'diff' is per game vs baseline; '±' is 2 standard errors.")
for k in VARIANTS:
    vals = [res[k][i] for i in idx]
    d = [res[k][i] - base[i] for i in idx]
    md = sum(d) / n
    sd = math.sqrt(sum((x - md) ** 2 for x in d) / (n - 1)) if n > 1 else 0
    a = after[k]
    print(f"{k:34s} log loss {sum(vals)/n:.5f}  diff {md:+.5f} ± {2*sd/math.sqrt(n):.5f}   "
          f"| games after a red-card thrashing: n={len(a)} log loss {sum(a)/max(len(a),1):.4f}")
