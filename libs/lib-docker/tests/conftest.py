import os

import pytest  # type: ignore


@pytest.fixture
def docker_test_image() -> str:
  docker_test_image = os.getenv("TEST_DOCKER_IMAGE")
  if not docker_test_image:
    raise RuntimeError(
      "TEST_DOCKER_IMAGE not found. Please set it before running integration tests."
    )
  return docker_test_image
