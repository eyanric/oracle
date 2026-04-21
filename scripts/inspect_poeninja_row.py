import asyncio
import json

from playwright.async_api import async_playwright


async def main() -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        url = "https://poe.ninja/poe1/builds/mirage?class=Chieftain&skills=Righteous%20Fire"
        await page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        await page.wait_for_selector("table tbody tr", timeout=45_000)

        data = await page.evaluate(
            """
            () => {
              const tr = document.querySelector('table tbody tr');
              if (!tr) return {};
              const anchors = Array.from(tr.querySelectorAll('a')).map(a => ({
                text: (a.textContent || '').trim(),
                href: a.getAttribute('href') || '',
                outer: a.outerHTML.slice(0, 250)
              }));
              const cells = Array.from(tr.querySelectorAll('td')).map(td => (td.textContent || '').trim());
              return {
                cells,
                anchors,
                row_html: tr.outerHTML.slice(0, 4000)
              };
            }
            """
        )

        print(json.dumps(data, ensure_ascii=False, indent=2))
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
