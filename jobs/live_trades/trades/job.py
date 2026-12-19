import asyncio
import os
from time import monotonic
from typing import Any

import ccxt.pro as ccxtpro  # type: ignore
from common.base_job import BaseJob  # type: ignore
from common.kafka import KafkaInstance  # type: ignore
from common.types import TradeInformation  # type: ignore
from logger.logger import CustomLogger  # type: ignore


class LiveTrades(BaseJob):
  def __init__(
    self, job_name: str | None = None, job_payload: dict[str, Any] | None = None
  ) -> None:
    super().__init__(job_name, job_payload)
    self._log_interval_seconds: int = 60
    self._logger: CustomLogger | None = self._job_payload.get("logger", None)
    self._exchange_id: str | None = self._job_payload.get("exchange_id", None)
    self._exchange_symbols: list[str] | None = self._job_payload.get("exchange_symbols", None)
    self._market_type: str | None = self._job_payload.get("market_type", None)
    self._kafka: KafkaInstance | None = self._job_payload.get("kafka", None)
    self._kafka_topic: str | None = self._job_payload.get("kafka_topic", None)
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
    next_log_at: float | None = None
    try:
      while True:
        try:
          live_trades = await self._exchange.watch_trades_for_symbols(self._exchange_symbols)
        except (ccxtpro.NetworkError, ConnectionError) as e:
          self._logger.warning(
            f"Retrying trades for exchange={self._exchange_id}, "
            f"symbols=[{self._exchange_symbols}] after {e}"
          )
          await asyncio.sleep(1)
          continue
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
          partition_key = f"{trade_information.symbol}:{self._market_type}:{self._exchange_id}"
          await self._kafka.publish(self._kafka_topic, partition_key, trade_information)
          now = monotonic()
          if next_log_at is None or now >= next_log_at:
            self._logger.info(
              f"Publishing live trades to Kafka exchange={self._exchange_id} "
              f"topic={self._kafka_topic} symbol={trade_information.symbol}"
            )
            next_log_at = now + self._log_interval_seconds
    except Exception as e:
      self._logger.error(
        f"Failed to get trades of exchange={self._exchange_id}, "
        f"symbols=[{self._exchange_symbols}] with {e}"
      )
      await self._kafka.close()
      raise  # Re-raises the original exception with its full traceback
    finally:
      await self._exchange.close()


async def main() -> None:
  exchange_id: str | None = os.getenv("EXCHANGE_ID")
  market_type: str | None = os.getenv("MARKET_TYPE")
  exchange_symbols: list[str] = os.getenv("EXCHANGE_SYMBOLS").split(",")
  kafka_connection_uri: str | None = os.getenv("KAFKA_BOOTSTRAP_SERVERS")
  kafka_topic: str | None = os.getenv("KAFKA_TOPIC")

  if not exchange_id:
    raise Exception("Exchange Id is required.")
  if not market_type:
    raise Exception("Market type is required.")
  if not exchange_symbols or not len(exchange_symbols):
    raise Exception("Exchange symbols are required.")
  if not kafka_connection_uri:
    raise Exception("Kafka bootstrap servers are required.")
  if not kafka_topic:
    raise Exception("Kafka topic is required.")

  kafka = KafkaInstance(kafka_connection_uri)
  await kafka.connect()
  await kafka.create_topic(kafka_topic)

  logger: CustomLogger = CustomLogger()
  live_trades_job: LiveTrades = LiveTrades(
    job_name="live_trade_job",
    job_payload={
      "logger": logger,
      "exchange_id": exchange_id,
      "exchange_symbols": exchange_symbols,
      "market_type": market_type,
      "kafka": kafka,
      "kafka_topic": kafka_topic,
    },
  )
  await live_trades_job.execute()


if __name__ == "__main__":
  asyncio.run(main())
