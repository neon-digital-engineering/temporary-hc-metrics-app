import os
from dataclasses import dataclass

import keyring


KEYRING_SERVICE_NAME = "greenhouse-metrics-app"
KEYRING_USERNAME = "shared_harvest_api_key"
ENV_KEY = "GREENHOUSE_HARVEST_API_KEY"


@dataclass
class CredentialStatus:
    available: bool
    source: str


def get_shared_harvest_api_key() -> tuple[str | None, str]:
    try:
        keyring_value = keyring.get_password(KEYRING_SERVICE_NAME, KEYRING_USERNAME)
        if keyring_value:
            cleaned = keyring_value.strip()
            if cleaned:
                return cleaned, "windows_credential_manager"
    except Exception:
        # Fall back to env var when keyring backend is unavailable.
        pass

    env_value = os.getenv(ENV_KEY)
    if env_value:
        cleaned = env_value.strip()
        if cleaned:
            return cleaned, "environment_variable"

    return None, "missing"


def set_shared_harvest_api_key(value: str) -> None:
    cleaned = value.strip()
    keyring.set_password(KEYRING_SERVICE_NAME, KEYRING_USERNAME, cleaned)


def get_credential_status() -> CredentialStatus:
    key, source = get_shared_harvest_api_key()
    return CredentialStatus(available=bool(key), source=source)
