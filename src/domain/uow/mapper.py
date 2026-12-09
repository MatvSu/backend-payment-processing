from abc import ABC, abstractmethod


class Mapper[T](ABC):
    @abstractmethod
    async def insert(self, entity: T) -> None: ...

    @abstractmethod
    async def update(self, entity: T) -> None: ...

    @abstractmethod
    async def delete(self, entity: T) -> None: ...
