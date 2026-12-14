"""Тесты на ошибки прошлой версии бота, которые исправлены в новой."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import config
import db
import scheduler
import settings
import texts
from handlers.admin import cmd_broadcast, on_broadcast_segment, _pending_broadcast
from handlers.registration import on_free_text, on_pay
from tests.conftest import make_bot, make_callback, make_message, make_state


async def test_broadcast_reply_copies_post_with_formatting(fresh_db):
    """/broadcast ответом на пост – уходит точная копия (раньше терялись ссылки)."""
    await db.ensure_user(10, "guest")
    msg = make_message(user_id=1, text="/broadcast", chat_id=-100777)
    msg.reply_to_message = MagicMock(message_id=42)
    await cmd_broadcast(msg)
    assert _pending_broadcast[1]["type"] == "copy"

    call = make_callback(data="bc:all", user_id=1, chat_id=-100777)
    call.message.edit_reply_markup = AsyncMock()
    bot = make_bot()
    bot.copy_message = AsyncMock()
    await on_broadcast_segment(call, bot)
    bot.copy_message.assert_awaited_with(10, -100777, 42)


async def test_broadcast_test_to_me_only(fresh_db):
    await db.ensure_user(10, "guest")
    _pending_broadcast[1] = {"type": "text", "text": "привет"}
    call = make_callback(data="bc:me", user_id=1, chat_id=-100777)
    call.message.edit_reply_markup = AsyncMock()
    bot = make_bot()
    await on_broadcast_segment(call, bot)
    assert [c.args[0] for c in bot.send_message.await_args_list] == [1]


async def test_old_button_of_disabled_method_is_refused(fresh_db):
    """Админ выключил рубли – старая кнопка «Рубли» в чате гостя не оформляет оплату."""
    settings.apply("price_rub", 0)
    await db.ensure_user(20, "g")
    call = make_callback(data="pay:rub", user_id=20)
    await on_pay(call, make_state(data={"qty": 1}))
    reg = await db.get_registration(20)
    assert reg["status"] == db.STATUS_NEW
    assert "недоступен" in call.message.answer.call_args[0][0]


async def test_free_text_without_food_preorder(fresh_db):
    """Предзаказ выключен – сообщение гостя не записывается как «заказ еды»."""
    settings.apply("food", False)
    await db.ensure_user(30, "g")
    await db.set_order(30, 1, "vnd", "x", db.STATUS_CONFIRMED_ONLINE)
    msg = make_message(user_id=30, text="а можно прийти позже?")
    await on_free_text(msg, make_bot())
    assert (await db.get_registration(30)).get("food_order") is None
    assert msg.answer.call_args[0][0] == texts.PAID_TEXT_HINT


def test_reminders_keyed_by_event_date():
    """Ключ «напоминание отправлено» включает дату – на новом событии сработает снова."""
    sched = MagicMock()
    sched.get_job.return_value = None
    settings.apply("date", "2099-05-10")
    with patch.object(scheduler, "_sched", sched), patch.object(scheduler, "_bot", object()):
        scheduler.schedule_reminders()
    keys = [c.kwargs["args"][1] for c in sched.add_job.call_args_list]
    assert keys == ["reminder_eve:2099-05-10", "reminder_day:2099-05-10"]


def test_past_reminders_not_scheduled():
    sched = MagicMock()
    sched.get_job.return_value = None
    settings.apply("date", "2000-01-01")
    with patch.object(scheduler, "_sched", sched), patch.object(scheduler, "_bot", object()):
        scheduler.schedule_reminders()
    sched.add_job.assert_not_called()


def test_free_event_texts_use_settings():
    settings.apply("free", True)
    settings.apply("title", "Квиз-вечер")
    reg = {"user_id": 1, "name": "А", "qty": 2, "status": "confirmed_online"}
    assert "Квиз-вечер" in texts.registered_free(reg)
    assert "Квиз-вечер" in texts.status_view(reg)
    assert config.EVENT_LOCATION in texts.registered_free(reg)


async def test_closed_bot_skips_reminder(fresh_db, monkeypatch):
    """Закрытый бот (между мероприятиями / старый после переезда) не пингует оргов."""
    monkeypatch.setattr(config, "ADMIN_GROUP_ID", -100777)
    await db.set_meta("bot_closed", "1")
    bot = make_bot()
    await scheduler.send_reminder(bot, "reminder_eve:2099-01-01", "завтра")
    bot.send_message.assert_not_awaited()


async def test_closed_bot_skips_periodic_sheet_sync(fresh_db):
    await db.set_meta("bot_closed", "1")
    with patch("sheets.sync_all", new=AsyncMock()) as sync:
        await scheduler._periodic_sync()
    sync.assert_not_awaited()
