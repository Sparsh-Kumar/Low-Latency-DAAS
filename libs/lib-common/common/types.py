from dataclasses import dataclass, field


@dataclass
class ExchangeConfig:
  exchange_id: str = ""
  exchange_name: str = ""
  config: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class GetSymbolsParams:
  base: str = ""
  quote: str = ""


@dataclass
class TickerCmdResponse:
  exchange_symbols: list[dict[str, str]]


@dataclass
class TradeInformation:
  id: str = ""
  symbol: str = ""
  price: str = ""
  amount: str = ""
  side: str = ""
  timestamp: int | None = None


class MarketType:
  SPOT = "spot"
  PERP_FUTURE = "future"
