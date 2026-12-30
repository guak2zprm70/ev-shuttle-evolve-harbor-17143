"""Runtime configuration for the shuttle dispatch service.

Values arrive as a plain mapping so container, test and command line
callers share one validation path. Defaults describe the offline lab
topology: an application process, a Postgres sidecar and a Redis sidecar
on one internal network, with every image and package version pinned in
the deployment files rather than resolved at runtime.
"""

from dataclasses import dataclass

SERVICE_NAME = "ev-shuttle-dispatch"
DEFAULT_DB_HOST = "db"
DEFAULT_DB_PORT = 5432
DEFAULT_CACHE_HOST = "cache"
DEFAULT_CACHE_PORT = 6379
LOG_LEVELS = ("debug", "info", "warning", "error")


@dataclass(frozen=True)
class ServiceConfig:
    service_name: str = SERVICE_NAME
    environment_name: str = "lab"
    db_host: str = DEFAULT_DB_HOST
    db_port: int = DEFAULT_DB_PORT
    db_name: str = "shuttle_lab"
    cache_host: str = DEFAULT_CACHE_HOST
    cache_port: int = DEFAULT_CACHE_PORT
    log_level: str = "info"
    max_passengers: int = 12
    request_timeout_seconds: float = 5.0

    def validate(self) -> "ServiceConfig":
        if not self.service_name.strip():
            raise ValueError("service_name must not be blank")
        if self.log_level not in LOG_LEVELS:
            raise ValueError(f"log_level must be one of {LOG_LEVELS}")
        for label, port in (("db_port", self.db_port), ("cache_port", self.cache_port)):
            if not 1 <= int(port) <= 65535:
                raise ValueError(f"{label} is outside the TCP port range")
        if self.max_passengers < 1:
            raise ValueError("max_passengers must be positive")
        if self.request_timeout_seconds <= 0:
            raise ValueError("request_timeout_seconds must be positive")
        return self

    @classmethod
    def from_mapping(cls, values: dict | None) -> "ServiceConfig":
        raw = dict(values or {})
        picked = {}
        for field_name in cls.__dataclass_fields__:
            env_key = "SHUTTLE_" + field_name.upper()
            if env_key in raw:
                picked[field_name] = raw[env_key]
            elif field_name in raw:
                picked[field_name] = raw[field_name]
        for numeric in ("db_port", "cache_port", "max_passengers"):
            if numeric in picked:
                picked[numeric] = int(picked[numeric])
        if "request_timeout_seconds" in picked:
            picked["request_timeout_seconds"] = float(picked["request_timeout_seconds"])
        if "log_level" in picked:
            picked["log_level"] = str(picked["log_level"]).lower()
        return cls(**picked).validate()

    def db_endpoint(self) -> str:
        return f"{self.db_host}:{self.db_port}/{self.db_name}"

    def cache_endpoint(self) -> str:
        return f"{self.cache_host}:{self.cache_port}"

    def summary(self) -> dict:
        return {
            "service": self.service_name,
            "environment": self.environment_name,
            "db": self.db_endpoint(),
            "cache": self.cache_endpoint(),
            "log_level": self.log_level,
            "max_passengers": self.max_passengers,
        }


def default_config() -> ServiceConfig:
    return ServiceConfig().validate()
