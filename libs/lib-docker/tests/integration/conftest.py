from collections.abc import AsyncGenerator
from uuid import uuid4

import pytest  # type: ignore
from common.types import DockerContainer  # type: ignore
from dotenv import load_dotenv  # type: ignore

from docker.docker import DockerInstance

load_dotenv()


@pytest.fixture
async def docker_resource(docker_test_image: str) -> AsyncGenerator[DockerContainer, None]:
  docker = DockerInstance()
  test_id = uuid4().hex
  name = f"lib-docker-test-{test_id}"
  labels = {"io.daas.lib-docker.test": test_id}

  try:
    await docker._execute("image", "inspect", docker_test_image)
  except RuntimeError:
    await docker.pull(docker_test_image)
  await docker.run(name, docker_test_image, labels=labels, command=["sleep", "300"])

  try:
    containers = await docker.get_containers(labels)
    if len(containers) != 1:
      raise RuntimeError("Docker test container was not found.")
    yield containers[0]
  finally:
    await docker._execute("container", "rm", "--force", name)
