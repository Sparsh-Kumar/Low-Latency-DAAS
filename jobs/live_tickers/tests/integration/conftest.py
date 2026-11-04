from collections.abc import Generator

import pytest  # type: ignore
from database.types import PostgresTable  # type: ignore
from dotenv import load_dotenv  # type: ignore
from jobs.live_tickers.tests.typings import LiveTickersPostgresResource
from psycopg import connect, sql  # type: ignore
from psycopg.conninfo import make_conninfo  # type: ignore
from psycopg.rows import dict_row  # type: ignore

load_dotenv()


@pytest.fixture
def live_tickers_postgres_resource(
  postgres_test_connection_uri: str,
  postgres_test_database_name: str,
  postgres_test_table_name: str,
) -> Generator[LiveTickersPostgresResource, None, None]:

  maintenance_database_url = make_conninfo(
    postgres_test_connection_uri,
    dbname="postgres",
  )
  client = connect(maintenance_database_url, autocommit=True)
  database_exists = client.execute(
    "SELECT 1 FROM pg_database WHERE datname = %s",
    [postgres_test_database_name],
  ).fetchone()
  if database_exists is None:
    client.execute(
      sql.SQL("CREATE DATABASE {}").format(sql.Identifier(postgres_test_database_name))
    )

  database_url = make_conninfo(
    postgres_test_connection_uri,
    dbname=postgres_test_database_name,
  )
  database = connect(database_url, row_factory=dict_row)
  exchange_table = PostgresTable(
    database=database,
    table_name=sql.Identifier(f"{postgres_test_table_name}_live_tickers_exchanges"),
  )
  ticker_table = PostgresTable(
    database=database,
    table_name=sql.Identifier(f"{postgres_test_table_name}_live_tickers_tickers"),
  )

  database.execute(
    sql.SQL(
      """
      CREATE TABLE IF NOT EXISTS {} (
        exchange_id TEXT PRIMARY KEY,
        enabled BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
      )
      """
    ).format(exchange_table.table_name)
  )
  database.execute(
    sql.SQL(
      """
      CREATE TABLE IF NOT EXISTS {} (
        id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        exchange_id TEXT NOT NULL,
        exchange_name TEXT NOT NULL,
        symbol TEXT NOT NULL,
        base TEXT,
        quote TEXT,
        type TEXT,
        received_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
      )
      """
    ).format(ticker_table.table_name)
  )
  database.execute(sql.SQL("DELETE FROM {}").format(exchange_table.table_name))
  database.execute(sql.SQL("DELETE FROM {}").format(ticker_table.table_name))
  database.execute(
    sql.SQL("INSERT INTO {} (exchange_id, enabled) VALUES (%s, %s)").format(
      exchange_table.table_name
    ),
    ["binance", True],
  )
  database.execute(
    sql.SQL(
      """
      INSERT INTO {} (exchange_id, exchange_name, symbol, base, quote, type)
      VALUES (%s, %s, %s, %s, %s, %s)
      """
    ).format(ticker_table.table_name),
    ["binance", "binance", "OLD/USDT", "OLD", "USDT", "spot"],
  )
  database.commit()

  resource = LiveTickersPostgresResource(
    client=client,
    database=database,
    exchange_table=exchange_table,
    ticker_table=ticker_table,
  )

  try:
    yield resource
  finally:
    database.close()
    client.close()
