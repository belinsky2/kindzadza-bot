"""Тесты мини-аппа «Пульт» (webapp.py): вход по подписи Telegram, доступ, правки."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import urlencode
from unittest.mock import AsyncMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

import config
import db
import texts
import webapp
from handlers.event_admin import cmd_app
from tests.conftest import make_message

TOKEN = "123456:TESTTOKEN"
ADMIN, STRANGER = 111, 999


def init_data(user_id: int = ADMIN, token: str = TOKEN, age: int = 0) -> str:
    """initData так же, как его подписывает Telegram."""
    fields = {
        "auth_date": str(int(time.time()) - age),
        "query_id": "AAA",
        "user": json.dumps({"id": user_id, "first_name": "Арам", "username": "aram"}),
    }
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


@pytest.fixture
async def client(fresh_db, monkeypatch):
    monkeypatch.setattr(config, "BOT_TOKEN", TOKEN)
    monkeypatch.setattr(config, "ADMIN_IDS", {ADMIN})
    monkeypatch.setattr(config, "ADMIN_GROUP_ID", -100777)
    bot = AsyncMock()
    # посторонний – не участник админ-группы
    member = AsyncMock()
    member.status = "left"
    bot.get_chat_member = AsyncMock(return_value=member)
    c = TestClient(TestServer(webapp.create_app(bot)))
    await c.start_server()
    c.bot = bot
    yield c
    await c.close()


async def post(client, path, body=None, init=None):
    headers = {"X-Init-Data": init_data() if init is None else init}
    return await client.post(path, json=body or {}, headers=headers)


# ==================== вход ====================

async def test_page_is_served(client):
    r = await client.get("/")
    assert r.status == 200
    assert "Пульт" in await r.text()


async def test_no_init_data_is_rejected(client):
    r = await post(client, "/api/state", init="")
    assert r.status == 401


async def test_forged_signature_is_rejected(client):
    r = await post(client, "/api/state", init=init_data(token="999:WRONG"))
    assert r.status == 401


async def test_old_signature_is_rejected(client):
    r = await post(client, "/api/state", init=init_data(age=3 * 24 * 3600))
    assert r.status == 401


async def test_stranger_gets_forbidden(client):
    r = await post(client, "/api/state", init=init_data(STRANGER))
    assert r.status == 403
    assert "организаторов" in (await r.json())["error"]


# ==================== состояние ====================

async def test_state_for_admin(client):
    await db.ensure_user(5, "g")
    await db.set_order(5, 3, "vnd", "x", db.STATUS_CONFIRMED_ONLINE)
    r = await post(client, "/api/state")
    assert r.status == 200
    data = await r.json()
    keys = {f["key"] for f in data["fields"]}
    assert "price_vnd" in keys and "date" in keys
    # реквизиты и картинки в пульте не правятся
    assert not keys & {"req_vnd", "qr_vnd", "menu_photo"}
    assert data["stats"]["paid"] == {"people": 1, "tickets": 3}
    assert data["event"]["title"] == config.EVENT_TITLE


# ==================== сохранение поля ====================

async def test_save_price(client):
    r = await post(client, "/api/save", {"key": "price_vnd", "value": "175000"})
    assert r.status == 200
    assert config.PAYMENT_METHODS["vnd"]["unit"] == 175000
    assert await db.get_meta("s:price_vnd") == "175000"
    # команда в группе видит, что поменяли
    note = client.bot.send_message.await_args.args[1]
    assert "175 000 ₫" in note


async def test_save_bool_switch(client):
    r = await post(client, "/api/save", {"key": "raffle", "value": False})
    assert r.status == 200
    assert config.RAFFLE_ENABLED is False


async def test_save_bad_value_explains(client):
    r = await post(client, "/api/save", {"key": "map", "value": "не ссылка"})
    assert r.status == 400
    assert "https://" in (await r.json())["error"]


async def test_requisites_not_editable_from_panel(client):
    r = await post(client, "/api/save", {"key": "req_vnd", "value": "чужой счёт"})
    assert r.status == 400
    assert config.REQUISITES["vnd"] != "чужой счёт"


async def test_plain_text_is_escaped(client):
    """«&» и «<» в названии не ломают сообщения бота (Telegram HTML)."""
    await post(client, "/api/save", {"key": "title", "value": "Rock & <Roll>"})
    assert config.EVENT_TITLE == "Rock &amp; &lt;Roll&gt;"
    data = await (await post(client, "/api/state")).json()
    assert data["event"]["title"] == "Rock & <Roll>"     # в пульте – как набрали


# ==================== действия ====================

async def test_close_and_open_sales(client):
    await post(client, "/api/action", {"action": "close"})
    assert await db.get_meta("bot_closed") == "1"
    await post(client, "/api/action", {"action": "open"})
    assert await db.get_meta("bot_closed") == "0"


async def test_launch_new_event(client, monkeypatch):
    monkeypatch.setattr("sheets.sync_all", AsyncMock(return_value=0))
    await db.ensure_user(7, "old")
    await db.set_order(7, 2, "vnd", "x", db.STATUS_CONFIRMED_ONLINE)
    r = await post(client, "/api/action", {"action": "launch", "values": {
        "title": "Новогодний стендап", "date": "2026-12-28", "time": "19:00",
        "doors": "18:30", "location": "Bar", "map": "", "price_vnd": "200000",
        "price_door": "250000",
    }})
    assert r.status == 200
    assert config.EVENT_DATE == "28 декабря"
    assert config.EVENT_MAP_URL == ""
    assert (await db.get_registration(7))["status"] == db.STATUS_NEW


async def test_launch_with_errors_changes_nothing(client):
    r = await post(client, "/api/action", {"action": "launch", "values": {
        "title": "X", "date": "когда-нибудь", "time": "99:99",
    }})
    assert r.status == 400
    fields = (await r.json())["fields"]
    assert set(fields) == {"date", "time"}
    assert config.EVENT_TITLE == "Тестовый концерт"


# ==================== запуск и кнопка в группе ====================

async def test_server_not_started_without_url(monkeypatch):
    monkeypatch.setattr(config, "WEBAPP_URL", "")
    assert await webapp.start(AsyncMock()) is None


async def test_app_command_not_configured(monkeypatch):
    monkeypatch.setattr(config, "WEBAPP_URL", "")
    msg = make_message(user_id=1)
    await cmd_app(msg)
    assert msg.answer.call_args.args[0] == texts.APP_NOT_CONFIGURED


async def test_app_command_sends_button(monkeypatch):
    monkeypatch.setattr(config, "WEBAPP_URL", "https://panel.example")
    monkeypatch.setattr(config, "BOT_USERNAME", "standup_bot")
    msg = make_message(user_id=1)
    await cmd_app(msg)
    markup = msg.answer.call_args.kwargs["reply_markup"]
    assert markup.inline_keyboard[0][0].url == "https://t.me/standup_bot?startapp=panel"
