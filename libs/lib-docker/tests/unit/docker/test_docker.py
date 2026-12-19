import json
from unittest.mock import AsyncMock, patch

import pytest  # type: ignore
from common.types import DockerContainer  # type: ignore

from docker.docker import (
  DockerInstance,
  get_container_label_value,
  get_container_label_values,
  get_container_name,
)


@pytest.mark.unit
async def test_docker_get_containers_filters_and_inspects_containers() -> None:
  inspection = [
    {
      "Id": "container-id",
      "Config": {"Labels": {"app": "market-data"}},
      "State": {"Status": "running"},
    }
  ]
  docker = DockerInstance()
  with patch("docker.docker.DockerInstance._execute", new_callable=AsyncMock) as execute:
    execute.side_effect = ["container-id", json.dumps(inspection)]
    containers = await docker.get_containers({"app": "market-data"})

  assert containers == [DockerContainer("container-id", "running", {"app": "market-data"})]
  assert execute.await_args_list[0].args == (
    "container",
    "ls",
    "--all",
    "--filter",
    "label=app=market-data",
    "--format",
    "{{.ID}}",
  )
  assert execute.await_args_list[1].args == ("container", "inspect", "container-id")


@pytest.mark.unit
async def test_docker_get_containers_handles_empty_results_and_labels() -> None:
  docker = DockerInstance()
  with patch("docker.docker.DockerInstance._execute", new_callable=AsyncMock) as execute:
    execute.return_value = ""
    assert await docker.get_containers() == []
  execute.assert_awaited_once_with("container", "ls", "--all", "--format", "{{.ID}}")

  inspection = [{"Id": "one", "Config": {"Labels": None}, "State": {"Status": "exited"}}]
  with patch("docker.docker.DockerInstance._execute", new_callable=AsyncMock) as execute:
    execute.side_effect = ["one", json.dumps(inspection)]
    assert await docker.get_containers() == [DockerContainer("one", "exited")]


@pytest.mark.unit
async def test_docker_run_passes_configuration_to_container() -> None:
  docker = DockerInstance()
  with patch("docker.docker.DockerInstance._execute", new_callable=AsyncMock) as execute:
    await docker.run(
      "market-data",
      "registry/orderbooks:1",
      {"EXCHANGE_ID": "binance", "EXCHANGE_SYMBOLS": "BTC/USDT:USDT"},
      {"app": "market-data"},
      "market-network",
      ["sleep", "300"],
    )

  execute.assert_awaited_once_with(
    "container",
    "run",
    "--detach",
    "--name",
    "market-data",
    "--label",
    "app=market-data",
    "--env",
    "EXCHANGE_ID=binance",
    "--env",
    "EXCHANGE_SYMBOLS=BTC/USDT:USDT",
    "--network",
    "market-network",
    "registry/orderbooks:1",
    "sleep",
    "300",
  )


@pytest.mark.unit
async def test_docker_pull_start_and_unpause_commands() -> None:
  docker = DockerInstance()
  with patch("docker.docker.DockerInstance._execute", new_callable=AsyncMock) as execute:
    await docker.pull("registry/orderbooks:1")
    await docker.start("container-id")
    await docker.unpause("container-id")

  assert [args.args for args in execute.await_args_list] == [
    ("image", "pull", "registry/orderbooks:1"),
    ("container", "start", "container-id"),
    ("container", "unpause", "container-id"),
  ]


@pytest.mark.unit
async def test_docker_execute_raises_on_docker_command_failure() -> None:
  process = AsyncMock()
  process.returncode = 1
  process.communicate.return_value = (b"", b"Docker unavailable")
  with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=process):
    with pytest.raises(RuntimeError, match="Docker unavailable"):
      await DockerInstance().pull("registry/orderbooks:1")


@pytest.mark.unit
async def test_docker_stop_splits_large_container_lists() -> None:
  docker = DockerInstance()
  container_ids = [str(index) for index in range(101)]
  with patch("docker.docker.DockerInstance._execute", new_callable=AsyncMock) as execute:
    await docker.stop(container_ids)

  assert execute.await_count == 2
  assert execute.await_args_list[0].args == ("container", "stop", *container_ids[:100])
  assert execute.await_args_list[1].args == ("container", "stop", container_ids[100])


@pytest.mark.unit
async def test_docker_get_containers_by_label_returns_matching_containers() -> None:
  labels = {"app": "market-data"}
  containers = [
    DockerContainer("one", "running", {"app": "market-data", "stream": "books"}),
    DockerContainer("two", "exited", {"app": "market-data", "stream": "trades"}),
    DockerContainer("other", "running", {"app": "other", "stream": "books"}),
  ]
  docker = DockerInstance()
  with patch("docker.docker.DockerInstance.get_containers", new_callable=AsyncMock) as get:
    get.return_value = containers
    assert await docker.get_containers_by_label(labels, "stream") == {
      "books": containers[0],
      "trades": containers[1],
    }

  get.assert_awaited_once_with(labels)


@pytest.mark.unit
async def test_docker_get_containers_by_label_rejects_missing_and_duplicate_labels() -> None:
  docker = DockerInstance()
  with patch("docker.docker.DockerInstance.get_containers", new_callable=AsyncMock) as get:
    get.return_value = [DockerContainer("one", "running", {"app": "market-data"})]
    with pytest.raises(ValueError, match="Container label stream is required"):
      await docker.get_containers_by_label({"app": "market-data"}, "stream")

    get.return_value = [
      DockerContainer("one", "running", {"stream": "books"}),
      DockerContainer("two", "running", {"stream": "books"}),
    ]
    with pytest.raises(RuntimeError, match="Multiple containers found for books"):
      await docker.get_containers_by_label({}, "stream")


@pytest.mark.unit
def test_container_label_values_round_trip_and_name_is_stable() -> None:
  values = ["binance", "spot", "BTC/USDT", "orderbooks"]
  label = get_container_label_value(values)

  assert label == '["binance","spot","BTC/USDT","orderbooks"]'
  assert get_container_label_values(label) == values
  assert get_container_label_values(get_container_label_value(["", "value"])) == ["", "value"]
  assert get_container_label_values(get_container_label_value([])) == []
  assert get_container_name("live-orderbooks", label) == "live-orderbooks-d6d51022b5f85865c172588e"
  assert get_container_name("live-trades", label) != get_container_name("live-orderbooks", label)


@pytest.mark.unit
@pytest.mark.parametrize("label", ["invalid", "{}", '"value"', '["one", 2]'])
def test_container_label_values_reject_invalid_labels(label: str) -> None:
  with pytest.raises(ValueError):
    get_container_label_values(label)
