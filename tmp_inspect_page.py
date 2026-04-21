from playwright.sync_api import sync_playwright

url = 'https://poe.ninja/poe1/builds/mirage'
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    page.goto(url, wait_until='domcontentloaded', timeout=60000)
    page.wait_for_selector("table tbody tr, [data-testid='no-results'], .no-results", timeout=60000)
    rows = page.query_selector_all('table tbody tr')
    print('ROW_COUNT', len(rows))
    selectors = [
        "button[data-testid='load-more']",
        "button:has-text('Load more')",
        "button:has-text('Load More')",
        "button:has-text('Show more')",
        "button:has-text('Show More')",
        "a:has-text('Load more')",
        "a:has-text('Load More')",
    ]
    for sel in selectors:
        if page.query_selector(sel):
            print('BUTTON', sel)
    print('SCROLL_HEIGHT', page.evaluate('document.body.scrollHeight'))
    browser.close()
