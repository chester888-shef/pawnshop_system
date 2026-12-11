"""Boundary cases of contract rules and reports through the service layer and SQLite."""
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import pawnshop_core as binding

from python_app.repository import SqliteRepository
from python_app.service import PawnshopService


class RuleBoundaryTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.core = binding.LombardCore()
        self.repository = SqliteRepository(Path(directory.name) / "rules.sqlite3", self.core,
                                           binding.Client, binding.PledgeParams)
        self.addCleanup(self.repository.close)
        self.cashier = PawnshopService(self.core, self.repository, role="cashier")
        self.manager = PawnshopService(self.core, self.repository, role="manager")
        self.client = self.cashier.addClient("Тестова Особа", "RULES-1", "test@example.invalid")
        self.start = date(2026, 11, 1)

    def day(self, n):
        return self.start + timedelta(days=n)

    def jewelry(self, principal=100):
        params = binding.PledgeParams()
        params.weightG, params.fineness, params.pricePerGram = 5.2, 585, 70
        return self.cashier.openContract("jewelry", self.client, params, principal, self.start)

    def tech(self, principal=1000):
        params = binding.PledgeParams()
        params.marketPrice, params.condition, params.wear = 10000, .55, .1
        return self.cashier.openContract("tech", self.client, params, principal, self.start)

    def test_extension_is_allowed_on_due_date_and_rejected_next_day(self):
        late = self.jewelry()
        with self.assertRaises(binding.InvalidTransitionError):
            self.cashier.extendContract(late.id, self.day(31))
        on_time = self.jewelry()
        self.assertEqual(self.cashier.extendContract(on_time.id, self.day(30)), 3.0)
        restored = self.repository.get(on_time.id)
        self.assertEqual(restored.pledge.state, "Extended")
        self.assertEqual(restored.dueDate, self.day(60).toordinal())
        self.assertEqual(self.cashier.quote(on_time.id, self.day(61))["penalty"], .5)

    def test_same_day_redemption_and_half_kopeck_rounding(self):
        contract = self.jewelry()
        self.assertEqual(self.cashier.quote(contract.id, self.start)["total"], 100)
        small = self.jewelry(1.25)
        # 1.25 UAH * 0.1 % * 12 days = 1.5 kopecks -> 2 kopecks.
        self.assertEqual(self.cashier.quote(small.id, self.day(12))["interest"], .02)
        with self.assertRaisesRegex(ValueError, "before the contract was issued"):
            self.cashier.quote(contract.id, self.day(-1))

    def test_income_period_includes_both_boundaries(self):
        contract = self.jewelry()
        self.cashier.extendContract(contract.id, self.day(10))
        self.cashier.redeem(contract.id, self.day(18))
        self.assertEqual(self.manager.incomeForPeriod(self.day(10), self.day(10)), 1.0)
        self.assertEqual(self.manager.incomeForPeriod(self.day(18), self.day(18)), 0.8)
        self.assertEqual(self.manager.incomeForPeriod(self.day(11), self.day(17)), 0)
        self.assertEqual(self.manager.incomeForPeriod(self.day(10), self.day(18)), 1.8)
        with self.assertRaisesRegex(ValueError, "Invalid reporting period"):
            self.manager.incomeForPeriod(self.day(18), self.day(10))

    def test_batch_overdue_check_marks_only_active_contracts_past_due(self):
        overdue = self.jewelry()
        closed = self.jewelry()
        self.cashier.redeem(closed.id, self.day(5))
        self.cashier.checkOverdue(self.day(30))
        self.assertEqual(self.repository.get(overdue.id).pledge.state, "Accepted")
        self.cashier.checkOverdue(self.day(31))
        self.assertEqual(self.repository.get(overdue.id).pledge.state, "Expired")
        self.assertEqual(self.repository.get(closed.id).pledge.state, "Redeemed")
        self.cashier.checkOverdue(self.day(32))
        self.assertEqual(self.repository.get(overdue.id).lastOperation, self.day(31).toordinal())

    def test_portfolio_keeps_pledges_until_they_leave_the_pawnshop(self):
        on_sale = self.tech()
        sold = self.tech()
        redeemed = self.jewelry()
        for contract in (on_sale, sold):
            self.cashier.expireContract(contract.id, self.day(31))
            self.cashier.putOnSale(contract.id, self.day(32))
        self.cashier.sell(sold.id, self.day(33))
        self.cashier.redeem(redeemed.id, self.day(3))
        portfolio = self.manager.portfolio()
        self.assertEqual(set(portfolio), {"tech"})
        self.assertEqual(portfolio["tech"]["count"], 1)
        self.assertEqual(portfolio["tech"]["principal"], 1000)
        self.assertEqual(portfolio["tech"]["appraisal"], 4950)
        self.assertEqual(self.manager.overdueContracts(self.day(33)), [])

    def test_overdue_report_replays_history_for_past_dates(self):
        contract = self.jewelry()
        self.cashier.redeem(contract.id, self.day(60))
        self.assertEqual(self.manager.overdueContracts(self.day(45)), [
            {"contract_id": contract.id, "days": 15, "penalty": 7.5},
        ])
        self.assertEqual(self.manager.overdueContracts(self.day(60)), [])
        self.assertEqual(self.manager.incomeForPeriod(self.day(60), self.day(60)), 21.0)


if __name__ == "__main__":
    unittest.main()
