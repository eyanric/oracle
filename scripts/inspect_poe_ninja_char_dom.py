import asyncio
import json

from playwright.async_api import async_playwright

URL = "https://poe.ninja/poe1/builds/mirage/character/Brainwar-1546/Brain%E3%86%8D?i=0&search=class%3DChieftain%26skills%3DRighteous%2BFire"


async def main() -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        responses: list[dict] = []

        async def on_response(resp):
            try:
                u = resp.url
                if any(k in u.lower() for k in ["pob", "build", "api", "character"]):
                    responses.append({
                        "status": resp.status,
                        "url": u,
                        "ct": (resp.headers.get("content-type") or ""),
                    })
            except Exception:
                pass

        page.on("response", on_response)

        await page.goto(URL, wait_until="domcontentloaded", timeout=60_000)
        await page.wait_for_timeout(5000)

        data = await page.evaluate(
            """
            () => {
              const links = Array.from(document.querySelectorAll('a[href]')).map(a => ({
                text: (a.textContent || '').trim().slice(0, 80),
                href: a.getAttribute('href') || ''
              }));
              const buttons = Array.from(document.querySelectorAll('button')).map(b => ({
                text: (b.textContent || '').trim().slice(0, 80),
                attrs: Array.from(b.attributes).map(x => [x.name, x.value])
              }));
              const copyEls = Array.from(document.querySelectorAll('[data-clipboard-text], [data-copy], [data-copy-text], [data-testid]')).map(e => ({
                tag: e.tagName,
                attrs: Array.from(e.attributes).map(x => [x.name, x.value]),
                text: (e.textContent || '').trim().slice(0, 80)
              })).slice(0, 120);
              const scriptSnips = Array.from(document.querySelectorAll('script'))
                .map(s => s.textContent || '')
                .filter(t => /(pob|pastebin|pobb\.in|poe\.build|character|inventoryId|socketedItems)/i.test(t))
                .map(t => t.slice(0, 2000))
                .slice(0, 10);
              return {
                title: document.title,
                url: location.href,
                links,
                buttons,
                copyEls,
                scriptSnips,
                htmlHead: document.documentElement.outerHTML.slice(0, 5000)
              };
            }
            """
        )

        payload = {
          "responses": responses[:120],
          "dom": data,
        }
        with open("scripts/inspect_char_output.json", "w", encoding="utf-8") as fh:
          json.dump(payload, fh, ensure_ascii=False, indent=2)
        print("Wrote scripts/inspect_char_output.json")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
