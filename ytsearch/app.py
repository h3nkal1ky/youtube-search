"""Local-only, zero-API web panel for YouTube guest-search result links."""
from __future__ import annotations

import argparse
import json
import threading
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .browser_search import scrape
from .ranking import Video, links_txt

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / 'static'


class SearchState:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.cancel_event = threading.Event()
        self.status = 'idle'
        self.stage = ''
        self.topic = ''
        self.current = 0
        self.total = 100
        self.message = ''
        self.error = ''
        self.results: list[Video] = []
        self.warnings: list[str] = []
        self.raw_count = 0
        self.started_at = ''

    def start(self, *, topic: str, count: int = 100, region: str = '',
              exclude_cyrillic: bool = True, max_scrolls: int = 60,
              browser_visible: bool = False) -> None:
        topic = topic.strip()
        if not topic or len(topic) > 200:
            raise ValueError('Запрос должен содержать от 1 до 200 символов.')
        if not 1 <= count <= 150:
            raise ValueError('Выбери от 1 до 150 видео.')
        if region not in {'', 'US', 'GB', 'CA', 'AU', 'NZ', 'DE', 'FR', 'NL', 'IE'}:
            raise ValueError('Неизвестный регион поиска.')
        if not 5 <= max_scrolls <= 100:
            raise ValueError('Число прокруток должно быть от 5 до 100.')
        with self.lock:
            if self.status == 'running':
                raise ValueError('Поиск уже выполняется.')
            self.cancel_event = threading.Event()
            self.status = 'running'
            self.stage = 'search'
            self.topic = topic
            self.current = 0
            self.total = count
            self.message = 'Запуск браузера…'
            self.error = ''
            self.results = []
            self.warnings = []
            self.raw_count = 0
            self.started_at = datetime.now(timezone.utc).isoformat()
            current_cancel = self.cancel_event

        def report(stage: str, current: int, total: int, videos: list[Video], message: str) -> None:
            with self.lock:
                self.stage, self.current, self.total = stage, current, total
                self.results = list(videos)
                self.message = message

        def run() -> None:
            try:
                items, warnings, scanned = scrape(
                    topic=topic, count=count, region=region,
                    exclude_cyrillic=exclude_cyrillic,
                    max_scrolls=max_scrolls, on_progress=report,
                    cancelled=current_cancel, headless=not browser_visible,
                )
                with self.lock:
                    self.results, self.warnings, self.raw_count = items, warnings, scanned
                    self.status, self.stage = 'done', 'done'
                    self.current = len(items)
                    self.message = f'Готово: {len(items)} видео'
            except Exception as exc:
                with self.lock:
                    self.status = 'cancelled' if current_cancel.is_set() else 'error'
                    self.error = str(exc)
                    self.message = str(exc)

        threading.Thread(target=run, daemon=True, name='youtube-search').start()

    def snapshot(self) -> dict:
        with self.lock:
            return {
                'status': self.status, 'stage': self.stage,
                'topic': self.topic, 'current': self.current, 'total': self.total,
                'message': self.message, 'error': self.error,
                'results': [v.public() for v in self.results],
                'warnings': list(self.warnings), 'raw_count': self.raw_count,
                'started_at': self.started_at,
            }

    def export_links(self) -> bytes:
        with self.lock:
            if not self.results:
                raise ValueError('Сначала выполни поиск.')
            return links_txt(self.results)


STATE = SearchState()


class Handler(BaseHTTPRequestHandler):
    server: ThreadingHTTPServer
    server_version = 'YouTubeSearchLite/3.0'

    def log_message(self, fmt: str, *args) -> None:
        pass

    def respond(self, payload: bytes, mime: str, code: int = 200, filename: str | None = None):
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        if filename:
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def json_response(self, data: dict, code: int = 200) -> None:
        self.respond(json.dumps(data, ensure_ascii=False).encode('utf-8'),
                     'application/json; charset=utf-8', code)

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == '/api/status':
            return self.json_response(STATE.snapshot())
        if path == '/api/export/links.txt':
            try:
                return self.respond(STATE.export_links(), 'text/plain; charset=utf-8',
                                    filename='links.txt')
            except ValueError as exc:
                return self.json_response({'error': str(exc)}, 400)
        paths = {
            '/': ('index.html', 'text/html; charset=utf-8'),
            '/index.html': ('index.html', 'text/html; charset=utf-8'),
            '/app.js': ('app.js', 'application/javascript; charset=utf-8'),
            '/app.css': ('app.css', 'text/css; charset=utf-8'),
        }
        if path not in paths:
            return self.json_response({'error': 'Not found'}, 404)
        filename, mime = paths[path]
        return self.respond((STATIC / filename).read_bytes(), mime)

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        # Local-only service: browser pages from unrelated origins cannot trigger searches.
        origin = self.headers.get('Origin', '')
        expected_origin = f'http://127.0.0.1:{self.server.server_port}'
        if origin and origin != expected_origin:
            return self.json_response({'error': 'Запрос с другого сайта запрещён.'}, 403)
        if path not in {'/api/search', '/api/cancel'}:
            return self.json_response({'error': 'Not found'}, 404)
        if path == '/api/cancel':
            STATE.cancel_event.set()
            return self.json_response({'ok': True})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 4096:
                raise ValueError('Некорректный размер запроса.')
            payload = json.loads(self.rfile.read(length).decode('utf-8'))
            if not isinstance(payload, dict):
                raise ValueError('Неверный формат параметров.')
            STATE.start(
                topic=str(payload.get('topic') or ''),
                count=int(payload.get('count', 100)),
                region=str(payload.get('region') or ''),
                exclude_cyrillic=payload.get('exclude_cyrillic', True) is True,
                max_scrolls=int(payload.get('max_scrolls', 60)),
                browser_visible=payload.get('browser_visible', False) is True,
            )
            return self.json_response({'ok': True}, 202)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return self.json_response({'error': str(exc)}, 400)


def main() -> None:
    parser = argparse.ArgumentParser(description='YouTube Search Rank Finder Lite')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--open-browser', action='store_true')
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error('Неверный порт')
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    address = f'http://127.0.0.1:{args.port}/'
    print('\nYouTube Search Rank Finder Lite 3.0')
    print('Панель:', address)
    print('Остановить: Ctrl+C\n')
    if args.open_browser:
        threading.Timer(1, lambda: webbrowser.open(address)).start()
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        STATE.cancel_event.set()
        server.server_close()


if __name__ == '__main__':
    main()
