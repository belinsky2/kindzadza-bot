"""Управление мероприятием прямо из админ-группы – с телефона, без кода и SSH.

  /event      – карточка мероприятия: разделы → поле → ответить новым значением
  /new_event  – пошаговый мастер: название, дата, время, место, цены → запуск
  /set        – быстрая правка одной строкой: /set price_vnd 150к
  /preview    – как новые гости видят бота на /start
  /cancel     – выйти из ввода

Ввод значений идёт ответом на сообщение бота (ForceReply): так бот получает
ответ даже при включённом режиме приватности в группе.
"""
from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, ForceReply, Message

import config
import db
import keyboards as kb
import scheduler
import segments
import settings
import sheets
import texts
from handlers.admin import start_new_event

log = logging.getLogger(__name__)
router = Router()

# Только админ-группа
router.message.filter(F.chat.id == config.ADMIN_GROUP_ID)
router.callback_query.filter(F.message.chat.id == config.ADMIN_GROUP_ID)


class EditSetting(StatesGroup):
    value = State()


class Wizard(StatesGroup):
    step = State()


def _force_reply(key: str) -> ForceReply:
    hint = settings.BY_KEY[key].hint[:64] if key in settings.BY_KEY else ""
    return ForceReply(selective=True, input_field_placeholder=hint or None)


async def _after_change(keys) -> None:
    """Побочные эффекты правок: новая дата → новые листы таблицы и напоминания."""
    if "date" in keys:
        sheets.reset_cache()
        scheduler.schedule_reminders()


async def _home_parts() -> tuple[str, object]:
    closed = await db.get_meta("bot_closed") == "1"
    sold_out = await db.get_meta("sold_out_override") == "1"
    taken = await db.seats_taken()
    text = texts.event_card(
        texts.event_status_line(closed, sold_out), taken, settings.problems()
    )
    return text, kb.event_home_kb(closed)


# ---------- /event: карточка и разделы ----------

@router.message(Command("event"))
async def cmd_event(message: Message) -> None:
    text, markup = await _home_parts()
    await message.answer(text, reply_markup=markup, disable_web_page_preview=True)


@router.callback_query(F.data.startswith("ev:"))
async def on_event_button(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    parts = call.data.split(":")
    action = parts[1]

    if action == "home":
        text, markup = await _home_parts()
        await _edit(call, text, markup)
    elif action == "sec":
        section = parts[2]
        await _edit(call, texts.event_section(section), kb.event_section_kb(section))
    elif action == "f":
        key = parts[2]
        f = settings.BY_KEY.get(key)
        if f is None:
            await call.answer("Поле не найдено", show_alert=True)
            return
        if f.kind == "bool":
            # переключатели – одним нажатием, без ввода
            await settings.save(key, not settings.get(key))
            await _after_change({key})
            await call.answer(texts.edit_saved(key).replace("<b>", "").replace("</b>", ""))
            await _edit(call, texts.event_section(f.section), kb.event_section_kb(f.section))
            return
        await state.set_state(EditSetting.value)
        await state.update_data(key=key)
        await call.message.answer(
            texts.edit_prompt(call.from_user, key), reply_markup=_force_reply(key),
            disable_web_page_preview=True,
        )
    elif action in ("open", "close"):
        await db.set_meta("bot_closed", "1" if action == "close" else "0")
        await call.answer("Продажи закрыты 🔒" if action == "close" else "Продажи открыты 🟢")
        text, markup = await _home_parts()
        await _edit(call, text, markup)
        return
    elif action == "preview":
        await _send_preview(call.message, bot)
    elif action == "new":
        await _wizard_start(call.message, state, call.from_user)
    await call.answer()


async def _drop_buttons(call: CallbackQuery) -> None:
    """Убрать кнопки под сообщением (если оно старше 48 ч – Telegram не даст, и ладно)."""
    try:
        await call.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass


async def _edit(call: CallbackQuery, text: str, markup) -> None:
    try:
        await call.message.edit_text(text, reply_markup=markup, disable_web_page_preview=True)
    except Exception:
        # сообщение не изменилось или слишком старое – пришлём новое
        await call.message.answer(text, reply_markup=markup, disable_web_page_preview=True)


# ---------- /app: кнопка пульта ----------

@router.message(Command("app"))
async def cmd_app(message: Message) -> None:
    link = config.webapp_link()
    if not (config.WEBAPP_URL and link):
        await message.answer(texts.APP_NOT_CONFIGURED)
        return
    await message.answer(texts.APP_MESSAGE, reply_markup=kb.app_kb(link))


# ---------- /cancel ----------

@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(texts.EDIT_CANCELLED)


def _parse_from_message(key: str, message: Message):
    text = message.text or message.caption or ""
    html_text = None
    if message.text:
        html_text = message.html_text
    photo = message.photo[-1].file_id if message.photo else None
    return settings.parse_value(key, text=text, html_text=html_text, photo_file_id=photo)


# ---------- ввод значения поля ----------

@router.message(EditSetting.value)
async def on_edit_value(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    key = data.get("key")
    raw = (message.text or "").strip()
    if not key or raw.lower() in {"отмена", "cancel"} or raw.startswith("/"):
        await state.clear()
        await message.answer(texts.EDIT_CANCELLED)
        return
    try:
        value = _parse_from_message(key, message)
    except settings.InputError as e:
        await message.answer(
            texts.edit_error(message.from_user, key, str(e)),
            reply_markup=_force_reply(key), disable_web_page_preview=True,
        )
        return
    await settings.save(key, value)
    await _after_change({key})
    await state.clear()
    section = settings.BY_KEY[key].section
    await message.answer(
        texts.edit_saved(key) + "\n\n" + texts.event_section(section),
        reply_markup=kb.event_section_kb(section), disable_web_page_preview=True,
    )


# ---------- /set поле значение ----------

@router.message(Command("set"))
async def cmd_set(message: Message, command: CommandObject) -> None:
    args = (command.args or "").strip()
    if not args:
        await message.answer(texts.set_usage(), disable_web_page_preview=True)
        return
    key, _, rest = args.partition(" ")
    key = key.strip().lower()
    if key not in settings.BY_KEY:
        await message.answer(texts.set_unknown(key))
        return
    reply = message.reply_to_message
    photo = reply.photo[-1].file_id if reply and reply.photo else None
    try:
        value = settings.parse_value(key, text=rest, html_text=None, photo_file_id=photo)
    except settings.InputError as e:
        await message.answer(f"⚠️ {e}")
        return
    await settings.save(key, value)
    await _after_change({key})
    await message.answer(texts.edit_saved(key), disable_web_page_preview=True)


# ---------- /preview ----------

@router.message(Command("preview"))
async def cmd_preview(message: Message, bot: Bot) -> None:
    await _send_preview(message, bot)


async def _send_preview(message: Message, bot: Bot) -> None:
    await message.answer(texts.PREVIEW_NOTE)
    if await db.get_meta("bot_closed") == "1":
        await message.answer(texts.greeting_closed(), disable_web_page_preview=True)
        return
    if await segments.is_sold_out():
        await message.answer(texts.greeting_sold_out(), disable_web_page_preview=True)
        return
    src_chat = await db.get_meta("announce_src_chat")
    src_msg = await db.get_meta("announce_src_msg")
    if src_chat and src_msg:
        try:
            await bot.copy_message(message.chat.id, int(src_chat), int(src_msg))
            return
        except Exception:
            log.info("Сохранённая афиша недоступна – показываю автоматический анонс")
    await message.answer(texts.greeting_announce(), disable_web_page_preview=True)


# ---------- /new_event: пошаговый мастер ----------

@router.message(Command("new_event"))
async def cmd_new_event(message: Message, state: FSMContext) -> None:
    await _wizard_start(message, state, message.from_user)


async def _wizard_start(message: Message, state: FSMContext, user) -> None:
    values = {k: settings.get(k) for k in settings.WIZARD_KEYS}
    await state.set_state(Wizard.step)
    await state.update_data(step=0, values=values)
    await _wizard_ask(message, user, 0, values)


async def _wizard_ask(message: Message, user, step: int, values: dict) -> None:
    key = settings.WIZARD_KEYS[step]
    await message.answer(
        texts.wizard_prompt(user, step + 1, key, values[key]),
        reply_markup=_force_reply(key), disable_web_page_preview=True,
    )


@router.message(Wizard.step)
async def on_wizard_value(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    step = data.get("step", 0)
    values = dict(data.get("values") or {})
    key = settings.WIZARD_KEYS[step]
    raw = (message.text or "").strip()
    if raw.lower() in {"отмена", "cancel"} or raw.startswith("/"):
        await state.clear()
        await message.answer(texts.EDIT_CANCELLED)
        return
    if raw not in {".", "…"}:
        try:
            values[key] = _parse_from_message(key, message)
        except settings.InputError as e:
            await message.answer(f"⚠️ {e}")
            await _wizard_ask(message, message.from_user, step, values)
            return
    step += 1
    if step < len(settings.WIZARD_KEYS):
        await state.update_data(step=step, values=values)
        await _wizard_ask(message, message.from_user, step, values)
        return
    # все шаги пройдены – показываем итог и кнопки запуска
    await state.update_data(step=step, values=values)
    by_status = await db.count_by_status()
    paid_now = by_status.get(db.STATUS_CONFIRMED_ONLINE, {"count": 0})["count"]
    await message.answer(
        texts.wizard_preview(values, paid_now),
        reply_markup=kb.wizard_finish_kb(), disable_web_page_preview=True,
    )


@router.callback_query(F.data.startswith("wz:"))
async def on_wizard_finish(call: CallbackQuery, state: FSMContext) -> None:
    action = call.data.split(":", 1)[1]
    data = await state.get_data()
    values = data.get("values")
    if action == "cancel" or not values:
        await state.clear()
        await call.answer("Отменено" if action == "cancel" else "Мастер устарел – начни /new_event",
                          show_alert=action != "cancel")
        await _drop_buttons(call)
        return
    await settings.save_many(values)
    await state.clear()
    await _drop_buttons(call)
    if action == "launch":
        await start_new_event()
        await call.answer("Продажи открыты 🚀")
        await call.message.answer(texts.event_launched(), disable_web_page_preview=True)
    else:
        await _after_change(set(values))
        await call.answer("Сохранено 💾")
        await call.message.answer(texts.event_saved())
