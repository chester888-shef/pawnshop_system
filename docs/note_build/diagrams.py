import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uml import Diagram

OUT = Path(__file__).parent / "fig"
OUT.mkdir(exist_ok=True)


def strategy():
    d = Diagram(6.6, 3.55)
    d.cls("pledge", 0.15, 3.4, 2.55, "Pledge", "Context", italic=True,
          attrs=["- params_: PledgeParams", "- strategy_: unique_ptr<IValuationStrategy>"],
          methods=["+ appraise(): double", "+ maxLoan(): double", "+ category(): string {abstract}"])
    d.cls("iface", 3.7, 3.4, 2.75, "IValuationStrategy", "interface",
          methods=["+ appraise(pledge: Pledge): double", "+ loanLimitRatio(): double", "+ loanCap(): double"])
    d.link([d.at("pledge", "right", 0.62), d.at("iface", "left", 0.62)], "compose", label="1",
           label_at=(3.55, d.at("iface", "left", 0.62)[1]), label_off=(0, 0.1))
    xs = (0.15, 2.3, 4.45)
    specs = [("JewelryValuation", "m × p / 1000 × c", "0.50", "50 000"),
             ("TechValuation", "C × k × (1 − w)", "0.40", "30 000"),
             ("VehicleValuation", "C × max(0, 1 − a × вік)", "0.40", "300 000")]
    tops = []
    for x, (name, formula, ratio, cap) in zip(xs, specs):
        d.cls(name, x, 1.32, 2.0, name, methods=[f"+ appraise(pledge): double", f"+ loanLimitRatio(): {ratio}",
                                                   f"+ loanCap(): {cap}"])
        d.text(x + 1.0, 1.32 - 1.0, formula, size=7, style="italic", color="#56657a")
        tops.append(d.at(name, "top"))
    d.bus(d.at("iface", "bottom", 0.5), tops, "realize", bus_y=1.62)
    d.save(OUT / "p_strategy.png")


def state():
    d = Diagram(6.6, 3.7)
    d.cls("pledge", 0.15, 3.55, 2.35, "Pledge", "Context", italic=True,
          attrs=["- state_: unique_ptr<IState>"],
          methods=["+ handle(event: Event): void", "+ state(): string"])
    d.cls("iface", 3.35, 3.55, 3.1, "IState", "interface",
          methods=["+ name(): string", "+ handle(p: Pledge&, e: Event): unique_ptr<IState>"])
    d.link([d.at("pledge", "right", 0.62), d.at("iface", "left", 0.62)], "compose", label="1",
           label_at=(3.2, d.at("iface", "left", 0.62)[1]), label_off=(0, 0.1))
    d.cls("event", 0.15, 2.3, 2.35, "Event", "enumeration",
          attrs=["extend | redeem | expire", "putOnSale | sell"])
    ex, ey, ew, eh = d.boxes["event"]
    d.link([(3.75, d.boxes["iface"][1]), (3.75, ey + eh * 0.5), (ex + ew, ey + eh * 0.5)], "dep",
           label="використовує", label_at=(3.12, ey + eh * 0.5), label_off=(0, 0.11))
    names = ["Accepted", "Extended", "Expired", "ForSale", "Redeemed", "Sold"]
    w, gap, x0 = 1.0, 0.09, 0.1
    tops = []
    for i, name in enumerate(names):
        d.cls(name, x0 + i * (w + gap), 1.05, w, name, methods=["+ name()", "+ handle(p, e)"])
        tops.append(d.at(name, "top"))
    d.bus(d.at("iface", "bottom", 0.5), tops, "realize", bus_y=1.3)
    d.save(OUT / "p_state.png")




def factory():
    d = Diagram(6.6, 4.55)
    d.cls("factory", 0.15, 4.4, 3.05, "CollateralFactory",
          attrs=["- creators_: map<string, shared_ptr<PledgeCreator>>"],
          methods=["+ registerCreator(category, creator): void", "+ create(category, id, client, params)"])
    d.cls("creator", 3.85, 4.4, 2.6, "PledgeCreator", "abstract", italic=True,
          methods=["+ create(id, client, params) {abstract}"])
    fy = d.at("creator", "left", 0.45)[1]
    d.link([(3.2, fy), (3.85, fy)], "aggregate", label="1..*", label_at=(3.65, fy), label_off=(0, 0.1))
    xs = (0.15, 2.3, 4.45)
    creators = ["JewelryCreator", "TechCreator", "VehicleCreator"]
    products = ["JewelryPledge", "TechPledge", "VehiclePledge"]
    codes = ['"jewelry"', '"tech"', '"vehicle"']
    for x, c, p, code in zip(xs, creators, products, codes):
        d.cls(c, x, 2.95, 2.0, c, methods=["+ create(id, client, params)"])
        d.cls(p, x, 1.95, 2.0, p, methods=[f"+ category(): {code}"])
        top = d.at(p, "top")
        d.link([d.at(c, "bottom"), top], "dep", label="«create»", label_at=(top[0], top[1] + 0.22), label_off=(0.32, 0))
    d.bus(d.at("creator", "bottom", 0.5), [d.at(c, "top") for c in creators], "inherit", bus_y=3.2)
    d.cls("pledge", 2.3, 0.95, 2.0, "Pledge", "abstract", italic=True,
          methods=["+ category(): string {abstract}"])
    d.bus(d.at("pledge", "top"), [d.at(p, "bottom") for p in products], "inherit", bus_y=1.2)
    d.save(OUT / "p_factory.png")


def template():
    d = Diagram(6.6, 4.25)
    d.cls("proc", 0.15, 4.1, 3.55, "ContractProcess", "abstract", italic=True,
          methods=["+ run(category, client, params, principal,", "        opened_on, term_days, daily_rate)",
                   "+ validate(client, opened_on, term, rate) {abstract}",
                   "+ appraise(category, client, params, date) {abstract}",
                   "+ issue(pledge, principal, date, term, rate) {abstract}",
                   "+ save(contract) {abstract}"])
    px, py, pw, ph = d.boxes["proc"]
    d.cls("std", 0.15, 2.25, 3.55, "StandardContractProcess",
          attrs=["- core: LombardCore", "- repository: Repository"],
          methods=["+ validate(...)", "+ appraise(...)", "+ issue(...)", "+ save(contract)"])
    d.link([d.at("std", "top"), (px + pw / 2, py)], "inherit")
    d.cls("svc", 4.05, 4.1, 2.4, "PawnshopService",
          attrs=["- process: StandardContractProcess"], methods=["+ openContract(...)"])
    sy = d.at("svc", "left", 0.5)[1]
    d.link([(4.05, sy), (3.7, sy)], "assoc")
    d.text(4.75, sy - 0.47, "викликає run()", size=6.8, style="italic", color="#56657a")
    d.note(3.95, 2.18, 2.5, 0.95, ["Шаблонний метод run():", "1. validate(...)", "2. pledge = appraise(...)",
                                    "3. contract = issue(pledge, ...)", "4. save(contract); return contract"])
    d.ax.plot([3.7, 3.95], [2.62, 2.62], color="#44546a", lw=0.8, ls=(0, (3, 2)))
    d.cls("core", 4.05, 2.05, 2.4, "LombardCore", "facade",
          methods=["+ createPledge(...)", "+ openContract(...)"])
    d.cls("repo", 4.05, 1.1, 2.4, "Repository", "abstract", italic=True,
          methods=["+ next_id(): int", "+ save(contract) {abstract}"])
    d.link([(3.7, 1.6), (4.05, 1.6)], "assoc")
    d.link([(3.7, 1.0), (4.05, 1.0)], "assoc")
    d.save(OUT / "p_template.png")


def facade():
    d = Diagram(6.6, 4.75)
    d.cls("win", 0.1, 4.6, 1.55, "PawnshopWindow", methods=["- _open()", "- _operation(name)", "- _refresh_reports()"])
    d.cls("svc", 1.95, 4.6, 2.25, "PawnshopService", "facade", methods=[
        "+ addClient(...)", "+ assess(...)", "+ openContract(...)", "+ extendContract(...)", "+ redeem(...)",
        "+ quote(...)", "+ sell(...)", "+ searchContracts(...)", "+ reportSummary(...)"])
    wy = d.at("win", "right", 0.5)[1]
    d.link([(1.65, wy), (1.95, wy)], "assoc")
    sx, sy, sw, sh = d.boxes["svc"]
    d.package(4.45, 2.75, 2.05, 1.85, "Сценарії Python")
    for i, name in enumerate(["StandardContractProcess", "SqliteRepository", "PortfolioReport",
                              "OverdueReport", "IncomeReport"]):
        d.block(name, 4.55, 4.2 - i * 0.3, 1.85, 0.24, name, size=7.2, rounded=False)
    d.link([(4.2, 3.8), (4.45, 3.8)], "assoc")
    d.package(0.1, 0.08, 6.4, 2.3, "Ядро C++ (модуль pawnshop_core)")
    d.cls("core", 0.3, 2.15, 2.55, "LombardCore", "facade", methods=[
        "+ createPledge(category, id, client, params)", "+ openContract(id, pledge, principal, date, ...)",
        "+ extendContract(contract, date)", "+ redeem(contract, date)", "+ redemptionAmount(contract, date)",
        "+ checkOverdue(contract, date)", "+ putOnSale(...) / sell(...)"])
    cx, cy, cw, ch = d.boxes["core"]
    d.link([(sx + sw * 0.35, sy), (sx + sw * 0.35, cy + ch)], "assoc", label="pybind11",
           label_at=(sx + sw * 0.35, (sy + cy + ch) / 2), label_off=(0.32, 0))
    sub = [("CollateralFactory", 3.3, 1.6), ("InterestCalculator", 4.9, 1.6), ("IInterestPolicy", 3.3, 1.1),
           ("Contract", 4.9, 1.1), ("Pledge", 3.3, 0.6), ("Payment", 4.9, 0.6)]
    for name, x, y in sub:
        d.block(name, x, y, 1.45, 0.3, name, size=7.2, rounded=False)
    d.package(3.15, 0.4, 3.25, 1.8, "підсистема ядра")
    d.link([(cx + cw, 1.3), (3.15, 1.3)], "assoc")
    d.save(OUT / "p_facade.png")


def domain():
    d = Diagram(6.6, 4.75)
    d.cls("contract", 0.1, 4.6, 2.6, "Contract", attrs=[
        "- id_, issuedOn_, periodStart_: int", "- dueDate_, lastOperation_: int", "- termDays_, graceDays_: int",
        "- principalCents_: int64", "- dailyRate_, penaltyRate_: int64", "- payments_: vector<Payment>"],
        methods=["+ principal(): double", "+ dueDate(): int", "+ payments(): vector<Payment>"])
    d.cls("pledge", 3.35, 4.6, 3.15, "Pledge", "abstract", italic=True, attrs=[
        "- id_: int", "- client_: Client", "- params_: PledgeParams", "- state_: unique_ptr<IState>",
        "- strategy_: unique_ptr<IValuationStrategy>", "- assigned_: bool"],
        methods=["+ category(): string {abstract}", "+ appraise(): double", "+ maxLoan(): double",
                 "+ state(): string", "+ handle(event: Event)"])
    ky = 4.05
    d.link([(2.7, ky), (3.35, ky)], "assoc", label="pledge_  1", label_at=(3.02, ky), label_off=(0, 0.11), size=6.8)
    d.cls("payment", 0.1, 2.5, 1.6, "Payment", attrs=["- date_: int", "- interest_: double", "- penalty_: double"])
    d.link([(0.6, d.boxes["contract"][1]), (0.6, 2.5)], "compose", label="0..*", label_at=(0.6, 2.62),
           label_off=(0.22, 0))
    d.cls("client", 1.85, 2.5, 1.45, "Client", attrs=["- id_: int", "- fullName_: string", "- document_: string",
                                                       "- contact_: string"])
    d.cls("params", 0.1, 1.25, 3.2, "PledgeParams", attrs=[
        "- weightG_, fineness_, pricePerGram_: double", "- marketPrice_, condition_, wear_: double",
        "- annualWear_, mileage_: double", "- manufactureYear_, valuationYear_: int"])
    pb = d.boxes["pledge"][1]
    d.link([(3.45, pb), (3.45, 2.05), (3.3, 2.05)], "assoc")
    d.link([(3.58, pb), (3.58, 0.75), (3.3, 0.75)], "assoc")
    subs = ["JewelryPledge", "TechPledge", "VehiclePledge"]
    for i, name in enumerate(subs):
        d.cls(name, 3.72 + i * 0.94, 1.85, 0.9, name, methods=["+ category()"], name_fs=7.3)
    d.bus(d.at("pledge", "bottom", 0.6), [d.at(n, "top") for n in subs], "inherit", bus_y=2.12)
    d.save(OUT / "domain_cpp.png")


def usecase():
    d = Diagram(6.6, 4.45)
    d.ax.add_patch(__import__("matplotlib.patches", fromlist=["Rectangle"]).Rectangle(
        (1.0, 0.05), 4.6, 4.3, facecolor="none", edgecolor="#44546a", lw=1))
    d.text(3.3, 4.22, "Програмне рішення «Ломбард»", size=8.4, weight="bold")
    d.actor(0.45, 2.15, "Касир")
    d.actor(6.15, 2.15, "Керівник")
    cashier = ["Зареєструвати клієнта", "Отримати довідкову ціну", "Оцінити заставу", "Оформити договір",
               "Розрахувати суму викупу", "Продовжити договір", "Викупити заставу",
               "Позначити прострочення,\nвиставити й продати", "Зберегти договір у PDF"]
    for i, label in enumerate(cashier):
        y = 3.88 - i * 0.4
        d.usecase(f"c{i}", 2.1, y, 1.95, 0.34, label)
        d.ax.plot([0.62, 1.125], [2.45, y], color="#44546a", lw=0.7)
    manager = ["Переглянути портфель застав", "Звіт про прострочені договори", "Звіт про дохід за період",
               "Зберегти звіти у PDF"]
    for i, label in enumerate(manager):
        y = 3.4 - i * 0.6
        d.usecase(f"m{i}", 4.55, y, 1.9, 0.4, label)
        d.ax.plot([5.98, 5.5], [2.45, y], color="#44546a", lw=0.7)
    d.usecase("search", 3.3, 0.28, 1.75, 0.34, "Шукати договори")
    d.ax.plot([0.45, 0.45, 2.425], [1.95, 0.28, 0.28], color="#44546a", lw=0.7)
    d.ax.plot([6.15, 6.15, 4.175], [1.95, 0.28, 0.28], color="#44546a", lw=0.7)
    d.save(OUT / "usecase.png")


def components():
    d = Diagram(6.6, 3.75)
    B = d.block
    B("main", 0.1, 3.0, 1.3, 0.6, "main.py", ["точка входу"])
    B("gui", 1.7, 3.0, 1.85, 0.6, "gui.py", ["PawnshopWindow (Tkinter)"])
    B("pricing", 3.85, 3.0, 1.3, 0.6, "pricing.py", ["MarketPrices"])
    B("api", 5.4, 3.0, 1.1, 0.6, "Зовнішні API", ["НБУ, SerpApi,", "AUTO.RIA"], dashed=True, fill="white")
    B("repo", 0.1, 1.8, 1.3, 0.6, "repository.py", ["SqliteRepository"])
    B("svc", 1.7, 1.8, 1.85, 0.6, "service.py", ["PawnshopService, звіти"])
    B("pdf", 3.85, 1.8, 1.3, 0.6, "pdf_export.py", ["ReportLab"])
    B("pdffile", 5.4, 1.8, 1.1, 0.6, "Файл PDF", [], dashed=True, fill="white")
    B("db", 0.1, 0.45, 1.3, 0.6, "Файл SQLite", ["pawnshop.sqlite3"], dashed=True, fill="white")
    B("bind", 1.7, 0.45, 1.85, 0.6, "pawnshop_core", ["bindings.cpp (pybind11)"])
    B("core", 3.85, 0.25, 2.65, 1.0, "lombard_core (C++17)", ["valuation.hpp, pledge.hpp,", "pledge.cpp, core.hpp",
                                                            "також: pawnshop_cli, core_tests"])
    L = d.link
    L([(1.4, 3.3), (1.7, 3.3)])
    L([(3.55, 3.3), (3.85, 3.3)])
    L([(5.15, 3.3), (5.4, 3.3)], label="HTTPS", label_at=(5.27, 3.3), label_off=(0, 0.42), size=6.5)
    L([(2.62, 3.0), (2.62, 2.4)])
    L([(3.3, 3.0), (3.3, 2.7), (4.5, 2.7), (4.5, 2.4)])
    L([(5.15, 2.1), (5.4, 2.1)])
    L([(1.7, 2.1), (1.4, 2.1)])
    L([(0.75, 1.8), (0.75, 1.05)], label="sqlite3", label_at=(0.75, 1.42), label_off=(0.28, 0), size=6.5)
    L([(2.62, 1.8), (2.62, 1.05)], label="виклики C++", label_at=(2.62, 1.42), label_off=(0.45, 0), size=6.5)
    L([(1.25, 1.8), (1.25, 1.6), (1.95, 1.6), (1.95, 1.05)])
    L([(3.55, 0.75), (3.85, 0.75)])
    d.save(OUT / "components.png")


def flow():
    d = Diagram(5.2, 5.6)
    cx = 2.2
    d.terminal("s", cx, 5.35, 2.6, 0.36, "Початок: договір, дата розрахунку d")
    d.decision("d1", cx, 4.6, 2.3, 0.7, "b ≤ d ?")
    d.process("err", 4.4, 4.6, 1.4, 0.5, ["Помилка:", "дата поза періодом"])
    d.process("p1", cx, 3.75, 2.6, 0.46, ["D = d − b", "A = max(0, d − t)"])
    d.decision("d2", cx, 2.95, 2.0, 0.66, "D ≤ g ?")
    d.process("i0", 0.6, 2.25, 1.0, 0.36, ["I = 0"])
    d.process("i1", 3.8, 2.25, 1.6, 0.36, ["I = round(S·r·D)"])
    d.process("p2", cx, 1.5, 2.6, 0.36, ["P = min(round(S·u·A), S)"])
    d.process("p3", cx, 0.95, 2.6, 0.36, ["R = S + I + P"])
    d.terminal("e", cx, 0.35, 2.0, 0.36, "Кінець: I, P, R")
    L = d.link
    L([(cx, 5.17), (cx, 4.95)])
    L([(cx, 4.25), (cx, 3.98)], label="так", label_at=(cx, 4.12), label_off=(0.2, 0))
    L([(cx + 1.15, 4.6), (3.7, 4.6)], label="ні", label_at=(3.5, 4.6), label_off=(0, 0.1))
    L([(cx, 3.52), (cx, 3.28)])
    L([(cx - 1.0, 2.95), (0.6, 2.95), (0.6, 2.43)], label="так", label_at=(0.9, 2.95), label_off=(0, 0.1))
    L([(cx + 1.0, 2.95), (3.8, 2.95), (3.8, 2.43)], label="ні", label_at=(3.5, 2.95), label_off=(0, 0.1))
    L([(0.6, 2.07), (0.6, 1.85), (cx, 1.85), (cx, 1.68)])
    L([(3.8, 2.07), (3.8, 1.85), (cx, 1.85)], "line")
    L([(cx, 1.32), (cx, 1.13)])
    L([(cx, 0.77), (cx, 0.53)])
    d.save(OUT / "flow.png")


def full_cpp():
    from uml import comb
    d = Diagram(10.2, 6.5)
    d.cls("core", 0.1, 6.2, 2.45, "LombardCore", "facade",
          attrs=["- factory_: CollateralFactory", "- policy_: shared_ptr<IInterestPolicy>",
                 "- calculator_: InterestCalculator"],
          methods=["+ createPledge(category, id, client, params)", "+ openContract(id, pledge, sum, date, ...)",
                   "+ issueContract(...)", "+ accruedInterest(contract, date)", "+ penalty(contract, date)",
                   "+ redemptionAmount(contract, date)", "+ extendContract(contract, date)",
                   "+ redeem(contract, date)", "+ checkOverdue(contract, date)", "+ putOnSale(contract, date)",
                   "+ sell(contract, date)"])
    d.cls("contract", 0.1, 3.3, 2.45, "Contract",
          attrs=["- id_, issuedOn_, periodStart_, dueDate_: int", "- termDays_, graceDays_: int",
                 "- principalCents_: int64", "- dailyRate_, penaltyRate_: int64",
                 "- payments_: vector<Payment>"],
          methods=["- settle(payment, event)", "- setPeriod(start, due)", "- transition(event, date)"])
    d.cls("payment", 0.1, 1.45, 2.45, "Payment", attrs=["- date_: int", "- interest_, penalty_: double"],
          methods=["+ date(), interest(), penalty()"])
    d.block("error", 0.1, 0.05, 2.45, 0.42, "InvalidTransitionError", ["«exception», успадковує std::runtime_error"],
            size=7.2, rounded=False)
    d.cls("ipolicy", 2.85, 6.2, 2.35, "IInterestPolicy", "interface",
          methods=["+ graceDays(): int", "+ termDays(): int", "+ dailyRate(): double", "+ penaltyRate(): double"])
    d.cls("policy", 2.85, 4.85, 2.35, "StandardInterestPolicy",
          methods=["+ graceDays(): 7", "+ termDays(): 30", "+ dailyRate(): 0.001", "+ penaltyRate(): 0.005"])
    d.cls("pledge", 2.85, 3.6, 2.45, "Pledge", "abstract", italic=True,
          attrs=["- id_: int", "- client_: Client", "- params_: PledgeParams", "- state_: unique_ptr<IState>",
                 "- strategy_: unique_ptr<IValuationStr.>", "- assigned_: bool"],
          methods=["+ category(): string {abstract}", "+ appraise(), maxLoan()", "+ state(): string",
                   "+ handle(event)", "+ assignContract()"])
    for i, name in enumerate(["JewelryPledge", "TechPledge", "VehiclePledge"]):
        d.block(name, 3.35, 0.95 - i * 0.3, 1.5, 0.22, name, size=6.8, rounded=False)
    d.cls("calc", 5.5, 6.2, 2.0, "InterestCalculator",
          methods=["+ interestCents(c, date): int64", "+ penaltyCents(c, date): int64",
                   "+ redemptionAmount(c, date)"])
    d.cls("ival", 5.5, 5.2, 2.0, "IValuationStrategy", "interface",
          methods=["+ appraise(pledge): double", "+ loanLimitRatio(): double", "+ loanCap(): double"])
    for i, name in enumerate(["JewelryValuation", "TechValuation", "VehicleValuation"]):
        d.block(name, 5.85, 3.9 - i * 0.26, 1.6, 0.2, name, size=6.6, rounded=False)
    d.cls("params", 5.5, 3.2, 2.0, "PledgeParams", attrs=["weightG, fineness, pricePerGram", "marketPrice, condition, wear",
                                                          "annualWear, mileage", "manufactureYear, valuationYear"])
    d.cls("client", 5.5, 2.0, 2.0, "Client", attrs=["- id_: int", "- fullName_, document_,", "  contact_: string"])
    d.cls("event", 5.5, 0.88, 2.0, "Event", "enumeration", attrs=["extend, redeem, expire,", "putOnSale, sell"])
    d.cls("factory", 7.75, 6.2, 2.35, "CollateralFactory", attrs=["- creators_: map<string, PledgeCreator>"],
          methods=["+ registerCreator(category, creator)", "+ create(category, id, client, params)"])
    d.cls("creator", 7.75, 5.0, 2.35, "PledgeCreator", "abstract", italic=True,
          methods=["+ create(id, client, params) {abstract}"])
    for i, name in enumerate(["JewelryCreator", "TechCreator", "VehicleCreator"]):
        d.block(name, 8.2, 3.95 - i * 0.27, 1.6, 0.2, name, size=6.6, rounded=False)
    d.cls("istate", 7.75, 3.1, 2.35, "IState", "interface", methods=["+ name(): string", "+ handle(pledge, event)"])
    for i, name in enumerate(["Accepted", "Extended", "Expired", "ForSale", "Redeemed", "Sold"]):
        d.block("s" + name, 8.2, 1.92 - i * 0.28, 1.3, 0.2, name, size=6.6, rounded=False)
    L = d.link
    # LombardCore relations along the top margin
    L([(1.9, 6.2), (1.9, 6.42), (8.9, 6.42), (8.9, 6.2)], "compose", label="factory_", label_at=(7.0, 6.42),
      label_off=(0, 0), size=6.5)
    L([(1.2, 6.2), (1.2, 6.32), (6.5, 6.32), (6.5, 6.2)], "compose", label="calculator_", label_at=(4.0, 6.32),
      label_off=(0, 0), size=6.5)
    L([(2.55, 5.75), (2.85, 5.75)], "assoc")
    L([(4.0, d.boxes["policy"][1] + d.boxes["policy"][3]), (4.0, d.boxes["ipolicy"][1])], "realize")
    L([(1.3, d.boxes["core"][1]), (1.3, 3.3)], "dep", label="«create»", label_at=(1.3, 3.4), label_off=(0.36, 0),
      size=6.5)
    L([(0.6, d.boxes["contract"][1]), (0.6, 1.45)], "compose", label="0..*", label_at=(0.6, 1.6),
      label_off=(0.22, 0), size=6.5)
    L([(2.55, 2.4), (2.85, 2.4)], "assoc", label="1", label_at=(2.75, 2.4), label_off=(0, 0.09), size=6.5)
    comb(d, (3.15, d.boxes["pledge"][1]), ["JewelryPledge", "TechPledge", "VehiclePledge"], 3.15, "inherit")
    comb(d, (5.68, d.boxes["ival"][1]), ["JewelryValuation", "TechValuation", "VehicleValuation"], 5.68, "realize")
    comb(d, (7.95, d.boxes["creator"][1]), ["JewelryCreator", "TechCreator", "VehicleCreator"], 7.95, "inherit")
    comb(d, (7.95, d.boxes["istate"][1]), ["s" + n for n in ["Accepted", "Extended", "Expired", "ForSale",
                                                          "Redeemed", "Sold"]], 7.95, "realize")
    L([(8.9, d.boxes["factory"][1]), (8.9, 5.0)], "aggregate")
    px, py, pw, ph = d.boxes["pledge"]
    L([(px + pw, 3.45), (5.38, 3.45), (5.38, 4.7), (5.5, 4.7)], "compose", label="strategy_",
      label_at=(5.38, 4.0), label_off=(0, 0), size=6.2)
    L([(px + pw, 2.75), (5.5, 2.75)], "assoc")
    L([(px + pw, 1.62), (5.5, 1.62)], "assoc")
    L([(px + pw, 2.15), (7.62, 2.15), (7.62, 2.75), (7.75, 2.75)], "compose", label="state_",
      label_at=(6.5, 2.15), label_off=(0, 0), size=6.2)
    d.save(OUT / "full_cpp.png")


def full_py():
    d = Diagram(10.2, 6.5)
    d.cls("win", 0.1, 6.15, 2.4, "PawnshopWindow", "gui.py",
          attrs=["- core, repository, binding", "- market_prices: MarketPrices", "- service: PawnshopService"],
          methods=["+ show_role()", "- _assess(), _open()", "- _operation(name)", "- _lookup_price(category)",
                   "- _export_contract(), _export_reports()"])
    d.cls("prices", 2.8, 6.15, 2.35, "MarketPrices", "pricing.py", attrs=["- _fetch", "- _settings"],
          methods=["+ gold(): PriceQuote", "+ electronics(model): PriceQuote", "+ car_brands(), car_models(brand)",
                   "+ car(brand, model, year): PriceQuote"])
    d.cls("quote", 2.8, 4.25, 1.45, "PriceQuote", "dataclass",
          attrs=["amount_uah: Decimal", "source: str", "details: str"])
    d.block("perr", 4.35, 3.6, 0.95, 0.62, "PricingError", ["(ValueError)"], size=6.8, rounded=False)
    d.cls("pdf", 5.55, 6.15, 2.1, "pdf_export", "module",
          methods=["+ register_fonts()", "+ write_contract(path, contract, ...)", "+ write_reports(path, summary, ...)"])
    d.cls("summary", 5.55, 4.85, 2.1, "ReportSummary", "dataclass",
          attrs=["start, end: date", "portfolio: dict", "overdue: list", "income: float"])
    d.cls("proc", 0.1, 3.6, 2.4, "ContractProcess", "abstract", italic=True,
          methods=["+ run(...): Contract", "+ validate(...) {abstract}", "+ appraise(...) {abstract}",
                   "+ issue(...) {abstract}", "+ save(contract) {abstract}"])
    d.cls("std", 0.1, 1.95, 2.4, "StandardContractProcess", attrs=["- core", "- repository"],
          methods=["+ validate(...), appraise(...)", "+ issue(...), save(contract)"])
    d.cls("svc", 2.8, 3.2, 2.4, "PawnshopService", "service.py",
          attrs=["- core: LombardCore", "- repository: Repository", "- _role: str", "- process"],
          methods=["+ addClient(), assess(), openContract()", "+ extendContract(), redeem(), quote()",
                   "+ expireContract(), putOnSale(), sell()", "+ checkOverdue(), searchContracts()",
                   "+ portfolio(), overdueContracts()", "+ incomeForPeriod(), reportSummary()"])
    d.cls("rport", 5.55, 3.35, 2.1, "PortfolioReport", attrs=["- repository"], methods=["+ build(): dict"])
    d.cls("rover", 5.55, 2.5, 2.1, "OverdueReport", attrs=["- repository, core"], methods=["+ build(as_of): list"])
    d.cls("rinc", 5.55, 1.65, 2.1, "IncomeReport", attrs=["- repository"], methods=["+ build(start, end): float"])
    d.cls("repo", 7.9, 6.15, 2.2, "Repository", "abstract", italic=True,
          methods=["+ save(contract) {abstract}", "+ record(c, op, day) {abstract}", "+ get(id) {abstract}",
                   "+ all() {abstract}", "+ all_at(day), get_at(id, day)", "+ next_id(), transaction()"])
    d.cls("mem", 7.85, 3.95, 1.12, "InMemoryRepository", attrs=["- _contracts"], name_fs=6.0)
    d.cls("sql", 9.03, 3.95, 1.14, "SqliteRepository", attrs=["- _db", "- _core"], methods=["- _restore()"],
          name_fs=6.0)
    d.cls("lcore", 7.9, 2.05, 2.2, "LombardCore", "C++ / pybind11",
          methods=["+ createPledge(), openContract()", "+ extendContract(), redeem()", "+ checkOverdue(), penalty()",
                   "+ putOnSale(), sell()"])
    L = d.link
    wx, wy, ww, wh = d.boxes["win"]
    L([(wx + ww, 5.6), (2.8, 5.6)], "assoc")
    L([(1.3, 6.15), (1.3, 6.35), (6.6, 6.35), (6.6, 6.15)], "dep", label="експорт PDF", label_at=(4.0, 6.35),
      label_off=(0, 0), size=6.5)
    L([(wx + ww, 4.5), (2.65, 4.5), (2.65, 2.9), (2.8, 2.9)], "assoc")
    L([(3.5, d.boxes["prices"][1]), (3.5, 4.25)], "dep", label="«create»", label_at=(3.5, 4.38), label_off=(0.35, 0),
      size=6.3)
    L([(4.8, d.boxes["prices"][1]), (4.8, 4.22)], "dep", label="«raise»", label_at=(4.8, 4.42), label_off=(0.3, 0),
      size=6.3)
    L([(6.6, d.boxes["pdf"][1]), (6.6, 4.85)], "dep")
    L([(2.8, 2.6), (2.5, 2.6)], "assoc", label="process", label_at=(2.65, 2.6), label_off=(0, 0.1), size=6.2)
    L([(1.3, 1.95), (1.3, d.boxes["proc"][1])], "inherit")
    for key, y in (("rport", 3.0), ("rover", 2.15), ("rinc", 1.3)):
        L([(5.2, y), (5.55, y)], "dep")
    L([(5.2, 3.15), (5.38, 3.15), (5.38, 4.2), (5.55, 4.2)], "dep")
    L([(4.6, 3.2), (4.6, 3.45), (7.78, 3.45), (7.78, 5.0), (7.9, 5.0)], "assoc")
    rx, ry, rw, rh = d.boxes["repo"]
    d.bus((rx + rw / 2, ry), [d.at("mem", "top"), d.at("sql", "top")], "inherit", bus_y=4.12)
    L([(9.6, d.boxes["sql"][1]), (9.6, 2.05)], "assoc", label="відтворення", label_at=(9.6, 2.45),
      label_off=(0.0, 0), size=6.2)
    sx, sy, sw, sh = d.boxes["svc"]
    L([(4.0, sy), (4.0, 0.2), (8.4, 0.2), (8.4, d.boxes["lcore"][1])], "assoc", label="pybind11",
      label_at=(6.3, 0.2), label_off=(0, 0), size=6.5)
    d.save(OUT / "full_py.png")


if __name__ == "__main__":
    for name in sys.argv[1:]:
        globals()[name]()
