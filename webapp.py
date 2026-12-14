"""Мини-апп «Пульт»: веб-страница управления ботом для админ-группы.

Работает внутри того же процесса, что и бот (aiohttp, который и так есть
в aiogram). Снаружи его открывает Caddy по HTTPS (Telegram требует HTTPS).

  GET  /            – страница пульта (webapp/index.html)
  POST /api/state   – всё для экрана: мероприятие, продажи, статистика
  POST /api/save    – сохранить одно поле   {key, value}
  POST /api/action  – open | close | launch {values}

Каждый запрос несёт заголовок X-Init-Data – подписанные Telegram данные
о том, кто открыл пульт. Подпись проверяем токеном бота, а человека –
по членству в админ-группе. Посторонний с прямой ссылкой ничего не сделает.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

from aiohttp import web
from aiogram import Bot
from aiogram.utils.web_app import safe_parse_webapp_init_data

import config
import db
import segments
import settings
import texts
from handlers.admin import start_new_event
from handlers.checkin import is_staff
from handlers.event_admin import _after_change

log = logging.getLogger(__name__)

PAGE = Path(__file__).parent / "webapp" / "index.html"
BOT_KEY = web.AppKey("bot", Bot)
# Подпись Telegram действительна сутки – дальше просим переоткрыть пульт
MAX_AGE = 24 * 3600

# Разделы пульта. Реквизиты и картинки (QR, фото меню) в пульте не правим – только в чате (/event).
PANEL_SECTIONS = {"main": "🎤 Вечер", "price": "💵 Цены", "extra": "✨ Опции"}
PANEL_KEYS = [
    f.key for f in settings.FIELDS
    if f.section in PANEL_SECTIONS and f.kind not in ("photo", "code")
]


def _json_error(status: int, message: str, **extra) -> web.HTTPException:
    cls = {400: web.HTTPBadRequest, 401: web.HTTPUnauthorized, 403: web.HTTPForbidden}[status]
    return cls(text=web.json_response({"error": message, **extra}).text,
               content_type="application/json")


async def _auth(request: web.Request):
    """Кто открыл пульт. 401 – не из Telegram / подпись неверна, 403 – не орг."""
    init_data = request.headers.get("X-Init-Data", "")
    if not init_data:
        raise _json_error(401, "Открой пульт из Telegram – кнопкой в админ-группе.")
    try:
        data = safe_parse_webapp_init_data(config.BOT_TOKEN, init_data)
    except ValueError:
        raise _json_error(401, "Не удалось проверить вход. Закрой пульт и открой заново.")
    if time.time() - data.auth_date.timestamp() > MAX_AGE:
        raise _json_error(401, "Пульт открыт слишком давно. Закрой и открой заново.")
    if data.user is None:
        raise _json_error(401, "Открой пульт из Telegram – кнопкой в админ-группе.")
    if not await is_staff(request.app[BOT_KEY], data.user.id):
        raise _json_error(403, "Пульт только для команды организаторов.")
    return data.user


async def _state() -> dict:
    closed = await db.get_meta("bot_closed") == "1"
    sold_out = await segments.is_sold_out()
    by_status = await db.count_by_status()
    _, ci_guests = await db.checkin_totals()

    def st(status: str) -> dict:
        d = by_status.get(status, {"count": 0, "qty": 0})
        return {"people": d["count"], "tickets": d["qty"] or 0}

    fields = []
    for f in settings.FIELDS:
        if f.key not in PANEL_KEYS:
            continue
        fields.append({
            "key": f.key, "label": f.label, "kind": f.kind, "section": f.section,
            "hint": f.hint, "clearable": f.clearable,
            "value": settings.plain(f.key), "display": settings.display(f.key),
        })
    return {
        "event": {
            "title": settings.plain("title"),
            "date": config.EVENT_DATE,
            "time": config.EVENT_TIME,
            "location": settings.plain("location"),
        },
        "sales": {"closed": closed, "sold_out": sold_out and not closed},
        "stats": {
            "paid": st(db.STATUS_CONFIRMED_ONLINE),
            "door": st(db.STATUS_DOOR),
            "waiting": st(db.STATUS_AWAITING_CONFIRMATION),
            "arrived": ci_guests,
            "taken": await db.seats_taken(),
            "capacity": config.EVENT_CAPACITY,
        },
        "problems": settings.problems(),
        "sections": PANEL_SECTIONS,
        "fields": fields,
        "wizard": settings.WIZARD_KEYS,
        "free": config.FREE_EVENT,
    }


async def _notify(bot: Bot, text: str) -> None:
    """Пишем в группу, что изменили в пульте, – чтобы вся команда видела."""
    if not config.ADMIN_GROUP_ID:
        return
    try:
        await bot.send_message(config.ADMIN_GROUP_ID, text, disable_web_page_preview=True)
    except Exception:
        log.exception("Не удалось отправить отчёт о действии в пульте")


# ---------- обработчики ----------

async def page(request: web.Request) -> web.StreamResponse:
    return web.FileResponse(PAGE, headers={"Cache-Control": "no-store"})


async def api_state(request: web.Request) -> web.Response:
    await _auth(request)
    return web.json_response(await _state())


async def api_save(request: web.Request) -> web.Response:
    user = await _auth(request)
    body = await request.json()
    key = str(body.get("key", ""))
    if key not in PANEL_KEYS:
        raise _json_error(400, "Это поле в пульте не меняется.")
    raw = body.get("value", "")
    if isinstance(raw, bool):
        raw = "1" if raw else "0"
    try:
        value = settings.parse_value(key, text=str(raw), html_text=None)
    except settings.InputError as e:
        raise _json_error(400, str(e), key=key)
    await settings.save(key, value)
    await _after_change({key})
    await _notify(request.app[BOT_KEY], texts.panel_change_note(user, key))
    return web.json_response({"ok": True, "state": await _state()})


async def api_action(request: web.Request) -> web.Response:
    user = await _auth(request)
    body = await request.json()
    action = body.get("action")
    bot = request.app[BOT_KEY]

    if action in ("open", "close"):
        await db.set_meta("bot_closed", "1" if action == "close" else "0")
        await _notify(bot, texts.panel_sales_note(user, closed=action == "close"))
    elif action == "launch":
        raw_values = body.get("values") or {}
        parsed, errors = {}, {}
        for key in settings.WIZARD_KEYS:
            if key not in raw_values:
                continue
            try:
                parsed[key] = settings.parse_value(key, text=str(raw_values[key]), html_text=None)
            except settings.InputError as e:
                errors[key] = str(e)
        if errors:
            raise _json_error(400, "Проверь поля, отмеченные красным.", fields=errors)
        await settings.save_many(parsed)
        await start_new_event()
        await _notify(bot, texts.panel_launch_note(user))
    else:
        raise _json_error(400, "Неизвестное действие.")
    return web.json_response({"ok": True, "state": await _state()})


def create_app(bot: Bot) -> web.Application:
    app = web.Application(client_max_size=64 * 1024)
    app[BOT_KEY] = bot
    app.router.add_get("/", page)
    app.router.add_post("/api/state", api_state)
    app.router.add_post("/api/save", api_save)
    app.router.add_post("/api/action", api_action)
    return app


async def start(bot: Bot) -> web.AppRunner | None:
    """Запустить сервер пульта рядом с ботом. Ошибка запуска бота не роняет."""
    if not config.WEBAPP_URL:
        return None
    runner = web.AppRunner(create_app(bot))
    await runner.setup()
    try:
        await web.TCPSite(runner, config.WEBAPP_HOST, config.WEBAPP_PORT).start()
    except OSError:
        log.exception("Пульт не запущен: порт %s занят", config.WEBAPP_PORT)
        await runner.cleanup()
        return None
    log.info("Пульт запущен на %s:%s (%s)", config.WEBAPP_HOST, config.WEBAPP_PORT,
             config.WEBAPP_URL)
    return runner
