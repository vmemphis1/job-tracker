"""Keeps provider credentials in the operating system's keychain instead of the SQLite file.

macOS Keychain, Windows Credential Locker and the Secret Service on Linux are used through the
``keyring`` package. When no keychain is available (for example a headless Linux box), callers fall
back to the database, whose file is readable only by the current user.
Set ``JOB_TRACKER_DISABLE_KEYRING=1`` to opt out, which the tests do.
"""

from __future__ import annotations

import logging
import os
from typing import Any

SERVICE = "job-tracker"
ACCOUNT = "llm-api-key"

log = logging.getLogger(__name__)


def _backend() -> Any | None:
    if os.environ.get("JOB_TRACKER_DISABLE_KEYRING"):
        return None
    try:
        import keyring
    except ImportError:
        return None
    backend = keyring.get_keyring()
    if type(backend).__module__.startswith(("keyring.backends.fail", "keyring.backends.null")):
        return None
    return backend


def keychain_available() -> bool:
    return _backend() is not None


def get_key(account: str = ACCOUNT) -> str | None:
    """The stored key, "" when none is stored, or None when no keychain is available."""
    backend = _backend()
    if backend is None:
        return None
    try:
        return backend.get_password(SERVICE, account) or ""
    except Exception as exc:  # noqa: BLE001
        log.warning("Could not read the API key from the keychain: %s", type(exc).__name__)
        return None


def set_key(value: str, account: str = ACCOUNT) -> bool:
    """Stores (or, for an empty value, removes) the key. Returns False when no keychain is available."""
    backend = _backend()
    if backend is None:
        return False
    try:
        if value:
            backend.set_password(SERVICE, account, value)
        else:
            try:
                backend.delete_password(SERVICE, account)
            except Exception:  # noqa: BLE001 - nothing stored
                pass
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("Could not write the API key to the keychain: %s", type(exc).__name__)
        return False
