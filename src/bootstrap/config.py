from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class BaseAppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


class AppSettings(BaseAppSettings):
    app_name: str = Field(validation_alias="APP_NAME")
    api_v1_prefix: str = Field(validation_alias="API_V1_PREFIX")
    environment: Literal["local", "staging", "production"] = Field(validation_alias="ENVIRONMENT")


class AuthSettings(BaseAppSettings):
    api_key: str = Field(validation_alias="API_KEY")


class DatabaseSettings(BaseAppSettings):
    database_url: str = Field(validation_alias="DATABASE_URL")


class MessagingSettings(BaseAppSettings):
    rabbitmq_url: str = Field(validation_alias="RABBITMQ_URL")
    payments_exchange: str = Field(validation_alias="PAYMENTS_EXCHANGE")
    payments_queue: str = Field(validation_alias="PAYMENTS_QUEUE")
    payments_routing_key: str = Field(validation_alias="PAYMENTS_ROUTING_KEY")
    payments_dlq: str = Field(validation_alias="PAYMENTS_DLQ")
    payments_dlx: str = Field(validation_alias="PAYMENTS_DLX")
    outbox_poll_interval_seconds: float = Field(validation_alias="OUTBOX_POLL_INTERVAL_SECONDS")
    outbox_batch_size: int = Field(validation_alias="OUTBOX_BATCH_SIZE")
    payment_retry_attempts: int = Field(validation_alias="PAYMENT_RETRY_ATTEMPTS")
    payment_retry_base_delay_seconds: int = Field(
        validation_alias="PAYMENT_RETRY_BASE_DELAY_SECONDS"
    )
    webhook_timeout_seconds: float = Field(validation_alias="WEBHOOK_TIMEOUT_SECONDS")


class Settings(BaseAppSettings):
    app: AppSettings = Field(default_factory=AppSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    messaging: MessagingSettings = Field(default_factory=MessagingSettings)


@lru_cache
def get_settings() -> Settings:
    return Settings()
