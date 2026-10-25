import ccxt.async_support as ccxt  # type: ignore

from .types import ExchangeConfig, GetSymbolsParams


class Exchange:
  def __init__(self, ex_config: ExchangeConfig | None = None) -> None:
    if not ex_config:
      raise Exception("Config is required.")

    self._exchange_id: str | None = ex_config.exchange_id or None
    self._exchange_name: str | None = ex_config.exchange_name or None
    self._config: dict[str, list[str]] = ex_config.config or {}
    if not self._exchange_id or not self._exchange_name:
      raise Exception("Exchange Id and Exchange Name are required.")
    self._exchange: ccxt.Exchange = getattr(ccxt, self._exchange_id)(self._config)

  async def initialize(self) -> None:
    await self._exchange.load_markets()

  async def close(self) -> None:
    await self._exchange.close()

  def get_symbols(self, params: GetSymbolsParams | None = None) -> list[dict[str, str]]:

    if not params:
      raise Exception("Params are required.")

    base: str = params.base
    quote: str = params.quote

    tickers: list[dict[str, str]] = []

    for _, market in self._exchange.markets.items():
      symbol_info_doc: dict[str, str] = {
        "symbol": market.get("symbol", ""),
        "base": market.get("base", ""),
        "quote": market.get("quote", ""),
        "type": market.get("type", ""),
        "exchange_id": self._exchange_id,
        "exchange_name": self._exchange_name,
      }

      if base and market.get("base") != base:
        continue

      if quote and market.get("quote") != quote:
        continue

      if market.get("spot", False):
        tickers.append(symbol_info_doc)

      if market.get("swap", False):
        tickers.append(symbol_info_doc)

    return tickers
