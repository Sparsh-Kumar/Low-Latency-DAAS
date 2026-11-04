import asyncio
import os
from datetime import datetime
from typing import Any

from common.base_job import BaseJob  # type: ignore
from common.types import TickerCmdResponse  # type: ignore
from database.base_database import BaseDatabase  # type: ignore
from database.postgres_database import PostgresDatabase  # type: ignore
from dotenv import load_dotenv  # type: ignore
from jobs.live_tickers.cmds.ticker_cmd import TickerCmd
from logger.logger import CustomLogger  # type: ignore

load_dotenv()


class LiveTickers(BaseJob):
  def __init__(
    self,
    job_name: str | None = None,
    job_payload: dict[str, Any] | None = None,
  ) -> None:
    super().__init__(job_name, job_payload)
    self._logger: CustomLogger | None = self._job_payload.get("logger", None)
    self._postgres: BaseDatabase | None = self._job_payload.get("postgres", None)
    self._database: Any | None = self._job_payload.get("database", None)
    self._enabled_exchanges: list[dict[str, Any]] | None = self._job_payload.get(
      "enabled_exchanges", None
    )
    self._exchange_table_handle: Any | None = self._job_payload.get("exchange_table_handle", None)
    self._ticker_table_handle: Any | None = self._job_payload.get("ticker_table_handle", None)
    if not self._logger:
      self._logger = CustomLogger()

  async def execute(self) -> None:
    enabled_exchanges = self._job_payload.get("enabled_exchanges", [])
    for exchange in enabled_exchanges:
      exchange_id: str = exchange.get("exchange_id", "")
      exchange_name: str = exchange.get("exchange_id", "")
      ticker_cmd: TickerCmd = TickerCmd(
        cmd_name="ticker_cmd",
        cmd_payload={
          "exchange_id": exchange_id,
          "exchange_name": exchange_name,
        },
      )
      ticker_cmd_response: TickerCmdResponse = await ticker_cmd.start_cmd()
      self._logger.info(
        f"{exchange_name} ({exchange_id}) - {len(ticker_cmd_response.exchange_symbols)}"
      )
      self._postgres.delete_many(
        self._ticker_table_handle,
        {
          "exchange_id": exchange_id,
          "exchange_name": exchange_name,
        },
      )
      self._postgres.insert_many(self._ticker_table_handle, ticker_cmd_response.exchange_symbols)


async def main() -> None:

  postgres_database_uri: str | None = os.getenv("POSTGRES_DATABASE_URI")
  application_database_name: str | None = os.getenv("APPLICATION_DATABASE_NAME")
  enabled_exchanges_table_name: str | None = os.getenv("ENABLED_EXCHANGES_TABLE_NAME")
  tickers_table_name: str | None = os.getenv("TICKERS_TABLE_NAME")

  if not postgres_database_uri:
    raise Exception("Postgres database URI is required.")
  if not application_database_name:
    raise Exception("Application database name is required.")
  if not enabled_exchanges_table_name:
    raise Exception("Enabled exchanges table name is required.")
  if not tickers_table_name:
    raise Exception("Tickers table name is required.")

  postgres_instance: BaseDatabase = PostgresDatabase(postgres_database_uri)
  postgres_instance.initialize()

  database_handle = postgres_instance.get_database(application_database_name)
  exchange_table_handle = postgres_instance.get_table(database_handle, enabled_exchanges_table_name)
  ticker_table_handle = postgres_instance.get_table(database_handle, tickers_table_name)
  enabled_exchanges = postgres_instance.find_many(exchange_table_handle)
  logger: CustomLogger = CustomLogger()

  live_tickers_job: LiveTickers = LiveTickers(
    job_name="live_ticker_job",
    job_payload={
      "logger": logger,
      "postgres": postgres_instance,
      "database": database_handle,
      "enabled_exchanges": enabled_exchanges,
      "exchange_table_handle": exchange_table_handle,
      "ticker_table_handle": ticker_table_handle,
    },
  )
  await live_tickers_job.execute()


async def scheduler(job_sleep_mins: int = 30) -> None:

  logger: CustomLogger = CustomLogger()
  logger.info(
    f"{'=' * 80}\n"
    "Live tickers dump - scheduled execution\n"
    f"{'=' * 80}\n"
    f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
    f"Running every {job_sleep_mins} minutes...\n"
    "Press Ctrl+C to stop\n"
    f"{'=' * 80}\n"
  )

  while True:
    try:
      await main()
    except Exception as e:
      logger.error(f"Error executing main job: {e}")

    await asyncio.sleep(job_sleep_mins * 60)


if __name__ == "__main__":
  job_sleep_mins: int = 1
  try:
    asyncio.run(scheduler(job_sleep_mins))
  except KeyboardInterrupt:
    print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Stopping scheduler... Goodbye!")
