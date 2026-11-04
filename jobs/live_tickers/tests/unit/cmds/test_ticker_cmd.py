from unittest.mock import AsyncMock, MagicMock, patch

import pytest  # type: ignore
from common.types import ExchangeConfig, GetSymbolsParams  # type: ignore
from jobs.live_tickers.cmds.ticker_cmd import TickerCmd


@pytest.mark.unit
def test_ticker_cmd_throws_exception_if_cmd_name_not_provided() -> None:
  with pytest.raises(Exception, match=r"^Cmd name is required.$"):
    TickerCmd()


@pytest.mark.unit
async def test_ticker_cmd_start_cmd_returns_exchange_symbols() -> None:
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
  exchange_instance_mock = MagicMock()
  exchange_instance_mock.initialize = AsyncMock()
  exchange_instance_mock.close = AsyncMock()
  exchange_instance_mock.get_symbols.return_value = exchange_symbols

  with patch("jobs.live_tickers.cmds.ticker_cmd.Exchange", autospec=True) as exchange_class_mock:
    exchange_class_mock.return_value = exchange_instance_mock
    ticker_cmd = TickerCmd(
      cmd_name="ticker_cmd",
      cmd_payload={
        "exchange_id": "binance",
        "exchange_name": "binance",
      },
    )
    ticker_cmd_response = await ticker_cmd.start_cmd()

  exchange_class_mock.assert_called_once_with(
    ExchangeConfig(exchange_id="binance", exchange_name="binance")
  )
  exchange_instance_mock.initialize.assert_awaited_once()
  exchange_instance_mock.get_symbols.assert_called_once_with(GetSymbolsParams())
  exchange_instance_mock.close.assert_awaited_once()
  assert ticker_cmd_response.exchange_symbols == exchange_symbols


@pytest.mark.unit
async def test_ticker_cmd_start_cmd_closes_exchange_if_get_symbols_throws_exception() -> None:
  exchange_instance_mock = MagicMock()
  exchange_instance_mock.initialize = AsyncMock()
  exchange_instance_mock.close = AsyncMock()
  exchange_instance_mock.get_symbols.side_effect = RuntimeError("Unable to get symbols.")

  with patch("jobs.live_tickers.cmds.ticker_cmd.Exchange", autospec=True) as exchange_class_mock:
    exchange_class_mock.return_value = exchange_instance_mock
    ticker_cmd = TickerCmd(
      cmd_name="ticker_cmd",
      cmd_payload={
        "exchange_id": "binance",
        "exchange_name": "binance",
      },
    )

    with pytest.raises(RuntimeError, match=r"^Unable to get symbols.$"):
      await ticker_cmd.start_cmd()

  exchange_instance_mock.initialize.assert_awaited_once()
  exchange_instance_mock.close.assert_awaited_once()


@pytest.mark.unit
async def test_ticker_cmd_start_cmd_closes_exchange_if_initialize_throws_exception() -> None:
  exchange_instance_mock = MagicMock()
  exchange_instance_mock.initialize = AsyncMock(
    side_effect=RuntimeError("Unable to initialize exchange.")
  )
  exchange_instance_mock.close = AsyncMock()

  with patch("jobs.live_tickers.cmds.ticker_cmd.Exchange", autospec=True) as exchange_class_mock:
    exchange_class_mock.return_value = exchange_instance_mock
    ticker_cmd = TickerCmd(
      cmd_name="ticker_cmd",
      cmd_payload={
        "exchange_id": "binance",
        "exchange_name": "binance",
      },
    )

    with pytest.raises(RuntimeError, match=r"^Unable to initialize exchange.$"):
      await ticker_cmd.start_cmd()

  exchange_instance_mock.initialize.assert_awaited_once()
  exchange_instance_mock.get_symbols.assert_not_called()
  exchange_instance_mock.close.assert_awaited_once()
