from unittest.mock import AsyncMock, MagicMock, patch

import pytest  # type: ignore
from common.types import TickerCmdResponse  # type: ignore
from database.postgres_database import PostgresDatabase  # type: ignore
from jobs.live_tickers.tests.typings import LiveTickersPostgresResource
from jobs.live_tickers.tickers.job import LiveTickers


@pytest.mark.integration
async def test_live_tickers_execute_replaces_existing_exchange_tickers(
  postgres_test_connection_uri: str,
  live_tickers_postgres_resource: LiveTickersPostgresResource,
) -> None:
  exchange_symbols = [
    {
      "symbol": "BTC/USDT",
      "base": "BTC",
      "quote": "USDT",
      "type": "spot",
      "exchange_id": "binance",
      "exchange_name": "binance",
    },
    {
      "symbol": "ETH/USDT",
      "base": "ETH",
      "quote": "USDT",
      "type": "spot",
      "exchange_id": "binance",
      "exchange_name": "binance",
    },
  ]
  postgres_database = PostgresDatabase(postgres_test_connection_uri)
  enabled_exchanges = postgres_database.find_many(
    live_tickers_postgres_resource.exchange_table,
    {"enabled": True},
  )
  logger_instance_mock = MagicMock()
  ticker_cmd_instance_mock = MagicMock()
  ticker_cmd_instance_mock.start_cmd = AsyncMock(
    return_value=TickerCmdResponse(exchange_symbols=exchange_symbols)
  )
  live_tickers_job = LiveTickers(
    job_name="live_ticker_job",
    job_payload={
      "logger": logger_instance_mock,
      "postgres": postgres_database,
      "database": live_tickers_postgres_resource.database,
      "enabled_exchanges": enabled_exchanges,
      "exchange_table_handle": live_tickers_postgres_resource.exchange_table,
      "ticker_table_handle": live_tickers_postgres_resource.ticker_table,
    },
  )

  with patch("jobs.live_tickers.tickers.job.TickerCmd", autospec=True) as ticker_cmd_class:
    ticker_cmd_class.return_value = ticker_cmd_instance_mock
    await live_tickers_job.execute()

  inserted_tickers = postgres_database.find_many(
    live_tickers_postgres_resource.ticker_table,
    {"exchange_id": "binance"},
  )

  assert len(inserted_tickers) == len(exchange_symbols)
  assert {ticker["symbol"] for ticker in inserted_tickers} == {
    "BTC/USDT",
    "ETH/USDT",
  }
  assert all(ticker["symbol"] != "OLD/USDT" for ticker in inserted_tickers)
  logger_instance_mock.info.assert_called_once_with("binance (binance) - 2")


@pytest.mark.integration
async def test_live_tickers_execute_does_not_delete_other_exchange_tickers(
  postgres_test_connection_uri: str,
  live_tickers_postgres_resource: LiveTickersPostgresResource,
) -> None:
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
  bybit_ticker = {
    "symbol": "ETH/USDT",
    "base": "ETH",
    "quote": "USDT",
    "type": "spot",
    "exchange_id": "bybit",
    "exchange_name": "bybit",
  }
  postgres_database = PostgresDatabase(postgres_test_connection_uri)
  postgres_database.insert_one(
    live_tickers_postgres_resource.ticker_table,
    bybit_ticker,
  )
  enabled_exchanges = postgres_database.find_many(
    live_tickers_postgres_resource.exchange_table,
    {"enabled": True},
  )
  ticker_cmd_instance_mock = MagicMock()
  ticker_cmd_instance_mock.start_cmd = AsyncMock(
    return_value=TickerCmdResponse(exchange_symbols=binance_symbols)
  )
  live_tickers_job = LiveTickers(
    job_name="live_ticker_job",
    job_payload={
      "logger": MagicMock(),
      "postgres": postgres_database,
      "enabled_exchanges": enabled_exchanges,
      "ticker_table_handle": live_tickers_postgres_resource.ticker_table,
    },
  )

  with patch("jobs.live_tickers.tickers.job.TickerCmd", autospec=True) as ticker_cmd_class:
    ticker_cmd_class.return_value = ticker_cmd_instance_mock
    await live_tickers_job.execute()

  bybit_tickers = postgres_database.find_many(
    live_tickers_postgres_resource.ticker_table,
    {"exchange_id": "bybit"},
  )

  assert len(bybit_tickers) == 1
  assert bybit_tickers[0]["symbol"] == bybit_ticker["symbol"]


@pytest.mark.integration
async def test_live_tickers_execute_keeps_existing_tickers_if_none_are_enabled(
  postgres_test_connection_uri: str,
  live_tickers_postgres_resource: LiveTickersPostgresResource,
) -> None:
  postgres_database = PostgresDatabase(postgres_test_connection_uri)
  live_tickers_job = LiveTickers(
    job_name="live_ticker_job",
    job_payload={
      "logger": MagicMock(),
      "postgres": postgres_database,
      "enabled_exchanges": [],
      "ticker_table_handle": live_tickers_postgres_resource.ticker_table,
    },
  )

  with patch("jobs.live_tickers.tickers.job.TickerCmd", autospec=True) as ticker_cmd_class:
    await live_tickers_job.execute()

  existing_tickers = postgres_database.find_many(
    live_tickers_postgres_resource.ticker_table,
    {"exchange_id": "binance"},
  )

  ticker_cmd_class.assert_not_called()
  assert len(existing_tickers) == 1
  assert existing_tickers[0]["symbol"] == "OLD/USDT"
