from unittest.mock import AsyncMock, MagicMock, patch

import pytest  # type: ignore

from common.kafka import KafkaInstance
from common.types import OrderbookInformation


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
async def test_kafka_instance_creates_topic_if_missing() -> None:
  admin = MagicMock()
  admin.start = AsyncMock()
  admin.list_topics = AsyncMock(return_value=set())
  admin.create_topics = AsyncMock()
  admin.close = AsyncMock()

  with patch("common.kafka.AIOKafkaAdminClient", return_value=admin):
    await KafkaInstance("localhost:9092").create_topic("orderbooks")

  admin.create_topics.assert_awaited_once()
  admin.close.assert_awaited_once()


@pytest.mark.unit
async def test_kafka_instance_returns_partitions() -> None:
  producer = MagicMock()
  producer.start = AsyncMock()
  producer.partitions_for = AsyncMock(return_value={0, 1})
  kafka = KafkaInstance("localhost:9092")

  with patch("common.kafka.AIOKafkaProducer", return_value=producer):
    await kafka.connect()
    partitions = await kafka.get_partitions("orderbooks")

  assert partitions == {0, 1}
  producer.partitions_for.assert_awaited_once_with("orderbooks")


@pytest.mark.unit
async def test_kafka_instance_get_partitions_throws_exception_if_not_connected() -> None:
  kafka = KafkaInstance("localhost:9092")

  with pytest.raises(RuntimeError, match=r"^Kafka connection is not established.$"):
    await kafka.get_partitions("orderbooks")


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


@pytest.mark.unit
async def test_kafka_instance_publishes_dataclass_as_json() -> None:
  producer = MagicMock()
  producer.start = AsyncMock()
  producer.send_and_wait = AsyncMock()
  kafka = KafkaInstance("localhost:9092")
  orderbook = OrderbookInformation(symbol="BTC/USDT", top_bid="65000.0000000000")

  with patch("common.kafka.AIOKafkaProducer", return_value=producer):
    await kafka.connect()
    await kafka.publish("orderbooks", "BTC/USDT:spot:binance", orderbook)

  producer.send_and_wait.assert_awaited_once_with(
    "orderbooks",
    key=b"BTC/USDT:spot:binance",
    value=(
      b'{"symbol": "BTC/USDT", "timestamp": null, "nonce": null, '
      b'"top_bid": "65000.0000000000", "top_bid_amnt": "", "top_ask": "", '
      b'"top_ask_amnt": "", "bids": null, "asks": null}'
    ),
  )


@pytest.mark.unit
async def test_kafka_instance_publish_throws_exception_if_not_connected() -> None:
  kafka = KafkaInstance("localhost:9092")

  with pytest.raises(RuntimeError, match=r"^Kafka connection is not established.$"):
    await kafka.publish("orderbooks", "BTC/USDT:spot:binance", {"symbol": "BTC/USDT"})
