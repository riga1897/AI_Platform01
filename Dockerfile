# =============================================================================
# EN Platform — Dockerfile
# Build:  docker compose build
# Run:    docker compose up
# =============================================================================

FROM python:3.12-slim AS web

# Системные зависимости для psycopg2-binary, установщика Node.js и curl.
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    gnupg \
 && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
 && apt-get install -y --no-install-recommends nodejs \
 && rm -rf /var/lib/apt/lists/*

# Устанавливаем Poetry.
ENV POETRY_VERSION=1.8.3
RUN curl -sSL https://install.python-poetry.org | python3 - && \
    ln -s /root/.local/bin/poetry /usr/local/bin/poetry

# Отключаем создание virtualenv: зависимости ставятся прямо в системный Python контейнера.
ENV POETRY_VIRTUALENVS_CREATE=false

WORKDIR /app

# Сначала копируем файлы зависимостей, чтобы Docker лучше кешировал слои.
COPY pyproject.toml poetry.lock ./

# Ставим только production-зависимости без dev-набора.
RUN poetry install --no-interaction --no-ansi --without dev

# Отдельно копируем зависимости frontend для кеширования npm-слоя.
COPY frontend/package.json frontend/package-lock.json ./frontend/

# Устанавливаем зависимости frontend.
RUN npm ci --prefix frontend

# Копируем остальные файлы проекта.
COPY . .

# Собираем React frontend в frontend/dist/.
RUN npm run build --prefix frontend

# Собираем статику на этапе build: Django подхватывает frontend/dist/ через STATICFILES_DIRS.
# Настоящий SECRET_KEY на этом этапе недоступен, поэтому используем временное значение.
# В runtime WhiteNoise отдает собранные файлы из /app/staticfiles.
RUN SECRET_KEY=build-time-placeholder python manage.py collectstatic \
    --noinput --settings=electronics_network.settings

# Делаем entrypoint-скрипт исполняемым.
RUN chmod +x docker-entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["./docker-entrypoint.sh"]

# =============================================================================
# Тестовый stage строится поверх production-образа и добавляет dev-зависимости
# (pytest, factory-boy, coverage и т.п.). Используется только в CI и не
# выкатывается в production. Слой кешируется Docker BuildKit между запусками,
# поэтому повторный `poetry install` внутри контейнера не замедляет каждый pipeline.
# =============================================================================
FROM web AS test

RUN poetry install --no-interaction --no-ansi
