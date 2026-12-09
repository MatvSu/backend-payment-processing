from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.domain.base_domain_object import DomainObject
    from src.domain.uow.mapper import Mapper


class MapperRegistry:
    def __init__(
        self, linked: dict[type["DomainObject"], "Mapper[Any]"]
    ) -> None:
        self._linked = linked

    def __getitem__(self, entity_type: type["DomainObject"]) -> "Mapper[Any]":
        return self._linked[entity_type]
