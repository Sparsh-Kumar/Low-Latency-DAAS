import asyncio
import os
from typing import Any

import ccxt.pro as ccxtpro  # type: ignore
from common.base_job import BaseJob  # type: ignore
from common.types import OrderbookInformation  # type: ignore
from logger.logger import CustomLogger  # type: ignore


class LiveOrderbooks(BaseJob):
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
        live_orderbook = await self._exchange.watch_order_book_for_symbols(self._exchange_symbols)
        symbol = live_orderbook.get("symbol", "")
        bids = live_orderbook.get("bids", [])
        asks = live_orderbook.get("asks", [])
        top_bid_price, top_bid_amnt = bids[0] if bids else (0, 0)
        top_ask_price, top_ask_amnt = asks[0] if asks else (0, 0)
        orderbook_information: OrderbookInformation = OrderbookInformation(
          symbol=symbol,
          timestamp=live_orderbook.get("timestamp"),
          nonce=live_orderbook.get("nonce"),
          top_bid=f"{top_bid_price:.10f}",
          top_bid_amnt=f"{top_bid_amnt:.10f}",
          top_ask=f"{top_ask_price:.10f}",
          top_ask_amnt=f"{top_ask_amnt:.10f}",
          bids=bids,
          asks=asks,
        )
        # Push into some stream (Redis stream or Kafka -> To be decided)
        print(orderbook_information, flush=True)
    except Exception as e:
      self._logger.error(
        f"Failed to get orderbooks of exchange={self._exchange_id}, "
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
  live_orderbooks_job: LiveOrderbooks = LiveOrderbooks(
    job_name="live_orderbook_job",
    job_payload={
      "logger": logger,
      "exchange_id": exchange_id,
      "exchange_symbols": exchange_symbols,
      "market_type": market_type,
    },
  )
  await live_orderbooks_job.execute()


if __name__ == "__main__":
  asyncio.run(main())
