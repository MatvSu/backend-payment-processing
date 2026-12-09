# Асинхронная обработка платежей

FastAPI принимает платёж, PostgreSQL хранит его состояние, а один FastStream consumer обрабатывает событие `payments.new` и отправляет webhook. Шлюз эмулирует обработку за 2–5 секунд с вероятностью успеха 90%.

## Запуск Docker Compose

Из корня проекта скопировать `.env.example` в `.env`. В этом файле задать `API_KEY`, учётные данные PostgreSQL и RabbitMQ и внешние порты.

```sh
cp .env.example .env
docker compose --env-file .env -f docker/docker-compose.yml up --build -d
```

Compose поднимает PostgreSQL, RabbitMQ, API и consumer. Миграции Alembic применяются автоматически перед запуском API. PostgreSQL и RabbitMQ используют отдельные тома проекта.

Адрес API с настройками из `.env.example` — `http://127.0.0.1:8000`. Внешние порты задаются через `PAYMENT_API_PORT` и `RABBITMQ_MANAGEMENT_PORT`.

PostgreSQL инициализирует базу по `POSTGRES_DB`, `POSTGRES_USER` и `POSTGRES_PASSWORD` при первом запуске с пустым томом. RabbitMQ аналогично создаёт начального пользователя по `RABBITMQ_USER` и `RABBITMQ_PASSWORD`. Изменение `.env` само по себе не меняет учётные записи в существующих томах.

## API

Для выполнения запросов через Swagger UI указать значение `API_KEY` в диалоге **Authorize**. [Swagger UI](http://127.0.0.1:8000/docs)

### Создание платежа

В `webhook_url` указать адрес получателя уведомления.

```sh
curl -i -X POST http://127.0.0.1:8000/api/v1/payments \
  -H 'X-API-Key: local-payment-api-key' \
  -H 'Idempotency-Key: demo-payment-1' \
  -H 'Content-Type: application/json' \
  -d '{"amount":"125.50","currency":"RUB","description":"Тестовый платёж","metadata":{"reference":"demo"},"webhook_url":"https://example.com/webhook"}'
```

Ответ `202 Accepted`:

```json
{
  "payment_id": "eaf325fa-468d-4a25-8b7a-886c4f14a03c",
  "status": "pending",
  "created_at": "2026-12-08T09:15:00Z"
}
```

Повтор с тем же `Idempotency-Key` и теми же данными возвращает тот же `payment_id` и текущий статус без создания второго события. Если данные изменились, API возвращает `409 Conflict`. Сумма хранится в PostgreSQL как `NUMERIC`. Для точной передачи десятичной суммы значение передаётся строкой.

### Получение платежа

В путь запроса подставить `payment_id` из ответа `POST`.

```sh
curl -i http://127.0.0.1:8000/api/v1/payments/eaf325fa-468d-4a25-8b7a-886c4f14a03c \
  -H 'X-API-Key: local-payment-api-key'
```

Ответ содержит `payment_id`, `status`, `amount`, `currency`, `description`, `metadata`, `idempotency_key`, `webhook_url`, `created_at` и `processed_at`. До обработки `processed_at` равен `null`. Для неизвестного платежа возвращается `404`, без действительного `X-API-Key` — `401`.

## Обработка и доставка

1. `AcceptPaymentRequest` сериализует запросы с одинаковым ключом и фиксирует записи `payments` и `outbox` одной транзакцией через Unit of Work.
2. Цикл outbox внутри процесса consumer забирает строки через `FOR UPDATE SKIP LOCKED`. `published_at` устанавливается после подтверждения RabbitMQ. При ошибке публикации строка остаётся в outbox и будет повторена.
3. Единственный подписчик читает `payments.new`. `ProcessPayment` блокирует платёж, эмулирует шлюз и фиксирует итог. Повторная доставка использует сохранённый итог.
4. Consumer отправляет `POST` на `webhook_url`. В теле передаются `payment_id`, `status`, `amount`, `currency` и `processed_at`. Заголовок `Idempotency-Key` содержит ID платежа и остаётся одинаковым при повторе. Ответ `2xx` фиксирует успешную доставку. При разрыве между получением ответа и записью в БД webhook может прийти ещё раз.
5. Всего выполняется до трёх попыток. Первая выполняется сразу, а задержка экспоненциально удваивается между повторами, составляя 1 секунду после первой ошибки и 2 секунды после второй. RabbitMQ возвращает сообщения из `payments.new.retry.1s` и `payments.new.retry.2s` в `payments.new` по истечении TTL. После третьей ошибки сообщение попадает в `payments.new.dlq`. Исходное сообщение подтверждается после подтверждения публикации следующего брокером.

### Блокировка платежа

`SELECT FOR UPDATE` защищает от параллельной обработки одного платежа. Блокировка удерживается во время эмуляции шлюза и отправки webhook, поэтому конкурирующие записи ждут завершения транзакции. При подключении реального шлюза платёж можно захватывать короткой транзакцией с арендой, а шлюз и webhook вызывать вне транзакции.

### Проверка webhook и DLQ

Для проверки доставки открыть Webhook.site и скопировать адрес вида `https://webhook.site/<id>` под заголовком **Your unique URL**. Указать этот адрес в `webhook_url` при создании платежа. После обработки платежа входящий `POST` появится на открытой странице. [Webhook.site](https://webhook.site/)

Для проверки DLQ создать платёж с новым `Idempotency-Key` и заведомо недоступным адресом `http://127.0.0.1:1/webhook` внутри контейнера consumer. После трёх неудачных попыток открыть **Queues and Streams → payments.new.dlq → Get messages**. Для просмотра с возвратом сообщения в очередь выбрать **Nack message requeue true**. Вход по `RABBITMQ_USER` и `RABBITMQ_PASSWORD` из `.env`. [Веб-интерфейс RabbitMQ](http://127.0.0.1:15672)

## Структура

Разделение на слои, Unit of Work, Repository, Reader и мапперы перенесены из рабочего проекта. Оставлены компоненты, необходимые для приёма платежа, обработки и доставки результата.

| Слой | Ответственность |
| --- | --- |
| `src/presentation/http` и `src/presentation/rmq` | HTTP API, API-ключ, общий обработчик ошибок, подписчик FastStream и подтверждения сообщений |
| `src/application` | Интеракторы, DTO и интерфейсы репозитория, reader, outbox и шлюза |
| `src/domain` | Платёж, переходы статусов, события, Unit of Work и интерфейс маппера |
| `src/infrastructure` | SQLAlchemy, мапперы, репозиторий, reader, хранилище outbox, RabbitMQ, шлюз, webhook и DI |

`POST` вызывает интерактор, а `GET` обращается к интерфейсу `PaymentReader`. HTTP-статусы прикладных ошибок задаёт `response_map.py`.

## Проверки кода

```sh
uv run --locked ruff format --check
uv run --locked ruff check
uv run --locked mypy
```

## Интеграционные тесты

Для запуска нужны `uv`, Docker CLI (`docker`) с доступом к запущенному Docker Engine и Docker Compose. Тесты используют отдельный Compose-проект `payment-processing-test`. Если основной стек уже запущен, в `.env` задать свободные порты через `PAYMENT_API_PORT` и `RABBITMQ_MANAGEMENT_PORT`.

```sh
docker compose --env-file .env -p payment-processing-test -f docker/docker-compose.yml up --build --wait
uv run --locked pytest -q
```

Семь тестов используют реальные PostgreSQL и RabbitMQ. Проверяются идемпотентность, ответ `422` без `Idempotency-Key`, авторизация API, повтор webhook и попадание в DLQ после трёх ошибок. Тест outbox останавливает RabbitMQ и проверяет доставку накопленного события после восстановления брокера без перезапуска consumer. Приёмник webhook создаётся на время прогона внутри тестовой сети.
