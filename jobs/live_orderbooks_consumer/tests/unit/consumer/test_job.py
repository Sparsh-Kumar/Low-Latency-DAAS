import asyncio
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pyarrow.parquet as pq  # type: ignore
import pytest  # type: ignore
from aiokafka import TopicPartition  # type: ignore
from aiokafka.structs import OffsetAndMetadata  # type: ignore
from botocore.exceptions import ClientError  # type: ignore
from jobs.live_orderbooks_consumer.consumer.job import LiveOrderbooksConsumer, main


def create_consumer(**job_payload: object) -> LiveOrderbooksConsumer:
  payload = {
    "logger": MagicMock(),
    "kafka_connection_uri": "localhost:9092",
    "kafka_topic": "orderbooks",
    "partition_key": "BTC/USDT:spot:binance",
    "consumer_group_id": "test-orderbooks-consumer",
    "s3_bucket": "test-orderbooks",
    "s3_endpoint_url": "http://localhost:9000",
    "s3_access_key_id": "minioadmin",
    "s3_secret_access_key": "minioadmin",
    "batch_size": 2,
    "flush_interval_seconds": 1,
  }
  payload.update(job_payload)
  with patch("jobs.live_orderbooks_consumer.consumer.job.boto3.client"):
    return LiveOrderbooksConsumer("live_orderbooks_consumer", payload)


@pytest.mark.unit
def test_live_orderbooks_consumer_throws_exception_if_job_name_not_provided() -> None:
  with pytest.raises(Exception, match=r"^Job name is required.$"):
    LiveOrderbooksConsumer()


@pytest.mark.unit
def test_live_orderbooks_consumer_creates_logger_if_logger_not_provided() -> None:
  logger_instance_mock = MagicMock()
  with (
    patch("jobs.live_orderbooks_consumer.consumer.job.CustomLogger") as logger_class,
    patch("jobs.live_orderbooks_consumer.consumer.job.boto3.client"),
  ):
    logger_class.return_value = logger_instance_mock
    consumer = LiveOrderbooksConsumer(
      "live_orderbooks_consumer",
      {"kafka_connection_uri": "localhost:9092", "s3_bucket": "test-orderbooks"},
    )

  logger_class.assert_called_once()
  assert consumer._logger is logger_instance_mock


@pytest.mark.unit
async def test_upload_batch_writes_parquet_to_orderbook_raw_path() -> None:
  consumer = create_consumer()
  record = SimpleNamespace(
    key="BTC/USDT:spot:binance",
    timestamp=1_700_000_000_000,
    value={
      "symbol": "BTC/USDT",
      "timestamp": 1_700_000_000_000,
      "nonce": 123,
      "top_bid": "65000.0000000000",
      "top_bid_amnt": "0.5000000000",
      "top_ask": "65001.0000000000",
      "top_ask_amnt": "0.7500000000",
      "bids": [[65000.0, 0.5]],
      "asks": [[65001.0, 0.75]],
    },
  )

  await consumer._upload_batch([record])

  consumer._s3.put_object.assert_called_once()
  upload = consumer._s3.put_object.call_args.kwargs
  assert upload["Bucket"] == "test-orderbooks"
  assert upload["Key"].startswith("2023-11-14/Orderbook/binance/BTC_USDT/raw/")
  assert upload["Key"].endswith(".parquet")
  parquet_table = pq.read_table(BytesIO(upload["Body"]))
  assert parquet_table.to_pylist() == [record.value]


@pytest.mark.unit
async def test_create_bucket_if_missing_creates_s3_bucket() -> None:
  consumer = create_consumer()
  consumer._s3.head_bucket.side_effect = ClientError(
    {"Error": {"Code": "404", "Message": "Not Found"}}, "HeadBucket"
  )
  consumer._s3.create_bucket = MagicMock()

  await consumer._create_bucket_if_missing()

  consumer._s3.head_bucket.assert_called_once_with(Bucket="test-orderbooks")
  consumer._s3.create_bucket.assert_called_once_with(Bucket="test-orderbooks")


@pytest.mark.unit
async def test_execute_assigns_key_partition_uploads_batch_and_commits_offset() -> None:
  consumer = create_consumer(batch_size=2)
  consumer._create_bucket_if_missing = AsyncMock()
  consumer._upload_batch = AsyncMock()
  topic_partition = TopicPartition("orderbooks", 3)
  record_one = SimpleNamespace(offset=10, key="BTC/USDT:spot:binance", value={})
  record_two = SimpleNamespace(offset=11, key="BTC/USDT:spot:binance", value={})
  kafka_consumer = MagicMock()
  kafka_consumer.start = AsyncMock()
  kafka_consumer.stop = AsyncMock()
  admin_client = MagicMock()
  admin_client.start = AsyncMock()
  admin_client.close = AsyncMock()
  admin_client.describe_topics = AsyncMock(
    return_value=[
      {
        "topic": "orderbooks",
        "error_code": 0,
        "partitions": [{"partition": partition} for partition in range(4)],
      }
    ]
  )
  kafka_consumer.getmany = AsyncMock(
    side_effect=[{topic_partition: [record_one, record_two]}, asyncio.CancelledError()]
  )
  kafka_consumer.commit = AsyncMock()

  with (
    patch(
      "jobs.live_orderbooks_consumer.consumer.job.AIOKafkaAdminClient",
      return_value=admin_client,
    ) as admin_client_class,
    patch(
      "jobs.live_orderbooks_consumer.consumer.job.AIOKafkaConsumer",
      return_value=kafka_consumer,
    ) as consumer_class,
    patch("jobs.live_orderbooks_consumer.consumer.job.DefaultPartitioner") as partitioner_class,
  ):
    partitioner_class.return_value.return_value = 3
    with pytest.raises(asyncio.CancelledError):
      await consumer.execute()

  consumer_class.assert_called_once_with(
    bootstrap_servers="localhost:9092",
    group_id="test-orderbooks-consumer",
    enable_auto_commit=False,
    auto_offset_reset="latest",
    value_deserializer=consumer_class.call_args.kwargs["value_deserializer"],
    key_deserializer=consumer_class.call_args.kwargs["key_deserializer"],
  )
  admin_client_class.assert_called_once_with(bootstrap_servers="localhost:9092")
  admin_client.start.assert_awaited_once()
  admin_client.describe_topics.assert_awaited_once_with(["orderbooks"])
  admin_client.close.assert_awaited_once()
  partitioner_class.return_value.assert_called_once_with(
    b"BTC/USDT:spot:binance", [0, 1, 2, 3], [0, 1, 2, 3]
  )
  kafka_consumer.assign.assert_called_once_with({topic_partition})
  consumer._upload_batch.assert_awaited_once_with([record_one, record_two])
  kafka_consumer.commit.assert_awaited_once_with({topic_partition: OffsetAndMetadata(12, "")})
  kafka_consumer.stop.assert_awaited_once()


@pytest.mark.unit
async def test_main_builds_consumer_from_environment() -> None:
  environment = {
    "KAFKA_BOOTSTRAP_SERVERS": "localhost:9092",
    "KAFKA_TOPIC": "orderbooks",
    "KAFKA_PARTITION_KEY": "BTC/USDT:spot:binance",
    "KAFKA_CONSUMER_GROUP_ID": "test-group",
    "S3_BUCKET_NAME": "test-orderbooks",
    "S3_ENDPOINT_URL": "http://localhost:9000",
    "MINIO_ROOT_USER": "minioadmin",
    "MINIO_ROOT_PASSWORD": "minio-password",
    "S3_BATCH_SIZE": "25",
    "S3_FLUSH_INTERVAL_SECONDS": "3.5",
  }
  consumer_instance = MagicMock()
  consumer_instance.execute = AsyncMock()
  logger_instance = MagicMock()

  with (
    patch.dict("os.environ", environment, clear=True),
    patch("jobs.live_orderbooks_consumer.consumer.job.CustomLogger") as logger_class,
    patch("jobs.live_orderbooks_consumer.consumer.job.LiveOrderbooksConsumer") as consumer_class,
  ):
    logger_class.return_value = logger_instance
    consumer_class.return_value = consumer_instance
    await main()

  consumer_class.assert_called_once_with(
    job_name="live_orderbooks_consumer",
    job_payload={
      "logger": logger_instance,
      "kafka_connection_uri": "localhost:9092",
      "kafka_topic": "orderbooks",
      "partition_key": "BTC/USDT:spot:binance",
      "consumer_group_id": "test-group",
      "s3_bucket": "test-orderbooks",
      "s3_endpoint_url": "http://localhost:9000",
      "s3_access_key_id": "minioadmin",
      "s3_secret_access_key": "minio-password",
      "batch_size": 25,
      "flush_interval_seconds": 3.5,
    },
  )
  consumer_instance.execute.assert_awaited_once()
