from dataclasses import dataclass
from typing import Any

from database.types import PostgresTable  # type: ignore
from psycopg import Connection  # type: ignore


@dataclass
class LiveTickersPostgresResource:
  client: Connection[Any]
  database: Connection[Any]
  exchange_table: PostgresTable
  ticker_table: PostgresTable
