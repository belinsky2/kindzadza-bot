"""Все тексты сообщений (RU). Правь здесь – логика не зависит от формулировок."""
from __future__ import annotations

import config

# ===================== ОБЩИЕ КУСОЧКИ (из настроек мероприятия) =====================
# Всё, что меняется от мероприятия к мероприятию, берётся из config – а config
# правится из админ-группы (/event, /new_event). Ничего про конкретный
# ресторан или вечер здесь не зашито.

def _perk_plus() -> str:
    """« + бонус» за онлайн-оплату, если бонус задан."""
    return f" + {config.ONLINE_PERK}" if config.ONLINE_PERK else ""


def _map_link(label: str = "Как добраться") -> str:
    return f"<a href=\"{config.EVENT_MAP_URL}\">{label}</a>" if config.EVENT_MAP_URL else ""


def _highlights() -> str:
    return f"{config.HIGHLIGHTS}\n\n" if config.HIGHLIGHTS else ""


def price_line() -> str:
    """Строка с ценой для анонса: «🎟 Билет 150 000 ₫» / «… онлайн · … на входе»."""
    if config.FREE_EVENT:
        return "🎟 Вход свободный"
    online = config.format_amount("vnd", 1) if "vnd" in config.ONLINE_METHODS else ""
    door = config.format_amount("door", 1) if config.door_enabled() else ""
    if online and door:
        if online == door:
            return f"🎟 Билет {online}"
        return f"🎟 Билет {online} онлайн · {door} на входе"
    if online:
        return f"🎟 Билет {online}"
    if door:
        return f"🎟 Билет {door} на входе"
    return "🎟 Билеты – в боте"


def _raffle_nums(reg: dict, label: str = "Номера розыгрыша") -> str:
    nums = reg.get("raffle_numbers") or ""
    if not config.RAFFLE_ENABLED or not nums:
        return ""
    pretty = ", ".join(f"№{n}" for n in nums.split(","))
    return f"🎂 {label}: <b>{pretty}</b>\n"


def _links_line() -> str:
    links = []
    if config.TG_LINK:
        links.append(f"<a href=\"{config.TG_LINK}\">Наш Telegram</a>")
    if config.INSTA_LINK:
        links.append(f"<a href=\"{config.INSTA_LINK}\">Instagram</a>")
    return (" · ".join(links) + "\n") if links else ""


# ===================== АНОНС / ПРИВЕТСТВИЕ =====================

def greeting_closed() -> str:
    if config.CLOSED_TEXT:
        return config.CLOSED_TEXT
    insta = (
        f"\n\n📸 <a href=\"{config.INSTA_LINK}\">Подписывайтесь на инстаграм</a>"
        if config.INSTA_LINK else ""
    )
    return (
        "Привет! 👋\n\n"
        "Сейчас бот временно не принимает заявки.\n\n"
        f"Мы скоро вернёмся – следите за новыми анонсами «{config.BRAND_NAME}» 🎤"
        f"{insta}"
    )


def greeting_sold_out() -> str:
    return (
        f"🎉 Все билеты проданы – спасибо за интерес к «{config.EVENT_TITLE}»!\n\n"
        "К сожалению, регистрация закрыта: мест больше нет.\n\n"
        f"📅 {config.EVENT_DATE}, {config.EVENT_TIME} – ждём тех, кто уже с нами!\n"
        f"{_links_line()}"
        "Следи за анонсами следующих вечеров 🥂"
    )


def greeting_announce() -> str:
    """Анонс на /start, если админ не сохранил свой пост через /set_announce.

    Собирается из настроек мероприятия – всегда актуален.
    """
    map_line = f"\n🗺 {_map_link()}" if config.EVENT_MAP_URL else ""
    perk = ""
    if not config.FREE_EVENT and config.ONLINE_PERK:
        perk = f"💳 Оплати онлайн – гарантия места{_perk_plus()}.\n"
    return (
        f"🎤 <b>{config.EVENT_TITLE}</b>\n\n"
        f"{_highlights()}"
        f"📅 <b>{config.EVENT_DATE}</b>, начало в {config.EVENT_TIME} "
        f"(сбор гостей с {config.DOORS_TIME})\n"
        f"📍 {config.EVENT_LOCATION}{map_line}\n"
        f"{price_line()}\n"
        f"{perk}"
        "\n👇 Регистрируйся – мест немного!"
    )


def announce_broadcast() -> str:
    """Запасной текст для /announce без ответа на пост. Тот же, что на /start."""
    return greeting_announce()


def registered_free(reg: dict) -> str:
    """Подтверждение брони на бесплатном мероприятии (режим «Бесплатный вход»)."""
    map_line = f" – {_map_link('карта')}" if config.EVENT_MAP_URL else ""
    return (
        f"🎉 Готово – ты в списке гостей «{config.EVENT_TITLE}»!\n\n"
        f"👤 Имя: <b>{reg.get('name', '–')}</b>\n"
        f"🎟 Мест: <b>{reg.get('qty', 1)}</b>\n\n"
        f"📅 {config.EVENT_DATE}, начало {config.EVENT_TIME} "
        f"(сбор гостей с {config.DOORS_TIME})\n"
        f"📍 {config.EVENT_LOCATION}{map_line}\n"
        "🎟 Вход свободный\n\n"
        "🎫 Твой QR-билет – следующим сообщением. Покажи его на входе.\n"
        "Ждём тебя 🥂"
    )


# ===================== РЕГИСТРАЦИЯ =====================

RETURNING_HINT = "\n\nХочешь докупить билеты или изменить заказ – кнопка ниже 👇"

RESET_DONE = (
    "Готово – регистрация сброшена 🔄\n"
    "Нажми /start, чтобы начать заново."
)

ASK_NAME = "Как тебя зовут? Напиши имя – оно будет в списке гостей."

NO_USERNAME = (
    "У тебя не задан @username в Telegram – он нужен, чтобы найти тебя в списке.\n"
    "Зайди в настройки Telegram → Имя пользователя, задай ник и нажми /start заново.\n"
    "Или свяжись с организатором, если не получается."
)

ASK_QTY = "На сколько человек берёшь билеты?"

ASK_QTY_CUSTOM = "Напиши количество билетов числом (например, 6):"

QTY_BAD = "Нужно число от 1 до {max}. Попробуй ещё раз:"


def payment_choice(qty: int, scarcity: str | None, sold_out: bool) -> str:
    head = f"🎟 Билетов: <b>{qty}</b>\n\n"
    if not sold_out:
        head += f"💳 Оплати <b>онлайн</b> – гарантия места{_perk_plus()}.\n"
        if config.door_enabled():
            head += "📍 Без онлайн-оплаты место за тобой не закрепляется.\n"
    if scarcity:
        head += f"\n{scarcity}\n"
    if sold_out:
        head += (
            "\n⚠️ Онлайн-места закончились (аншлаг). Осталась только оплата на месте –\n"
            "без гарантии места."
        )
    head += "\n👇 Выбери способ оплаты (цена за 1 билет):"
    return head


def requisites(method: str, qty: int) -> str:
    amount = config.format_amount(method, qty)
    unit = config.format_amount(method, 1)
    per_ticket = f" ({qty} × {unit})" if qty > 1 else ""
    req = config.REQUISITES[method]
    net = f"\nСеть: <b>{config.USDT_NETWORK}</b>" if method == "usdt" else ""
    return (
        f"К оплате: <b>{amount}</b>{per_ticket}\n\n"
        f"Реквизиты:\n<code>{req}</code>{net}\n\n"
        f"✅ Онлайн-оплата = гарантия места{_perk_plus()}.\n\n"
        "После оплаты пришли сюда <b>скрин</b> – место сразу закрепим за тобой."
    )


def screenshot_received() -> str:
    return (
        "Спасибо! Место за тобой <b>закреплено</b> ✅\n\n"
        f"Проверим оплату в течение {config.CONFIRM_SLA} – "
        f"после этого пришлём {'номера розыгрыша и ' if config.RAFFLE_ENABLED else ''}QR-билет.\n\n"
        "Есть вопросы? Напиши организатору – кнопка ниже."
    )


def ask_screenshot_again() -> str:
    return "Жду скрин оплаты 📸 (фото или файл-картинку)."


def door_registered(qty: int) -> str:
    amount = config.format_amount("door", qty)
    unit = config.format_amount("door", 1)
    per_ticket = f" ({qty} × {unit})" if qty > 1 else ""
    return (
        f"📍 Записал! Оплата на месте: {qty} билет(ов), <b>{amount}</b>{per_ticket}.\n\n"
        "Ещё раз напомню, что место не гарантировано: при аншлаге первыми "
        "заходят те, кто оплатил онлайн.\n"
        f"Онлайн-оплата = гарантия места{_perk_plus()}.\n\n"
        "💳 Гарантируй место – оплати онлайн 👇"
    )


def confirmed(reg: dict) -> str:
    map_line = f" – {_map_link('карта')}" if config.EVENT_MAP_URL else ""
    food = " – выберешь место и успеешь сделать заказ" if config.FOOD_PREORDER else ""
    return (
        "🎉 Оплата подтверждена – спасибо, ты с нами!\n\n"
        f"🎤 <b>{config.EVENT_TITLE}</b>\n"
        f"📅 {config.EVENT_DATE}, начало {config.EVENT_TIME}\n"
        f"📍 {config.EVENT_LOCATION}{map_line}\n"
        f"🎟 Билетов: <b>{reg.get('qty', 1)}</b>\n"
        f"{_raffle_nums(reg, 'Номера розыгрыша')}"
        f"🚪 Приходи к {config.DOORS_TIME}{food}.\n\n"
        f"{_highlights()}"
        f"{_links_line()}"
        "🎫 QR-билет – следующим сообщением. Закрепи его, чтобы потом не искать!\n\n"
        "Ждём тебя 🥂"
    )


def order_updated(reg: dict) -> str:
    """Сообщение при докупке: гость уже был подтверждён, добавил ещё билеты."""
    nums = _raffle_nums(reg, "Номера розыгрыша")
    if nums:
        nums += "(прежние номера остаются в силе – добавились новые)\n"
    return (
        "🎉 Заказ обновлён – спасибо за поддержку!\n\n"
        f"🎟 Теперь у тебя билетов: <b>{reg.get('qty', 1)}</b>\n"
        f"{nums}\n"
        "🎫 Обновлённый QR-билет – следующим сообщением. Он один на всю компанию, "
        f"покажи его на входе. Приходи к {config.DOORS_TIME}.\n\n"
        "Ждём тебя 🥂"
    )


def rejected() -> str:
    return (
        "Оплату подтвердить не удалось 😕\n"
        "Возможно, скрин нечитаемый или сумма не сошлась.\n"
        "Пришли скрин заново или свяжись с организатором – поможем разобраться."
    )


# ===================== /status =====================

def status_view(reg: dict | None) -> str:
    if not reg or reg.get("status") in (None, "new"):
        return "Ты ещё не зарегистрирован. Нажми /start, чтобы начать 👇"
    status = reg["status"]
    qty = reg.get("qty", 1)
    if status == "confirmed_online":
        when = (
            f"📅 {config.EVENT_DATE}, начало {config.EVENT_TIME} "
            f"(сбор с {config.DOORS_TIME})\n📍 {config.EVENT_LOCATION}\n"
        )
        if config.FREE_EVENT:
            return (
                f"✅ Ты зарегистрирован на «{config.EVENT_TITLE}». Мест: <b>{qty}</b>.\n"
                f"{when}"
                "Покажи свой QR на входе. Ждём тебя 🥂"
            )
        return (
            f"✅ Оплата подтверждена. Билетов: <b>{qty}</b>.\n"
            f"{_raffle_nums(reg)}"
            f"{when}"
            "Ждём тебя 🥂"
        )
    if status == "awaiting_confirmation":
        return (
            f"⏳ Скрин получен, место закреплено. Билетов: <b>{qty}</b>.\n"
            f"Подтвердим в течение {config.CONFIRM_SLA}."
        )
    if status == "awaiting_payment":
        return (
            f"💳 Онлайн-оплата выбрана, {qty} билет(ов). Осталось прислать скрин.\n"
            "Пришли сюда фото чека – закрепим место. Или начни заново: /start"
        )
    if status == "door":
        return (
            f"📍 Ты записан на оплату на месте ({qty} билет(ов)) – место не гарантировано.\n"
            "Хочешь гарантировать? Оплати онлайн: /start"
        )
    if status == "rejected":
        return "❌ Прошлый скрин не подтвердили. Пришли скрин заново через /start."
    if status == "refunded":
        return "↩️ По этому билету оформлен возврат. Хочешь прийти снова – нажми /start."
    return "Нажми /start, чтобы зарегистрироваться."


# ===================== КАРТОЧКА ДЛЯ ОРГОВ =====================

def refund_usage() -> str:
    return (
        "↩️ <b>Возврат билета</b>. Укажи гостя:\n"
        "• <code>/refund 1888561400</code> (user_id)\n"
        "• <code>/refund @username</code>\n\n"
        "Билет аннулируется: место освобождается, QR и номера розыгрыша гасятся. "
        "Строка гостя остаётся со статусом «возврат»."
    )


def refund_not_found(arg: str) -> str:
    return f"Гость <code>{arg}</code> не найден. Проверь user_id или @username."


def refund_done(reg: dict) -> str:
    uname = f"@{reg['username']}" if reg.get("username") else "(нет ника)"
    return (
        "↩️ <b>Возврат оформлен</b>\n"
        f"👤 {reg.get('name', '–')} ({uname})\n"
        f"🆔 <code>{reg['user_id']}</code>\n\n"
        "Место освобождено, QR и номера розыгрыша аннулированы. "
        "Гость помечен как «возврат»."
    )


def _source_line(reg: dict) -> str:
    """Строка канала привлечения для карточек оргам ('' если метки нет)."""
    src = reg.get("source")
    return f"🔗 Источник: <b>{src}</b>\n" if src else ""


def admin_card_free(reg: dict) -> str:
    uname = f"@{reg['username']}" if reg.get("username") else "(нет ника)"
    return (
        f"🎟 <b>Новая регистрация</b> · {config.EVENT_TITLE}\n\n"
        f"👤 {reg.get('name', '–')} ({uname})\n"
        f"🪑 Мест: <b>{reg.get('qty', 1)}</b>\n"
        f"{_source_line(reg)}"
        f"🆔 <code>{reg['user_id']}</code>"
    )


def admin_card_door(reg: dict) -> str:
    """Уведомление в админ-группу о брони с оплатой на месте (без подтверждения)."""
    uname = f"@{reg['username']}" if reg.get("username") else "(нет ника)"
    return (
        "📍 <b>Новая бронь · оплата на месте</b>\n\n"
        f"👤 {reg.get('name', '–')} ({uname})\n"
        f"🎟 Мест: <b>{reg.get('qty', 1)}</b>\n"
        f"💰 Депозит на месте: <b>{reg.get('amount', '–')}</b>\n"
        f"{_source_line(reg)}"
        f"🆔 <code>{reg['user_id']}</code>\n\n"
        "⚠️ Место не гарантировано – онлайн-оплату гость не делал."
    )


def admin_card(reg: dict) -> str:
    m = config.PAYMENT_METHODS.get(reg["payment_method"], {})
    uname = f"@{reg['username']}" if reg.get("username") else "(нет ника)"
    return (
        "🧾 <b>Новая оплата на подтверждение</b>\n\n"
        f"👤 {reg.get('name', '–')} ({uname})\n"
        f"💳 Способ: {m.get('label', reg['payment_method'])}\n"
        f"🎟 Билетов: {reg.get('qty', 1)}\n"
        f"💰 Сумма: <b>{reg.get('amount', '–')}</b>\n"
        f"{_source_line(reg)}"
        f"🆔 <code>{reg['user_id']}</code>"
    )


# ===================== QR-БИЛЕТ / CHECK-IN =====================

def ticket_caption(reg: dict) -> str:
    code = reg.get("ticket_code") or ""
    return (
        "🎟 <b>Твой билет</b>\n"
        f"Гостей: <b>{reg.get('qty', 1)}</b>\n\n"
        "Покажи этот QR на входе – организатор отсканирует его.\n"
        f"Код билета: <code>{code}</code>\n\n"
        "🎫 Один QR на всю компанию. Если придёте не все сразу – опоздавшие "
        "покажут этот же QR, и их отметят.\n"
        "Не пересылай его посторонним."
    )


def scan_ticket_not_found() -> str:
    return "❌ Билет не найден. Возможно, код повреждён."


def scan_owner_view(reg: dict) -> str:
    return (
        "Это твой билет ✅\n"
        f"Гостей: <b>{reg.get('qty', 1)}</b>. Покажи QR организатору на входе.\n"
        "Сканирование и отметка доступны только организаторам."
    )


def scan_foreign() -> str:
    return "Это чужой билет. Сканировать и отмечать вход могут только организаторы."


def checkin_card(reg: dict, arrived: int, remaining: int) -> str:
    """Карточка при сканировании: показывает, сколько уже пришло и сколько осталось."""
    uname = f"@{reg['username']}" if reg.get("username") else "(нет ника)"
    qty = reg.get("qty", 1)
    already = f"✅ Уже пришло: <b>{arrived}</b>\n" if arrived else ""
    # Заказ еды показываем-напоминаем только на первом сканировании (arrived == 0)
    food = (reg.get("food_order") or "").strip()
    food_block = ""
    if arrived == 0 and food:
        food_block = (
            "\n🍽 <b>У гостя есть предзаказ еды</b> – он отдельным сообщением ниже.\n"
            "Уточни у гостей, всё ли верно:\n"
            "• всё верно → нажми «🍽 Отправить на кухню» под заказом;\n"
            "• заказ другой → позови официанта для уточнения.\n"
        )
    return (
        "🎫 <b>Билет</b>\n"
        f"👤 {reg.get('name', '–')} ({uname})\n"
        f"🎟 Оплачено мест: <b>{qty}</b>\n"
        f"{already}"
        f"Осталось отметить: <b>{remaining}</b>\n"
        f"{food_block}"
        "\nСколько человек пришло сейчас? Отметь 👇"
    )


def checkin_done_partial(reg: dict) -> str:
    """Отметили часть компании – ждём остальных по тому же QR."""
    arrived = int(reg.get("arrived_count") or 0)
    qty = int(reg.get("qty") or 1)
    return (
        "✅ <b>Отмечено!</b>\n"
        f"👤 {reg.get('name', '–')}\n"
        f"Прошло гостей: <b>{arrived}</b> из {qty}. Осталось: <b>{qty - arrived}</b>.\n\n"
        "Когда подойдут остальные – отсканируй этот же QR ещё раз. 🥂"
    )


def checkin_done_full(reg: dict) -> str:
    """Пришла вся компания – билет закрыт."""
    qty = int(reg.get("qty") or 1)
    return (
        "✅ <b>Все на месте!</b>\n"
        f"👤 {reg.get('name', '–')}\n"
        f"Прошло гостей: <b>{qty}</b> из {qty}. Билет закрыт.\n"
        "Добро пожаловать! 🥂"
    )


def checkin_all_arrived(reg: dict) -> str:
    """Повторный скан, когда уже отмечены все оплаченные места."""
    qty = int(reg.get("qty") or 1)
    return (
        "⚠️ <b>Все оплаченные места уже отмечены</b>\n"
        f"👤 {reg.get('name', '–')}\n"
        f"По этому билету прошло {qty} из {qty}.\n\n"
        "Если пришёл ещё человек – это сверх оплаченного. "
        "Оплата на месте у организатора."
    )


# ===================== НАПОМИНАНИЯ =====================

def admin_reminder_nudge(when: str, paid: int, total_users: int) -> str:
    """Пинг в админ-группу: пора вручную напомнить гостям (бот сам не рассылает)."""
    return (
        "🔔 <b>Напоминание оргам</b>\n\n"
        f"{when.capitalize()} – «{config.EVENT_TITLE}», "
        f"{config.EVENT_DATE}, начало {config.EVENT_TIME} (сбор {config.DOORS_TIME}).\n\n"
        f"✅ Оплатили онлайн: <b>{paid}</b> · 👥 всего в боте: <b>{total_users}</b>\n\n"
        "Пора напомнить гостям! Сделай рассылку вручную через /broadcast "
        "(например, по сегменту «Не купили» – для дожима).\n\n"
        f"{config.REMINDER_MENTION}, рассылка на тебе 🙌"
    )


# ===================== /guests =====================

_GUEST_ICONS = {
    "awaiting_payment": "💳",
    "awaiting_confirmation": "⏳",
    "confirmed_online": "✅",
    "door": "📍",
    "rejected": "❌",
    "refunded": "↩️",
}

_STATUS_SHORT = {
    "awaiting_payment": "не оплатил",
    "awaiting_confirmation": "ждёт подтв.",
    "confirmed_online": "оплатил",
    "door": "на месте",
    "rejected": "отклонён",
    "refunded": "возврат",
}


def guests_list(regs: list[dict]) -> list[str]:
    """Форматирует список гостей. Возвращает страницы ≤4000 символов."""
    if not regs:
        return ["Гостей пока нет."]
    confirmed_qty = sum((r.get("qty") or 0) for r in regs if r["status"] == "confirmed_online")
    confirmed_cnt = sum(1 for r in regs if r["status"] == "confirmed_online")
    if config.FREE_EVENT:
        header = (
            f"📋 <b>Гости</b> · {confirmed_cnt} зарегистрировано · {confirmed_qty} мест\n\n"
        )
    else:
        header = (
            f"📋 <b>Гости</b> · {confirmed_cnt} чел. оплатили · {confirmed_qty} билетов\n\n"
        )
    unit = "мест" if config.FREE_EVENT else "бил."
    lines = []
    for r in regs:
        icon = _GUEST_ICONS.get(r["status"], "❓")
        name = r.get("name") or "–"
        uname = f" @{r['username']}" if r.get("username") else ""
        qty = r.get("qty") or 1
        nums = (r.get("raffle_numbers") or "") if config.RAFFLE_ENABLED else ""
        nums_str = f" · №{nums}" if nums else ""
        checkin = " ✔️" if r.get("checked_in_at") else ""
        if config.FREE_EVENT and r["status"] == "confirmed_online":
            status_str = "записан"
        else:
            status_str = _STATUS_SHORT.get(r["status"], r["status"])
        lines.append(f"{icon} {name}{uname} – {qty} {unit} · {status_str}{nums_str}{checkin}")
    pages, current = [], header
    for line in lines:
        if len(current) + len(line) + 1 > 4000:
            pages.append(current)
            current = line + "\n"
        else:
            current += line + "\n"
    if current:
        pages.append(current)
    return pages


# ===================== CTA ДЛЯ ПОСТОВ (по сегментам) =====================

def menu_promo() -> str:
    link = f"\n\n📋 <a href=\"{config.MENU_URL}\">Открыть меню</a>" if config.MENU_URL else ""
    return (
        "🍽 <b>Меню вечера</b>\n\n"
        "Сделай заказ заранее – и к началу концерта всё будет на столе.\n"
        "Вкусная кухня + живой юмор = идеальный вечер 🥂"
        f"{link}"
    )


# Просьба прислать заказ (после QR-билета и меню)
ASK_FOOD_ORDER = (
    "🍽 Хочешь поужинать без ожидания?\n"
    "Напиши заказ из меню прямо сюда – одним сообщением. Мы передадим его на кухню "
    "перед концертом, чтобы к твоему приходу всё начали готовить.\n\n"
    "Например: «2 закуски, основное блюдо и напитки»"
)


def food_order_saved(order: str) -> str:
    return (
        "Записал ✅ Передадим на кухню перед концертом.\n\n"
        f"🍽 Твой заказ:\n<i>{order}</i>\n\n"
        "Хочешь дополнить – просто напиши ещё сообщение."
    )


def kitchen_order_card(reg: dict) -> str:
    uname = f"@{reg['username']}" if reg.get("username") else "(нет ника)"
    order = reg.get("food_order") or ""
    return (
        "🍽 <b>Заказ еды</b>\n\n"
        f"👤 {reg.get('name', '–')} ({uname})\n"
        f"🎟 Билетов: {reg.get('qty', 1)}\n\n"
        f"📋 Заказ:\n{order}"
    )


def kitchen_not_configured() -> str:
    uname = f"@{config.KITCHEN_USERNAME}" if config.KITCHEN_USERNAME else "кухне"
    return f"Кухня не настроена в боте. Перешли заказ вручную {uname}."


def kitchen_send_failed() -> str:
    uname = f"@{config.KITCHEN_USERNAME}" if config.KITCHEN_USERNAME else "кухне"
    return (
        "Не удалось отправить: кухня ещё не запустила бота. "
        f"Перешли заказ вручную {uname}."
    )


# ===================== РОЗЫГРЫШ ПО НОМЕРАМ БИЛЕТОВ =====================

def raffle_winner(reg: dict, winning_number: int) -> str:
    return (
        f"🎉 Поздравляем! Твой номер <b>№{winning_number}</b> выиграл в розыгрыше!\n\n"
        "Покажи это сообщение организатору на вечере – и получишь свой приз 🎁\n\n"
        "Приятного вечера! 🥂"
    )


def raffle_admin_preview(eligible_guests: int, pool_numbers: int, already_won: int) -> str:
    won_line = f"🎁 Уже разыграно призов: <b>{already_won}</b>\n" if already_won else ""
    return (
        "🎁 <b>Розыгрыш</b> · 1 победитель за запуск\n\n"
        f"{won_line}"
        f"Участников осталось: <b>{eligible_guests}</b> · номеров в пуле: <b>{pool_numbers}</b>\n"
        "(у гостя с 2 билетами – 2 шанса; прошлые победители исключены)\n\n"
        "Нажми кнопку – бот выберет <b>1</b> победителя. "
        "Нужно несколько призов – запусти /raffle столько же раз."
    )


def raffle_one_result(reg: dict, num: int, total_won: int) -> str:
    uname = f" @{reg['username']}" if reg.get("username") else ""
    return (
        f"🎉 <b>Победитель приза №{total_won}</b>\n\n"
        f"🥇 №{num} – {reg.get('name', '–')}{uname}\n"
        f"🆔 <code>{reg['user_id']}</code>\n\n"
        "Поздравление отправлено победителю в личку 🎁\n"
        "▶️ Запусти /raffle ещё раз, чтобы разыграть следующий приз."
    )


def raffle_none_left(already_won: int) -> str:
    if already_won:
        return (
            f"🎁 Все участники уже разыграны (призов выдано: <b>{already_won}</b>).\n"
            "Новых победителей среди оплативших онлайн не осталось."
        )
    return "Пока некому разыгрывать: нет оплативших онлайн с номерами розыгрыша."


# ===================== ОБРАТНАЯ СВЯЗЬ =====================

FEEDBACK_REQUEST = (
    "Спасибо, что были с нами сегодня! 🙏\n"
    "Ну что, как вам вечер? 🎤\n"
    "Мы хотим становиться лучше – и без вас никак. Напишите пару слов: "
    "что понравилось, над чем поработать.\n"
    "Можно текстом, голосовым или кружочком – как душа просит. "
    "Спасибо, что вы с нами! 🙏"
)

FEEDBACK_ACK = "Спасибо за отзыв! 🙏 Мы обязательно его учтём."


def feedback_header(reg: dict) -> str:
    uname = f"@{reg['username']}" if reg.get("username") else "(нет ника)"
    return f"💬 <b>Отзыв от гостя</b>\n👤 {reg.get('name', '–')} ({uname})"


# ===================== КАНАЛЫ ПРИВЛЕЧЕНИЯ =====================

def sources_report(rows: list[dict]) -> str:
    """Отчёт по каналам: сколько пришло и оплатило по каждой deep-link метке."""
    lines = ["📈 <b>Каналы привлечения</b>", "(зашли · оплатили онлайн · на месте)", ""]
    total_users = sum(r["total"] for r in rows)
    for r in rows:
        src = r["src"] or "прямой (без метки)"
        paid = r["paid"] or 0
        door = r["door"] or 0
        conv = f" · конверсия {round(100 * paid / r['total'])}%" if r["total"] else ""
        lines.append(f"🔹 <b>{src}</b>: {r['total']} · {paid} · {door}{conv}")
    lines.append("")
    lines.append(f"Всего в боте: <b>{total_users}</b>")
    lines.append(
        "\nСсылка с меткой: <code>https://t.me/&lt;бот&gt;?start=МЕТКА</code>\n"
        "Например, флаер → <code>?start=flyer</code>, инста → <code>?start=insta</code>.\n"
        "\n🎲 Розыгрыш среди канала: <code>/source_raffle flyer</code>"
    )
    return "\n".join(lines)


def source_raffle_usage() -> str:
    return (
        "🎲 <b>Розыгрыш по каналу</b>\n\n"
        "Укажи метку канала: <code>/source_raffle flyer</code>\n"
        "Победитель выбирается случайно среди <b>оплативших онлайн</b> с этой меткой.\n\n"
        "Посмотреть каналы и счётчики: /sources"
    )


def source_raffle_empty(tag: str, already_won: int = 0) -> str:
    if already_won:
        return (
            f"🎲 По каналу <b>{tag}</b> все оплатившие уже разыграны "
            f"(победителей: <b>{already_won}</b>). Новых нет."
        )
    return (
        f"🎲 По каналу <b>{tag}</b> пока нет оплативших онлайн – разыгрывать не среди кого.\n"
        "Проверь метку через /sources."
    )


def source_raffle_result(winner: dict, tag: str, pool_total: int, total_won: int) -> str:
    uname = f"@{winner['username']}" if winner.get("username") else "(нет ника)"
    return (
        f"🎉 <b>Победитель · канал {tag} (№{total_won})</b>\n\n"
        f"👤 {winner.get('name', '–')} ({uname})\n"
        f"🆔 <code>{winner['user_id']}</code>\n"
        f"🎟 Билетов: {winner.get('qty', 1)}\n\n"
        f"Разыграно среди <b>{pool_total}</b> оплативших онлайн по «{tag}» "
        f"(победителей уже {total_won}, они исключены из следующих запусков).\n"
        f"▶️ Ещё раз: <code>/source_raffle {tag}</code>. Свяжитесь с победителем 🥂"
    )


# Подсказка на свободный текст от незарегистрированных/не оплативших
FREE_TEXT_HINT = "Чтобы зарегистрироваться, нажми /start 👇"

# Ответ гостю с билетом на свободный текст, когда предзаказ еды выключен
PAID_TEXT_HINT = (
    "Ты уже в списке гостей ✅ Твой билет – /status.\n"
    "Есть вопрос – напиши организатору, кнопка ниже 👇"
)


# ===================== АНОНС-РАССЫЛКА / СБРОС СОБЫТИЯ =====================

def announce_admin_preview(total_users: int) -> str:
    return (
        "📣 <b>Рассылка анонса</b>\n\n"
        f"Всего пользователей бота: <b>{total_users}</b>.\n"
        "Уйдёт копия сообщения, на которое ты ответил, + кнопка регистрации.\n\n"
        "Кому разослать?"
    )


def reset_event_preview(total_users: int) -> str:
    return (
        "🔄 <b>Сброс под новое мероприятие</b>\n\n"
        f"Записей в базе: <b>{total_users}</b>.\n"
        "У всех гостей сбросятся: статус, кол-во, QR-билеты, заказы еды и отметки прихода.\n"
        "Сами пользователи останутся – при /start увидят новый анонс и зарегистрируются заново.\n\n"
        "⚠️ Действие необратимо. Продолжить?"
    )


def reset_event_done(n: int) -> str:
    return (
        f"✅ Сброшено записей: <b>{n}</b>.\n"
        "Бот готов к новому мероприятию – гости регистрируются с чистого листа."
    )


def admin_help() -> str:
    return (
        "🛠 <b>Команды админ-группы</b>\n\n"
        "<b>📱 Проще всего</b>\n"
        "/app – пульт: продажи, цены, дата, статистика на одном экране\n\n"
        "<b>🎤 Мероприятие (всё – с телефона)</b>\n"
        "/event – карточка мероприятия: посмотреть и поменять что угодно кнопками\n"
        "/new_event – новое мероприятие по шагам → «🚀 Запустить продажи»\n"
        "/set – быстрая правка одной строкой: <code>/set price_vnd 150к</code>\n"
        "/preview – как новые гости видят бота\n"
        "/cancel – выйти из ввода\n\n"
        "<b>📊 Гости и статистика</b>\n"
        "/stats – сводка по регистрациям\n"
        "/sources – каналы привлечения (флаер, инста…)\n"
        "/guests – список всех гостей\n"
        "/sync_sheets – выгрузить всех в Google Таблицу\n\n"
        "<b>📣 Анонс и рассылки</b> (отвечай командой на готовый пост)\n"
        "/set_announce – этот пост увидят новые гости на /start\n"
        "/announce – разослать пост + кнопка регистрации\n"
        "/broadcast – разослать пост по сегментам (без кнопки)\n\n"
        "<b>🎛 Продажи</b>\n"
        "/close · /open – закрыть / открыть бота для новых\n"
        "/soldout · /soldout off – солд-аут вкл / выкл\n"
        "/reset_event – сбросить брони под новое мероприятие\n\n"
        "<b>🎟 Гости и билеты</b>\n"
        "/refund &lt;user_id|@username&gt; – вернуть билет\n"
        "/raffle – розыгрыш по билетам: 1 победитель за запуск\n"
        "/source_raffle &lt;метка&gt; – розыгрыш по каналу (напр. flyer)\n\n"
        "<b>💬 Обратная связь</b>\n"
        "/feedback – разослать запрос отзыва · /feedback_off – остановить\n\n"
        "<b>📝 Очередь постов</b>: /addpost · /post_now"
    )


# ===================== УПРАВЛЕНИЕ МЕРОПРИЯТИЕМ С ТЕЛЕФОНА =====================
# /event – карточка с кнопками, /new_event – пошаговый мастер, /set – быстрая правка.

import html as _html  # noqa: E402

import settings as _settings  # noqa: E402


def _mention(user) -> str:
    name = _html.escape(user.first_name or user.username or "админ")
    return f"<a href=\"tg://user?id={user.id}\">{name}</a>"


def _prices_summary(values: dict | None = None) -> str:
    def val(k):
        return _settings.display(k, values.get(k) if values and k in values else None)
    lines = [f"💵 Онлайн: <b>{val('price_vnd')}</b> · на входе: <b>{val('price_door')}</b>"]
    extra = []
    for k, label in (("price_rub", "₽"), ("price_usdt", "USDT")):
        v = values.get(k) if values and k in values else _settings.get(k)
        if v:
            extra.append(f"{label}: {val(k)}")
    if extra:
        lines.append("💱 Также: " + " · ".join(extra))
    return "\n".join(lines)


def event_card(status_line: str, taken: int, problems: list[str]) -> str:
    map_part = f" · {_map_link('карта')}" if config.EVENT_MAP_URL else ""
    warn = ""
    if problems:
        warn = "\n" + "\n".join(f"⚠️ {p}" for p in problems) + "\n"
    price = "🎟 Вход свободный" if config.FREE_EVENT else _prices_summary()
    return (
        f"🎤 <b>{config.EVENT_TITLE}</b>\n\n"
        f"📅 {config.EVENT_DATE}, начало {config.EVENT_TIME} · сбор {config.DOORS_TIME}\n"
        f"📍 {config.EVENT_LOCATION}{map_part}\n"
        f"{price}\n"
        f"🪑 Мест: {config.EVENT_CAPACITY} · занято: {taken}\n\n"
        f"{status_line}\n"
        f"{warn}\n"
        "Что изменить? Нажми раздел 👇"
    )


def event_status_line(closed: bool, sold_out: bool) -> str:
    if closed:
        return "🔒 Продажи закрыты – новые видят заглушку"
    if sold_out:
        return "🚫 Солд-аут – новые видят «билеты проданы»"
    return "🟢 Продажи открыты"


def event_section(section: str) -> str:
    lines = [f"<b>{_settings.SECTIONS[section]}</b>", ""]
    for f in _settings.FIELDS:
        if f.section == section:
            lines.append(f"• {f.label}: <b>{_settings.display(f.key)}</b>")
    lines.append("")
    lines.append("Нажми, что изменить 👇")
    return "\n".join(lines)


def edit_prompt(user, key: str) -> str:
    f = _settings.BY_KEY[key]
    hint = f"\nПример: <i>{_html.escape(f.hint)}</i>" if f.hint else ""
    clear = "\n«-» – очистить." if f.clearable else ""
    what = "Пришли <b>картинку</b>" if f.kind == "photo" else "Напиши новое значение"
    return (
        f"{_mention(user)}, ✏️ <b>{f.label}</b>\n"
        f"Сейчас: {_settings.display(key)}{hint}\n\n"
        f"{what} <b>ответом</b> на это сообщение.{clear}\n"
        "/cancel – отмена."
    )


def edit_saved(key: str) -> str:
    f = _settings.BY_KEY[key]
    return f"✅ {f.label}: <b>{_settings.display(key)}</b>"


def edit_error(user, key: str, reason: str) -> str:
    return f"⚠️ {reason}\n\n" + edit_prompt(user, key)


EDIT_CANCELLED = "Отменено – ничего не меняли."


def wizard_prompt(user, step: int, key: str, current) -> str:
    f = _settings.BY_KEY[key]
    total = len(_settings.WIZARD_KEYS)
    hint = f"\nПример: <i>{_html.escape(f.hint)}</i>" if f.hint else ""
    clear = " «-» – убрать." if f.clearable else ""
    return (
        f"{_mention(user)}, 🆕 <b>Новое мероприятие</b> · шаг {step}/{total}\n\n"
        f"<b>{f.label}</b>\n"
        f"Сейчас: {_settings.display(key, current)}{hint}\n\n"
        "Ответь на это сообщение новым значением.\n"
        f"«.» – оставить как есть.{clear} /cancel – выйти."
    )


def wizard_preview(values: dict, paid_now: int) -> str:
    def v(k):
        return _settings.display(k, values[k])
    map_part = " · 🔗 карта" if values.get("map") else ""
    warn = ""
    if paid_now:
        warn = (
            f"\n⚠️ Сейчас в боте <b>{paid_now}</b> оплативших прошлого мероприятия – "
            "«Запустить продажи» сбросит их брони и билеты (люди в базе останутся).\n"
        )
    return (
        "🆕 <b>Проверь новое мероприятие</b>\n\n"
        f"🎤 <b>{values['title']}</b>\n"
        f"📅 {v('date')}, начало {v('time')} · сбор {v('doors')}\n"
        f"📍 {values['location']}{map_part}\n"
        f"{_prices_summary(values)}\n"
        f"{warn}\n"
        "🚀 <b>Запустить продажи</b> – сохранить, сбросить прошлые брони, "
        "открыть регистрацию.\n"
        "💾 <b>Только сохранить</b> – поправить данные, продажи не трогать."
    )


def event_launched() -> str:
    return (
        "🚀 <b>Продажи открыты!</b>\n\n"
        "Новые гости на /start сейчас видят анонс, собранный из данных мероприятия "
        "(посмотреть: /preview).\n\n"
        "Дальше по желанию:\n"
        "1️⃣ Своя афиша: пришли пост с картинкой в группу и <b>ответь</b> на него "
        "/set_announce\n"
        "2️⃣ Реквизиты и QR для оплаты: /event → 💳 Реквизиты и QR\n"
        "3️⃣ Рассылка по базе: ответь на пост /announce → «🧪 Только мне» → «📣 Всем»"
    )


def event_saved() -> str:
    return "💾 Сохранено. Продажи и регистрации не трогали. Карточка: /event"


def set_usage() -> str:
    lines = [
        "⚡️ <b>Быстрая правка</b>: <code>/set поле значение</code>",
        "Например: <code>/set price_vnd 150к</code> · <code>/set date 22.12</code>",
        "Для картинок (QR, меню) – ответь на фото: <code>/set qr_vnd</code>",
        "",
    ]
    for section, title in _settings.SECTIONS.items():
        lines.append(f"<b>{title}</b>")
        for f in _settings.FIELDS:
            if f.section == section:
                lines.append(f"<code>{f.key}</code> – {f.label}: {_settings.display(f.key)}")
        lines.append("")
    lines.append("Удобнее кнопками: /event")
    return "\n".join(lines)


def set_unknown(key: str) -> str:
    return f"Нет поля <code>{_html.escape(key)}</code>. Список полей: /set"


PREVIEW_NOTE = (
    "👀 Так новые гости видят бота на /start (кнопки регистрации здесь нет – "
    "проверить целиком можно в личке с ботом)."
)


# ===================== МИНИ-АПП «ПУЛЬТ» =====================

def panel_change_note(user, key: str) -> str:
    f = _settings.BY_KEY[key]
    return f"📱 {_mention(user)} в пульте: {f.label} → <b>{_settings.display(key)}</b>"


def panel_sales_note(user, closed: bool) -> str:
    what = "🔒 закрыл(а) продажи" if closed else "🟢 открыл(а) продажи"
    return f"📱 {_mention(user)} в пульте {what}"


def panel_launch_note(user) -> str:
    return (
        f"📱 {_mention(user)} в пульте запустил(а) продажи 🚀\n\n"
        f"🎤 <b>{config.EVENT_TITLE}</b>\n"
        f"📅 {config.EVENT_DATE}, начало {config.EVENT_TIME} · сбор {config.DOORS_TIME}\n"
        f"📍 {config.EVENT_LOCATION}\n"
        f"{price_line()}\n\n"
        "Афиша: пришли пост с картинкой сюда и ответь на него /set_announce"
    )


APP_MESSAGE = (
    "📱 <b>Пульт бота</b>\n\n"
    "Всё управление – на одном экране: продажи, цены, дата, место, статистика.\n"
    "Нажми кнопку ниже 👇 (сообщение удобно закрепить)"
)

APP_NOT_CONFIGURED = (
    "📱 Пульт ещё не подключён к серверу.\n"
    "Как включить – в инструкции docs/MINIAPP.md (один раз, ~10 минут).\n\n"
    "Пока можно кнопками: /event"
)
