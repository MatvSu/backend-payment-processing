from abc import ABC, abstractmethod
from typing import Any


class Interactor(ABC):
    @abstractmethod
    async def __call__(self, *, dto: Any) -> Any: ...
