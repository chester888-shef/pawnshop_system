"""Storage for clients, loan terms and dated operations."""
import json
import sqlite3
from abc import ABC, abstractmethod
from contextlib import contextmanager, nullcontext

PARAM_FIELDS = (
    "weightG", "fineness", "pricePerGram", "marketPrice", "condition",
    "wear", "annualWear", "manufactureYear", "valuationYear", "mileage",
)


def apply_operation(core, contract, operation, day):
    method = {
        "extend": core.extendContract,
        "redeem": core.redeem,
        "expire": core.checkOverdue,
        "list": core.putOnSale,
        "sell": core.sell,
    }[operation]
    return method(contract, day)


class Repository(ABC):
    @abstractmethod
    def save(self, contract):
        pass

    @abstractmethod
    def record(self, contract, operation, day):
        pass

    @abstractmethod
    def get(self, contract_id):
        pass

    @abstractmethod
    def all(self):
        pass

    def all_at(self, day):
        return [contract for contract in self.all() if contract.lastOperation <= day]

    def get_at(self, contract_id, day):
        contract = self.get(contract_id)
        if day < contract.issuedOn:
            raise ValueError("Date is before the contract was issued")
        return contract

    def next_id(self):
        return max((contract.id for contract in self.all()), default=0) + 1

    def transaction(self, *, write=True):
        return nullcontext()


class InMemoryRepository(Repository):
    def __init__(self):
        self._contracts = {}

    def save(self, contract):
        self._contracts[contract.id] = contract

    def record(self, contract, operation, day):
        self.save(contract)

    def get(self, contract_id):
        return self._contracts[contract_id]

    def all(self):
        return list(self._contracts.values())


class SqliteRepository(Repository):
    def __init__(self, path, core, client_type, params_type):
        self._core = core
        self._client_type = client_type
        self._params_type = params_type
        self._db = sqlite3.connect(path, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL,
                document TEXT NOT NULL UNIQUE,
                contact TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS contracts (
                id INTEGER PRIMARY KEY,
                client_id INTEGER NOT NULL REFERENCES clients(id),
                category TEXT NOT NULL,
                pledge_params TEXT NOT NULL,
                principal_cents INTEGER NOT NULL CHECK (principal_cents > 0),
                issued_on INTEGER NOT NULL,
                term_days INTEGER NOT NULL,
                daily_rate REAL NOT NULL,
                grace_days INTEGER NOT NULL,
                penalty_rate REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS operations (
                id INTEGER PRIMARY KEY,
                contract_id INTEGER NOT NULL REFERENCES contracts(id),
                kind TEXT NOT NULL CHECK (kind IN ('extend', 'redeem', 'expire', 'list', 'sell')),
                day INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS operations_contract ON operations(contract_id, id);
        """)

    def close(self):
        self._db.close()

    @contextmanager
    def transaction(self, *, write=True):
        if self._db.in_transaction:
            yield
            return
        self._db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield
            self._db.commit()
        except BaseException:
            self._db.rollback()
            raise

    def _client(self, row):
        client = self._client_type()
        client.id, client.fullName, client.document, client.contact = row
        return client

    def clients(self):
        return [self._client(row) for row in self._db.execute(
            "SELECT id, full_name, document, contact FROM clients ORDER BY full_name, id"
        )]

    def add_client(self, full_name, document, contact):
        try:
            cursor = self._db.execute(
                "INSERT INTO clients(full_name, document, contact) VALUES (?, ?, ?)",
                (full_name, document, contact),
            )
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorname != "SQLITE_CONSTRAINT_UNIQUE":
                raise
            raise ValueError("A client with this document already exists") from error
        return self._client((cursor.lastrowid, full_name, document, contact))

    def save(self, contract):
        pledge = contract.pledge
        client = pledge.client
        with self.transaction():
            existing = self._db.execute(
                "SELECT full_name, document, contact FROM clients WHERE id = ?", (client.id,)
            ).fetchone()
            identity = (client.fullName, client.document, client.contact)
            if existing is None:
                self._db.execute("INSERT INTO clients VALUES (?, ?, ?, ?)", (client.id, *identity))
            elif tuple(existing) != identity:
                raise ValueError("Contract details do not match the saved client")
            params = pledge.params
            pledge_params = json.dumps({name: getattr(params, name) for name in PARAM_FIELDS}, allow_nan=False)
            self._db.execute(
                "INSERT INTO contracts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (contract.id, client.id, pledge.category, pledge_params, round(contract.principal * 100),
                 contract.issuedOn, contract.termDays, contract.dailyRate, contract.graceDays, contract.penaltyRate),
            )

    def record(self, contract, operation, day):
        self._db.execute(
            "INSERT INTO operations(contract_id, kind, day) VALUES (?, ?, ?)",
            (contract.id, operation, day),
        )

    def next_id(self):
        return self._db.execute("SELECT coalesce(max(id), 0) + 1 FROM contracts").fetchone()[0]

    def _restore(self, row, until=None):
        client = self._client((row["client_id"], row["full_name"], row["document"], row["contact"]))
        params = self._params_type()
        for name, value in json.loads(row["pledge_params"]).items():
            setattr(params, name, value)
        pledge = self._core.createPledge(row["category"], row["id"], client, params)
        contract = self._core.issueContract(
            row["id"], pledge, row["principal_cents"] / 100, row["issued_on"],
            row["term_days"], row["daily_rate"], row["grace_days"], row["penalty_rate"],
        )
        for event in self._db.execute(
            "SELECT kind, day FROM operations WHERE contract_id = ? ORDER BY id", (contract.id,)
        ):
            if until is not None and event["day"] > until:
                break
            apply_operation(self._core, contract, event["kind"], event["day"])
        return contract

    _select = """
        SELECT contracts.*, clients.full_name, clients.document, clients.contact
        FROM contracts JOIN clients ON clients.id = contracts.client_id
    """

    def _get(self, contract_id, day=None):
        with self.transaction(write=False):
            row = self._db.execute(self._select + " WHERE contracts.id = ?", (contract_id,)).fetchone()
            if row is None:
                raise KeyError(contract_id)
            if day is not None and day < row["issued_on"]:
                raise ValueError("Date is before the contract was issued")
            return self._restore(row, day)

    def get(self, contract_id):
        return self._get(contract_id)

    def get_at(self, contract_id, day):
        return self._get(contract_id, day)

    def all(self):
        with self.transaction(write=False):
            return [self._restore(row) for row in self._db.execute(self._select + " ORDER BY contracts.id")]

    def all_at(self, day):
        with self.transaction(write=False):
            rows = self._db.execute(self._select + " WHERE issued_on <= ? ORDER BY contracts.id", (day,))
            return [self._restore(row, day) for row in rows]
