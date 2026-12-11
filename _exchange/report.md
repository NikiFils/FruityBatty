# Отчёт по задаче 28 — публикация FruityBatty v1.0 на GitHub

Дата: 11.12.2026. Код не менялся — только git и выкладка.

## 1. Что сделано

1. `git init` — репозиторий создан в корне проекта (Git ещё не был инициализирован).
2. Перед `git add` проверено, что секреты и артефакты **не** попадут в коммит:
   `git check-ignore -v` подтвердил, что `_github-kit/.env`,
   `_github-kit/github_config.py`, `OUT/`, `build/`, `*.exe`, `__pycache__`
   игнорируются. В индексе из «похожего на секрет» только `_github-kit/.env.example`
   и исходник `bat/config.py`.
3. Удалён мусорный пустой файл `8` в корне (след старого запуска с `2>&1`).
4. `git add -A` → **158 файлов**, `git commit -m "Release FruityBatty v1.0"`
   → коммит **`fec481f`** (26 780 строк).
5. `git branch -M main`; `git remote add origin https://github.com/NikiFils/FruityBatty.git`.
6. `git push -u origin main` → **успешно** (`* [new branch] main -> main`,
   ветка `main` отслеживает `origin/main`). Аутентификация — сохранённые
   учётные данные GitHub (`NikiFils`) в Git Credential Manager: токен в команду
   не подставлялся, `gh` не использовался.
7. `git tag v1.0.0` + `git push origin v1.0.0` → **успешно**
   (`* [new tag] v1.0.0 -> v1.0.0`).
8. Проверка по API: `NikiFils/FruityBatty`, `private=false`,
   `default_branch=main`; `git ls-remote origin` показывает
   `refs/heads/main` и `refs/tags/v1.0.0`.
9. После проверки обновлены `_exchange/report.md` и `memory-bank/*`
   (отчёт, changelog, карта, активные задачи) — отдельный коммит
   **`f0a888f`** «Docs: отчёт по задаче 28…», он тоже отправлен в `main`.
   Тег `v1.0.0` остался на `fec481f` — именно из него собран релиз.

## 2. GitHub Actions

Тег `v1.0.0` запустил `.github/workflows/release.yml` (сборка двух `.exe` на
`windows-latest`), пуш в `main` — `.github/workflows/tests.yml` (тесты).
**Оба прогона завершились успешно** (`completed / success`):

* Actions: https://github.com/NikiFils/FruityBatty/actions
* Релиз по тегу: https://github.com/NikiFils/FruityBatty/actions/workflows/release.yml
* Тесты: https://github.com/NikiFils/FruityBatty/actions/workflows/tests.yml
* Опубликованный релиз: https://github.com/NikiFils/FruityBatty/releases/tag/v1.0.0
  — к нему приложены `FruityBatty.exe` (33,9 МБ) и
  `FruityBatty_launcher.exe` (13,3 МБ).

## 3. Файлы

| Файл | Что изменилось |
|---|---|
| `.git/` | создан репозиторий, ветка `main`, remote `origin`, тег `v1.0.0` |
| `8` | удалён (пустой мусорный файл) |
| `_exchange/report.md`, `memory-bank/*` | отчёт по задаче 28 |
| код, тесты, ассеты | **без изменений** (565 тестов как в задаче 27) |

## 4. Как проверить

1. Открыть https://github.com/NikiFils/FruityBatty — на месте `main.pyw`,
   `bat/`, `assets/`, `tests/`, `.github/workflows/`.
2. https://github.com/NikiFils/FruityBatty/actions — «Релиз» по тегу `v1.0.0`
   и «Тесты» по `main`: оба прогона зелёные (`completed / success`).
3. https://github.com/NikiFils/FruityBatty/releases/tag/v1.0.0 — приложены
   `FruityBatty.exe` (33,9 МБ) и `FruityBatty_launcher.exe` (13,3 МБ).
4. Локально: `git log --oneline -1`, `git remote -v`, `git tag`, `git status`
   (рабочее дерево чистое).

## 5. Замечания

* По `git add .` в публичный репозиторий попали служебные папки `_exchange/`
  (`task.md`, отчёты), `memory-bank/`, `_github-kit/`, `pic/` (мастер-архив
  картинок, 14,7 МБ) и `.clinerules/`. Если держать их публично не нужно:
  `git rm -r --cached _exchange pic` и дописать в `.gitignore` — код и релиз
  `.exe` от этого не зависят.
* `OUT/` и `build/` (233 МБ) остались локально, в репозиторий не пошли —
  `.exe` прикладывает workflow.
