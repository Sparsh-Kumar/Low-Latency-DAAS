import asyncio
import json
from hashlib import sha256

from common.types import DockerContainer  # type: ignore


def get_container_label_value(values: list[str]) -> str:
  return json.dumps(values, separators=(",", ":"))


def get_container_label_values(label: str) -> list[str]:
  values = json.loads(label)
  if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
    raise ValueError("Invalid container label.")
  return values


def get_container_name(prefix: str, label_value: str) -> str:
  label_hash = sha256(label_value.encode()).hexdigest()[:24]
  return f"{prefix}-{label_hash}"


class DockerInstance:
  async def _execute(self, *args: str) -> str:
    process = await asyncio.create_subprocess_exec(
      "docker",
      *args,
      stdout=asyncio.subprocess.PIPE,
      stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    if process.returncode:
      raise RuntimeError(f"Docker command failed: {stderr.decode().strip()}")
    return stdout.decode().strip()

  async def get_containers(self, labels: dict[str, str] | None = None) -> list[DockerContainer]:
    args = ["container", "ls", "--all"]
    for key, value in (labels or {}).items():
      args.extend(["--filter", f"label={key}={value}"])
    args.extend(["--format", "{{.ID}}"])
    output = await self._execute(*args)
    container_ids = output.splitlines()
    containers: list[DockerContainer] = []
    for index in range(0, len(container_ids), 100):
      output = await self._execute("container", "inspect", *container_ids[index : index + 100])
      for container in json.loads(output):
        containers.append(
          DockerContainer(
            container_id=container["Id"],
            status=container["State"]["Status"],
            labels=container["Config"]["Labels"] or {},
          )
        )
    return containers

  async def get_containers_by_label(
    self, labels: dict[str, str], key_label: str
  ) -> dict[str, DockerContainer]:
    containers = await self.get_containers(labels)
    containers_by_label: dict[str, DockerContainer] = {}
    for container in containers:
      if any(container.labels.get(key) != value for key, value in labels.items()):
        continue
      label_value = container.labels.get(key_label)
      if not label_value:
        raise ValueError(f"Container label {key_label} is required.")
      if label_value in containers_by_label:
        raise RuntimeError(f"Multiple containers found for {label_value}.")
      containers_by_label[label_value] = container
    return containers_by_label

  async def pull(self, image: str) -> None:
    await self._execute("image", "pull", image)

  async def run(
    self,
    name: str,
    image: str,
    environment: dict[str, str] | None = None,
    labels: dict[str, str] | None = None,
    network: str | None = None,
    command: list[str] | None = None,
  ) -> None:
    args = ["container", "run", "--detach", "--name", name]
    for key, value in (labels or {}).items():
      args.extend(["--label", f"{key}={value}"])
    for key, value in (environment or {}).items():
      args.extend(["--env", f"{key}={value}"])
    if network:
      args.extend(["--network", network])
    args.append(image)
    if command:
      args.extend(command)
    await self._execute(*args)

  async def start(self, container_id: str) -> None:
    await self._execute("container", "start", container_id)

  async def unpause(self, container_id: str) -> None:
    await self._execute("container", "unpause", container_id)

  async def stop(self, container_ids: list[str]) -> None:
    for index in range(0, len(container_ids), 100):
      await self._execute("container", "stop", *container_ids[index : index + 100])

  async def remove(self, container_ids: list[str]) -> None:
    for index in range(0, len(container_ids), 100):
      await self._execute("container", "rm", *container_ids[index : index + 100])
