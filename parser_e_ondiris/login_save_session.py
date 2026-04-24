from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = "https://e-ondiris.gov.kz/"
STATE_FILE = Path("state.json")


def main() -> None:
    print("[INFO] Запуск браузера для ручной авторизации...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto(BASE_URL, wait_until="domcontentloaded")

        print("[INFO] Выполните вход вручную (ЭЦП/логин) в открывшемся окне браузера.")
        input("[ACTION] После успешного входа нажмите Enter в консоли для сохранения сессии...")

        context.storage_state(path=str(STATE_FILE))
        print(f"[OK] Сессия сохранена в: {STATE_FILE.resolve()}")

        browser.close()


if __name__ == "__main__":
    main()
