import asyncio
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest  # type: ignore
from ccxt import RequestTimeout  # type: ignore
from common.types import TradeInformation  # type: ignore
from jobs.live_trades.trades.job import LiveTrades, main


@pytest.mark.unit
async def test_execute_retries_trades_connection_timeout() -> None:
  logger = MagicMock()
  kafka = MagicMock()
  kafka.publish = AsyncMock()
  kafka.close = AsyncMock()
  exchange = MagicMock()
  exchange.watch_trades_for_symbols = AsyncMock(
    side_effect=[RequestTimeout("Timed out"), [{"symbol": "BTC/USDT"}], asyncio.CancelledError()]
  )
  exchange.close = AsyncMock()

  with (
    patch("jobs.live_trades.trades.job.ccxtpro.binance", return_value=exchange),
    patch("jobs.live_trades.trades.job.asyncio.sleep", new_callable=AsyncMock) as sleep,
  ):
    job = LiveTrades(
      "live_trade_job",
      {
        "logger": logger,
        "exchange_id": "binance",
        "exchange_symbols": ["BTC/USDT"],
        "market_type": "spot",
        "kafka": kafka,
        "kafka_topic": "trades",
      },
    )
    with pytest.raises(asyncio.CancelledError):
      await job.execute()

  assert exchange.watch_trades_for_symbols.await_count == 3
  kafka.publish.assert_awaited_once()
  kafka.close.assert_not_awaited()
  exchange.close.assert_awaited_once()
  sleep.assert_awaited_once_with(1)


@pytest.mark.unit
async def test_execute_logs_successful_publishes_at_intervals() -> None:
  logger = MagicMock()
  kafka = MagicMock()
  kafka.publish = AsyncMock()
  exchange = MagicMock()
  exchange.watch_trades_for_symbols = AsyncMock(
    side_effect=[[{"symbol": "BTC/USDT"}] * 4, asyncio.CancelledError()]
  )
  exchange.close = AsyncMock()

  with (
    patch("jobs.live_trades.trades.job.ccxtpro.binance", return_value=exchange),
    patch("jobs.live_trades.trades.job.monotonic", side_effect=[10, 14, 15, 16]),
  ):
    job = LiveTrades(
      "live_trade_job",
      {
        "logger": logger,
        "exchange_id": "binance",
        "exchange_symbols": ["BTC/USDT"],
        "market_type": "spot",
        "kafka": kafka,
        "kafka_topic": "trades",
      },
    )
    assert job._log_interval_seconds == 60
    job._log_interval_seconds = 5
    with pytest.raises(asyncio.CancelledError):
      await job.execute()

  assert kafka.publish.await_count == 4
  assert logger.info.call_args_list == [
    call("Publishing live trades to Kafka exchange=binance topic=trades symbol=BTC/USDT"),
    call("Publishing live trades to Kafka exchange=binance topic=trades symbol=BTC/USDT"),
  ]


@pytest.mark.unit
def test_live_trades_throws_exception_if_job_name_not_provided() -> None:
  with pytest.raises(Exception, match=r"^Job name is required.$"):
    LiveTrades()


@pytest.mark.unit
def test_live_trades_creates_logger_if_logger_not_provided() -> None:
  with (
    patch("jobs.live_trades.trades.job.CustomLogger", autospec=True) as logger_class,
    patch("jobs.live_trades.trades.job.ccxtpro.binance", autospec=True),
  ):
    logger_instance_mock = logger_class.return_value
    live_trades_job = LiveTrades(
      job_name="live_trade_job",
      job_payload={"exchange_id": "binance", "exchange_symbols": [], "market_type": "spot"},
    )

  logger_class.assert_called_once()
  assert live_trades_job._logger is logger_instance_mock


@pytest.mark.unit
def test_live_trades_initializes_exchange_with_market_configuration() -> None:
  logger_instance_mock = MagicMock()

  with patch("jobs.live_trades.trades.job.ccxtpro.binance", autospec=True) as exchange_class:
    LiveTrades(
      job_name="live_trade_job",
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
async def test_live_trades_execute_publishes_each_received_trade_and_closes_exchange() -> None:
  logger_instance_mock = MagicMock()
  exchange_instance_mock = MagicMock()
  exchange_instance_mock.watch_trades_for_symbols = AsyncMock(
    side_effect=[
      [
        {
          "id": "trade-1",
          "symbol": "BTC/USDT",
          "price": 65000.123456789,
          "amount": 0.0123456789,
          "side": "buy",
          "timestamp": 1_700_000_000_000,
        },
        {
          "id": "trade-2",
          "symbol": "BTC/USDT",
          "price": 65001,
          "amount": 0.5,
          "side": "sell",
          "timestamp": 1_700_000_000_001,
        },
      ],
      asyncio.CancelledError(),
    ]
  )
  exchange_instance_mock.close = AsyncMock()
  kafka_instance_mock = MagicMock()
  kafka_instance_mock.publish = AsyncMock()

  with patch("jobs.live_trades.trades.job.ccxtpro.binance", autospec=True) as exchange_class:
    exchange_class.return_value = exchange_instance_mock
    live_trades_job = LiveTrades(
      job_name="live_trade_job",
      job_payload={
        "logger": logger_instance_mock,
        "exchange_id": "binance",
        "exchange_symbols": ["BTC/USDT"],
        "market_type": "spot",
        "kafka": kafka_instance_mock,
        "kafka_topic": "trades",
      },
    )

    with pytest.raises(asyncio.CancelledError):
      await live_trades_job.execute()

  assert exchange_instance_mock.watch_trades_for_symbols.call_args_list == [
    call(["BTC/USDT"]),
    call(["BTC/USDT"]),
  ]
  assert kafka_instance_mock.publish.await_args_list == [
    call(
      "trades",
      "BTC/USDT:spot:binance",
      TradeInformation(
        id="trade-1",
        symbol="BTC/USDT",
        price="65000.1234567890",
        amount="0.0123456789",
        side="buy",
        timestamp=1_700_000_000_000,
      ),
    ),
    call(
      "trades",
      "BTC/USDT:spot:binance",
      TradeInformation(
        id="trade-2",
        symbol="BTC/USDT",
        price="65001.0000000000",
        amount="0.5000000000",
        side="sell",
        timestamp=1_700_000_000_001,
      ),
    ),
  ]
  logger_instance_mock.error.assert_not_called()
  exchange_instance_mock.close.assert_awaited_once()


@pytest.mark.unit
async def test_live_trades_execute_logs_stream_error_and_closes_exchange() -> None:
  logger_instance_mock = MagicMock()
  exchange_instance_mock = MagicMock()
  exchange_instance_mock.watch_trades_for_symbols = AsyncMock(
    side_effect=RuntimeError("WebSocket disconnected.")
  )
  exchange_instance_mock.close = AsyncMock()
  kafka_instance_mock = MagicMock()
  kafka_instance_mock.close = AsyncMock()

  with patch("jobs.live_trades.trades.job.ccxtpro.binance", autospec=True) as exchange_class:
    exchange_class.return_value = exchange_instance_mock
    live_trades_job = LiveTrades(
      job_name="live_trade_job",
      job_payload={
        "logger": logger_instance_mock,
        "exchange_id": "binance",
        "exchange_symbols": ["BTC/USDT"],
        "market_type": "spot",
        "kafka": kafka_instance_mock,
        "kafka_topic": "trades",
      },
    )
    with pytest.raises(RuntimeError, match="WebSocket disconnected."):
      await live_trades_job.execute()

  logger_instance_mock.error.assert_called_once_with(
    "Failed to get trades of exchange=binance, symbols=[['BTC/USDT']] with WebSocket disconnected."
  )
  exchange_instance_mock.close.assert_awaited_once()
  kafka_instance_mock.close.assert_awaited_once()


@pytest.mark.unit
async def test_main_initializes_live_trades_job_from_environment() -> None:
  environment = {
    "EXCHANGE_ID": "binance",
    "MARKET_TYPE": "spot",
    "EXCHANGE_SYMBOLS": "BTC/USDT,ETH/USDT",
    "KAFKA_BOOTSTRAP_SERVERS": "localhost:9092",
    "KAFKA_TOPIC": "trades",
  }
  logger_instance_mock = MagicMock()
  kafka_instance_mock = MagicMock()
  kafka_instance_mock.connect = AsyncMock()
  kafka_instance_mock.create_topic = AsyncMock()
  live_trades_instance_mock = MagicMock()
  live_trades_instance_mock.execute = AsyncMock()

  with (
    patch.dict("os.environ", environment),
    patch("jobs.live_trades.trades.job.CustomLogger", autospec=True) as logger_class,
    patch("jobs.live_trades.trades.job.LiveTrades", autospec=True) as live_trades_class,
    patch("jobs.live_trades.trades.job.KafkaInstance", return_value=kafka_instance_mock),
  ):
    logger_class.return_value = logger_instance_mock
    live_trades_class.return_value = live_trades_instance_mock
    await main()

  live_trades_class.assert_called_once_with(
    job_name="live_trade_job",
    job_payload={
      "logger": logger_instance_mock,
      "exchange_id": "binance",
      "exchange_symbols": ["BTC/USDT", "ETH/USDT"],
      "market_type": "spot",
      "kafka": kafka_instance_mock,
      "kafka_topic": "trades",
    },
  )
  live_trades_instance_mock.execute.assert_awaited_once()
  kafka_instance_mock.connect.assert_awaited_once()
  kafka_instance_mock.create_topic.assert_awaited_once_with("trades")
