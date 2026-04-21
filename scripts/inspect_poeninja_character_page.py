import asyncio
import json

from playwright.async_api import async_playwright


URL = "https://poe.ninja/poe1/builds/mirage/character/Brainwar-1546/Brain%E3%86%8D?i=0&search=class%3DChieftain%26skills%3DRighteous%2BFire"


async def main() -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        seen = []

        async def on_response(resp):
            try:
                ct = (resp.headers.get("content-type") or "").lower()
                if "json" in ct or "/api/" in resp.url:
                    seen.append((resp.url, resp.status, ct))
            except Exception:
                pass

        page.on("response", on_response)
        await page.goto(URL, wait_until="networkidle", timeout=90_000)

        print("=== API/JSON responses ===")
        for url, status, ct in seen:
            print(status, url, ct)

        data = await page.evaluate(
            """
            () => {
              const scripts = Array.from(document.querySelectorAll('script[type="application/json"], script[type="application/ld+json"], script'));
              const hits = [];
              for (const s of scripts) {
                const t = (s.textContent || '');
                if (!t) continue;
                const needles = ['inventoryId','socketedItems','passive', 'account', 'character', 'chaos'];
                if (needles.some(n => t.includes(n))) {
                  hits.push(t.slice(0, 1200));
                }
                if (hits.length >= 5) break;
              }
              return {
                title: document.title,
                html_snip: document.documentElement.outerHTML.slice(0, 2500),
                script_hits: hits,
              };
            }
            """
        )

        print("=== PAGE TITLE ===")
        print(data["title"])
        print("=== SCRIPT HITS (first snippets) ===")
        for i, s in enumerate(data["script_hits"], 1):
            print(f"--- snippet {i} ---")
            print(s)

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
