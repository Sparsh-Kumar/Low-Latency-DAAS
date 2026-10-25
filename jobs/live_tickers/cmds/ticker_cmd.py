from common.base_cmd import BaseCmd  # type: ignore
from common.exchange import Exchange  # type: ignore
from common.types import ExchangeConfig, GetSymbolsParams, TickerCmdResponse  # type: ignore
from dotenv import load_dotenv  # type: ignore

load_dotenv()


class TickerCmd(BaseCmd):
  async def start_cmd(self) -> TickerCmdResponse:
    exchange_id: str | None = self._cmd_payload.get("exchange_id", None)
    exchange_name: str | None = self._cmd_payload.get("exchange_name", None)
    exchange_config: ExchangeConfig = ExchangeConfig(
      exchange_id=exchange_id, exchange_name=exchange_name
    )
    exchange_client: Exchange = Exchange(exchange_config)
    try:
      await exchange_client.initialize()
      get_symbol_params: GetSymbolsParams = GetSymbolsParams()
      exchange_symbols: list[dict[str, str]] = exchange_client.get_symbols(get_symbol_params)
      ticker_cmd_response: TickerCmdResponse = TickerCmdResponse(exchange_symbols=exchange_symbols)
      return ticker_cmd_response
    finally:
      await exchange_client.close()
