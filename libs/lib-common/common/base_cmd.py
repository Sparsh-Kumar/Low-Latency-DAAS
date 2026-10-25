from abc import ABC, abstractmethod
from typing import Any


class BaseCmd(ABC):
  def __init__(
    self, cmd_name: str | None = None, cmd_payload: dict[str, Any] | None = None
  ) -> None:
    if not cmd_name:
      raise Exception("Cmd name is required.")
    self._cmd_name = cmd_name
    self._cmd_payload = cmd_payload

  @abstractmethod
  async def start_cmd(self) -> None:
    pass
