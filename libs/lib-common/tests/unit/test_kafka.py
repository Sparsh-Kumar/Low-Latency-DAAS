from unittest.mock import AsyncMock, MagicMock, patch

import pytest  # type: ignore

from common.kafka import KafkaInstance


@pytest.mark.unit
async def test_kafka_instance_connects_and_closes_producer() -> None:
  producer = MagicMock()
  producer.start = AsyncMock()
  producer.stop = AsyncMock()

  with patch("common.kafka.AIOKafkaProducer", return_value=producer):
    kafka = KafkaInstance("localhost:9092")
    await kafka.connect()
    await kafka.close()

  producer.start.assert_awaited_once()
  producer.stop.assert_awaited_once()


@pytest.mark.unit
async def test_kafka_instance_creates_topic_only_if_missing() -> None:
  admin = MagicMock()
  admin.start = AsyncMock()
  admin.list_topics = AsyncMock(return_value={"existing"})
  admin.create_topics = AsyncMock()
  admin.close = AsyncMock()

  with patch("common.kafka.AIOKafkaAdminClient", return_value=admin):
    await KafkaInstance("localhost:9092").create_topic("existing")

  admin.create_topics.assert_not_awaited()
  admin.close.assert_awaited_once()


@pytest.mark.unit
async def test_kafka_instance_publishes_json_with_partition_key() -> None:
  producer = MagicMock()
  producer.start = AsyncMock()
  producer.send_and_wait = AsyncMock()
  kafka = KafkaInstance("localhost:9092")

  with patch("common.kafka.AIOKafkaProducer", return_value=producer):
    await kafka.connect()
    await kafka.publish("orderbooks", "BTC/USDT:spot:binance", {"symbol": "BTC/USDT"})

  producer.send_and_wait.assert_awaited_once_with(
    "orderbooks",
    key=b"BTC/USDT:spot:binance",
    value=b'{"symbol": "BTC/USDT"}',
  )
