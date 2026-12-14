"""Точка входа: инициализация бота, БД, планировщика и запуск polling."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, BotCommandScopeChat

import config
import db
import scheduler
import settings
import webapp
from handlers import admin, checkin, event_admin, registration

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("kindzadza-bot")


async def _set_commands(bot: Bot) -> None:
    # Команды для всех пользователей (личка с ботом)
    await bot.set_my_commands([
        BotCommand(command="start", description="Начать / регистрация"),
        BotCommand(command="status", description="Мой билет и статус"),
        BotCommand(command="reset", description="Сбросить регистрацию и начать заново"),
    ])

    # Команды только для админ-группы (всплывают при наборе «/»)
    if config.ADMIN_GROUP_ID:
        await bot.set_my_commands(
            [
                BotCommand(command="app", description="📱 Пульт: всё управление на одном экране"),
                BotCommand(command="event", description="Мероприятие: посмотреть и изменить"),
                BotCommand(command="new_event", description="Новое мероприятие (пошагово)"),
                BotCommand(command="stats", description="Статистика по регистрациям"),
                BotCommand(command="guests", description="Список всех гостей"),
                BotCommand(command="broadcast", description="Рассылка (ответом на пост)"),
                BotCommand(command="help", description="Все команды с описанием"),
            ],
            scope=BotCommandScopeChat(chat_id=config.ADMIN_GROUP_ID),
        )


async def main() -> None:
    for issue in config.validate():
        log.warning("Конфиг: %s", issue)
    if not config.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN не задан — заполни .env (см. .env.example).")

    await db.init_db()
    # правки мероприятия, сделанные из Telegram, применяем поверх config.py
    await settings.load_all()

    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    # admin-роутер ограничен админ-группой и подключается первым
    dp.include_router(admin.router)
    dp.include_router(event_admin.router)
    dp.include_router(checkin.router)
    dp.include_router(registration.router)

    scheduler.setup_scheduler(bot)
    await _set_commands(bot)

    # мини-апп «Пульт» (если задан WEBAPP_URL)
    panel = await webapp.start(bot)

    log.info("Бот запущен.")
    try:
        await dp.start_polling(bot)
    finally:
        if panel:
            await panel.cleanup()
        await db.close_db()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
