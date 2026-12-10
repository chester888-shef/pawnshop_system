"""Retrieve reference prices without involving the C++ valuation rules."""
import json
import os
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, DecimalException, ROUND_HALF_UP
from http.client import HTTPException
from statistics import median
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

NBU = "https://bank.gov.ua/NBUStatService/v1/statdirectory/exchangenew"
RIA = "https://developers.ria.com/auto"
SHOPPING = "https://serpapi.com/search"
TROY_OUNCE_GRAMS = Decimal("31.1034768")
RESPONSE_LIMIT = 2 * 1024 * 1024
SHOPPING_VARIANTS = {"pro", "plus", "max", "mini", "ultra", "lite", "se"}
SHOPPING_ACCESSORIES = {"case", "cover", "protector", "replacement", "charger", "adapter", "cable", "strap"}
SHOPPING_USED = {"used", "refurbished", "renewed"}


class PricingError(ValueError):
    """A safe, user-facing error that never includes a request URL or API key."""


@dataclass(frozen=True)
class PriceQuote:
    amount_uah: Decimal
    source: str
    details: str


def fetch_json(url, params, *, source):
    url = f"{url}?{urlencode(params)}"
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "PawnshopCourse/1.0"})
    try:
        with urlopen(request, timeout=7) as response:
            body = response.read(RESPONSE_LIMIT + 1)
    except HTTPError as error:
        try:
            if error.code in (401, 403):
                raise PricingError(f"{source} відхилив доступ. Перевір ключ і доступні API.") from None
            if error.code == 429:
                raise PricingError(f"{source} обмежив кількість запитів. Спробуй пізніше.") from None
            if error.code == 400 and source == "AUTO.RIA":
                raise PricingError("AUTO.RIA не оцінив авто за цими параметрами. Перевір марку, модель і рік.") from None
            raise PricingError(f"{source} не повернув дані (HTTP {error.code}).") from None
        finally:
            error.close()
    except (OSError, HTTPException):
        raise PricingError(f"Не вдалося з’єднатися з {source}. Перевір інтернет або введи ціну вручну.") from None
    if len(body) > RESPONSE_LIMIT:
        raise PricingError(f"{source} повернув завелику відповідь.")
    try:
        return json.loads(body, parse_float=Decimal)
    except (ValueError, UnicodeError, DecimalException):
        raise PricingError(f"{source} повернув нечитабельну відповідь.") from None


def positive_decimal(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        return None
    try:
        result = Decimal(str(value))
    except DecimalException:
        return None
    return result if result.is_finite() and result > 0 else None


def make_quote(amount, source, details):
    try:
        amount = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except DecimalException:
        raise PricingError(f"{source} повернув ціну поза підтримуваними межами.") from None
    if amount <= 0:
        raise PricingError(f"{source} повернув ціну нижче однієї копійки.")
    return PriceQuote(amount, source, details)


class MarketPrices:
    def __init__(self, fetch=fetch_json, *, settings=None):
        self._fetch = fetch
        self._settings = os.environ if settings is None else settings

    def _key(self, name, source):
        key = self._settings.get(name, "").strip()
        if not key:
            raise PricingError(f"Щоб отримати ціну з {source}, задай змінну {name}.")
        return key

    def _nbu_rate(self, code):
        params = {"json": "", "valcode": code, "date": date.today().strftime("%Y%m%d")}
        rows = self._fetch(NBU, params, source="НБУ")
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict) and row.get("cc") == code:
                    rate = positive_decimal(row.get("rate"))
                    if rate is not None:
                        return rate, row.get("exchangedate")
        raise PricingError(f"НБУ не повернув ціни або курсу для {code}.")

    def _usd_rate(self):
        configured = self._settings.get("PAWNSHOP_USD_UAH", "").strip()
        if configured:
            rate = positive_decimal(configured.replace(",", "."))
            if rate is None:
                raise PricingError("PAWNSHOP_USD_UAH має містити додатний курс гривні за долар.")
            return rate, "заданий курс"
        rate, day = self._nbu_rate("USD")
        return rate, f"курс НБУ на {day}" if day else "курс НБУ"

    def gold(self):
        rate, day = self._nbu_rate("XAU")
        details = f"XAU на {day}, грн за грам" if day else "XAU, грн за грам"
        try:
            return make_quote(rate / TROY_OUNCE_GRAMS, "НБУ", details)
        except DecimalException:
            raise PricingError("НБУ повернув ціну XAU поза підтримуваними межами.") from None

    def _ria(self, path, params):
        key = self._key("AUTO_RIA_API_KEY", "AUTO.RIA")
        return self._fetch(f"{RIA}/{path}", {"api_key": key, **params}, source="AUTO.RIA")

    def _ria_options(self, path):
        data = self._ria(path, {})
        options = {}
        if isinstance(data, list):
            for row in data:
                if not isinstance(row, dict):
                    continue
                name, code = row.get("name"), row.get("value")
                if isinstance(name, str) and name.strip() and type(code) is int and code > 0:
                    label = name.strip()
                    if label in options and options[label] != code:
                        label = f"{label} ({code})"
                    options[label] = code
        if not options:
            raise PricingError("AUTO.RIA не повернув доступних марок або моделей.")
        return dict(sorted(options.items(), key=lambda item: item[0].casefold()))

    def car_brands(self):
        return self._ria_options("categories/1/marks")

    def car_models(self, brand):
        return self._ria_options(f"categories/1/marks/{brand}/models")

    def car(self, brand, model, year):
        if not 1000 <= year <= 9999:
            raise PricingError("Укажи рік випуску авто чотирма цифрами.")
        data = self._ria("average_price", {"category_id": 1, "marka_id": brand, "model_id": model, "yers": year})
        percentiles = data.get("percentiles") if isinstance(data, dict) else None
        usd = positive_decimal(percentiles.get("50.0")) if isinstance(percentiles, dict) else None
        if usd is None:
            raise PricingError("AUTO.RIA не повернув медіанної ціни для цієї марки, моделі та року.")
        return self._usd_quote(usd, "AUTO.RIA", "Медіанна ціна оголошень")

    def electronics(self, model):
        query = model.strip()
        terms = set(re.findall(r"[^\W_]+", query.casefold()))
        if not terms:
            raise PricingError("Укажи точну назву моделі техніки.")
        key = self._key("SERPAPI_API_KEY", "SerpApi")
        data = self._fetch(
            SHOPPING, {"engine": "google_shopping", "q": query, "gl": "us", "hl": "en", "api_key": key},
            source="SerpApi",
        )
        if not isinstance(data, dict) or data.get("error"):
            raise PricingError("SerpApi не виконав пошук. Перевір ключ і залишок запитів.")
        results = data.get("shopping_results")
        prices = []
        excluded = (SHOPPING_VARIANTS | SHOPPING_ACCESSORIES | SHOPPING_USED) - terms
        if isinstance(results, list):
            for result in results:
                if not isinstance(result, dict):
                    continue
                title, display_price = result.get("title"), result.get("price")
                if not isinstance(title, str) or not isinstance(display_price, str):
                    continue
                title = title.casefold()
                title_terms = set(re.findall(r"[^\W_]+", title))
                if not terms.issubset(title_terms) or not excluded.isdisjoint(title_terms):
                    continue
                if not re.match(r"^(?:US\$|USD\s*|\$)\s*[0-9]", display_price.strip()):
                    continue
                price = positive_decimal(result.get("extracted_price"))
                if price is not None:
                    prices.append(price)
        if not prices:
            raise PricingError("Google Shopping не повернув цін у доларах для вказаної моделі.")
        try:
            return self._usd_quote(median(prices), "Google Shopping / SerpApi", f"Медіана пропозицій США ({len(prices)})")
        except DecimalException:
            raise PricingError("SerpApi повернув ціну поза підтримуваними межами.") from None

    def _usd_quote(self, usd, source, description):
        rate, label = self._usd_rate()
        try:
            return make_quote(usd * rate, source, f"{description}, {label} {rate:f} грн/USD")
        except DecimalException:
            raise PricingError(f"{source} повернув ціну поза підтримуваними межами.") from None
