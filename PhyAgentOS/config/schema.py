"""Forge and Skill runtime configuration schema using Pydantic."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel
from pydantic_settings import BaseSettings


class Base(BaseModel):
    """Base model that accepts both camelCase and snake_case keys."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


DEFAULT_RESOURCE_REGISTRY_URL = "https://paos-resource-platform.dev.x-era.com"


class ResourceRegistryConfig(Base):
    """Public artifact registry used for Skill and Forge Runtime downloads."""

    url: str = DEFAULT_RESOURCE_REGISTRY_URL

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        normalized = value.strip().rstrip("/")
        if normalized and not normalized.startswith(("http://", "https://")):
            raise ValueError("resourceRegistry.url must be an HTTP(S) URL")
        return normalized


class Config(BaseSettings):
    """Root configuration for the Forge and Skill runtime CLI."""

    resource_registry: ResourceRegistryConfig = Field(default_factory=ResourceRegistryConfig)

    @model_validator(mode="before")
    @classmethod
    def reject_legacy_runtime_config(cls, value: Any) -> Any:
        if isinstance(value, dict) and "runtime" in value:
            raise ValueError(
                "legacy `runtime` configuration is unsupported; remove it"
            )
        if isinstance(value, dict) and isinstance(value.get("forge"), dict):
            unsupported = sorted(
                set(value["forge"])
                & {"enabled", "baseUrl", "base_url", "apiVersion", "api_version"}
            )
            if unsupported:
                raise ValueError(
                    "Forge execution endpoints come only from an active installed Skill; "
                    f"remove unsupported forge key(s): {', '.join(unsupported)}"
                )
        return value

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="ignore",
        env_prefix="PhyAgentOS_",
        env_nested_delimiter="__",
    )
