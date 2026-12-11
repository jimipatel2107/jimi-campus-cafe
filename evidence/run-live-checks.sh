#!/usr/bin/env bash
# Campus Cafe live API checks (rows P-01 to P-12 in docs/test-matrix.md).
#
# Safe to run any time:
#   - needs no secrets
#   - creates no orders and sends no emails (every POST is invalid on purpose)
#
# Optional P-10: export the Function key in THIS terminal only, never in a file:
#   export CAMPUS_CAFE_FUNCTION_KEY='...'
#   ./evidence/run-live-checks.sh
#   unset CAMPUS_CAFE_FUNCTION_KEY
#
# Usage: bash evidence/run-live-checks.sh

API="https://campuscafe-api-2107-cqatb2erb9eph3hq.canadacentral-01.azurewebsites.net/api"
FAKE_ID="ZZZZZZZZ"
PASS=0
FAIL=0

check() {
    # check <id> <expected status> <description> <curl args...>
    local id="$1" expected="$2" desc="$3"
    shift 3
    local body status
    body=$(mktemp)
    status=$(curl -s -m 30 -o "$body" -w '%{http_code}' "$@")
    if [ "$status" = "$expected" ]; then
        printf 'PASS  %-5s %-48s expected %s got %s\n' "$id" "$desc" "$expected" "$status"
        PASS=$((PASS + 1))
    else
        printf 'FAIL  %-5s %-48s expected %s got %s\n' "$id" "$desc" "$expected" "$status"
        FAIL=$((FAIL + 1))
    fi
    printf '      body: %s\n' "$(head -c 160 "$body" | tr '\n' ' ')"
    rm -f "$body"
}

JSON=(-H 'Content-Type: application/json')

echo "Campus Cafe live API checks  $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo "API: $API"
echo

check P-01 200 "Health check"                       "$API/health"
check P-02 404 "Unknown order ID"                   "$API/orders/$FAKE_ID"
check P-03 401 "List orders without key"            "$API/orders"
check P-04 401 "Update status without key"          -X POST "${JSON[@]}" -d '{"status":"Preparing"}' "$API/orders/$FAKE_ID/status"
check P-05 401 "Update status with wrong key"       -X POST "${JSON[@]}" -H 'x-functions-key: wrong' -d '{"status":"Preparing"}' "$API/orders/$FAKE_ID/status"
check P-06 400 "Create order with empty cart"       -X POST "${JSON[@]}" -d '{"customer_name":"Test","customer_email":"test@example.com","items":[]}' "$API/orders"
check P-07 400 "Create order with invalid email"    -X POST "${JSON[@]}" -d '{"customer_name":"Test","customer_email":"notanemail","items":[{"name":"Coffee","price":3,"quantity":1}]}' "$API/orders"
check P-08 400 "Create order with negative price"   -X POST "${JSON[@]}" -d '{"customer_name":"Test","customer_email":"test@example.com","items":[{"name":"Coffee","price":-4,"quantity":1}]}' "$API/orders"
check P-09 400 "Create order with non-JSON body"    -X POST "${JSON[@]}" -d 'hello' "$API/orders"
check P-11 400 "Create order with item not on menu" -X POST "${JSON[@]}" -d '{"customer_name":"Test","customer_email":"test@example.com","items":[{"name":"Latte","quantity":1}]}' "$API/orders"
check P-12 400 "Create order with a cheaper price"  -X POST "${JSON[@]}" -d '{"customer_name":"Test","customer_email":"test@example.com","items":[{"name":"Pizza","price":0.01,"quantity":10}]}' "$API/orders"

if [ -n "${CAMPUS_CAFE_FUNCTION_KEY:-}" ]; then
    check P-10 403 "List orders with key but no staff role" -H "x-functions-key: ${CAMPUS_CAFE_FUNCTION_KEY}" "$API/orders"
else
    echo "SKIP  P-10  (set CAMPUS_CAFE_FUNCTION_KEY to run the key-without-role check)"
fi

echo
echo "Result: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
