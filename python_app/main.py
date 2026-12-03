"""Run the desktop application or its reproducible console demonstration."""
import argparse
import os
import sys
from datetime import date
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from python_app.repository import InMemoryRepository, SqliteRepository
from python_app.service import PawnshopService


def load_core():
    if location := os.environ.get("PAWNSHOP_CORE_DIR"):
        sys.path.insert(0, location)
    sys.path.append(str(Path(__file__).resolve().parent.parent / "cpp_core" / "build"))
    try:
        import pawnshop_core
    except ModuleNotFoundError as error:
        if error.name != "pawnshop_core":
            raise
        raise SystemExit("Спочатку зберіть модуль pawnshop_core. Інструкція наведена в README.md.") from error
    return pawnshop_core


def demo(binding):
    service = PawnshopService(binding.LombardCore(), InMemoryRepository())
    client = binding.Client()
    client.id, client.fullName, client.document, client.contact = 1, "Демонстраційний клієнт", "DEMO", "demo"
    params = binding.PledgeParams()
    params.weightG, params.fineness, params.pricePerGram = 5.2, 585, 70.0
    contract = service.openContract("jewelry", client, params, 100, date(2026, 11, 1))
    print(f"Оцінка: {contract.pledge.appraise():.2f}")
    print(f"Макс. позика: {contract.pledge.maxLoan():.2f}")
    print(f"Відсотки за продовження: {service.extendContract(contract.id, date(2026, 11, 11)):.2f}")
    print(f"Викуп після продовження: {service.redeem(contract.id, date(2026, 11, 19)):.2f}")
    print(f"Стан: {contract.pledge.state}")
    print(f"Дохід за листопад: {service.incomeForPeriod(date(2026, 11, 1), date(2026, 11, 30)):.2f}")
    try:
        service.extendContract(contract.id, date(2026, 11, 20))
    except binding.InvalidTransitionError:
        print("Помилка: викуплену заставу не можна продовжити")


def default_database():
    app_data = os.getenv("XDG_DATA_HOME")
    if not app_data and sys.platform == "win32":
        app_data = os.getenv("LOCALAPPDATA")
    return (Path(app_data) if app_data else Path.home() / ".local" / "share") / "pawnshop" / "pawnshop.sqlite3"


def main():
    parser = argparse.ArgumentParser(description="Програмне рішення для організації роботи ломбарду")
    parser.add_argument("--demo", action="store_true", help="запустити консольний контрольний приклад")
    parser.add_argument("--db", type=Path, help="файл бази для настільного застосунку")
    args = parser.parse_args()
    binding = load_core()
    if args.demo:
        demo(binding)
        return

    import tkinter as tk
    from python_app.gui import PawnshopWindow

    try:
        root = tk.Tk()
    except tk.TclError as error:
        parser.exit(1, f"Для запуску застосунку потрібний графічний сеанс: {error}\n")
    path = args.db or default_database()
    path.parent.mkdir(parents=True, exist_ok=True)
    core = binding.LombardCore()
    repository = SqliteRepository(path, core, binding.Client, binding.PledgeParams)
    try:
        PawnshopWindow(root, core, repository, binding)
        root.mainloop()
    finally:
        repository.close()


if __name__ == "__main__":
    main()
