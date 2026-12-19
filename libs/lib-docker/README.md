# lib-docker

Shared asynchronous Docker client for listing, pulling, running, starting,
unpausing, and stopping containers through the Docker CLI. The CLI must be
available and connected to the intended Docker daemon.

## Usage

```python
from docker.docker import DockerInstance


async def list_containers() -> None:
  docker = DockerInstance()
  containers = await docker.get_containers({"app": "market-data"})
  for container in containers:
    print(container.container_id, container.status)
```

Containers can also be indexed by a unique label. The lookup raises an error
when a matching container lacks the label or two containers share its value.

```python
from docker.docker import (
  DockerInstance,
  get_container_label_value,
  get_container_label_values,
  get_container_name,
)


async def find_container() -> None:
  label = get_container_label_value(["example", "worker"])
  name = get_container_name("worker", label)
  values = get_container_label_values(label)
  containers = await DockerInstance().get_containers_by_label({"app": "example"}, "worker")
  print(name, values, containers.get(label))
```

## Tests

Run unit tests from the repository root.

```bash
uv sync --project libs/lib-docker --locked
uv run --project libs/lib-docker --locked pytest libs/lib-docker/tests/unit
```

Integration tests require a running Docker daemon and an image that supports
`sleep`, such as `busybox:1.36`. Set `TEST_DOCKER_IMAGE` before running them.
The tests use the local image when available, pull it otherwise, and remove
their own test containers afterward.

```bash
TEST_DOCKER_IMAGE=busybox:1.36 \
  uv run --project libs/lib-docker --locked pytest libs/lib-docker/tests/integration
```
