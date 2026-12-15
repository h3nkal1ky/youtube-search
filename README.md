# YouTube Search
[![Tests](https://github.com/h3nkal1ky/youtube-search/actions/workflows/check.yml/badge.svg)](https://github.com/h3nkal1ky/youtube-search/actions) · Python 3.13 · Chromium · GPLv3

**Из запроса в список ссылок за один сеанс.** Откройте локальную панель, задайте тему и регион, скопируйте результат или скачайте `links.txt`. История запросов не записывается.

[Единое приложение](https://github.com/h3nkal1ky/youtube-workspace) · [Comment Desk](https://github.com/h3nkal1ky/youtube-comment-desk)

![Локальная панель поиска](docs/preview.png)

## Запуск

В Windows с Python 3.13 откройте `setup.bat`, затем `start.bat`. Для Linux и macOS:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
sh start.sh
```

Панель доступна на http://127.0.0.1:8765 до остановки сервера через Ctrl+C. В Linux могут понадобиться системные пакеты Chromium (`python -m playwright install-deps chromium`).

## Как работает

`app.py` управляет одной задачей и отдаёт JSON локальной странице. `browser_search.py` читает гостевую выдачу. `selectors.py` описывает два варианта карточек. `ranking.py` готовит ссылки в порядке выдачи. Пересылка запроса на YouTube требует сети.

До 150 видео. Одинаковые ID удаляются. Фильтр кириллицы проверяет текст, не страну. Выдача зависит от региона, HTML и ограничений YouTube. Проверки доступа не обходятся. Используйте с учётом правил сервиса.

## Проверка

Из активного окружения запустите `python -m unittest discover -s tests`. Браузерные тесты перехватывают запросы и подставляют локальные страницы. Для изменения разметки добавьте новую карточку в `tests/test_browser.py`.
