import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest  # type: ignore
from aiokafka import AIOKafkaConsumer  # type: ignore
from common.kafka import KafkaInstance  # type: ignore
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


@pytest.mark.integration
async def test_live_trades_publishes_trade_to_kafka(kafka_test_connection_uri: str) -> None:
  topic_name = f"test-live-trades-{uuid4().hex}"
  partition_key = "BTC/USDT:spot:binance"
  kafka = KafkaInstance(kafka_test_connection_uri)
  await kafka.connect()
  await kafka.create_topic(topic_name)

  consumer = AIOKafkaConsumer(
    bootstrap_servers=kafka_test_connection_uri,
    group_id=f"test-{uuid4().hex}",
    auto_offset_reset="earliest",
  )
  consumer.subscribe([topic_name])
  await consumer.start()

  logger = MagicMock()
  exchange = MagicMock()
  exchange.watch_trades_for_symbols = AsyncMock(
    side_effect=[
      [
        {
          "id": "trade-1",
          "symbol": "BTC/USDT",
          "price": 65000.123456789,
          "amount": 0.0123456789,
          "side": "buy",
          "timestamp": 1_700_000_000_000,
        }
      ],
      asyncio.CancelledError(),
    ]
  )
  exchange.close = AsyncMock()

  try:
    with patch("jobs.live_trades.trades.job.ccxtpro.binance") as exchange_class:
      exchange_class.return_value = exchange
      job = LiveTrades(
        job_name="live_trade_job",
        job_payload={
          "logger": logger,
          "exchange_id": "binance",
          "exchange_symbols": ["BTC/USDT"],
          "market_type": "spot",
          "kafka": kafka,
          "kafka_topic": topic_name,
        },
      )
      job_task = asyncio.create_task(job.execute())
      record = await asyncio.wait_for(consumer.getone(), timeout=10)
      with pytest.raises(asyncio.CancelledError):
        await job_task
  finally:
    if "job_task" in locals() and not job_task.done():
      job_task.cancel()
      with pytest.raises(asyncio.CancelledError):
        await job_task
    await consumer.stop()
    await kafka.close()

  assert record.key.decode() == partition_key
  trade_information = json.loads(record.value.decode())
  assert trade_information == {
    "id": "trade-1",
    "symbol": "BTC/USDT",
    "price": "65000.1234567890",
    "amount": "0.0123456789",
    "side": "buy",
    "timestamp": 1_700_000_000_000,
  }
  exchange.close.assert_awaited_once()
