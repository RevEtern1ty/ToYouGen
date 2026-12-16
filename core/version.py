"""Define the application version and supported runtime versions."""

from __future__ import annotations


APP_NAME = "ToYouGen"
APP_VERSION = "1.0.0-rc.3"
MINIMUM_PYTHON = (3, 11)
APP_DATA_SCHEMA_VERSION = 1
MIN_SUPPORTED_DATA_SCHEMA_VERSION = 1


def release_metadata() -> dict[str, object]:
    return {
        "application": APP_NAME,
        "version": APP_VERSION,
        "data_schema_version": APP_DATA_SCHEMA_VERSION,
        "minimum_supported_data_schema_version": (
            MIN_SUPPORTED_DATA_SCHEMA_VERSION
        ),
    }
