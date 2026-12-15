from dataclasses import dataclass, field
from uuid import UUID, uuid4
from .value_objects import Condition


@dataclass(frozen=True)
class Listing:
    category: str
    brand: str
    condition: Condition
    title: str
    price: int
    description: str = ""
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self):
        if self.price <= 0 or not all(
            s.strip() for s in (self.title, self.category, self.brand)
        ):
            raise ValueError("Invalid listing")
