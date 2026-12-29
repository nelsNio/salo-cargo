from datetime import date
from decimal import Decimal
from unittest import TestCase

from backend.driver_cash import DriverMovement, summarize_driver_cash


def entry(kind, value, *, driver=1, vehicle=1, movement_date=date(2027, 10, 5), status="posted"):
    return DriverMovement(driver, vehicle, movement_date, kind, Decimal(value), status)


class DriverCashTests(TestCase):
    def cash(self, movements, year=2027, month=10, vehicle=1):
        return summarize_driver_cash(
            movements, driver_id=1, vehicle_id=vehicle, allowed_vehicle_ids={1, 2}, year=year, month=month
        )

    def test_only_posted_values_matching_scope_reduce_cash(self):
        cash = self.cash([
            entry("receipt", 1260000),
            entry("expense", 376500),
            entry("expense", 38500, status="pending"),
            entry("expense", 44500, status="rejected"),
            entry("receipt", 500000, driver=2),
            entry("receipt", 220000, vehicle=2),
            entry("receipt", 650000, movement_date=date(2027, 11, 2)),
            entry("receipt", 123000, movement_date=date(2026, 10, 1)),
        ])
        self.assertEqual((cash.receipts, cash.expenses, cash.pending_expenses, cash.total),
                         (1260000, 376500, 38500, 883500))

    def test_different_month_and_no_movements(self):
        rows = [entry("expense", 50, movement_date=date(2027, 11, 2))]
        self.assertEqual(self.cash(rows).total, 0)
        self.assertEqual(self.cash(rows, month=11).total, -50)

    def test_vehicle_must_be_allowed(self):
        with self.assertRaises(PermissionError):
            self.cash([], vehicle=99)

    def test_invalid_period_and_amount(self):
        with self.assertRaises(ValueError):
            self.cash([], month=13)
        with self.assertRaises(ValueError):
            self.cash([entry("receipt", "NaN")])
