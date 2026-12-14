"""Тесты настроек мероприятия, которые правятся из Telegram (settings.py)."""
from __future__ import annotations

from datetime import date

import pytest

import config
import keyboards as kb
import settings
import texts

TODAY = date(2026, 12, 14)


# ==================== разбор ввода ====================

@pytest.mark.parametrize("raw,expected", [
    ("22.12", "2026-12-22"),
    ("22.12.2026", "2026-12-22"),
    ("22/12/26", "2026-12-22"),
    ("2026-12-22", "2026-12-22"),
    ("22 декабря", "2026-12-22"),
    ("5 янв", "2027-01-05"),     # без года, январь – уже следующий год
    ("10.12", "2027-12-10"),     # дата в этом году прошла → следующий год
])
def test_parse_date(raw, expected):
    assert settings.parse_date(raw, TODAY) == expected


@pytest.mark.parametrize("raw", ["завтра", "31.02", "99.99", ""])
def test_parse_date_errors(raw):
    with pytest.raises(settings.InputError):
        settings.parse_date(raw, TODAY)


@pytest.mark.parametrize("raw,expected", [
    ("20:00", "20:00"), ("20.00", "20:00"), ("20", "20:00"),
    ("8:30", "08:30"), ("19 30", "19:30"),
])
def test_parse_time(raw, expected):
    assert settings.parse_time(raw) == expected


def test_parse_time_error():
    with pytest.raises(settings.InputError):
        settings.parse_time("25:00")


@pytest.mark.parametrize("raw,expected", [
    ("150000", 150000), ("150 000", 150000), ("150.000", 150000),
    ("150к", 150000), ("150k", 150000), ("150 тыс", 150000), ("1,5кк", 1500000),
    ("0", 0),
])
def test_parse_number(raw, expected):
    assert settings.parse_number(raw) == expected


def test_parse_number_usdt_float():
    assert settings.parse_number("6,5", allow_float=True) == 6.5


def test_parse_value_clear_and_errors():
    assert settings.parse_value("map", text="-") == ""
    assert settings.parse_value("organizer", text="@qweupvk") == "qweupvk"
    with pytest.raises(settings.InputError):
        settings.parse_value("map", text="не ссылка")
    with pytest.raises(settings.InputError):
        settings.parse_value("qr_vnd", text="текст вместо фото")
    assert settings.parse_value("qr_vnd", photo_file_id="FILE123") == "FILE123"


def test_parse_requisites_escaped():
    """Реквизиты показываются в <code> – спецсимволы экранируются."""
    assert settings.parse_value("req_vnd", text="Vietcombank <A&B>") == "Vietcombank &lt;A&amp;B&gt;"


# ==================== применение ====================

def test_apply_date_derives_sheet_and_reminders():
    settings.apply("date", "2027-03-08")
    assert config.EVENT_DATE == "8 марта"
    assert config.SHEET_TAG == "08.03"
    assert config.REMINDER_EVE == "2027-03-07 20:00"
    assert config.REMINDER_DAY == "2027-03-08 12:00"


def test_price_zero_disables_method_everywhere():
    settings.apply("price_rub", 0)
    assert "rub" not in config.ONLINE_METHODS
    labels = [b.text for row in kb.payment_kb(False).inline_keyboard for b in row]
    assert not any("Рубли" in t for t in labels)


def test_door_disabled_hides_button():
    settings.apply("price_door", 0)
    labels = [b.text for row in kb.payment_kb(False).inline_keyboard for b in row]
    assert not any("на месте" in t for t in labels)


def test_restore_defaults():
    settings.apply("title", "Что-то другое")
    settings.restore_defaults()
    assert config.EVENT_TITLE == settings.default("title")


async def test_save_and_load_roundtrip(fresh_db):
    await settings.save("price_vnd", 175000)
    await settings.save("raffle", False)
    await settings.save("title", "Новый вечер")
    settings.restore_defaults()        # как будто бот перезапустился
    await settings.load_all()
    assert config.PAYMENT_METHODS["vnd"]["unit"] == 175000
    assert config.RAFFLE_ENABLED is False
    assert config.EVENT_TITLE == "Новый вечер"


# ==================== тексты подстраиваются ====================

def test_price_line_single_price():
    settings.apply("price_vnd", 150000)
    settings.apply("price_door", 150000)
    assert texts.price_line() == "🎟 Билет 150 000 ₫"


def test_price_line_two_prices():
    assert texts.price_line() == "🎟 Билет 200 000 ₫ онлайн · 300 000 ₫ на входе"


def test_no_desserts_when_perk_and_raffle_off():
    settings.apply("perk", "")
    settings.apply("raffle", False)
    reg = {"user_id": 1, "name": "А", "qty": 2, "raffle_numbers": "1,2"}
    all_text = " ".join([
        texts.greeting_announce(), texts.payment_choice(2, None, False),
        texts.requisites("vnd", 2), texts.door_registered(2),
        texts.confirmed(reg), texts.status_view({**reg, "status": "confirmed_online"}),
        texts.screenshot_received(),
    ]).lower()
    assert "десерт" not in all_text
    assert "розыгрыш" not in all_text


def test_perk_shown_when_set():
    assert "розыгрыше десертов" in texts.payment_choice(1, None, False)


def test_closed_text_custom():
    settings.apply("closed_text", "Мы переехали 👉 @new_bot")
    assert texts.greeting_closed() == "Мы переехали 👉 @new_bot"


def test_problems_flag_missing_requisites():
    config.REQUISITES["vnd"] = "(реквизиты для донгов уточняются)"
    assert any("реквизиты" in p.lower() for p in settings.problems())
