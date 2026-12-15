"""Read YouTube guest-search result cards, preserving their display order.

No login, Google API, vidIQ, SEO scoring or visits to individual video pages.
YouTube markup and regional results may change without notice.
"""
from __future__ import annotations

from time import monotonic

from threading import Event
from typing import Callable
from urllib.parse import urlencode, parse_qs, urlparse
import re

from .ranking import Video, is_excluded

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeoutError, Error as PWError
from .selectors import CARDS, JS_SEARCH_CARDS

class SearchError(RuntimeError):
    pass


def url_video_id(url: str) -> str | None:
    parsed = urlparse(url)
    if parsed.hostname not in {"www.youtube.com", "youtube.com", "m.youtube.com", "youtu.be"}:
        return None
    if parsed.hostname == "youtu.be":
        video_id = parsed.path.lstrip("/").split("/")[0]
    else:
        video_id = (parse_qs(parsed.query).get("v") or [""])[0]
    return video_id if re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id) else None


def collect_cards(cards: list[dict], *, seen: set[str], selected: list[Video],
                  exclude_cyrillic: bool, limit: int) -> tuple[int, int]:
    """Add cards in browser order; returns (new organic results, excluded)."""
    added, rejected = 0, 0
    for card in cards:
        video_id = url_video_id(str(card.get('url') or ''))
        if not video_id or video_id in seen:
            continue
        seen.add(video_id)
        added += 1
        video = Video(
            search_rank=len(seen), video_id=video_id,
            title=str(card.get('title') or '').strip(),
            channel=str(card.get('channel') or '').strip(),
            views_text=str(card.get('views_text') or '').strip(),
            posted=str(card.get('posted') or '').strip(),
            thumbnail=str(card.get('thumbnail') or '').strip(),
        )
        if is_excluded(video, exclude_cyrillic=exclude_cyrillic):
            rejected += 1
            continue
        video.selected_rank = len(selected) + 1
        selected.append(video)
        if len(selected) >= limit:
            break
    return added, rejected


def scrape(
    *, topic: str, count: int = 100, region: str = "",
    exclude_cyrillic: bool = True, max_scrolls: int = 60,
    on_progress: Callable[[str, int, int, list[Video], str], None] | None = None,
    cancelled: Event | None = None,
    headless: bool = True,
) -> tuple[list[Video], list[str], int]:
    """Return up to `count` guest-search results; no watch-page enrichment."""
    if not topic.strip() or len(topic.strip()) > 200:
        raise ValueError('Введи поисковый запрос длиной от 1 до 200 символов.')
    if not 1 <= count <= 150:
        raise ValueError('Количество видео должно быть от 1 до 150.')
    if region not in {'', 'US', 'GB', 'CA', 'AU', 'NZ', 'DE', 'FR', 'NL', 'IE'}:
        raise ValueError('Неизвестный регион поиска.')
    if not 5 <= max_scrolls <= 100:
        raise ValueError('Число прокруток должно быть от 5 до 100.')

    selected: list[Video] = []
    seen: set[str] = set()
    warnings: list[str] = []
    rejected = 0

    def progress(stage: str, message: str) -> None:
        if on_progress:
            on_progress(stage, len(selected), count, list(selected), message)

    def check_cancel() -> None:
        if cancelled and cancelled.is_set():
            raise SearchError('Поиск остановлен пользователем.')

    def wait_for_change(page, previous, seconds):
        deadline = monotonic() + seconds
        while monotonic() < deadline:
            check_cancel()
            try:
                page.wait_for_function(
                    'args => Array.from(document.querySelectorAll(args.selector)).some(root => Array.from(root.querySelectorAll("a[href*=watch]")).some(a => !args.urls.includes(a.href) && a.href.includes("watch?v=")))',
                    arg={'selector': CARDS, 'urls': previous}, timeout=300)
                return
            except PWTimeoutError:
                continue

    check_cancel()
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=headless, channel="chromium")
        except Exception as exc:
            raise SearchError('Chromium не запустился. Выполни python -m playwright install chromium. ' + str(exc)) from exc
        try:
            context_opts: dict = {'locale': 'en-US', 'viewport': {'width': 1440, 'height': 900}}
            if region == 'US':
                context_opts['timezone_id'] = 'America/New_York'
            context = browser.new_context(**context_opts)
            context.set_default_timeout(13000)

            def block_large_assets(route):
                if route.request.resource_type in {'image', 'media', 'font'}:
                    route.abort()
                else:
                    route.continue_()

            context.route('**/*', block_large_assets)
            page = context.new_page()
            params = urlencode({'search_query': topic.strip(), 'hl': 'en', **({'gl': region} if region else {})})
            url = 'https://www.youtube.com/results?' + params
            progress('search', 'Открываю поисковую выдачу YouTube')
            try:
                page.goto(url, wait_until='commit', timeout=15000)
                wait_for_change(page, [], 16)
            except SearchError:
                raise
            except Exception as exc:
                raise SearchError('Не удалось открыть поиск YouTube: ' + str(exc)) from exc

            stale, last_seen = 0, 0
            for scroll in range(max_scrolls):
                check_cancel()
                try:
                    cards = page.evaluate(JS_SEARCH_CARDS)
                except Exception as exc:
                    raise SearchError('Не удалось прочитать результаты YouTube: ' + str(exc)) from exc
                _, new_rejected = collect_cards(cards, seen=seen, selected=selected,
                                               exclude_cyrillic=exclude_cyrillic, limit=count)
                rejected += new_rejected
                progress('search', f'Найдено: {len(selected)}/{count} · прокрутка {scroll + 1}')
                if len(selected) >= count:
                    break
                stale = stale + 1 if len(seen) == last_seen else 0
                last_seen = len(seen)
                if stale >= 5:
                    break
                try:
                    page.evaluate('window.scrollTo(0, document.documentElement.scrollHeight)')
                    wait_for_change(page, [c['url'] for c in cards], 2)
                except PWError:
                    break

            check_cancel()
            if not selected:
                title = page.title().lower()
                visible = page.locator('body').inner_text(timeout=5000).lower()[:3000]
                if 'consent' in title or 'before you continue' in title or 'captcha' in visible or 'unusual traffic' in visible:
                    raise SearchError('YouTube запросил проверку или подтверждение. Программа не обходит эти ограничения.')
                raise SearchError('Нет доступных видео. Проверьте запрос или разметку страницы YouTube.')
            if len(selected) < count:
                warnings.append(f'Получено {len(selected)} из {count} видео; поиск остановился на доступной выдаче.')
            if rejected:
                warnings.append(f'Исключено карточек с кириллицей в названии или канале: {rejected}.')
            if exclude_cyrillic:
                warnings.append('Фильтр кириллицы уменьшает долю СНГ-контента, но не определяет страну канала безошибочно.')
            progress('done', f'Готово: {len(selected)} ссылок, дополнительный анализ не выполняется')
            return selected, warnings, len(seen)
        finally:
            browser.close()
