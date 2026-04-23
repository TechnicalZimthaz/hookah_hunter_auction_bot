from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


SUBMIT_BUTTON_TEXT = "Создать новый лот"
CANCEL_BUTTON_TEXT = "Отмена"

CATEGORY_BUTTONS = ("Кальян", "Табак", "Чаша", "Аксессуары", "Мерч")
CONDITION_BUTTONS = ("Новое", "Б/у", "Как новое")
DELIVERY_METHOD_BUTTONS = ("Только СДЭК", "СДЭК или другие ТК")
DELIVERY_PAYER_BUTTONS = ("Покупатель", "Продавец")

CURRENCY_BUTTONS = {
    "BYN": "Бел. рубль",
    "RUB": "Рос. рубль",
    "USD": "Доллар",
}


def _cancel_row() -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton(text=CANCEL_BUTTON_TEXT, callback_data="lot:cancel")]


def cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[_cancel_row()])


def main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=SUBMIT_BUTTON_TEXT, callback_data="lot:start")],
        ],
    )


def currency_inline_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="BYN", callback_data="lot_currency:BYN"),
                InlineKeyboardButton(text="RUB", callback_data="lot_currency:RUB"),
                InlineKeyboardButton(text="USD", callback_data="lot_currency:USD"),
            ],
            _cancel_row(),
        ],
    )


def admin_review_keyboard(application_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Одобрить",
                    callback_data=f"auction:approve:{application_id}",
                ),
                InlineKeyboardButton(
                    text="Отклонить",
                    callback_data=f"auction:reject:{application_id}",
                ),
            ]
        ]
    )


def category_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Кальян", callback_data="lot_category:Кальян"),
                InlineKeyboardButton(text="Табак", callback_data="lot_category:Табак"),
                InlineKeyboardButton(text="Чаша", callback_data="lot_category:Чаша"),
            ],
            [
                InlineKeyboardButton(text="Аксессуары", callback_data="lot_category:Аксессуары"),
                InlineKeyboardButton(text="Мерч", callback_data="lot_category:Мерч"),
            ],
            _cancel_row(),
        ]
    )


def condition_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Новое", callback_data="lot_condition:Новое"),
                InlineKeyboardButton(text="Б/у", callback_data="lot_condition:Б/у"),
                InlineKeyboardButton(text="Как новое", callback_data="lot_condition:Как новое"),
            ],
            _cancel_row(),
        ]
    )


def delivery_method_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Только СДЭК", callback_data="lot_delivery_method:Только СДЭК"),
                InlineKeyboardButton(text="СДЭК или другие ТК", callback_data="lot_delivery_method:СДЭК или другие ТК"),
            ],
            _cancel_row(),
        ]
    )


def delivery_payer_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Покупатель", callback_data="lot_delivery_payer:Покупатель"),
                InlineKeyboardButton(text="Продавец", callback_data="lot_delivery_payer:Продавец"),
            ],
            _cancel_row(),
        ]
    )


def lot_confirmation_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Оплатить", callback_data="lot_confirm:pay"),
            ],
            [
                # InlineKeyboardButton(text="Редактировать", callback_data="lot_confirm:edit"),
                InlineKeyboardButton(text=CANCEL_BUTTON_TEXT, callback_data="lot:cancel"),
            ],
        ]
    )


def pending_cancel_keyboard(application_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Отменить заявку",
                    callback_data=f"lot_cancel_pending:{application_id}",
                ),
            ],
            [InlineKeyboardButton(text=SUBMIT_BUTTON_TEXT, callback_data="lot:start")],
        ]
    )


# def bid_keyboard(application_id: int, next_bid_text: str) -> InlineKeyboardMarkup:
#     return InlineKeyboardMarkup(
#         inline_keyboard=[
#             [
#                 InlineKeyboardButton(
#                     text=f"Сделать ставку: {next_bid_text}",
#                     callback_data=f"auction:bid:{application_id}",
#                 )
#             ]
#         ]
#     )

def bid_keyboard(
    application_id: int,
    next_bid_50: str,
    next_bid_100: str,
    next_bid_500: str,
    next_bid_1000: str,
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    # text=f"+{next_bid_50}",
                    text=f"+50 RUB",
                    callback_data=f"auction:bid:50:{application_id}",
                ),
                InlineKeyboardButton(
                    # text=f"+{next_bid_100}",
                    text=f"+100 RUB",
                    callback_data=f"auction:bid:100:{application_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    # text=f"+{next_bid_500}",
                    text=f"+500 RUB",
                    callback_data=f"auction:bid:500:{application_id}",
                ),
                InlineKeyboardButton(
                    # text=f"+{next_bid_1000}",
                    text=f"+1000 RUB",
                    callback_data=f"auction:bid:1000:{application_id}",
                ),
            ],
        ]
    )


def admin_lot_keyboard(application_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Закрыть как продан",
                    callback_data=f"auction:sold:{application_id}",
                )
            ]
        ]
    )
