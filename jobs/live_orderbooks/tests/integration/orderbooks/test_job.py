import asyncio
from unittest.mock import MagicMock

import pytest  # type: ignore
from jobs.live_orderbooks.orderbooks.job import LiveOrderbooks


@pytest.mark.integration
async def test_live_orderbooks_receives_binance_spot_orderbook() -> None:
  live_orderbooks_job = LiveOrderbooks(
    job_name="live_orderbook_job",
    job_payload={
      "logger": MagicMock(),
      "exchange_id": "binance",
      "exchange_symbols": ["BTC/USDT"],
      "market_type": "spot",
    },
  )

  try:
    orderbook = await asyncio.wait_for(
      live_orderbooks_job._exchange.watch_order_book_for_symbols(["BTC/USDT"]),
      timeout=30,
    )
  finally:
    await live_orderbooks_job._exchange.close()

  assert orderbook["symbol"] == "BTC/USDT"
  assert orderbook["bids"]
  assert orderbook["asks"]
  assert orderbook["bids"][0][0] > 0
  assert orderbook["asks"][0][0] > 0
