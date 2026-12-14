"""Настройки мероприятия, которые админ меняет прямо из Telegram – без кода и SSH.

Как это устроено:
  • значения по умолчанию лежат в config.py;
  • правки из админ-группы сохраняются в таблицу meta (ключи «s:<поле>»);
  • при старте бота и после каждой правки значение применяется поверх config.

Поэтому весь остальной код по-прежнему читает config.X и ничего не знает о базе.

Здесь же – описание полей (название, подсказка, тип) и разбор ввода с телефона:
«22.12», «20.00», «150к» и т.п.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import config
import db

PREFIX = "s:"

MONTHS_GEN = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: str        # text | longtext | code | date | time | price | usdt | int | bool | url | username | photo
    section: str
    hint: str = ""
    clearable: bool = False


SECTIONS: dict[str, str] = {
    "main": "📅 Основное",
    "price": "💵 Цены и места",
    "pay": "💳 Реквизиты и QR",
    "extra": "✨ Тексты и опции",
}

FIELDS: list[Field] = [
    # --- Основное ---
    Field("title", "Название", "text", "main", "Благотворительный стендап-концерт"),
    Field("date", "Дата", "date", "main", "22.12 или 22.12.2026"),
    Field("time", "Начало", "time", "main", "20:00"),
    Field("doors", "Сбор гостей", "time", "main", "19:30"),
    Field("location", "Место", "text", "main", "Restaurant Casa Di Mare"),
    Field("map", "Ссылка на карту", "url", "main", "https://maps.app.goo.gl/…", clearable=True),
    # --- Цены и места ---
    Field("price_vnd", "Онлайн, ₫", "price", "price", "150000 или 150к · 0 – выключить"),
    Field("price_door", "На входе, ₫", "price", "price", "150к · 0 – без оплаты на месте"),
    Field("price_rub", "Онлайн, ₽", "price", "price", "500 · 0 – выключить рубли"),
    Field("price_usdt", "Онлайн, USDT", "usdt", "price", "6 · 0 – выключить крипту"),
    Field("capacity", "Мест в зале", "int", "price", "60"),
    # --- Реквизиты и QR ---
    Field("req_vnd", "Реквизиты ₫", "code", "pay", "Банк, номер счёта, имя"),
    Field("req_rub", "Реквизиты ₽", "code", "pay", "Номер карты / телефон, банк"),
    Field("req_usdt", "Кошелёк USDT", "code", "pay", "Адрес кошелька TRC20"),
    Field("qr_vnd", "QR-код для ₫", "photo", "pay", "Пришли картинку QR", clearable=True),
    Field("qr_usdt", "QR-код для USDT", "photo", "pay", "Пришли картинку QR", clearable=True),
    # --- Тексты и опции ---
    Field("highlights", "Что будет на вечере", "longtext", "extra",
          "Пара строк: программа, фишки вечера", clearable=True),
    Field("perk", "Бонус за онлайн-оплату", "text", "extra",
          "участие в розыгрыше десертов 🎂", clearable=True),
    Field("raffle", "Розыгрыш по билетам", "bool", "extra"),
    Field("food", "Предзаказ еды", "bool", "extra"),
    Field("menu_url", "Ссылка на меню", "url", "extra", "https://…", clearable=True),
    Field("menu_photo", "Фото меню", "photo", "extra", "Пришли фото меню", clearable=True),
    Field("organizer", "Контакт организатора", "username", "extra", "@username"),
    Field("free", "Бесплатный вход", "bool", "extra"),
    Field("brand", "Бренд проекта", "text", "extra", "Стендап в Нячанге"),
    Field("closed_text", "Текст «бот закрыт»", "longtext", "extra",
          "Например: Мы переехали 👉 @new_bot", clearable=True),
]

BY_KEY: dict[str, Field] = {f.key: f for f in FIELDS}

# Поля пошагового мастера /new_event (по порядку).
WIZARD_KEYS = ["title", "date", "time", "doors", "location", "map", "price_vnd", "price_door"]


# ---------------------------------------------------------------------------
# Чтение и запись значений в config
# ---------------------------------------------------------------------------

def _get(key: str):
    pm = config.PAYMENT_METHODS
    return {
        "title": lambda: config.EVENT_TITLE,
        "brand": lambda: config.BRAND_NAME,
        "date": lambda: config.EVENT_DATE_ISO,
        "time": lambda: config.EVENT_TIME,
        "doors": lambda: config.DOORS_TIME,
        "location": lambda: config.EVENT_LOCATION,
        "map": lambda: config.EVENT_MAP_URL,
        "price_vnd": lambda: pm["vnd"]["unit"],
        "price_door": lambda: pm["door"]["unit"],
        "price_rub": lambda: pm["rub"]["unit"],
        "price_usdt": lambda: pm["usdt"]["unit"],
        "capacity": lambda: config.EVENT_CAPACITY,
        "req_vnd": lambda: config.REQUISITES["vnd"],
        "req_rub": lambda: config.REQUISITES["rub"],
        "req_usdt": lambda: config.REQUISITES["usdt"],
        "qr_vnd": lambda: config.PAYMENT_QR_FILE_ID["vnd"],
        "qr_usdt": lambda: config.PAYMENT_QR_FILE_ID["usdt"],
        "highlights": lambda: config.HIGHLIGHTS,
        "perk": lambda: config.ONLINE_PERK,
        "raffle": lambda: config.RAFFLE_ENABLED,
        "food": lambda: config.FOOD_PREORDER,
        "menu_url": lambda: config.MENU_URL,
        "menu_photo": lambda: config.MENU_FILE_ID,
        "organizer": lambda: config.ORGANIZER_USERNAME,
        "free": lambda: config.FREE_EVENT,
        "closed_text": lambda: config.CLOSED_TEXT,
    }[key]()


def get(key: str):
    """Текущее (применённое) значение поля."""
    return _get(key)


def _set_price(method: str, value) -> None:
    config.PAYMENT_METHODS[method]["unit"] = value
    config.refresh_methods()


def apply(key: str, value) -> None:
    """Применить уже разобранное значение поверх config."""
    if key == "title":
        config.EVENT_TITLE = value
    elif key == "brand":
        config.BRAND_NAME = value
    elif key == "date":
        _apply_date(value)
    elif key == "time":
        config.EVENT_TIME = value
    elif key == "doors":
        config.DOORS_TIME = value
    elif key == "location":
        config.EVENT_LOCATION = value
    elif key == "map":
        config.EVENT_MAP_URL = value
    elif key.startswith("price_"):
        _set_price(key[len("price_"):], value)
    elif key == "capacity":
        config.EVENT_CAPACITY = value
    elif key.startswith("req_"):
        config.REQUISITES[key[len("req_"):]] = value
    elif key.startswith("qr_"):
        config.PAYMENT_QR_FILE_ID[key[len("qr_"):]] = value
    elif key == "highlights":
        config.HIGHLIGHTS = value
    elif key == "perk":
        config.ONLINE_PERK = value
    elif key == "raffle":
        config.RAFFLE_ENABLED = value
    elif key == "food":
        config.FOOD_PREORDER = value
    elif key == "menu_url":
        config.MENU_URL = value
    elif key == "menu_photo":
        config.MENU_FILE_ID = value
    elif key == "organizer":
        config.ORGANIZER_USERNAME = value
    elif key == "free":
        config.FREE_EVENT = value
    elif key == "closed_text":
        config.CLOSED_TEXT = value
    else:
        raise KeyError(key)


def _apply_date(iso: str) -> None:
    """Дата → подпись для гостей, префикс листа таблицы и время напоминаний."""
    d = date.fromisoformat(iso)
    config.EVENT_DATE_ISO = iso
    config.EVENT_DATE = human_date(d)
    config.SHEET_TAG = d.strftime("%d.%m")
    config.REMINDER_EVE = f"{(d - timedelta(days=1)).isoformat()} 20:00"
    config.REMINDER_DAY = f"{d.isoformat()} 12:00"


def human_date(d: date) -> str:
    return f"{d.day} {MONTHS_GEN[d.month - 1]}"


# Снимок значений по умолчанию (до любых правок) – чтобы откатывать и в тестах.
_DEFAULTS: dict = {f.key: copy.deepcopy(_get(f.key)) for f in FIELDS}


def default(key: str):
    return copy.deepcopy(_DEFAULTS[key])


def restore_defaults() -> None:
    """Вернуть config к значениям из config.py (без базы). Нужно тестам."""
    for key, value in _DEFAULTS.items():
        apply(key, copy.deepcopy(value))


# ---------------------------------------------------------------------------
# Хранение в базе
# ---------------------------------------------------------------------------

def _to_str(kind: str, value) -> str:
    if kind == "bool":
        return "1" if value else "0"
    return str(value)


def _from_str(kind: str, raw: str):
    if kind == "bool":
        return raw == "1"
    if kind in ("price", "int"):
        return int(raw or 0)
    if kind == "usdt":
        num = float(raw or 0)
        return int(num) if num.is_integer() else num
    return raw


async def load_all() -> None:
    """При старте: применить все сохранённые в базе правки."""
    saved = await db.get_meta_prefix(PREFIX)
    for full_key, raw in saved.items():
        key = full_key[len(PREFIX):]
        f = BY_KEY.get(key)
        if f is None:
            continue
        try:
            apply(key, _from_str(f.kind, raw))
        except (ValueError, KeyError):
            continue


async def save(key: str, value) -> None:
    """Сохранить разобранное значение в базу и сразу применить."""
    f = BY_KEY[key]
    await db.set_meta(PREFIX + key, _to_str(f.kind, value))
    apply(key, value)


async def save_many(values: dict) -> None:
    for key, value in values.items():
        await save(key, value)


# ---------------------------------------------------------------------------
# Разбор ввода (с телефона пишут как удобно)
# ---------------------------------------------------------------------------

class InputError(ValueError):
    """Ввод не распознан – текст ошибки показываем админу."""


def _today() -> date:
    return datetime.now(config.TZ).date()


def parse_date(raw: str, today: date | None = None) -> str:
    """«22.12», «22.12.2026», «22/12/26», «2026-12-22», «22 декабря» → ISO."""
    today = today or _today()
    s = raw.strip().lower().replace("г.", "").replace("года", "").strip()
    day = month = year = None
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        year, month, day = int(m[1]), int(m[2]), int(m[3])
    else:
        m = re.fullmatch(r"(\d{1,2})[./\-](\d{1,2})(?:[./\-](\d{2,4}))?", s)
        if m:
            day, month = int(m[1]), int(m[2])
            if m[3]:
                year = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
        else:
            m = re.fullmatch(r"(\d{1,2})\s+([а-яё]+)(?:\s+(\d{4}))?", s)
            if m:
                day = int(m[1])
                word = m[2]
                for i, name in enumerate(MONTHS_GEN):
                    if word[:3] == name[:3]:
                        month = i + 1
                        break
                if m[3]:
                    year = int(m[3])
    if not day or not month:
        raise InputError("Не понял дату. Напиши, например: 22.12 или 22.12.2026")
    try:
        if year is None:
            d = date(today.year, month, day)
            if d < today:
                d = date(today.year + 1, month, day)
        else:
            d = date(year, month, day)
    except ValueError:
        raise InputError("Такой даты нет. Проверь число и месяц: 22.12")
    return d.isoformat()


def parse_time(raw: str) -> str:
    """«20:00», «20.00», «20 00», «20», «8:30» → «20:00» / «08:30»."""
    s = raw.strip().replace(".", ":").replace(" ", ":").replace("-", ":")
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?", s)
    if not m:
        raise InputError("Не понял время. Напиши, например: 20:00")
    h, mi = int(m[1]), int(m[2] or 0)
    if h > 23 or mi > 59:
        raise InputError("Такого времени нет. Пример: 19:30")
    return f"{h:02d}:{mi:02d}"


def parse_number(raw: str, allow_float: bool = False):
    """«150000», «150 000», «150.000», «150к», «150k», «150 тыс», «1,5кк» → число."""
    s = raw.strip().lower().replace(" ", "").replace("₫", "").replace("₽", "")
    s = s.replace("vnd", "").replace("usdt", "").replace("донгов", "").replace("руб", "")
    mult = 1
    for suffix, k in (("млн", 1_000_000), ("кк", 1_000_000), ("m", 1_000_000),
                      ("тыс", 1000), ("к", 1000), ("k", 1000)):
        if s.endswith(suffix):
            s, mult = s[: -len(suffix)], k
            break
    if mult > 1 or allow_float:
        s = s.replace(",", ".")
        # «150.000» без множителя – это разделитель тысяч, а не дробь
        if not allow_float and mult == 1:
            s = s.replace(".", "")
    else:
        s = s.replace(".", "").replace(",", "")
    try:
        num = float(s)
    except ValueError:
        raise InputError("Не понял число. Напиши, например: 150000 или 150к")
    num *= mult
    if num < 0:
        raise InputError("Число не может быть отрицательным")
    if allow_float and not num.is_integer():
        return round(num, 2)
    return int(round(num))


def parse_url(raw: str) -> str:
    s = raw.strip()
    if not re.match(r"https?://\S+$", s):
        raise InputError("Нужна ссылка, начинающаяся с https://")
    return s


def parse_username(raw: str) -> str:
    s = raw.strip().lstrip("@")
    if s.startswith("https://t.me/"):
        s = s[len("https://t.me/"):]
    if not re.fullmatch(r"[A-Za-z0-9_]{4,32}", s):
        raise InputError("Нужен ник в Telegram, например: @username")
    return s


CLEAR_WORDS = {"-", "–", "нет", "убрать", "очистить", "clear"}


def parse_value(key: str, text: str | None = None, html_text: str | None = None,
                photo_file_id: str | None = None):
    """Разобрать ответ админа для поля. Бросает InputError с понятной причиной."""
    f = BY_KEY[key]
    raw = (text or "").strip()
    empty_clears = raw == "" and f.kind != "photo"
    if f.clearable and (empty_clears or raw.lower() in CLEAR_WORDS) and not photo_file_id:
        return 0 if f.kind in ("price", "usdt", "int") else ""
    if f.kind == "photo":
        if not photo_file_id:
            raise InputError("Пришли картинку (фото), а не текст")
        return photo_file_id
    if not raw:
        raise InputError("Пустой ответ – напиши значение текстом")
    if f.kind == "date":
        return parse_date(raw)
    if f.kind == "time":
        return parse_time(raw)
    if f.kind == "price":
        return parse_number(raw)
    if f.kind == "usdt":
        return parse_number(raw, allow_float=True)
    if f.kind == "int":
        num = parse_number(raw)
        if num < 1:
            raise InputError("Нужно число больше нуля")
        return num
    if f.kind == "url":
        return parse_url(raw)
    if f.kind == "username":
        return parse_username(raw)
    if f.kind == "bool":
        low = raw.lower()
        if low in {"да", "вкл", "on", "1", "yes", "+"}:
            return True
        if low in {"нет", "выкл", "off", "0", "no"}:
            return False
        raise InputError("Ответь «да» или «нет»")
    if f.kind == "code":
        # реквизиты показываем в <code> – только обычный текст, экранируем
        import html
        return html.escape(raw)
    # text / longtext: из чата – с форматированием, которое набрал админ (уже
    # безопасный HTML); из /set и пульта – обычный текст, его экранируем.
    if html_text is not None:
        value = html_text.strip()
    else:
        import html
        value = html.escape(raw)
    if f.kind == "text":
        value = " ".join(value.split())
    return value


# ---------------------------------------------------------------------------
# Показ значения в карточке /event
# ---------------------------------------------------------------------------

def display(key: str, value=None) -> str:
    f = BY_KEY[key]
    value = get(key) if value is None else value
    if f.kind == "bool":
        return "✅ вкл" if value else "⛔️ выкл"
    if f.kind == "date":
        try:
            return human_date(date.fromisoformat(value))
        except (TypeError, ValueError):
            return str(value)
    if f.kind in ("price", "usdt"):
        if not value:
            return "выкл"
        cur = {"price_rub": "₽", "price_usdt": "USDT"}.get(key, "₫")
        num = f"{value:g}" if f.kind == "usdt" else f"{int(value):,}".replace(",", " ")
        return f"{num} {cur}"
    if f.kind == "photo":
        return "📷 загружен" if value else "–"
    if f.kind == "username":
        return f"@{value}" if value else "–"
    if f.kind == "url":
        return "🔗 есть" if value else "–"
    if f.kind == "code":
        return _short(value) if value else "–"
    if not value:
        return "–"
    return _short(str(value))


def plain(key: str) -> object:
    """Значение для поля ввода в пульте: без HTML-тегов и экранирования."""
    import html
    value = get(key)
    if isinstance(value, str):
        return html.unescape(re.sub(r"<[^>]+>", "", value))
    return value


def _short(s: str, n: int = 60) -> str:
    plain = re.sub(r"<[^>]+>", "", s).replace("\n", " ")
    return plain if len(plain) <= n else plain[: n - 1] + "…"


def problems() -> list[str]:
    """Что мешает продавать билеты – показываем в карточке /event."""
    issues = []
    if not config.FREE_EVENT and not config.ONLINE_METHODS and not config.door_enabled():
        issues.append("Нет ни одного способа оплаты – задай цену онлайн или на входе")
    for m in config.ONLINE_METHODS:
        if not config.REQUISITES.get(m) or "уточня" in config.REQUISITES.get(m, ""):
            label = {"vnd": "₫", "rub": "₽", "usdt": "USDT"}[m]
            issues.append(f"Не заданы реквизиты для оплаты в {label}")
    try:
        if date.fromisoformat(config.EVENT_DATE_ISO) < _today():
            issues.append("Дата мероприятия уже прошла")
    except ValueError:
        issues.append("Дата не задана")
    return issues
