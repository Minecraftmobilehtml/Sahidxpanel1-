import os
import time
from pathlib import Path
from typing import Any, Dict

from aiohttp import web

import Main as bot_core


WEB_DIR = Path(__file__).resolve().parent


def _cors_headers() -> Dict[str, str]:
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Headers": "Content-Type, X-User-Id, X-Admin-Key",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    }


@web.middleware
async def cors_middleware(request: web.Request, handler):
    if request.method == "OPTIONS":
        return web.Response(status=204, headers=_cors_headers())
    resp = await handler(request)
    resp.headers.update(_cors_headers())
    return resp


def _is_admin(request: web.Request) -> bool:
    key = (request.headers.get("X-Admin-Key") or "").strip()
    expected = os.getenv("ADMIN_WEB_KEY", str(bot_core.CFG.admin_id))
    return key == expected


async def serve_index(_request: web.Request) -> web.FileResponse:
    return web.FileResponse(WEB_DIR / "index.html")


async def serve_admin(_request: web.Request) -> web.FileResponse:
    return web.FileResponse(WEB_DIR / "admin.html")


async def customer_bootstrap(request: web.Request) -> web.Response:
    try:
        user_id = int(request.query.get("user_id", "0"))
    except ValueError:
        return web.json_response({"error": "Invalid user_id"}, status=400)
    if user_id <= 0:
        return web.json_response({"error": "user_id required"}, status=400)

    bot_core.ensure_user_exists(user_id, None, None)
    user = bot_core.db_query("SELECT * FROM users WHERE user_id=?", (user_id,), fetchone=True, commit=False)
    prods = bot_core.db_query("SELECT * FROM products WHERE is_active=1 ORDER BY category, price_inr", fetchall=True, commit=False) or []
    orders = bot_core.db_query("SELECT id, product_name AS product, price_paid AS paid, delivered_key AS key, purchase_date AS date FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 20", (user_id,), fetchall=True, commit=False) or []
    txns = bot_core.db_query("SELECT order_id AS id, amount_inr AS amount, status, timestamp FROM transactions WHERE user_id=? ORDER BY timestamp DESC LIMIT 10", (user_id,), fetchall=True, commit=False) or []
    tickets = bot_core.db_query("SELECT id, message, status, created_at FROM tickets WHERE user_id=? ORDER BY id DESC LIMIT 10", (user_id,), fetchall=True, commit=False) or []
    paytm_upi, _ = bot_core.get_paytm_creds()

    return web.json_response(
        {
            "user": dict(user),
            "paytm_upi": paytm_upi,
            "products": [
                {
                    "id": p["id"],
                    "category": p["category"],
                    "panel": p["panel_name"],
                    "name": p["name"],
                    "price": bot_core.safe_float(p["price_inr"]),
                    "resellerPrice": bot_core.safe_float(p["reseller_price"]),
                    "limit": p["device_limit"],
                    "prefix": p["key_prefix"] if "key_prefix" in p.keys() else "KEY",
                    "autoGen": bool(p["auto_gen"]) if "auto_gen" in p.keys() else False,
                }
                for p in prods
            ],
            "orders": [dict(o) for o in orders],
            "transactions": [dict(t) for t in txns],
            "tickets": [dict(t) for t in tickets],
        }
    )


async def customer_buy(request: web.Request) -> web.Response:
    data = await request.json()
    user_id = int(data["user_id"])
    prod_id = int(data["product_id"])
    prod = bot_core.db_query("SELECT * FROM products WHERE id=? AND is_active=1", (prod_id,), fetchone=True, commit=False)
    user = bot_core.db_query("SELECT balance, is_reseller, is_vip FROM users WHERE user_id=?", (user_id,), fetchone=True, commit=False)
    if not prod or not user:
        return web.json_response({"error": "Product or user not found"}, status=404)

    normal_price = bot_core.safe_float(prod["price_inr"])
    reseller_price = bot_core.safe_float(prod["reseller_price"])
    final_price = bot_core.calculate_user_price(normal_price, reseller_price, bool(user["is_reseller"]), bool(user["is_vip"]))
    if bot_core.safe_float(user["balance"]) < final_price:
        return web.json_response({"error": f"Insufficient balance! Need {bot_core.fmt_curr(final_price)}"}, status=400)

    api_pid = (prod["api_product_id"] or "").strip()
    api_dur = (prod["api_duration"] or "").strip()
    is_auto = bool(prod["auto_gen"]) if "auto_gen" in prod.keys() else False
    prefix = (prod["key_prefix"] or "KEY") if "key_prefix" in prod.keys() else "KEY"
    api_key_delivered = ""

    if api_pid:
        ok, res = await bot_core.aryan_buy(api_pid, api_dur, 1)
        if not ok:
            return web.json_response({"error": str(res)}, status=502)
        api_key_delivered = res

    now_str = time.strftime("%Y-%m-%d %H:%M:%S")
    product_full = f"{prod['category']} - {prod['panel_name']} ({prod['name']})"
    savings = max(0.0, normal_price - final_price)

    with bot_core.db_transaction() as conn:
        fresh = conn.execute("SELECT balance FROM users WHERE user_id=?", (user_id,)).fetchone()
        if not fresh or bot_core.safe_float(fresh["balance"]) < final_price:
            return web.json_response({"error": "Insufficient balance"}, status=400)
        if api_key_delivered:
            delivered_key = api_key_delivered
        elif is_auto:
            delivered_key = bot_core.generate_unique_key_in_tx(conn, prefix)
            conn.execute("INSERT INTO product_keys (product_id, key_text, is_used) VALUES (?, ?, 1)", (prod_id, delivered_key))
        else:
            krow = conn.execute("SELECT id, key_text FROM product_keys WHERE product_id=? AND is_used=0 LIMIT 1", (prod_id,)).fetchone()
            if not krow:
                return web.json_response({"error": "Out of stock"}, status=400)
            delivered_key = krow["key_text"]
            conn.execute("UPDATE product_keys SET is_used=1 WHERE id=?", (krow["id"],))
            conn.execute("UPDATE products SET stock=(SELECT COUNT(*) FROM product_keys WHERE product_id=? AND is_used=0) WHERE id=?", (prod_id, prod_id))
        conn.execute("UPDATE users SET balance=balance-?, spent=spent+?, orders_count=orders_count+1, total_saved=total_saved+? WHERE user_id=?", (final_price, final_price, savings, user_id))
        conn.execute("INSERT INTO orders (user_id, product_name, price_paid, delivered_key, purchase_date) VALUES (?, ?, ?, ?, ?)", (user_id, product_full, final_price, delivered_key, now_str))

    return web.json_response({"order": {"product": product_full, "paid": final_price, "key": delivered_key, "date": now_str}})


async def customer_deposit_create(request: web.Request) -> web.Response:
    data = await request.json()
    user_id = int(data["user_id"])
    amount = float(data["amount"])
    gateway = str(data.get("gateway", "razorpay"))
    now = int(time.time())

    if gateway == "paytm":
        upi_id, _ = bot_core.get_paytm_creds()
        order_id = f"PAYTM_{user_id}_{now}"
        bot_core.db_query("INSERT OR REPLACE INTO transactions (order_id, user_id, amount_inr, status, timestamp, upi_id, expires_at) VALUES (?, ?, ?, 'pending', ?, ?, ?)", (order_id, user_id, amount, now, upi_id, now + 1800))
        return web.json_response({"order_id": order_id, "amount": amount, "upi_id": upi_id})

    if gateway == "vc":
        _, upi_id, _ = bot_core.get_vc_creds()
        order_id = bot_core.generate_vc_order_id()
        bot_core.db_query("INSERT OR REPLACE INTO transactions (order_id, user_id, amount_inr, status, timestamp, upi_id, expires_at) VALUES (?, ?, ?, 'pending', ?, ?, ?)", (order_id, user_id, amount, now, upi_id, now + 900))
        return web.json_response({"order_id": order_id, "amount": amount, "upi_id": upi_id})

    res = await bot_core.create_razorpay_order(user_id, amount, cards_only=(gateway == "cards"))
    if "_local_error" in res:
        return web.json_response({"error": res["_local_error"]}, status=502)
    order_id = res["id"]
    checkout_url = res["short_url"]
    bot_core.db_query("INSERT OR REPLACE INTO transactions (order_id, user_id, amount_inr, status, timestamp, expires_at, checkout_url) VALUES (?, ?, ?, 'pending', ?, ?, ?)", (order_id, user_id, amount, now, int(res.get("expire_by") or now + 960), checkout_url))
    return web.json_response({"order_id": order_id, "amount": amount, "checkout_url": checkout_url})


async def customer_deposit_verify(request: web.Request) -> web.Response:
    data = await request.json()
    order_id = str(data["order_id"])
    txn = bot_core.db_query("SELECT * FROM transactions WHERE order_id=?", (order_id,), fetchone=True, commit=False)
    if not txn:
        return web.json_response({"error": "Order not found"}, status=404)
    if txn["status"] == "paid":
        return web.json_response({"status": "paid", "amount": bot_core.safe_float(txn["amount_inr"])})

    if order_id.startswith("ORD"):
        st, gw_data, _ = await bot_core.verify_vc_payment(order_id, bot_core.safe_float(txn["amount_inr"]))
        if st == "success":
            bot_core.credit_if_unpaid(order_id, txn["user_id"], bot_core.safe_float(txn["amount_inr"]), str(gw_data.get("utr") or order_id))
            return web.json_response({"status": "paid", "amount": bot_core.safe_float(txn["amount_inr"])})
        return web.json_response({"status": st})

    rp_res = await bot_core.verify_razorpay_payment(order_id)
    st, gw_data, _ = bot_core.parse_rp_status(rp_res)
    if st == "success":
        amt = round(bot_core.safe_float(gw_data.get("amount_paid") or gw_data.get("amount")) / 100.0, 2) or bot_core.safe_float(txn["amount_inr"])
        bot_core.credit_if_unpaid(order_id, txn["user_id"], amt, order_id)
        return web.json_response({"status": "paid", "amount": amt})
    return web.json_response({"status": st})


async def customer_paytm_utr(request: web.Request) -> web.Response:
    data = await request.json()
    order_id = str(data["order_id"])
    utr = str(data["utr"]).strip()
    bot_core.db_query("UPDATE transactions SET status='pending_review', utr=? WHERE order_id=?", (utr, order_id))
    return web.json_response({"ok": True})


async def customer_redeem(request: web.Request) -> web.Response:
    data = await request.json()
    user_id = int(data["user_id"])
    code = str(data["code"]).strip().upper()
    with bot_core.db_transaction() as conn:
        if conn.execute("SELECT 1 FROM redeemed WHERE user_id=? AND code=?", (user_id, code)).fetchone():
            return web.json_response({"error": "Already redeemed"}, status=400)
        c = conn.execute("SELECT amount, uses_left FROM coupons WHERE code=?", (code,)).fetchone()
        if not c or c["uses_left"] <= 0:
            return web.json_response({"error": "Invalid or expired code"}, status=400)
        amt = bot_core.safe_float(c["amount"])
        conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (amt, user_id))
        conn.execute("UPDATE coupons SET uses_left=uses_left-1 WHERE code=?", (code,))
        conn.execute("INSERT INTO redeemed (user_id, code) VALUES (?, ?)", (user_id, code))
    return web.json_response({"amount": amt})


async def customer_ticket(request: web.Request) -> web.Response:
    data = await request.json()
    bot_core.db_query("INSERT INTO tickets (user_id, message, created_at) VALUES (?, ?, ?)", (int(data["user_id"]), str(data["message"]), time.strftime("%Y-%m-%d %H:%M:%S")))
    return web.json_response({"ok": True})


async def admin_bootstrap(request: web.Request) -> web.Response:
    if not _is_admin(request):
        return web.json_response({"error": "Unauthorized"}, status=401)
    stats = bot_core.db_query("SELECT (SELECT COUNT(*) FROM users) AS total_users, (SELECT COUNT(*) FROM users WHERE is_reseller=1) AS total_resellers, (SELECT COUNT(*) FROM users WHERE is_vip=1) AS total_vip, (SELECT COALESCE(SUM(spent),0) FROM users) AS total_revenue", fetchone=True, commit=False)
    utrs = bot_core.db_query("SELECT order_id, user_id, amount_inr, utr FROM transactions WHERE status='pending_review' ORDER BY timestamp DESC", fetchall=True, commit=False) or []
    prods = bot_core.db_query("SELECT * FROM products ORDER BY id DESC", fetchall=True, commit=False) or []
    users = bot_core.db_query("SELECT user_id, first_name, username, balance, is_vip, is_reseller, is_banned FROM users ORDER BY user_id DESC LIMIT 50", fetchall=True, commit=False) or []
    tickets = bot_core.db_query("SELECT id, user_id, message, status FROM tickets WHERE status='Open' ORDER BY id DESC", fetchall=True, commit=False) or []
    return web.json_response({
        "stats": dict(stats),
        "pending_utrs": [dict(x) for x in utrs],
        "products": [{"id": p["id"], "category": p["category"], "panel": p["panel_name"], "name": p["name"], "price": p["price_inr"], "resellerPrice": p["reseller_price"], "autoGen": bool(p["auto_gen"]) if "auto_gen" in p.keys() else False, "prefix": p["key_prefix"] if "key_prefix" in p.keys() else "KEY", "isActive": bool(p["is_active"])} for p in prods],
        "users": [dict(u) for u in users],
        "tickets": [dict(t) for t in tickets],
    })


async def admin_paytm_approve(request: web.Request) -> web.Response:
    if not _is_admin(request):
        return web.json_response({"error": "Unauthorized"}, status=401)
    data = await request.json()
    order_id = str(data["order_id"])
    txn = bot_core.db_query("SELECT user_id, amount_inr, utr FROM transactions WHERE order_id=?", (order_id,), fetchone=True, commit=False)
    if not txn:
        return web.json_response({"error": "Not found"}, status=404)
    ok = bot_core.credit_if_unpaid(order_id, txn["user_id"], bot_core.safe_float(txn["amount_inr"]), str(txn["utr"] or order_id))
    return web.json_response({"ok": ok})


async def admin_paytm_reject(request: web.Request) -> web.Response:
    if not _is_admin(request):
        return web.json_response({"error": "Unauthorized"}, status=401)
    data = await request.json()
    bot_core.db_query("UPDATE transactions SET status='rejected' WHERE order_id=?", (str(data["order_id"]),))
    return web.json_response({"ok": True})


async def admin_add_product(request: web.Request) -> web.Response:
    if not _is_admin(request):
        return web.json_response({"error": "Unauthorized"}, status=401)
    d = await request.json()
    bot_core.db_query("INSERT INTO products (category, panel_name, name, price_inr, reseller_price, stock, auto_gen, key_prefix) VALUES (?, ?, ?, ?, ?, 999, 1, ?)", (d["category"], d["panel"], d["name"], float(d["price"]), float(d.get("reseller_price", 0)), str(d.get("prefix", "KEY")).upper()))
    return web.json_response({"ok": True})


async def admin_coupons_create(request: web.Request) -> web.Response:
    if not _is_admin(request):
        return web.json_response({"error": "Unauthorized"}, status=401)
    d = await request.json()
    bot_core.db_query("INSERT OR REPLACE INTO coupons (code, amount, uses_left) VALUES (?, ?, ?)", (str(d["code"]).upper(), float(d["amount"]), int(d.get("uses", 50))))
    return web.json_response({"ok": True})


async def admin_user_balance(request: web.Request) -> web.Response:
    if not _is_admin(request):
        return web.json_response({"error": "Unauthorized"}, status=401)
    d = await request.json()
    bot_core.db_query("UPDATE users SET balance=MAX(0, balance+?) WHERE user_id=?", (float(d["delta"]), int(d["user_id"])))
    return web.json_response({"ok": True})


async def admin_user_ban(request: web.Request) -> web.Response:
    if not _is_admin(request):
        return web.json_response({"error": "Unauthorized"}, status=401)
    d = await request.json()
    uid = int(d["user_id"])
    row = bot_core.db_query("SELECT is_banned FROM users WHERE user_id=?", (uid,), fetchone=True, commit=False)
    bot_core.db_query("UPDATE users SET is_banned=? WHERE user_id=?", (0 if row and row["is_banned"] else 1, uid))
    return web.json_response({"ok": True})


async def admin_ticket_close(request: web.Request) -> web.Response:
    if not _is_admin(request):
        return web.json_response({"error": "Unauthorized"}, status=401)
    d = await request.json()
    bot_core.db_query("UPDATE tickets SET status='Closed' WHERE id=?", (int(d["ticket_id"]),))
    return web.json_response({"ok": True})


async def admin_settings(request: web.Request) -> web.Response:
    if not _is_admin(request):
        return web.json_response({"error": "Unauthorized"}, status=401)
    d = await request.json()
    for k in ("paytm_upi_id", "vc_api_key", "razorpay_key_id"):
        if d.get(k):
            bot_core.set_setting(k, str(d[k]).strip())
    return web.json_response({"ok": True})


def create_app() -> web.Application:
    bot_core.init_db()
    app = web.Application(middlewares=[cors_middleware])
    app.router.add_get("/", serve_index)
    app.router.add_get("/admin", serve_admin)
    app.router.add_get("/api/customer/bootstrap", customer_bootstrap)
    app.router.add_post("/api/customer/buy", customer_buy)
    app.router.add_post("/api/customer/deposit/create", customer_deposit_create)
    app.router.add_post("/api/customer/deposit/verify", customer_deposit_verify)
    app.router.add_post("/api/customer/paytm/utr", customer_paytm_utr)
    app.router.add_post("/api/customer/redeem", customer_redeem)
    app.router.add_post("/api/customer/ticket", customer_ticket)
    app.router.add_get("/api/admin/bootstrap", admin_bootstrap)
    app.router.add_post("/api/admin/paytm/approve", admin_paytm_approve)
    app.router.add_post("/api/admin/paytm/reject", admin_paytm_reject)
    app.router.add_post("/api/admin/products/add", admin_add_product)
    app.router.add_post("/api/admin/coupons/create", admin_coupons_create)
    app.router.add_post("/api/admin/users/balance", admin_user_balance)
    app.router.add_post("/api/admin/users/toggle_ban", admin_user_ban)
    app.router.add_post("/api/admin/tickets/close", admin_ticket_close)
    app.router.add_post("/api/admin/settings", admin_settings)
    return app


if __name__ == "__main__":
    web.run_app(create_app(), host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
