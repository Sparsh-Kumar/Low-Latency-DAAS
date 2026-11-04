import asyncio
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest  # type: ignore
from jobs.live_orderbooks.orderbooks.job import LiveOrderbooks, main


@pytest.mark.unit
def test_live_orderbooks_throws_exception_if_job_name_not_provided() -> None:
  with pytest.raises(Exception, match=r"^Job name is required.$"):
    LiveOrderbooks()


@pytest.mark.unit
def test_live_orderbooks_creates_logger_if_logger_not_provided() -> None:
  with (
    patch("jobs.live_orderbooks.orderbooks.job.CustomLogger", autospec=True) as logger_class,
    patch("jobs.live_orderbooks.orderbooks.job.ccxtpro.binance", autospec=True),
  ):
    logger_instance_mock = logger_class.return_value
    live_orderbooks_job = LiveOrderbooks(
      job_name="live_orderbook_job",
      job_payload={
        "exchange_id": "binance",
        "exchange_symbols": [],
        "market_type": "spot",
      },
    )

  logger_class.assert_called_once()
  assert live_orderbooks_job._logger is logger_instance_mock


@pytest.mark.unit
def test_live_orderbooks_initializes_exchange_with_market_configuration() -> None:
  logger_instance_mock = MagicMock()

  with patch(
    "jobs.live_orderbooks.orderbooks.job.ccxtpro.binance", autospec=True
  ) as exchange_class:
    LiveOrderbooks(
      job_name="live_orderbook_job",
      job_payload={
        "logger": logger_instance_mock,
        "exchange_id": "binance",
        "exchange_symbols": ["BTC/USDT"],
        "market_type": "spot",
      },
    )

  exchange_class.assert_called_once_with(
    {
      "enableRateLimit": True,
      "options": {"defaultType": "spot", "newUpdates": True},
    }
  )


@pytest.mark.unit
async def test_live_orderbooks_execute_prints_received_orderbook_and_closes_exchange(
  capsys: pytest.CaptureFixture[str],
) -> None:
  logger_instance_mock = MagicMock()
  exchange_instance_mock = MagicMock()
  exchange_instance_mock.watch_order_book_for_symbols = AsyncMock(
    side_effect=[
      {
        "symbol": "BTC/USDT",
        "timestamp": 1_700_000_000_000,
        "nonce": 123,
        "bids": [[65000.123456789, 0.5], [64999, 1.2]],
        "asks": [[65001.123456789, 0.75], [65002, 1.4]],
      },
      asyncio.CancelledError(),
    ]
  )
  exchange_instance_mock.close = AsyncMock()

  with patch(
    "jobs.live_orderbooks.orderbooks.job.ccxtpro.binance", autospec=True
  ) as exchange_class:
    exchange_class.return_value = exchange_instance_mock
    live_orderbooks_job = LiveOrderbooks(
      job_name="live_orderbook_job",
      job_payload={
        "logger": logger_instance_mock,
        "exchange_id": "binance",
        "exchange_symbols": ["BTC/USDT"],
        "market_type": "spot",
      },
    )

    with pytest.raises(asyncio.CancelledError):
      await live_orderbooks_job.execute()

  exchange_instance_mock.watch_order_book_for_symbols.assert_has_awaits(
    [call(["BTC/USDT"]), call(["BTC/USDT"])]
  )
  output = capsys.readouterr().out
  assert "symbol='BTC/USDT'" in output
  assert "top_bid='65000.1234567890'" in output
  assert "top_bid_amnt='0.5000000000'" in output
  assert "top_ask='65001.1234567890'" in output
  assert "top_ask_amnt='0.7500000000'" in output
  logger_instance_mock.error.assert_not_called()
  exchange_instance_mock.close.assert_awaited_once()


@pytest.mark.unit
async def test_live_orderbooks_execute_handles_empty_bid_and_ask_lists(
  capsys: pytest.CaptureFixture[str],
) -> None:
  logger_instance_mock = MagicMock()
  exchange_instance_mock = MagicMock()
  exchange_instance_mock.watch_order_book_for_symbols = AsyncMock(
    side_effect=[
      {"symbol": "BTC/USDT", "timestamp": None, "nonce": None, "bids": [], "asks": []},
      asyncio.CancelledError(),
    ]
  )
  exchange_instance_mock.close = AsyncMock()

  with patch(
    "jobs.live_orderbooks.orderbooks.job.ccxtpro.binance", autospec=True
  ) as exchange_class:
    exchange_class.return_value = exchange_instance_mock
    live_orderbooks_job = LiveOrderbooks(
      job_name="live_orderbook_job",
      job_payload={
        "logger": logger_instance_mock,
        "exchange_id": "binance",
        "exchange_symbols": ["BTC/USDT"],
        "market_type": "spot",
      },
    )

    with pytest.raises(asyncio.CancelledError):
      await live_orderbooks_job.execute()

  output = capsys.readouterr().out
  assert "top_bid='0.0000000000'" in output
  assert "top_bid_amnt='0.0000000000'" in output
  assert "top_ask='0.0000000000'" in output
  assert "top_ask_amnt='0.0000000000'" in output
  exchange_instance_mock.close.assert_awaited_once()


@pytest.mark.unit
async def test_live_orderbooks_execute_logs_stream_error_and_closes_exchange() -> None:
  logger_instance_mock = MagicMock()
  exchange_instance_mock = MagicMock()
  exchange_instance_mock.watch_order_book_for_symbols = AsyncMock(
    side_effect=RuntimeError("WebSocket disconnected.")
  )
  exchange_instance_mock.close = AsyncMock()

  with patch(
    "jobs.live_orderbooks.orderbooks.job.ccxtpro.binance", autospec=True
  ) as exchange_class:
    exchange_class.return_value = exchange_instance_mock
    live_orderbooks_job = LiveOrderbooks(
      job_name="live_orderbook_job",
      job_payload={
        "logger": logger_instance_mock,
        "exchange_id": "binance",
        "exchange_symbols": ["BTC/USDT"],
        "market_type": "spot",
      },
    )
    await live_orderbooks_job.execute()

  logger_instance_mock.error.assert_called_once_with(
    "Failed to get orderbooks of exchange=binance, symbols=[['BTC/USDT']] "
    "with WebSocket disconnected."
  )
  exchange_instance_mock.close.assert_awaited_once()


@pytest.mark.unit
async def test_main_initializes_live_orderbooks_job_from_environment() -> None:
  environment = {
    "EXCHANGE_ID": "binance",
    "MARKET_TYPE": "spot",
    "EXCHANGE_SYMBOLS": "BTC/USDT,ETH/USDT",
  }
  logger_instance_mock = MagicMock()
  live_orderbooks_instance_mock = MagicMock()
  live_orderbooks_instance_mock.execute = AsyncMock()

  with (
    patch.dict("os.environ", environment),
    patch("jobs.live_orderbooks.orderbooks.job.CustomLogger", autospec=True) as logger_class,
    patch(
      "jobs.live_orderbooks.orderbooks.job.LiveOrderbooks", autospec=True
    ) as live_orderbooks_class,
  ):
    logger_class.return_value = logger_instance_mock
    live_orderbooks_class.return_value = live_orderbooks_instance_mock
    await main()

  live_orderbooks_class.assert_called_once_with(
    job_name="live_orderbook_job",
    job_payload={
      "logger": logger_instance_mock,
      "exchange_id": "binance",
      "exchange_symbols": ["BTC/USDT", "ETH/USDT"],
      "market_type": "spot",
    },
  )
  live_orderbooks_instance_mock.execute.assert_awaited_once()
