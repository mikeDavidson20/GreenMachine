import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf
from apscheduler.schedulers.background import BackgroundScheduler
from flask import Flask, jsonify, render_template, request
from ta.momentum import RSIIndicator

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "market_cache.db"
WATCHLIST = os.getenv("WATCHLIST", "AAPL,MSFT,NVDA,AMZN,GOOGL,META,TSLA,AMD,SPY,QQQ").split(",")

app = Flask(__name__)
_db_ready = False


def ensure_ready():
    global _db_ready
    if _db_ready:
        return
    init_db()
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT COUNT(*) FROM screener_cache").fetchone()
    if row and row[0] == 0:
        refresh_cache()
    _db_ready = True


@app.before_request
def bootstrap():
    ensure_ready()


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS screener_cache (
                symbol TEXT PRIMARY KEY,
                price REAL,
                rsi REAL,
                pe REAL,
                ps REAL,
                market_cap REAL,
                day_pct REAL,
                week_pct REAL,
                month_pct REAL,
                year_pct REAL,
                sentiment TEXT,
                buy_zone_low REAL,
                buy_zone_high REAL,
                updated_at TEXT
            )
            """
        )


def calc_sentiment(day_pct: float, rsi: float | None) -> str:
    if rsi is None:
        return "Neutral"
    if day_pct > 1 and rsi < 65:
        return "Bullish"
    if day_pct < -1 or rsi > 75:
        return "Bearish"
    return "Neutral"


def load_quote(symbol: str) -> dict | None:
    ticker = yf.Ticker(symbol)
    hist = ticker.history(period="1y", interval="1d")
    if hist.empty:
        return None

    close = hist["Close"].dropna()
    current = float(close.iloc[-1])
    day_pct = float((close.iloc[-1] / close.iloc[-2] - 1) * 100) if len(close) > 1 else 0.0
    week_pct = float((close.iloc[-1] / close.iloc[-6] - 1) * 100) if len(close) > 6 else 0.0
    month_pct = float((close.iloc[-1] / close.iloc[-22] - 1) * 100) if len(close) > 22 else 0.0
    year_pct = float((close.iloc[-1] / close.iloc[0] - 1) * 100)

    rsi = None
    if len(close) > 14:
        rsi = float(RSIIndicator(close, window=14).rsi().iloc[-1])

    info = ticker.fast_info
    pe = info.get("trailing_pe")
    market_cap = info.get("market_cap")

    fin = ticker.get_info()
    ps = fin.get("priceToSalesTrailing12Months")

    ma20 = close.rolling(20).mean().iloc[-1]
    ma50 = close.rolling(50).mean().iloc[-1] if len(close) > 50 else ma20

    buy_zone_low = float(min(ma20, ma50) * 0.98)
    buy_zone_high = float(min(ma20, ma50) * 1.02)
    sentiment = calc_sentiment(day_pct, rsi)

    return {
        "symbol": symbol,
        "price": current,
        "rsi": rsi,
        "pe": pe,
        "ps": ps,
        "market_cap": market_cap,
        "day_pct": day_pct,
        "week_pct": week_pct,
        "month_pct": month_pct,
        "year_pct": year_pct,
        "sentiment": sentiment,
        "buy_zone_low": buy_zone_low,
        "buy_zone_high": buy_zone_high,
        "updated_at": datetime.utcnow().isoformat(),
    }


def refresh_cache():
    rows = []
    for symbol in WATCHLIST:
        data = load_quote(symbol.strip().upper())
        if data:
            rows.append(data)

    with sqlite3.connect(DB_PATH) as conn:
        for row in rows:
            conn.execute(
                """
                INSERT INTO screener_cache
                (symbol, price, rsi, pe, ps, market_cap, day_pct, week_pct, month_pct, year_pct, sentiment, buy_zone_low, buy_zone_high, updated_at)
                VALUES (:symbol, :price, :rsi, :pe, :ps, :market_cap, :day_pct, :week_pct, :month_pct, :year_pct, :sentiment, :buy_zone_low, :buy_zone_high, :updated_at)
                ON CONFLICT(symbol) DO UPDATE SET
                price=excluded.price,
                rsi=excluded.rsi,
                pe=excluded.pe,
                ps=excluded.ps,
                market_cap=excluded.market_cap,
                day_pct=excluded.day_pct,
                week_pct=excluded.week_pct,
                month_pct=excluded.month_pct,
                year_pct=excluded.year_pct,
                sentiment=excluded.sentiment,
                buy_zone_low=excluded.buy_zone_low,
                buy_zone_high=excluded.buy_zone_high,
                updated_at=excluded.updated_at
                """,
                row,
            )
        conn.commit()


def query_screener(filters):
    query = "SELECT * FROM screener_cache WHERE 1=1"
    params = {}
    for col in ["price", "rsi", "pe", "ps", "market_cap"]:
        min_key = f"{col}_min"
        max_key = f"{col}_max"
        if filters.get(min_key):
            query += f" AND {col} >= :{min_key}"
            params[min_key] = float(filters[min_key])
        if filters.get(max_key):
            query += f" AND {col} <= :{max_key}"
            params[max_key] = float(filters[max_key])

    sort_by = filters.get("sort_by", "day_pct")
    if sort_by not in {"day_pct", "week_pct", "month_pct", "year_pct"}:
        sort_by = "day_pct"
    query += f" ORDER BY {sort_by} DESC"

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]


def fetch_news(symbol: str | None = None):
    if symbol:
        url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={symbol}&region=US&lang=en-US"
    else:
        url = "https://feeds.finance.yahoo.com/rss/2.0/headline?s=^GSPC,^IXIC,^DJI&region=US&lang=en-US"
    try:
        resp = requests.get(url, timeout=8)
        resp.raise_for_status()
        return resp.text
    except requests.RequestException:
        return ""


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/screener")
def api_screener():
    data = query_screener(request.args)
    return jsonify(data)


@app.route("/api/stock/<symbol>")
def api_stock(symbol):
    symbol = symbol.upper()
    data = load_quote(symbol)
    if not data:
        return jsonify({"error": "No data"}), 404
    hist = yf.Ticker(symbol).history(period="6mo", interval="1d")["Close"].dropna()
    data["chart"] = [{"date": idx.strftime("%Y-%m-%d"), "close": float(v)} for idx, v in hist.items()]
    data["news_rss"] = fetch_news(symbol)
    return jsonify(data)


@app.route("/api/market-news")
def api_market_news():
    return jsonify({"news_rss": fetch_news()})


if __name__ == "__main__":
    init_db()
    refresh_cache()
    scheduler = BackgroundScheduler()
    scheduler.add_job(refresh_cache, "interval", hours=6)
    scheduler.start()
    app.run(debug=True)
