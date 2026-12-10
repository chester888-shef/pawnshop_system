"""Pricing integration tests with controlled HTTP responses, plus PDF export."""
import shutil
import subprocess
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import pawnshop_core as binding

from python_app.pdf_export import write_contract, write_reports
from python_app.pricing import MarketPrices, PricingError, fetch_json
from python_app.repository import SqliteRepository
from python_app.service import PawnshopService, ReportSummary


class PricingTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.responses = {}
        self.settings = {"AUTO_RIA_API_KEY": "test-ria", "SERPAPI_API_KEY": "test-serp"}
        self.service = MarketPrices(self.fetch, settings=self.settings)

    def fetch(self, url, params, *, source):
        path = url.partition(".com/")[2] if ".com/" in url else params["valcode"]
        self.calls.append((path, params, source))
        return self.responses[path]

    def test_nbu_xau_converts_ounces_to_grams(self):
        self.responses["XAU"] = [
            {"cc": "USD", "rate": 42},
            {"cc": "XAU", "rate": Decimal("155517.384"), "exchangedate": "10.12.2026"},
        ]
        quote = self.service.gold()
        self.assertEqual(quote.amount_uah, Decimal("5000.00"))
        self.assertIn("10.12.2026", quote.details)
        self.assertEqual(self.calls[0][1]["date"], date.today().strftime("%Y%m%d"))

    def test_nbu_bad_or_empty_value_is_rejected(self):
        for payload in ([], [{"cc": "XAU", "rate": "NaN"}], [{"cc": "USD", "rate": 42}]):
            with self.subTest(payload=payload):
                self.responses["XAU"] = payload
                with self.assertRaisesRegex(PricingError, "XAU"):
                    self.service.gold()

    def test_ria_catalogs_and_median_price_use_official_rate(self):
        self.responses.update({
            "auto/categories/1/marks": [{"name": "Toyota", "value": 79}],
            "auto/categories/1/marks/79/models": [{"name": "Corolla", "value": 710}],
            "auto/average_price": {"total": 21, "arithmeticMean": 12100, "percentiles": {"50.0": 12000}},
            "USD": [{"cc": "USD", "rate": 42.5, "exchangedate": "10.12.2026"}],
        })
        brand = self.service.car_brands()["Toyota"]
        model = self.service.car_models(brand)["Corolla"]
        quote = self.service.car(brand, model, 2020)
        self.assertEqual(quote.amount_uah, Decimal("510000.00"))
        self.assertIn("42.5", quote.details)
        self.assertEqual(
            self.calls[2][1],
            {"api_key": "test-ria", "category_id": 1, "marka_id": 79, "model_id": 710, "yers": 2020},
        )
        self.assertEqual([name for name, _, _ in self.calls][-1], "USD")

    def test_ria_rejects_invalid_year_and_missing_median(self):
        with self.assertRaisesRegex(PricingError, "чотирма"):
            self.service.car(79, 710, 0)
        self.assertEqual(self.calls, [])
        self.responses["auto/average_price"] = {"arithmeticMean": 12000}
        with self.assertRaisesRegex(PricingError, "медіанної"):
            self.service.car(79, 710, 2020)

    def test_shopping_filters_models_currency_and_accessories(self):
        self.settings["PAWNSHOP_USD_UAH"] = "42,5"
        self.responses["search"] = {"shopping_results": [
            {"title": "Google Pixel 7 128GB", "price": "$300.00", "extracted_price": 300},
            {"title": "Google Pixel 7 128GB", "price": "US$ 400.00", "extracted_price": 400},
            {"title": "Google Pixel 7 Pro", "price": "$700.00", "extracted_price": 700},
            {"title": "For Google Pixel 7 Protective Case", "price": "$100.00", "extracted_price": 100},
            {"title": "Google Pixel 7", "price": "CA$ 100.00", "extracted_price": 100},
            {"title": "Google Pixel 7 Used", "price": "$100.00", "extracted_price": 100},
            {"title": "Google Pixel 8", "price": "$100.00", "extracted_price": 100},
            {"title": "Google Pixel 7", "price": "$100.00", "extracted_price": float("nan")},
        ]}
        quote = self.service.electronics("Google Pixel 7")
        self.assertEqual(quote.amount_uah, Decimal("14875.00"))
        self.assertIn("(2)", quote.details)
        self.assertEqual(len(self.calls), 1)
        params = self.calls[0][1]
        self.assertEqual((params["engine"], params["gl"], params["q"], params["api_key"]),
                         ("google_shopping", "us", "Google Pixel 7", "test-serp"))

    def test_shopping_falls_back_to_nbu_usd(self):
        self.responses.update({
            "search": {"shopping_results": [{"title": "iPad", "price": "$100", "extracted_price": 100}]},
            "USD": [{"cc": "USD", "rate": Decimal("41.25")}],
        })
        self.assertEqual(self.service.electronics("iPad").amount_uah, Decimal("4125.00"))
        self.assertEqual([name for name, _, _ in self.calls], ["search", "USD"])

    def test_invalid_currency_override_and_no_matching_results(self):
        self.settings["PAWNSHOP_USD_UAH"] = "-42"
        self.responses["search"] = {"shopping_results": [{"title": "iPad", "price": "$100", "extracted_price": 100}]}
        with self.assertRaisesRegex(PricingError, "PAWNSHOP_USD_UAH"):
            self.service.electronics("iPad")
        self.responses["search"] = {}
        with self.assertRaisesRegex(PricingError, "не повернув цін"):
            self.service.electronics("iPad")

    def test_keyed_services_do_not_request_without_an_api_key(self):
        self.settings.clear()
        for request, key in ((self.service.car_brands, "AUTO_RIA_API_KEY"),
                             (lambda: self.service.electronics("iPad"), "SERPAPI_API_KEY")):
            with self.subTest(key=key), self.assertRaisesRegex(PricingError, key):
                request()
        self.assertEqual(self.calls, [])

    def test_network_errors_do_not_expose_api_keys(self):
        url = "https://example.invalid"
        for error, message in (
            (HTTPError(f"{url}?api_key=secret", 429, "limit", {}, None), "обмежив"),
            (HTTPError(f"{url}?api_key=secret", 403, "forbidden", {}, None), "відхилив доступ"),
            (URLError(f"{url}?api_key=secret"), "Не вдалося"),
        ):
            with self.subTest(error=type(error)), patch("python_app.pricing.urlopen", side_effect=error):
                with self.assertRaisesRegex(PricingError, message) as context:
                    fetch_json(url, {"api_key": "secret"}, source="Постачальник")
                self.assertNotIn("secret", str(context.exception))


class PdfExportTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        core = binding.LombardCore()
        self.repository = SqliteRepository(self.path / "test.sqlite3", core, binding.Client, binding.PledgeParams)
        self.addCleanup(self.repository.close)
        self.cashier = PawnshopService(core, self.repository, role="cashier")
        self.manager = PawnshopService(core, self.repository, role="manager")
        self.day = date(2026, 11, 1)

    def open_contract(self):
        client = self.cashier.addClient("Ірина Євгеніївна <Тест>", "ДЕМО-1", "demo@example.invalid")
        params = binding.PledgeParams()
        params.weightG, params.fineness, params.pricePerGram = 5.2, 585, 70
        return self.cashier.openContract("jewelry", client, params, 100, self.day)

    def assert_pdf(self, path, *expected):
        data = path.read_bytes()
        self.assertTrue(data.startswith(b"%PDF"))
        self.assertIn(b"/ToUnicode", data)
        if shutil.which("pdftotext"):
            rendered_text = subprocess.check_output(["pdftotext", str(path), "-"], text=True)
            for value in expected:
                self.assertIn(value, rendered_text)

    def test_contract_exports_ukrainian_data_and_original_due_date(self):
        contract = self.open_contract()
        extension_day = self.day + timedelta(days=10)
        self.cashier.extendContract(contract.id, extension_day)
        path = self.path / "договір.pdf"
        snapshot = self.cashier.contractForExport(contract.id)
        write_contract(path, snapshot, "Ювелірні вироби", "Продовжено", [("Маса, г", "5,2")])
        self.assert_pdf(path, "Договір позики під заставу", "Ірина Євгеніївна <Тест>", "212,94 грн",
                        "100,00 грн", "2026-12-01", "2026-12-11", "Продовжено", "Сторінка 1")

    def test_report_exports_portfolio_overdue_and_income_for_selected_dates(self):
        contract = self.open_contract()
        report_date = self.day + timedelta(days=31)
        summary = self.manager.reportSummary(self.day, report_date)
        self.assertEqual(summary.portfolio["jewelry"]["count"], 1)
        self.assertEqual(summary.overdue, [{"contract_id": contract.id, "days": 1, "penalty": .50}])
        path = self.path / "звіти.pdf"
        write_reports(path, summary, {"jewelry": "Ювелірні вироби"})
        self.assert_pdf(path, "Поточний портфель застав", "Ювелірні вироби", "2026-12-02", "0,50 грн",
                        "Дохід за період", "0,00 грн")

    @unittest.skipUnless(shutil.which("pdftotext"), "Для перевірки верстки потрібен Poppler")
    def test_large_report_starts_overdue_table_on_first_page(self):
        rows = [{"contract_id": n, "days": 20, "penalty": 105} for n in range(1, 61)]
        summary = ReportSummary(self.day, self.day + timedelta(days=30), {}, rows, 500)
        path = self.path / "великий-звіт.pdf"
        write_reports(path, summary, {})
        content = subprocess.check_output(["pdftotext", str(path), "-"], text=True)
        pages = content.strip().split("\f")
        self.assertGreater(len(pages), 1)
        self.assertIn("Номер договору", pages[0])
        self.assertIn("Номер договору", pages[1])
        self.assertIn("Дохід за період", pages[-1])

    def test_export_respects_roles_and_validates_report_dates(self):
        with self.assertRaises(PermissionError):
            self.manager.contractForExport(1)
        with self.assertRaises(PermissionError):
            self.cashier.reportSummary(self.day, self.day)
        with self.assertRaisesRegex(ValueError, "Invalid reporting period"):
            self.manager.reportSummary(self.day, self.day - timedelta(days=1))


if __name__ == "__main__":
    unittest.main()
