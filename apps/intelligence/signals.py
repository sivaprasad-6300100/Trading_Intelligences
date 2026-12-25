"""Simple trend rules. They are not proven predictions or buy advice."""


def classify(v):
    if v["sma50"] is None or v["signal"] is None or v["rsi"] is None:
        if v["note"]:
            return "No Trade", "Big price jump, not enough days after it"
        return "No Trade", f"Not enough data: {v['days']} of 50 days"
    close, fast, slow, rsi = v["close"], v["sma20"], v["sma50"], v["rsi"]
    up = v["macd"] > v["signal"]
    down = v["macd"] < v["signal"]
    if close > fast > slow and up:
        if rsi >= 70:
            return "No Trade", f"Uptrend, but RSI {rsi} is very high"
        return "Bullish", f"Price above SMA 20 above SMA 50, MACD above Signal, RSI {rsi}"
    if close < fast < slow and down:
        if rsi <= 30:
            return "No Trade", f"Downtrend, but RSI {rsi} is very low"
        return "Bearish", f"Price below SMA 20 below SMA 50, MACD below Signal, RSI {rsi}"
    if abs(fast / slow - 1) < 0.02 and 40 <= rsi <= 60:
        return "Sideways", f"SMA 20 and SMA 50 are close, RSI {rsi}"
    return "No Trade", "The indicators disagree"
