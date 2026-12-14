"""Тесты управления мероприятием из админ-группы (handlers/event_admin.py)."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

from aiogram.types import ForceReply

import config
import db
import settings
from handlers import admin
from handlers.event_admin import (
    EditSetting,
    Wizard,
    cmd_event,
    cmd_new_event,
    cmd_preview,
    cmd_set,
    on_edit_value,
    on_event_button,
    on_wizard_finish,
    on_wizard_value,
)
from tests.conftest import make_bot, make_callback, make_command, make_fsm, make_message


def _sent_text(mock) -> str:
    return mock.call_args[0][0]


# ==================== /event ====================

async def test_event_card_shows_current_event(fresh_db):
    msg = make_message(user_id=1)
    await cmd_event(msg)
    text = _sent_text(msg.answer)
    assert config.EVENT_TITLE in text
    assert config.EVENT_DATE in text
    assert "Продажи открыты" in text


async def test_section_button_opens_section(fresh_db):
    call = make_callback(data="ev:sec:price", user_id=1)
    await on_event_button(call, make_fsm(1), make_bot())
    text = call.message.edit_text.call_args[0][0]
    assert "Цены" in text and "200 000 ₫" in text


async def test_bool_field_toggles_in_one_tap(fresh_db):
    assert config.RAFFLE_ENABLED is True
    call = make_callback(data="ev:f:raffle", user_id=1)
    await on_event_button(call, make_fsm(1), make_bot())
    assert config.RAFFLE_ENABLED is False
    assert await db.get_meta("s:raffle") == "0"   # сохранилось в базу


async def test_close_and_open_sales_from_card(fresh_db):
    call = make_callback(data="ev:close", user_id=1)
    await on_event_button(call, make_fsm(1), make_bot())
    assert await db.get_meta("bot_closed") == "1"
    call = make_callback(data="ev:open", user_id=1)
    await on_event_button(call, make_fsm(1), make_bot())
    assert await db.get_meta("bot_closed") == "0"


# ==================== правка поля ответом ====================

async def test_edit_field_full_flow(fresh_db):
    state = make_fsm(1)
    call = make_callback(data="ev:f:price_vnd", user_id=1)
    await on_event_button(call, state, make_bot())
    # бот просит ответить на сообщение (ForceReply)
    kwargs = call.message.answer.call_args.kwargs
    assert isinstance(kwargs["reply_markup"], ForceReply)
    assert await state.get_state() == EditSetting.value.state

    msg = make_message(user_id=1, text="175к")
    await on_edit_value(msg, state)
    assert config.PAYMENT_METHODS["vnd"]["unit"] == 175000
    assert await state.get_state() is None
    assert "175 000 ₫" in _sent_text(msg.answer)


async def test_edit_field_bad_input_keeps_waiting(fresh_db):
    state = make_fsm(1)
    await state.set_state(EditSetting.value)
    await state.update_data(key="date")
    msg = make_message(user_id=1, text="послезавтра")
    await on_edit_value(msg, state)
    assert await state.get_state() == EditSetting.value.state   # ждём правильный ввод
    assert "Не понял дату" in _sent_text(msg.answer)


async def test_edit_date_reschedules_reminders_and_sheets(fresh_db):
    state = make_fsm(1)
    await state.set_state(EditSetting.value)
    await state.update_data(key="date")
    with patch("scheduler.schedule_reminders") as sched, \
         patch("sheets.reset_cache") as reset:
        await on_edit_value(make_message(user_id=1, text="15.01.2027"), state)
    assert config.EVENT_DATE == "15 января"
    sched.assert_called_once()
    reset.assert_called_once()


async def test_edit_photo_field(fresh_db):
    state = make_fsm(1)
    await state.set_state(EditSetting.value)
    await state.update_data(key="qr_vnd")
    photo = [AsyncMock(file_id="small"), AsyncMock(file_id="QRBIG")]
    await on_edit_value(make_message(user_id=1, text="", photo=photo), state)
    assert config.PAYMENT_QR_FILE_ID["vnd"] == "QRBIG"


async def test_cancel_word_exits_edit(fresh_db):
    state = make_fsm(1)
    await state.set_state(EditSetting.value)
    await state.update_data(key="title")
    await on_edit_value(make_message(user_id=1, text="/cancel"), state)
    assert await state.get_state() is None
    assert config.EVENT_TITLE == "Тестовый концерт"


# ==================== /set ====================

async def test_set_command(fresh_db):
    msg = make_message(user_id=1, text="/set price_door 250к")
    await cmd_set(msg, make_command(args="price_door 250к"))
    assert config.PAYMENT_METHODS["door"]["unit"] == 250000


async def test_set_without_args_lists_fields(fresh_db):
    msg = make_message(user_id=1, text="/set")
    await cmd_set(msg, make_command(args=""))
    assert "price_vnd" in _sent_text(msg.answer)


async def test_set_unknown_field(fresh_db):
    msg = make_message(user_id=1, text="/set foo 1")
    await cmd_set(msg, make_command(args="foo 1"))
    assert "Нет поля" in _sent_text(msg.answer)


# ==================== /new_event: мастер ====================

async def _run_wizard(answers: list[str]) -> tuple:
    state = make_fsm(1)
    await cmd_new_event(make_message(user_id=1, text="/new_event"), state)
    msg = None
    for answer in answers:
        msg = make_message(user_id=1, text=answer)
        await on_wizard_value(msg, state)
    return state, msg


async def test_wizard_collects_and_launches_sales(fresh_db):
    # прошлое событие: оплативший гость и старая афиша
    await db.ensure_user(55, "old")
    await db.set_order(55, 2, "vnd", "x", db.STATUS_CONFIRMED_ONLINE)
    await db.set_meta("announce_src_msg", "777")
    await db.set_meta("bot_closed", "1")

    answers = ["Новогодний стендап", "28.12.2026", "19:00", "18:30",
               "Bar Saigon", "-", "200к", "250к"]
    state, last = await _run_wizard(answers)
    assert await state.get_state() == Wizard.step.state
    preview = _sent_text(last.answer)
    assert "Новогодний стендап" in preview
    assert "1</b> оплативших" in preview          # предупреждение о сбросе

    call = make_callback(data="wz:launch", user_id=1)
    with patch("sheets.sync_all", new=AsyncMock(return_value=0)):
        await on_wizard_finish(call, state)

    assert config.EVENT_TITLE == "Новогодний стендап"
    assert config.EVENT_DATE == "28 декабря"
    assert config.EVENT_MAP_URL == ""
    assert config.PAYMENT_METHODS["door"]["unit"] == 250000
    assert (await db.get_registration(55))["status"] == db.STATUS_NEW   # брони сброшены
    assert await db.get_meta("announce_src_msg") == ""                 # старая афиша забыта
    assert await db.get_meta("bot_closed") == "0"                      # продажи открыты
    assert await db.get_meta("s:title") == "Новогодний стендап"        # переживёт перезапуск


async def test_wizard_dot_keeps_value_and_save_only(fresh_db):
    await db.ensure_user(56, "keep")
    await db.set_order(56, 1, "vnd", "x", db.STATUS_CONFIRMED_ONLINE)
    state, _ = await _run_wizard(["."] * 6 + ["180к", "."])
    call = make_callback(data="wz:save", user_id=1)
    await on_wizard_finish(call, state)
    assert config.EVENT_TITLE == "Тестовый концерт"                  # «.» – оставили
    assert config.PAYMENT_METHODS["vnd"]["unit"] == 180000
    assert (await db.get_registration(56))["status"] == db.STATUS_CONFIRMED_ONLINE  # не сброшено


async def test_wizard_bad_value_asks_again(fresh_db):
    state = make_fsm(1)
    await cmd_new_event(make_message(user_id=1), state)
    await on_wizard_value(make_message(user_id=1, text="Название"), state)
    msg = make_message(user_id=1, text="непонятно когда")
    await on_wizard_value(msg, state)
    assert (await state.get_data())["step"] == 1          # всё ещё шаг «Дата»
    assert "Не понял дату" in msg.answer.call_args_list[0][0][0]


async def test_wizard_cancel(fresh_db):
    state, _ = await _run_wizard(["Что-то", "/cancel"])
    assert await state.get_state() is None
    assert config.EVENT_TITLE == "Тестовый концерт"


# ==================== /preview и запуск ====================

async def test_preview_shows_auto_announce(fresh_db):
    msg = make_message(user_id=1, chat_id=-100777)
    await cmd_preview(msg, make_bot())
    texts_sent = " ".join(c[0][0] for c in msg.answer.call_args_list)
    assert config.EVENT_TITLE in texts_sent


async def test_preview_when_closed(fresh_db):
    await db.set_meta("bot_closed", "1")
    msg = make_message(user_id=1, chat_id=-100777)
    await cmd_preview(msg, make_bot())
    assert "не принимает заявки" in msg.answer.call_args_list[-1][0][0]


async def test_start_new_event_resets_winners_and_announce(fresh_db):
    await db.set_meta("raffle_winner_ids", "1,2")
    await db.set_meta("announce_file_id", "OLD")
    with patch("sheets.sync_all", new=AsyncMock(return_value=0)):
        await admin.start_new_event()
    assert await db.get_meta("raffle_winner_ids") is None
    assert await db.get_meta("announce_file_id") == ""
