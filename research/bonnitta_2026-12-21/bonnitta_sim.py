"""Bonnitta EA replica simulator (see PREREG.md). Usage:
  python bonnitta_sim.py <data_dir> <out_dir>
data_dir holds L5_EURUSD.csv, L5_GBPUSD.csv (no header: unix,o,h,l,c,spread_pts,tickvol; server time)."""
import sys, os, math, itertools
import numpy as np, pandas as pd

PIP = 0.0001; PT = 0.00001; CONTRACT = 100000.0
COMM = 5.0            # $ per lot round turn, charged at open
SWAP = {'EURUSD': (-8.51, 0.20), 'GBPUSD': (-4.34, -6.06)}  # points per lot per night (long, short)
LEV = 100.0
MAXPOS = 20

def load(path):
    d = pd.read_csv(path, header=None, usecols=[0, 1, 2, 3, 4, 5],
                    names=['t', 'o', 'h', 'l', 'c', 'sp'])
    d['dt'] = pd.to_datetime(d['t'], unit='s')
    return d

def h1_mode(d):
    """for every M5 bar: +1 if last CLOSED H1 close > EMA200 of H1 closes, else -1"""
    s = d.set_index('dt')['c']
    h1 = s.resample('1h').last().dropna()
    ema = h1.ewm(span=200, adjust=False).mean()
    sig = np.where(h1 > ema, 1, -1)
    sig = pd.Series(sig, index=h1.index + pd.Timedelta(hours=1))  # known after the hour closes
    m = sig.reindex(d['dt'], method='ffill').fillna(1).values.astype(int)
    hour_key = (d['t'].values // 3600)
    return m, hour_key

class Sim:
    def __init__(s, sym, K, A, S, counter, spread_mult=1.0, slip=0.1, bal0=200000.0,
                 prop=False, target=None):
        s.sym, s.K, s.A, s.S, s.counter = sym, K, A * PIP, S * PIP, counter
        s.spm, s.slip = spread_mult, slip * PIP
        s.bal = bal0; s.bal0 = bal0; s.prop = prop; s.target = target
        s.pos = []          # list of (side, entry, lots)
        s.side = 0; s.pend = []   # pend: list of (kind, level) kind in 'lim','stp'
        s.basket_tp = 0; s.basket_start_bal = bal0; s.basket_open_t = None
        s.basket_cost = 0.0      # commission + swap paid so far for open basket
        s.baskets = []; s.dead = None; s.day_start_bal = bal0; s.min_eq_day = bal0
        s.breach = None; s.passed = None; s.max_lots = 0.0; s.eq_min = bal0
        s.daily = []

    # --- helpers
    def lots_open(s): return sum(p[2] for p in s.pos)
    def unit(s): return max(0.01, math.floor(s.bal / 1000.0) * 0.01)
    def pnl(s, bid, ask):
        if not s.pos: return 0.0
        px = bid if s.side > 0 else ask
        return sum((px - e) * s.side * l * CONTRACT for _, e, l in s.pos) - s.basket_cost
    def equity(s, bid, ask): return s.bal + s.pnl(bid, ask)

    def place_initial(s, mode, bid):
        side = -mode if s.counter else mode
        s.side = side
        up, dn = bid + s.S / 2, bid - s.S / 2
        # SELL: limit above, stop below ; BUY: limit below, stop above (levels in bid terms for sell, ask terms for buy)
        s.pend = [('lim', up), ('stp', dn)] if side < 0 else [('lim', dn), ('stp', up)]

    def fill(s, kind, level, t):
        n = min(s.K, MAXPOS - len(s.pos))
        if n <= 0: return
        if not s.pos:
            s.basket_start_bal = s.bal; s.basket_tp = 0.01 * s.bal; s.basket_open_t = t; s.basket_cost = 0.0
        lot = s.unit()
        px = level + (s.slip * s.side if kind == 'stp' else 0.0)
        for _ in range(n): s.pos.append((s.side, px, lot))
        s.basket_cost += COMM * lot * n
        s.max_lots = max(s.max_lots, s.lots_open())
        # re-place stacks around this fill
        s.pend = []
        if len(s.pos) + s.K <= MAXPOS:
            if s.side < 0: s.pend = [('lim', px + s.A), ('stp', px - s.A)]
            else: s.pend = [('lim', px - s.A), ('stp', px + s.A)]

    def close_all(s, bid, ask, t, why):
        # closing slippage
        pl = s.pnl(bid - s.slip, ask + s.slip) if s.side > 0 else s.pnl(bid - s.slip, ask + s.slip)
        s.bal += pl
        s.baskets.append((s.basket_open_t, t, s.side, len(s.pos), s.lots_open(), pl, s.basket_start_bal, why))
        s.pos = []; s.pend = []; s.basket_cost = 0.0

    def tp_price(s, spread):
        """bid price at which basket P&L == basket_tp"""
        L = sum(l for _, _, l in s.pos); E = sum(e * l for _, e, l in s.pos)
        need = (s.basket_tp + s.basket_cost) / CONTRACT
        if s.side > 0: return (need + E) / L + s.slip              # bid >= this
        return (E - need) / L - spread - s.slip                     # ask <= ... -> bid <= this

    def walk(s, a, b, spread, t):
        """price (bid) moves monotonically from a to b; process events in order"""
        cur = a
        for _ in range(200):
            if s.dead or s.breach: return
            up = b > cur
            ev = []
            for i, (k, lv) in enumerate(s.pend):
                # convert level to bid terms
                if s.side < 0:   # sell orders trigger on bid
                    trig = lv
                    if k == 'lim' and up and cur <= trig <= b: ev.append((trig, 'f', i))
                    if k == 'stp' and not up and b <= trig <= cur: ev.append((trig, 'f', i))
                else:            # buy orders trigger on ask = bid+spread
                    trig = lv - spread
                    if k == 'lim' and not up and b <= trig <= cur: ev.append((trig, 'f', i))
                    if k == 'stp' and up and cur <= trig <= b: ev.append((trig, 'f', i))
            if s.pos:
                tp = s.tp_price(spread)
                if (s.side > 0 and up and cur <= tp <= b) or (s.side < 0 and not up and b <= tp <= cur):
                    ev.append((tp, 't', -1))
            if not ev:
                cur = b; break
            ev.sort(key=lambda e: e[0], reverse=not up)
            p, typ, i = ev[0]
            if typ == 't':
                s.close_all(p, p + spread, t, 'tp')
                cur = p
                break  # re-place at next H1 bar
            k, lv = s.pend[i]
            fillpx = lv
            s.fill(k, fillpx, t)
            cur = p
        if s.pos: s.check(cur, cur + spread, t)

    def check(s, bid, ask, t):
        eq = s.equity(bid, ask)
        s.eq_min = min(s.eq_min, eq); s.min_eq_day = min(s.min_eq_day, eq)
        margin = s.lots_open() * CONTRACT * bid / LEV
        if margin > 0 and eq < 0.5 * margin:
            s.close_all(bid, ask, t, 'stopout'); s.dead = t; return
        if s.prop:
            if eq <= s.bal0 * 0.90: s.breach = (t, 'max'); return
            if eq <= s.day_start_bal - 0.05 * s.bal0: s.breach = (t, 'daily'); return

    def run(s, d, mode, hkey, i0=0, i1=None):
        o, h, l, c, sp, tt = d['o'].values, d['h'].values, d['l'].values, d['c'].values, d['sp'].values, d['t'].values
        dts = d['dt']
        hour = ((tt // 3600) % 24); dow = ((tt // 86400) + 3) % 7   # 0=Mon
        dayk = (tt - 3600) // 86400       # day reset at server 01:00
        rollk = tt // 86400               # swap at server 00:00
        i1 = len(d) if i1 is None else i1
        last_h = -1; last_day = dayk[i0]; last_roll = rollk[i0]
        swl, sws = SWAP[s.sym]
        for i in range(i0, i1):
            t = tt[i]
            if rollk[i] != last_roll:
                nights = (rollk[i] - last_roll)
                if s.pos:
                    # triple on Wednesday rollover (into Thursday)
                    wd = (last_roll + 3) % 7
                    mult = 3 if wd == 2 else 1
                    pts = swl if s.side > 0 else sws
                    s.basket_cost -= pts * PT * CONTRACT * s.lots_open() * mult
                last_roll = rollk[i]
            if dayk[i] != last_day:
                s.daily.append((last_day, s.day_start_bal, s.min_eq_day, s.bal))
                s.day_start_bal = s.bal; s.min_eq_day = s.bal; last_day = dayk[i]
            spread = max(sp[i], 1) * PT * s.spm
            if not s.pos and hkey[i] != last_h and dow[i] < 5:
                s.place_initial(mode[i], o[i])
            if hkey[i] != last_h: last_h = hkey[i]
            path = [o[i], h[i], l[i], c[i]] if c[i] < o[i] else [o[i], l[i], h[i], c[i]]
            for a, b in zip(path[:-1], path[1:]):
                s.walk(a, b, spread, t)
                if s.dead or s.breach: break
            if s.dead or s.breach: return i
            if s.prop and s.target and not s.pos and s.bal >= s.bal0 * (1 + s.target):
                s.passed = t; return i
        return i1

def bstats(R, block=20, draws=5000, seed=7):
    R = np.asarray(R, float); n = len(R)
    if n < 5: return dict(n=n, mean=np.nan, lb=np.nan, pf=np.nan, t=np.nan)
    rng = np.random.default_rng(seed); nb = int(math.ceil(n / block)); means = np.empty(draws)
    for k in range(draws):
        st = rng.integers(0, n - block + 1 if n > block else 1, nb)
        idx = (st[:, None] + np.arange(min(block, n))[None, :]).ravel()[:n]
        means[k] = R[idx].mean()
    pos, neg = R[R > 0].sum(), -R[R < 0].sum()
    return dict(n=n, mean=R.mean(), lb=np.percentile(means, 10), pf=pos / neg if neg > 0 else np.inf,
                t=R.mean() / (R.std(ddof=1) / math.sqrt(n)) if R.std() > 0 else np.nan)

def baskets_df(sim):
    b = pd.DataFrame(sim.baskets, columns=['open_t', 'close_t', 'side', 'npos', 'lots', 'pl', 'bal_start', 'why'])
    if len(b):
        b['R'] = b['pl'] / (0.01 * b['bal_start'])
        b['open'] = pd.to_datetime(b['open_t'], unit='s'); b['close'] = pd.to_datetime(b['close_t'], unit='s')
        b['days'] = (b['close_t'] - b['open_t']) / 86400
    return b

def main(data_dir, out):
    os.makedirs(out, exist_ok=True)
    data = {}
    for sym in ['EURUSD', 'GBPUSD']:
        d = load(os.path.join(data_dir, f'L5_{sym}.csv'))
        m, hk = h1_mode(d); data[sym] = (d, m, hk)
    seen0, seen1 = pd.Timestamp('2018-01-01').value // 10**9, pd.Timestamp('2022-11-01').value // 10**9
    rows = []
    for sym, counter, K, A in itertools.product(['EURUSD', 'GBPUSD'], [False, True], [10, 5], [10, 20]):
        d, m, hk = data[sym]
        for stress in [False, True]:
            sim = Sim(sym, K, A, 20, counter, spread_mult=2.0 if stress else 1.0, slip=0.5 if stress else 0.1)
            sim.run(d, m, hk)
            b = baskets_df(sim)
            name = f"{sym}_{'counter' if counter else 'trend'}_K{K}_A{A}" + ('_stress' if stress else '')
            if not stress:
                b.to_csv(os.path.join(out, f'baskets_{name}.csv'), index=False)
                pd.DataFrame(sim.daily, columns=['day', 'day_start_bal', 'min_eq', 'end_bal']).to_csv(
                    os.path.join(out, f'daily_{name}.csv'), index=False)
            R = b['R'].values if len(b) else np.array([])
            # restart after every stop-out with a fresh $200k to count stop-outs over the whole history
            outs = []; j = 0; tot = 0.0
            if not stress:
                while j < len(d) - 1:
                    rs = Sim(sym, K, A, 20, counter); j2 = rs.run(d, m, hk, j)
                    tot += rs.bal - 200000
                    if rs.dead: outs.append(str(pd.to_datetime(rs.dead, unit='s').date()))
                    if j2 >= len(d) - 1 or not rs.dead: break
                    j = j2 + 1
            st = bstats(R)
            un = b[(b['open_t'] < seen0) | (b['open_t'] >= seen1)]['R'].values if len(b) else []
            su = bstats(un)
            yrs = b.groupby(b['close'].dt.year)['pl'].sum() if len(b) else pd.Series(dtype=float)
            dd_day = pd.DataFrame(sim.daily, columns=['day', 'sb', 'me', 'eb'])
            worst_day = ((dd_day['me'] - dd_day['sb']) / dd_day['sb']).min() if len(dd_day) else np.nan
            rows.append(dict(cell=name, end_bal=round(sim.bal), stopout=str(pd.to_datetime(sim.dead, unit='s')) if sim.dead else '',
                             baskets=st['n'], meanR=st['mean'], lbR=st['lb'], pf=st['pf'], t=st['t'],
                             unseen_n=su['n'], unseen_meanR=su['mean'], unseen_lbR=su['lb'], unseen_pf=su['pf'],
                             worst_basketR=R.min() if len(R) else np.nan, max_days_open=b['days'].max() if len(b) else np.nan,
                             max_lots=sim.max_lots, min_equity_pct=100 * (sim.eq_min / 200000 - 1),
                             worst_day_pct=100 * worst_day,
                             years_pos=f"{(yrs > 0).sum()}/{len(yrs)}",
                             stopouts_with_restart=len(outs), stopout_dates=' '.join(outs), restart_total_usd=round(tot)))
            print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(os.path.join(out, 'summary.csv'), index=False)

    # ---- FTMO 2-Step challenge ladder, every month start, every cell (normal costs)
    ch = []
    for sym, counter, K, A in itertools.product(['EURUSD', 'GBPUSD'], [False, True], [10, 5], [10, 20]):
        d, m, hk = data[sym]
        name = f"{sym}_{'counter' if counter else 'trend'}_K{K}_A{A}"
        months = d.groupby(d['dt'].dt.to_period('M')).head(1).index.values
        for i0 in months:
            if d['dt'].iloc[i0] > pd.Timestamp('2026-10-31'): break
            res = dict(cell=name, start=str(d['dt'].iloc[i0].date()))
            cap = 12 * 30 * 288   # at most ~12 months per phase
            p1 = Sim(sym, K, A, 20, counter, prop=True, target=0.10)
            j = p1.run(d, m, hk, i0, min(len(d), i0 + cap))
            if p1.breach:
                res.update(p1='breach_' + p1.breach[1], p1_days=(p1.breach[0] - d['t'].iloc[i0]) / 86400)
            elif p1.passed:
                res.update(p1='pass', p1_days=(p1.passed - d['t'].iloc[i0]) / 86400)
                p2 = Sim(sym, K, A, 20, counter, prop=True, target=0.05)
                p2.run(d, m, hk, j + 1, min(len(d), j + 1 + cap))
                res['p2'] = 'pass' if p2.passed else ('breach_' + p2.breach[1] if p2.breach else 'open')
            else:
                res.update(p1='open')
            ch.append(res)
        c = pd.DataFrame([r for r in ch if r['cell'] == name])
        print(name, 'P1', c['p1'].value_counts().to_dict(), 'P2', c.get('p2', pd.Series(dtype=str)).value_counts().to_dict(), flush=True)
    pd.DataFrame(ch).to_csv(os.path.join(out, 'challenges.csv'), index=False)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
