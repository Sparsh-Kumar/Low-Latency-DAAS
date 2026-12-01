import asyncio
from uuid import uuid4

import pytest  # type: ignore
from aiokafka import AIOKafkaConsumer, TopicPartition  # type: ignore

from common.kafka import KafkaInstance


@pytest.mark.integration
async def test_kafka_instance_creates_topic_and_returns_partitions(
  kafka_resource: KafkaInstance,
) -> None:
  topic_name = f"test-orderbooks-{uuid4().hex}"

  await kafka_resource.create_topic(topic_name)
  await kafka_resource.create_topic(topic_name)
  partitions = await kafka_resource.get_partitions(topic_name)

  assert partitions


@pytest.mark.integration
async def test_kafka_instance_publishes_message(
  kafka_test_connection_uri: str,
  kafka_resource: KafkaInstance,
) -> None:
  topic_name = f"test-orderbooks-{uuid4().hex}"
  partition_key = "BTC/USDT:spot:binance"
  message = {"symbol": "BTC/USDT", "top_bid": "65000.0000000000"}

  await kafka_resource.create_topic(topic_name)
  consumer = AIOKafkaConsumer(
    bootstrap_servers=kafka_test_connection_uri,
    auto_offset_reset="earliest",
  )
  partitions = await kafka_resource.get_partitions(topic_name)
  consumer.assign({TopicPartition(topic_name, min(partitions))})
  await consumer.start()

  try:
    await kafka_resource.publish(topic_name, partition_key, message)
    record = await asyncio.wait_for(consumer.getone(), timeout=10)
  finally:
    await consumer.stop()

  assert record.key.decode() == partition_key
  assert record.value.decode() == '{"symbol": "BTC/USDT", "top_bid": "65000.0000000000"}'
