import asyncio
import json
from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any


Application = dict[str, Any]

ACTIVE_STATUSES = {"approved"}
FINAL_STATUSES = {"rejected", "sold", "expired", "cancelled"}
VALID_STATUSES = {"pending", "approved", "rejected", "sold", "expired", "cancelled"}


class JsonApplicationStore:
    def __init__(self, storage_path: str | Path) -> None:
        self.storage_path = Path(storage_path)
        self._lock = asyncio.Lock()

    async def init_storage(self) -> None:
        async with self._lock:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            if not self.storage_path.exists():
                self._write_applications([])
                return

            applications = self._read_applications()
            if not isinstance(applications, list):
                raise RuntimeError("Applications storage must contain a JSON list")

            changed = False
            for application in applications:
                if not isinstance(application, dict):
                    continue

                if "review_messages" in application:
                    continue

                review_chat_id = application.get("review_chat_id")
                review_message_id = application.get("review_message_id")
                try:
                    if review_chat_id is not None and review_message_id is not None:
                        application["review_messages"] = [
                            {
                                "chat_id": int(review_chat_id),
                                "message_id": int(review_message_id),
                            }
                        ]
                    else:
                        application["review_messages"] = []
                except (TypeError, ValueError):
                    application["review_messages"] = []

                changed = True

            if changed:
                self._write_applications(applications)

    async def create_application(
        self,
        user_id: int,
        username: str | None,
        title: str,
        description: str,
        price_amount: Decimal | str | float,
        currency: str,
        photo_id: str,
        *,
        bid_step: Decimal | str | float | None = None,
        category: str | None = None,
        condition: str | None = None,
        city: str | None = None,
        delivery_method: str | None = None,
        delivery_payer: str | None = None,
        contact: str | None = None,
        payment_receipt_id: str | None = None,
    ) -> int:
        initial_price = self._normalize_money(price_amount)
        if bid_step is not None:
            bid_step = self._normalize_money(bid_step)
        else:
            bid_step = self._normalize_money(initial_price * Decimal("0.05"))
            if bid_step <= Decimal("0"):
                bid_step = Decimal("0.01")

        async with self._lock:
            applications = self._read_applications()
            application_id = self._get_next_id(applications)
            applications.append(
                {
                    "id": application_id,
                    "user_id": user_id,
                    "username": username,
                    "title": title,
                    "description": description,
                    "category": category,
                    "price_amount": self._money_to_str(initial_price),
                    "price": f"{self._money_to_str(initial_price)} {currency}",
                    "initial_price": self._money_to_str(initial_price),
                    "current_price": self._money_to_str(initial_price),
                    "bid_step": self._money_to_str(bid_step),
                    "currency": currency,
                    "condition": condition,
                    "city": city,
                    "delivery_method": delivery_method,
                    "delivery_payer": delivery_payer,
                    "contact": contact,
                    "photo_id": photo_id,
                    "payment_receipt_id": payment_receipt_id,
                    "review_chat_id": None,
                    "review_message_id": None,
                    "review_messages": [],
                    "status": "pending",
                    "highest_bidder_id": None,
                    "highest_bidder_username": None,
                    "bids": [],
                    "duration_days": None,
                    "expires_at": None,
                    "published_message_id": None,
                    "closed_at": None,
                }
            )
            self._write_applications(applications)
            return application_id

    async def set_review_message(
        self,
        application_id: int,
        review_chat_id: int,
        review_message_id: int,
    ) -> Application | None:
        async with self._lock:
            applications = self._read_applications()
            for application in applications:
                if application.get("id") != application_id:
                    continue

                application["review_chat_id"] = review_chat_id
                application["review_message_id"] = review_message_id
                application["review_messages"] = [
                    {
                        "chat_id": int(review_chat_id),
                        "message_id": int(review_message_id),
                    }
                ]
                self._write_applications(applications)
                return dict(application)

            return None

    async def set_review_messages(
        self,
        application_id: int,
        review_messages: list[dict[str, int]],
    ) -> Application | None:
        normalized_messages: list[dict[str, int]] = []
        for item in review_messages:
            chat_id = item.get("chat_id")
            message_id = item.get("message_id")
            if chat_id is None or message_id is None:
                continue

            normalized_messages.append(
                {
                    "chat_id": int(chat_id),
                    "message_id": int(message_id),
                }
            )

        async with self._lock:
            applications = self._read_applications()
            for application in applications:
                if application.get("id") != application_id:
                    continue

                application["review_messages"] = normalized_messages
                if normalized_messages:
                    application["review_chat_id"] = normalized_messages[0]["chat_id"]
                    application["review_message_id"] = normalized_messages[0]["message_id"]
                else:
                    application["review_chat_id"] = None
                    application["review_message_id"] = None

                self._write_applications(applications)
                return dict(application)

            return None

    async def cancel_pending_application(
        self,
        application_id: int,
        user_id: int,
    ) -> tuple[str, Application | None]:
        async with self._lock:
            applications = self._read_applications()
            for application in applications:
                if application.get("id") != application_id:
                    continue

                if int(application.get("user_id", 0)) != user_id:
                    return "not_owner", dict(application)

                if application.get("status") != "pending":
                    return "not_pending", dict(application)

                application["status"] = "cancelled"
                self._write_applications(applications)
                return "ok", dict(application)

            return "not_found", None

    async def get_application(self, application_id: int) -> Application | None:
        async with self._lock:
            applications = self._read_applications()
            for application in applications:
                if application.get("id") == application_id:
                    return dict(application)
            return None

    async def list_applications(self, status: str | None = None) -> list[Application]:
        async with self._lock:
            applications = [dict(application) for application in self._read_applications()]

        if status is None:
            return sorted(applications, key=lambda application: int(application.get("id", 0)))

        return sorted(
            [application for application in applications if application.get("status") == status],
            key=lambda application: int(application.get("id", 0)),
        )

    async def update_status(self, application_id: int, status: str) -> bool:
        if status not in VALID_STATUSES:
            raise ValueError("Unknown application status")

        async with self._lock:
            applications = self._read_applications()
            for application in applications:
                if application.get("id") == application_id:
                    application["status"] = status
                    self._write_applications(applications)
                    return True
            return False

    async def activate_application(
        self,
        application_id: int,
        duration_days: int,
        expires_at: str,
        published_message_id: int,
    ) -> Application | None:
        async with self._lock:
            applications = self._read_applications()
            for application in applications:
                if application.get("id") != application_id:
                    continue

                if application.get("status") != "pending":
                    return dict(application)

                application["status"] = "approved"
                application["duration_days"] = duration_days
                application["expires_at"] = expires_at
                application["published_message_id"] = published_message_id
                self._write_applications(applications)
                return dict(application)

            return None

    async def place_bid(
        self,
        application_id: int,
        user_id: int,
        username: str | None,
        created_at: str,
        bid_step: int | None = None,
    ) -> tuple[str, Application | None, int | None]:
        async with self._lock:
            applications = self._read_applications()
            for application in applications:
                if application.get("id") != application_id:
                    continue

                if application.get("status") != "approved":
                    return "not_active", dict(application), None

                expires_at = self._parse_datetime(application.get("expires_at"))
                if expires_at is not None and datetime.now(UTC) >= expires_at:
                    application["status"] = "expired"
                    self._write_applications(applications)
                    return "expired", dict(application), None

                if int(application.get("user_id", 0)) == user_id:
                    return "own_lot", dict(application), None

                if not self._has_numeric_bid_fields(application):
                    return "no_bids", dict(application), None

                prev_highest_bidder_id: int | None = application.get("highest_bidder_id")

                current_price = self._normalize_money(application["current_price"])
                if bid_step is not None:
                    bid_step = self._normalize_money(bid_step)
                else:
                    bid_step = self._normalize_money(application["bid_step"])
                next_price = self._normalize_money(current_price + bid_step)

                application["current_price"] = self._money_to_str(next_price)
                application["highest_bidder_id"] = user_id
                application["highest_bidder_username"] = username
                application.setdefault("bids", []).append(
                    {
                        "user_id": user_id,
                        "username": username,
                        "amount": self._money_to_str(next_price),
                        "currency": application.get("currency"),
                        "created_at": created_at,
                    }
                )
                self._write_applications(applications)
                return "ok", dict(application), prev_highest_bidder_id

            return "not_found", None, None

    async def close_as_sold(self, application_id: int, closed_at: str) -> tuple[str, Application | None]:
        async with self._lock:
            applications = self._read_applications()
            for application in applications:
                if application.get("id") != application_id:
                    continue

                if application.get("status") != "approved":
                    return "not_active", dict(application)

                application["status"] = "sold"
                application["closed_at"] = closed_at
                self._write_applications(applications)
                return "ok", dict(application)

            return "not_found", None

    async def expire_due_applications(self, now_iso: str) -> list[Application]:
        now = self._parse_datetime(now_iso)
        if now is None:
            return []

        expired_applications: list[Application] = []
        async with self._lock:
            applications = self._read_applications()
            for application in applications:
                if application.get("status") != "approved":
                    continue

                expires_at = self._parse_datetime(application.get("expires_at"))
                if expires_at is None or expires_at > now:
                    continue

                application["status"] = "expired"
                expired_applications.append(dict(application))

            if expired_applications:
                self._write_applications(applications)

        return expired_applications

    def _read_applications(self) -> list[Application]:
        if not self.storage_path.exists():
            return []

        raw_data = self.storage_path.read_text(encoding="utf-8")
        if not raw_data.strip():
            return []

        data = json.loads(raw_data)
        if not isinstance(data, list):
            raise RuntimeError("Applications storage must contain a JSON list")
        return data

    def _write_applications(self, applications: list[Application]) -> None:
        temp_path = self.storage_path.with_suffix(self.storage_path.suffix + ".tmp")
        temp_path.write_text(
            json.dumps(applications, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temp_path.replace(self.storage_path)

    @staticmethod
    def _get_next_id(applications: list[Application]) -> int:
        return max((int(application.get("id", 0)) for application in applications), default=0) + 1

    @staticmethod
    def _normalize_money(value: Decimal | str | float) -> Decimal:
        return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @staticmethod
    def _money_to_str(value: Decimal) -> str:
        value = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if value == value.to_integral_value():
            return str(int(value))
        return format(value, "f")

    @staticmethod
    def _has_numeric_bid_fields(application: Application) -> bool:
        return all(application.get(field) is not None for field in ("current_price", "bid_step", "currency"))

    @staticmethod
    def _parse_datetime(value: str | None) -> datetime | None:
        if not value:
            return None

        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            return None

        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=UTC)
        return parsed
