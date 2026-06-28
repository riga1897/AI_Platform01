-- Выполняется entrypoint Postgres при первом создании кластера (пустой том).
-- Сессия psql подключена к $POSTGRES_DB от имени $POSTGRES_USER (суперпользователь).
CREATE EXTENSION IF NOT EXISTS vector;

-- Новые БД (в т.ч. Django test_*) клонируются с template1 — расширение должно быть и там.
\connect template1
CREATE EXTENSION IF NOT EXISTS vector;
