"""
poe.ninja Playwright scraper for ORACLE.

Strategy:
  1. Navigate to poe.ninja/poe1/builds/{league-slug}?class=…&skills=…
  2. Wait for the build table to hydrate (React island)
  3. Extract character rows: name, account, level, class, PoB link
  4. Handle pagination (click "Load more" or scroll) until the 100-build cap is reached

The poe.ninja builds page is an Astro SSR shell with a React island for the
table, so we must run a real browser (Playwright) to see the rendered data.

Rate limiting: 800 ms delay between page navigations by default.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import urllib.parse
from typing import Optional

from playwright.async_api import Browser, BrowserContext, Page, async_playwright

from oracle.config import OracleConfig, league_to_slug
from oracle.db.cache import Cache, url_key
from oracle.models.build import BuildEntry

log = logging.getLogger(__name__)

# CSS selector for the builds table rows — based on observed poe.ninja structure
_ROW_SELECTOR = "table tbody tr"
# Try multiple text casings and data-testid variants
_LOAD_MORE_SELECTORS = [
    "button[data-testid='load-more']",
    "button:has-text('Load more')",
    "button:has-text('Load More')",
    "button:has-text('Show more')",
    "button:has-text('Show More')",
    "a:has-text('Load more')",
    "a:has-text('Load More')",
]
# Timeout waiting for the table to appear after navigation (ms)
_TABLE_TIMEOUT = 45_000
_BASE_URL = "https://poe.ninja"
BUILD_CAP = 100


class PoeNinjaScraper:
    """
    Scrapes build summaries from poe.ninja using a headless Playwright browser.
    """

    def __init__(self, config: OracleConfig, cache: Cache) -> None:
        self._config = config
        self._cache = cache
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    async def start(self) -> None:
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(
            headless=self._config.headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        self._context = await self._browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1440, "height": 900},
        )
        # Avoid bot detection by masking navigator.webdriver
        await self._context.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})"
        )

    async def stop(self) -> None:
        if self._context:
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if hasattr(self, "_pw"):
            await self._pw.stop()

    async def __aenter__(self) -> "PoeNinjaScraper":
        await self.start()
        return self

    async def __aexit__(self, *_exc) -> None:
        await self.stop()

    # ── Public API ────────────────────────────────────────────────────────────

    async def fetch_builds(self, limit: int = BUILD_CAP) -> list[BuildEntry]:
        """
        Fetch the first 100 builds matching `config.filters` from poe.ninja.
        Returns a list of BuildEntry objects (without PoB data yet).
        """
        cfg = self._config
        slug = league_to_slug(cfg.league, cfg.filters.mode)
        url = self._build_url(slug, include_advanced=True)
        cache_key = url_key(url + f"_cap{limit}")

        cached = await self._cache.get_json(cache_key)
        if cached is not None and len(cached) > 0:
            log.info("poe.ninja: cache hit for %s (%d entries)", url, len(cached))
            return [BuildEntry(**e) for e in cached]
        if cached is not None and len(cached) == 0:
            log.warning("poe.ninja: ignoring stale empty cache entry for %s", url)

        log.info("poe.ninja: scraping %s (cap=%d)", url, limit)
        entries = await self._scrape_pages(url, limit)

        if not entries and self._has_advanced_filters():
            relaxed_url = self._build_url(slug, include_advanced=False)
            log.warning(
                "poe.ninja returned 0 rows for advanced filter query; retrying relaxed fetch: %s",
                relaxed_url,
            )
            entries = await self._scrape_pages(relaxed_url, limit)

        if entries:
            await self._cache.set_json(
                cache_key,
                [self._entry_to_dict(e) for e in entries],
                ttl=cfg.cache_ttl,
            )
            log.info("poe.ninja: scraped %d builds, cached", len(entries))
        else:
            log.warning("poe.ninja: scraped 0 builds; not caching empty result")
        return entries

    # ── Internals ─────────────────────────────────────────────────────────────

    def _build_url(self, slug: str, *, include_advanced: bool) -> str:
        params: dict[str, str] = {}
        f = self._config.filters
        if f.class_name:
            params["class"] = f.class_name
        if f.skills:
            params["skills"] = "+".join(f.skills)
        if include_advanced and f.support_gems:
            params["support"] = "+".join(f.support_gems)
        if include_advanced and f.items:
            params["item"] = "+".join(f.items)
        if include_advanced and f.passives:
            params["passive"] = "+".join(f.passives)
        if include_advanced and f.atlas:
            params["atlas"] = "+".join(f.atlas)
        if include_advanced and f.bandit:
            params["bandit"] = f.bandit
        if include_advanced and f.pantheon_major:
            params["pantheon_major"] = f.pantheon_major
        if include_advanced and f.pantheon_minor:
            params["pantheon_minor"] = f.pantheon_minor

        search_parts: list[str] = []
        if f.class_name:
            search_parts.append(f"class={f.class_name}")
        if f.skills:
            search_parts.append("skills=" + "+".join(f.skills))
        if include_advanced and f.support_gems:
            search_parts.append("support=" + "+".join(f.support_gems))
        if include_advanced and f.items:
            search_parts.append("item=" + "+".join(f.items))
        if include_advanced and f.passives:
            search_parts.append("passive=" + "+".join(f.passives))
        if include_advanced and f.atlas:
            search_parts.append("atlas=" + "+".join(f.atlas))
        if include_advanced and f.bandit:
            search_parts.append(f"bandit={f.bandit}")
        if include_advanced and f.pantheon_major:
            search_parts.append(f"pantheon_major={f.pantheon_major}")
        if include_advanced and f.pantheon_minor:
            search_parts.append(f"pantheon_minor={f.pantheon_minor}")
        if include_advanced and f.search:
            search_parts.append(f.search)

        if search_parts:
            params["search"] = "&".join(search_parts)

        qs = "&".join(f"{k}={urllib.parse.quote(v)}" for k, v in params.items())
        base = f"{_BASE_URL}/poe1/builds/{slug}"
        return f"{base}?{qs}" if qs else base

    def _has_advanced_filters(self) -> bool:
        f = self._config.filters
        return bool(
            f.support_gems
            or f.items
            or f.passives
            or f.atlas
            or f.bandit
            or f.pantheon_major
            or f.pantheon_minor
            or f.search
        )

    async def _scrape_pages(self, url: str, limit: int) -> list[BuildEntry]:
        assert self._context
        page = await self._context.new_page()
        try:
            return await self._collect_builds(page, url, limit)
        finally:
            await page.close()

    async def _collect_builds(self, page: Page, url: str, limit: int) -> list[BuildEntry]:
        entries: list[BuildEntry] = []
        delay_ms = self._config.request_delay_ms

        log.debug("Navigating to %s", url)
        await page.goto(url, wait_until="domcontentloaded", timeout=60_000)

        # Wait for the table or an error message
        try:
            await page.wait_for_selector(
                f"{_ROW_SELECTOR}, [data-testid='no-results'], .no-results",
                timeout=_TABLE_TIMEOUT,
            )
        except Exception:
            log.warning("poe.ninja: timed out waiting for table at %s", url)
            return entries

        seen_names: set[str] = set()
        while len(entries) < limit:
            rows = await page.query_selector_all(_ROW_SELECTOR)
            current_row_count = len(rows)
            new_entries = await self._parse_rows(rows, page, url)

            # Only add entries we haven't seen yet.
            for e in new_entries:
                if e.character_name and e.character_name not in seen_names:
                    entries.append(e)
                    seen_names.add(e.character_name)

            print(f"PROGRESS:collect:{len(entries)}/{limit}", flush=True)

            if len(entries) >= limit:
                break

            # Scroll to bottom to reveal lazy-loaded content / Load more button.
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await asyncio.sleep(1.0)

            # Try each known Load more selector.
            load_more = None
            for sel in _LOAD_MORE_SELECTORS:
                try:
                    load_more = await page.query_selector(sel)
                    if load_more:
                        break
                except Exception:
                    continue

            if load_more:
                await load_more.scroll_into_view_if_needed()
                try:
                    await load_more.click()
                except Exception as exc:
                    log.debug("Load more click failed: %s", exc)
                    load_more = None

            if load_more:
                # Wait for new rows to appear (up to 20 seconds).
                try:
                    await page.wait_for_function(
                        f"document.querySelectorAll('{_ROW_SELECTOR}').length > {current_row_count}",
                        timeout=20_000,
                    )
                except Exception:
                    log.debug("poe.ninja: no new rows appeared after Load more")
                    load_more = None
                else:
                    await asyncio.sleep(delay_ms / 1000)
                    continue

            log.debug("No 'Load more' button or click failed, trying infinite scroll")
            scrolled = False
            for attempt in range(5):
                await page.evaluate("window.scrollBy(0, window.innerHeight)")
                await asyncio.sleep(1.0)
                rows = await page.query_selector_all(_ROW_SELECTOR)
                if len(rows) > current_row_count:
                    scrolled = True
                    break

            if not scrolled:
                log.debug("No additional rows appeared after infinite scroll, stopping at %d builds", len(entries))
                break

        return entries[:limit]

    async def _parse_rows(
        self, rows: list, page: Page, base_url: str
    ) -> list[BuildEntry]:
        league = self._config.league
        entries: list[BuildEntry] = []

        # Extract all row data via page.evaluate for efficiency
        row_data: list[dict] = await page.evaluate("""
            () => {
                const rows = document.querySelectorAll('table tbody tr');
                const KNOWN_CLASSES = new Set([
                    'Chieftain','Marauder','Duelist','Ranger','Shadow','Witch','Templar','Scion',
                    'Juggernaut','Berserker','Slayer','Gladiator','Champion',
                    'Deadeye','Raider','Pathfinder',
                    'Assassin','Saboteur','Trickster',
                    'Necromancer','Elementalist','Occultist',
                    'Inquisitor','Hierophant','Guardian','Ascendant'
                ]);
                return Array.from(rows).map(tr => {
                    const data = {
                        rank: 0, character_name: '', account_name: '',
                        level: 0, character_class: '', pob_url: '', ninja_url: ''
                    };

                    // ── Account + Character from link href ──
                    // Current poe.ninja links look like:
                    //   /poe1/builds/{league}/character/{account}/{character}?i=0...
                    // Older variants may still expose account/character in query params.
                    const allLinks = tr.querySelectorAll('a[href]');
                    for (const a of allLinks) {
                        const href = a.getAttribute('href') || '';
                        try {
                            const full = href.startsWith('http')
                                ? href
                                : 'https://poe.ninja' + href;
                            const url = new URL(full);
                            let acct = url.searchParams.get('account');
                            let char = url.searchParams.get('character');

                            if (!acct || !char) {
                                const m = url.pathname.match(/\\/character\\/([^/]+)\\/([^/?#]+)/);
                                if (m) {
                                    acct = decodeURIComponent(m[1]);
                                    char = decodeURIComponent(m[2]);
                                }
                            }

                            if (acct && char) {
                                data.account_name = acct;
                                data.character_name = char;
                                data.ninja_url = full;
                                const idx = parseInt(url.searchParams.get('i') || '', 10);
                                if (!isNaN(idx) && idx >= 0) {
                                    data.rank = idx + 1;
                                }
                                break;
                            }
                        } catch(e) {}
                    }

                    // Fallback: character name from link text
                    if (!data.character_name) {
                        for (const a of allLinks) {
                            const txt = (a.textContent || '').trim();
                            if (txt && txt.length > 2 && txt.length < 40 && !txt.includes(' ')) {
                                data.character_name = txt;
                                break;
                            }
                        }
                    }

                    // ── Level: first td whose content is a plausible level (60-100) ──
                    const cells = tr.querySelectorAll('td');
                    for (const cell of cells) {
                        const txt = (cell.textContent || '').trim();
                        const n = parseInt(txt, 10);
                        if (!isNaN(n) && n >= 60 && n <= 100 && txt === String(n)) {
                            data.level = n;
                            break;
                        }
                    }

                    // ── Class: icon metadata first, then text fallback ──
                    const classImg = tr.querySelector('td:nth-child(2) img[alt], td:nth-child(2) img[title]');
                    if (classImg) {
                        const alt = (classImg.getAttribute('alt') || '').trim();
                        const title = (classImg.getAttribute('title') || '').trim();
                        if (KNOWN_CLASSES.has(alt)) data.character_class = alt;
                        else if (KNOWN_CLASSES.has(title)) data.character_class = title;
                    }

                    // Fallback: scan td text for known class names
                    for (const cell of cells) {
                        if (data.character_class) break;
                        const txt = (cell.textContent || '').trim();
                        if (KNOWN_CLASSES.has(txt)) {
                            data.character_class = txt;
                            break;
                        }
                        // Also check span/anchor children
                        for (const child of cell.querySelectorAll('span,a')) {
                            const ctxt = (child.textContent || '').trim();
                            if (KNOWN_CLASSES.has(ctxt)) {
                                data.character_class = ctxt;
                                break;
                            }
                        }
                        if (data.character_class) break;
                    }

                    // ── PoB link ──
                    const pobLink = tr.querySelector(
                        'a[href*="pobb.in"],a[href*="pastebin.com"],a[href*="poe.build"]'
                    );
                    if (pobLink) data.pob_url = pobLink.getAttribute('href') || '';

                    // ── Rank fallback: first numeric td ──
                    if (!data.rank && cells.length > 0) {
                        const rTxt = (cells[0].textContent || '').trim();
                        const rn = parseInt(rTxt, 10);
                        if (!isNaN(rn) && rn > 0) data.rank = rn;
                    }

                    return data;
                });
            }
        """)

        for rd in row_data:
            name = rd.get("character_name", "").strip()
            if not name:
                continue
            entry = BuildEntry(
                character_name=name,
                account_name=rd.get("account_name", ""),
                character_class=rd.get("character_class", ""),
                level=rd.get("level", 0),
                rank=rd.get("rank", 0),
                league=league,
                pob_url=rd.get("pob_url", ""),
                ninja_url=rd.get("ninja_url", ""),
            )
            entries.append(entry)

        return entries

    async def fetch_character_pob_url(self, entry: BuildEntry) -> str:
        """
        Visit the poe.ninja character profile page for this entry and extract
        the PoB code link if it's displayed there.
        """
        if not entry.ninja_url:
            return ""

        cache_key = url_key(f"ninja_pob_{entry.ninja_url}")
        cached = await self._cache.get(cache_key)
        if cached is not None:
            return cached

        assert self._context
        page = await self._context.new_page()
        try:
            await page.goto(entry.ninja_url, wait_until="domcontentloaded", timeout=35_000)
            # Some pages keep background activity alive; avoid networkidle waits here.
            await page.wait_for_timeout(1500)
            pob_url: str = await page.evaluate("""
                () => {
                    const fromHref = document.querySelector(
                      'a[href*="pobb.in"], a[href*="pastebin.com"], a[href*="poe.build"], a[href*="?pob="]'
                    );
                    if (fromHref && fromHref.href) return fromHref.href;

                    const clipped = document.querySelector('[data-clipboard-text*="pobb.in"], [data-clipboard-text*="pastebin.com"], [data-clipboard-text*="poe.build"], [data-clipboard-text*="?pob="]');
                    if (clipped) {
                        const txt = clipped.getAttribute('data-clipboard-text') || '';
                        if (txt) return txt;
                    }

                    const html = document.documentElement ? document.documentElement.innerHTML : '';
                    const m = html.match(/https?:\\/\\/(?:pobb\\.in|pastebin\\.com|poe\\.build)[^\"'<>\\s]+/i);
                    if (m) return m[0];

                    const m2 = html.match(/([?&]pob=[a-zA-Z0-9+/_=-]+)/i);
                    if (m2) return 'https://poe.ninja' + m2[1];
                    return '';
                }
            """)
            await asyncio.sleep(self._config.request_delay_ms / 1000)
        except Exception as exc:
            log.warning("Failed to fetch PoB URL from %s: %s", entry.ninja_url, exc)
            pob_url = ""
        finally:
            await page.close()

        await self._cache.set(cache_key, pob_url, ttl=self._config.cache_ttl)
        return pob_url

    async def fetch_character_pob_code(self, entry: BuildEntry) -> str:
        """
        Visit a poe.ninja character page and capture the internal character API
        response that includes `pathOfBuildingExport`.
        """
        if not entry.ninja_url:
            return ""

        cache_key = url_key(f"ninja_pob_code_{entry.ninja_url}")
        cached = await self._cache.get(cache_key)
        if cached is not None:
            return cached

        assert self._context
        page = await self._context.new_page()
        code = ""
        try:
            def _is_character_api(resp) -> bool:
                return (
                    resp.status == 200
                    and "/poe1/api/builds/" in resp.url
                    and "/character?" in resp.url
                )

            async with page.expect_response(_is_character_api, timeout=35_000) as resp_info:
                await page.goto(entry.ninja_url, wait_until="domcontentloaded", timeout=35_000)

            resp = await resp_info.value
            payload = await resp.json()
            code = (payload.get("pathOfBuildingExport") or "").strip()

            # Fallback path: attempt short wait and DOM extraction for custom pob:// links.
            if not code:
                await page.wait_for_timeout(1500)
                href = await page.evaluate("""
                    () => {
                      const a = document.querySelector('a[href^="pob://"]');
                      return a ? (a.getAttribute('href') || '') : '';
                    }
                """)
                if href and "pob=" in href:
                    try:
                        from urllib.parse import urlparse, parse_qs
                        q = parse_qs(urlparse(href).query)
                        code = (q.get("pob") or [""])[0]
                    except Exception:
                        code = ""

            await asyncio.sleep(self._config.request_delay_ms / 1000)
        except Exception as exc:
            log.warning("Failed to fetch PoB code from %s: %s", entry.ninja_url, exc)
            code = ""
        finally:
            await page.close()

        await self._cache.set(cache_key, code, ttl=self._config.cache_ttl)
        return code

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _entry_to_dict(e: BuildEntry) -> dict:
        return {
            "character_name": e.character_name,
            "account_name": e.account_name,
            "character_class": e.character_class,
            "level": e.level,
            "rank": e.rank,
            "league": e.league,
            "experience": e.experience,
            "pob_code": e.pob_code,
            "pob_url": e.pob_url,
            "twitch": e.twitch,
            "ninja_url": e.ninja_url,
        }
