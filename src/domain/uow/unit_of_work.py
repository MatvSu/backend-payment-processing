from contextvars import ContextVar, Token
from typing import TYPE_CHECKING, ClassVar, Protocol

from src.domain.uow.mapper_registry import MapperRegistry

if TYPE_CHECKING:
    from src.domain.base_domain_object import DomainObject


class Transaction(Protocol):
    async def flush(self) -> None: ...
    async def commit(self) -> None: ...
    async def rollback(self) -> None: ...


class UnitOfWork:
    _current_uow: ClassVar[ContextVar["UnitOfWork | None"]] = ContextVar(
        "payment_current_uow", default=None
    )

    def __init__(
        self, transaction: Transaction, mapper_registry: MapperRegistry
    ) -> None:
        self.transaction = transaction
        self.mapper_registry = mapper_registry
        self.new_objects: list["DomainObject"] = []
        self.dirty_objects: list["DomainObject"] = []
        self.removed_objects: list["DomainObject"] = []
        self._token: Token[UnitOfWork | None] = self._current_uow.set(self)

    @classmethod
    def current(cls) -> "UnitOfWork":
        current = cls._current_uow.get()
        if current is None:
            raise RuntimeError("domain mutation requires an active UnitOfWork")
        return current

    @staticmethod
    def _contains_identity(
        objects: list["DomainObject"], entity: "DomainObject"
    ) -> bool:
        return any(candidate is entity for candidate in objects)

    @staticmethod
    def _remove_identity(
        objects: list["DomainObject"], entity: "DomainObject"
    ) -> None:
        for index, candidate in enumerate(objects):
            if candidate is entity:
                del objects[index]
                return

    def register_new(self, *entities: "DomainObject") -> None:
        for entity in entities:
            assert not self._contains_identity(self.dirty_objects, entity)
            assert not self._contains_identity(self.removed_objects, entity)
            assert not self._contains_identity(self.new_objects, entity)
            self.new_objects.append(entity)

    def register_dirty(self, *entities: "DomainObject") -> None:
        for entity in entities:
            assert not self._contains_identity(self.removed_objects, entity)
            if not self._contains_identity(
                self.new_objects, entity
            ) and not self._contains_identity(self.dirty_objects, entity):
                self.dirty_objects.append(entity)

    def register_removed(self, *entities: "DomainObject") -> None:
        for entity in entities:
            if self._contains_identity(self.new_objects, entity):
                self._remove_identity(self.new_objects, entity)
                return
            self._remove_identity(self.dirty_objects, entity)
            if not self._contains_identity(self.removed_objects, entity):
                self.removed_objects.append(entity)

    async def _persist_registered(self) -> None:
        new = tuple(self.new_objects)
        dirty = tuple(self.dirty_objects)
        removed = tuple(self.removed_objects)
        for entity in new:
            await self.mapper_registry[type(entity)].insert(entity)
        for entity in dirty:
            await self.mapper_registry[type(entity)].update(entity)
        for entity in removed:
            await self.mapper_registry[type(entity)].delete(entity)
        self.new_objects.clear()
        self.dirty_objects.clear()
        self.removed_objects.clear()

    async def flush(self) -> None:
        await self._persist_registered()
        await self.transaction.flush()

    async def commit(self) -> None:
        await self._persist_registered()
        await self.transaction.commit()

    async def rollback(self) -> None:
        self.new_objects.clear()
        self.dirty_objects.clear()
        self.removed_objects.clear()
        await self.transaction.rollback()

    def close(self) -> None:
        self._current_uow.reset(self._token)
