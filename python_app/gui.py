"""Desktop views for the cashier and the manager."""
import sqlite3
import tkinter as tk
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from struct import calcsize
from tkinter import filedialog, messagebox, ttk

from .pricing import MarketPrices
from .service import PawnshopService

C_INT_LIMIT = 1 << (8 * calcsize("i") - 1)

CATEGORIES = {
    "Ювелірні вироби": ("jewelry", (
        ("Маса, г", "weightG", float),
        ("Проба, ‰", "fineness", float),
        ("Ціна грама чистого металу, грн", "pricePerGram", float),
    )),
    "Техніка": ("tech", (
        ("Ринкова ціна, грн", "marketPrice", float),
        ("Стан", "condition", {"Відмінний": .70, "Добрий": .55, "Задовільний": .40, "Пошкоджений": .20}),
        ("Частка зносу [0…1]", "wear", float),
    )),
    "Транспорт": ("vehicle", (
        ("Ринкова ціна, грн", "marketPrice", float),
        ("Річна частка зносу [0…1]", "annualWear", float),
        ("Рік випуску", "manufactureYear", int),
        ("Пробіг, км", "mileage", float),
    )),
}
CATEGORY_NAMES = {code: name for name, (code, _) in CATEGORIES.items()}
STATES = {
    "Accepted": "Прийнято", "Extended": "Продовжено", "Redeemed": "Викуплено",
    "Expired": "Не викуплено", "ForSale": "Виставлено на продаж", "Sold": "Продано",
}
ERRORS = {
    "Loan limit exceeded": "Сума позики перевищує ліміт для цієї застави.",
    "Contract cannot be redeemed": "Застава в цьому стані недоступна для викупу.",
    "Only active contracts within their term can be extended": "Продовжити можна лише активний договір до завершення строку включно.",
    "Only an active contract past its due date can be marked as overdue": "Строк активного договору ще не минув або договір уже закрито.",
    "Invalid reporting period": "Кінцева дата звіту має бути не раніше початкової.",
    "A client with this document already exists": "Клієнт із таким документом уже зареєстрований.",
    "Name, document and contact are required": "Заповни ПІБ, документ і контакт.",
    "Invalid operation date": "Дата операції має бути не раніше попередньої операції за договором.",
    "Date is outside the current contract period": "Дата має належати поточному періоду договору.",
    "Event is not allowed for an active pledge": "Для активного договору ця дія недоступна.",
    "Event is not allowed for an expired pledge": "Для простроченої застави ця дія недоступна.",
    "Only sale is allowed for a pledge on sale": "Заставу, виставлену на продаж, можна лише продати.",
    "Redeemed is terminal": "Викуплений договір уже закритий.",
    "Sold is terminal": "Проданий договір уже закритий.",
    "Term is outside the supported range for the issue date": "Укажи строк у цілих днях, щоб договір завершився після дати видачі та не пізніше 9999-12-31.",
    "Daily rate must be between 0 and 100 percent": "Укажи денну ставку від 0 до 100 %.",
    "Principal must be entered in hryvnias and kopecks": "Укажи суму позики з точністю до копійки.",
    "Rate supports up to four decimal places in percent": "Для денної ставки можна вказати до чотирьох десяткових знаків.",
    "Invalid contract parameters": "Некоректні вихідні дані договору. Перевір дату та строк.",
    "Manufacture year must not be later than the valuation year": "Укажи рік випуску, не пізніший за рік дати видачі.",
    "Invalid vehicle parameters": "Пробіг транспорту має бути невід’ємним числом.",
    "Action is unavailable for this role": "Ця дія недоступна для обраної ролі.",
    "Date is before the contract was issued": "На вказану дату договір ще не оформлено.",
    "Payment changed. Review and confirm the amount again": "Розрахунок змінився. Перевір і підтвердь суму знову.",
}


def read_date(value):
    try:
        if len(value) != 10 or value[4] != "-" or value[7] != "-":
            raise ValueError
        return date.fromisoformat(value)
    except ValueError as error:
        raise ValueError("Укажи дату у форматі РРРР-ММ-ДД.") from error


def number(value, converter, label):
    try:
        parsed = converter(value.strip().replace(",", "."))
    except ValueError as error:
        raise ValueError(f"Некоректне значення поля «{label}».") from error
    if converter is int and not -C_INT_LIMIT <= parsed < C_INT_LIMIT:
        raise ValueError(f"Значення поля «{label}» виходить за допустимі межі.")
    return parsed


def money(amount):
    return f"{Decimal(str(amount)):,.2f}".replace(",", " ").replace(".", ",")


def field(parent, label, row, initial=""):
    value = tk.StringVar(parent, initial)
    ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 14), pady=5)
    ttk.Entry(parent, textvariable=value, width=30).grid(row=row, column=1, sticky="ew", pady=5)
    return value


def table(parent, headings, height=13):
    names = tuple(label for label, _ in headings)
    tree = ttk.Treeview(parent, columns=names, show="headings", selectmode="browse", height=height)
    bar = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    for name, width in headings:
        tree.heading(name, text=name, anchor="w")
        tree.column(name, width=width, minwidth=min(58, width))
    bar.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)
    return tree


class PawnshopWindow:
    def __init__(self, root, core, repository, binding, *, market_prices=None):
        self.root, self.core, self.repository, self.binding = root, core, repository, binding
        self.market_prices = MarketPrices() if market_prices is None else market_prices
        self._price_pool = ThreadPoolExecutor(max_workers=2)
        root.bind("<Destroy>", self._close_prices, add="+")
        root.title("Ломбард")
        root.geometry("1100x714")
        root.minsize(960, 660)
        style = ttk.Style(root)
        style.theme_use("clam")
        root.configure(bg="#eef2f6")
        style.configure(".", font=("DejaVu Sans", 10), background="#eef2f6", foreground="#172841")
        style.configure("Treeview", rowheight=26, fieldbackground="#ffffff", background="#ffffff")
        style.configure("Treeview.Heading", padding=(7, 6))
        style.configure("TButton", padding=(9, 5))
        style.configure("TNotebook.Tab", padding=(13, 7))
        style.configure("Title.TLabel", font=("DejaVu Sans", 22, "bold"))
        style.configure("Section.TLabel", font=("DejaVu Sans", 13, "bold"))
        style.configure("Status.TLabel", foreground="#184a60", padding=(0, 6))
        wrapper = ttk.Frame(root, padding=(22, 14))
        wrapper.pack(fill="both", expand=True)
        top = ttk.Frame(wrapper)
        top.pack(fill="x", pady=(0, 12))
        ttk.Label(top, text="Ломбард", style="Title.TLabel").pack(side="left")
        self.role = tk.StringVar(top, "Касир")
        role = ttk.Combobox(top, textvariable=self.role, values=("Касир", "Керівник"), state="readonly", width=15)
        role.pack(side="right")
        ttk.Label(top, text="Робоче місце").pack(side="right", padx=10)
        role.bind("<<ComboboxSelected>>", lambda _event: self.show_role())
        self.tabs = ttk.Notebook(wrapper)
        self.status = tk.StringVar(root)
        ttk.Label(wrapper, textvariable=self.status, style="Status.TLabel").pack(side="bottom", fill="x")
        self.tabs.pack(fill="both", expand=True)
        self.show_role()

    def _tab(self, title):
        frame = ttk.Frame(self.tabs, padding=16)
        self.tabs.add(frame, text=title)
        return frame

    def _close_prices(self, event):
        if event.widget is self.root:
            self._price_pool.shutdown(wait=False, cancel_futures=True)

    def _guard(self, action):
        try:
            return action()
        except (ValueError, PermissionError, KeyError, self.binding.InvalidTransitionError) as error:
            text = ERRORS.get(str(error), str(error))
            messagebox.showerror("Операцію відхилено", text, parent=self.root)
            self.status.set(text)
        except sqlite3.Error:
            text = "Помилка збереження або читання бази даних. Спробуй повторити дію."
            messagebox.showerror("Помилка бази даних", text, parent=self.root)
            self.status.set(text)

    def show_role(self):
        for tab in self.tabs.tabs():
            self.root.nametowidget(tab).destroy()
        cashier = self.role.get() == "Касир"
        self.service = PawnshopService(self.core, self.repository, role="cashier" if cashier else "manager")
        if cashier:
            self._new_contract_tab()
            self._client_tab()
        self._contracts_tab(cashier)
        if not cashier:
            self._reports_tab()
        self.status.set("")

    def _client_tab(self):
        box = self._tab("Клієнти")
        form = ttk.Frame(box)
        form.pack(anchor="w", fill="x", pady=(0, 14))
        values = [field(form, label, row) for row, label in enumerate(("ПІБ", "Документ", "Контакт"))]

        def save():
            client = self.service.addClient(*(value.get() for value in values))
            for value in values:
                value.set("")
            self._refresh_clients()
            self.client_choice.set(self.client_labels[client.id])
            self.status.set(f"Клієнта № {client.id} збережено.")

        ttk.Button(form, text="Зареєструвати клієнта", command=lambda: self._guard(save)).grid(
            row=3, column=1, sticky="w", pady=7
        )
        holder = ttk.Frame(box)
        holder.pack(fill="both", expand=True)
        self.client_table = table(holder, (("Номер", 80), ("ПІБ", 365), ("Документ", 210), ("Контакт", 180)))
        self._refresh_clients()

    def _refresh_clients(self):
        clients = self.service.clients()
        self.client_labels = {client.id: f"{client.id} · {client.fullName}" for client in clients}
        self.client_records = {self.client_labels[client.id]: client for client in clients}
        self.client_select.configure(values=tuple(self.client_records))
        self.client_table.delete(*self.client_table.get_children())
        for client in clients:
            self.client_table.insert("", "end", values=(client.id, client.fullName, client.document, client.contact))

    def _new_contract_tab(self):
        box = self._tab("Новий договір")
        box.columnconfigure(0, weight=1, uniform="open")
        box.columnconfigure(1, weight=1, uniform="open")
        left = ttk.Frame(box, padding=(0, 0, 26, 0))
        left.grid(row=0, column=0, sticky="nsew")
        left.columnconfigure(0, minsize=236)
        left.columnconfigure(1, weight=1)
        right = ttk.Frame(box)
        right.grid(row=0, column=1, sticky="nsew", padx=(18, 0))
        right.columnconfigure(1, weight=1)
        ttk.Label(left, text="Застава та клієнт", style="Section.TLabel").grid(row=0, columnspan=2, sticky="w", pady=(0, 10))
        self.client_choice = tk.StringVar(box)
        ttk.Label(left, text="Клієнт").grid(row=1, column=0, sticky="w")
        self.client_select = ttk.Combobox(left, textvariable=self.client_choice, state="readonly")
        self.client_select.grid(row=1, column=1, sticky="ew", pady=5)
        ttk.Label(left, text="Категорія").grid(row=2, column=0, sticky="w")
        self.category = tk.StringVar(box, next(iter(CATEGORIES)))
        category_select = ttk.Combobox(left, textvariable=self.category, values=tuple(CATEGORIES), state="readonly")
        category_select.grid(row=2, column=1, sticky="ew", pady=5)
        self.parameters = ttk.Frame(left)
        self.parameters.grid(row=3, columnspan=2, sticky="ew")
        self.parameters.columnconfigure(0, minsize=236)
        self.parameters.columnconfigure(1, weight=1)
        self.price_options = ttk.Frame(left)
        self.price_options.grid(row=4, columnspan=2, sticky="ew")
        self.assessment = tk.StringVar(box)
        category_select.bind("<<ComboboxSelected>>", lambda _event: self._parameter_fields())
        self._parameter_fields()
        ttk.Label(right, text="Умови договору", style="Section.TLabel").grid(row=0, columnspan=2, sticky="w", pady=(0, 10))
        self.principal = field(right, "Сума позики, грн", 1)
        self.opened = field(right, "Дата видачі", 2, date.today().isoformat())
        self.term = field(right, "Строк, днів", 3, str(self.core.defaultTermDays))
        self.rate = field(right, "Денна ставка, %", 4, f"{self.core.defaultDailyRate * 100:g}")
        ttk.Button(right, text="Оформити договір", command=lambda: self._guard(self._open)).grid(
            row=5, columnspan=2, sticky="w", pady=14
        )
        ttk.Label(right, textvariable=self.assessment, wraplength=375).grid(
            row=6, columnspan=2, sticky="w", pady=7
        )

    def _parameter_fields(self):
        for widget in self.parameters.winfo_children():
            widget.destroy()
        self.assessment.set("")
        self.param_values = {}
        for row, (label, name, converter) in enumerate(CATEGORIES[self.category.get()][1]):
            if isinstance(converter, dict):
                value = tk.StringVar(self.parameters, next(iter(converter)))
                ttk.Label(self.parameters, text=label).grid(row=row, column=0, sticky="w", pady=5)
                ttk.Combobox(self.parameters, textvariable=value, values=tuple(converter), state="readonly").grid(
                    row=row, column=1, sticky="ew", pady=5
                )
            else:
                value = field(self.parameters, label, row)
            self.param_values[name] = value
        self._price_fields(CATEGORIES[self.category.get()][0])

    def _price_fields(self, category):
        for child in self.price_options.winfo_children():
            child.destroy()
        box = ttk.Frame(self.price_options)
        box.pack(fill="x", expand=True)
        box.columnconfigure(0, minsize=236)
        box.columnconfigure(1, weight=1)
        self.price_panel = box
        source = self.price_source = tk.StringVar(box)
        self.price_controls = []
        field_name = "pricePerGram" if category == "jewelry" else "marketPrice"
        price = self.param_values[field_name]
        price.trace_add("write", lambda *_: source.set(""))

        def clear_previous_quote(*_):
            if source.get():
                price.set("")
                self.assessment.set("")

        row = 0
        if category == "tech":
            self.tech_model = field(box, "Марка і модель техніки", row)
            self.tech_model.trace_add("write", clear_previous_quote)
            row += 1
        elif category == "vehicle":
            self.ria_brands, self.ria_models = {}, {}
            self.ria_brand = ttk.Combobox(box, state="readonly", width=18)
            self.ria_model = ttk.Combobox(box, state="readonly", width=18)
            for label, control in (("Марка авто", self.ria_brand), ("Модель авто", self.ria_model)):
                ttk.Label(box, text=label).grid(row=row, column=0, sticky="w", pady=5)
                control.grid(row=row, column=1, sticky="ew", pady=5)
                row += 1
            self.ria_brand.bind("<<ComboboxSelected>>", clear_previous_quote)
            self.ria_brand.bind("<<ComboboxSelected>>", lambda _event: self._guard(self._load_car_models), add="+")
            self.ria_model.bind("<<ComboboxSelected>>", clear_previous_quote)
            self.param_values["manufactureYear"].trace_add("write", clear_previous_quote)
            load = ttk.Button(box, text="Завантажити марки", command=lambda: self._guard(self._load_car_brands))
            load.grid(row=row, column=1, sticky="w", pady=5)
            ttk.Button(box, text="AUTO.RIA ↗", command=lambda: webbrowser.open("https://auto.ria.com/")).grid(
                row=row, column=0, sticky="w", pady=5
            )
            self.price_controls.extend((self.ria_brand, self.ria_model, load))
            row += 1
        actions = ttk.Frame(box)
        actions.grid(row=row, column=0, columnspan=2, sticky="w", pady=5)
        button = ttk.Button(actions, text="Отримати ціну", command=lambda: self._guard(lambda: self._lookup_price(category)))
        button.pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Оцінити заставу", command=lambda: self._guard(self._assess)).pack(side="left")
        self.price_controls.append(button)
        ttk.Label(box, textvariable=source, wraplength=405).grid(row=row + 1, columnspan=2, sticky="w")

    def _price_request(self, request, on_result):
        panel = self.price_panel
        controls = [(widget, str(widget.cget("state"))) for widget in self.price_controls]
        for widget, _ in controls:
            widget.configure(state="disabled")
        self.status.set("Отримую дані…")
        future = self._price_pool.submit(request)

        def poll():
            if panel is not self.price_panel or not panel.winfo_exists():
                future.cancel()
                return
            if not future.done():
                self.root.after(60, poll)
                return
            for widget, state in controls:
                widget.configure(state=state)
            self._guard(lambda: on_result(future.result()))

        self.root.after(60, poll)

    def _load_car_brands(self):
        def display(brands):
            self.ria_brands = brands
            self.ria_models = {}
            self.ria_brand.set("")
            self.ria_brand.configure(values=tuple(brands))
            self.ria_model.set("")
            self.ria_model.configure(values=())
            self.status.set("Обери марку авто.")

        self._price_request(self.market_prices.car_brands, display)

    def _load_car_models(self):
        code = self.ria_brands.get(self.ria_brand.get())
        if code is None:
            return
        self.ria_models = {}
        self.ria_model.set("")
        self.ria_model.configure(values=())

        def display(models):
            self.ria_models = models
            self.ria_model.configure(values=tuple(models))
            self.status.set("Обери модель і вкажи рік випуску.")

        self._price_request(lambda: self.market_prices.car_models(code), display)

    def _lookup_price(self, category):
        price_field = self.param_values["pricePerGram" if category == "jewelry" else "marketPrice"]
        inputs = [(price_field, price_field.get())]
        if category == "vehicle":
            brand = self.ria_brands.get(self.ria_brand.get())
            model = self.ria_models.get(self.ria_model.get())
            if brand is None or model is None:
                raise ValueError("Завантаж марки та обери марку й модель авто.")
            year_field = self.param_values["manufactureYear"]
            year = number(year_field.get(), int, "Рік випуску")
            inputs.append((year_field, year_field.get()))
            request = lambda: self.market_prices.car(brand, model, year)
        elif category == "tech":
            model = self.tech_model.get()
            inputs.append((self.tech_model, model))
            request = lambda: self.market_prices.electronics(model)
        else:
            request = self.market_prices.gold

        def display(quote):
            if any(field.get() != value for field, value in inputs):
                self.status.set("Поля змінилися. Натисни «Отримати ціну» ще раз.")
                return
            price_field.set(f"{quote.amount_uah:.2f}")
            self.assessment.set("")
            self.price_source.set(f"{quote.source} · {quote.details}")
            message = f"Підставлено ціну {money(quote.amount_uah)} грн."
            if category == "vehicle":
                message += " Ціна вже враховує рік випуску. Для оцінки за цією ціною введи річний знос 0."
            self.status.set(message)

        self._price_request(request, display)

    def _pledge_input(self):
        choice = self.client_choice.get()
        if choice not in self.client_records:
            raise ValueError("Обери зареєстрованого клієнта на вкладці «Новий договір».")
        category, definitions = CATEGORIES[self.category.get()]
        params = self.binding.PledgeParams()
        for label, name, converter in definitions:
            raw = self.param_values[name].get()
            if isinstance(converter, dict):
                data = converter[raw]
            elif not raw and name == "mileage":
                data = 0
            else:
                data = number(raw, converter, label)
            setattr(params, name, data)
        return category, self.client_records[choice], params

    def _assess(self):
        value, limit = self.service.assess(*self._pledge_input(), read_date(self.opened.get()))
        self.assessment.set(f"Оцінка  {money(value)} грн   ·   Ліміт  {money(limit)} грн")

    def _open(self):
        contract = self.service.openContract(
            *self._pledge_input(), number(self.principal.get(), float, "Сума позики"),
            read_date(self.opened.get()), term_days=number(self.term.get(), int, "Строк"),
            daily_rate=number(self.rate.get(), float, "Денна ставка") / 100,
        )
        self.filter_id.set("")
        self.filter_name.set("")
        self.filter_category.set("Усі")
        self.filter_state.set("Усі")
        self._refresh_contracts()
        self.contract_table.selection_set(str(contract.id))
        self.status.set(f"Договір № {contract.id} оформлено. До {date.fromordinal(contract.dueDate).isoformat()}.")
        self.tabs.select(self.contract_view)

    def _contracts_tab(self, cashier):
        box = self._tab("Договори")
        self.contract_view = box
        filters = ttk.Frame(box)
        filters.pack(fill="x", pady=(0, 12))
        self.filter_id = tk.StringVar(box)
        self.filter_name = tk.StringVar(box)
        self.filter_category = tk.StringVar(box, "Усі")
        self.filter_state = tk.StringVar(box, "Усі")
        for label, value, choices, width in (
            ("Номер", self.filter_id, None, 8), ("ПІБ клієнта", self.filter_name, None, 19),
            ("Категорія", self.filter_category, ("Усі", *CATEGORIES), 16),
            ("Стан", self.filter_state, ("Усі", *STATES.values()), 20),
        ):
            item = ttk.Frame(filters)
            item.pack(side="left", padx=(0, 11))
            ttk.Label(item, text=label).pack(anchor="w")
            if choices is None:
                search_entry = ttk.Entry(item, textvariable=value, width=width)
                search_entry.pack()
                search_entry.bind("<Return>", lambda _event: self._guard(self._refresh_contracts))
            else:
                ttk.Combobox(item, textvariable=value, values=choices, width=width, state="readonly").pack()
        ttk.Button(filters, text="Знайти", command=lambda: self._guard(self._refresh_contracts)).pack(
            side="left", anchor="s"
        )
        if cashier:
            ttk.Button(filters, text="Договір у PDF", command=lambda: self._guard(self._export_contract)).pack(
                side="left", anchor="s", padx=(8, 0)
            )
        holder = ttk.Frame(box)
        holder.pack(fill="both", expand=True)
        self.contract_table = table(holder, (
            ("№", 45), ("Клієнт", 150), ("Категорія", 135), ("Стан", 175),
            ("Оцінка, грн", 95), ("Позика, грн", 95), ("До дати", 100), ("Ставка, %/д", 92),
        ))
        if cashier:
            row = ttk.Frame(box)
            row.pack(fill="x", pady=(12, 0))
            ttk.Label(row, text="Дата операції").pack(side="left")
            self.operation_day = tk.StringVar(box, date.today().isoformat())
            ttk.Entry(row, textvariable=self.operation_day, width=12).pack(side="left", padx=(7, 12))
            for label, action in (
                ("Сума викупу", "quote"), ("Продовжити", "extendContract"), ("Викупити", "redeem"),
                ("Не викуплено", "expireContract"), ("На продаж", "putOnSale"), ("Продати", "sell"),
            ):
                ttk.Button(row, text=label, command=lambda name=action: self._guard(lambda: self._operation(name))).pack(
                    side="left", padx=(0, 4)
                )
            self.contract_detail = tk.StringVar(box)
            ttk.Label(box, textvariable=self.contract_detail, wraplength=910).pack(anchor="w", pady=(7, 0))
        self._refresh_contracts()

    def _refresh_contracts(self):
        current = self.contract_table.selection()
        id_filter = self.filter_id.get().strip()
        category = self.filter_category.get()
        state = next((key for key, label in STATES.items() if label == self.filter_state.get()), None)
        results = self.service.searchContracts(
            contract_id=number(id_filter, int, "Номер") if id_filter else None,
            client_name=self.filter_name.get(), category=CATEGORIES[category][0] if category in CATEGORIES else None,
            state=state,
        )
        self.contract_table.delete(*self.contract_table.get_children())
        for c in results:
            self.contract_table.insert("", "end", iid=str(c.id), values=(
                c.id, c.pledge.client.fullName, CATEGORY_NAMES[c.pledge.category], STATES[c.pledge.state],
                money(c.pledge.appraise()), money(c.principal), date.fromordinal(c.dueDate).isoformat(), f"{c.dailyRate * 100:g}",
            ))
        if current and self.contract_table.exists(current[0]):
            self.contract_table.selection_set(current)
        self.status.set(f"Знайдено договорів: {len(results)}.")

    def _selected_contract_id(self):
        selection = self.contract_table.selection()
        if not selection:
            raise ValueError("Вибери договір у таблиці.")
        return int(selection[0])

    def _operation(self, name):
        contract_id = self._selected_contract_id()
        day = read_date(self.operation_day.get())
        if name == "quote":
            quote = self.service.quote(contract_id, day)
            self.contract_detail.set(
                f"До викупу {money(quote['total'])} грн · позика {money(quote['principal'])} грн · "
                f"відсотки {money(quote['interest'])} грн · пеня {money(quote['penalty'])} грн."
            )
            return
        action = getattr(self.service, name)
        if name in {"extendContract", "redeem"}:
            quote = self.service.quote(contract_id, day)
            amount = quote["interest"] if name == "extendContract" else quote["total"]
            if not messagebox.askyesno("Підтвердження оплати", f"Зареєструвати сплату {money(amount)} грн?", parent=self.root):
                return
            result = action(contract_id, day, expected_amount=amount)
        else:
            result = action(contract_id, day)
        self._refresh_contracts()
        if name in {"extendContract", "redeem"}:
            self.contract_detail.set(f"Договір № {contract_id} · сплату {money(result)} грн зареєстровано.")
        else:
            self.contract_detail.set(f"Договір № {contract_id} · стан оновлено.")

    def _pdf_exporter(self):
        try:
            from . import pdf_export
        except ModuleNotFoundError as error:
            if error.name != "reportlab":
                raise
            raise ValueError("Для PDF встанови залежності з requirements.txt.") from None
        return pdf_export

    def _choose_pdf_path(self, filename):
        return filedialog.asksaveasfilename(
            parent=self.root, title="Зберегти PDF", defaultextension=".pdf",
            filetypes=[("Документ PDF", "*.pdf")], initialfile=filename,
        )

    def _export_contract(self):
        contract = self.service.contractForExport(self._selected_contract_id())
        pledge = contract.pledge
        category = CATEGORY_NAMES[pledge.category]
        params = pledge.params
        details = []
        for label, name, converter in CATEGORIES[category][1]:
            value = getattr(params, name)
            if isinstance(converter, dict):
                display = next((key for key, item in converter.items() if item == value), str(value))
            else:
                if name == "manufactureYear" and value == 0:
                    continue
                display = f"{value:g}".replace(".", ",")
            details.append((label, display))
        exporter = self._pdf_exporter()
        path = self._choose_pdf_path(f"Договір-{contract.id}.pdf")
        if path:
            exporter.write_contract(path, contract, category, STATES[pledge.state], details)
            self.status.set(f"Договір № {contract.id} збережено у PDF.")

    def _reports_tab(self):
        box = self._tab("Звіти")
        self.show_reports = box
        bar = ttk.Frame(box)
        bar.pack(fill="x", pady=(0, 10))
        today = date.today()
        self.report_start = tk.StringVar(box, today.replace(day=1).isoformat())
        self.report_end = tk.StringVar(box, today.isoformat())
        for label, value in (("Початок періоду", self.report_start), ("Кінець періоду і дата прострочення", self.report_end)):
            item = ttk.Frame(bar)
            item.pack(side="left", padx=(0, 12))
            ttk.Label(item, text=label).pack(anchor="w")
            ttk.Entry(item, textvariable=value, width=15).pack(anchor="w")
        ttk.Button(bar, text="Сформувати звіти", command=lambda: self._guard(self._refresh_reports)).pack(
            side="left", anchor="s"
        )
        ttk.Button(bar, text="Звіти у PDF", command=lambda: self._guard(self._export_reports)).pack(
            side="left", anchor="s", padx=(8, 0)
        )
        ttk.Label(box, text="Портфель застав", style="Section.TLabel").pack(anchor="w", pady=(5, 4))
        portfolio = ttk.Frame(box)
        portfolio.pack(fill="x")
        self.portfolio_table = table(portfolio, (
            ("Категорія", 305), ("Кількість", 115), ("Позики, грн", 175), ("Оцінка, грн", 175),
        ), height=3)
        ttk.Label(box, text="Прострочені договори", style="Section.TLabel").pack(anchor="w", pady=(11, 4))
        overdue = ttk.Frame(box)
        overdue.pack(fill="both", expand=True)
        self.overdue_table = table(overdue, (("Договір", 200), ("Днів прострочення", 240), ("Пеня, грн", 190)), height=5)
        self.income_label = tk.StringVar(box)
        ttk.Label(box, textvariable=self.income_label, style="Section.TLabel").pack(anchor="w", pady=(11, 0))
        self._refresh_reports()

    def _refresh_reports(self):
        start, end = read_date(self.report_start.get()), read_date(self.report_end.get())
        summary = self.service.reportSummary(start, end)
        self.portfolio_table.delete(*self.portfolio_table.get_children())
        self.overdue_table.delete(*self.overdue_table.get_children())
        for code, totals in summary.portfolio.items():
            self.portfolio_table.insert("", "end", values=(
                CATEGORY_NAMES[code], totals["count"], money(totals["principal"]), money(totals["appraisal"]),
            ))
        for row in summary.overdue:
            self.overdue_table.insert("", "end", values=(row["contract_id"], row["days"], money(row["penalty"])))
        self.income_label.set(f"Сплачені відсотки та пеня за період: {money(summary.income)} грн")
        return summary

    def _export_reports(self):
        exporter = self._pdf_exporter()
        summary = self._refresh_reports()
        path = self._choose_pdf_path(f"Звіти-{summary.end:%Y-%m-%d}.pdf")
        if path:
            exporter.write_reports(path, summary, CATEGORY_NAMES)
            self.status.set("Звіти збережено у PDF.")
