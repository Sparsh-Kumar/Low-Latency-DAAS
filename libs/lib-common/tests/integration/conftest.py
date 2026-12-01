import os
from collections.abc import AsyncGenerator

import pytest  # type: ignore
from dotenv import load_dotenv  # type: ignore

from common.kafka import KafkaInstance

load_dotenv()


@pytest.fixture
def kafka_test_connection_uri() -> str:
  kafka_test_connection_uri = os.getenv("TEST_KAFKA_BOOTSTRAP_SERVERS")
  if not kafka_test_connection_uri:
    raise RuntimeError(
      "TEST_KAFKA_BOOTSTRAP_SERVERS not found. Please set it before running integration tests."
    )
  return kafka_test_connection_uri


@pytest.fixture
async def kafka_resource(
  kafka_test_connection_uri: str,
) -> AsyncGenerator[KafkaInstance, None]:
  kafka = KafkaInstance(kafka_test_connection_uri)
  await kafka.connect()

  try:
    yield kafka
  finally:
    await kafka.close()
