"""Global pytest fixtures ensuring isolated in-memory keyring across all host OSes & CI."""

from __future__ import annotations

import os
from typing import Iterator

import pytest

from aim_md.sync_pairing import clear_memory_keyring_for_tests


os.environ.setdefault("AIM_MD_KEYRING_BACKEND", "memory")


@pytest.fixture(autouse=True)
def _isolate_sync_memory_keyring() -> Iterator[None]:
    clear_memory_keyring_for_tests()
    yield
    clear_memory_keyring_for_tests()
