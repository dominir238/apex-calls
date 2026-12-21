"""FRN Scalping Bot replica study, 2026-12-21. Rules: PREREG.md (same folder). Run once.
Usage: python frn.py <Common\\Files folder> <out folder>
Reads L5_<SYM>.csv (no header: t,o,h,l,c,spr,vol; t = server epoch s; spr in symbol points)."""
import sys, os, math, itertools, numpy as np, pandas as pd
from statistics import NormalDist
ND = NormalDist()
SRC, OUT = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True)
SEAL = pd.Timestamp('2024-07-01'); HALF = pd.Timestamp('2021-01-01')
SLIP, SLIP90, COM = 0.17e-4, 0.56e-4, 0.00003
SYMS = ['EURUSD', 'GBPUSD', 'AUDUSD', 'USDCAD', 'USDJPY']
PT = lambda s: 1e-3 if 'JPY' in s else 1e-5
PIP = lambda s: 1e-2 if 'JPY' in s else 1e-4

def swaps(sym):
    for f in ('ALLD1_symbols.csv', 'ALLD1_symbols2.csv'):
        p = os.path.join(SRC, f)
        if os.path.exists(p):
            t = pd.read_csv(p).set_index('symbol')
            if sym in t.index:
                r = t.loc[sym]; return float(r.swap_long) * PT(sym), float(r.swap_short) * PT(sym)
    return 0.0, 0.0

def load(sym):
    d = pd.read_csv(os.path.join(SRC, f'L5_{sym}.csv'), header=None, names=['t', 'o', 'h', 'l', 'c', 'spr', 'v'])
    d = d.drop_duplicates('t').sort_values('t').reset_index(drop=True)
    k = np.where(np.diff(d.t.values) == 300)[0][0]; d = d.iloc[k:].reset_index(drop=True)
    sp = d.spr.values * PT(sym); med = np.median(sp[sp > 0]); sp = np.where(sp > 0, sp, med)
    return d.t.values.astype(np.int64), d.o.values, d.h.values, d.l.values, d.c.values, sp

def rsi(c, n=14):
    dlt = np.diff(c, prepend=c[0]); up = np.clip(dlt, 0, None); dn = np.clip(-dlt, 0, None)
    au = pd.Series(up).ewm(alpha=1 / n, adjust=False).mean().values; ad = pd.Series(dn).ewm(alpha=1 / n, adjust=False).mean().values
    return 100 - 100 / (1 + au / np.maximum(ad, 1e-12))

def signals(t, c5):
    """H1 bars from M5; returns per H1 bar: end time (entry time), S1 dir, S2 dir."""
    hb = t // 3600; brk = np.r_[True, hb[1:] != hb[:-1]]; st = np.where(brk)[0]
    end_idx = np.r_[st[1:], len(t)] - 1; C = c5[end_idx]; tend = hb[st] * 3600 + 3600
    s = pd.Series(C); m60, m100, m200 = (s.rolling(n).mean().values for n in (60, 100, 200)); R = rsi(C)
    up = (m60 > m100) & (m100 > m200); dn = (m60 < m100) & (m100 < m200)
    Rp = np.r_[np.nan, R[:-1]]; upp = np.r_[False, up[:-1]]; dnp = np.r_[False, dn[:-1]]
    s1 = np.where(up & (Rp <= 50) & (R > 50), 1, np.where(dn & (Rp >= 50) & (R < 50), -1, 0))
    s2 = np.where(up & ~upp & (R > 50), 1, np.where(dn & ~dnp & (R < 50), -1, 0))
    s1[:200] = 0; s2[:200] = 0
    return tend, s1, s2

def first_true(mask_fn, j, n, step=2000):
    k = j
    while k < n:
        e = min(k + step, n); m = mask_fn(k, e)
        if m.any(): return k + int(np.argmax(m))
        k = e
    return n - 1

def run(sym, D, sig, days, hours, tp_p, sl_p):
    t, O, H, L, C, SP = D['m5']; tend, sgn = D['tend'], D[sig]; n = len(t); pip = PIP(sym); swl, sws = D['swap']
    ent = np.searchsorted(t, tend)  # first M5 bar at/after signal-bar close
    ok = ent < n
    wd = ((tend // 86400) + 3) % 7  # 1970-01-01 Thursday -> Monday=0
    hr = (tend % 86400) // 3600
    dmask = np.isin(wd, [0, 1]) if days == 'MT' else wd < 5
    hmask = (hr >= 10) & (hr < 18) if hours == '10-18' else np.ones_like(hr, bool)
    cand = np.where(ok & (sgn != 0) & dmask & hmask)[0]
    # opposite-signal exit bars (any time)
    opp_long = ent[(sgn == -1) & ok]; opp_short = ent[(sgn == 1) & ok]
    out = []; busy_until = -1
    for i in cand:
        j = ent[i]
        if j <= busy_until: continue
        d = sgn[i]; tp, sl = tp_p * pip, sl_p * pip
        if d > 0:
            E = O[j] + SP[j]; SLv, TPv = E - sl, E + tp
            ks = first_true(lambda a, b: L[a:b] <= SLv, j, n)
            kt = first_true(lambda a, b: H[a:b] >= TPv, j + 1, n) if j + 1 < n else n - 1
            oa = opp_long[opp_long > j]
        else:
            E = O[j]; SLv, TPv = E + sl, E - tp
            ks = first_true(lambda a, b: H[a:b] + SP[a:b] >= SLv, j, n)
            kt = first_true(lambda a, b: L[a:b] + SP[a:b] <= TPv, j + 1, n) if j + 1 < n else n - 1
            oa = opp_short[opp_short > j]
        ko = oa[0] if len(oa) else n - 1
        k = min(ks, kt, ko)
        ask_o = O[k] + SP[k]; xo = O[k] if d > 0 else ask_o   # exit price at bar open on the closing side
        if k == ko and k > j:
            px, why = xo, 'OPP'                                 # opposite signal: closes at this bar's open
        elif k == ks:
            px = xo if (k > j and (xo - SLv) * d <= 0) else SLv; why = 'SL'   # gap through stop fills at open
        else:
            px = xo if (xo - TPv) * d >= 0 else TPv; why = 'TP'
        if k >= n - 1: break
        gross = (px - E) * d / sl
        nights = int(t[k] // 86400 - t[j] // 86400)
        swp = (swl if d > 0 else sws) * nights
        mk = 2 if why != 'TP' else 1
        R = gross + (swp - mk * SLIP * E - 2 * COM * E) / sl
        Rs = gross + (swp - mk * SLIP90 * E - 2 * COM * E - SP[j]) / sl
        out.append((t[j], t[k], d, why, R, Rs, nights))
        busy_until = k
    return pd.DataFrame(out, columns=['t_in', 't_out', 'dir', 'why', 'R', 'Rs', 'nights'])

# ---------- measures (copied from macro_vix_2026-12-21/macro_vix.py, unchanged) ----------
def boot_lb(x, block=20, n=5000, seed=7):
    x = np.asarray(x, float); L = len(x)
    if L < 10: return np.nan
    rng = np.random.default_rng(seed); nb = int(math.ceil(L / block)); ms = np.empty(n)
    for k in range(n):
        st = rng.integers(0, L - block + 1 if L > block else 1, nb)
        idx = (st[:, None] + np.arange(min(block, L))).ravel()[:L]; ms[k] = x[idx].mean()
    return np.quantile(ms, 0.10)
def stat_boot_idx(T, nd, mean_block=20, seed=11):
    rng = np.random.default_rng(seed); p = 1 / mean_block
    idx = np.empty((nd, T), np.int64); idx[:, 0] = rng.integers(0, T, nd)
    newb = rng.random((nd, T)) < p; rnd = rng.integers(0, T, (nd, T))
    for t in range(1, T): idx[:, t] = np.where(newb[:, t], rnd[:, t], (idx[:, t - 1] + 1) % T)
    return idx
def romano_wolf_spa(X, ndraw=10000):
    T, K = X.shape; mu = X.mean(0); se = X.std(0, ddof=1) / np.sqrt(T); se[se == 0] = np.inf
    tobs = mu / se; tb = np.empty((ndraw, K)); done = 0
    while done < ndraw:
        n = min(200, ndraw - done); idx = stat_boot_idx(T, n, seed=11 + done)
        for r in range(n): tb[done + r] = (X[idx[r]].mean(0) - mu) / se
        done += n
    order = np.argsort(-tobs); p = np.empty(K); prev = 0
    for s, i in enumerate(order):
        rem = order[s:]; pv = (tb[:, rem].max(1) >= tobs[i]).mean(); prev = max(prev, pv); p[i] = prev
    thr = -np.sqrt(2 * np.log(np.log(T))); keep = (tobs > thr)
    spa_null = tb + np.where(keep, 0, tobs)
    spa_p = (np.maximum(spa_null.max(1), 0) >= max(tobs.max(), 0)).mean()
    return p, tobs, spa_p
def dsr(x, sr_var, n_eff):
    x = np.asarray(x, float); T = len(x); sr = x.mean() / x.std(ddof=1)
    sk = ((x - x.mean()) ** 3).mean() / x.std() ** 3; ku = ((x - x.mean()) ** 4).mean() / x.std() ** 4
    g = 0.5772156649; n = max(n_eff, 2)
    sr0 = math.sqrt(sr_var) * ((1 - g) * ND.inv_cdf(1 - 1 / n) + g * ND.inv_cdf(1 - 1 / (n * math.e)))
    den = math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr ** 2, 1e-9))
    return ND.cdf((sr - sr0) * math.sqrt(T - 1) / den)
def pbo(M, S=16):
    T, N = M.shape
    if N < 2: return np.nan
    blocks = np.array_split(np.arange(T), S); lg = []
    for comb in itertools.combinations(range(S), S // 2):
        IS = np.concatenate([blocks[i] for i in comb]); OS = np.concatenate([blocks[i] for i in range(S) if i not in comb])
        f = lambda Z: Z.mean(0) / (Z.std(0) + 1e-12)
        best = np.argmax(f(M[IS])); oos = f(M[OS]); rk = (oos < oos[best]).sum() + 0.5 * ((oos == oos[best]).sum() - 1)
        w = (rk + 0.5) / N; lg.append(math.log(w / (1 - w)))
    return float((np.array(lg) <= 0).mean())

def stats(tr):
    if len(tr) == 0: return dict(n=0)
    R = tr.R.values; dt = pd.to_datetime(tr.t_out, unit='s'); yrs = dt.dt.year
    span_m = max((dt.max() - pd.to_datetime(tr.t_in.min(), unit='s')).days / 30.44, 1)
    gw, gl = R[R > 0].sum(), -R[R < 0].sum(); eq = np.cumsum(R); dd = (np.maximum.accumulate(np.r_[0, eq])[1:] - eq).max()
    yr = pd.Series(R).groupby(yrs.values).sum(); seal = tr[dt >= SEAL].R.values
    last12 = tr[dt >= dt.max() - pd.Timedelta(days=365)].R.sum()
    slope = np.polyfit(yr.index.values.astype(float), yr.values, 1)[0] if len(yr) > 2 else np.nan
    return dict(n=len(R), tr_mo=len(R) / span_m, mean=R.mean(), PF=gw / gl if gl > 0 else np.inf, win=(R > 0).mean(),
                R_mo=R.sum() / span_m, LB=boot_lb(R), mean_stress=tr.Rs.mean(), maxDD=dd,
                h1=tr[dt < HALF].R.mean(), h2=tr[dt >= HALF].R.mean(), yrs_pos=(yr > 0).mean(), last12=last12,
                slope_R_per_yr=slope, seal_n=len(seal), seal_mean=seal.mean() if len(seal) else np.nan,
                seal_LB=boot_lb(seal) if len(seal) >= 10 else np.nan,
                tp_share=(tr.why == 'TP').mean(), sl_share=(tr.why == 'SL').mean(), opp_share=(tr.why == 'OPP').mean(),
                avg_nights=tr.nights.mean(), t_stat=R.mean() / R.std(ddof=1) * math.sqrt(len(R)))

def main():
    cells, rows = {}, []
    data = {}
    for sym in SYMS:
        f = os.path.join(SRC, f'L5_{sym}.csv')
        if not os.path.exists(f): print('MISSING', sym, flush=True); continue
        m5 = load(sym); tend, s1, s2 = signals(m5[0], m5[4])
        data[sym] = dict(m5=m5, tend=tend, S1=s1, S2=s2, swap=swaps(sym))
        print(sym, 'bars', len(m5[0]), pd.to_datetime(m5[0][0], unit='s'), '->', pd.to_datetime(m5[0][-1], unit='s'),
              'swap pts/night (price)', data[sym]['swap'], flush=True)
    grid = list(itertools.product(['S1', 'S2'], ['MT', 'MF'], ['10-18', 'all'], [5, 10, 20], [20, 41, 60]))
    for g in grid:
        key = f'EURUSD_{g[0]}_{g[1]}_{g[2]}_tp{g[3]}_sl{g[4]}'; cells[key] = run('EURUSD', data['EURUSD'], *g)
        rows.append(dict(cell=key, sym='EURUSD', grid=True, **stats(cells[key]))); print(key, len(cells[key]), flush=True)
    for sym in SYMS[1:]:
        if sym not in data: continue
        key = f'{sym}_S1_MT_10-18_tp10_sl41'; cells[key] = run(sym, data[sym], 'S1', 'MT', '10-18', 10, 41)
        rows.append(dict(cell=key, sym=sym, grid=False, **stats(cells[key])))
    R = pd.DataFrame(rows).set_index('cell')
    # daily matrix (business days of the whole EURUSD span)
    t0 = data['EURUSD']['m5'][0]; days = pd.date_range(pd.to_datetime(t0[0], unit='s').normalize(), pd.to_datetime(t0[-1], unit='s').normalize(), freq='B')
    X = pd.DataFrame(0.0, index=days, columns=list(cells))
    for k, v in cells.items():
        if len(v):
            s = v.groupby(pd.to_datetime(v.t_out, unit='s').dt.normalize()).R.sum(); s = s[s.index.isin(days)]
            X.loc[s.index, k] = s.values
    p, tobs, spa = romano_wolf_spa(X.values)
    R['RW_p'] = p; R['t_daily'] = tobs
    ev = np.linalg.eigvalsh(np.nan_to_num(np.corrcoef(X.values.T))); ev = ev[ev > 0]; neff = ev.sum() ** 2 / (ev ** 2).sum()
    srs = X.mean() / X.std(ddof=1); srv = float(srs.var())
    R['DSR'] = [dsr(X[c].values, srv, neff) if X[c].std() > 0 else np.nan for c in X.columns]
    G = [c for c in X.columns if c.startswith('EURUSD')]
    PBO = pbo(X[G].values)
    P = 'EURUSD_S1_MT_10-18_tp10_sl41'
    R.to_csv(os.path.join(OUT, 'results.csv')); cells[P].to_csv(os.path.join(OUT, 'trades_primary.csv'), index=False)
    pr = R.loc[P]
    yr = cells[P].groupby(pd.to_datetime(cells[P].t_out, unit='s').dt.year).R.agg(['count', 'sum', 'mean'])
    L = []
    L.append(f'FRN replica, family {len(cells)} cells, N_eff {neff:.1f}, SPA p {spa:.3f}, PBO (72 EURUSD cells) {PBO:.2f}, '
             f'EURUSD grid cells mean>0: {(R.loc[G, "mean"] > 0).mean():.0%}, stress>0: {(R.loc[G, "mean_stress"] > 0).mean():.0%}')
    L.append('PRIMARY ' + P); L.append(pr.drop(['sym', 'grid']).astype(float).round(4).to_string())
    L.append('PRIMARY by year (count, sum R, mean R):'); L.append(yr.round(3).to_string())
    cols = ['n', 'tr_mo', 'mean', 'PF', 'win', 'R_mo', 'LB', 'mean_stress', 'maxDD', 'h1', 'h2', 'yrs_pos', 'seal_mean', 'seal_LB', 'RW_p', 'DSR']
    L.append('ALL CELLS sorted by mean R:'); L.append(R.sort_values('mean', ascending=False)[cols].round(3).to_string())
    txt = '\n'.join(L); open(os.path.join(OUT, 'summary.txt'), 'w').write(txt); print(txt)

if __name__ == '__main__':
    main()
