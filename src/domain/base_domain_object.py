from src.domain.uow.unit_of_work import UnitOfWork


class DomainObject:
    def _mark_new(self) -> None:
        UnitOfWork.current().register_new(self)

    def _mark_dirty(self) -> None:
        UnitOfWork.current().register_dirty(self)

    def _mark_removed(self) -> None:
        UnitOfWork.current().register_removed(self)
