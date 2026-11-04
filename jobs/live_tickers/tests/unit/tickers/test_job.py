import asyncio
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest  # type: ignore
from common.types import TickerCmdResponse  # type: ignore
from jobs.live_tickers.tickers.job import LiveTickers, main, scheduler


@pytest.mark.unit
def test_live_tickers_throws_exception_if_job_name_not_provided() -> None:
  with pytest.raises(Exception, match=r"^Job name is required.$"):
    LiveTickers()


@pytest.mark.unit
def test_live_tickers_creates_logger_if_logger_not_provided() -> None:
  logger_instance_mock = MagicMock()

  with patch("jobs.live_tickers.tickers.job.CustomLogger", autospec=True) as logger_class:
    logger_class.return_value = logger_instance_mock
    live_tickers_job = LiveTickers(
      job_name="live_ticker_job",
      job_payload={
        "enabled_exchanges": [],
      },
    )

  logger_class.assert_called_once()
  assert live_tickers_job._logger is logger_instance_mock


@pytest.mark.unit
async def test_live_tickers_execute_processes_enabled_exchange() -> None:
  exchange_symbols = [
    {
      "symbol": "BTC/USDT",
      "base": "BTC",
      "quote": "USDT",
      "type": "spot",
      "exchange_id": "binance",
      "exchange_name": "binance",
    }
  ]
  logger_instance_mock = MagicMock()
  postgres_instance_mock = MagicMock()
  ticker_table_handle_mock = MagicMock()
  ticker_cmd_instance_mock = MagicMock()
  ticker_cmd_instance_mock.start_cmd = AsyncMock(
    return_value=TickerCmdResponse(exchange_symbols=exchange_symbols)
  )

  live_tickers_job = LiveTickers(
    job_name="live_ticker_job",
    job_payload={
      "logger": logger_instance_mock,
      "postgres": postgres_instance_mock,
      "enabled_exchanges": [{"exchange_id": "binance", "enabled": True}],
      "ticker_table_handle": ticker_table_handle_mock,
    },
  )

  with patch("jobs.live_tickers.tickers.job.TickerCmd", autospec=True) as ticker_cmd_class:
    ticker_cmd_class.return_value = ticker_cmd_instance_mock
    await live_tickers_job.execute()

  ticker_cmd_class.assert_called_once_with(
    cmd_name="ticker_cmd",
    cmd_payload={
      "exchange_id": "binance",
      "exchange_name": "binance",
    },
  )
  ticker_cmd_instance_mock.start_cmd.assert_awaited_once()
  logger_instance_mock.info.assert_called_once_with("binance (binance) - 1")
  postgres_instance_mock.delete_many.assert_called_once_with(
    ticker_table_handle_mock,
    {
      "exchange_id": "binance",
      "exchange_name": "binance",
    },
  )
  postgres_instance_mock.insert_many.assert_called_once_with(
    ticker_table_handle_mock, exchange_symbols
  )


@pytest.mark.unit
async def test_live_tickers_execute_does_not_process_exchange_if_none_are_enabled() -> None:
  logger_instance_mock = MagicMock()
  postgres_instance_mock = MagicMock()

  live_tickers_job = LiveTickers(
    job_name="live_ticker_job",
    job_payload={
      "logger": logger_instance_mock,
      "postgres": postgres_instance_mock,
      "enabled_exchanges": [],
      "ticker_table_handle": MagicMock(),
    },
  )

  with patch("jobs.live_tickers.tickers.job.TickerCmd", autospec=True) as ticker_cmd_class:
    await live_tickers_job.execute()

  ticker_cmd_class.assert_not_called()
  logger_instance_mock.info.assert_not_called()
  postgres_instance_mock.delete_many.assert_not_called()
  postgres_instance_mock.insert_many.assert_not_called()


@pytest.mark.unit
async def test_live_tickers_execute_processes_multiple_enabled_exchanges() -> None:
  binance_symbols = [
    {
      "symbol": "BTC/USDT",
      "base": "BTC",
      "quote": "USDT",
      "type": "spot",
      "exchange_id": "binance",
      "exchange_name": "binance",
    }
  ]
  bybit_symbols = [
    {
      "symbol": "ETH/USDT",
      "base": "ETH",
      "quote": "USDT",
      "type": "spot",
      "exchange_id": "bybit",
      "exchange_name": "bybit",
    }
  ]
  logger_instance_mock = MagicMock()
  postgres_instance_mock = MagicMock()
  ticker_table_handle_mock = MagicMock()
  ticker_cmd_instance_mock = MagicMock()
  ticker_cmd_instance_mock.start_cmd = AsyncMock(
    side_effect=[
      TickerCmdResponse(exchange_symbols=binance_symbols),
      TickerCmdResponse(exchange_symbols=bybit_symbols),
    ]
  )
  live_tickers_job = LiveTickers(
    job_name="live_ticker_job",
    job_payload={
      "logger": logger_instance_mock,
      "postgres": postgres_instance_mock,
      "enabled_exchanges": [
        {"exchange_id": "binance", "enabled": True},
        {"exchange_id": "bybit", "enabled": True},
      ],
      "ticker_table_handle": ticker_table_handle_mock,
    },
  )

  with patch("jobs.live_tickers.tickers.job.TickerCmd", autospec=True) as ticker_cmd_class:
    ticker_cmd_class.return_value = ticker_cmd_instance_mock
    await live_tickers_job.execute()

  assert ticker_cmd_class.call_args_list == [
    call(
      cmd_name="ticker_cmd",
      cmd_payload={"exchange_id": "binance", "exchange_name": "binance"},
    ),
    call(
      cmd_name="ticker_cmd",
      cmd_payload={"exchange_id": "bybit", "exchange_name": "bybit"},
    ),
  ]
  assert postgres_instance_mock.delete_many.call_args_list == [
    call(
      ticker_table_handle_mock,
      {"exchange_id": "binance", "exchange_name": "binance"},
    ),
    call(
      ticker_table_handle_mock,
      {"exchange_id": "bybit", "exchange_name": "bybit"},
    ),
  ]
  assert postgres_instance_mock.insert_many.call_args_list == [
    call(ticker_table_handle_mock, binance_symbols),
    call(ticker_table_handle_mock, bybit_symbols),
  ]


@pytest.mark.unit
async def test_live_tickers_execute_does_not_update_database_if_command_fails() -> None:
  logger_instance_mock = MagicMock()
  postgres_instance_mock = MagicMock()
  ticker_cmd_instance_mock = MagicMock()
  ticker_cmd_instance_mock.start_cmd = AsyncMock(side_effect=RuntimeError("Unable to get symbols."))
  live_tickers_job = LiveTickers(
    job_name="live_ticker_job",
    job_payload={
      "logger": logger_instance_mock,
      "postgres": postgres_instance_mock,
      "enabled_exchanges": [{"exchange_id": "binance", "enabled": True}],
      "ticker_table_handle": MagicMock(),
    },
  )

  with patch("jobs.live_tickers.tickers.job.TickerCmd", autospec=True) as ticker_cmd_class:
    ticker_cmd_class.return_value = ticker_cmd_instance_mock

    with pytest.raises(RuntimeError, match=r"^Unable to get symbols.$"):
      await live_tickers_job.execute()

  logger_instance_mock.info.assert_not_called()
  postgres_instance_mock.delete_many.assert_not_called()
  postgres_instance_mock.insert_many.assert_not_called()


@pytest.mark.unit
async def test_main_initializes_database_and_executes_live_tickers_job() -> None:
  database_handle_mock = MagicMock()
  exchange_table_handle_mock = MagicMock()
  ticker_table_handle_mock = MagicMock()
  enabled_exchanges = [{"exchange_id": "binance", "enabled": True}]
  postgres_instance_mock = MagicMock()
  postgres_instance_mock.get_database.return_value = database_handle_mock
  postgres_instance_mock.get_table.side_effect = [
    exchange_table_handle_mock,
    ticker_table_handle_mock,
  ]
  postgres_instance_mock.find_many.return_value = enabled_exchanges
  logger_instance_mock = MagicMock()
  live_tickers_instance_mock = MagicMock()
  live_tickers_instance_mock.execute = AsyncMock()

  environment = {
    "POSTGRES_DATABASE_URI": "postgresql://root_user:root_pwd@localhost:5433/postgres",
    "APPLICATION_DATABASE_NAME": "master_database",
    "ENABLED_EXCHANGES_TABLE_NAME": "exchanges",
    "TICKERS_TABLE_NAME": "tickers",
  }

  with (
    patch.dict("os.environ", environment),
    patch(
      "jobs.live_tickers.tickers.job.PostgresDatabase", autospec=True
    ) as postgres_database_class,
    patch("jobs.live_tickers.tickers.job.CustomLogger", autospec=True) as logger_class,
    patch("jobs.live_tickers.tickers.job.LiveTickers", autospec=True) as live_tickers_class,
  ):
    postgres_database_class.return_value = postgres_instance_mock
    logger_class.return_value = logger_instance_mock
    live_tickers_class.return_value = live_tickers_instance_mock
    await main()

  postgres_database_class.assert_called_once_with(environment["POSTGRES_DATABASE_URI"])
  postgres_instance_mock.initialize.assert_called_once()
  postgres_instance_mock.get_database.assert_called_once_with("master_database")
  assert postgres_instance_mock.get_table.call_args_list == [
    ((database_handle_mock, "exchanges"),),
    ((database_handle_mock, "tickers"),),
  ]
  postgres_instance_mock.find_many.assert_called_once_with(exchange_table_handle_mock)
  live_tickers_class.assert_called_once_with(
    job_name="live_ticker_job",
    job_payload={
      "logger": logger_instance_mock,
      "postgres": postgres_instance_mock,
      "database": database_handle_mock,
      "enabled_exchanges": enabled_exchanges,
      "exchange_table_handle": exchange_table_handle_mock,
      "ticker_table_handle": ticker_table_handle_mock,
    },
  )
  live_tickers_instance_mock.execute.assert_awaited_once()


@pytest.mark.unit
async def test_scheduler_logs_exception_and_waits_before_next_execution() -> None:
  logger_instance_mock = MagicMock()
  main_mock = AsyncMock(side_effect=RuntimeError("Job execution failed."))
  sleep_mock = AsyncMock(side_effect=asyncio.CancelledError())

  with (
    patch("jobs.live_tickers.tickers.job.CustomLogger", autospec=True) as logger_class,
    patch("jobs.live_tickers.tickers.job.main", main_mock),
    patch("jobs.live_tickers.tickers.job.asyncio.sleep", sleep_mock),
  ):
    logger_class.return_value = logger_instance_mock

    with pytest.raises(asyncio.CancelledError):
      await scheduler(1)

  main_mock.assert_awaited_once()
  logger_instance_mock.error.assert_called_once_with(
    "Error executing main job: Job execution failed."
  )
  sleep_mock.assert_awaited_once_with(60)


@pytest.mark.unit
async def test_scheduler_waits_before_next_execution_if_main_completes() -> None:
  logger_instance_mock = MagicMock()
  main_mock = AsyncMock()
  sleep_mock = AsyncMock(side_effect=asyncio.CancelledError())

  with (
    patch("jobs.live_tickers.tickers.job.CustomLogger", autospec=True) as logger_class,
    patch("jobs.live_tickers.tickers.job.main", main_mock),
    patch("jobs.live_tickers.tickers.job.asyncio.sleep", sleep_mock),
  ):
    logger_class.return_value = logger_instance_mock

    with pytest.raises(asyncio.CancelledError):
      await scheduler(5)

  main_mock.assert_awaited_once()
  logger_instance_mock.error.assert_not_called()
  sleep_mock.assert_awaited_once_with(300)
