import asyncio
import os

from common.base_job import BaseJob  # type: ignore
from logger.logger import CustomLogger  # type: ignore


class LiveTrades(BaseJob):
  async def execute(self) -> None:
    pass


async def main() -> None:
  exchange_id: str | None = os.getenv("EXCHANGE_ID")
  market_type: str | None = os.getenv("MARKET_TYPE")
  exchange_symbols: list[str] = os.getenv("EXCHANGE_SYMBOLS").split(",")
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
