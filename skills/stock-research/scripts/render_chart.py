#!/usr/bin/env python3
"""
render_chart.py - local, zero-auth daily stock chart renderer (SharpCharts-style layout).

Pulls OHLCV + metadata from Yahoo Finance (yfinance) and draws RSI(14), log-scale
candles with MA(50)/MA(200) + volume, and MACD(12,26,9) with pure Pillow. No browser,
no login, no chart service.

Usage:
  python3 render_chart.py GOOG --yr=1 --support=271,259 --resistance=289,296,314
  python3 render_chart.py GOOG --yr=3 --as-of=2026-10-30 --out=/tmp/goog.png
  python3 render_chart.py BTC --mn=6 --style=10dma

Requires: yfinance pandas numpy Pillow>=10.1
"""

import argparse
import json
import math
import os
import re
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from PIL import Image, ImageChops, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent

# --------------------------------------------------------------------------- palette
BLACK, WHITE = (0, 0, 0), (255, 255, 255)
DOWN = (208, 0, 48)
BORDER = (192, 192, 192)
GRID_MAJOR, GRID, GRID_MINOR = (208, 208, 208), (232, 232, 232), (240, 240, 240)
RSI_LINE, RSI_DASH_AA = (112, 112, 112), (176, 176, 176)
RSI_HIGH, RSI_LOW = (120, 152, 120), (168, 120, 120)
MA_COLORS = {10: (0, 136, 0), 50: (0, 0, 136), 200: DOWN}
SUPPORT, RESISTANCE = (32, 80, 224), DOWN
VOL_UP = dict(fill=(192, 192, 192), edge=(168, 168, 168), top=(135, 134, 137))
VOL_DOWN = dict(fill=(232, 184, 192), edge=(224, 160, 160), top=(208, 120, 128))
HIST_FILL, HIST_EDGE, HIST_TEXT = (88, 168, 208), (32, 104, 136), (48, 144, 200)
SIGNAL = (248, 0, 0)
QUOTE_UP, QUOTE_DOWN = (40, 110, 50), (157, 13, 52)
GREY_TEXT = (80, 80, 80)

# --------------------------------------------------------------------------- layout
W, H = 1240, 1001
HEAD_TOP, HEAD_BOT = 19, 91
RSI_TOP, RSI_BOT = 91, 272
PX_TOP, PX_BOT = 272, 790
MACD_TOP, MACD_BOT = 804, 985
RANGE_PAD = 0.04        # every panel pads its data range by 4%
VOL_FRACTION = 0.288    # tallest volume bar, as a share of the price panel
WARMUP_DAYS = 550       # calendar days before the window: SMA200 + EMA/Wilder convergence

# --------------------------------------------------------------------------- symbols
CRYPTO = "BTC ETH SOL XRP DOGE ADA LTC BCH AVAX LINK DOT BNB XLM".split()
INDEXES = {"$SPX": "^GSPC", "$COMPQ": "^IXIC", "$INDU": "^DJI", "$NDX": "^NDX", "$RUT": "^RUT",
           "$VIX": "^VIX", "$TNX": "^TNX", "$SOX": "^SOX", "$GOLD": "GC=F", "$SILVER": "SI=F",
           "$WTIC": "CL=F", "$NATGAS": "NG=F", "$USD": "DX-Y.NYB"}


def resolve_symbol(ticker):
    """Map user / StockCharts-style tickers to Yahoo symbols."""
    t = ticker.strip().upper()
    try:
        overrides = json.loads((HERE / "ticker-overrides.json").read_text())
        t = str(overrides.get(t, t)).upper()
    except (OSError, ValueError):
        pass  # the overrides file is optional
    if t in INDEXES:
        return INDEXES[t]
    m = re.fullmatch(r"\$?([A-Z]+?)[-/]?USD", t)
    if m and m.group(1) in CRYPTO:
        return m.group(1) + "-USD"
    if t in ("BTC", "ETH", "SOL"):
        return t + "-USD"
    # Share classes only (BRK.B). Longer or other suffixes are exchanges (SHOP.TO, VOD.L).
    m = re.fullmatch(r"([A-Z]+)[./]([ABC])", t)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    return t.lstrip("$")


# --------------------------------------------------------------------------- data
def _retry(fn, attempts=3):
    for i in range(attempts):
        try:
            return fn()
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(1.5 * (i + 1))


def adjust_history(raw):
    """Dividend-adjust OHLC, anchored so the final bar equals its actual traded price.

    Yahoo's Adj Close is anchored to *today*. Re-anchoring to the last bar of the slice
    is what reproduces a chart as it was printed on a past date.
    """
    df = raw.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    if df.empty:
        return df
    factor = df["Adj Close"] / df["Close"]
    factor = factor / factor.iloc[-1]
    df["RawHigh"], df["RawLow"] = df["High"], df["Low"]  # the quoted 52-week range is unadjusted
    for col in ("Open", "High", "Low", "Close"):
        df[col] = df[col] * factor
    df["Volume"] = df["Volume"].fillna(0)
    return df


def fetch_history(symbol, start, as_of):
    import yfinance as yf
    end = as_of + timedelta(days=1) if as_of else date.today() + timedelta(days=2)

    def pull():
        d = yf.Ticker(symbol).history(start=str(start), end=str(end), interval="1d",
                                      auto_adjust=False)
        if d is None or d.empty:
            raise ValueError(f'No price data for "{symbol}"')
        return d

    raw = _retry(pull)
    raw.index = pd.DatetimeIndex(raw.index).tz_localize(None).normalize()
    raw = raw[~raw.index.duplicated(keep="last")]
    if as_of:
        raw = raw.loc[:str(as_of)]
    return adjust_history(raw)


def fetch_meta(symbol, last_date, last_close, is_today):
    """Quote-strip metadata. Best effort: a metadata failure never blocks the chart."""
    import yfinance as yf
    meta = {}
    tk = yf.Ticker(symbol)
    try:
        info = _retry(lambda: tk.info, 2) or {}
    except Exception as e:
        print(f"[render_chart] metadata unavailable: {e}", file=sys.stderr)
        return meta
    meta["kind"] = info.get("quoteType", "")
    meta["name"] = info.get("longName") or info.get("shortName")
    exch = info.get("fullExchangeName") or info.get("exchange") or ""
    meta["exchange"] = re.sub(r"^Nasdaq(?=[A-Z])", "Nasdaq ", exch)
    kind = meta["kind"]
    if info.get("sector"):
        meta["sector"] = " / ".join(x for x in (info.get("sector"), info.get("industry")) if x)
    elif kind == "CRYPTOCURRENCY":
        meta["sector"] = "Cryptocurrency"
    elif kind == "ETF":
        meta["sector"] = " / ".join(x for x in ("ETF", info.get("category")) if x)

    last_e = next_e = None
    if kind == "EQUITY":
        try:
            ed = tk.get_earnings_dates(limit=12)
            days = sorted({d.date() for d in ed.index}) if ed is not None else []
            last_e = max((d for d in days if d <= last_date), default=None)
            next_e = min((d for d in days if d > last_date), default=None)
            # Yahoo's TTM figures are as of today. If a newer report has landed since the
            # chart date they would be anachronistic, so leave them off instead.
            meta["stale"] = any(last_date < d <= date.today() for d in days)
        except Exception as e:
            print(f"[render_chart] earnings dates unavailable: {e}", file=sys.stderr)
            meta["stale"] = (date.today() - last_date).days > 14
    else:
        meta["stale"] = (date.today() - last_date).days > 14
    meta["last_earnings"], meta["next_earnings"] = last_e, next_e
    if not meta["stale"]:
        meta["eps"] = info.get("trailingEps")
        meta["dividend"] = info.get("dividendRate")
        meta["beta"] = info.get("beta")
        shares = info.get("impliedSharesOutstanding") or info.get("sharesOutstanding")
        if kind == "EQUITY" and shares and info.get("currency") == info.get("financialCurrency"):
            meta["market_cap"] = shares * last_close
        else:
            meta["market_cap"] = info.get("marketCap")
    if is_today and info.get("regularMarketTime") \
            and (info.get("marketState") == "REGULAR" or kind == "CRYPTOCURRENCY"):
        stamp = datetime.fromtimestamp(info["regularMarketTime"], ZoneInfo("America/New_York"))
        meta["time"] = stamp.strftime("%I:%M %p").lstrip("0").lower()
    return meta


# --------------------------------------------------------------------------- indicators
def sma(series, n):
    return series.rolling(n).mean()


def ema(series, n):
    return series.ewm(span=n, adjust=False).mean()


def rsi_wilder(close, n=14):
    """Wilder RSI: simple-average seed over the first n changes, then 1/n smoothing."""
    out = np.full(len(close), np.nan)
    if len(close) <= n:
        return pd.Series(out, index=close.index)
    delta = np.diff(close.to_numpy(float))
    gain, loss = np.clip(delta, 0, None), np.clip(-delta, 0, None)
    ag, al = gain[:n].mean(), loss[:n].mean()

    def value(g, l):
        return 50.0 if g == l == 0 else 100.0 * g / (g + l)

    out[n] = value(ag, al)
    for i in range(n, len(delta)):
        ag, al = (ag * (n - 1) + gain[i]) / n, (al * (n - 1) + loss[i]) / n
        out[i + 1] = value(ag, al)
    return pd.Series(out, index=close.index)


def macd(close, fast=12, slow=26, signal=9):
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return line, sig, line - sig


def add_indicators(df, ma_periods=(50, 200)):
    df = df.copy()
    for n in ma_periods:
        df[f"MA{n}"] = sma(df["Close"], n)
    df["RSI"] = rsi_wilder(df["Close"])
    df["MACD"], df["SIG"], df["HIST"] = macd(df["Close"])
    df["Prev"] = df["Close"].shift(1)
    return df


def find_swings(high, low, threshold):
    """Zigzag pivots: a swing is confirmed once price reverses by `threshold` (log units).

    Returns [(index, is_high, prominence)], prominence being the smaller adjacent leg.
    """
    lh, ll = np.log(high), np.log(low)
    pivots, trend = [], 0
    hi = lo = 0
    for i in range(1, len(lh)):
        if trend >= 0 and lh[i] > lh[hi]:
            hi = i
            if trend == 0 and lh[hi] - ll[lo] >= threshold:
                pivots.append((lo, False))
                trend = 1
            continue
        if trend <= 0 and ll[i] < ll[lo]:
            lo = i
            if trend == 0 and lh[hi] - ll[lo] >= threshold:
                pivots.append((hi, True))
                trend = -1
            continue
        if trend == 1 and lh[hi] - ll[i] >= threshold:
            pivots.append((hi, True))
            trend, lo = -1, i
        elif trend == -1 and lh[i] - ll[lo] >= threshold:
            pivots.append((lo, False))
            trend, hi = 1, i
    if trend:
        pivots.append((hi, True) if trend == 1 else (lo, False))
    level = [lh[i] if up else ll[i] for i, up in pivots]
    out = []
    for k, (i, up) in enumerate(pivots):
        legs = [abs(level[k] - level[j]) for j in (k - 1, k + 1) if 0 <= j < len(level)]
        out.append((i, up, min(legs) if legs else 0.0))
    return out


# --------------------------------------------------------------------------- scales
def nice_step(span, target):
    """The 1/2/2.5/5 x 10^k step closest (in log terms) to span/target."""
    raw = span / target
    base = 10.0 ** math.floor(math.log10(raw))
    return min((base * m for m in (1, 2, 2.5, 5, 10)), key=lambda s: abs(math.log(s / raw)))


def linear_ticks(lo, hi, target):
    step = nice_step(hi - lo, target)
    first, last = math.ceil(lo / step - 1e-9), math.floor(hi / step + 1e-9)
    return [round(i * step, 10) for i in range(first, last + 1)], step


def log_ticks(lo, hi, px_per_log, min_gap=9, max_gap=42):
    """Round-number ticks for a log axis, high to low.

    One constant step while it stays readable. On wide ranges the step is coarsened until
    the top fits and refined on the way down so low prices are not left without gridlines.
    """
    ladder = sorted(m * 10.0 ** k for k in range(-9, 8) for m in (1, 2, 2.5, 5))
    pos = ladder.index(min(ladder, key=lambda s: abs(math.log(s / nice_step(hi - lo, 30)))))

    def gap(v, step):
        return px_per_log * math.log(v / (v - step)) if v > step else math.inf

    while gap(hi, ladder[pos]) < min_gap:
        pos += 1
    v = math.floor(hi / ladder[pos] + 1e-9) * ladder[pos]
    ticks = []
    while v >= lo * (1 - 1e-9) and len(ticks) < 80:
        ticks.append((round(v, 10), ladder[pos]))
        while gap(v, ladder[pos]) > max_gap:
            finer = next((p for p in range(pos - 1, max(pos - 4, -1), -1)
                          if gap(v, ladder[p]) >= 14
                          and abs(v / ladder[p] - round(v / ladder[p])) < 1e-6), None)
            if finer is None:
                break
            pos = finer
        v -= ladder[pos]
        if v <= 0:
            break
    return ticks


# --------------------------------------------------------------------------- formatting
def price_decimals(v):
    v = abs(v)
    if v >= 1 or v == 0:
        return 2
    return min(8, max(4, 3 - math.floor(math.log10(v))))


def fmt_price(v):
    return f"{v:.{price_decimals(v)}f}"


def fmt_callout(v):
    return f"{v / 1000:.1f}K" if v >= 10000 else fmt_price(v)


def fmt_level(v):
    """S/R level the way it was typed: 271 stays 271, 18.5 stays 18.5."""
    return f"{v:.{price_decimals(v)}f}".rstrip("0").rstrip(".")


def fmt_tick(v, step):
    dec = max(0, -math.floor(math.log10(step) + 1e-9))
    if abs(step * 10 ** dec - round(step * 10 ** dec)) > 1e-6:
        dec += 1  # 2.5-type steps need one more digit
    return f"{v:.{dec}f}"


def fmt_big(v, dec=2):
    for cut, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(v) >= cut:
            return f"{v / cut:.{dec}f}{suffix}"
    return f"{v:.0f}"


def fmt_volume(v):
    return f"{v:,.0f}" if v < 1e10 else fmt_big(v)


def fmt_vol_tick(v):
    for cut, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if v >= cut:
            return f"{v / cut:.10g}{suffix}"
    return f"{v:.10g}"


def fmt_macd(v, price):
    return f"{v:.{3 if price >= 1 else price_decimals(price) + 1}f}"


# --------------------------------------------------------------------------- fonts
_FONT_FILES = {
    # Arial-metric, Tahoma-like, Verdana-like - with macOS / Windows equivalents.
    "sans": ["LiberationSans-Regular.ttf", "Arial.ttf", "arial.ttf"],
    "sans-bold": ["LiberationSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf"],
    "narrow": ["DejaVuSansCondensed.ttf", "Tahoma.ttf", "tahoma.ttf", "DejaVuSans.ttf"],
    "narrow-bold": ["DejaVuSansCondensed-Bold.ttf", "Tahoma Bold.ttf", "tahomabd.ttf",
                    "DejaVuSans-Bold.ttf"],
    "wide": ["DejaVuSans.ttf", "Verdana.ttf", "verdana.ttf"],
}
_FONT_DIRS = ["/usr/share/fonts/truetype/liberation", "/usr/share/fonts/truetype/dejavu",
              "/usr/share/fonts/liberation-sans", "/usr/share/fonts/dejavu-sans-fonts",
              "/usr/share/fonts/TTF", "/System/Library/Fonts/Supplemental", "/Library/Fonts",
              "C:/Windows/Fonts"]
_font_cache = {}


def font(kind, size):
    key = (kind, size)
    if key not in _font_cache:
        for name in _FONT_FILES[kind]:
            path = next((os.path.join(d, name) for d in _FONT_DIRS
                         if os.path.exists(os.path.join(d, name))), name)
            try:
                _font_cache[key] = ImageFont.truetype(path, size)
                break
            except OSError:
                continue
        else:
            _font_cache[key] = ImageFont.load_default(size)
    return _font_cache[key]


# --------------------------------------------------------------------------- drawing
TEXT_LUT = [round(255 * (i / 255) ** 0.7) for i in range(256)]


def overlaps(a, b, pad=0):
    return a[0] - pad < b[2] and b[0] - pad < a[2] and a[1] - pad < b[3] and b[1] - pad < a[3]


def spread(centers, weights, gap, lo, hi):
    """Move tag centers as little as possible so neighbours sit at least `gap` apart."""
    order = sorted(range(len(centers)), key=lambda i: centers[i])
    blocks = []  # [weighted sum of (center - offset), weight, members]
    for rank, i in enumerate(order):
        blocks.append([(centers[i] - rank * gap) * weights[i], weights[i], [i]])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            s, w, m = blocks.pop()
            blocks[-1][0] += s
            blocks[-1][1] += w
            blocks[-1][2] += m
    out, rank = [0.0] * len(centers), 0
    for s, w, members in blocks:
        for i in members:
            out[i] = s / w + rank * gap
            rank += 1
    if out and max(out) > hi:
        shift = hi
        for i in reversed(order):
            out[i] = min(out[i], shift)
            shift = out[i] - gap
    if out and min(out) < lo:
        shift = lo
        for i in order:
            out[i] = max(out[i], shift)
            shift = out[i] + gap
    return out


class Chart:
    SS = 4  # supersampling for curves; everything else is drawn on whole pixels

    def __init__(self, df, n, symbol, meta, support, resistance, ma_periods):
        self.all, self.df, self.n = df, df.iloc[-n:], n
        self.symbol, self.meta = symbol, meta
        self.support, self.resistance = support, resistance
        self.mas = [p for p in ma_periods if np.isfinite(df[f"MA{p}"].iloc[-1])]
        self.img = Image.new("RGB", (W, H), WHITE)
        self.d = ImageDraw.Draw(self.img)
        self.report = {"callouts": [], "levels": [], "tags": [], "axis_labels": []}
        self.last = self.df.iloc[-1]
        self._layout()

    # ---- geometry
    def _layout(self):
        d, last = self.df, self.last
        f = font("sans", 11)
        # Volume axis
        self.vol_max = float(d["Volume"].max())
        self.vol_ticks = []
        if self.vol_max > 0:
            step = nice_step(self.vol_max, 7)
            self.vol_ticks = [i * step for i in range(1, math.ceil(self.vol_max / step - 1e-9) + 1)]
        left = max([f.getlength(fmt_vol_tick(v)) for v in self.vol_ticks] + [30])
        self.L = max(40, int(left) + 16)
        # MACD range (drives its axis labels, hence the right gutter)
        m = d[["MACD", "SIG", "HIST"]].to_numpy()
        lo, hi = min(0.0, np.nanmin(m)), max(0.0, np.nanmax(m))
        if hi - lo < 1e-12:
            hi = lo + 1e-6
        pad = (hi - lo) * RANGE_PAD
        self.m_lo, self.m_hi = lo - pad, hi + pad
        self.m_ticks, self.m_step = linear_ticks(self.m_lo, self.m_hi, 10.5)
        # Right gutter: widest tag or tick label
        price = float(last["Close"])
        texts = [fmt_macd(last[c], price) for c in ("MACD", "SIG", "HIST")]
        texts += [fmt_price(last[f"MA{p}"]) for p in self.mas]
        texts += [fmt_tick(t, self.m_step) for t in self.m_ticks]
        need = max([f.getlength(t) for t in texts]
                   + [font("sans-bold", 11).getlength(fmt_price(price))])
        self.R = W - 1 - max(43, int(need) + 10)
        # Bars: first centre 2px inside the panel, last bar ends 4px short of the border
        self.sp = (self.R - self.L - 6) / (self.n - 0.5) if self.n > 1 else 20.0
        self.cx = self.L + 2 + np.arange(self.n) * self.sp
        self.edge = np.round(np.append(self.cx, self.cx[-1] + self.sp) - self.sp / 2).astype(int)
        # Legend geometry is needed before the price range so candles can clear it
        self.legend = self._legend_rows()
        self._price_range()

    def _legend_rows(self):
        last, wide, nar = self.last, font("wide", 11), font("narrow", 10)
        name = self.symbol
        rows = [("candle", f"{name} (Daily) {fmt_price(last['Close'])}", BLACK, wide)]
        rows += [("line", f"MA({p}) {fmt_price(last[f'MA{p}'])}", MA_COLORS[p], nar)
                 for p in self.mas]
        if self.vol_max > 0:
            rows.append(("bars", f"Volume {fmt_volume(last['Volume'])}", GREY_TEXT, nar))
        width = max(int(fnt.getlength(t)) for _, t, _, fnt in rows) + 18
        self.legend_box = (self.L + 1, PX_TOP + 1, self.L + 1 + width, PX_TOP + 5 + 11 * len(rows))
        return rows

    def _price_range(self):
        d = self.df
        lo, hi = float(d["Low"].min()), float(d["High"].max())
        for v in self.support + self.resistance:
            if lo / 1.3 <= v <= hi * 1.3:
                lo, hi = min(lo, v), max(hi, v)
            else:
                print(f"[render_chart] level {v:g} is far outside the price range; not drawn",
                      file=sys.stderr)
        a, b = math.log(lo), math.log(hi)
        if b - a < 1e-6:
            a, b = a - 0.01, b + 0.01
        pad = (b - a) * RANGE_PAD
        self.p_lo, self.p_hi = a - pad, b + pad
        # Give early highs room under the legend, up to a sane limit
        under = d["High"].to_numpy()[self.cx - self.sp / 2 < self.legend_box[2]]
        want = (self.legend_box[3] + 3 - PX_TOP) / (PX_BOT - PX_TOP)
        top = math.log(under.max())
        span_needed = (top - self.p_lo) / (1 - want)
        self.p_hi = max(self.p_hi, min(self.p_lo + span_needed, b + (b - a) * 0.11))

    def y_price(self, v):
        t = (np.log(v) - self.p_lo) / (self.p_hi - self.p_lo)
        return PX_BOT - t * (PX_BOT - PX_TOP)

    def y_rsi(self, v):
        return RSI_BOT - (v + 4.0) / 108.0 * (RSI_BOT - RSI_TOP)

    def y_macd(self, v):
        return MACD_BOT - (v - self.m_lo) / (self.m_hi - self.m_lo) * (MACD_BOT - MACD_TOP)

    def y_vol(self, v):
        return PX_BOT - v / self.vol_max * VOL_FRACTION * (PX_BOT - PX_TOP)

    # ---- primitives
    def text(self, x, y, s, fnt, fill=BLACK, anchor="ls"):
        """Draw text with (x, y) on the baseline, snapped to whole pixels."""
        w = fnt.getlength(s)
        x0 = x - (w if anchor[0] == "r" else w / 2 if anchor[0] == "m" else 0)
        x0 = int(round(x0))
        # Small anti-aliased type goes grey at this size; lift its coverage so it stays crisp
        mask = Image.new("L", (int(w) + 6, 24), 0)
        ImageDraw.Draw(mask).text((2, 17), s, font=fnt, fill=255, anchor="ls")
        self.img.paste(fill, (x0 - 2, y - 17), mask.point(TEXT_LUT))
        return (x0, y - 8, x0 + int(math.ceil(w)), y)  # cap height to baseline

    def curve(self, values, yfun, top, bot, color, width):
        """Anti-aliased polyline, clipped to its panel and broken at NaNs."""
        s = self.SS
        box = (self.L + 1, top + 1, self.R, bot)
        mask = Image.new("L", ((box[2] - box[0]) * s, (box[3] - box[1]) * s), 0)
        md = ImageDraw.Draw(mask)
        vals = np.asarray(values, float)
        pts = [(((x + 0.5) - box[0]) * s, ((yfun(v) + 0.5) - box[1]) * s) if np.isfinite(v) else None
               for x, v in zip(self.cx, vals)]
        run = []
        for p in pts + [None]:
            if p is None:
                if len(run) > 1:
                    md.line(run, fill=255, width=max(1, round(width * s)), joint="curve")
                run = []
            else:
                run.append(p)
        self.img.paste(color, box, mask.reduce(s))

    # ---- time axis
    def _calendar(self):
        """[(bar index, label, bold, major gridline)] tuned to the pixels per bar."""
        idx = self.df.index
        months = [i for i in range(1, self.n) if idx[i].month != idx[i - 1].month]
        span_months = max(1.0, (idx[-1] - idx[0]).days / 30.44)
        month_px = (self.R - self.L) / span_months
        weekly = month_px >= 80
        out = []
        for i in months:
            ts, year_start = idx[i], idx[i].month == 1
            if weekly:
                out.append((i, str(ts.year) if year_start else ts.strftime("%b"), True, True))
            elif month_px >= 26:
                out.append((i, str(ts.year) if year_start else ts.strftime("%b"), year_start, year_start))
            elif month_px >= 13:
                out.append((i, str(ts.year) if year_start else ts.strftime("%b")[0], year_start, year_start))
            elif year_start:
                out.append((i, str(ts.year), True, True))
            elif month_px * 3 >= 26 and ts.month in (4, 7, 10):
                out.append((i, ts.strftime("%b"), False, False))
        if weekly:
            taken = set(months)
            iso = [d.isocalendar()[:2] for d in idx]
            out += [(i, str(idx[i].day), False, False) for i in range(1, self.n)
                    if iso[i] != iso[i - 1] and i not in taken]
        return sorted(out)

    def draw_time_axis(self, marks):
        placed, gap = [], 1 if self.sp >= 3 else 3
        for want_bold in (True, False):  # bold month/year labels win any collision
            for i, label, bold, _ in marks:
                if bold != want_bold:
                    continue
                fnt = font("narrow-bold", 10.5) if bold else font("sans", 11)
                w = fnt.getlength(label)
                x = int(round(self.cx[i]))
                box = (x - w / 2, 0, x + w / 2, 1)
                if box[0] < self.L - 6 or box[2] > self.R + 6:
                    continue
                if any(overlaps(box, b, gap) for b in placed):
                    continue
                placed.append(box)
                for base in (801, 996):
                    self.report["axis_labels"].append(
                        self.text(x, base, label, fnt, anchor="ms"))
        labelled = {i for i, *_ in marks}
        for i in range(self.n):
            x = int(round(self.cx[i]))
            if i in labelled:
                rows = (791, 792, 802, 803, 986, 987)
            elif self.sp >= 3:
                rows = (791, 803, 986)
            else:
                continue
            for y in rows:
                self.img.putpixel((x, y), BORDER)

    # ---- grid / frame
    def draw_grid(self, marks, pticks):
        grid = Image.new("RGB", (W, H), WHITE)

        def rule(box, color):
            # multiply so crossings darken slightly, as a printed grid would
            layer = Image.new("RGB", (box[2] - box[0], box[3] - box[1]), color)
            grid.paste(ImageChops.multiply(grid.crop(box), layer), box)

        L, R = self.L, self.R
        for i, _, _, major in marks:
            x = int(round(self.cx[i]))
            for top, bot in ((RSI_TOP, RSI_BOT), (PX_TOP, PX_BOT), (MACD_TOP, MACD_BOT)):
                rule((x, top + 1, x + 1, bot), GRID_MAJOR if major else GRID)
        for v in range(0, 101, 10):
            y = int(round(self.y_rsi(v)))
            rule((L + 1, y, R, y + 1), GRID if v % 20 == 10 else GRID_MINOR)
        for v, _ in pticks:
            y = int(round(self.y_price(v)))
            if PX_TOP < y < PX_BOT:
                rule((L + 1, y, R, y + 1), GRID)
        for v in self.m_ticks:
            y = int(round(self.y_macd(v)))
            if MACD_TOP < y < MACD_BOT:
                rule((L + 1, y, R, y + 1), GRID)
        self.img.paste(ImageChops.multiply(self.img, grid))

    def draw_frame(self):
        d, L, R = self.d, self.L, self.R
        d.rectangle((L, HEAD_TOP, R, HEAD_BOT), outline=BORDER)
        d.rectangle((L, RSI_TOP, R, RSI_BOT), outline=BORDER)
        d.rectangle((L, PX_TOP, R, PX_BOT), outline=BORDER)
        d.rectangle((L, MACD_TOP, R, MACD_BOT), outline=BORDER)

    def right_axis(self, ticks, yfun, top, bot, tags, minor):
        """Tick labels (right-aligned column) that step aside for value tags."""
        f, x0 = font("sans", 11), self.R + 5
        boxes = self._place_tags(tags, top, bot)
        labels = [(v, fmt_tick(v, step)) for v, step in ticks]
        col = max([f.getlength(s) for _, s in labels], default=0)
        for v, s in labels:
            y = int(round(yfun(v)))
            if not top + 2 < y < bot - 2:
                continue
            self.d.line((self.R + 1, y, self.R + 2, y), fill=BORDER)
            if any(b[1] < y + 5 and y - 5 < b[3] for b in boxes):
                continue
            self.report["axis_labels"].append(self.text(x0 + col, y + 4, s, f, anchor="rs"))
        for v in minor:
            y = int(round(yfun(v)))
            if top < y < bot:
                self.d.line((self.R + 1, y, self.R + 1, y), fill=BORDER)
        self._draw_tags(tags, boxes)

    def _place_tags(self, tags, top, bot):
        if not tags:
            return []
        ys = spread([min(max(t["y"], top + 1), bot - 1) for t in tags],
                    [t.get("weight", 1) for t in tags], 13, top + 7, bot - 7)
        boxes = []
        for t, y in zip(tags, ys):
            y = int(round(y))
            fnt = font("sans-bold" if t.get("bold") else "sans", 11)
            boxes.append((self.R + 3, y - 6, self.R + 8 + int(math.ceil(fnt.getlength(t["text"]))), y + 5))
        return boxes

    def _draw_tags(self, tags, boxes):
        for t, b in zip(tags, boxes):
            tip = (self.R - 2, int(round(t["y"])))
            mid = (b[1] + b[3]) // 2
            color = t["color"]
            if abs(tip[1] - mid) > 6:  # displaced: leader line instead of a bent pointer
                self.d.line((tip, (b[0], mid)), fill=color)
            else:
                self.d.polygon((tip, (b[0], b[1]), (b[0], b[3])), fill=WHITE)
                self.d.line((tip, (b[0], b[1])), fill=color)
                self.d.line((tip, (b[0], b[3])), fill=color)
            self.d.rectangle(b, fill=WHITE, outline=color)
            if abs(tip[1] - mid) <= 6:
                self.d.line((b[0], b[1] + 1, b[0], b[3] - 1), fill=WHITE)
            fnt = font("sans-bold" if t.get("bold") else "sans", 11)
            self.text(b[0] + 3, b[3] - 1, t["text"], fnt)
            self.report["tags"].append({"text": t["text"], "box": b, "y": float(t["y"])})

    # ---- panels
    def draw_header(self):
        d, L, R, meta = self.d, self.L, self.R, self.meta
        lab, val = font("sans", 11), font("sans-bold", 12.5)
        x = self.text(L, 15, self.symbol, font("sans-bold", 14))[2] + 6
        if meta.get("name"):
            name = meta["name"]
            while font("sans", 12).getlength(name) > 640:
                name = name[:-2].rstrip() + "…" if not name.endswith("…") else name[:-3] + "…"
            x = self.text(x, 15, name, font("sans", 12))[2] + 6
        if meta.get("exchange"):
            self.text(x, 15, meta["exchange"], font("wide", 9), GREY_TEXT)
        self.text(R, 15, "Data: Yahoo Finance", font("sans", 10), (150, 150, 150), "rs")
        if meta.get("sector"):
            self.text(L + 3, 31, meta["sector"], lab)

        last, prev = self.last, float(self.last["Prev"])
        price = float(last["Close"])
        year = self.all.loc[self.all.index > self.all.index[-1] - pd.DateOffset(years=1)]
        hi52, lo52 = float(year["RawHigh"].max()), float(year["RawLow"].min())
        na = lambda v, f: f(v) if v is not None and np.isfinite(v) else "N/A"
        div, eps = meta.get("dividend"), meta.get("eps")
        pe = price / eps if eps and eps > 0 else None
        cols = [
            [("Open:", fmt_price(last["Open"])), ("High:", fmt_price(last["High"])),
             ("Low:", fmt_price(last["Low"])), ("Prev Close:", na(prev, fmt_price))],
            [("52wk High:", fmt_price(hi52)), ("52wk Low:", fmt_price(lo52)),
             ("Off High:", f"{(price / hi52 - 1) * 100:.1f}%"),
             ("Avg Vol (50):", fmt_big(self.all["Volume"].iloc[-50:].mean(), 1))],
        ]
        if meta.get("market_cap") or div or meta.get("beta"):
            rows = [("Mkt Cap:", na(meta.get("market_cap"), fmt_big)),
                    ("Fwd Dividend:", na(div, lambda v: f"{v:.2f}")),
                    ("Fwd Yield:", na(div, lambda v: f"{v / price * 100:.2f}%")),
                    ("Beta:", na(meta.get("beta"), lambda v: f"{v:.2f}"))]
            # "N/A" is information for a stock, noise for a coin or an index
            cols.append(rows if meta.get("kind") == "EQUITY" else [r for r in rows if r[1] != "N/A"])
        if eps is not None or meta.get("last_earnings") or meta.get("next_earnings"):
            iso = lambda v: v.isoformat() if v else "N/A"
            cols.append([("P/E:", na(pe, lambda v: f"{v:.2f}")), ("EPS:", na(eps, lambda v: f"{v:.2f}")),
                         ("Last Earnings:", iso(meta.get("last_earnings"))),
                         ("Next Earnings:", iso(meta.get("next_earnings")))])
        x = L + 3
        for rows in cols:
            width = max(lab.getlength(a) + val.getlength(b) for a, b in rows) + 6
            for k, (a, b) in enumerate(rows):
                y = 45 + k * 14
                self.text(x, y, a, lab)
                self.text(x + width, y, b, val, anchor="rs")
            x += int(width) + 34

        # Right-hand quote block
        stamp, r = self.df.index[-1], R - 13
        when = f"{stamp.strftime('%A')}  {stamp.day}-{stamp.strftime('%b-%Y')}"
        if meta.get("time"):
            when += f"  {meta['time']}"
        self.text(r, 31, when, lab, anchor="rs")
        chg = price - prev if np.isfinite(prev) else 0.0
        up = chg >= 0
        color = QUOTE_UP if up else QUOTE_DOWN
        rows = [("Chg:", f"{chg:+.{price_decimals(price)}f}"), ("Last:", fmt_price(price)),
                ("Volume:", fmt_volume(last["Volume"]))]
        width = max(lab.getlength(a) + val.getlength(b) for a, b in rows) + 6
        x = int(r - width)
        pct = chg / (price - chg) * 100
        self.text(r, 46, f"{pct:+.2f}%", font("sans-bold", 14), color, "rs")
        for i in range(12):  # triangle, drawn row by row so both edges stay symmetric
            half = (i if up else 11 - i) // 2
            d.line((x + 9 - half, 35 + i, x + 9 + half, 35 + i), fill=color)
        for k, (a, b) in enumerate(rows):
            y = 59 + k * 14
            self.text(x, y, a, lab)
            self.text(r, y, b, val, anchor="rs")

    def draw_rsi(self):
        L, R, rsi = self.L, self.R, self.df["RSI"].to_numpy()
        s = self.SS
        for level, color, sign in ((70, RSI_HIGH, 1), (30, RSI_LOW, -1)):
            box = (L + 1, RSI_TOP + 1, R, RSI_BOT)
            mask = Image.new("L", ((box[2] - box[0]) * s, (box[3] - box[1]) * s), 0)
            md = ImageDraw.Draw(mask)
            conv = lambda x, v: ((x + 0.5 - box[0]) * s, (self.y_rsi(v) + 0.5 - box[1]) * s)
            poly = []
            for i in range(self.n):
                v = rsi[i]
                if not np.isfinite(v):
                    continue
                if i and np.isfinite(rsi[i - 1]) and (v - level) * (rsi[i - 1] - level) < 0:
                    t = (level - rsi[i - 1]) / (v - rsi[i - 1])
                    poly.append(conv(self.cx[i - 1] + t * self.sp, level))
                inside = (v - level) * sign > 0
                if inside:
                    if not poly:
                        poly.append(conv(self.cx[i], level))
                    poly.append(conv(self.cx[i], v))
                if poly and (not inside or i == self.n - 1):
                    if inside:
                        poly.append(conv(self.cx[i], level))
                    if len(poly) > 2:
                        md.polygon(poly, fill=255)
                    poly = []
            self.img.paste(color, box, mask.reduce(s))
        for v in (30, 70):
            y = int(round(self.y_rsi(v)))
            self.d.line((L + 1, y, R - 1, y), fill=RSI_LINE)
        y50 = int(round(self.y_rsi(50)))
        for x in range(L + 1, R):  # dash-dot
            k = (x - L) % 16
            if k < 8 or k in (10, 11, 12):
                self.img.putpixel((x, y50), RSI_DASH_AA if k in (0, 7, 10, 12) else RSI_LINE)
        self.curve(rsi, self.y_rsi, RSI_TOP, RSI_BOT, BLACK, 1.0)
        cur = float(rsi[-1])
        tags = [] if not np.isfinite(cur) else [dict(text=f"{cur:.2f}", y=self.y_rsi(cur), color=BLACK)]
        self.right_axis([(v, 1) for v in (90, 70, 50, 30, 10)], self.y_rsi, RSI_TOP, RSI_BOT, tags,
                        range(0, 101, 10))
        txt = f"RSI(14) {cur:.2f}" if np.isfinite(cur) else "RSI(14)"
        fnt = font("wide", 11)
        self.d.rectangle((L + 1, RSI_TOP + 1, L + 18 + fnt.getlength(txt), RSI_TOP + 13), fill=WHITE)
        self.d.polygon(((L + 3, 102), (L + 6, 95), (L + 8, 99), (L + 10, 94), (L + 11, 102)),
                       fill=RSI_HIGH, outline=BLACK)
        self.text(L + 15, 102, txt, fnt)

    def _body(self, i):
        """Pixel columns of candle i: neighbours abut when tight, narrow when roomy."""
        x0, x1 = int(self.edge[i]), max(int(self.edge[i]), int(self.edge[i + 1]) - 1)
        if self.sp > 7:
            half = max(2, int(self.sp * 0.3))
            c = int(round(self.cx[i]))
            return c - half, c + half, c
        return x0, x1, x0 + (x1 - x0 + 1) // 2

    def draw_price(self, pticks):
        d, L, R, df = self.d, self.L, self.R, self.df
        arr = {c: df[c].to_numpy(float) for c in ("Open", "High", "Low", "Close", "Prev", "Volume")}
        up = ~(arr["Close"] < arr["Prev"])
        clip = lambda x: min(max(x, L + 1), R - 1)

        # Support / resistance sit under the candles so price action stays legible
        for levels, color in ((self.support, SUPPORT), (self.resistance, RESISTANCE)):
            for v in levels:
                y = int(round(self.y_price(v)))
                if PX_TOP + 1 < y < PX_BOT - 1:
                    for x in range(L + 2, R, 4):
                        d.rectangle((x, y - 1, min(x + 1, R - 1), y), fill=color)

        ys = {c: np.round(self.y_price(arr[c])).astype(int) for c in ("Open", "High", "Low", "Close")}
        for i in range(self.n):
            x0, x1, xm = self._body(i)
            x0, x1, xm = clip(x0), clip(x1), clip(xm)
            color = BLACK if up[i] else DOWN
            d.line((xm, ys["High"][i], xm, ys["Low"][i]), fill=color)
            top, bot = sorted((ys["Open"][i], ys["Close"][i]))
            hollow = arr["Close"][i] >= arr["Open"][i] and x1 - x0 >= 2 and bot - top >= 2
            d.rectangle((x0, top, x1, bot), fill=WHITE if hollow else color, outline=color)

        for p in sorted(self.mas, reverse=True):
            self.curve(df[f"MA{p}"], self.y_price, PX_TOP, PX_BOT, MA_COLORS[p], 1.3)

        self.draw_callouts()
        self.draw_level_pills()
        self.draw_price_legend()

        price = float(self.last["Close"])
        tags = [dict(text=fmt_price(price), y=self.y_price(price), color=BLACK, bold=True, weight=50)]
        for p in self.mas:
            v = float(self.last[f"MA{p}"])
            if self.p_lo < math.log(v) < self.p_hi:
                tags.append(dict(text=fmt_price(v), y=self.y_price(v), color=MA_COLORS[p]))
        minor = []
        for (a, _), (b, _) in zip(pticks, pticks[1:]):
            minor += [b + (a - b) * k / 5 for k in range(1, 5)]
        self.right_axis(pticks, self.y_price, PX_TOP, PX_BOT, tags, minor)
        self.draw_volume_axis()

    def draw_volume(self):
        if self.vol_max <= 0:
            return
        layer = Image.new("RGB", (W, H), WHITE)
        d = ImageDraw.Draw(layer)
        vol = self.df["Volume"].to_numpy(float)
        up = ~(self.df["Close"].to_numpy() < self.df["Prev"].to_numpy())
        for i in range(self.n):
            if vol[i] <= 0:
                continue
            c = VOL_UP if up[i] else VOL_DOWN
            x0, x1 = max(int(self.edge[i]), self.L + 1), min(int(self.edge[i + 1]), self.R - 1)
            y = int(round(self.y_vol(vol[i])))
            d.rectangle((x0, y, x1, PX_BOT), fill=c["fill"], outline=c["edge"])
            if x1 - x0 >= 2:
                d.line((x0 + 1, y, x1 - 1, y), fill=c["top"])
        self.img.paste(ImageChops.multiply(self.img, layer))

    def draw_volume_axis(self):
        if self.vol_max <= 0:
            return
        f = font("sans", 11)
        for v in self.vol_ticks:
            y = int(round(self.y_vol(v)))
            self.d.line((self.L - 2, y, self.L - 1, y), fill=BORDER)
            self.report["axis_labels"].append(
                self.text(self.L - 3, y + 4, fmt_vol_tick(v), f, anchor="rs"))

    def draw_price_legend(self):
        L = self.L
        for k, (icon, txt, color, fnt) in enumerate(self.legend):
            y = PX_TOP + 11 + 11 * k
            self.d.rectangle((L + 1, y - 10 if k else PX_TOP + 1, L + 18 + fnt.getlength(txt), y + 3),
                             fill=WHITE)
            if icon == "candle":
                for x, fill in ((L + 3, WHITE), (L + 6, BLACK), (L + 9, WHITE)):
                    self.d.line((x + 1, y - 8, x + 1, y), fill=BLACK)
                    self.d.rectangle((x, y - 6, x + 2, y - 2), fill=fill, outline=BLACK)
            elif icon == "line":
                self.d.rectangle((L + 3, y - 4, L + 11, y - 3), fill=color)
            else:
                for x, h in ((L + 3, 5), (L + 6, 8), (L + 9, 6)):
                    self.d.rectangle((x, y - h, x + 2, y), fill=VOL_UP["edge"], outline=color)
            self.text(L + 15, y, txt, fnt, color)

    def draw_callouts(self):
        """Swing high/low price pills. The thresholds were fitted against the labels printed
        on archived StockCharts references (GOOG, HIMS, TTWO)."""
        df = self.df
        high, low = df["High"].to_numpy(float), df["Low"].to_numpy(float)
        if self.n < 5:
            return
        threshold = min(0.06, max(0.02, 0.12 * math.log(high.max() / low.min())))
        reach = max(1, round(14 / self.sp))
        fnt = font("narrow", 10)
        yh, yl = self.y_price(high), self.y_price(low)
        extremes = {(int(high.argmax()), True), (int(low.argmin()), False)}
        swings = {}
        for i, up, prom in find_swings(high, low, threshold):
            a, b = max(0, i - reach), i + reach + 1
            is_local = high[i] >= high[a:b].max() if up else low[i] <= low[a:b].min()
            if is_local and i < self.n - 2:  # the newest bars have not confirmed a swing yet
                swings[i, up] = prom
        for key in extremes:
            swings[key] = math.inf
        placed = []
        for (i, is_high), prom in sorted(swings.items(), key=lambda kv: -kv[1]):
            value = high[i] if is_high else low[i]
            txt = fmt_callout(value)
            w = int(math.ceil(fnt.getlength(txt))) + 5
            x, tip = int(round(self.cx[i])), int(round((yh if is_high else yl)[i]))
            x = self._body(i)[2]
            x0 = min(max(x - w // 2, self.L + 2), self.R - 2 - w)
            box = (x0, tip - 16, x0 + w, tip - 5) if is_high else (x0, tip + 5, x0 + w, tip + 16)
            if box[1] <= PX_TOP or box[3] >= PX_BOT or overlaps(box, self.legend_box, 1):
                continue
            if any(overlaps(box, b, 2) for b in placed):
                continue
            # Skip minor swings whose box would sit on top of neighbouring candles
            near = np.abs(self.cx - (x0 + w / 2)) <= w / 2
            covered = np.minimum(yl[near], box[3]) - np.maximum(yh[near], box[1])
            if prom is not math.inf and np.mean(np.clip(covered, 0, None)) > 0.35 * (box[3] - box[1]):
                continue
            placed.append(box)
            self.report["callouts"].append({"value": round(float(value), 4), "high": is_high,
                                            "date": str(df.index[i].date()), "box": box})
            self.d.rectangle(box, fill=WHITE, outline=GRID_MAJOR)
            base, step = (box[3], 1) if is_high else (box[1], -1)
            half = 4
            px = min(max(x, box[0] + half + 1), box[2] - half - 1)
            tipy = base + step * 4
            self.d.polygon(((px - half, base), (px + half, base), (x, tipy)), fill=WHITE)
            self.d.line((px - half, base, x, tipy), fill=GRID_MAJOR)
            self.d.line((px + half, base, x, tipy), fill=GRID_MAJOR)
            self.text(box[0] + w / 2 + 0.5, box[3] - 2, txt, fnt, anchor="ms")

    def draw_level_pills(self):
        """Label each S/R line on the line itself.

        In the right gutter, clustered levels get pushed apart until a tag sits beside the
        wrong line. Here a pill only ever slides sideways, into the clear spot nearest an edge.
        """
        df, fnt = self.df, font("sans-bold", 10.5)
        top, bot = self.y_price(df["High"].to_numpy(float)), self.y_price(df["Low"].to_numpy(float))
        curves = [self.y_price(df[f"MA{p}"].to_numpy(float)) for p in self.mas]
        blocked = [self.legend_box] + [c["box"] for c in self.report["callouts"]]
        for levels, color in ((self.resistance, RESISTANCE), (self.support, SUPPORT)):
            for v in levels:
                y = int(round(self.y_price(v)))
                if not PX_TOP + 6 < y < PX_BOT - 6:
                    continue
                txt = fmt_level(v)
                w = int(math.ceil(fnt.getlength(txt))) + 6

                def cost(x):
                    box = (x, y - 6, x + w, y + 5)
                    near = (self.cx > x - 3) & (self.cx < x + w + 3)
                    hits = np.sum((top[near] < box[3] + 2) & (bot[near] > box[1] - 2))
                    hits += sum(np.sum(np.abs(c[near] - y) < 7) for c in curves)
                    return hits + 1000 * sum(overlaps(box, b, 2) for b in blocked)

                left, right = self.L + 4, self.R - 4 - w
                spots = [x for k in range(0, (right - left) // 2, 3) for x in (right - k, left + k)]
                x = next((x for x in spots if cost(x) == 0), None)
                if x is None:
                    x = min(spots, key=cost)
                box = (x, y - 6, x + w, y + 5)
                blocked.append(box)
                self.report["levels"].append({"value": v, "box": box, "y": y})
                self.d.rectangle(box, fill=color)
                self.text(x + 3, y + 4, txt, fnt, WHITE)

    def draw_macd(self):
        d, L, R, df = self.d, self.L, self.R, self.df
        zero = int(round(self.y_macd(0)))
        for i, h in enumerate(df["HIST"].to_numpy(float)):
            if not np.isfinite(h):
                continue
            y = int(round(self.y_macd(h)))
            x0, x1 = max(int(self.edge[i]), L + 1), min(int(self.edge[i + 1]), R - 1)
            if y == zero:
                d.line((x0, zero, x1, zero), fill=HIST_EDGE)
                continue
            d.rectangle((x0, min(y, zero), x1, max(y, zero)), fill=HIST_FILL, outline=HIST_EDGE)
            if x1 - x0 >= 2:
                d.line((x0 + 1, zero, x1 - 1, zero), fill=HIST_FILL)
        self.curve(df["SIG"], self.y_macd, MACD_TOP, MACD_BOT, SIGNAL, 1.2)
        self.curve(df["MACD"], self.y_macd, MACD_TOP, MACD_BOT, BLACK, 1.75)
        price = float(self.last["Close"])
        vals = [fmt_macd(float(self.last[c]), price) for c in ("MACD", "SIG", "HIST")]
        tags = [dict(text=t, y=self.y_macd(float(self.last[c])), color=col, weight=wt)
                for t, c, col, wt in zip(vals, ("MACD", "SIG", "HIST"), (BLACK, SIGNAL, HIST_EDGE), (3, 2, 1))]
        self.right_axis([(v, self.m_step) for v in self.m_ticks], self.y_macd, MACD_TOP, MACD_BOT, tags,
                        [v + self.m_step / 2 for v in self.m_ticks])
        fnt = font("wide", 11)
        parts = [("MACD(12,26,9) " + vals[0], BLACK), (", " + vals[1], SIGNAL), (", " + vals[2], HIST_TEXT)]
        total = sum(fnt.getlength(t) for t, _ in parts)
        d.rectangle((L + 1, MACD_TOP + 1, L + 18 + total, MACD_TOP + 14), fill=WHITE)
        d.rectangle((L + 3, 811, L + 11, 812), fill=BLACK)
        x = L + 15
        for t, col in parts:
            self.text(x, 815, t, fnt, col)
            x += fnt.getlength(t)

    def render(self):
        marks = self._calendar()
        pticks = log_ticks(math.exp(self.p_lo), math.exp(self.p_hi),
                           (PX_BOT - PX_TOP) / (self.p_hi - self.p_lo))
        self.draw_volume()
        self.draw_grid(marks, pticks)
        self.draw_frame()
        self.draw_header()
        self.draw_rsi()
        self.draw_price(pticks)
        self.draw_macd()
        self.draw_time_axis(marks)
        return self.img


# --------------------------------------------------------------------------- entry points
STYLES = {"default": (50, 200), "10dma": (10, 50, 200)}


def render_frame(raw_adjusted, window_start, symbol, meta=None, support=(), resistance=(),
                 style="default"):
    """Render adjusted OHLCV (warmup included). Returns (image, chart)."""
    df = add_indicators(raw_adjusted, STYLES[style])
    n = int((df.index >= pd.Timestamp(window_start)).sum())
    if n < 2:
        raise ValueError(f"Only {n} trading day(s) of data in the requested window")
    chart = Chart(df, n, symbol, meta or {}, sorted(support), sorted(resistance), STYLES[style])
    return chart.render(), chart


def render_ticker(ticker, yr=1, mn=0, support=(), resistance=(), style="default", as_of=None,
                  out=None):
    symbol = resolve_symbol(ticker)
    anchor = as_of or date.today()
    start = (pd.Timestamp(anchor) - pd.DateOffset(years=yr, months=mn)).date()
    df = fetch_history(symbol, start - timedelta(days=WARMUP_DAYS), as_of)
    if df.empty:
        raise ValueError(f'No price data for "{symbol}"')
    last_date = df.index[-1].date()
    if (anchor - last_date).days > 0:  # weekend / holiday: measure the window from the last bar
        start = (df.index[-1] - pd.DateOffset(years=yr, months=mn)).date()
    meta = fetch_meta(symbol, last_date, float(df["Close"].iloc[-1]),
                      as_of is None and last_date == date.today())
    img, chart = render_frame(df, start, symbol, meta, support, resistance, style)
    view = f"{mn}mo" if yr == 0 else f"{yr}yr"
    out = Path(out) if out else Path(tempfile.gettempdir()) / f"chart-{symbol}-{view}-{style}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG", optimize=True)
    last = chart.last
    return {
        "ok": True, "path": str(out), "size": out.stat().st_size, "symbol": symbol,
        "date": str(last_date), "bars": chart.n, "close": round(float(last["Close"]), 6),
        "rsi14": round(float(last["RSI"]), 4),
        "ma": {str(p): round(float(last[f"MA{p}"]), 4) for p in chart.mas},
        "macd": [round(float(last[c]), 5) for c in ("MACD", "SIG", "HIST")],
        "callouts": [c["value"] for c in sorted(chart.report["callouts"], key=lambda c: c["date"])],
    }


def _levels(text):
    vals = [float(x.replace("$", "")) for x in text.split(",") if x.strip()]
    if any(not (v > 0 and math.isfinite(v)) for v in vals):
        raise argparse.ArgumentTypeError("price levels must be positive numbers")
    return vals


def main(argv=None):
    ap = argparse.ArgumentParser(description="Render a daily stock chart PNG from Yahoo Finance data.")
    ap.add_argument("ticker")
    ap.add_argument("--yr", type=int, default=None, help="years of history (default 1)")
    ap.add_argument("--mn", type=int, default=0, help="extra months; alone, a sub-year view")
    ap.add_argument("--support", type=_levels, default=[], metavar="P,P")
    ap.add_argument("--resistance", type=_levels, default=[], metavar="P,P")
    ap.add_argument("--style", choices=sorted(STYLES), default="default")
    ap.add_argument("--as-of", type=date.fromisoformat, default=None, metavar="YYYY-MM-DD")
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    a = ap.parse_args(argv)
    yr = a.yr if a.yr is not None else (0 if a.mn else 1)
    if yr < 0 or a.mn < 0 or yr + a.mn == 0:
        ap.error("the window must be at least one month")
    try:
        res = render_ticker(a.ticker, yr, a.mn, a.support, a.resistance, a.style, a.as_of, a.out)
    except Exception as e:
        if a.json:
            print(json.dumps({"ok": False, "error": str(e)}))
        print(f"ERR  {e}", file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps(res))
    else:
        print(f"OK   {res['path']}  ({res['size'] / 1024:.1f}KB, {res['bars']} bars through {res['date']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
