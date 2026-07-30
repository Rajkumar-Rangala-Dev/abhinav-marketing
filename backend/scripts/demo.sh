#!/usr/bin/env bash
# End-to-end demo of the FreshVeg order lifecycle against a running server.
#
#   Terminal 1:  npm run seed && npm run start:prod
#   Terminal 2:  bash scripts/demo.sh
#
# Walks: serviceability -> storefront -> cart -> checkout (pre-auth + FEFO
# reservation) -> pick -> pack with ACTUAL weights (reconciliation + capture +
# refund) -> assign rider -> dispatch -> deliver.
set -euo pipefail

BASE="${BASE:-http://localhost:3000}"
IDS="$(dirname "$0")/../prisma/.seed-ids.json"

if [ ! -f "$IDS" ]; then
  echo "Missing $IDS — run 'npm run seed' first." >&2
  exit 1
fi

jqf() { python3 -c "import sys,json;print(json.load(open('$IDS'))$1)"; }

USER_ID="$(jqf "['userId']")"
ADDRESS_ID="$(jqf "['addressId']")"
ZONE_ID="$(jqf "['zoneId']")"
TOMATO="$(jqf "['products']['Tomato']")"
ONION="$(jqf "['products']['Onion']")"

hdr=(-H "Content-Type: application/json" -H "x-user-id: $USER_ID")
say() { printf "\n\033[1;32m== %s ==\033[0m\n" "$1"; }
pp() { python3 -m json.tool; }

say "1) Serviceability — inside the Vizag zone (MVP Colony)"
curl -s "$BASE/serviceability/check?lat=17.74&lng=83.335" | pp

say "1b) Serviceability — Vijayawada (outside 20 km)"
curl -s "$BASE/serviceability/check?lat=16.5&lng=80.6" | pp

say "2) Storefront (first 2 products)"
curl -s "$BASE/zones/$ZONE_ID/storefront" \
  | python3 -c "import sys,json;d=json.load(sys.stdin);print(json.dumps(d['products'][:2],indent=2))"

say "3) Add 2kg Tomato + 1kg Onion to cart (above the min order value)"
CART=$(curl -s -X POST "$BASE/cart/items" "${hdr[@]}" \
  -d "{\"zoneId\":\"$ZONE_ID\",\"productId\":\"$TOMATO\",\"requestedQty\":2000}")
CART_ID=$(echo "$CART" | python3 -c "import sys,json;print(json.load(sys.stdin)['id'])")
curl -s -X POST "$BASE/cart/items" "${hdr[@]}" \
  -d "{\"zoneId\":\"$ZONE_ID\",\"productId\":\"$ONION\",\"requestedQty\":1000}" | pp

say "4) Checkout (UPI) — pre-authorizes estimate + buffer, reserves stock (FEFO)"
ORDER=$(curl -s -X POST "$BASE/orders/checkout" "${hdr[@]}" \
  -d "{\"cartId\":\"$CART_ID\",\"addressId\":\"$ADDRESS_ID\",\"paymentMethod\":\"upi\"}")
ORDER_ID=$(echo "$ORDER" | python3 -c "import sys,json;print(json.load(sys.stdin)['id'])")
echo "$ORDER" | python3 -c "import sys,json;d=json.load(sys.stdin);print(json.dumps({'id':d['id'],'status':d['status'],'estimatedTotal':d['estimatedTotal'],'payment':d['payment']},indent=2))"

say "5) Picker starts picking"
curl -s -X POST "$BASE/fulfillment/orders/$ORDER_ID/start-picking" | \
  python3 -c "import sys,json;print(json.load(sys.stdin)['status'])"

say "6) Pack ACTUAL weights: tomato 1960g, onion 980g -> reconcile + settle"
curl -s -X POST "$BASE/fulfillment/orders/$ORDER_ID/pack" "${hdr[@]}" \
  -d "{\"lines\":[{\"productId\":\"$TOMATO\",\"packedQty\":1960},{\"productId\":\"$ONION\",\"packedQty\":980}]}" \
  | python3 -c "import sys,json;d=json.load(sys.stdin);print(json.dumps({'status':d['status'],'estimatedTotal':d['estimatedTotal'],'finalTotal':d['finalTotal'],'payment':d['payment']},indent=2))"

say "7) Assign nearest rider"
curl -s -X POST "$BASE/delivery/orders/$ORDER_ID/assign" | pp

say "8) Dispatch (out for delivery)"
curl -s -X POST "$BASE/delivery/orders/$ORDER_ID/dispatch" | \
  python3 -c "import sys,json;print(json.load(sys.stdin)['status'])"

say "9) Deliver with OTP"
OTP=$(curl -s "$BASE/orders/$ORDER_ID" | python3 -c "import sys,json;print(json.load(sys.stdin)['delivery']['otp'])")
curl -s -X POST "$BASE/delivery/orders/$ORDER_ID/deliver" "${hdr[@]}" -d "{\"otp\":\"$OTP\"}" | \
  python3 -c "import sys,json;print(json.load(sys.stdin)['status'])"

say "10) Final order — status + event trail"
curl -s "$BASE/orders/$ORDER_ID" | python3 -c "
import sys,json
d=json.load(sys.stdin)
print('status      :', d['status'])
print('estimated   : Rs', d['estimatedTotal']/100)
print('final       : Rs', d['finalTotal']/100)
print('captured    : Rs', d['payment']['capturedAmount']/100)
print('refunds     :', [r['amount']/100 for r in d['payment']['refunds']])
print('event trail :')
for e in d['events']:
    print('   -', e['type'])
"
