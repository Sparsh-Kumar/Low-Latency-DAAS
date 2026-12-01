import json
from dataclasses import asdict, is_dataclass
from typing import Any

from aiokafka import AIOKafkaProducer  # type: ignore
from aiokafka.admin import AIOKafkaAdminClient, NewTopic  # type: ignore


class KafkaInstance:
  def __init__(self, connection_uri: str) -> None:
    self._connection_uri = connection_uri
    self._producer: AIOKafkaProducer | None = None

  async def connect(self) -> None:
    self._producer = AIOKafkaProducer(bootstrap_servers=self._connection_uri)
    await self._producer.start()

  async def create_topic(self, topic_name: str) -> None:
    admin = AIOKafkaAdminClient(bootstrap_servers=self._connection_uri)
    await admin.start()
    try:
      topics = await admin.list_topics()
      if topic_name not in topics:
        await admin.create_topics([NewTopic(topic_name, num_partitions=1, replication_factor=1)])
    finally:
      await admin.close()

  async def get_partitions(self, topic_name: str) -> set[int]:
    if not self._producer:
      raise RuntimeError("Kafka connection is not established.")
    return await self._producer.partitions_for(topic_name) or set()

  async def publish(self, topic_name: str, key: str, value: Any) -> None:
    if not self._producer:
      raise RuntimeError("Kafka connection is not established.")
    await self._producer.send_and_wait(
      topic_name,
      key=key.encode(),
      value=json.dumps(asdict(value) if is_dataclass(value) else value).encode(),
    )

  async def close(self) -> None:
    if self._producer:
      await self._producer.stop()
