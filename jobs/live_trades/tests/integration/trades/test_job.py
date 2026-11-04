import asyncio
from unittest.mock import MagicMock

import pytest  # type: ignore
from jobs.live_trades.trades.job import LiveTrades


@pytest.mark.integration
async def test_live_trades_receives_binance_spot_trades() -> None:
  live_trades_job = LiveTrades(
    job_name="live_trade_job",
    job_payload={
      "logger": MagicMock(),
      "exchange_id": "binance",
      "exchange_symbols": ["BTC/USDT"],
      "market_type": "spot",
    },
  )

  try:
    live_trades = await asyncio.wait_for(
      live_trades_job._exchange.watch_trades_for_symbols(["BTC/USDT"]),
      timeout=30,
    )
  finally:
    await live_trades_job._exchange.close()

  assert live_trades
  assert all(trade["symbol"] == "BTC/USDT" for trade in live_trades)
  assert all(trade.get("price") is not None for trade in live_trades)
  assert all(trade.get("amount") is not None for trade in live_trades)
