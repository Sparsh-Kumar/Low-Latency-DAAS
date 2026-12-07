import os

import pytest  # type: ignore
from dotenv import load_dotenv  # type: ignore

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
def s3_test_configuration() -> dict[str, str]:
  bucket = os.getenv("TEST_S3_BUCKET_NAME") or os.getenv("S3_BUCKET_NAME")
  if not bucket:
    raise RuntimeError("TEST_S3_BUCKET_NAME or S3_BUCKET_NAME must be set.")
  return {
    "bucket": bucket,
    "endpoint_url": os.getenv(
      "TEST_S3_ENDPOINT_URL", os.getenv("S3_ENDPOINT_URL", "http://localhost:9000")
    ),
    "access_key_id": os.getenv("S3_ACCESS_KEY_ID") or os.getenv("MINIO_ROOT_USER", "minioadmin"),
    "secret_access_key": os.getenv("S3_SECRET_ACCESS_KEY")
    or os.getenv("MINIO_ROOT_PASSWORD", "minioadmin"),
  }
