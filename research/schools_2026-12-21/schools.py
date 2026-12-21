"""Strategies from other schools of trading (Ichimoku, pivots, Fibonacci, DeMark, Brooks, harmonics,
passive monthly, Double 7s, Holy Grail), 2026-12-21. Run once per PREREG.md (same folder).
Usage: python schools.py <Common\\Files folder> <out folder> [slip90_bp]
Reads L5_<SYM>.csv (no header: t,o,h,l,c,spr,vol; t = server epoch s; spr in symbol points).
Cost model and statistics are copied from pdhl_2026-12-20/pdhl.py."""
import sys, os, itertools, math, numpy as np, pandas as pd
from statistics import NormalDist
ND = NormalDist()
SRC, OUT = sys.argv[1], sys.argv[2]
SLIP90 = float(sys.argv[3]) if len(sys.argv) > 3 else 0.56
FLOOR = 0.10; BFLOOR = 0.5; SEAL = pd.Timestamp('2024-07-01')
os.makedirs(OUT, exist_ok=True)
IDX = {'GER40.cash': ('Europe/Berlin', 540, 1050), 'US100.cash': ('America/New_York', 570, 955),
       'US500.cash': ('America/New_York', 570, 955), 'US30.cash': ('America/New_York', 570, 955)}
OTHER = ['XAUUSD', 'EURUSD', 'GBPUSD', 'USDJPY', 'BTCUSD', 'ETHUSD']
M10 = list(IDX) + OTHER
PT = {'EURUSD': 1e-5, 'GBPUSD': 1e-5, 'USDJPY': 1e-3}
COM = {'BTCUSD': 0.00065, 'ETHUSD': 0.00065, 'EURUSD': 0.00003, 'GBPUSD': 0.00003, 'USDJPY': 0.00003, 'XAUUSD': 0.00003}
NIGHT = {'XAUUSD': 0.0004, 'BTCUSD': 0.00083, 'ETHUSD': 0.00083}
MISSING = []; DROPPED = []

def short(sym): return sym.split('.')[0]

_c = {}
def load(sym, tz=None):
    key = (sym, tz)
    if key in _c: return _c[key]
    f = os.path.join(SRC, f'L5_{sym}.csv')
    if not os.path.exists(f):
        import glob; alt = sorted(glob.glob(os.path.join(SRC, f'L5_{sym}*.csv')))
        if not alt: MISSING.append(sym); _c[key] = None; return None
        f = alt[0]; print('using', os.path.basename(f), 'for', sym, flush=True)
    d = pd.read_csv(f, header=None, names=['t', 'o', 'h', 'l', 'c', 'spr', 'v'])
    d = d.drop_duplicates('t').sort_values('t').reset_index(drop=True)
    k = np.where(np.diff(d.t.values) == 300)[0][0]; d = d.iloc[k:].reset_index(drop=True)
    d['dt'] = pd.to_datetime(d.t, unit='s'); d['sd'] = d.dt.dt.normalize()
    d['sp'] = d.spr * PT.get(sym, 0.01); d['v'] = d.v.clip(lower=1)
    if tz:
        ny = (d.dt - pd.Timedelta(hours=7)).dt.tz_localize('America/New_York', ambiguous='NaT', nonexistent='NaT')
        loc = ny.dt.tz_convert(tz); d = d[loc.notna()].copy(); loc = loc[loc.notna()]
        d['ld'] = loc.dt.tz_localize(None).dt.normalize(); d['m'] = loc.dt.hour * 60 + loc.dt.minute
    _c[key] = d; return d

def cost(E, risk, sp, stress, com, nights, nrate):
    return ((2 if stress else 1.1) * sp + (SLIP90 if stress else 0.17) * 1e-4 * E + 2 * com * E + nights * nrate * E) / risk

def rec(sym, day, Rg, E, risk, sp, nights=0):
    com = COM.get(sym, 0.0); nr = NIGHT.get(sym, 0.0002)
    return dict(day=day, R=Rg - cost(E, risk, sp, False, com, nights, nr), Rs=Rg - cost(E, risk, sp, True, com, nights, nr), keep=True)

def walk2(H, L, O, C, j, d, E, stop, tp=None, xmask=None, max_bars=200):
    """Trade entered inside bar j at E. Every bar: stop first (bar j included, conservative), then target
    (not on bar j), then exit at the close if xmask[k], or at the close of bar j+max_bars / last bar.
    Returns (gross R, exit bar)."""
    risk = (E - stop) * d; n = len(H); last = min(j + max_bars, n - 1)
    for k in range(j, last + 1):
        adv = L[k] if d > 0 else H[k]; fav = H[k] if d > 0 else L[k]
        if (adv - stop) * d <= 0:
            x = O[k] if (k > j and (O[k] - stop) * d <= 0) else stop
            return (x - E) * d / risk, k
        if tp is not None and k > j and (fav - tp) * d >= 0:
            x = O[k] if (O[k] - tp) * d >= 0 else tp
            return (x - E) * d / risk, k
        if xmask is not None and xmask[k]: return (C[k] - E) * d / risk, k
    return (C[last] - E) * d / risk, last

# ---------------- bars ----------------
_b = {}
def bars(sym, tf):
    if (sym, tf) in _b: return _b[(sym, tf)]
    d = load(sym)
    if d is None: _b[(sym, tf)] = None; return None
    key = d.dt.dt.floor({'H1': 'h', 'H4': '4h', 'D1': 'D'}[tf])
    g = d.groupby(key, sort=True)
    B = pd.DataFrame({'O': g.o.first(), 'H': g.h.max(), 'L': g.l.min(), 'C': g.c.last(), 'n': g.o.size()})
    mn = {'H1': 6, 'H4': 24, 'D1': 60}[tf]
    B = B[B.n >= mn].copy(); B.index.name = 'T'; B = B.reset_index()
    tr = np.maximum(B.H, B.C.shift()) - np.minimum(B.L, B.C.shift())
    B['atr'] = tr.rolling(14).mean(); B['sp'] = d.sp[d.sp > 0].median()
    _b[(sym, tf)] = B; return B

def ntz(T, j, k): return int((T[k].normalize() - T[j].normalize()).days)

class Book:
    """Collects trades of one cell; one position at a time."""
    def __init__(s, sym, B): s.sym, s.B, s.rows, s.busy = sym, B, [], -1
    def take(s, j, d, E, stop, sig_atr, tp=None, xmask=None, max_bars=200):
        B = s.B
        if j <= s.busy or j >= len(B) or np.isnan(sig_atr): return False
        if tp is not None and (tp - E) * d <= 0: return False
        stop = E - d * max((E - stop) * d, BFLOOR * sig_atr); risk = (E - stop) * d
        Rg, k = walk2(B.H.values, B.L.values, B.O.values, B.C.values, j, d, E, stop, tp, xmask, max_bars)
        T = B['T']; s.rows.append(rec(s.sym, T.iloc[j].normalize(), Rg, E, risk, B.sp.iloc[0], ntz(T, j, k))); s.busy = k
        return True
    def df(s): return pd.DataFrame(s.rows)

# ---------------- K1 Ichimoku ----------------
def k1(sym, tf):
    B = bars(sym, tf); out = {}
    if B is None: return out
    H, L, C = B.H, B.L, B.C
    mid = lambda n: (H.rolling(n).max() + L.rolling(n).min()) / 2
    tk, kj = mid(9), mid(26); sa = ((tk + kj) / 2).shift(26); sb = mid(52).shift(26)
    top, bot = np.maximum(sa, sb).values, np.minimum(sa, sb).values
    tk, kj, Cv, O = tk.values, kj.values, C.values, B.O.values; c26 = C.shift(26).values; atr = B.atr.values
    xl = Cv < kj; xs = Cv > kj
    for ent in ('tk', 'kumo'):
        bk = Book(sym, B)
        for i in range(80, len(B) - 1):
            for d in (1, -1):
                if d > 0:
                    if ent == 'tk': ok = tk[i] > kj[i] and tk[i - 1] <= kj[i - 1] and Cv[i] > top[i]
                    else: ok = Cv[i] > top[i] and Cv[i - 1] <= top[i - 1] and tk[i] > kj[i]
                    ok = ok and Cv[i] > c26[i]
                else:
                    if ent == 'tk': ok = tk[i] < kj[i] and tk[i - 1] >= kj[i - 1] and Cv[i] < bot[i]
                    else: ok = Cv[i] < bot[i] and Cv[i - 1] >= bot[i - 1] and tk[i] < kj[i]
                    ok = ok and Cv[i] < c26[i]
                if ok: bk.take(i + 1, d, O[i + 1], kj[i], atr[i], xmask=xl if d > 0 else xs); break
        out[f'K1_{short(sym)}_{tf}_{ent}'] = bk.df()
    return out

# ---------------- K3 Fibonacci ----------------
def k3(sym, tf):
    B = bars(sym, tf); out = {}
    if B is None: return out
    H, L, O, atr = B.H.values, B.L.values, B.O.values, B.atr.values; n = len(B)
    for tgt in ('0', '127'):
        bk = Book(sym, B); ev = []
        for f in range(22, n - 3):
            for d in (1, -1):
                X = H if d > 0 else -L; Y = L if d > 0 else -H     # mirror via sign
                if not (X[f] > X[f - 1] and X[f] > X[f - 2] and X[f] > X[f + 1] and X[f] > X[f + 2]): continue
                if X[f] < X[f - 19:f + 1].max(): continue
                sl = Y[f - 20:f].min(); leg = X[f] - sl
                if np.isnan(atr[f]) or leg < 2 * atr[f]: continue
                lvl = X[f] - 0.618 * leg; tp = X[f] if tgt == '0' else X[f] + 0.272 * leg
                for k in range(f + 3, min(f + 23, n)):
                    if X[k] > X[f]: break
                    if Y[k] <= lvl:
                        Ex = min((O[k] if d > 0 else -O[k]), lvl)
                        if Ex <= sl: break
                        ev.append((k, d, d * Ex, d * sl, d * tp, atr[f])); break
        for k, d, E, st, tp, a in sorted(ev): bk.take(k, d, E, st, a, tp=tp)
        out[f'K3_{short(sym)}_{tf}_t{tgt}'] = bk.df()
    return out

# ---------------- K4 TD Sequential ----------------
def k4(sym, tf):
    B = bars(sym, tf); out = {}
    if B is None: return out
    H, L, O, C, atr = B.H.values, B.L.values, B.O.values, B.C.values, B.atr.values; n = len(B)
    bs = ss = 0; ev9, ev13 = [], []; cd = {1: None, -1: None}   # countdown state per direction
    for i in range(4, n - 1):
        bs = bs + 1 if C[i] < C[i - 4] else 0; ss = ss + 1 if C[i] > C[i - 4] else 0
        done = {1: bs == 9, -1: ss == 9}
        for d in (1, -1):
            if done[-d] and cd[d] is not None: cd[d] = None                     # opposite setup cancels
            if done[d]:
                lo, hi = L[i - 8:i + 1].min(), H[i - 8:i + 1].max()
                ev9.append((i + 1, d, O[i + 1], lo if d > 0 else hi, atr[i]))
                if cd[d] is None: cd[d] = dict(start=i - 8, ext=hi if d > 0 else lo, cnt=0)
            c = cd[d]
            if c is not None:
                if (C[i] - c['ext']) * d > 0: cd[d] = None; continue
                if (d > 0 and C[i] <= L[i - 2]) or (d < 0 and C[i] >= H[i - 2]): c['cnt'] += 1
                if c['cnt'] == 13:
                    st = L[c['start']:i + 1].min() if d > 0 else H[c['start']:i + 1].max()
                    ev13.append((i + 1, d, O[i + 1], st, atr[i])); cd[d] = None
    for name, ev, mb in (('td9', ev9, 3), ('td13', ev13, 7)):
        bk = Book(sym, B)
        for j, d, E, st, a in ev: bk.take(j, d, E, st, a, max_bars=mb)
        out[f'K4_{short(sym)}_{tf}_{name}'] = bk.df()
    return out

# ---------------- K6 harmonics ----------------
def k6(sym, tf='H4'):
    B = bars(sym, tf); out = {}
    if B is None: return out
    H, L, O, C, atr = B.H.values, B.L.values, B.O.values, B.C.values, B.atr.values; n = len(B)
    piv = []; ev = {'gartley': [], 'bat': []}
    for f in range(1, n - 2):
        conf = f + 1; new = None
        if H[f] > H[f - 1] and H[f] > H[f + 1]: new = (f, H[f], 1)
        if L[f] < L[f - 1] and L[f] < L[f + 1]:
            if new is None: new = (f, L[f], -1)
            else: new = None                                                     # outside bar: ambiguous, skip
        if new is None: continue
        if piv and piv[-1][2] == new[2]:
            if (new[1] - piv[-1][1]) * new[2] > 0: piv[-1] = new
            else: continue
        else: piv.append(new)
        if len(piv) < 4: continue
        (xi, X, xt), (ai, A, at), (bi, Bp, bt), (ci, Cp, ct) = piv[-4:]
        d = 1 if ct == 1 else -1                       # last pivot a high -> bullish pattern waiting for D below
        XA = (A - X) * d; AB = (A - Bp) * d
        if XA <= 0 or AB <= 0: continue
        ab = AB / XA; bc = (Cp - Bp) * d / AB
        for pat, (lo, hi, r) in (('gartley', (0.568, 0.668, 0.786)), ('bat', (0.382, 0.50, 0.886))):
            if not (lo <= ab <= hi and 0.382 <= bc <= 0.886): continue
            D = A - d * r * XA; stop = X - d * 0.10 * XA; tp = D + 0.382 * (A - D)
            for k in range(conf + 1, min(conf + 31, n)):
                if (L[k] <= D if d > 0 else H[k] >= D):
                    E = min(O[k], D) if d > 0 else max(O[k], D)
                    if (E - stop) * d > 0: ev[pat].append((k, d, E, stop, tp, atr[ci]))
                    break
                if (C[k] - Cp) * d > 0: break
    for pat, e in ev.items():
        bk = Book(sym, B)
        for k, d, E, st, tp, a in sorted(e): bk.take(k, d, E, st, a, tp=tp, max_bars=30)
        out[f'K6_{short(sym)}_{tf}_{pat}'] = bk.df()
    return out

# ---------------- K9 Holy Grail ----------------
def k9(sym, tf='H1'):
    B = bars(sym, tf); out = {}
    if B is None: return out
    H, L, O, C, atr = B.H.values, B.L.values, B.O.values, B.C.values, B.atr.values; n = len(B)
    up = B.H.diff(); dn = -B.L.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0); mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = np.maximum(B.H, B.C.shift()) - np.minimum(B.L, B.C.shift())
    w = lambda x: pd.Series(x).ewm(alpha=1 / 14, adjust=False).mean()
    atrw = w(tr); pdi = 100 * w(pdm) / atrw; mdi = 100 * w(mdm) / atrw
    adx = w(100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)).values; pdi, mdi = pdi.values, mdi.values
    ema = B.C.ewm(span=20, adjust=False).mean().values
    bk = Book(sym, B)
    for t in range(40, n - 1):
        if t <= bk.busy or not adx[t] > 30: continue
        d = 1 if (pdi[t] > mdi[t] and L[t] <= ema[t]) else (-1 if (mdi[t] > pdi[t] and H[t] >= ema[t]) else 0)
        if not d: continue
        lvl = H[t] if d > 0 else L[t]; tp = H[t - 20:t].max() if d > 0 else L[t - 20:t].min()
        for k in range(t + 1, min(t + 4, n)):
            if (H[k] >= lvl if d > 0 else L[k] <= lvl):
                E = max(O[k], lvl) if d > 0 else min(O[k], lvl)
                st = L[t:k + 1].min() if d > 0 else H[t:k + 1].max()
                bk.take(k, d, E, st, atr[t], tp=tp); break
    out[f'K9_{short(sym)}_{tf}'] = bk.df()
    return out

# ---------------- K7 passive monthly, K8 Double 7s ----------------
def k7(sym):
    B = bars(sym, 'D1'); out = {}
    if B is None: return out
    B = B.copy(); B['ym'] = B['T'].dt.to_period('M'); g = B.groupby('ym', sort=True)
    M = pd.DataFrame({'O': g.O.first(), 'C': g.C.last(), 't0': g['T'].first(), 't1': g['T'].last(), 'n': g.O.size()})
    M = M[M.n >= 10]
    sma10 = M.C.rolling(10).mean().shift(1); mom = (M.C / M.C.shift(12) - 1).shift(1); prev = M.C.shift(1)
    sp = B.sp.iloc[0]
    for v, sig in (('sma10', prev > sma10), ('mom12', mom > 0)):
        rows = []
        for ym, r in M[sig.fillna(False)].iterrows():
            E = r.O; risk = 0.05 * E
            rows.append(rec(sym, r.t0.normalize(), (r.C - E) / risk, E, risk, sp, int((r.t1 - r.t0).days)))
        out[f'K7_{short(sym)}_{v}'] = pd.DataFrame(rows)
    return out

def k8(sym):
    B = bars(sym, 'D1'); out = {}
    if B is None: return out
    C = B.C.values; T = B['T']; sma = B.C.rolling(200).mean().values
    tr = np.maximum(B.H, B.C.shift()) - np.minimum(B.L, B.C.shift()); a20 = tr.rolling(20).mean().values
    lo7 = B.C.rolling(7).min().values; hi7 = B.C.rolling(7).max().values; rows = []; busy = -1
    for i in range(200, len(B) - 1):
        if i <= busy or np.isnan(sma[i]) or not (C[i] > sma[i] and C[i] <= lo7[i]): continue
        j = next((jj for jj in range(i + 1, len(B)) if C[jj] >= hi7[jj]), len(B) - 1)
        rows.append(rec(sym, T.iloc[i].normalize(), (C[j] - C[i]) / a20[i], C[i], a20[i], B.sp.iloc[0], ntz(T, i, j))); busy = j
    return {f'K8_{short(sym)}': pd.DataFrame(rows)}

# ---------------- K2 pivots, K5 Brooks (M5 intraday) ----------------
def sessions(sym):
    """yields (day, H, L, O, C, m, ema, bull, bear, end_minute, ADR20) per session; prior-session HLC via caller"""
    if sym in IDX:
        tz, op, ex = IDX[sym]; g0 = load(sym, tz); key = 'ld'
    else:
        g0 = load(sym); tz, op, ex = None, 540, 1200
        if g0 is not None: g0 = g0.copy(); g0['m'] = g0.dt.dt.hour * 60 + g0.dt.dt.minute; g0['ld'] = g0.sd
    if g0 is None: return
    g0 = g0.copy(); e = g0.c.ewm(span=20, adjust=False).mean(); g0['ema'] = e
    ab = (g0.c > e).astype(int).rolling(20).sum(); g0['bull'] = (e > e.shift(10)) & (ab >= 15); g0['bear'] = (e < e.shift(10)) & (ab <= 5)
    ms = g0.sp[g0.sp > 0].median(); R1 = []
    for day, g in g0.groupby('ld', sort=True):
        if day.weekday() > 4: continue
        full = g
        sess = (g.m.values >= op) & (g.m.values < ex)
        if sess.sum() < (ex - op) // 10: yield None; continue
        q = g[sess]; adr = np.mean(R1[-20:]) if len(R1) >= 20 else np.nan
        hlc = (q.h.max(), q.l.min(), q.c.values[-1]) if sym in IDX else (full.h.max(), full.l.min(), full.c.values[-1])
        R1.append(hlc[0] - hlc[1])
        yield dict(day=day, H=q.h.values, L=q.l.values, O=q.o.values, C=q.c.values, m=q.m.values, bull=q.bull.values,
                   bear=q.bear.values, ex=ex, adr=adr, sp=ms, hlc=hlc)

def k2k5(sym):
    out = {}; s = short(sym); P = {k: [] for k in ('cam_fade', 'cam_break', 'classic_fade')}
    K5 = {k: [] for k in ('2R', 'eod')}; prev = None; isidx = sym in IDX
    for S in sessions(sym):
        if S is None: prev = None; continue
        H, L, O, C, m, ex, adr, sp, day = S['H'], S['L'], S['O'], S['C'], S['m'], S['ex'], S['adr'], S['sp'], S['day']
        n = len(H); ok_t = m < ex - 60
        def go(j, d, E, stop, tp=None):
            if j >= n or not ok_t[j] or np.isnan(adr) or (E - stop) * d <= 0: return None
            stop = E - d * max((E - stop) * d, FLOOR * adr); risk = (E - stop) * d
            if tp is not None and (tp - E) * d <= 0: return None
            Rg, k = walk2(H, L, O, C, j, d, E, stop, tp)
            return rec(sym, day, Rg, E, risk, sp), k
        if prev is not None:
            ph, pl, pc = prev; R = ph - pl; O0 = O[0]
            H3, L3, H4, L4 = pc + R * 1.1 / 4, pc - R * 1.1 / 4, pc + R * 1.1 / 2, pc - R * 1.1 / 2
            Pp = (ph + pl + pc) / 3; R1, S1 = 2 * Pp - pl, 2 * Pp - ph
            for name, up, dn, stu, std, tpu, tpd in (('cam_fade', H3, L3, H4, L4, pc, pc), ('classic_fade', R1, S1, 2 * R1 - Pp, 2 * S1 - Pp, Pp, Pp)):
                cand = []
                if O0 < up:
                    iu = np.where(H >= up)[0]
                    if len(iu): cand.append((iu[0], -1))
                if O0 > dn:
                    idn = np.where(L <= dn)[0]
                    if len(idn): cand.append((idn[0], 1))
                if cand:
                    j, d = min(cand)
                    E = max(O[j], up) if d < 0 else min(O[j], dn)
                    r = go(j, d, E, stu if d < 0 else std, tpu if d < 0 else tpd)
                    if r: P[name].append(r[0])
            br = np.where(ok_t & ((C > H4) | (C < L4)))[0]
            if len(br) and br[0] + 1 < n:
                i = br[0]; d = 1 if C[i] > H4 else -1
                r = go(i + 1, d, O[i + 1], H3 if d > 0 else L3)
                if r: P['cam_break'].append(r[0])
        prev = S['hlc']
        if isidx:                                                                 # K5 Brooks H2/L2
            for tgt in K5:
                busy = -1; st = {1: dict(on=False), -1: dict(on=False)}
                for i in range(1, n):
                    for d in (1, -1):
                        trend = S['bull'] if d > 0 else S['bear']; X = H if d > 0 else -L; Y = L if d > 0 else -H
                        c = st[d]
                        if not c['on']:
                            if trend[i - 1] and X[i] < X[i - 1]: st[d] = dict(on=True, top=X[i - 1], low=Y[i], cnt=0)
                            continue
                        if X[i] > c['top']: st[d] = dict(on=False); continue
                        if X[i] > X[i - 1]:
                            c['cnt'] += 1
                            if c['cnt'] == 2:
                                if i > busy and trend[i - 1]:
                                    lv = X[i - 1]; Ex = max((O[i] if d > 0 else -O[i]), lv); stp = min(c['low'], Y[i])
                                    E, stop = d * Ex, d * stp; tp = E + d * 2 * (Ex - stp) if tgt == '2R' else None
                                    r = go(i, d, E, stop, tp)
                                    if r: K5[tgt].append(r[0]); busy = r[1]
                                st[d] = dict(on=False); continue
                        c['low'] = min(c['low'], Y[i])
    for k, v in P.items(): out[f'K2_{s}_{k}'] = pd.DataFrame(v)
    if isidx:
        for k, v in K5.items(): out[f'K5_{s}_{k}'] = pd.DataFrame(v)
    print('intraday done', sym, flush=True)
    return out

# ---------------- statistics ----------------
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
    tobs = mu / se; maxs = []; tb = np.empty((ndraw, K)); done = 0
    while done < ndraw:
        n = min(200, ndraw - done); idx = stat_boot_idx(T, n, seed=11 + done)
        for r in range(n): tb[done + r] = (X[idx[r]].mean(0) - mu) / se
        done += n
    order = np.argsort(-tobs); p = np.empty(K); prev = 0
    for s, i in enumerate(order):
        rem = order[s:]; pv = (tb[:, rem].max(1) >= tobs[i]).mean(); prev = max(prev, pv); p[i] = prev
    thr = -np.sqrt(2 * np.log(np.log(T))); keep = (tobs > thr)
    spa_null = tb + np.where(keep, 0, tobs)  # SPA_c recentring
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

def mintrl_sprt(x, per_month):
    x = np.asarray(x, float); sr = x.mean() / x.std(ddof=1)
    sk = ((x - x.mean()) ** 3).mean() / x.std() ** 3; ku = ((x - x.mean()) ** 4).mean() / x.std() ** 4
    if sr <= 0: return np.nan, np.nan
    n = 1 + (1 - sk * sr + (ku - 1) / 4 * sr ** 2) * (ND.inv_cdf(0.95) / sr) ** 2
    mu1 = x.mean() / 2; s2 = x.var(ddof=1); a, b = 0.05, 0.20
    asn = ((1 - b) * math.log((1 - b) / a) + b * math.log(b / (1 - a))) / (mu1 ** 2 / (2 * s2))
    return n / per_month, asn / per_month

# ---------------- main ----------------
def families():
    jobs = [('K2K5', lambda s: k2k5(s), [x for x in M10 if x not in ('BTCUSD', 'ETHUSD')])]
    for tf in ('H4', 'D1'):
        jobs += [(f'K1{tf}', lambda s, tf=tf: k1(s, tf), M10), (f'K3{tf}', lambda s, tf=tf: k3(s, tf), M10), (f'K4{tf}', lambda s, tf=tf: k4(s, tf), M10)]
    jobs += [('K6', k6, M10), ('K9', k9, M10), ('K7', k7, list(IDX) + ['XAUUSD']), ('K8', k8, list(IDX))]
    cells = {}
    for name, fn, syms in jobs:
        for sym in syms:
            try: cells.update(fn(sym))
            except Exception as e:
                import traceback; traceback.print_exc(); print('FAILED', name, sym, repr(e), flush=True)
        print('done', name, flush=True)
    return cells

def grp(name, all_names):
    g = '_'.join(name.split('_')[:2]); fam = name.split('_')[0]
    same = [n for n in all_names if '_'.join(n.split('_')[:2]) == g]
    return g if len(same) > 1 else fam

def main():
    cells = families()
    for k, v in cells.items():
        if len(v) < 20: DROPPED.append(f'{k}({len(v)})')
    cells = {k: v for k, v in cells.items() if len(v) >= 20}
    for v in cells.values(): v['day'] = pd.to_datetime(v.day)
    alld = pd.DatetimeIndex(sorted(set().union(*[set(v.day) for v in cells.values()])))
    cal = pd.date_range(alld.min(), alld.max(), freq='D')
    X = pd.DataFrame({k: v.groupby('day').R.sum().reindex(cal, fill_value=0.0) for k, v in cells.items()})
    X = X.loc[(X != 0).any(axis=1)]
    rw, tobs, spa = romano_wolf_spa(X.values)
    C = np.nan_to_num(np.corrcoef(X.values.T)); ev = np.linalg.eigvalsh(C); n_eff = ev.sum() ** 2 / (ev ** 2).sum()
    own = {n: X[n][X.index >= cells[n].day.min()] for n in X.columns}
    sr_var = float(np.var([own[n].mean() / own[n].std(ddof=1) for n in X.columns if own[n].std() > 0], ddof=1))
    groups = {}
    for n in X.columns: groups.setdefault(grp(n, X.columns), []).append(n)
    gp = {g: pbo(X[ns][X.index >= min(cells[n].day.min() for n in ns)].values) for g, ns in groups.items()}
    rows = []
    for i, name in enumerate(X.columns):
        act = cells[name]; r = act.R.values; seal = act[act.day >= SEAL].R.values
        yrs = max((act.day.max() - act.day.min()).days / 365.25, 0.1)
        pf = r[r > 0].sum() / -r[r < 0].sum() if (r < 0).any() else np.inf
        by_y = act.groupby(act.day.dt.year).R.sum(); s = own[name]
        g = grp(name, X.columns); nb = np.mean([cells[n].R.mean() > 0 for n in groups[g]])
        h = len(act) // 2
        row = dict(cell=name, n=len(act), first=act.day.min().date(), n_yr=round(len(act) / yrs, 1), meanR=round(r.mean(), 3), PF=round(pf, 2),
                   LB=round(boot_lb(r), 3), seal_n=len(seal), seal_mean=round(seal.mean(), 3) if len(seal) else np.nan,
                   seal_LB=round(boot_lb(seal), 3), stress=round(act.Rs.mean(), 3), R_yr=round(r.sum() / yrs, 1),
                   half1=round(r[:h].mean(), 3), half2=round(r[h:].mean(), 3),
                   yrs_pos=round((by_y > 0).mean(), 2), last12=round(act[act.day >= act.day.max() - pd.Timedelta(days=365)].R.sum(), 1),
                   t=round(tobs[i], 2), RW_p=round(rw[i], 3), DSR=round(dsr(s.values, sr_var, n_eff), 3) if (s != 0).sum() > 30 else np.nan,
                   PBO_group=round(gp[g], 2) if not np.isnan(gp[g]) else np.nan, group=g, nbr_pos=round(nb, 2))
        ok = all([row['PF'] > 1, row['LB'] > 0, row['seal_LB'] > 0, row['stress'] > 0]); row['A_B'] = bool(ok)
        row['PASS'] = bool(ok and row['RW_p'] < 0.10 and (row['DSR'] or 0) >= 0.95 and (row['PBO_group'] if not np.isnan(row['PBO_group']) else 1) < 0.5)
        if row['PASS'] or ok:
            pm = len(act) / (yrs * 12); row['MinTRL_mo'], row['SPRT_mo'] = [round(z, 1) for z in mintrl_sprt(r, pm)]
        rows.append(row)
    R = pd.DataFrame(rows).sort_values('t', ascending=False)
    pd.set_option('display.width', 300); pd.set_option('display.max_rows', 400); pd.set_option('display.max_columns', 40)
    print(R.to_string(index=False))
    fam = R.assign(f=R.cell.str[:2]).groupby('f').agg(cells=('cell', 'size'), pos=('meanR', lambda x: int((x > 0).sum())), AB=('A_B', 'sum'), PASS=('PASS', 'sum'), best_t=('t', 'max'))
    print(fam.to_string())
    print(f'family N {len(X.columns)} N_eff {n_eff:.1f} SR_var {sr_var:.5f} SPA p {spa:.3f}; missing files: {sorted(set(MISSING))}')
    print('dropped (<20 trades):', DROPPED)
    print('passes A+B:', int(R.A_B.sum()), ' full PASS:', int(R.PASS.sum()))
    R.to_csv(os.path.join(OUT, 'results.csv'), index=False); fam.to_csv(os.path.join(OUT, 'families.csv'))
    os.makedirs(os.path.join(OUT, 'cells'), exist_ok=True)
    for k, v in cells.items(): v.to_csv(os.path.join(OUT, 'cells', f'{k}.csv'), index=False)
    X.to_csv(os.path.join(OUT, 'daily_R.csv'))

if __name__ == '__main__':
    main()
