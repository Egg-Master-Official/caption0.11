import asyncio
import os
import random
from datetime import datetime
from typing import Dict, List, Optional

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()

app = FastAPI(
    title="Order to Luck — Live F&O Order Block & Liquidity Engine",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BROKER_PROVIDER = os.getenv("BROKER_PROVIDER", "simulated").lower()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")


class TradePlanRequest(BaseModel):
    symbol: str
    capital: float = 100000.0
    risk_pct: float = 1.0


class StockSnapshot(BaseModel):
    id: str
    sector: str
    price: float
    chg: float
    oi_chg: float
    liq_score: int
    strength: int
    ob_low: float
    ob_high: float
    res: float
    sup: float
    liq_lvl: float
    bias: str


# Initial F&O Universe (replace/extend with full 200+ NSE F&O instrument list)
UNIVERSE: Dict[str, dict] = {
    "SBIN": {"sector": "PSU Bank", "price": 842.35, "chg": 2.84, "oi_chg": 14.2},
    "AXISBANK": {"sector": "Private Bank", "price": 1184.50, "chg": 2.31, "oi_chg": 11.8},
    "TITAN": {"sector": "Consumer", "price": 3492.80, "chg": 2.06, "oi_chg": 9.4},
    "TATAMOTORS": {"sector": "Auto", "price": 964.20, "chg": 1.92, "oi_chg": 12.6},
    "HDFCBANK": {"sector": "Private Bank", "price": 1742.10, "chg": 1.48, "oi_chg": 7.9},
    "RELIANCE": {"sector": "Energy", "price": 1324.65, "chg": 1.35, "oi_chg": 6.5},
    "INFY": {"sector": "IT", "price": 1824.40, "chg": -2.47, "oi_chg": 15.6},
    "WIPRO": {"sector": "IT", "price": 546.80, "chg": -1.88, "oi_chg": 10.9},
    "HCLTECH": {"sector": "IT", "price": 1794.15, "chg": -1.64, "oi_chg": 9.2},
    "ADANIENT": {"sector": "Metals/Congl", "price": 2486.00, "chg": -2.12, "oi_chg": 13.1},
    "ITC": {"sector": "FMCG", "price": 478.20, "chg": 0.14, "oi_chg": 1.1},
    "NTPC": {"sector": "Power", "price": 372.45, "chg": 0.22, "oi_chg": 1.4},
}


def compute_order_block_metrics(symbol: str, raw: dict) -> StockSnapshot:
    price = float(raw["price"])
    chg = float(raw["chg"])
    oi_chg = float(raw["oi_chg"])

    # Choppy filter: low momentum + low OI change -> score 0
    is_choppy = abs(chg) < 0.35 and oi_chg < 2.0
    is_bull = chg >= 0
    bias = "choppy" if is_choppy else ("bullish" if is_bull else "bearish")

    liq_score = 0 if is_choppy else min(99, int(55 + abs(chg) * 9 + oi_chg * 1.1))
    strength = 18 if is_choppy else min(98, int(52 + abs(chg) * 11))

    ob_low = round(price * (0.992 if is_bull else 1.003), 2)
    ob_high = round(price * (0.996 if is_bull else 1.008), 2)
    res = round(price * (1.012 if is_bull else 1.015), 2)
    sup = round(price * (0.988 if is_bull else 0.985), 2)
    liq_lvl = round(price * (0.984 if is_bull else 1.016), 2)

    return StockSnapshot(
        id=symbol,
        sector=raw["sector"],
        price=round(price, 2),
        chg=round(chg, 2),
        oi_chg=round(oi_chg, 1),
        liq_score=liq_score,
        strength=strength,
        ob_low=ob_low,
        ob_high=ob_high,
        res=res,
        sup=sup,
        liq_lvl=liq_lvl,
        bias=bias,
    )


async def send_telegram_alert(message: str) -> None:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": message})
    except Exception:
        pass


async def fetch_broker_ticks() -> None:
    """
    Replace the simulated tick block below with your broker's WebSocket/REST feed:
    - Zerodha Kite Connect: KiteTicker(api_key, access_token)
    - DhanHQ: dhanhq.marketfeed.DhanFeed(...)
    - Upstox: upstox_client.MarketDataStreamer(...)
    """
    if BROKER_PROVIDER == "simulated":
        for sym, data in UNIVERSE.items():
            delta = (random.random() - 0.49) * 0.18
            data["price"] = round(data["price"] * (1 + delta / 100), 2)
            data["chg"] = round(data["chg"] + delta, 2)
    else:
        # Hook for live broker adapter when BROKER_PROVIDER != 'simulated'
        pass


def build_board_payload() -> dict:
    snapshots = [compute_order_block_metrics(sym, d) for sym, d in UNIVERSE.items()]
    bulls = [s for s in snapshots if s.bias == "bullish"]
    bears = [s for s in snapshots if s.bias == "bearish"]
    choppy = [s for s in snapshots if s.bias == "choppy"]

    return {
        "timestamp": datetime.now().strftime("%H:%M:%S IST"),
        "provider": BROKER_PROVIDER,
        "summary": {
            "total": len(snapshots),
            "bullish_count": len(bulls),
            "bearish_count": len(bears),
            "choppy_count": len(choppy),
        },
        "stocks": [s.model_dump() for s in sorted(snapshots, key=lambda x: x.strength, reverse=True)],
    }


@app.get("/api/health")
async def health():
    return {"status": "ok", "provider": BROKER_PROVIDER}


@app.get("/api/stocks")
async def get_stocks():
    return build_board_payload()


@app.post("/api/trade-plan")
async def create_trade_plan(req: TradePlanRequest):
    sym = req.symbol.upper()
    if sym not in UNIVERSE:
        return {"error": f"Symbol {sym} not found"}

    snap = compute_order_block_metrics(sym, UNIVERSE[sym])
    is_bull = snap.bias != "bearish"
    entry = round((snap.ob_low + snap.ob_high) / 2, 2)
    sl = round(snap.liq_lvl - (snap.price * 0.0006) if is_bull else snap.liq_lvl + (snap.price * 0.0006), 2)
    risk_per_share = max(0.5, abs(entry - sl))
    tp = round(
        max(snap.res, entry + risk_per_share * 2.2) if is_bull else min(snap.sup, entry - risk_per_share * 2.2),
        2,
    )
    qty = max(1, int((req.capital * (req.risk_pct / 100.0)) / risk_per_share))
    rr = round(abs(tp - entry) / risk_per_share, 2)

    return {
        "symbol": sym,
        "side": "LONG" if is_bull else "SHORT",
        "entry": entry,
        "stop_loss": sl,
        "target": tp,
        "qty": qty,
        "risk_reward": f"1:{rr}",
    }


@app.websocket("/ws/live")
async def websocket_live_feed(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            await fetch_broker_ticks()
            await websocket.send_json(build_board_payload())
            await asyncio.sleep(1.5)
    except WebSocketDisconnect:
        return
