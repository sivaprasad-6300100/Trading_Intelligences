"""Daily indicators. Each list is ordered oldest to newest."""

JUMP = 0.30  # a bigger one-day change is treated as a possible split or bonus


def sma(values, n):
    return sum(values[-n:]) / n if len(values) >= n else None


def ema_series(values, n):
    if len(values) < n:
        return []
    out = [sum(values[:n]) / n]
    k = 2 / (n + 1)
    for v in values[n:]:
        out.append(out[-1] + k * (v - out[-1]))
    return out


def wilder(values, n):
    if len(values) < n:
        return None
    avg = sum(values[:n]) / n
    for v in values[n:]:
        avg = (avg * (n - 1) + v) / n
    return avg


def rsi(closes, n=14):
    changes = [b - a for a, b in zip(closes, closes[1:])]
    gain = wilder([max(c, 0) for c in changes], n)
    loss = wilder([max(-c, 0) for c in changes], n)
    if gain is None:
        return None
    if loss == 0:
        return 100.0 if gain else 50.0
    return 100 - 100 / (1 + gain / loss)


def macd(closes):
    slow = ema_series(closes, 26)
    if not slow:
        return None, None
    fast = ema_series(closes, 12)[-len(slow):]
    line = [f - s for f, s in zip(fast, slow)]
    signal = ema_series(line, 9)
    return line[-1], signal[-1] if signal else None


def atr(highs, lows, closes, n=14):
    ranges = [max(h - l, abs(h - p), abs(l - p))
              for h, l, p in zip(highs[1:], lows[1:], closes)]
    return wilder(ranges, n)


def summarise(rows):
    """rows: (high, low, close) tuples. History before a big jump is ignored."""
    start = 0
    for i in range(1, len(rows)):
        if abs(rows[i][2] / rows[i - 1][2] - 1) > JUMP:
            start = i
    used = rows[start:]
    highs, lows, closes = (list(x) for x in zip(*used))
    line, signal = macd(closes)
    values = {"close": closes[-1], "sma20": sma(closes, 20), "sma50": sma(closes, 50),
              "rsi": rsi(closes), "macd": line, "signal": signal,
              "atr": atr(highs, lows, closes)}
    values = {k: None if v is None else round(v, 2) for k, v in values.items()}
    values["days"] = len(used)
    values["note"] = "Big price jump: older days ignored" if start else ""
    return values
