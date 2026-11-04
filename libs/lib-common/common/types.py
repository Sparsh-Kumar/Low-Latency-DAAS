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


@dataclass
class OrderbookInformation:
  symbol: str = ""
  timestamp: int | None = None
  nonce: int | None = None
  top_bid: str = ""
  top_bid_amnt: str = ""
  top_ask: str = ""
  top_ask_amnt: str = ""
  bids: list[list[float]] | None = None
  asks: list[list[float]] | None = None


class MarketType:
  SPOT = "spot"
  PERP_FUTURE = "future"
