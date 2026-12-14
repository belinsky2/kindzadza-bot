#!/usr/bin/env bash
#
# Автоматическая установка бота на сервер Ubuntu.
# Запускать ОТ root из папки бота, например:
#   cd /opt/standup-bot && bash deploy.sh
#
# Папка может быть любой – имя systemd-сервиса берётся из имени папки
# (/opt/standup-bot → сервис standup-bot). Так на одном сервере спокойно
# живут несколько ботов, каждый со своим .env и своей базой.
#
# Скрипт ставит зависимости, создаёт виртуальное окружение,
# проверяет конфиг и регистрирует systemd-сервис.
# Безопасно запускать повторно (например, после обновления кода).

set -e  # выходить при первой же ошибке

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE="$(basename "$APP_DIR")"

echo "=================================================="
echo "  УСТАНОВКА БОТА: $SERVICE ($APP_DIR)"
echo "=================================================="

cd "$APP_DIR"

# 1. Системные пакеты
echo ""
echo "[1/6] Устанавливаю системные пакеты..."
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip git

# 2. Виртуальное окружение
echo "[2/6] Создаю виртуальное окружение..."
if [ ! -d ".venv" ]; then
    python3 -m venv .venv
fi

# 3. Зависимости Python
echo "[3/6] Устанавливаю зависимости Python..."
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements.txt

# 4. Проверка .env
echo "[4/6] Проверяю конфигурацию..."
if [ ! -f ".env" ]; then
    echo ""
    echo "  ❌ Файл .env не найден!"
    echo "     Выполни: cp .env.example .env && nano .env"
    echo "     Заполни значения и запусти deploy.sh снова."
    exit 1
fi
.venv/bin/python check_config.py || true

# 5. systemd-сервис
echo ""
echo "[5/6] Регистрирую сервис автозапуска..."
cat > "/etc/systemd/system/${SERVICE}.service" <<UNIT
[Unit]
Description=Telegram bot ${SERVICE}
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=${APP_DIR}
ExecStart=${APP_DIR}/.venv/bin/python ${APP_DIR}/main.py
Restart=always
RestartSec=5
StartLimitIntervalSec=60
StartLimitBurst=5

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable "$SERVICE"

# 6. Запуск / перезапуск
echo "[6/6] Запускаю бота..."
systemctl restart "$SERVICE"
sleep 2

echo ""
echo "=================================================="
systemctl --no-pager status "$SERVICE" | head -n 6 || true
echo "=================================================="
echo ""
echo "  ✅ Готово! Бот запущен и будет стартовать сам после перезагрузки."
echo ""
echo "  Полезные команды:"
echo "    journalctl -u $SERVICE -f      # смотреть логи в реальном времени"
echo "    systemctl restart $SERVICE     # перезапустить"
echo "    systemctl stop $SERVICE        # остановить"
echo "    systemctl status $SERVICE      # статус"
echo ""
