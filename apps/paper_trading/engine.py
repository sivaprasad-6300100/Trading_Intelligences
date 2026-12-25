from apps.indicators.calc import JUMP

COST = 0.0025  # assumed round-trip cost, not your actual charges


def check_exit(trade):
    """Close an open trade if a later day hit its stop or target."""
    previous = float(trade.entry)
    for day in trade.instrument.prices.filter(date__gt=trade.entry_date).order_by("date"):
        o, h, l, c = (float(x) for x in (day.open, day.high, day.low, day.close))
        if abs(c / previous - 1) > JUMP:
            return "Check for split"  # left open for you to check
        previous = c
        stop, target = float(trade.stop), float(trade.target)
        # If both were hit on one day, assume the stop came first.
        if o <= stop or l <= stop:
            close(trade, day.date, min(o, stop), "Stop-loss hit")
        elif o >= target or h >= target:
            close(trade, day.date, max(o, target), "Target hit")
        else:
            continue
        break
    return trade.status


def close(trade, date, price, status):
    trade.exit_date, trade.exit_price, trade.status = date, round(price, 4), status
    trade.save()


def profit(trade, price):
    entry = float(trade.entry)
    return round(trade.quantity * (price - entry - entry * COST), 2)
