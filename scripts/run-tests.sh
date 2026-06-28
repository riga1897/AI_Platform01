#!/usr/bin/env bash
# =============================================================================
# Retail Network — полный прогон тестов кусками (chunks)
#
# Проблема: полный pytest занимает ~100 сек и рискует попасть в таймаут агента.
# Решение: изолированные куски, каждый < 35 сек, с timeout 40 обёрткой.
#
# Использование:
#   bash scripts/run-tests.sh            # полный прогон всех кусков
#   bash scripts/run-tests.sh --chunk 3  # только кусок № 3
#
# Добавление нового тест-файла:
#   Добавьте его в нужный CHUNK-блок ниже. Правило: один кусок < 35 сек.
#   Если кусок начинает превышать 35 сек — разбейте его, переложив часть
#   в соседний кусок или создав новый CHUNKn=(...) / CHUNKn_LABEL — количество
#   чанков определяется автоматически, никакие другие места не нужно обновлять.
#
# Коды выхода:
#   0 — все куски прошли
#   1 — один или несколько кусков упали или превысили таймаут (exit 124)
# =============================================================================

CHUNK_TIMEOUT=40
FAILED=0
PASSED=0

# --------------------------------------------------------------------------
# Единственный источник истины — массивы чанков
# Записи, оканчивающиеся на '/', трактуются как каталоги (покрываются целиком).
# Остальные записи — явные пути к файлам.
# --------------------------------------------------------------------------
CHUNK1=(
    tests/
    network/tests/test_models.py
    network/tests/test_serializers.py
    network/tests/test_permissions.py
    network/tests/test_admin.py
    network/tests/test_schemas.py
    network/tests/test_schema.py
    network/tests/test_utils.py
    network/tests/test_management.py
    network/tests/test_flush_expired_tokens.py
    network/tests/test_sentry_init.py
)
CHUNK1_LABEL="tests/ + network/models/serializers/admin/utils/sentry/openapi  ~28 сек  180 тестов"

CHUNK2=(
    network/tests/test_views.py
    network/tests/test_views_catalog.py
    network/tests/test_views_network.py
    network/tests/test_idempotency.py
    network/tests/test_analytics.py
    network/tests/test_franchise_forecast.py
)
CHUNK2_LABEL="network/views: catalog, nodes, idempotency, analytics, franchise_forecast  ~35 сек"

CHUNK3=(
    network/tests/test_views_orders.py
    network/tests/test_views_warehouse.py
    network/tests/test_shop.py
    network/tests/test_employee_workspace.py
)
CHUNK3_LABEL="network/views: orders, warehouse, shop, employee_workspace  ~35 сек  ~143 тестов"

CHUNK4=(
    network/tests/test_oauth.py
    network/tests/test_organization.py
    network/tests/test_org_members.py
    network/tests/test_me_views.py
    network/tests/test_health_views.py
    network/tests/test_docs_auth.py
    network/tests/test_task_monitoring.py
    network/tests/test_task_health_view.py
    network/tests/test_b2b_invite_stats.py
)
CHUNK4_LABEL="network/oauth, organization, members, me, health, docs_auth, task_monitoring, b2b_invite_stats  ~30 сек  ~170 тестов"

CHUNK5=(
    network/tests/test_2fa.py
    network/tests/test_2fa_login.py
    network/tests/test_login_audit.py
    network/tests/test_session_limit.py
    network/tests/test_auth_throttles.py
    network/tests/test_password_change_alert.py
)
CHUNK5_LABEL="network/2fa, login_audit, session_limit, auth_throttles, password_change_alert  ~30 сек  ~73 тестов"

CHUNK6=(
    data_sync/
    network/tests/test_wishlist.py
    network/tests/test_wishlist_target_price.py
)
CHUNK6_LABEL="data_sync/, wishlist, wishlist_target_price  ~28 сек  135 тестов"

CHUNK7=(
    ai_assistant/tests/test_provider_status.py
    ai_assistant/tests/test_ai_status.py
    ai_assistant/tests/test_views.py
    ai_assistant/tests/test_models.py
    ai_assistant/tests/test_b2b_ai_shop_access.py
    ai_assistant/tests/test_generate_product_description.py
    ai_assistant/tests/test_bulk_generate_product_descriptions.py
    ai_assistant/tests/test_reindex_document.py
    ai_assistant/tests/test_reindex_all_documents.py
    ai_assistant/tests/test_catalog_suggestions.py
    ai_assistant/tests/test_product_embeddings.py
    ai_assistant/tests/test_chat_routing.py
)
CHUNK7_LABEL="ai_assistant/ (часть 1): provider_status, ai_status, views, routing, catalog, bulk_generate  ~30 сек"

CHUNK10=(
    ai_assistant/tests/test_chat.py
    ai_assistant/tests/test_chat_sessions.py
    ai_assistant/tests/test_providers.py
    ai_assistant/tests/test_embedding_providers.py
    ai_assistant/tests/test_rag_modules.py
    ai_assistant/tests/test_rag_security_and_views.py
    ai_assistant/tests/test_agent_pipeline.py
    ai_assistant/tests/test_agent_views.py
    ai_assistant/tests/test_migrate_embedding_dim.py
    ai_assistant/tests/test_embedding_dim_checks.py
    ai_assistant/tests/test_stale_pipelines.py
)
CHUNK10_LABEL="ai_assistant/ (часть 2): chat, providers, rag, agent, embeddings, stale_pipelines  ~35 сек"

CHUNK8=(
    network/tests/test_rfq.py
    network/tests/test_hierarchy.py
    network/tests/test_ai_b2b.py
    network/tests/test_b2b_portal_no_org.py
    network/tests/test_b2b_clients.py
    network/tests/test_tier_history.py
)
CHUNK8_LABEL="network/rfq, hierarchy, ai_b2b, b2b_portal_no_org, b2b_clients, tier_history  ~35 сек"

CHUNK9=(
    marketplace_hub/tests/test_clients.py
    marketplace_hub/tests/test_services.py
    marketplace_hub/tests/test_views.py
    marketplace_hub/tests/test_commands.py
    marketplace_hub/tests/test_admin.py
)
CHUNK9_LABEL="marketplace_hub/ — клиенты, сервисы, вьюхи, команды, admin  ~20 сек"

# --------------------------------------------------------------------------
# Автоматически вычисляем количество чанков по наличию массивов CHUNK1, CHUNK2 …
# Добавление нового CHUNKn=(...) — единственное необходимое изменение.
# CHUNKn_LABEL необязателен; при его отсутствии используется заголовок по умолчанию.
# --------------------------------------------------------------------------
CHUNK_COUNT=0
for _n in $(seq 1 100); do
    declare -p "CHUNK${_n}" &>/dev/null || break
    CHUNK_COUNT=$_n
done
unset _n

# --------------------------------------------------------------------------
# Производные списки, используемые функциями проверки.
# Формируются автоматически из массивов чанков — не редактировать вручную.
# --------------------------------------------------------------------------
CHUNK_DIRS=()   # каталоги (без завершающего слэша)
CHUNK_FILES=()  # явные пути к файлам

for _n in $(seq 1 $CHUNK_COUNT); do
    _arr="CHUNK${_n}[@]"
    for _entry in "${!_arr}"; do
        if [[ "$_entry" == */ ]]; then
            CHUNK_DIRS+=("${_entry%/}")
        else
            CHUNK_FILES+=("$_entry")
        fi
    done
done
unset _n _arr _entry

# --------------------------------------------------------------------------
run_chunk() {
    local num="$1"
    local label="$2"
    shift 2

    echo ""
    echo "━━━ Chunk $num: $label"

    local exit_code=0
    if timeout "$CHUNK_TIMEOUT" poetry run python -m pytest "$@" --tb=short -q; then
        echo "✓  Chunk $num passed"
        PASSED=$((PASSED + 1))
    else
        exit_code=$?
        if [[ "$exit_code" -eq 124 ]]; then
            echo "✗  Chunk $num TIMEOUT (> ${CHUNK_TIMEOUT}s) — разбейте этот кусок"
        else
            echo "✗  Chunk $num FAILED (exit $exit_code)"
        fi
        FAILED=$((FAILED + 1))
    fi
}

# --------------------------------------------------------------------------
# Разбор аргументов
# --------------------------------------------------------------------------
ONLY_CHUNK=""
if [[ "${1:-}" == "--chunk" && -n "${2:-}" ]]; then
    ONLY_CHUNK="$2"
    if [[ ! "$ONLY_CHUNK" =~ ^[0-9]+$ ]] || (( ONLY_CHUNK < 1 || ONLY_CHUNK > CHUNK_COUNT )); then
        echo "Ошибка: --chunk должен быть числом от 1 до $CHUNK_COUNT (получено: '$ONLY_CHUNK')"
        exit 1
    fi
fi

# --------------------------------------------------------------------------
# Куски
# --------------------------------------------------------------------------
do_chunk() {
    local num="$1"
    if [[ -z "$ONLY_CHUNK" || "$ONLY_CHUNK" == "$num" ]]; then
        local _arr="CHUNK${num}[@]"
        local _label_var="CHUNK${num}_LABEL"
        local _label="${!_label_var:-"Chunk $num"}"
        run_chunk "$num" "$_label" "${!_arr}"
    fi
}

for n in $(seq 1 $CHUNK_COUNT); do
    do_chunk "$n"
done

# --------------------------------------------------------------------------
# Проверка покрытия тест-файлов
# --------------------------------------------------------------------------
check_uncovered_tests() {
    local uncovered=()

    while IFS= read -r -d '' filepath; do
        local rel="${filepath#./}"

        local in_dir=0
        for dir in "${CHUNK_DIRS[@]}"; do
            if [[ "$rel" == "$dir/"* || "$rel" == "$dir" ]]; then
                in_dir=1
                break
            fi
        done
        [[ "$in_dir" -eq 1 ]] && continue

        local in_files=0
        for f in "${CHUNK_FILES[@]}"; do
            if [[ "$rel" == "$f" ]]; then
                in_files=1
                break
            fi
        done
        [[ "$in_files" -eq 1 ]] && continue

        uncovered+=("$rel")
    done < <(find . -name "test_*.py" \
        -not -path "*/__pycache__/*" \
        -not -path "./.pythonlibs/*" \
        -not -path "./.venv/*" \
        -not -path "./venv/*" \
        -print0 | sort -z)

    if [[ "${#uncovered[@]}" -gt 0 ]]; then
        echo ""
        echo "⚠  ПРЕДУПРЕЖДЕНИЕ: следующие тест-файлы не включены ни в один чанк"
        echo "   и не будут запущены при полном прогоне run-tests.sh:"
        for f in "${uncovered[@]}"; do
            echo "     $f"
        done
        echo "   Добавьте их в нужный CHUNK-блок в scripts/run-tests.sh."
    fi
}

check_uncovered_tests

# --------------------------------------------------------------------------
# Проверка устаревших записей в чанках
# --------------------------------------------------------------------------
check_stale_chunk_entries() {
    local stale=()

    for path in "${CHUNK_FILES[@]}"; do
        if [[ ! -f "$path" ]]; then
            stale+=("$path")
        fi
    done

    if [[ "${#stale[@]}" -gt 0 ]]; then
        echo ""
        echo "⚠  ПРЕДУПРЕЖДЕНИЕ: следующие пути указаны в чанках, но файлы не существуют"
        echo "   и pytest молча пропустит их:"
        for f in "${stale[@]}"; do
            echo "     $f"
        done
        echo "   Удалите или исправьте эти записи в scripts/run-tests.sh."
    fi
}

check_stale_chunk_entries

# --------------------------------------------------------------------------
# Итог
# --------------------------------------------------------------------------
echo ""
echo "══════════════════════════════════════════"
echo "Итог: ${PASSED} кусков прошли, ${FAILED} упали"
echo "══════════════════════════════════════════"

if [[ "$FAILED" -gt 0 ]]; then
    exit 1
fi
