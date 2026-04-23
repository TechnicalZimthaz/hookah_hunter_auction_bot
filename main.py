import asyncio
import html
import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault, CallbackQuery, FSInputFile, Message

from config import Config, load_config
from database import Application, JsonApplicationStore
from keyboards import (
    CATEGORY_BUTTONS,
    CONDITION_BUTTONS,
    CURRENCY_BUTTONS,
    DELIVERY_METHOD_BUTTONS,
    DELIVERY_PAYER_BUTTONS,
    SUBMIT_BUTTON_TEXT,
    admin_lot_keyboard,
    admin_review_keyboard,
    bid_keyboard,
    cancel_keyboard,
    category_keyboard,
    condition_keyboard,
    currency_inline_keyboard,
    delivery_method_keyboard,
    delivery_payer_keyboard,
    lot_confirmation_keyboard,
    main_menu_keyboard,
    pending_cancel_keyboard,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

logger = logging.getLogger(__name__)
user_router = Router()
admin_router = Router()

MEDIA_DIR = Path("data/media")
WELCOME_IMAGE_PATH = MEDIA_DIR / "photo_2026-04-21_18-27-45.jpg"
CATEGORY_IMAGE_PATH = MEDIA_DIR / "photo_2026-04-21_18-28-01.jpg"
TITLE_IMAGE_PATH = MEDIA_DIR / "photo_2026-04-21_18-28-10.jpg"
DESCRIPTION_IMAGE_PATH = MEDIA_DIR / "photo_2026-04-21_18-28-22.jpg"
PRICE_IMAGE_PATH = MEDIA_DIR / "photo_2026-04-21_18-28-31.jpg"
CONDITION_IMAGE_PATH = MEDIA_DIR / "photo_2026-04-21_18-29-40.jpg"
CITY_IMAGE_PATH = MEDIA_DIR / "photo_2026-04-21_18-28-40.jpg"
DELIVERY_METHOD_IMAGE_PATH = MEDIA_DIR / "photo_2026-04-21_18-29-51.jpg"
DELIVERY_PAYER_IMAGE_PATH = MEDIA_DIR / "photo_2026-04-21_18-30-04.jpg"
CONTACT_IMAGE_PATH = MEDIA_DIR / "photo_2026-04-21_18-30-12.jpg"
PHOTO_IMAGE_PATH = MEDIA_DIR / "photo_2026-04-21_18-30-28.jpg"
PAYMENT_IMAGE_PATH = MEDIA_DIR / "photo_2026-04-21_18-30-29.jpg"
MODERATION_IMAGE_PATH = MEDIA_DIR / "photo_2026-04-21_18-27-21.jpg"
CURRENCY_TEXT = "Выберите валюту, в которой будут ставки по лоту."
# CANCELLED_TEXT = "Действие отменено. Можно создать новый лот."
PENDING_CANCELLED_TEXT = "Заявка отменена и больше не находится на модерации."


WELCOME_TEXT = (
    "Добро пожаловать в кальянный аукцион 💨 Здесь продают и покупают: табаки, чаши, кальяны и аксессуары. "
    "Размести свой лот или найди выгодную сделку уже сейчас 👇"
)
CANCELLED_TEXT = WELCOME_TEXT
CATEGORY_TEXT = "Что у вас на продаже? Выберите категорию, чтобы всем было понятно 👇"
TITLE_TEXT = "Добавьте понятное и точное название — это первое, что увидят покупатели в вашем лоте 🔥"
DESCRIPTION_TEXT = "Опишите товар и подчеркните его уникальность или коллекционную ценность — такие лоты получают больше внимания 💨"
PRICE_TEXT = "Выберите стартовую цену в рублях (₽) с которой начнётся аукцион. Низкая ставка может привлечь больше участников и повысить интерес к лоту 🔥"
CONDITION_TEXT = "Состояние влияет на интерес и ставки 💨 Укажите, новый товар или был в использовании"
CITY_TEXT = (
    "Укажите город, из которого будет отправлен товар.\n"
    "Это поможет покупателям понять сроки и стоимость доставки (в случае оплаты доставки)."
)
DELIVERY_METHOD_TEXT = "Укажите способ доставки, чтобы покупатели понимали условия получения товара."
DELIVERY_PAYER_TEXT = "Доставка за счёт продавца привлекает больше покупателей 💨 Но учитывайте, что это влияет на прибыль."
CONTACT_TEXT = "Как с тобой связаться? Оставь контакт на случай необходимости 👇"
PHOTO_TEXT = "Реальные фото повышают доверие и шанс продажи 🔥 Прикрепите реальную фотографию вашего товара."
MODERATION_TEXT = (
    " отправлен на модерацию. Каждый лот проходит обязательную модерацию перед публикацией.\n"
    "Мы оставляем за собой право не допустить лот к участию в аукционе.\n"
    "Если по лоту будут вопросы мы с вами свяжемся, в случае отмены публикации денежные средства будут возвращены.\n"
    "Модерация занимает неопределенное количество дней. Лоты публикуются в порядке очереди."
)
PAYMENT_TEXT = (
    "Оплатите публикацию и прикрепите чек 💨\n"
    "После этого ваш лот отправится на модерацию.\n\n"
    "Стоимость размещения лота — 200 рублей.\n"
    "Реквизиты для оплаты:\n"
    "По номеру телефона +79016821453\n"
    "Банк: Юмани"
)


DEFAULT_BID_STEP = Decimal("50.00")


class LotCreation(StatesGroup):
    waiting_for_category = State()
    waiting_for_title = State()
    waiting_for_description = State()
    waiting_for_price = State()
    waiting_for_currency = State()
    waiting_for_condition = State()
    waiting_for_city = State()
    waiting_for_delivery_method = State()
    waiting_for_delivery_payer = State()
    waiting_for_contact = State()
    waiting_for_photo = State()
    confirm_lot = State()
    waiting_for_payment_receipt = State()


class AdminApproval(StatesGroup):
    waiting_for_duration = State()


def _escape(value: Any) -> str:
    return html.escape(str(value or ""), quote=False)


def _now_utc() -> datetime:
    return datetime.now(UTC)


def _now_iso() -> str:
    return _now_utc().isoformat()


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None

    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def _format_datetime(value: str | None) -> str:
    parsed = _parse_iso_datetime(value)
    if parsed is None:
        return "не указан"
    return parsed.astimezone().strftime("%d.%m.%Y %H:%M")


def _parse_price_amount(value: str) -> Decimal | None:
    normalized = value.strip().replace(" ", "").replace(",", ".")
    try:
        amount = Decimal(normalized).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None

    if amount < Decimal("0"):
        return None
    return amount


def _format_amount(value: Any) -> str:
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return str(value or "")

    if amount == amount.to_integral_value():
        return str(int(amount))
    return format(amount, "f")


def _format_money(amount: Any, currency: str | None) -> str:
    if amount is None:
        return ""
    suffix = f" {currency}" if currency else ""
    return f"{_format_amount(amount)}{suffix}"


def _current_price_text(application: Application) -> str:
    currency = application.get("currency")
    current_price = application.get("current_price")
    if current_price is not None:
        return _format_money(current_price, currency)
    return str(application.get("price") or "не указана")


def _initial_price_text(application: Application) -> str:
    currency = application.get("currency")
    initial_price = application.get("initial_price")
    if initial_price is not None:
        return _format_money(initial_price, currency)
    return str(application.get("price") or "не указана")


def _next_bid_texts(application: Application) -> dict[int, str] | None:
    if application.get("current_price") is None:
        return None

    try:
        current_price = Decimal(str(application["current_price"]))
    except (InvalidOperation, ValueError):
        return None

    result = {}
    for step in [50, 100, 500, 1000]:
        next_price = current_price + Decimal(str(step))
        result[step] = _format_money(next_price, application.get("currency"))
    return result


def _bid_step_text(application: Application) -> str:
    if application.get("bid_step") is None:
        return "не указан"
    return _format_money(application.get("bid_step"), application.get("currency"))


def _status_label(status: str) -> str:
    labels = {
        "pending": "на модерации",
        "approved": "активен",
        "rejected": "отклонен",
        "cancelled": "отменена пользователем",
        "sold": "продан",
        "expired": "срок истек",
    }
    return labels.get(status, status)


def _seller_text(application: Application, include_user_id: bool = False) -> str:
    username = application.get("username")
    seller = f"@{_escape(username)}" if username else "не указан"
    if include_user_id:
        seller = f"{seller} | User ID: {_escape(application.get('user_id'))}"
    return seller


def _highest_bidder_text(application: Application) -> str:
    username = application.get("highest_bidder_username")
    user_id = application.get("highest_bidder_id")
    if username:
        return f"@{_escape(username)}"
    if user_id:
        return f"User ID: {_escape(user_id)}"
    return "ставок пока нет"


def _is_application_expired(application: Application) -> bool:
    if application.get("status") != "approved":
        return False

    expires_at = _parse_iso_datetime(application.get("expires_at"))
    return expires_at is not None and _now_utc() >= expires_at


def format_admin_application(application: Application) -> str:
    bid_count = len(application.get("bids") or [])

    return (
        f"<b>Заявка #{_escape(application.get('id'))}</b>\n\n"
        f"<b>Статус:</b> {_escape(_status_label(str(application.get('status', 'pending'))))}\n"
        f"<b>Продавец:</b> {_seller_text(application, include_user_id=True)}\n\n"
        f"{_format_lot_summary(application)}\n\n"
        f"<b>Текущая цена:</b> {_escape(_current_price_text(application))}\n"
        f"<b>Шаг ставки:</b> {_escape(_bid_step_text(application))}\n"
        f"<b>Ставок:</b> {bid_count}\n"
        f"<b>Лидер:</b> {_highest_bidder_text(application)}\n"
        f"<b>Срок:</b> {_escape(str(application.get('duration_days') or 'не назначен'))} суток\n"
        f"<b>Окончание:</b> {_escape(_format_datetime(application.get('expires_at')))}"
    )


def format_channel_application(application: Application) -> str:
    status = str(application.get("status", "pending"))
    seller_line = f"\n<b>Продавец:</b> {_seller_text(application)}" if application.get("username") else ""
    bids = _next_bid_texts(application)
    next_bid_line = ""
    if bids and status == "approved":
        # Показываем минимальную ставку (50) как "следующая ставка"
        next_bid_line = f"\n<b>Следующая ставка:</b> {_escape(bids[50])}"

    if status == "sold":
        status_line = "\n\n<b>Статус:</b> продан"
    elif status == "expired":
        status_line = "\n\n<b>Статус:</b> торги завершены"
    else:
        status_line = f"\n\n<b>Торги до:</b> {_escape(_format_datetime(application.get('expires_at')))}"

    return (
        f"<b>Лот #{_escape(application.get('id'))}: {_escape(application.get('title'))}</b>\n\n"
        f"{_format_lot_summary(application)}\n\n"
        f"<b>Текущая цена:</b> {_escape(_current_price_text(application))}\n"
        f"<b>Шаг ставки:</b> {_escape(_bid_step_text(application))}"
        f"{next_bid_line}"
        f"{seller_line}"
        f"{status_line}"
    )


def _channel_bid_markup(application: Application) -> Any:
    if application.get("status") != "approved" or _is_application_expired(application):
        return None

    bids = _next_bid_texts(application)
    if not bids:
        return None

    return bid_keyboard(
        int(application["id"]),
        bids[50], bids[100], bids[500], bids[1000]
    )


def _normalize_text(message: Message) -> str:
    return (message.text or "").strip()


def _format_lot_summary(data: dict[str, Any]) -> str:
    price = data.get("price_amount") or data.get("initial_price") or data.get("price")
    currency = data.get("currency")
    price_text = f"{price} {currency}" if price and currency else price
    return "\n".join(
        [
            f"Тип лота: {_escape(data.get('category'))}",
            f"Название: {_escape(data.get('title'))}",
            f"Описание: {_escape(data.get('description'))}",
            f"Стартовая цена: {_escape(price_text)}",
            f"Состояние: {_escape(data.get('condition'))}",
            f"Город: {_escape(data.get('city'))}",
            f"Вариант доставки: {_escape(data.get('delivery_method'))}",
            f"Кто оплачивает доставку: {_escape(data.get('delivery_payer'))}",
            f"Контакт: {_escape(data.get('contact'))}",
        ]
    )


async def _answer_photo_or_text(
    message: Message,
    photo_id: str,
    text: str,
    reply_markup: Any = None,
) -> None:
    try:
        await message.answer_photo(photo=photo_id, caption=text, reply_markup=reply_markup)
    except TelegramAPIError as exc:
        logger.warning("Could not send prompt image, falling back to text: %s", exc)
        await message.answer(text, reply_markup=reply_markup)


def _photo_input(photo_path: Path) -> FSInputFile | str:
    if photo_path.exists():
        return FSInputFile(photo_path)
    logger.warning("Prompt image is missing: %s", photo_path)
    return ""


async def _safe_delete_message(message: Message | None) -> None:
    if message is None:
        return

    try:
        await message.delete()
    except TelegramAPIError as exc:
        logger.debug("Could not delete message %s: %s", message.message_id, exc)


async def _delete_last_prompt(message: Message, state: FSMContext) -> None:
    state_data = await state.get_data()
    prompt_message_id = state_data.get("prompt_message_id")
    if not prompt_message_id:
        return

    try:
        await message.bot.delete_message(message.chat.id, int(prompt_message_id))
    except TelegramAPIError as exc:
        logger.debug("Could not delete prompt message %s: %s", prompt_message_id, exc)


async def _send_flow_photo_or_text(
    message: Message,
    state: FSMContext,
    photo_path: Path,
    text: str,
    reply_markup: Any = None,
    *,
    delete_trigger: bool = True,
) -> None:
    await _delete_last_prompt(message, state)
    if delete_trigger:
        await _safe_delete_message(message)

    sent_message: Message
    photo = _photo_input(photo_path)
    if photo:
        try:
            sent_message = await message.answer_photo(photo=photo, caption=text, reply_markup=reply_markup)
        except TelegramAPIError as exc:
            logger.warning("Could not send prompt image, falling back to text: %s", exc)
            sent_message = await message.answer(text, reply_markup=reply_markup)
    else:
        sent_message = await message.answer(text, reply_markup=reply_markup)

    await state.update_data(prompt_message_id=sent_message.message_id)


async def _send_flow_photo_with_caption_or_split(
    message: Message,
    state: FSMContext,
    photo_id: str,
    caption: str,
    reply_markup: Any = None,
    *,
    delete_trigger: bool = True,
) -> None:
    await _delete_last_prompt(message, state)
    if delete_trigger:
        await _safe_delete_message(message)

    try:
        sent_message = await message.answer_photo(photo=photo_id, caption=caption, reply_markup=reply_markup)
    except TelegramAPIError as exc:
        logger.warning("Could not send photo with caption, splitting message: %s", exc)
        await message.answer_photo(photo=photo_id)
        sent_message = await message.answer(caption, reply_markup=reply_markup)

    await state.update_data(prompt_message_id=sent_message.message_id)


async def _answer_photo_with_caption_or_split(
    message: Message,
    photo_id: str,
    caption: str,
    reply_markup: Any = None,
) -> None:
    try:
        await message.answer_photo(photo=photo_id, caption=caption, reply_markup=reply_markup)
    except TelegramAPIError as exc:
        logger.warning("Could not send photo with caption, splitting message: %s", exc)
        await message.answer_photo(photo=photo_id)
        await message.answer(caption, reply_markup=reply_markup)


async def _send_category_step(message: Message, state: FSMContext) -> None:
    await state.set_state(LotCreation.waiting_for_category)
    await _send_flow_photo_or_text(
        message,
        state,
        CATEGORY_IMAGE_PATH,
        CATEGORY_TEXT,
        reply_markup=category_keyboard(),
    )


async def _send_cancelled_flow_menu(message: Message, state: FSMContext) -> None:
    await _send_flow_photo_or_text(
        message,
        state,
        WELCOME_IMAGE_PATH,
        CANCELLED_TEXT,
        reply_markup=main_menu_keyboard(),
    )
    await state.clear()


async def _edit_user_message_after_pending_cancel(message: Message, text: str) -> None:
    try:
        await message.edit_caption(caption=text, reply_markup=main_menu_keyboard())
        return
    except TelegramBadRequest:
        pass

    try:
        await message.edit_text(text, reply_markup=main_menu_keyboard())
    except TelegramBadRequest as exc:
        logger.warning("Could not edit user pending cancel message: %s", exc)


def _admin_destination_chat_ids(config: Config) -> tuple[int, ...]:
    ordered_ids = [config.admin_chat_id, *config.admin_ids]
    unique_ids: list[int] = []
    seen: set[int] = set()
    for chat_id in ordered_ids:
        if chat_id in seen:
            continue

        seen.add(chat_id)
        unique_ids.append(chat_id)

    return tuple(unique_ids)


def _review_targets_from_application(application: Application) -> list[dict[str, int]]:
    result: list[dict[str, int]] = []
    raw_targets = application.get("review_messages")
    if isinstance(raw_targets, list):
        for item in raw_targets:
            if not isinstance(item, dict):
                continue
            chat_id = item.get("chat_id")
            message_id = item.get("message_id")
            if chat_id is None or message_id is None:
                continue
            try:
                result.append({"chat_id": int(chat_id), "message_id": int(message_id)})
            except (TypeError, ValueError):
                continue

    if result:
        return result

    chat_id = application.get("review_chat_id")
    message_id = application.get("review_message_id")
    if chat_id is not None and message_id is not None:
        try:
            result.append({"chat_id": int(chat_id), "message_id": int(message_id)})
        except (TypeError, ValueError):
            pass

    return result


async def _store_review_messages(
    store: JsonApplicationStore,
    application_id: int,
    review_messages: list[dict[str, int]],
) -> Application | None:
    if not review_messages:
        return await store.get_application(application_id)

    return await store.set_review_messages(application_id, review_messages)


async def _set_bot_commands(bot: Bot, config: Config) -> None:
    user_commands = [
        BotCommand(command="start", description="\u041e\u0442\u043a\u0440\u044b\u0442\u044c \u043c\u0435\u043d\u044e"),
        BotCommand(command="newlot", description=SUBMIT_BUTTON_TEXT),
        BotCommand(command="cancel", description="\u041e\u0442\u043c\u0435\u043d\u0438\u0442\u044c \u0442\u0435\u043a\u0443\u0449\u0435\u0435 \u0434\u0435\u0439\u0441\u0442\u0432\u0438\u0435"),
    ]
    admin_commands = [
        *user_commands,
        BotCommand(command="admin", description="\u0410\u0434\u043c\u0438\u043d-\u043a\u043e\u043c\u0430\u043d\u0434\u044b"),
        BotCommand(command="lots", description="\u0410\u043a\u0442\u0438\u0432\u043d\u044b\u0435 \u043b\u043e\u0442\u044b"),
        BotCommand(command="lots_all", description="\u0412\u0441\u0435 \u0437\u0430\u044f\u0432\u043a\u0438 \u0438 \u043b\u043e\u0442\u044b"),
    ]

    await bot.set_my_commands(user_commands, scope=BotCommandScopeDefault())
    for chat_id in _admin_destination_chat_ids(config):
        try:
            await bot.set_my_commands(admin_commands, scope=BotCommandScopeChat(chat_id=chat_id))
        except TelegramAPIError as exc:
            logger.warning("Could not set admin commands for chat %s: %s", chat_id, exc)


async def _start_new_application(message: Message, state: FSMContext) -> None:
    await _delete_last_prompt(message, state)
    await state.clear()
    await _send_category_step(message, state)


def _parse_application_id(callback_data: str | None, action: str) -> int | None:
    prefix = f"auction:{action}:"
    if not callback_data or not callback_data.startswith(prefix):
        return None

    try:
        return int(callback_data.removeprefix(prefix))
    except ValueError:
        return None


def _parse_pending_cancel_id(callback_data: str | None) -> int | None:
    prefix = "lot_cancel_pending:"
    if not callback_data or not callback_data.startswith(prefix):
        return None

    try:
        return int(callback_data.removeprefix(prefix))
    except ValueError:
        return None


def _is_admin(user_id: int, config: Config) -> bool:
    return user_id in config.admin_ids


async def _safe_notify_user(bot: Bot, user_id: int, text: str) -> None:
    try:
        await bot.send_message(chat_id=user_id, text=text)
    except TelegramAPIError as exc:
        logger.warning("Could not notify user %s: %s", user_id, exc)


async def _edit_review_message_target(
    bot: Bot,
    chat_id: int,
    message_id: int,
    application: Application,
    remove_keyboard: bool = True,
) -> None:
    try:
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=format_admin_application(application),
            reply_markup=None if remove_keyboard else admin_review_keyboard(int(application["id"])),
        )
    except TelegramBadRequest as exc:
        try:
            await bot.edit_message_caption(
                chat_id=chat_id,
                message_id=message_id,
                caption=format_admin_application(application),
                reply_markup=None if remove_keyboard else admin_review_keyboard(int(application["id"])),
            )
        except TelegramBadRequest as caption_exc:
            logger.warning(
                "Could not edit admin review message #%s in chat %s: %s; %s",
                message_id,
                chat_id,
                exc,
                caption_exc,
            )


async def _edit_all_review_messages(bot: Bot, application: Application, remove_keyboard: bool = True) -> None:
    for target in _review_targets_from_application(application):
        await _edit_review_message_target(
            bot=bot,
            chat_id=target["chat_id"],
            message_id=target["message_id"],
            application=application,
            remove_keyboard=remove_keyboard,
        )


async def _edit_admin_callback_message(callback: CallbackQuery, application: Application, remove_keyboard: bool = True) -> None:
    if not callback.message:
        return

    try:
        await callback.message.edit_text(
            format_admin_application(application),
            reply_markup=None if remove_keyboard else callback.message.reply_markup,
        )
    except TelegramBadRequest:
        try:
            await callback.message.edit_caption(
                caption=format_admin_application(application),
                reply_markup=None if remove_keyboard else callback.message.reply_markup,
            )
        except TelegramBadRequest as exc:
            logger.warning("Could not edit admin message: %s", exc)


async def _refresh_channel_post(bot: Bot, config: Config, application: Application) -> None:
    message_id = application.get("published_message_id")
    if not message_id:
        return

    try:
        await bot.edit_message_caption(
            chat_id=config.channel_id,
            message_id=int(message_id),
            caption=format_channel_application(application),
            reply_markup=_channel_bid_markup(application),
        )
    except TelegramBadRequest as exc:
        logger.warning("Could not edit channel post for application %s: %s", application.get("id"), exc)


async def _expire_due_lots(bot: Bot, config: Config, store: JsonApplicationStore) -> None:
    expired_applications = await store.expire_due_applications(_now_iso())
    for application in expired_applications:
        await _refresh_channel_post(bot, config, application)
        
        # Уведомляем продавца
        seller_id = application.get("user_id")
        if seller_id:
            winner = _highest_bidder_text(application)
            await _safe_notify_user(
                bot,
                int(seller_id),
                f"⏰ Торги по вашему лоту #{application.get('id')} завершены!\n\n"
                f"Финальная цена: {_current_price_text(application)}\n"
                f"Победитель: {winner}\n\n"
                f"Свяжитесь с победителем для завершения сделки."
            )
        
        # Уведомляем победителя
        winner_id = application.get("highest_bidder_id")
        if winner_id:
            await _safe_notify_user(
                bot,
                int(winner_id),
                f"🎉 Поздравляем! Вы победили в торгах по лоту #{application.get('id')}!\n\n"
                f"Финальная цена: {_current_price_text(application)}\n"
                f"Продавец: {_seller_text(application)}\n\n"
                f"Свяжитесь с продавцом для завершения сделки."
            )


async def _expiration_worker(bot: Bot, config: Config, store: JsonApplicationStore) -> None:
    while True:
        try:
            await _expire_due_lots(bot, config, store)
        except Exception:
            logger.exception("Could not expire due lots")

        await asyncio.sleep(300)


async def _send_application_to_admins(
    bot: Bot,
    admin_chat_ids: tuple[int, ...],
    application: Application,
    photo_id: str,
    receipt_photo_id: str | None,
    application_id: int,
) -> list[dict[str, int]]:
    review_messages: list[dict[str, int]] = []
    
    # Скачиваем чек один раз для всех админов
    receipt_file_path: str | None = None
    if receipt_photo_id:
        try:
            file = await bot.get_file(receipt_photo_id)
            receipt_file_path = f"tmp/receipt_{application_id}.jpg"
            await bot.download_file(file.file_path, receipt_file_path)
        except TelegramAPIError as exc:
            logger.warning("Could not download receipt for application %s: %s", application_id, exc)
            receipt_file_path = None
    
    for admin_chat_id in admin_chat_ids:
        try:
            review_message = await bot.send_photo(
                chat_id=admin_chat_id,
                photo=photo_id,
                caption=format_admin_application(application),
                reply_markup=admin_review_keyboard(application_id),
            )
            if receipt_file_path:
                # Отправляем чек как документ (файл) из локального пути
                await bot.send_document(
                    chat_id=admin_chat_id,
                    document=FSInputFile(receipt_file_path),
                    caption=f"Чек оплаты по заявке #{application_id}",
                )
            review_messages.append(
                {
                    "chat_id": admin_chat_id,
                    "message_id": review_message.message_id,
                }
            )
            continue
        except TelegramAPIError as exc:
            logger.warning(
                "Could not send application %s as a photo card to chat %s: %s",
                application_id,
                admin_chat_id,
                exc,
            )

        try:
            await bot.send_photo(chat_id=admin_chat_id, photo=photo_id)
            review_message = await bot.send_message(
                chat_id=admin_chat_id,
                text=format_admin_application(application),
                reply_markup=admin_review_keyboard(application_id),
            )
            if receipt_file_path:
                # Отправляем чек как документ (файл) из локального пути
                await bot.send_document(
                    chat_id=admin_chat_id,
                    document=FSInputFile(receipt_file_path),
                    caption=f"Чек оплаты по заявке #{application_id}",
                    reply_to_message_id=review_message.message_id,
                )
            review_messages.append(
                {
                    "chat_id": admin_chat_id,
                    "message_id": review_message.message_id,
                }
            )
        except TelegramAPIError as fallback_exc:
            logger.error(
                "Could not send application %s to admin chat %s: %s",
                application_id,
                admin_chat_id,
                fallback_exc,
            )
    # Удаляем временный файл
    if receipt_file_path:
        try:
            import os
            os.remove(receipt_file_path)
        except OSError as exc:
            logger.warning("Could not remove temp receipt file: %s", exc)

    return review_messages


@user_router.message(CommandStart())
async def command_start(message: Message, state: FSMContext, config: Config) -> None:
    await state.clear()

    await _send_flow_photo_or_text(
        message,
        state,
        WELCOME_IMAGE_PATH,
        WELCOME_TEXT,
        reply_markup=main_menu_keyboard(),
    )


@user_router.message(Command("cancel"))
async def command_cancel(message: Message, state: FSMContext) -> None:
    current_state = await state.get_state()
    if current_state is None:
        await message.answer("Сейчас нет активного действия.", reply_markup=main_menu_keyboard())
        return

    if current_state.startswith(f"{LotCreation.__name__}:"):
        await _send_cancelled_flow_menu(message, state)
        return

    await state.clear()
    await message.answer("Действие отменено.", reply_markup=main_menu_keyboard())


@admin_router.message(Command("admin"))
async def admin_help(message: Message, config: Config) -> None:
    if not message.from_user or not _is_admin(message.from_user.id, config):
        await message.answer("\u041d\u0435\u0434\u043e\u0441\u0442\u0430\u0442\u043e\u0447\u043d\u043e \u043f\u0440\u0430\u0432.")
        return

    await message.answer(
        "\u0410\u0434\u043c\u0438\u043d-\u043a\u043e\u043c\u0430\u043d\u0434\u044b:\n"
        "/lots - \u0430\u043a\u0442\u0438\u0432\u043d\u044b\u0435 \u043b\u043e\u0442\u044b \u0441 \u043a\u043d\u043e\u043f\u043a\u043e\u0439 \u0437\u0430\u043a\u0440\u044b\u0442\u0438\u044f \u043f\u0440\u043e\u0434\u0430\u0436\u0438\n"
        "/lots_all - \u0432\u0441\u0435 \u0437\u0430\u044f\u0432\u043a\u0438 \u0438 \u043b\u043e\u0442\u044b\n"
        "/cancel - \u043e\u0442\u043c\u0435\u043d\u0438\u0442\u044c \u0442\u0435\u043a\u0443\u0449\u0435\u0435 \u0434\u0435\u0439\u0441\u0442\u0432\u0438\u0435"
    )


@admin_router.message(Command("lots"))
async def list_active_lots(message: Message, store: JsonApplicationStore, config: Config) -> None:
    if not message.from_user or not _is_admin(message.from_user.id, config):
        await message.answer("Недостаточно прав.")
        return

    applications = await store.list_applications("approved")
    if not applications:
        await message.answer("Активных лотов нет.")
        return

    await message.answer(f"Активные лоты: {len(applications)}")
    for application in applications[:20]:
        try:
            await message.answer_photo(
                photo=str(application["photo_id"]),
                caption=format_admin_application(application),
                reply_markup=admin_lot_keyboard(int(application["id"])),
            )
        except TelegramAPIError:
            await message.answer(
                format_admin_application(application),
                reply_markup=admin_lot_keyboard(int(application["id"])),
            )

    if len(applications) > 20:
        await message.answer("Показаны первые 20 активных лотов.")


@admin_router.message(Command("lots_all"))
async def list_all_lots(message: Message, store: JsonApplicationStore, config: Config) -> None:
    if not message.from_user or not _is_admin(message.from_user.id, config):
        await message.answer("Недостаточно прав.")
        return

    applications = await store.list_applications()
    if not applications:
        await message.answer("Заявок пока нет.")
        return

    lines = ["Все заявки и лоты:"]
    for application in applications[-30:]:
        lines.append(
            "#"
            f"{application.get('id')} | "
            f"{_status_label(str(application.get('status', 'pending')))} | "
            f"{application.get('title')} | "
            f"{_current_price_text(application)}"
        )

    await message.answer("\n".join(_escape(line) for line in lines))


@user_router.message(F.text == SUBMIT_BUTTON_TEXT)
async def start_application(message: Message, state: FSMContext) -> None:
    await _start_new_application(message, state)


@user_router.message(Command("new_lot"))
@user_router.message(Command("newlot"))
async def start_application_command(message: Message, state: FSMContext) -> None:
    await _start_new_application(message, state)


@user_router.callback_query(F.data == "lot:start")
async def start_application_inline(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer()
    if isinstance(callback.message, Message):
        await _send_category_step(callback.message, state)


@user_router.callback_query(F.data == "lot:cancel")
async def cancel_application_inline(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await _send_cancelled_flow_menu(callback.message, state)
        return

    await state.clear()


@user_router.callback_query(LotCreation.waiting_for_category, F.data.startswith("lot_category:"))
async def process_category(callback: CallbackQuery, state: FSMContext) -> None:
    category = (callback.data or "").removeprefix("lot_category:")
    if category not in CATEGORY_BUTTONS:
        await callback.answer("Выберите категорию кнопкой.", show_alert=True)
        return

    await state.update_data(category=category)
    await state.set_state(LotCreation.waiting_for_title)
    await callback.answer()
    if isinstance(callback.message, Message):
        await _send_flow_photo_or_text(callback.message, state, TITLE_IMAGE_PATH, TITLE_TEXT, reply_markup=cancel_keyboard())


@user_router.message(LotCreation.waiting_for_category)
async def process_invalid_category(message: Message, state: FSMContext) -> None:
    await _send_flow_photo_or_text(
        message,
        state,
        CATEGORY_IMAGE_PATH,
        CATEGORY_TEXT,
        reply_markup=category_keyboard(),
    )


@user_router.message(LotCreation.waiting_for_title, F.text)
async def process_title(message: Message, state: FSMContext) -> None:
    title = _normalize_text(message)
    if not title:
        await _send_flow_photo_or_text(message, state, TITLE_IMAGE_PATH, TITLE_TEXT, reply_markup=cancel_keyboard())
        return

    await state.update_data(title=title)
    await state.set_state(LotCreation.waiting_for_description)
    await _send_flow_photo_or_text(message, state, DESCRIPTION_IMAGE_PATH, DESCRIPTION_TEXT, reply_markup=cancel_keyboard())


@user_router.message(LotCreation.waiting_for_title)
async def process_invalid_title(message: Message, state: FSMContext) -> None:
    await _send_flow_photo_or_text(message, state, TITLE_IMAGE_PATH, TITLE_TEXT, reply_markup=cancel_keyboard())


@user_router.message(LotCreation.waiting_for_description, F.text)
async def process_description(message: Message, state: FSMContext) -> None:
    description = _normalize_text(message)
    if not description:
        await _send_flow_photo_or_text(message, state, DESCRIPTION_IMAGE_PATH, DESCRIPTION_TEXT, reply_markup=cancel_keyboard())
        return

    await state.update_data(description=description)
    await state.set_state(LotCreation.waiting_for_price)
    await _send_flow_photo_or_text(message, state, PRICE_IMAGE_PATH, PRICE_TEXT, reply_markup=cancel_keyboard())


@user_router.message(LotCreation.waiting_for_description)
async def process_invalid_description(message: Message, state: FSMContext) -> None:
    await _send_flow_photo_or_text(message, state, DESCRIPTION_IMAGE_PATH, DESCRIPTION_TEXT, reply_markup=cancel_keyboard())


@user_router.message(LotCreation.waiting_for_price, F.text)
async def process_price(message: Message, state: FSMContext) -> None:
    amount = _parse_price_amount(_normalize_text(message))
    if amount is None:
        await _send_flow_photo_or_text(message, state, PRICE_IMAGE_PATH, PRICE_TEXT, reply_markup=cancel_keyboard())
        return

    await state.update_data(
        price_amount=_format_amount(amount),
        currency="RUB",
        bid_step=str(DEFAULT_BID_STEP),
    )
    await state.set_state(LotCreation.waiting_for_condition)
    await _send_flow_photo_or_text(
        message,
        state,
        CONDITION_IMAGE_PATH,
        CONDITION_TEXT,
        reply_markup=condition_keyboard(),
    )


@user_router.message(LotCreation.waiting_for_price)
async def process_invalid_price(message: Message, state: FSMContext) -> None:
    await _send_flow_photo_or_text(message, state, PRICE_IMAGE_PATH, PRICE_TEXT, reply_markup=cancel_keyboard())


@user_router.callback_query(LotCreation.waiting_for_currency, F.data.startswith("lot_currency:"))
async def process_currency(callback: CallbackQuery, state: FSMContext) -> None:
    currency = (callback.data or "").removeprefix("lot_currency:")
    if currency not in CURRENCY_BUTTONS:
        await callback.answer("Выберите валюту кнопкой.", show_alert=True)
        return

    await state.update_data(currency=currency)
    await state.set_state(LotCreation.waiting_for_condition)
    await callback.answer()
    if isinstance(callback.message, Message):
        await _send_flow_photo_or_text(
            callback.message,
            state,
            CONDITION_IMAGE_PATH,
            CONDITION_TEXT,
            reply_markup=condition_keyboard(),
        )


@user_router.message(LotCreation.waiting_for_currency)
async def process_invalid_currency(message: Message, state: FSMContext) -> None:
    await _send_flow_photo_or_text(
        message,
        state,
        PRICE_IMAGE_PATH,
        CURRENCY_TEXT,
        reply_markup=currency_inline_keyboard(),
    )


@user_router.callback_query(LotCreation.waiting_for_condition, F.data.startswith("lot_condition:"))
async def process_condition(callback: CallbackQuery, state: FSMContext) -> None:
    condition = (callback.data or "").removeprefix("lot_condition:")
    if condition not in CONDITION_BUTTONS:
        await callback.answer("Выберите состояние кнопкой.", show_alert=True)
        return

    await state.update_data(condition=condition)
    await state.set_state(LotCreation.waiting_for_city)
    await callback.answer()
    if isinstance(callback.message, Message):
        await _send_flow_photo_or_text(callback.message, state, CITY_IMAGE_PATH, CITY_TEXT, reply_markup=cancel_keyboard())


@user_router.message(LotCreation.waiting_for_condition)
async def process_invalid_condition(message: Message, state: FSMContext) -> None:
    await _send_flow_photo_or_text(
        message,
        state,
        CONDITION_IMAGE_PATH,
        CONDITION_TEXT,
        reply_markup=condition_keyboard(),
    )


@user_router.message(LotCreation.waiting_for_city, F.text)
async def process_city(message: Message, state: FSMContext) -> None:
    city = _normalize_text(message)
    if not city:
        await _send_flow_photo_or_text(message, state, CITY_IMAGE_PATH, CITY_TEXT, reply_markup=cancel_keyboard())
        return

    await state.update_data(city=city)
    await state.set_state(LotCreation.waiting_for_delivery_method)
    await _send_flow_photo_or_text(
        message,
        state,
        DELIVERY_METHOD_IMAGE_PATH,
        DELIVERY_METHOD_TEXT,
        reply_markup=delivery_method_keyboard(),
    )


@user_router.message(LotCreation.waiting_for_city)
async def process_invalid_city(message: Message, state: FSMContext) -> None:
    await _send_flow_photo_or_text(message, state, CITY_IMAGE_PATH, CITY_TEXT, reply_markup=cancel_keyboard())


@user_router.callback_query(LotCreation.waiting_for_delivery_method, F.data.startswith("lot_delivery_method:"))
async def process_delivery_method(callback: CallbackQuery, state: FSMContext) -> None:
    delivery_method = (callback.data or "").removeprefix("lot_delivery_method:")
    if delivery_method not in DELIVERY_METHOD_BUTTONS:
        await callback.answer("Выберите способ доставки кнопкой.", show_alert=True)
        return

    await state.update_data(delivery_method=delivery_method)
    await state.set_state(LotCreation.waiting_for_delivery_payer)
    await callback.answer()
    if isinstance(callback.message, Message):
        await _send_flow_photo_or_text(
            callback.message,
            state,
            DELIVERY_PAYER_IMAGE_PATH,
            DELIVERY_PAYER_TEXT,
            reply_markup=delivery_payer_keyboard(),
        )


@user_router.message(LotCreation.waiting_for_delivery_method)
async def process_invalid_delivery_method(message: Message, state: FSMContext) -> None:
    await _send_flow_photo_or_text(
        message,
        state,
        DELIVERY_METHOD_IMAGE_PATH,
        DELIVERY_METHOD_TEXT,
        reply_markup=delivery_method_keyboard(),
    )


@user_router.callback_query(LotCreation.waiting_for_delivery_payer, F.data.startswith("lot_delivery_payer:"))
async def process_delivery_payer(callback: CallbackQuery, state: FSMContext) -> None:
    delivery_payer = (callback.data or "").removeprefix("lot_delivery_payer:")
    if delivery_payer not in DELIVERY_PAYER_BUTTONS:
        await callback.answer("Выберите, кто оплачивает доставку, кнопкой.", show_alert=True)
        return

    await state.update_data(delivery_payer=delivery_payer)
    await state.set_state(LotCreation.waiting_for_contact)
    await callback.answer()
    if isinstance(callback.message, Message):
        await _send_flow_photo_or_text(callback.message, state, CONTACT_IMAGE_PATH, CONTACT_TEXT, reply_markup=cancel_keyboard())


@user_router.message(LotCreation.waiting_for_delivery_payer)
async def process_invalid_delivery_payer(message: Message, state: FSMContext) -> None:
    await _send_flow_photo_or_text(
        message,
        state,
        DELIVERY_PAYER_IMAGE_PATH,
        DELIVERY_PAYER_TEXT,
        reply_markup=delivery_payer_keyboard(),
    )


@user_router.message(LotCreation.waiting_for_contact, F.text)
async def process_contact(message: Message, state: FSMContext) -> None:
    contact = _normalize_text(message)
    if not contact:
        await _send_flow_photo_or_text(message, state, CONTACT_IMAGE_PATH, CONTACT_TEXT, reply_markup=cancel_keyboard())
        return

    await state.update_data(contact=contact)
    await state.set_state(LotCreation.waiting_for_photo)
    await _send_flow_photo_or_text(message, state, PHOTO_IMAGE_PATH, PHOTO_TEXT, reply_markup=cancel_keyboard())


@user_router.message(LotCreation.waiting_for_contact)
async def process_invalid_contact(message: Message, state: FSMContext) -> None:
    await _send_flow_photo_or_text(message, state, CONTACT_IMAGE_PATH, CONTACT_TEXT, reply_markup=cancel_keyboard())


@user_router.message(LotCreation.waiting_for_photo, F.photo)
async def process_photo(message: Message, state: FSMContext) -> None:
    await state.update_data(photo_id=message.photo[-1].file_id)
    await state.set_state(LotCreation.confirm_lot)

    state_data = await state.get_data()
    await _send_flow_photo_with_caption_or_split(
        message,
        state,
        state_data["photo_id"],
        _format_lot_summary(state_data),
        reply_markup=lot_confirmation_keyboard(),
    )


@user_router.message(LotCreation.waiting_for_photo)
async def process_invalid_photo(message: Message, state: FSMContext) -> None:
    await _send_flow_photo_or_text(message, state, PHOTO_IMAGE_PATH, PHOTO_TEXT, reply_markup=cancel_keyboard())


# @user_router.callback_query(LotCreation.confirm_lot, F.data == "lot_confirm:pay")
# async def process_confirm_payment(
#     callback: CallbackQuery,
#     state: FSMContext,
#     store: JsonApplicationStore,
#     config: Config,
#     bot: Bot,
# ) -> None:
#     state_data = await state.get_data()
#     required_fields = {
#         "category",
#         "title",
#         "description",
#         "price_amount",
#         "currency",
#         "bid_step",
#         "condition",
#         "city",
#         "delivery_method",
#         "delivery_payer",
#         "contact",
#         "photo_id",
#     }
#     if not required_fields.issubset(state_data):
#         await state.clear()
#         await callback.answer()
#         if isinstance(callback.message, Message):
#             await callback.message.answer("Данные лота не найдены. Начните создание лота заново.", reply_markup=main_menu_keyboard())
#         return

#     application_id = await store.create_application(
#         user_id=callback.from_user.id,
#         username=callback.from_user.username,
#         title=state_data["title"],
#         description=state_data["description"],
#         price_amount=state_data["price_amount"],
#         currency=state_data["currency"],
#         bid_step=state_data["bid_step"],
#         photo_id=state_data["photo_id"],
#         category=state_data["category"],
#         condition=state_data["condition"],
#         city=state_data["city"],
#         delivery_method=state_data["delivery_method"],
#         delivery_payer=state_data["delivery_payer"],
#         contact=state_data["contact"],
#         payment_receipt_id=None,
#     )
#     application = await store.get_application(application_id)

#     await callback.answer()
#     if application is None:
#         logger.error("Created application %s was not found in storage", application_id)
#         await state.clear()
#         return

#     review_messages = await _send_application_to_admins(
#         bot=bot,
#         admin_chat_ids=_admin_destination_chat_ids(config),
#         application=application,
#         photo_id=state_data["photo_id"],
#         receipt_photo_id=None,
#         application_id=application_id,
#     )
#     await _store_review_messages(store, application_id, review_messages)

#     if isinstance(callback.message, Message):
#         await _send_flow_photo_or_text(
#             callback.message,
#             state,
#             WELCOME_IMAGE_PATH,
#             MODERATION_TEXT,
#             reply_markup=pending_cancel_keyboard(application_id),
#         )
#     await state.clear()

@user_router.callback_query(LotCreation.confirm_lot, F.data == "lot_confirm:pay")
async def process_confirm_payment(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Пользователь подтвердил лот — переходим к шагу оплаты"""
    state_data = await state.get_data()
    
    required_fields = {
        "category", "title", "description", "price_amount",
        "currency", "bid_step", "condition", "city",
        "delivery_method", "delivery_payer", "contact", "photo_id",
    }
    if not required_fields.issubset(state_data):
        await state.clear()
        await callback.answer()
        if isinstance(callback.message, Message):
            await callback.message.answer(
                "Данные лота не найдены. Начните создание лота заново.",
                reply_markup=main_menu_keyboard(),
            )
        return

    await state.set_state(LotCreation.waiting_for_payment_receipt)
    await callback.answer()
    
    if isinstance(callback.message, Message):
        await _send_flow_photo_or_text(
            callback.message,
            state,
            PAYMENT_IMAGE_PATH,
            PAYMENT_TEXT,
            reply_markup=cancel_keyboard(),  # или своя клавиатура с отменой
        )


@user_router.message(LotCreation.waiting_for_payment_receipt, F.photo)
async def process_payment_receipt(
    message: Message,
    state: FSMContext,
    store: JsonApplicationStore,
    config: Config,
    bot: Bot,
) -> None:
    """Пользователь прислал чек оплаты — создаём заявку и отправляем на модерацию"""
    receipt_photo_id = message.photo[-1].file_id
    state_data = await state.get_data()

    application_id = await store.create_application(
        user_id=message.from_user.id,
        username=message.from_user.username,
        title=state_data["title"],
        description=state_data["description"],
        price_amount=state_data["price_amount"],
        currency=state_data["currency"],
        bid_step=state_data["bid_step"],
        photo_id=state_data["photo_id"],
        category=state_data["category"],
        condition=state_data["condition"],
        city=state_data["city"],
        delivery_method=state_data["delivery_method"],
        delivery_payer=state_data["delivery_payer"],
        contact=state_data["contact"],
        payment_receipt_id=receipt_photo_id,  # ← сохраняем чек
    )
    application = await store.get_application(application_id)

    if application is None:
        logger.error("Created application %s was not found in storage", application_id)
        await state.clear()
        return

    review_messages = await _send_application_to_admins(
        bot=bot,
        admin_chat_ids=_admin_destination_chat_ids(config),
        application=application,
        photo_id=state_data["photo_id"],
        receipt_photo_id=receipt_photo_id,  # ← передаём чек админам
        application_id=application_id,
    )
    await _store_review_messages(store, application_id, review_messages)

    await _send_flow_photo_or_text(
        message,
        state,
        MODERATION_IMAGE_PATH,
        'Лот #' + str(application_id) + MODERATION_TEXT,
        reply_markup=pending_cancel_keyboard(application_id),
    )
    await state.clear()


@user_router.message(LotCreation.waiting_for_payment_receipt)
async def process_invalid_payment_receipt(message: Message, state: FSMContext) -> None:
    """Пользователь прислал не фото — просим чек снова"""
    await _send_flow_photo_or_text(
        message,
        state,
        PAYMENT_IMAGE_PATH,
        PAYMENT_TEXT,
        reply_markup=cancel_keyboard(),
    )


@user_router.callback_query(LotCreation.confirm_lot, F.data == "lot_confirm:edit")
async def process_confirm_edit(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer()
    if isinstance(callback.message, Message):
        await _send_category_step(callback.message, state)


@user_router.callback_query(LotCreation.confirm_lot, F.data == "lot_confirm:cancel")
async def process_confirm_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await _send_cancelled_flow_menu(callback.message, state)
        return

    await state.clear()


@user_router.message(LotCreation.confirm_lot)
async def process_invalid_confirmation(message: Message, state: FSMContext) -> None:
    state_data = await state.get_data()
    if state_data.get("photo_id"):
        await _send_flow_photo_with_caption_or_split(
            message,
            state,
            state_data["photo_id"],
            _format_lot_summary(state_data),
            reply_markup=lot_confirmation_keyboard(),
        )
        return

    await state.clear()
    await message.answer("Данные лота не найдены. Начните создание лота заново.", reply_markup=main_menu_keyboard())


@user_router.callback_query(F.data.startswith("lot_cancel_pending:"))
async def cancel_pending_application(
    callback: CallbackQuery,
    store: JsonApplicationStore,
    bot: Bot,
    review_lock: asyncio.Lock,
) -> None:
    application_id = _parse_pending_cancel_id(callback.data)
    if application_id is None:
        await callback.answer("Некорректная заявка.", show_alert=True)
        return

    async with review_lock:
        status, application = await store.cancel_pending_application(
            application_id=application_id,
            user_id=callback.from_user.id,
        )

    if status == "not_found" or application is None:
        await callback.answer("Заявка не найдена.", show_alert=True)
        return

    if status == "not_owner":
        await callback.answer("Это не ваша заявка.", show_alert=True)
        return

    if status == "not_pending":
        await callback.answer("Заявка уже обработана, отмена недоступна.", show_alert=True)
        if isinstance(callback.message, Message):
            try:
                await callback.message.edit_reply_markup(reply_markup=None)
            except TelegramBadRequest:
                pass
        return

    await _edit_all_review_messages(bot, application)
    await callback.answer("Заявка отменена.")
    if isinstance(callback.message, Message):
        await _edit_user_message_after_pending_cancel(
            callback.message,
            f"{PENDING_CANCELLED_TEXT}\n\nЗаявка #{application_id}",
        )


@admin_router.callback_query(F.data.startswith("auction:approve:"))
async def approve_application(
    callback: CallbackQuery,
    state: FSMContext,
    store: JsonApplicationStore,
    config: Config,
    bot: Bot,
    review_lock: asyncio.Lock,
) -> None:
    if callback.from_user.id not in config.admin_ids:
        await callback.answer("Недостаточно прав.", show_alert=True)
        return

    application_id = _parse_application_id(callback.data, "approve")
    if application_id is None:
        await callback.answer("Некорректная заявка.", show_alert=True)
        return

    async with review_lock:
        application = await store.get_application(application_id)

    if application is None:
        await callback.answer("Заявка не найдена.", show_alert=True)
        return

    if application.get("status") != "pending":
        await _edit_all_review_messages(bot, application)
        await callback.answer("Заявка уже обработана.", show_alert=True)
        return

    await state.set_state(AdminApproval.waiting_for_duration)
    await state.update_data(
        application_id=application_id,
        review_chat_id=callback.message.chat.id if callback.message else None,
        review_message_id=callback.message.message_id if callback.message else None,
    )
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            f"Введите срок работы лота #{application_id} в сутках. Например: 3"
        )


@admin_router.message(AdminApproval.waiting_for_duration, F.text)
async def process_auction_duration(
    message: Message,
    state: FSMContext,
    store: JsonApplicationStore,
    config: Config,
    bot: Bot,
    review_lock: asyncio.Lock,
) -> None:
    if not message.from_user or not _is_admin(message.from_user.id, config):
        await message.answer("Недостаточно прав.")
        return

    try:
        duration_days = int(_normalize_text(message))
    except ValueError:
        await message.answer("Введите срок целым числом суток. Например: 3")
        return

    if duration_days < 1 or duration_days > 365:
        await message.answer("Срок должен быть от 1 до 365 суток.")
        return

    state_data = await state.get_data()
    application_id = int(state_data["application_id"])

    async with review_lock:
        application = await store.get_application(application_id)
        if application is None:
            await state.clear()
            await message.answer("Заявка не найдена.")
            return

        if application.get("status") != "pending":
            await state.clear()
            await message.answer("Заявка уже обработана другим администратором.")
            return

        expires_at = (_now_utc() + timedelta(days=duration_days)).isoformat()
        preview_application = dict(application)
        preview_application["status"] = "approved"
        preview_application["duration_days"] = duration_days
        preview_application["expires_at"] = expires_at

        try:
            channel_message = await bot.send_photo(
                chat_id=config.channel_id,
                photo=str(application["photo_id"]),
                caption=format_channel_application(preview_application),
                reply_markup=_channel_bid_markup(preview_application),
            )
        except TelegramAPIError as exc:
            logger.error("Could not publish application %s: %s", application_id, exc)
            await message.answer("Не удалось опубликовать лот. Проверьте канал и права бота.")
            return

        updated_application = await store.activate_application(
            application_id=application_id,
            duration_days=duration_days,
            expires_at=expires_at,
            published_message_id=channel_message.message_id,
        )

    if updated_application is None:
        await state.clear()
        await message.answer("Заявка не найдена.")
        return

    await _safe_notify_user(
        bot,
        int(updated_application["user_id"]),
        "Ваша заявка одобрена и опубликована в канале.",
    )
    await _edit_all_review_messages(bot, updated_application)
    await state.clear()
    await message.answer(f"Заявка #{application_id} одобрена. Лот активен {duration_days} суток.")


@admin_router.message(AdminApproval.waiting_for_duration)
async def process_invalid_auction_duration(message: Message) -> None:
    await message.answer("Введите срок работы лота числом суток.")


@admin_router.callback_query(F.data.startswith("auction:reject:"))
async def reject_application(
    callback: CallbackQuery,
    store: JsonApplicationStore,
    config: Config,
    bot: Bot,
    review_lock: asyncio.Lock,
) -> None:
    if callback.from_user.id not in config.admin_ids:
        await callback.answer("Недостаточно прав.", show_alert=True)
        return

    application_id = _parse_application_id(callback.data, "reject")
    if application_id is None:
        await callback.answer("Некорректная заявка.", show_alert=True)
        return

    async with review_lock:
        application = await store.get_application(application_id)
        if application is None:
            await callback.answer("Заявка не найдена.", show_alert=True)
            return

        if application.get("status") != "pending":
            await _edit_all_review_messages(bot, application)
            await callback.answer("Заявка уже обработана.", show_alert=True)
            return

        await store.update_status(application_id, "rejected")
        application["status"] = "rejected"

    await _safe_notify_user(
        bot,
        int(application["user_id"]),
        "Ваша заявка отклонена модератором.",
    )
    await _edit_all_review_messages(bot, application)
    await callback.answer("Заявка отклонена.")


@admin_router.callback_query(F.data.startswith("auction:sold:"))
async def close_sold_lot(
    callback: CallbackQuery,
    store: JsonApplicationStore,
    config: Config,
    bot: Bot,
    review_lock: asyncio.Lock,
) -> None:
    if callback.from_user.id not in config.admin_ids:
        await callback.answer("Недостаточно прав.", show_alert=True)
        return

    application_id = _parse_application_id(callback.data, "sold")
    if application_id is None:
        await callback.answer("Некорректный лот.", show_alert=True)
        return

    async with review_lock:
        status, application = await store.close_as_sold(application_id, _now_iso())

    if status == "not_found" or application is None:
        await callback.answer("Лот не найден.", show_alert=True)
        return

    if status == "not_active":
        await callback.answer("Закрыть можно только активный лот.", show_alert=True)
        return

    await _refresh_channel_post(bot, config, application)
    await _safe_notify_user(
        bot,
        int(application["user_id"]),
        f"Ваш лот #{application_id} закрыт администратором как проданный.",
    )

    highest_bidder_id = application.get("highest_bidder_id")
    if highest_bidder_id:
        await _safe_notify_user(
            bot,
            int(highest_bidder_id),
            f"Лот #{application_id} закрыт как проданный. Ваша ставка была последней.",
        )

    await _edit_admin_callback_message(callback, application)
    await callback.answer("Лот закрыт как проданный.")


def _parse_bid_callback(callback_data: str | None) -> tuple[int | None, int | None]:
    """Парсит auction:bid:STEP:ID → (application_id, step)"""
    if not callback_data or not callback_data.startswith("auction:bid:"):
        return None, None
    parts = callback_data.split(":")
    if len(parts) != 4:
        return None, None
    try:
        step = int(parts[2])
        app_id = int(parts[3])
        return app_id, step
    except ValueError:
        return None, None

@user_router.callback_query(F.data.startswith("auction:bid:"))
async def place_bid(
    callback: CallbackQuery,
    store: JsonApplicationStore,
    config: Config,
    bot: Bot,
) -> None:
    application_id, bid_step = _parse_bid_callback(callback.data)
    if application_id is None:
        await callback.answer("Некорректный лот.", show_alert=True)
        return

    status, updated_application, prev_highest_bidder_id = await store.place_bid(
        application_id=application_id,
        user_id=callback.from_user.id,
        username=callback.from_user.username,
        created_at=_now_iso(),
        bid_step=bid_step,
    )

    if status == "not_found" or updated_application is None:
        await callback.answer("Лот не найден.", show_alert=True)
        return

    if status == "not_active":
        await callback.answer("Ставки по этому лоту уже закрыты.", show_alert=True)
        return

    if status == "expired":
        await _refresh_channel_post(bot, config, updated_application)
        await callback.answer("Срок работы лота истек.", show_alert=True)
        return

    if status == "own_lot":
        await callback.answer("Нельзя делать ставку на свой лот.", show_alert=True)
        return

    if status == "no_bids":
        await callback.answer("Для этого лота ставки недоступны.", show_alert=True)
        return

    await _refresh_channel_post(bot, config, updated_application)
    await callback.answer(f"Ставка принята: {_current_price_text(updated_application)}")

    seller_id = updated_application.get("user_id")
    if seller_id and int(seller_id) != callback.from_user.id:
        await _safe_notify_user(
            bot,
            int(seller_id),
            f"На ваш лот #{application_id} сделана ставка. Текущая цена: {_current_price_text(updated_application)}",
        )

    if prev_highest_bidder_id and int(prev_highest_bidder_id) != callback.from_user.id:
        await _safe_notify_user(
            bot,
            int(prev_highest_bidder_id),
            f"Вас перебили на лоте #{application_id}. Текущая цена: {_current_price_text(updated_application)}",
        )


async def main() -> None:
    config = load_config()
    store = JsonApplicationStore(config.storage_path)
    await store.init_storage()

    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher["config"] = config
    dispatcher["store"] = store
    dispatcher["review_lock"] = asyncio.Lock()
    dispatcher.include_router(user_router)
    dispatcher.include_router(admin_router)

    expiration_task = asyncio.create_task(_expiration_worker(bot, config, store))
    try:
        await _set_bot_commands(bot, config)
        await bot.delete_webhook(drop_pending_updates=True)
        await _expire_due_lots(bot, config, store)
        await dispatcher.start_polling(bot)
    finally:
        expiration_task.cancel()
        try:
            await expiration_task
        except asyncio.CancelledError:
            pass


if __name__ == "__main__":
    asyncio.run(main())

