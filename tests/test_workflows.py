"""Integration coverage for the desktop service and persistent scenarios."""
import sqlite3
import unittest
from datetime import date, timedelta
from pathlib import Path
from struct import calcsize
from tempfile import TemporaryDirectory

import pawnshop_core as binding

from python_app.gui import number
from python_app.repository import SqliteRepository
from python_app.service import PawnshopService


class PersistentWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "test.sqlite3"
        self.start = date(2026, 11, 1)
        self.connect()
        self.client = self.cashier.addClient("Демонстраційна Особа", "DEMO-1", "demo@example.invalid")

    def connect(self):
        self.core = binding.LombardCore()
        self.repository = SqliteRepository(self.path, self.core, binding.Client, binding.PledgeParams)
        self.addCleanup(self.repository.close)
        self.cashier = PawnshopService(self.core, self.repository, role="cashier")
        self.manager = PawnshopService(self.core, self.repository, role="manager")

    def day(self, n):
        return self.start + timedelta(days=n)

    def contract(self, principal=100, **terms):
        params = binding.PledgeParams()
        params.weightG, params.fineness, params.pricePerGram = 5.2, 585, 70
        return self.cashier.openContract("jewelry", self.client, params, principal, self.start, **terms)

    def test_contract_terms_and_rounding_survive_restart(self):
        contract = self.contract(100.01, term_days=40, daily_rate=.00125)
        self.assertEqual(self.cashier.quote(contract.id, self.day(7))["total"], 100.01)
        self.assertEqual(self.cashier.extendContract(contract.id, self.day(9)), 1.13)
        self.connect()
        restored = self.repository.get(contract.id)
        self.assertEqual((restored.termDays, restored.dailyRate, restored.dueDate), (40, .00125, self.day(49).toordinal()))
        self.assertEqual(self.cashier.quote(contract.id, self.day(17))["total"], 101.01)
        self.assertEqual(self.cashier.quote(contract.id, self.day(8))["total"], 101.01)
        with self.assertRaisesRegex(ValueError, "Payment changed"):
            self.cashier.redeem(contract.id, self.day(17), expected_amount=100.01)
        self.assertEqual(self.cashier.redeem(contract.id, self.day(17)), 101.01)
        self.connect()
        self.assertEqual(self.repository.get(contract.id).pledge.state, "Redeemed")
        self.assertEqual(self.manager.incomeForPeriod(self.start, self.day(17)), 2.13)
        self.assertEqual(self.manager.portfolio(), {})

    def test_sale_and_failed_operations_preserve_state(self):
        contract = self.contract()
        with self.assertRaises(binding.InvalidTransitionError):
            self.cashier.sell(contract.id, self.day(31))
        with self.assertRaises(binding.InvalidTransitionError):
            self.cashier.extendContract(contract.id, self.day(31))
        self.assertEqual(self.repository.get(contract.id).pledge.state, "Accepted")
        with self.assertRaises(ValueError):
            self.cashier.expireContract(contract.id, self.day(30))
        self.cashier.expireContract(contract.id, self.day(31))
        self.cashier.putOnSale(contract.id, self.day(32))
        with self.assertRaises(ValueError):
            self.cashier.sell(contract.id, self.day(31))
        self.cashier.sell(contract.id, self.day(33))
        self.connect()
        with self.assertRaises(binding.InvalidTransitionError):
            self.cashier.quote(contract.id, self.day(34))
        self.assertEqual(self.repository.get(contract.id).pledge.state, "Sold")
        self.assertEqual(self.manager.overdueContracts(self.day(31)), [
            {"contract_id": contract.id, "days": 1, "penalty": .5},
        ])
        self.assertEqual(self.manager.overdueContracts(self.day(33)), [])
        self.assertEqual(self.manager.incomeForPeriod(self.start, self.day(33)), 0)

    def test_roles_and_combined_search(self):
        contract = self.contract()
        with self.assertRaises(PermissionError):
            self.manager.expireContract(contract.id, self.day(31))
        with self.assertRaises(PermissionError):
            self.cashier.portfolio()
        with self.assertRaises(PermissionError):
            self.manager.addClient("Назва", "TEST", "Контакт")
        with self.assertRaises(ValueError):
            self.cashier.addClient("Інша особа", " DEMO-1 ", "Інший контакт")
        result = self.manager.searchContracts(contract_id=contract.id, client_name="ОСОБА", category="jewelry", state="Accepted")
        self.assertEqual([item.id for item in result], [contract.id])

    def test_database_failure_rolls_back_operation(self):
        contract = self.contract()
        with sqlite3.connect(self.path) as database:
            database.execute("""
                CREATE TRIGGER reject_event BEFORE INSERT ON operations
                BEGIN SELECT RAISE(ABORT, 'test rollback'); END;
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.cashier.extendContract(contract.id, self.day(10))
        unchanged = self.repository.get(contract.id)
        self.assertEqual(unchanged.pledge.state, "Accepted")
        self.assertEqual(unchanged.payments, [])
        self.assertEqual(unchanged.dueDate, self.day(30).toordinal())

    def test_failed_application_and_second_connection_do_not_reuse_ids(self):
        first = self.contract()
        with self.assertRaises(ValueError):
            self.contract(106.48)
        self.connect()
        second = self.contract(80)
        self.assertEqual(second.id, first.id + 1)
        self.assertEqual(len(self.cashier.clients()), 1)

    def test_invalid_terms_and_zero_rate(self):
        for terms in ({"term_days": 0}, {"daily_rate": -1}, {"daily_rate": .00000001}):
            with self.subTest(terms=terms), self.assertRaises(ValueError):
                self.contract(**terms)
        with self.assertRaises(ValueError):
            self.contract(10.001)
        contract = self.contract(100, daily_rate=0)
        self.assertEqual(self.cashier.quote(contract.id, self.day(30))["total"], 100)
        self.assertEqual(self.cashier.quote(contract.id, self.day(31))["total"], 100.50)

    def test_term_cannot_end_after_last_supported_date(self):
        last_day = date.max.toordinal()
        max_term = last_day - self.start.toordinal()
        for term in (max_term + 1, 1 << 31, 1.5):
            with self.subTest(term=term), self.assertRaisesRegex(ValueError, "Term is outside"):
                self.contract(term_days=term)
        self.assertEqual(self.repository.all(), [])
        self.assertEqual(self.contract(term_days=max_term).dueDate, last_day)


class NumericFieldTests(unittest.TestCase):
    def test_integer_fields_reject_values_outside_native_range(self):
        limit = 1 << (8 * calcsize("i") - 1)
        for label in ("Строк", "Вік, років", "Рік випуску"):
            for value in (limit, -limit - 1):
                with self.subTest(label=label, value=value), self.assertRaisesRegex(ValueError, label):
                    number(str(value), int, label)
        self.assertEqual(number(str(limit - 1), int, "Вік, років"), limit - 1)
        self.assertEqual(number("30", int, "Строк"), 30)


if __name__ == "__main__":
    unittest.main()
