# AsyncPayments

AsyncPayments is a microservice for asynchronous payment processing built with FastAPI, PostgreSQL, RabbitMQ, and SQLAlchemy async.

The service accepts payment requests, stores them in the database, publishes processing events through the outbox pattern, processes payments asynchronously in a consumer, and sends the result to a client webhook.

## Features

- `POST /api/v1/payments` with required `Idempotency-Key`
- `GET /api/v1/payments/{payment_id}`
- Static API key authentication via `X-API-Key`
- Outbox pattern for reliable event publishing
- One RabbitMQ consumer that:
  - emulates payment processing in 2-5 seconds
  - returns `succeeded` in 90% of cases and `failed` in 10%
  - updates the payment status in PostgreSQL
  - sends a webhook notification
  - retries webhook delivery 3 times with exponential backoff
  - publishes permanently failed messages to a dead-letter queue
- Docker Compose environment with `postgres`, `rabbitmq`, `api`, `consumer`, and `migrator`
- API served with `gunicorn` and `uvicorn` workers

## Architecture

The project follows a clean-ish layered structure:

```text
src/
├── api/              # FastAPI routers, schemas, HTTP dependencies
├── application/      # Use cases, commands, lifecycle orchestration
├── auth/             # Authentication dependencies
├── bootstrap/        # App builder, settings, logging, lifespan
├── domain/           # Domain entities and enums
├── infrastructure/   # DB, messaging, webhook delivery, repositories
├── main.py           # API entrypoint
└── run_consumer.py   # Consumer entrypoint
```

## Quick Start

1. Make sure Docker and Docker Compose are installed.
2. Copy `.env.example` to `.env`.
3. Start the stack:

```bash
docker compose up --build
```

Available services:

- API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- OpenAPI schema: `http://localhost:8000/openapi.json`
- Healthcheck: `http://localhost:8000/health`
- RabbitMQ UI: `http://localhost:15672`

RabbitMQ default credentials:

- Username: `guest`
- Password: `guest`

## Configuration

All application settings are loaded from environment variables via `pydantic-settings`.

Example `.env`:

```env
# Application settings
APP_NAME=AsyncPayments
API_V1_PREFIX=/api/v1
ENVIRONMENT=local

# Authentication settings
API_KEY=secret-api-key

# Database settings
DATABASE_URL=postgresql+asyncpg://postgres:postgres@postgres:5432/asyncpayments

# Messaging settings
RABBITMQ_URL=amqp://guest:guest@rabbitmq:5672/
PAYMENTS_EXCHANGE=payments
PAYMENTS_QUEUE=payments.new
PAYMENTS_ROUTING_KEY=payments.new
PAYMENTS_DLQ=payments.dead
PAYMENTS_DLX=payments.dlx

# Outbox settings
OUTBOX_POLL_INTERVAL_SECONDS=1.0
OUTBOX_BATCH_SIZE=100

# Retry settings
PAYMENT_RETRY_ATTEMPTS=3
PAYMENT_RETRY_BASE_DELAY_SECONDS=2

# Webhook settings
WEBHOOK_TIMEOUT_SECONDS=10.0
```

## How It Works

1. The API accepts a payment request.
2. The service stores the payment and an outbox event in one database transaction.
3. The outbox publisher sends the event to RabbitMQ.
4. The consumer receives the event and emulates payment processing.
5. The consumer updates the payment status in PostgreSQL.
6. The consumer sends a webhook with the processing result.
7. If webhook delivery keeps failing, the message is sent to the dead-letter queue.

## API Usage

All protected endpoints require:

```text
X-API-Key: secret-api-key
```

`POST /api/v1/payments` also requires:

```text
Idempotency-Key: unique-request-key
```

### Create Payment

```bash
curl -X POST "http://localhost:8000/api/v1/payments" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: secret-api-key" \
  -H "Idempotency-Key: demo-payment-001" \
  -d '{
    "amount": "100.50",
    "currency": "RUB",
    "description": "Order #42",
    "metadata": {
      "order_id": 42
    },
    "webhook_url": "https://example.com/webhooks/payment"
  }'
```

Example response:

```json
{
  "payment_id": "8b7cf451-4fa7-4a10-9d2e-7388d1ca4c4b",
  "status": "pending",
  "created_at": "2026-03-30T15:43:54.373079Z"
}
```

### Get Payment

```bash
curl "http://localhost:8000/api/v1/payments/8b7cf451-4fa7-4a10-9d2e-7388d1ca4c4b" \
  -H "X-API-Key: secret-api-key"
```

### Idempotency Check

If you send the same `Idempotency-Key` again, the service returns the already created payment instead of creating a duplicate one.

## Webhook Testing

The easiest way to test webhook delivery is to use a temporary request bin such as `https://webhook.site/`.

Recommended flow:

1. Open `https://webhook.site/`
2. Copy the generated URL
3. Use it as `webhook_url` in `POST /api/v1/payments`
4. Wait a few seconds
5. Verify that the webhook request appears in the webhook.site UI

## Migrations

Run migrations manually:

```bash
alembic upgrade head
```

In Docker Compose, migrations are applied by the `migrator` service on startup.

## Local Development

Install dependencies:

```bash
poetry install --with dev
```

Run the API locally:

```bash
uvicorn src.main:app --reload
```

Run the consumer locally:

```bash
python -m src.run_consumer
```

## Quality Checks

Run tests:

```bash
python -m pytest -o addopts='' -q
```

Run linters:

```bash
python -m ruff check src tests alembic
python -m black --check .
python -m isort --check-only .
python -m mypy src
python -m bandit -r src
python -m safety check
```

## Notes

- The API container runs with:

```bash
gunicorn src.main:app \
  -k uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000 \
  --workers 2
```

- `nginx` is intentionally not included in this test project.
- `migrator` is a one-shot container and is expected to exit with code `0` after applying migrations.
