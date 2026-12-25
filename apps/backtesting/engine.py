
"""Replay the signal rules on past prices. Buy/sell at the next day's open."""
from apps.indicators.calc import JUMP, summarise
from apps.intelligence.signals import classify

HOLD = 5      # trading days
COST = 0.25   # assumed % per trade for charges and slippage


def trades(rows):
    """rows: (date, open, high, low, close), oldest first, one stock."""
    bars = [(r[2], r[3], r[4]) for r in rows]
    i = 49  # the rules need 50 days
    while i + HOLD < len(rows):
        signal, _ = classify(summarise(bars[:i + 1]))  # only data known that day
        window = rows[i:i + HOLD + 1]
        jumped = any(abs(b[4] / a[4] - 1) > JUMP for a, b in zip(window, window[1:]))
        if signal in ("Bullish", "Bearish") and not jumped:
            move = (rows[i + HOLD][4] / rows[i + 1][1] - 1) * 100
            yield signal, (move if signal == "Bullish" else -move) - COST
            i += HOLD  # no overlapping trades in the same stock
        else:
            i += 1


def report(results):
    out = []
    for name in ("Bullish", "Bearish"):
        r = [x for s, x in results if s == name]
        out.append({"run": name, "horizon": f"{HOLD} days", "trades": len(r),
                    "win": round(100 * sum(x > 0 for x in r) / len(r), 1) if r else None,
                    "average": round(sum(r) / len(r), 2) if r else None,
                    "worst": round(min(r), 2) if r else None})
    return out
