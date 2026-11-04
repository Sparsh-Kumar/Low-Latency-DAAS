import asyncio
import os
from typing import Any

import ccxt.pro as ccxtpro  # type: ignore
from common.base_job import BaseJob  # type: ignore
from common.types import TradeInformation  # type: ignore
from logger.logger import CustomLogger  # type: ignore


class LiveTrades(BaseJob):
  def __init__(
    self, job_name: str | None = None, job_payload: dict[str, Any] | None = None
  ) -> None:
    super().__init__(job_name, job_payload)
    self._logger: CustomLogger | None = self._job_payload.get("logger", None)
    self._exchange_id: str | None = self._job_payload.get("exchange_id", None)
    self._exchange_symbols: list[str] | None = self._job_payload.get("exchange_symbols", None)
    self._market_type: str | None = self._job_payload.get("market_type", None)
    if not self._logger:
      self._logger = CustomLogger()
    self._exchange_config: dict[str, Any] = {
      "enableRateLimit": True,
      "options": {
        "defaultType": self._market_type,
        "newUpdates": True,
      },
    }
    self._exchange = getattr(ccxtpro, self._exchange_id)(self._exchange_config)

  async def execute(self) -> None:
    try:
      while True:
        live_trades = await self._exchange.watch_trades_for_symbols(self._exchange_symbols)
        for live_trade in live_trades:
          price = live_trade.get("price", 0)
          amount = live_trade.get("amount", 0)
          trade_information: TradeInformation = TradeInformation(
            id=live_trade.get("id"),
            symbol=live_trade.get("symbol"),
            price=f"{price:.10f}",
            amount=f"{amount:.10f}",
            side=live_trade.get("side"),
            timestamp=live_trade.get("timestamp"),
          )
          # Push into some stream (Redis stream or Kafka -> To be decided)
          print(trade_information, flush=True)
    except Exception as e:
      self._logger.error(
        f"Failed to get trades of exchange={self._exchange_id}, "
        f"symbols=[{self._exchange_symbols}] with {e}"
      )
    finally:
      await self._exchange.close()


async def main() -> None:
  exchange_id: str | None = os.getenv("EXCHANGE_ID")
  market_type: str | None = os.getenv("MARKET_TYPE")
  exchange_symbols: list[str] = os.getenv("EXCHANGE_SYMBOLS").split(",")

  if not exchange_id:
    raise Exception("Exchange Id is required.")
  if not market_type:
    raise Exception("Market type is required.")
  if not exchange_symbols or not len(exchange_symbols):
    raise Exception("Exchange symbols are required.")

  logger: CustomLogger = CustomLogger()
  live_trades_job: LiveTrades = LiveTrades(
    job_name="live_trade_job",
    job_payload={
      "logger": logger,
      "exchange_id": exchange_id,
      "exchange_symbols": exchange_symbols,
      "market_type": market_type,
    },
  )
  await live_trades_job.execute()


if __name__ == "__main__":
  asyncio.run(main())
