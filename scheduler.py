"""APScheduler: синхронизация с таблицей и напоминания оргам перед мероприятием."""
from __future__ import annotations

import logging
import os
from datetime import datetime

from aiogram import Bot
from aiogram.types import FSInputFile
from apscheduler.schedulers.asyncio import AsyncIOScheduler

import broadcast
import config
import db
import segments
import sheets
import texts

# Ключ meta-записи для пересылки отзывов в админ-группу
FEEDBACK_META_KEY = "feedback_active"

log = logging.getLogger(__name__)


# ---------- Ежедневный пост ----------

async def _send_post_to(bot: Bot, uid: int, post: dict, scarcity: str | None) -> None:
    caption = post["caption"] or ""
    fp = post["file_path"]
    if fp:
        photo = FSInputFile(fp) if os.path.exists(fp) else fp  # путь или file_id
        await bot.send_photo(uid, photo, caption=caption)
    else:
        await bot.send_message(uid, caption, disable_web_page_preview=True)


async def publish_next_post(bot: Bot) -> dict | None:
    """Публикует следующий неопубликованный пост всем пользователям. None — если очередь пуста."""
    post = await db.get_next_post()
    if not post:
        log.info("Очередь постов пуста — ежедневная рассылка пропущена.")
        return None
    scarcity = await segments.scarcity_line()
    uids = await db.list_all_user_ids()

    async def send_one(b: Bot, uid: int) -> None:
        await _send_post_to(b, uid, post, scarcity)

    sent, failed = await broadcast.broadcast(bot, uids, send_one)
    await db.mark_post_published(post["id"])
    log.info("Пост #%s разослан: отправлено=%s, ошибок=%s", post["id"], sent, failed)
    return {"post": post, "sent": sent, "failed": failed}


# ---------- Напоминания оргам ----------
# Гостям бот сам ничего не шлёт. В заданное время он лишь пингует админ-группу
# («пора напомнить гостям»), а рассылку орги делают вручную через /broadcast.

async def send_reminder(bot: Bot, key: str, when_label: str) -> None:
    if not config.ADMIN_GROUP_ID:
        return
    # бот закрыт (между мероприятиями / старый бот после переезда) – не напоминаем
    if await db.get_meta("bot_closed") == "1":
        log.info("Бот закрыт – напоминание оргам %s пропущено.", key)
        return
    if await db.is_broadcast_sent(key):
        log.info("Напоминание оргам %s уже отправлено — пропуск.", key)
        return
    # немного статистики, чтобы оргам сразу был понятен объём рассылки
    by_status = await db.count_by_status()
    paid = by_status.get(db.STATUS_CONFIRMED_ONLINE, {"count": 0})["count"]
    total_users = len(await db.list_all_user_ids())
    try:
        await bot.send_message(
            config.ADMIN_GROUP_ID,
            texts.admin_reminder_nudge(when_label, paid, total_users),
            disable_web_page_preview=True,
        )
    except Exception:
        log.exception("Не удалось отправить напоминание оргам в админ-группу")
    await db.mark_broadcast_sent(key)
    log.info("Напоминание оргам %s отправлено.", key)


def _parse_dt(value: str) -> datetime | None:
    try:
        dt = datetime.strptime(value, "%Y-%m-%d %H:%M")
        return dt.replace(tzinfo=config.TZ)
    except (ValueError, TypeError):
        log.warning("Не удалось разобрать дату напоминания: %r", value)
        return None


async def _periodic_sync() -> None:
    """Полная перезапись Google-таблицы раз в 30 минут (страховочная синхронизация).

    Закрытый бот не пишет фоном: иначе старый бот после переезда затирал бы
    лист нового мероприятия в общей таблице.
    """
    if await db.get_meta("bot_closed") == "1":
        return
    regs = await db.get_all_registrations(include_new=True)
    result = await sheets.sync_all(regs)
    if result >= 0:
        log.debug("Авто-синхронизация Google Sheets: %s строк.", result)
    else:
        log.warning("Авто-синхронизация Google Sheets не удалась (Sheets отключены или ошибка).")


async def send_feedback_request(bot: Bot) -> None:
    """Рассылает запрос обратной связи всем оплатившим онлайн и включает пересылку ответов."""
    await db.set_meta(FEEDBACK_META_KEY, "1")
    uids = await db.list_user_ids_by_statuses((db.STATUS_CONFIRMED_ONLINE,))

    async def send_one(b: Bot, uid: int) -> None:
        await b.send_message(uid, texts.FEEDBACK_REQUEST)

    sent, failed = await broadcast.broadcast(bot, uids, send_one)
    log.info("Запрос обратной связи разослан: отправлено=%s, ошибок=%s", sent, failed)


# Планировщик и бот запоминаем, чтобы перепланировать напоминания,
# когда админ меняет дату мероприятия прямо из Telegram.
_sched: AsyncIOScheduler | None = None
_bot: Bot | None = None


def schedule_reminders() -> None:
    """(Пере)поставить напоминания оргам под текущую дату мероприятия.

    Ключ «уже отправлено» включает дату события – поэтому на каждом новом
    мероприятии напоминания срабатывают заново (раньше ключ был общий
    и после первого концерта напоминания больше не приходили).
    """
    if _sched is None or _bot is None:
        return
    now = datetime.now(config.TZ)
    iso = config.EVENT_DATE_ISO
    for job_id, when_str, label in (
        ("reminder_eve", config.REMINDER_EVE, "завтра"),
        ("reminder_day", config.REMINDER_DAY, "сегодня"),
    ):
        if _sched.get_job(job_id):
            _sched.remove_job(job_id)
        run_date = _parse_dt(when_str)
        if run_date and run_date > now:
            _sched.add_job(send_reminder, "date", run_date=run_date,
                           args=[_bot, f"{job_id}:{iso}", label], id=job_id,
                           misfire_grace_time=3600)


def setup_scheduler(bot: Bot) -> AsyncIOScheduler:
    global _sched, _bot
    sched = AsyncIOScheduler(timezone=config.TZ)
    _sched, _bot = sched, bot

    # периодическая синхронизация с Google Sheets
    sched.add_job(_periodic_sync, "interval", minutes=30, id="sheets_sync")

    sched.start()
    schedule_reminders()
    log.info("Планировщик запущен (TZ=%s).", config.TZ_NAME)
    return sched
