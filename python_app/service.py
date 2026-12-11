from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

if __package__:
    from .repository import InMemoryRepository, Repository, apply_operation
else:
    from repository import InMemoryRepository, Repository, apply_operation


def ordinal(value):
    if type(value) is not date:
        raise TypeError("Expected datetime.date")
    return value.toordinal()


class ContractProcess(ABC):
    def run(self, category, client, params, principal, opened_on, term_days, daily_rate):
        self.validate(client, opened_on, term_days, daily_rate)
        pledge = self.appraise(category, client, params, opened_on)
        contract = self.issue(pledge, principal, opened_on, term_days, daily_rate)
        self.save(contract)
        return contract

    @abstractmethod
    def validate(self, client, opened_on, term_days, daily_rate):
        pass

    @abstractmethod
    def appraise(self, category, client, params, valued_on):
        pass

    @abstractmethod
    def issue(self, pledge, principal, opened_on, term_days, daily_rate):
        pass

    @abstractmethod
    def save(self, contract):
        pass


class StandardContractProcess(ContractProcess):
    def __init__(self, core, repository):
        self.core, self.repository = core, repository

    def validate(self, client, opened_on, term_days, daily_rate):
        issued_on = ordinal(opened_on)
        if client.id <= 0 or not all((client.fullName.strip(), client.document.strip(), client.contact.strip())):
            raise ValueError("Client ID, name, document and contact are required")
        if not isinstance(term_days, int) or not 1 <= term_days <= date.max.toordinal() - issued_on:
            raise ValueError("Term is outside the supported range for the issue date")
        if not 0 <= daily_rate <= 1:
            raise ValueError("Daily rate must be between 0 and 100 percent")

    def appraise(self, category, client, params, valued_on):
        params.valuationYear = valued_on.year
        return self.core.createPledge(category, self.repository.next_id(), client, params)

    def issue(self, pledge, principal, opened_on, term_days, daily_rate):
        return self.core.openContract(pledge.id, pledge, principal, ordinal(opened_on), term_days, daily_rate)

    def save(self, contract):
        self.repository.save(contract)


class PortfolioReport:
    def __init__(self, repository):
        self.repository = repository

    def build(self):
        result = {}
        for contract in self.repository.all():
            pledge = contract.pledge
            if pledge.state in {"Redeemed", "Sold"}:
                continue
            group = result.setdefault(pledge.category, {"count": 0, "principal": 0, "appraisal": 0})
            group["count"] += 1
            group["principal"] += round(contract.principal * 100)
            group["appraisal"] += round(Decimal(str(pledge.appraise())) * 100)
        for group in result.values():
            group["principal"] /= 100
            group["appraisal"] = Decimal(group["appraisal"]) / 100
        return result


class OverdueReport:
    def __init__(self, repository, core):
        self.repository, self.core = repository, core

    def build(self, as_of):
        day = ordinal(as_of)
        return [
            {"contract_id": c.id, "days": day - c.dueDate, "penalty": self.core.penalty(c, day)}
            for c in self.repository.all_at(day)
            if c.pledge.state in {"Accepted", "Extended", "Expired"} and day > c.dueDate
        ]


class IncomeReport:
    def __init__(self, repository):
        self.repository = repository

    def build(self, start, end):
        first, last = ordinal(start), ordinal(end)
        if last < first:
            raise ValueError("Invalid reporting period")
        cents = sum(
            round(p.interest * 100) + round(p.penalty * 100)
            for contract in self.repository.all() for p in contract.payments
            if first <= p.date <= last
        )
        return cents / 100


@dataclass(frozen=True)
class ReportSummary:
    start: date
    end: date
    portfolio: dict
    overdue: list
    income: float


class PawnshopService:
    def __init__(self, core, repository, *, role=None):
        if role not in {None, "cashier", "manager"}:
            raise ValueError("Unknown role")
        self.core, self.repository = core, repository
        self._role = role
        self.process = StandardContractProcess(core, repository)

    def _require(self, role):
        if self._role is not None and self._role != role:
            raise PermissionError("Action is unavailable for this role")

    def clients(self):
        self._require("cashier")
        return self.repository.clients()

    def addClient(self, full_name, document, contact):
        self._require("cashier")
        fields = [value.strip() for value in (full_name, document, contact)]
        if not all(fields):
            raise ValueError("Name, document and contact are required")
        return self.repository.add_client(*fields)

    def assess(self, category, client, params, valued_on):
        self._require("cashier")
        ordinal(valued_on)
        params.valuationYear = valued_on.year
        pledge = self.core.createPledge(category, 1, client, params)
        return pledge.appraise(), pledge.maxLoan()

    def openContract(self, category, client, params, principal, opened_on, *, term_days=None, daily_rate=None):
        self._require("cashier")
        term_days = self.core.defaultTermDays if term_days is None else term_days
        daily_rate = self.core.defaultDailyRate if daily_rate is None else daily_rate
        with self.repository.transaction():
            return self.process.run(category, client, params, principal, opened_on, term_days, daily_rate)

    def _operate(self, contract_id, as_of, operation, expected_amount=None):
        self._require("cashier")
        day = ordinal(as_of)
        with self.repository.transaction():
            contract = self.repository.get(contract_id)
            if expected_amount is not None:
                preview = self.core.accruedInterest if operation == "extend" else self.core.redemptionAmount
                if preview(contract, day) != expected_amount:
                    raise ValueError("Payment changed. Review and confirm the amount again")
            result = apply_operation(self.core, contract, operation, day)
            if operation == "expire" and not result:
                raise ValueError("Only an active contract past its due date can be marked as overdue")
            self.repository.record(contract, operation, day)
            return result

    def extendContract(self, contract_id, as_of, *, expected_amount=None):
        return self._operate(contract_id, as_of, "extend", expected_amount)

    def redeem(self, contract_id, as_of, *, expected_amount=None):
        return self._operate(contract_id, as_of, "redeem", expected_amount)

    def expireContract(self, contract_id, as_of):
        return self._operate(contract_id, as_of, "expire")

    def putOnSale(self, contract_id, as_of):
        return self._operate(contract_id, as_of, "list")

    def sell(self, contract_id, as_of):
        return self._operate(contract_id, as_of, "sell")

    def quote(self, contract_id, as_of):
        self._require("cashier")
        day = ordinal(as_of)
        contract = self.repository.get_at(contract_id, day)
        return {
            "principal": contract.principal,
            "interest": self.core.accruedInterest(contract, day),
            "penalty": self.core.penalty(contract, day),
            "total": self.core.redemptionAmount(contract, day),
        }

    def checkOverdue(self, as_of):
        self._require("cashier")
        day = ordinal(as_of)
        with self.repository.transaction():
            for contract in self.repository.all():
                if day >= contract.lastOperation and self.core.checkOverdue(contract, day):
                    self.repository.record(contract, "expire", day)

    def portfolio(self):
        self._require("manager")
        return PortfolioReport(self.repository).build()

    def contractForExport(self, contract_id):
        self._require("cashier")
        return self.repository.get(contract_id)

    def searchContracts(self, *, contract_id=None, client_name=None, category=None, state=None):
        name = client_name.strip().casefold() if client_name is not None else None
        return [contract for contract in self.repository.all()
                if (contract_id is None or contract.id == contract_id)
                and (name is None or name in contract.pledge.client.fullName.casefold())
                and (category is None or contract.pledge.category == category)
                and (state is None or contract.pledge.state == state)]

    def overdueContracts(self, as_of):
        self._require("manager")
        return OverdueReport(self.repository, self.core).build(as_of)

    def incomeForPeriod(self, start, end):
        self._require("manager")
        return IncomeReport(self.repository).build(start, end)

    def reportSummary(self, start, end):
        self._require("manager")
        with self.repository.transaction(write=False):
            income = self.incomeForPeriod(start, end)
            return ReportSummary(start, end, self.portfolio(), self.overdueContracts(end), income)
