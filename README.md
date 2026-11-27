# DEV CRM — Production-Ready Full-Stack Web Application

[![DEV CRM CI](https://github.com/your-username/devops-project/actions/workflows/ci.yml/badge.svg)](https://github.com/your-username/devops-project/actions/workflows/ci.yml)
[![Coverage](https://img.shields.io/badge/coverage-93%25-brightgreen)](https://github.com)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![Security: bandit](https://img.shields.io/badge/security-bandit-yellow.svg)](https://github.com/PyCQA/bandit)

Курсовой проект по теме: **«Разработка системы автоматической сборки и тестирования программного продукта на основе GitHub Actions»**.

---

## 🚀 Технологический стек

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, PyJWT, `pwdlib[argon2]`, HTTPX
- **Database:** PostgreSQL 16 (production / Docker / CI), SQLite (быстрый локальный dev-режим)
- **Frontend:** Jinja2 Templates, HTML5, CSS3 (минималистичный дизайн в стиле Linear / Vercel Dashboard), Vanilla JS (Fetch API, мультиязычность `RU/KZ/EN`, Dark/Light mode)
- **Quality & Security:** Ruff (Linter & Formatter), Bandit (SAST), pip-audit (CVE сканирование зависимостей), Pytest + Pytest-Cov (покрытие > 90%)
- **DevOps & Containers:** Docker (non-root `appuser`), Docker Compose, GitHub Actions CI/CD Pipeline

---

## ⚡ Быстрый локальный старт (SQLite + Dev Server)

```bash
# 1. Активация виртуального окружения и установка зависимостей
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Запуск приложения (автоматически создаст БД и демо-данные)
python run.py
```

При запуске `python run.py`:
- Автоматически инициализируются таблицы и связи;
- Создаётся администратор: **`admin@devcrm.local`** / **`admin123`**;
- Заполняются реалистичные демо-клиенты, лиды, сделки и задачи;
- Uvicorn сервер запускается на `http://localhost:8000`.

---

## 🧪 Запуск проверок качества, тестов и безопасности

Все проверки автоматизированы и соответствуют требованиям курсовой работы:

```bash
# 1. Линтер и проверка форматирования (Ruff)
python run.py lint
# или напрямую:
ruff check .
ruff format --check .

# 2. Проверка безопасности кода (Bandit SAST и pip-audit)
bandit -r app
pip-audit

# 3. Миграции Alembic (проверка на отсутствие расхождений со схемой моделей)
alembic upgrade head
alembic check

# 4. Модульные и интеграционные тесты с измерением покрытия (порог >= 75%)
pytest -v --cov=app --cov-report=term-missing --cov-fail-under=75
```

---

## 🐳 Запуск через Docker Compose (Dev / Staging)

Включает связанные контейнеры PostgreSQL 16 и FastAPI веб-сервис с авто-применением миграций:

```bash
cp .env.example .env
docker compose up --build -d
```

- Веб-приложение: `http://localhost:8000`
- API документация (Swagger): `http://localhost:8000/api/docs`
- Healthcheck: `http://localhost:8000/health`

---

## 🌐 Руководство по продакшн-деплою на Ubuntu VPS

### 1. Подготовка сервера (Ubuntu 22.04 / 24.04 LTS)
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y curl git ufw nginx certbot python3-certbot-nginx

# Установка Docker и Docker Compose V2
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER
newgrp docker
```

---

## 🤖 Интеграция с Telegram-ботом

DEV CRM включает встроенную поддержку двусторонней интеграции с Telegram:
- **Уведомления:** о создании новых лидов, переходе сделок в статус `Won`, автоматических задачах и просроченных делах;
- **Команды бота:**
  - `/start` или `/help` — меню и справочная информация;
  - `/stats` — мгновенная сводка KPI (клиенты, активные лиды, выручка, просроченные задачи);
  - `/lead Имя | Телефон | Название` — быстрое добавление лида и создание карточки клиента прямо из чата;
  - Произвольные сообщения — автоматическая регистрация входящей заявки как нового лида;
  - **Inline-кнопки:** «Взять в работу» (`lead_progress`) и «В сделку» (`lead_convert`).

### Запуск Telegram Long-Polling:
```bash
python run.py tg_poll
# или
python run.py telegram_poll
```

---

## ⚙️ CI/CD Pipeline (GitHub Actions)

В файле [`.github/workflows/ci.yml`](.github/workflows/ci.yml) настроен автоматический пайплайн:
1. **Lint & Code Style:** проверка `ruff check .` и `ruff format --check .`.
2. **Security Scan:** запуск `bandit -r app` и `pip-audit`.
3. **Database Integrity:** поднятие контейнера `postgres:16-alpine`, запуск `alembic upgrade head` и проверка `alembic check` на отсутствие расхождений.
4. **Automated Testing & Coverage:** запуск `pytest` с генерацией JUnit XML отчётов и проверкой покрытия `--cov-fail-under=75`.
5. **Artifacts Upload:** выгрузка отчетов о прохождении тестов.
6. **Docker Build:** проверка сборки production-ready Docker-образа.

### Необходимые переменные окружения для CI:
- `SECRET_KEY`: секретный ключ для генерации JWT (например, `ci-test-secret-key`);
- `DATABASE_URL`: строка подключения к БД (для CI используется PostgreSQL service container: `postgresql+psycopg://crm_user:crm_password@localhost:5432/dev_crm_test`);
- `TEST_DATABASE_URL`: тестовая БД для запуска pytest.

---

## 📌 Основные эндпоинты API

| Метод | Эндпоинт | Описание |
|---|---|---|
| `POST` | `/api/auth/register` | Регистрация нового менеджера |
| `POST` | `/api/auth/login` | Вход и получение JWT-токена |
| `GET` | `/api/auth/me` | Данные текущего пользователя и его роль (`admin` / `manager`) |
| `GET` | `/api/dashboard/stats` | Сводка KPI, выручки, конверсии и воронки продаж |
| `GET` | `/api/dashboard/telegram-summary` | Ручная отправка утренней сводки в Telegram |
| `GET` | `/api/clients/export` | Экспорт клиентов в CSV (UTF-8 BOM для Excel) |
| `GET/POST` | `/api/clients` | Список и создание клиентов (RBAC фильтрация, поиск, теги) |
| `GET/POST` | `/api/leads` | Список и создание лидов (+ алерт в Telegram) |
| `POST` | `/api/leads/{id}/convert` | Атомарная конвертация лида в сделку с переносом тегов/заметок |
| `GET/POST` | `/api/deals` | Список и создание сделок (фильтрация по статусу, тегам, сортировка) |
| `PUT/PATCH`| `/api/deals/{id}` | Обновление сделки (роботы автоматизации + валидация стадий) |
| `GET` | `/api/deals/export` | Экспорт сделок в CSV |
| `GET/POST` | `/api/{entity_type}/{id}/comments` | Ручные комментарии менеджеров (клиенты, лиды, сделки) |
| `GET/POST` | `/api/tasks` | Список задач (фильтры: сегодня, просроченные, завершённые) |
| `PATCH` | `/api/tasks/{id}/toggle` | Быстрое переключение статуса выполнения задачи |
| `GET` | `/api/tasks/export` | Экспорт задач в CSV |
| `GET` | `/api/history/{type}/{id}` | Аудит-лог истории изменений статусов, конверсий и роботов |
| `POST` | `/api/telegram/webhook` | Webhook для Telegram Bot API |
| `GET` | `/health` | Healthcheck для Docker, Nginx и мониторинга |

### 2. Клонирование репозитория и настройка переменных
```bash
git clone https://github.com/your-username/devops-project.git /opt/devcrm
cd /opt/devcrm

cp .env.example .env
nano .env
```
> **Важно:** Задайте надежные `POSTGRES_PASSWORD`, сгенерируйте `SECRET_KEY` (`openssl rand -hex 32`) и укажите `APP_ENV=production`. В production-режиме эндпоинты `/api/docs` и `/api/redoc` автоматически отключаются для безопасности.

### 3. Запуск продакшн-стека через Docker Compose
```bash
docker compose -f docker-compose.prod.yml up -d --build
```
В `docker-compose.prod.yml` порт `8000` привязан строго к `127.0.0.1:8000`, исключая прямой доступ к бэкенду из внешнего интернета в обход Nginx.

### 4. Настройка Nginx Reverse Proxy
Создайте конфигурацию виртуального хоста `/etc/nginx/sites-available/devcrm`:
```nginx
server {
    server_name your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    client_max_body_size 20M;
}
```

Активируйте сайт и проверьте Nginx:
```bash
sudo ln -s /etc/nginx/sites-available/devcrm /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### 5. Выпуск бесплатного SSL-сертификата (Let's Encrypt)
```bash
sudo certbot --nginx -d your-domain.com
```

### 6. Настройка фаервола UFW
```bash
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw enable
```

---

## ⚙️ CI/CD Pipeline (GitHub Actions)

В файле [`.github/workflows/ci.yml`](.github/workflows/ci.yml) настроен автоматический пайплайн:
1. **Lint & Code Style:** проверка `ruff check` и `ruff format --check`.
2. **Security Scan:** запуск `bandit -r app` и `pip-audit`.
3. **Database Integrity:** поднятие контейнера `postgres:16-alpine`, запуск `alembic upgrade head` и проверка `alembic check` на отсутствие расхождений.
4. **Automated Testing & Coverage:** запуск `pytest` с генерацией JUnit XML отчётов и проверкой покрытия `--cov-fail-under=75`.
5. **Artifacts Upload:** выгрузка отчетов о прохождении тестов.
6. **Docker Build:** проверка сборки production-ready Docker-образа.

---

## 📌 Основные эндпоинты API

| Метод | Эндпоинт | Описание |
|---|---|---|
| `POST` | `/api/auth/register` | Регистрация нового менеджера |
| `POST` | `/api/auth/login` | Вход и получение JWT-токена |
| `GET` | `/api/auth/me` | Данные текущего пользователя и его роль (`admin` / `manager`) |
| `GET` | `/api/dashboard/stats` | Сводка KPI, выручки, конверсии и воронки продаж |
| `GET` | `/api/clients/export` | Экспорт клиентов в CSV (UTF-8 BOM для Excel) |
| `GET/POST` | `/api/clients` | Список и создание клиентов (RBAC фильтрация) |
| `GET/POST` | `/api/leads` | Список и создание лидов (+ отправка алерта в Telegram) |
| `POST` | `/api/leads/{id}/convert` | Атомарная конвертация лида в сделку |
| `GET/POST` | `/api/deals` | Список и создание сделок |
| `PUT/PATCH`| `/api/deals/{id}` | Обновление сделки (алерт в Telegram при статусе `Won`) |
| `GET/POST` | `/api/tasks` | Список задач (фильтры: сегодня, просроченные, завершённые) |
| `PATCH` | `/api/tasks/{id}/toggle` | Быстрое переключение статуса выполнения задачи |
| `GET` | `/api/tasks/export` | Экспорт задач в CSV |
| `GET` | `/api/history/{type}/{id}` | Аудит-лог истории изменений статусов и конверсий |
| `GET` | `/health` | Healthcheck для Docker, Nginx и мониторинга |
