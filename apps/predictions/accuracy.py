"""Replay the signal rules on past days and compare them with all stocks."""
from apps.indicators.calc import JUMP, summarise
from apps.intelligence.signals import classify

AFTER = 5         # trading days, same as saved predictions
SIDEWAYS = 2      # "Sideways" is right if the move stays within this %
MIN_SIGNALS = 100
MIN_DATES = 20

RIGHT = {"Bullish": lambda c: c > 0, "Bearish": lambda c: c < 0,
         "Sideways": lambda c: abs(c) <= SIDEWAYS}


def samples(rows):
    """rows: (date, high, low, close) for one stock. Yields (date, signal, change %)."""
    bars = [r[1:] for r in rows]
    for i in range(49, len(rows) - AFTER, AFTER):  # periods do not overlap
        window = [r[3] for r in rows[i:i + AFTER + 1]]
        if any(abs(b / a - 1) > JUMP for a, b in zip(window, window[1:])):
            continue
        signal, _ = classify(summarise(bars[:i + 1]))  # only data known that day
        yield rows[i][0], signal, (window[-1] / window[0] - 1) * 100


def report(found):
    out = []
    for name, right in RIGHT.items():
        mine = [(d, c) for d, s, c in found if s == name]
        row = {"signal": name, "count": len(mine), "dates": len({d for d, _ in mine}),
               "right": None, "normal": None, "change": None, "verdict": "No signals yet"}
        if mine:
            # "normal": how often the same thing happened for any stock on those dates
            by_date = {}
            for d, _, c in found:
                by_date.setdefault(d, []).append(right(c))
            normal = 100 * sum(sum(by_date[d]) / len(by_date[d]) for d, _ in mine) / len(mine)
            hit = 100 * sum(right(c) for _, c in mine) / len(mine)
            row.update(right=round(hit, 1), normal=round(normal, 1),
                       change=round(sum(c for _, c in mine) / len(mine), 2))
            if row["count"] < MIN_SIGNALS or row["dates"] < MIN_DATES:
                row["verdict"] = "Too few to judge"
            elif hit - normal >= 3:
                row["verdict"] = "Better than normal in this test"
            else:
                row["verdict"] = "No clear advantage"
        out.append(row)
    return out
