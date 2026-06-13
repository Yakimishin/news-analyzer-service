# News Scor

Проект выполнен как тестовое задание для backend/AI-разработчика. Исходная постановка задачи описана в [TASK.md](TASK.md), принятые проектные решения и их обоснование - в [solution.md](solution.md).

MVP backend-сервиса для анализа новостного фона компаний по новостям из домена `.ru`.

Сервис принимает JSON с новостями, запускает асинхронную обработку, группирует новости по компании, локации и отрасли, оценивает тональность через LLM и возвращает итоговый результат через API.

## Что внутри

- `FastAPI` API;
- `Celery worker` для фоновой обработки;
- `PostgreSQL` для хранения запусков, новостей, кластеров и результатов;
- `Redis` как broker для Celery;
- кластеризация без LLM: normalization, alias map, fuzzy matching;
- LLM-ранжирование через OpenRouter;
- локальный запуск через Docker Compose;
- готовые PowerShell-скрипты в `scripts/`.

## Требования

- Docker;
- Docker Compose;
- PowerShell;
- OpenRouter API key.

## Быстрый запуск

1. Создать локальный `.env`:

```powershell
.\scripts\setup-env.ps1
```

2. Вставить реальный ключ OpenRouter в `.env`:

```env
OPENROUTER_API_KEY=твой_ключ
```

3. Запустить сервисы:

```powershell
.\scripts\start.ps1
```

4. Прогнать демонстрационные новости:

```powershell
.\scripts\run-sample.ps1 -OpenBrowser
```

5. Остановить сервисы:

```powershell
.\scripts\stop.ps1
```

Если PowerShell блокирует локальные скрипты, разреши их только для текущей сессии:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## Где смотреть результат

Результат не создается в репозитории как отдельный файл. Он сохраняется в PostgreSQL и доступен через API:

```text
GET /analysis-runs/{analysis_id}/result
```

После запуска:

```powershell
.\scripts\run-sample.ps1 -OpenBrowser
```

скрипт:

- отправит `data/sample_news.json`;
- дождется финального статуса;
- выведет `analysis_id`;
- выведет URL результата;
- откроет результат в браузере;
- сохранит JSON-копию в `.tooling/results/<analysis_id>.json`.

URL результата выглядит так:

```text
http://127.0.0.1:8000/analysis-runs/<analysis_id>/result
```

Если `analysis_id` уже известен:

```powershell
.\scripts\result.ps1 -AnalysisId <analysis_id> -OpenBrowser
```

## Формат результата

Итоговый JSON имеет верхний уровень:

```json
{
  "analysis_id": "uuid",
  "status": "completed",
  "items": [],
  "clusters": [],
  "errors": []
}
```

- `items` — результат по каждой новости: кластер, score, label, confidence, explanation, positive/negative factors.
- `clusters` — агрегаты по кластерам: состав новостей, средний score, итоговая метка, счетчики.
- `errors` — ошибки обработки отдельных новостей или всего запуска. Если ошибок нет, массив пустой.

## Основные скрипты

| Скрипт | Назначение |
| --- | --- |
| `scripts/setup-env.ps1` | Создать локальный `.env`. |
| `scripts/start.ps1` | Собрать image, поднять `api`, `worker`, `postgres`, `redis`, дождаться health-check. |
| `scripts/run-sample.ps1` | Прогнать `data/sample_news.json` и вывести ссылку на результат. |
| `scripts/status.ps1` | Показать статус анализа по `analysis_id`. |
| `scripts/result.ps1` | Показать или открыть результат анализа по `analysis_id`. |
| `scripts/logs.ps1` | Показать логи сервисов. |
| `scripts/stop.ps1` | Остановить Docker Compose. |
| `scripts/check.ps1` | Запустить тесты, lint, format-check и проверку Docker Compose config. |
| `scripts/format.ps1` | Отформатировать код через `ruff format`. |

Полный список скриптов лежит в `scripts/`.

## Полезные команды

Проверить API:

```powershell
.\scripts\health.ps1
```

Проверить статус анализа:

```powershell
.\scripts\status.ps1 -AnalysisId <analysis_id>
```

Получить результат в консоли:

```powershell
.\scripts\result.ps1 -AnalysisId <analysis_id>
```

Посмотреть логи worker-а:

```powershell
.\scripts\logs.ps1 -Service worker
```

Запустить проверки проекта:

```powershell
.\scripts\check.ps1
```

## Данные и важные файлы

- `data/sample_news.json` — демонстрационный batch новостей.
- `prompts/news_ranking.md` — runtime prompt для LLM-ранжирования.
- `prompts/postgres_transaction_agent.md` — prompt для LLM-агента диагностики PostgreSQL transaction errors.
- `solution.md` — краткое описание архитектурных решений по тестовому заданию.
- `.env.example` — пример переменных окружения без реальных секретов.
- `.env` — локальный файл с секретами, в Git не попадает.

## Остановка и очистка

Остановить сервисы:

```powershell
.\scripts\stop.ps1
```

Остановить сервисы и удалить локальный PostgreSQL volume:

```powershell
.\scripts\stop.ps1 -Volumes
```

`-Volumes` удаляет сохраненные результаты анализа, поэтому используй его только если действительно нужно очистить локальную БД.

## Если что-то не работает

- `409 Conflict` на `/result` — анализ еще не завершился; проверь статус через `scripts/status.ps1`.
- `404 Not Found` — неверный `analysis_id` или локальная БД была очищена.
- `failed` или `partial_completed` — открой результат через `scripts/result.ps1`; причины будут в `errors` и failed-элементах `items`.
- API не отвечает — проверь `scripts/logs.ps1 -Service api` и `scripts/logs.ps1 -Service worker`.
