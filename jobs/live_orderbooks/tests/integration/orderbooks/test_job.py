import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest  # type: ignore
from aiokafka import AIOKafkaConsumer  # type: ignore
from common.kafka import KafkaInstance  # type: ignore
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


@pytest.mark.integration
async def test_live_orderbooks_publishes_orderbook_to_kafka(
  kafka_test_connection_uri: str,
) -> None:
  topic_name = f"test-live-orderbooks-{uuid4().hex}"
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
  exchange.watch_order_book_for_symbols = AsyncMock(
    side_effect=[
      {
        "symbol": "BTC/USDT",
        "timestamp": 1_700_000_000_000,
        "nonce": 123,
        "bids": [[65000.0, 0.5]],
        "asks": [[65001.0, 0.75]],
      },
      asyncio.CancelledError(),
    ]
  )
  exchange.close = AsyncMock()

  try:
    with patch("jobs.live_orderbooks.orderbooks.job.ccxtpro.binance") as exchange_class:
      exchange_class.return_value = exchange
      job = LiveOrderbooks(
        job_name="live_orderbook_job",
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
  orderbook_information = json.loads(record.value.decode())
  assert orderbook_information["symbol"] == "BTC/USDT"
  assert orderbook_information["timestamp"] == 1_700_000_000_000
  assert orderbook_information["top_bid"] == "65000.0000000000"
  assert orderbook_information["top_ask"] == "65001.0000000000"
  exchange.close.assert_awaited_once()
