import asyncio
import json
import os
from collections import defaultdict
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from uuid import uuid4

import boto3  # type: ignore
import pyarrow as pa  # type: ignore
import pyarrow.parquet as pq  # type: ignore
from aiokafka import AIOKafkaConsumer, TopicPartition  # type: ignore
from aiokafka.admin import AIOKafkaAdminClient  # type: ignore
from aiokafka.partitioner import DefaultPartitioner  # type: ignore
from aiokafka.structs import OffsetAndMetadata  # type: ignore
from botocore.config import Config  # type: ignore
from botocore.exceptions import ClientError  # type: ignore
from common.base_job import BaseJob  # type: ignore
from logger.logger import CustomLogger  # type: ignore


class LiveOrderbooksConsumer(BaseJob):
  def __init__(
    self, job_name: str | None = None, job_payload: dict[str, Any] | None = None
  ) -> None:
    super().__init__(job_name, job_payload)
    self._logger: CustomLogger | None = self._job_payload.get("logger", None)
    self._kafka_connection_uri: str | None = self._job_payload.get("kafka_connection_uri", None)
    self._kafka_topic: str | None = self._job_payload.get("kafka_topic", None)
    self._partition_key: str | None = self._job_payload.get("partition_key", None)
    self._consumer_group_id: str | None = self._job_payload.get("consumer_group_id", None)
    self._s3_bucket: str | None = self._job_payload.get("s3_bucket", None)
    self._s3_endpoint_url: str | None = self._job_payload.get("s3_endpoint_url", None)
    self._s3_access_key_id: str | None = self._job_payload.get("s3_access_key_id", None)
    self._s3_secret_access_key: str | None = self._job_payload.get("s3_secret_access_key", None)
    self._batch_size: int = self._job_payload.get("batch_size", 1000)
    self._flush_interval_seconds: float = self._job_payload.get("flush_interval_seconds", 10)
    if not self._logger:
      self._logger = CustomLogger()
    self._s3 = boto3.client(
      "s3",
      endpoint_url=self._s3_endpoint_url or None,
      aws_access_key_id=self._s3_access_key_id or None,
      aws_secret_access_key=self._s3_secret_access_key or None,
      config=Config(s3={"addressing_style": "path"}),
    )

  async def _create_bucket_if_missing(self) -> None:
    try:
      await asyncio.to_thread(self._s3.head_bucket, Bucket=self._s3_bucket)
    except ClientError as error:
      if error.response.get("Error", {}).get("Code") not in {
        "404",
        "NoSuchBucket",
        "NotFound",
      }:
        raise
      await asyncio.to_thread(self._s3.create_bucket, Bucket=self._s3_bucket)

  async def _upload_batch(self, records: list[Any]) -> None:
    grouped_records: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
      message = record.value
      symbol, _, exchange_id = (record.key or "unknown:spot:unknown").rsplit(":", 2)
      received_at = message.get("timestamp")
      if received_at is None:
        received_at = record.timestamp
      if received_at is None or received_at < 0:
        received_at = int(datetime.now(UTC).timestamp() * 1000)
      date = datetime.fromtimestamp(received_at / 1000, tz=UTC).strftime("%Y-%m-%d")
      grouped_records[(date, exchange_id, symbol)].append(message)

    for (date, exchange_id, symbol), batch in grouped_records.items():
      parquet_buffer = BytesIO()
      table = pa.Table.from_pylist(batch)
      pq.write_table(table, parquet_buffer, compression="snappy")
      symbol_directory = symbol.replace("/", "_")
      file_name = f"{date}/Orderbook/{exchange_id}/{symbol_directory}/raw/{uuid4().hex}.parquet"
      await asyncio.to_thread(
        self._s3.put_object,
        Bucket=self._s3_bucket,
        Key=file_name,
        Body=parquet_buffer.getvalue(),
        ContentType="application/vnd.apache.parquet",
      )

  async def execute(self) -> None:
    await self._create_bucket_if_missing()
    admin_client = AIOKafkaAdminClient(bootstrap_servers=self._kafka_connection_uri)
    await admin_client.start()
    try:
      topic_metadata = await admin_client.describe_topics([self._kafka_topic])
    finally:
      await admin_client.close()
    topic_information = next(
      (topic for topic in topic_metadata if topic["topic"] == self._kafka_topic),
      None,
    )
    if not topic_information or topic_information["error_code"]:
      raise RuntimeError(f"Kafka topic={self._kafka_topic} was not found.")
    partitions = {partition["partition"] for partition in topic_information["partitions"]}
    if not partitions:
      raise RuntimeError(f"Kafka topic={self._kafka_topic} has no partitions.")
    partitioner = DefaultPartitioner()
    partition = partitioner(self._partition_key.encode(), sorted(partitions), sorted(partitions))
    topic_partition = TopicPartition(self._kafka_topic, partition)
    consumer = AIOKafkaConsumer(
      bootstrap_servers=self._kafka_connection_uri,
      group_id=self._consumer_group_id,
      enable_auto_commit=False,
      auto_offset_reset="latest",
      value_deserializer=lambda value: json.loads(value.decode()),
      key_deserializer=lambda key: key.decode() if key is not None else None,
    )
    consumer.assign({topic_partition})
    try:
      await consumer.start()
      self._logger.info(
        f"Consuming topic={self._kafka_topic}, partition={partition}, "
        f"partition_key={self._partition_key}"
      )

      batch: list[Any] = []
      batch_started_at = asyncio.get_running_loop().time()
      while True:
        records_by_partition = await consumer.getmany(
          timeout_ms=int(self._flush_interval_seconds * 1000),
          max_records=self._batch_size,
        )
        batch.extend(records_by_partition.get(topic_partition, []))
        current_time = asyncio.get_running_loop().time()
        if batch and (
          len(batch) >= self._batch_size
          or current_time - batch_started_at >= self._flush_interval_seconds
        ):
          await self._upload_batch(batch)
          last_offset = batch[-1].offset
          await consumer.commit({topic_partition: OffsetAndMetadata(last_offset + 1, "")})
          self._logger.info(f"Uploaded orderbook batch with {len(batch)} records.")
          batch = []
          batch_started_at = current_time
    except Exception as e:
      self._logger.error(
        f"Failed to consume orderbooks from topic={self._kafka_topic}, "
        f"partition_key={self._partition_key} with {e}"
      )
      raise  # Re-raises the original exception with its full traceback
    finally:
      await consumer.stop()


async def main() -> None:
  kafka_connection_uri: str | None = os.getenv("KAFKA_BOOTSTRAP_SERVERS")
  kafka_topic: str | None = os.getenv("KAFKA_TOPIC")
  partition_key: str | None = os.getenv("KAFKA_PARTITION_KEY")
  consumer_group_id: str = os.getenv("KAFKA_CONSUMER_GROUP_ID", "live-orderbooks-consumer")
  s3_bucket: str | None = os.getenv("S3_BUCKET_NAME")
  s3_endpoint_url: str = os.getenv("S3_ENDPOINT_URL", "http://localhost:9000")
  s3_access_key_id: str | None = os.getenv("S3_ACCESS_KEY_ID") or os.getenv("MINIO_ROOT_USER")
  s3_secret_access_key: str | None = os.getenv("S3_SECRET_ACCESS_KEY") or os.getenv(
    "MINIO_ROOT_PASSWORD"
  )
  batch_size: int = int(os.getenv("S3_BATCH_SIZE", "1000"))
  flush_interval_seconds: float = float(os.getenv("S3_FLUSH_INTERVAL_SECONDS", "10"))

  if not kafka_connection_uri:
    raise Exception("Kafka bootstrap servers are required.")
  if not kafka_topic:
    raise Exception("Kafka topic is required.")
  if not partition_key:
    raise Exception("Kafka partition key is required.")
  if not s3_bucket:
    raise Exception("S3 bucket name is required.")
  if batch_size <= 0:
    raise Exception("S3 batch size must be greater than zero.")
  if flush_interval_seconds <= 0:
    raise Exception("S3 flush interval must be greater than zero.")

  logger: CustomLogger = CustomLogger()
  live_orderbooks_consumer: LiveOrderbooksConsumer = LiveOrderbooksConsumer(
    job_name="live_orderbooks_consumer",
    job_payload={
      "logger": logger,
      "kafka_connection_uri": kafka_connection_uri,
      "kafka_topic": kafka_topic,
      "partition_key": partition_key,
      "consumer_group_id": consumer_group_id,
      "s3_bucket": s3_bucket,
      "s3_endpoint_url": s3_endpoint_url,
      "s3_access_key_id": s3_access_key_id,
      "s3_secret_access_key": s3_secret_access_key,
      "batch_size": batch_size,
      "flush_interval_seconds": flush_interval_seconds,
    },
  )
  await live_orderbooks_consumer.execute()


if __name__ == "__main__":
  asyncio.run(main())
