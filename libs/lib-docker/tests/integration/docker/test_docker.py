import pytest  # type: ignore
from common.types import DockerContainer  # type: ignore

from docker.docker import DockerInstance


@pytest.mark.integration
async def test_docker_get_containers_returns_matching_container(
  docker_resource: DockerContainer,
) -> None:
  docker = DockerInstance()

  containers = await docker.get_containers(docker_resource.labels)

  assert len(containers) == 1
  assert containers[0].container_id == docker_resource.container_id
  assert containers[0].status == "running"


@pytest.mark.integration
async def test_docker_stop_and_start_container(docker_resource: DockerContainer) -> None:
  docker = DockerInstance()

  await docker.stop([docker_resource.container_id])
  containers = await docker.get_containers(docker_resource.labels)
  assert containers[0].status == "exited"

  await docker.start(docker_resource.container_id)
  containers = await docker.get_containers(docker_resource.labels)
  assert containers[0].status == "running"


@pytest.mark.integration
async def test_docker_get_containers_by_label_returns_matching_container(
  docker_resource: DockerContainer,
) -> None:
  docker = DockerInstance()
  key_label = next(iter(docker_resource.labels))

  containers = await docker.get_containers_by_label(docker_resource.labels, key_label)

  assert containers == {docker_resource.labels[key_label]: docker_resource}
