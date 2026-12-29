"""Pure calculation for the proposed driver cash card; not an HTTP endpoint."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import AbstractSet, Iterable, Literal


@dataclass(frozen=True)
class DriverMovement:
    driver_id: int
    vehicle_id: int
    movement_date: date
    kind: Literal["receipt", "expense"]
    amount: Decimal
    status: Literal["posted", "pending", "rejected"]


@dataclass(frozen=True)
class DriverCash:
    receipts: Decimal
    expenses: Decimal
    pending_expenses: Decimal

    @property
    def total(self) -> Decimal:
        return self.receipts - self.expenses


def summarize_driver_cash(
    movements: Iterable[DriverMovement],
    *,
    driver_id: int,
    vehicle_id: int,
    allowed_vehicle_ids: AbstractSet[int],
    year: int,
    month: int,
) -> DriverCash:
    """Scope by the authenticated driver, authorized vehicle and movement date."""
    if vehicle_id not in allowed_vehicle_ids:
        raise PermissionError("El vehículo no está autorizado")
    period = date(year, month, 1)
    receipts = expenses = pending = Decimal(0)
    for movement in movements:
        if (movement.driver_id != driver_id or movement.vehicle_id != vehicle_id
            or (movement.movement_date.year, movement.movement_date.month) != (period.year, period.month)):
            continue
        if not movement.amount.is_finite() or movement.amount < 0:
            raise ValueError("Valor de movimiento no válido")
        if movement.kind == "receipt" and movement.status == "posted":
            receipts += movement.amount
        elif movement.kind == "expense" and movement.status == "posted":
            expenses += movement.amount
        elif movement.kind == "expense" and movement.status == "pending":
            pending += movement.amount
    return DriverCash(receipts, expenses, pending)
