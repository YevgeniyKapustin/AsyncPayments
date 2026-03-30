from faststream.rabbit import RabbitBroker, RabbitExchange, RabbitQueue

from src.bootstrap.config import get_settings

messaging_settings = get_settings().messaging

payments_exchange = RabbitExchange(messaging_settings.payments_exchange, durable=True)
payments_dlx = RabbitExchange(messaging_settings.payments_dlx, durable=True)
payments_queue = RabbitQueue(
    messaging_settings.payments_queue,
    durable=True,
    routing_key=messaging_settings.payments_routing_key,
    arguments={"x-dead-letter-exchange": messaging_settings.payments_dlx},
)
payments_dlq = RabbitQueue(
    messaging_settings.payments_dlq,
    durable=True,
    routing_key=messaging_settings.payments_dlq,
)

broker = RabbitBroker(
    messaging_settings.rabbitmq_url,
    fail_fast=False,
    reconnect_interval=5.0,
)
