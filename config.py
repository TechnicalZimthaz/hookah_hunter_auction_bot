import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_ids: tuple[int, ...]
    admin_chat_id: int
    channel_id: int
    storage_path: Path


def _get_required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Environment variable {name} is required")
    return value


def _get_required_int_env(name: str) -> int:
    value = _get_required_env(name)
    try:
        return int(value)
    except ValueError as exc:
        raise RuntimeError(f"Environment variable {name} must be an integer") from exc


def _get_admin_ids() -> tuple[int, ...]:
    raw_value = os.getenv("ADMIN_IDS") or os.getenv("ADMIN_ID")
    if not raw_value:
        raise RuntimeError("Environment variable ADMIN_IDS is required")

    admin_ids: list[int] = []
    for item in raw_value.split(","):
        item = item.strip()
        if not item:
            continue

        try:
            admin_ids.append(int(item))
        except ValueError as exc:
            raise RuntimeError("Environment variable ADMIN_IDS must contain integer IDs") from exc

    if not admin_ids:
        raise RuntimeError("Environment variable ADMIN_IDS must contain at least one ID")

    return tuple(dict.fromkeys(admin_ids))


def load_config() -> Config:
    load_dotenv()
    admin_ids = _get_admin_ids()

    return Config(
        bot_token=_get_required_env("BOT_TOKEN"),
        admin_ids=admin_ids,
        admin_chat_id=int(os.getenv("ADMIN_CHAT_ID") or admin_ids[0]),
        channel_id=_get_required_int_env("CHANNEL_ID"),
        storage_path=Path(os.getenv("STORAGE_PATH", "data/applications.json")),
    )
