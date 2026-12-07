import asyncio
from datetime import UTC, datetime
from io import BytesIO
from uuid import uuid4

import boto3  # type: ignore
import pyarrow.parquet as pq  # type: ignore
import pytest  # type: ignore
from botocore.config import Config  # type: ignore
from common.kafka import KafkaInstance  # type: ignore
from common.types import OrderbookInformation  # type: ignore
from jobs.live_orderbooks_consumer.consumer.job import LiveOrderbooksConsumer
from logger.logger import CustomLogger  # type: ignore


@pytest.mark.integration
async def test_consumer_writes_kafka_orderbook_batch_to_s3(
  kafka_test_connection_uri: str,
  s3_test_configuration: dict[str, str],
) -> None:
  topic_name = f"test-orderbooks-consumer-{uuid4().hex}"
  partition_key = "BTC/USDT:spot:binance"
  kafka = KafkaInstance(kafka_test_connection_uri)
  await kafka.connect()
  await kafka.create_topic(topic_name)

  s3 = boto3.client(
    "s3",
    endpoint_url=s3_test_configuration["endpoint_url"],
    aws_access_key_id=s3_test_configuration["access_key_id"],
    aws_secret_access_key=s3_test_configuration["secret_access_key"],
    config=Config(s3={"addressing_style": "path"}),
  )
  consumer = LiveOrderbooksConsumer(
    job_name="live_orderbooks_consumer",
    job_payload={
      "logger": CustomLogger(),
      "kafka_connection_uri": kafka_test_connection_uri,
      "kafka_topic": topic_name,
      "partition_key": partition_key,
      "consumer_group_id": f"test-{uuid4().hex}",
      "s3_bucket": s3_test_configuration["bucket"],
      "s3_endpoint_url": s3_test_configuration["endpoint_url"],
      "s3_access_key_id": s3_test_configuration["access_key_id"],
      "s3_secret_access_key": s3_test_configuration["secret_access_key"],
      "batch_size": 1,
      "flush_interval_seconds": 1,
    },
  )
  consumer_task = asyncio.create_task(consumer.execute())
  received_at = int(datetime.now(UTC).timestamp() * 1000)
  object_prefix = (
    f"{datetime.fromtimestamp(received_at / 1000, tz=UTC).strftime('%Y-%m-%d')}"
    "/Orderbook/binance/BTC_USDT/raw/"
  )

  try:
    await asyncio.sleep(1)
    orderbook_information = OrderbookInformation(
      symbol="BTC/USDT",
      timestamp=received_at,
      nonce=123,
      top_bid="65000.0000000000",
      top_bid_amnt="0.5000000000",
      top_ask="65001.0000000000",
      top_ask_amnt="0.7500000000",
      bids=[[65000.0, 0.5]],
      asks=[[65001.0, 0.75]],
    )
    await kafka.publish(topic_name, partition_key, orderbook_information)

    object_key: str | None = None
    for _ in range(30):
      if consumer_task.done():
        await consumer_task
      response = await asyncio.to_thread(
        s3.list_objects_v2,
        Bucket=s3_test_configuration["bucket"],
        Prefix=object_prefix,
      )
      objects = response.get("Contents", [])
      if objects:
        object_key = objects[0]["Key"]
        break
      await asyncio.sleep(1)

    assert object_key is not None
    assert object_key.startswith(object_prefix)
    parquet_object = await asyncio.to_thread(
      s3.get_object,
      Bucket=s3_test_configuration["bucket"],
      Key=object_key,
    )
    parquet_data = await asyncio.to_thread(parquet_object["Body"].read)
    records = pq.read_table(BytesIO(parquet_data)).to_pylist()

    assert len(records) == 1
    assert records[0]["symbol"] == "BTC/USDT"
    assert records[0]["top_bid"] == "65000.0000000000"
    assert records[0]["top_ask"] == "65001.0000000000"
    assert records[0]["nonce"] == 123
  finally:
    if not consumer_task.done():
      consumer_task.cancel()
    try:
      await consumer_task
    except asyncio.CancelledError:
      pass
    finally:
      await kafka.close()
