from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from playwright.sync_api import BrowserContext, Locator, Page, TimeoutError, sync_playwright

from export_excel import export_to_excel

BASE_URL = "https://e-ondiris.gov.kz/"
STATE_FILE = Path("state.json")
OUTPUT_FILE = Path("output/e_ondiris_applications.xlsx")


@dataclass
class ParseResult:
    applications: list[dict[str, Any]]
    products: list[dict[str, Any]]
    rejections: list[dict[str, Any]]


SELECTORS = {
    "applications_menu": [
        "a:has-text('Заявки')",
        "button:has-text('Заявки')",
        "[href*='application']",
    ],
    "application_rows": [
        "table tbody tr",
        ".application-list .application-row",
    ],
    "next_page": [
        "button:has-text('Далее')",
        "li.next:not(.disabled) a",
        "[aria-label='Next']",
    ],
    "detail_fields": {
        "Номер заявки": ["text=Номер заявки >> xpath=following::*[1]"],
        "Дата создания": ["text=Дата создания >> xpath=following::*[1]"],
        "Дата подачи": ["text=Дата подачи >> xpath=following::*[1]"],
        "Статус": ["text=Статус >> xpath=following::*[1]"],
        "Наименование компании": ["text=Наименование компании >> xpath=following::*[1]"],
        "БИН": ["text=БИН >> xpath=following::*[1]"],
        "Адрес": ["text=Адрес >> xpath=following::*[1]"],
        "Код КАТО": ["text=Код КАТО >> xpath=following::*[1]"],
        "Дата регистрации": ["text=Дата регистрации >> xpath=following::*[1]"],
        "Размер предприятия": ["text=Размер предприятия >> xpath=following::*[1]"],
        "ОКЭД": ["text=ОКЭД >> xpath=following::*[1]"],
        "Численность сотрудников": ["text=Численность сотрудников >> xpath=following::*[1]"],
        "Текущий шаг заявки": ["text=Текущий шаг заявки >> xpath=following::*[1]"],
        "Дата обновления": ["text=Дата обновления >> xpath=following::*[1]"],
        "Срок производства в РК": ["text=Срок производства в РК >> xpath=following::*[1]"],
    },
}


def log(msg: str) -> None:
    print(f"[INFO] {msg}")


def warn(msg: str) -> None:
    print(f"[WARN] {msg}")


def find_first(page: Page | Locator, candidates: list[str]) -> Locator | None:
    for selector in candidates:
        loc = page.locator(selector).first
        try:
            if loc.count() > 0:
                return loc
        except Exception:
            continue
    return None


def safe_text(scope: Page | Locator, selectors: list[str], default: str = "") -> str:
    for selector in selectors:
        try:
            loc = scope.locator(selector).first
            if loc.count() > 0:
                value = (loc.inner_text(timeout=2_000) or "").strip()
                if value:
                    return value
        except Exception:
            continue
    return default


def open_applications_section(page: Page) -> None:
    log("Открываю раздел заявок...")
    menu = find_first(page, SELECTORS["applications_menu"])
    if menu is None:
        warn("Не удалось найти пункт меню заявок. Проверьте селекторы.")
        return
    menu.click()
    page.wait_for_timeout(1_500)


def collect_applications_list(page: Page) -> list[dict[str, Any]]:
    log("Собираю список заявок с пагинацией...")
    all_rows: list[dict[str, Any]] = []
    page_num = 1

    while True:
        rows_locator = find_first(page, SELECTORS["application_rows"])
        if rows_locator is None:
            warn("Строки заявок не найдены на странице.")
            break

        rows = page.locator(SELECTORS["application_rows"][0])
        if rows.count() == 0:
            rows = page.locator(SELECTORS["application_rows"][1])

        row_count = rows.count()
        log(f"Страница {page_num}: найдено заявок: {row_count}")

        for idx in range(row_count):
            row = rows.nth(idx)
            item = {
                "Номер заявки": safe_text(row, ["td:nth-child(1)", ".application-number"]),
                "Дата заявки": safe_text(row, ["td:nth-child(2)", ".application-date"]),
                "Статус": safe_text(row, ["td:nth-child(3)", ".status"]),
                "Дата рассмотрения": safe_text(row, ["td:nth-child(4)", ".review-date"]),
                "Вебсайт": safe_text(row, ["td:nth-child(5)", ".website"]),
                "_row_index": idx,
            }
            all_rows.append(item)

        next_btn = find_first(page, SELECTORS["next_page"])
        if next_btn is None:
            log("Пагинация завершена.")
            break

        if not next_btn.is_enabled():
            log("Кнопка следующей страницы неактивна. Завершаю.")
            break

        next_btn.click()
        page.wait_for_timeout(1_500)
        page_num += 1

    return all_rows


def read_detail_fields(page: Page) -> dict[str, str]:
    details: dict[str, str] = {}
    for field_name, selectors in SELECTORS["detail_fields"].items():
        value = safe_text(page, selectors)
        if not value:
            warn(f"Поле '{field_name}' не найдено.")
        details[field_name] = value
    return details


def collect_products(page: Page, application_number: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    products: list[dict[str, Any]] = []
    rejections: list[dict[str, Any]] = []

    product_rows = page.locator(".product-table tbody tr, table:has-text('ТН ВЭД') tbody tr")
    count = product_rows.count()

    if count == 0:
        warn(f"В заявке {application_number} не найдено товаров.")
        return products, rejections

    for i in range(count):
        row = product_rows.nth(i)
        product = {
            "Номер заявки": application_number,
            "Наименование товара": safe_text(row, ["td:nth-child(1)", ".product-name"]),
            "Отрасль": safe_text(row, ["td:nth-child(2)", ".industry"]),
            "ОКЭД товара": safe_text(row, ["td:nth-child(3)", ".oked"]),
            "Код ТНВЭД": safe_text(row, ["td:nth-child(4)", ".tnved-code"]),
            "Наименование ТНВЭД": safe_text(row, ["td:nth-child(5)", ".tnved-name"]),
            "Единица измерения": safe_text(row, ["td:nth-child(6)", ".unit"]),
            "Мощность производства": safe_text(row, ["td:nth-child(7)", ".capacity"]),
            "Себестоимость за единицу": safe_text(row, ["td:nth-child(8)", ".cost-per-unit"]),
            "Стоимость иностранного сырья": safe_text(row, ["td:nth-child(9)", ".foreign-raw-cost"]),
            "Код ЕНС ТРУ": safe_text(row, ["td:nth-child(10)", ".ens-code"]),
            "Наименование ЕНС ТРУ": safe_text(row, ["td:nth-child(11)", ".ens-name"]),
        }
        products.append(product)

        status = (safe_text(row, [".status", "td.status"]) or "").lower()
        if "отклон" in status:
            reason = ""
            try:
                row.click()
                page.wait_for_timeout(700)
                reason = safe_text(
                    page,
                    [
                        ".modal-dialog .rejection-reason",
                        ".ant-modal-body:has-text('Причина')",
                        "text=Причина отказа >> xpath=following::*[1]",
                    ],
                )
                close_btn = find_first(page, [".modal-dialog button:has-text('Закрыть')", ".modal-dialog .btn-close"])
                if close_btn:
                    close_btn.click()
            except Exception as e:
                warn(f"Не удалось прочитать причину отказа для заявки {application_number}: {e}")

            rejections.append(
                {
                    "Номер заявки": application_number,
                    "Наименование товара": product.get("Наименование товара", ""),
                    "Причина отказа": reason,
                }
            )

    return products, rejections


def open_application_details(page: Page, row_index: int) -> bool:
    rows = page.locator(SELECTORS["application_rows"][0])
    if rows.count() == 0:
        rows = page.locator(SELECTORS["application_rows"][1])

    if row_index >= rows.count():
        warn(f"Индекс строки {row_index} вне диапазона.")
        return False

    row = rows.nth(row_index)
    try:
        details_link = find_first(row, ["a:has-text('Подробнее')", "a", "button:has-text('Открыть')"])
        if details_link:
            details_link.click()
        else:
            row.click()
        page.wait_for_timeout(1_500)
        return True
    except Exception as e:
        warn(f"Не удалось открыть карточку заявки: {e}")
        return False


def back_to_list(page: Page) -> None:
    back = find_first(page, ["button:has-text('Назад')", "a:has-text('К списку')", "[aria-label='Back']"])
    if back:
        back.click()
        page.wait_for_timeout(1_500)
    else:
        page.go_back(wait_until="domcontentloaded")
        page.wait_for_timeout(1_500)


def parse_with_session(context: BrowserContext) -> ParseResult:
    page = context.new_page()
    log("Открываю сайт с сохранённой сессией...")
    page.goto(BASE_URL, wait_until="domcontentloaded")

    try:
        page.wait_for_load_state("networkidle", timeout=15_000)
    except TimeoutError:
        warn("Долгая загрузка страницы, продолжаю парсинг с текущим состоянием.")

    open_applications_section(page)
    app_list = collect_applications_list(page)

    applications: list[dict[str, Any]] = []
    products_all: list[dict[str, Any]] = []
    rejections_all: list[dict[str, Any]] = []

    for i, app in enumerate(app_list):
        log(f"Обрабатываю заявку {i + 1}/{len(app_list)}")

        # Вернуться в начало раздела списка перед открытием конкретной записи
        open_applications_section(page)

        if not open_application_details(page, app.get("_row_index", 0)):
            continue

        detail_fields = read_detail_fields(page)
        merged_app = {
            "Номер заявки": app.get("Номер заявки") or detail_fields.get("Номер заявки", ""),
            "Дата заявки": app.get("Дата заявки", ""),
            "Статус": app.get("Статус") or detail_fields.get("Статус", ""),
            "Дата рассмотрения": app.get("Дата рассмотрения", ""),
            "Вебсайт": app.get("Вебсайт", ""),
            **detail_fields,
        }
        applications.append(merged_app)

        app_number = merged_app.get("Номер заявки", "")
        products, rejections = collect_products(page, app_number)
        products_all.extend(products)
        rejections_all.extend(rejections)

        back_to_list(page)

    return ParseResult(applications=applications, products=products_all, rejections=rejections_all)


def main() -> None:
    if not STATE_FILE.exists():
        raise FileNotFoundError(
            "Файл state.json не найден. Сначала выполните: python login_save_session.py"
        )

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=str(STATE_FILE))

        result = parse_with_session(context)
        exported = export_to_excel(
            applications=result.applications,
            products=result.products,
            rejections=result.rejections,
            output_file=OUTPUT_FILE,
        )

        browser.close()

    print(f"[OK] Экспорт завершён: {exported.resolve()}")
    print(f"[OK] Заявок: {len(result.applications)}")
    print(f"[OK] Товаров: {len(result.products)}")
    print(f"[OK] Отказов: {len(result.rejections)}")


if __name__ == "__main__":
    main()
