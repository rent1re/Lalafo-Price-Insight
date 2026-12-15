from abc import ABC, abstractmethod
from uuid import UUID
from app.domain.entities import Listing
from app.domain.value_objects import PriceEstimate


class PriceEstimator(ABC):
    @abstractmethod
    def estimate(
        self,
        category: str,
        brand: str,
        condition: str,
        title: str = "",
        description: str = "",
    ) -> PriceEstimate: ...


class ListingRepository(ABC):
    @abstractmethod
    def add(self, listing: Listing) -> Listing: ...
    @abstractmethod
    def list(
        self, category: str | None, q: str, limit: int, offset: int
    ) -> list[Listing]: ...
    @abstractmethod
    def delete(self, id: UUID) -> bool: ...


class CategoryRepository(ABC):
    @abstractmethod
    def list(self) -> list[str]: ...


class EstimateUnavailable(Exception):
    pass
