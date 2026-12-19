from .base_exception import BaseException


class MissingTickerException(BaseException):
  def __init__(self, message: str = "") -> None:
    super().__init__(message)
