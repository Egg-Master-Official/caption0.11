# Order to Luck — Live FastAPI + WebSocket Backend

Real-time F&O Order Block, Liquidity Score, and 1-Click Trade Plan backend starter.

## Quick Start (Local)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

## Endpoints
- `GET /api/health` — Server & broker provider status
- `GET /api/stocks` — Ranked Bullish/Bearish/Choppy F&O snapshot with Order Block zones
- `POST /api/trade-plan` — Auto-calculates Entry, Stop Loss, Target, R:R, and Qty
- `WS /ws/live` — Pushes live board updates every 1.5 seconds to the frontend

## Connecting Real NSE Broker Feeds
Open `main.py` and replace the `fetch_broker_ticks()` body with your broker's WebSocket client (`KiteTicker` for Zerodha, `DhanFeed` for DhanHQ, or `MarketDataStreamer` for Upstox), then set `BROKER_PROVIDER`, `BROKER_API_KEY`, and `BROKER_ACCESS_TOKEN` in `.env`.

## Recommended Production Hosting
- Deploy on a **Mumbai** VPS (AWS Lightsail, DigitalOcean, or Render/Railway) for lowest latency to Indian broker servers.
- Add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env` to enable instant Order Block alerts.
