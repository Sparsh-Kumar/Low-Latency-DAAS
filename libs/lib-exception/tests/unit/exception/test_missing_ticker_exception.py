import pytest  # type: ignore

from exception.base_exception import BaseException
from exception.missing_ticker_exception import MissingTickerException


@pytest.mark.unit
def test_missing_ticker_exception_preserves_message() -> None:
  error = MissingTickerException("No tickers found.")

  assert isinstance(error, BaseException)
  assert str(error) == "No tickers found."
