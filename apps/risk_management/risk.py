"""Position sizing for buy (long) trades only."""
import os

CAPITAL = float(os.getenv("PAPER_CAPITAL", "100000"))
RISK_PERCENT = float(os.getenv("PAPER_RISK_PERCENT", "1"))
MAX_STOCK_PERCENT = 20  # most money in one stock
ATR_MULTIPLE = 2
REWARD = 2  # target is this many times the risk


def plan(entry, atr=None, stop=None, cash=CAPITAL):
    if stop is None:
        if not atr:
            raise ValueError("Not enough data for ATR. Type a stop-loss price.")
        stop = entry - ATR_MULTIPLE * atr
    if not 0 < stop < entry:
        raise ValueError(f"Stop-loss must be above 0 and below {entry}.")
    per_share = entry - stop
    qty = int(min(CAPITAL * RISK_PERCENT / 100 / per_share,
                  CAPITAL * MAX_STOCK_PERCENT / 100 / entry,
                  max(cash, 0) / entry))
    if qty < 1:
        raise ValueError("Quantity is 0: too expensive for your risk limit or cash.")
    return {"entry": round(entry, 2), "stop": round(stop, 2),
            "target": round(entry + REWARD * per_share, 2), "quantity": qty,
            "cost": round(qty * entry, 2), "max_loss": round(qty * per_share, 2)}
