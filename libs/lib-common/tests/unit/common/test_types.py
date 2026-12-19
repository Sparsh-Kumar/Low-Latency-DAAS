import pytest  # type: ignore

from common.types import DockerContainer, DockerContainerStatus, MarketStream


@pytest.mark.unit
def test_market_streams_are_distinct_by_exchange_market_symbol_and_type() -> None:
  stream = MarketStream("binance", "spot", "BTC/USDT", "orderbooks")
  streams = {
    stream,
    MarketStream("binance", "spot", "BTC/USDT", "orderbooks"),
    MarketStream("binance", "spot", "BTC/USDT", "trades"),
    MarketStream("bybit", "spot", "BTC/USDT", "orderbooks"),
  }

  assert len(streams) == 3


@pytest.mark.unit
def test_docker_containers_have_independent_labels() -> None:
  first_container = DockerContainer("first", "running")
  second_container = DockerContainer("second", "exited")
  first_container.labels["app"] = "market-data"

  assert second_container.labels == {}


@pytest.mark.unit
def test_docker_container_status_matches_docker_status_values() -> None:
  assert DockerContainerStatus.RUNNING == "running"
  assert DockerContainerStatus.RESTARTING == "restarting"
  assert DockerContainerStatus.PAUSED == "paused"
  assert DockerContainerStatus("exited") is DockerContainerStatus.EXITED
