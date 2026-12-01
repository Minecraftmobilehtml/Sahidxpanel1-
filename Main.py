import asyncio
import hashlib
import hmac
import html
import io
import json
from urllib.parse import quote
import logging
import os
import re
import secrets
import sqlite3
import string
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Iterator, List, Optional, Tuple

from aiogram import BaseMiddleware, Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.methods import (
    EditMessageCaption,
    EditMessageText,
    SendAnimation,
    SendDocument,
    SendMessage,
    SendPhoto,
    SendVideo,
)
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)
import aiohttp


# ==============================================================================
# 1. CONFIGURATION & CONSTANTS
# ==============================================================================
@dataclass(frozen=True)
class Config:
    bot_token: str = os.getenv("BOT_TOKEN", "8852962838:AAHemvdayWlffJVc3GW88ADpAYPxwFl9jfQ")
    bot_username: str = os.getenv("BOT_USERNAME", "SH_PANEL_SELL_BOT")
    admin_id: int = int(os.getenv("ADMIN_ID", "8697368652"))
    admin_contact: str = os.getenv("ADMIN_CONTACT", "@SAHIDxPANEL")
    db_path: str = os.getenv("DB_PATH", "aryan.db")

    # Razorpay Payment Links API (api.razorpay.com/v1)
    razorpay_key_id: str = os.getenv("RAZORPAY_KEY_ID", "oMBwZm3dxHoLr9SkrpPsE40Q")
    razorpay_key_secret: str = os.getenv("RAZORPAY_KEY_SECRET", "rzp_test_U6OmUXcTvPAN4t")
    razorpay_base: str = "https://api.razorpay.com/v1"
    min_deposit: float = 1.0
    max_deposit: float = 50000.0
    order_valid_seconds: int = 960  # Razorpay requires expire_by >= 15 mins in the future
    expiry_grace_seconds: int = 90

    # Paytm QR Payment
    paytm_upi_id: str = os.getenv("PAYTM_UPI_ID", "hamida-6041@ptyes")
    paytm_merchant_name: str = os.getenv("PAYTM_MERCHANT_NAME", "SAHID  STORE")

    # VC Gateway Payment (vcgatewaypro.com)
    vc_api_url: str = os.getenv("VC_API_URL", "https://vcgatewaypro.com/payment_api.php")
    vc_api_key: str = os.getenv("VC_API_KEY", "PAYCC41558C8FA2049D67812508")
    vc_upi_id: str = os.getenv("VC_UPI_ID", "")
    vc_merchant_name: str = os.getenv("VC_MERCHANT_NAME", "SAHID STORE")
    vc_valid_seconds: int = 900

    # AryanModz Reseller API
    aryan_api_url: str = os.getenv("ARYAN_API_URL", "https://bantibhaiya.to/api/reseller_v1.php")
    aryan_api_key: str = os.getenv("ARYAN_API_KEY", "8d69c317eb56b770d5275405cd13eba4")

    # Pricing & Tiers
    usdt_to_inr: float = 90.0
    vip_discount_percentage: float = 10.0
    vip_price_inr: float = 1000.0

    # Media
    welcome_sticker_id: str = os.getenv("WELCOME_STICKER_ID", "CAACAgIAAxkBAAEU-WZmH_...")


CFG = Config()

FIXED_CATEGORIES: Tuple[str, ...] = (
    "ANDROID NON ROOT PANEL",
    "ANDROID ROOT PANEL",
    "PC PANEL",
)

CATEGORY_EMOJI_SLOTS: Dict[str, str] = {
    "ANDROID NON ROOT PANEL": "category_android_non_root",
    "ANDROID ROOT PANEL": "category_android_root",
    "PC PANEL": "category_pc",
}

DEFAULT_EMOJIS: Dict[str, str] = {
    "product_store": "6163205892834598715",
    "profile": "5258011929993026890",
    "add_balance": "5985630530111020079",
    "history": "6032594876506312598",
    "support": "5967280668885913944",
    "back": "5877536313623711363",
    "upi": "5807750375033278838",
    "reseller": "5886505193180239900",
    "tutorial": "6005986106703613755",
    "telegram": "5875465628285931233",
    "whatsapp": "5954224165874569584",
    "welcome": "5994502837327892086",
    "vip": "5206607081334906820",
    "category_android_non_root": "6161172706856282588",
    "category_android_root": "6161449831031118974",
    "category_pc": "5350554349074391003",
    "grid_id": "5474625972751837256",
    "name": "5215399540814781035",
    "account_level": "6129584162992034014",
    "regular_user": "5904630315946611415",
    "wallet": "6210859306602995217",
    "current_balance": "5316711376876485361",
    "global_stats": "6161437856662298090",
    "total_orders": "6160968017304888311",
    "total_spent": "5197503331215361533",
    "joined_grid": "5433614043006903194",
    "info_icon": "6037421444789440735",
    "check_icon": "6161241250239356403",
    "checkbox_icon": "6161437856662298090",
    "shield_icon": "6086672466132865380",
    "money_icon": "5890848474563352982",
    "redeem_icon": "5377624166436445368",
    "wallet_left": "6210859306602995217",
    "wallet_right": "5305699699204837855",
    "point_down": "6161302621027049305",
}

START_MENU_EMOJIS: Dict[str, Tuple[str, str]] = {
    "e_cart": ("🛒", "5451937962629544243"),
    "e_crown": ("👑", "5433758796289685818"),
    "e_game": ("🎮", "6050924877802640640"),
    "e_user": ("👤", "5927266769281487788"),
    "e_100": ("💯", "6001517283426439371"),
    "e_chart": ("📊", "6165617418187050280"),
    "e_flag": ("🇮🇳", "6195196922379115661"),
    "e_mail": ("📩", "6194884545112709374"),
    "e_money": ("💰", "6001434068435079689"),
    "e_tap": ("👑", "6057415823222379852"),
}

DIVIDER_LINE = "────────────────────────"

UI_TEXTS: Dict[str, str] = {
    "start_menu": (
        "<blockquote>{e_cart}{e_cart} <b>SAHID MODZ STORE</b> {e_cart}{e_cart}</blockquote>\n"
        "{e_crown} <b>Welcome back, {first_name}!</b>\n\n"
        "<blockquote>"
        "{e_game} <b>Premium Game Keys &amp; Panels</b>\n\n"
        "{e_user} 24/7 Instant Auto-Delivery\n"
        "{e_100} 100% Safe &amp; Verified Keys\n"
        "{e_chart} Best Wholesale &amp; VIP Rates\n"
        "{e_flag} Trusted Indian Gaming Store\n"
        "{e_mail} Fast &amp; Dedicated Support"
        "</blockquote>\n\n"
        "<blockquote>{e_money} <b>Wallet Balance:</b> <code>{balance}</code></blockquote>\n\n"
        "{e_tap} <b>Select an option below to continue:</b>"
    ),
    "vip_menu": (
        "<blockquote>🌟 <b>VIP MEMBERSHIP CLUB</b></blockquote>\n"
        "Unlock permanent store-wide savings &amp; priority perks.\n\n"
        "<blockquote>"
        "💎 <b>Member Benefits</b>\n"
        "▸ Flat <b>{vip_discount}% OFF</b> on all products (stacks with Reseller)\n"
        "▸ Priority Support Queue\n"
        "▸ Exclusive VIP-Only Giveaways"
        "</blockquote>\n\n"
        "<blockquote>"
        "💳 <b>Lifetime Pass:</b> <code>{vip_price}</code>\n"
        "👤 <b>Your Status:</b> {vip_status}"
        "</blockquote>"
    ),
    "add_balance_menu": (
        "<blockquote>{add_balance} <b>WALLET TOP-UP</b> {info_icon}</blockquote>\n"
        "Choose your preferred payment method below:\n\n"
        "<blockquote>"
        "▸ {upi} <b>Razorpay</b> — UPI &amp; NetBanking {checkbox_icon}\n"
        "▸ 💳 <b>Cards</b> — Visa, Mastercard &amp; RuPay {checkbox_icon}\n"
        "▸ ⚡ <b>VC Gateway</b> — Instant UPI QR {checkbox_icon}\n"
        "▸ 📱 <b>Paytm QR</b> — Scan &amp; Pay via UTR {checkbox_icon}"
        "</blockquote>\n\n"
        "{shield_icon} <i>All transactions are encrypted &amp; verified.</i> {check_icon}"
    ),
}

# ==============================================================================
# 2. LOGGING & GLOBALS
# ==============================================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("bot_activity.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("panel_bot")

bot = Bot(token=CFG.bot_token, default=DefaultBotProperties(parse_mode="HTML"))
dp = Dispatcher()
_http_session: Optional[aiohttp.ClientSession] = None


def get_http_session() -> aiohttp.ClientSession:
    global _http_session
    if _http_session is None or _http_session.closed:
        _http_session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=25),
            headers={"User-Agent": "PanelSellerBot/3.1", "Accept": "application/json"},
        )
    return _http_session


# ==============================================================================
# 3. FORMATTING & SAFE HELPERS
# ==============================================================================
def fmt_curr(amount: float) -> str:
    return f"₹{amount:,.2f}"


def safe_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""))


async def safe_edit(
    target: Message | CallbackQuery,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    disable_web_page_preview: bool = False,
) -> Optional[Message]:
    msg = target.message if isinstance(target, CallbackQuery) else target
    try:
        return await msg.edit_text(
            text,
            reply_markup=reply_markup,
            parse_mode="HTML",
            disable_web_page_preview=disable_web_page_preview,
        )
    except TelegramBadRequest as e:
        err = str(e).lower()
        if "message is not modified" in err:
            return msg
        logger.warning("edit_text failed (%s); falling back to answer", e)
        return await msg.answer(
            text,
            reply_markup=reply_markup,
            parse_mode="HTML",
            disable_web_page_preview=disable_web_page_preview,
        )


# ==============================================================================
# 4. DATABASE LAYER (WAL, Row Factory, Atomic Transactions)
# ==============================================================================
def _connect_db() -> sqlite3.Connection:
    conn = sqlite3.connect(CFG.db_path, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


@contextmanager
def db_transaction() -> Iterator[sqlite3.Connection]:
    """Context manager for atomic multi-statement SQLite transactions."""
    conn = _connect_db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def db_query(
    query: str,
    params: tuple = (),
    fetchone: bool = False,
    fetchall: bool = False,
    commit: bool = True,
) -> Any:
    conn = _connect_db()
    try:
        cur = conn.execute(query, params)
        if fetchone:
            res = cur.fetchone()
        elif fetchall:
            res = cur.fetchall()
        else:
            res = None
        if commit:
            conn.commit()
        return res
    except Exception as e:
        logger.error("DB Error: %s | Query: %s | Params: %s", e, query, params)
        if commit:
            conn.rollback()
        return None
    finally:
        conn.close()


def get_setting(key: str, default: str = "") -> str:
    row = db_query("SELECT value FROM settings WHERE key=?", (key,), fetchone=True, commit=False)
    return row["value"] if row and row["value"] not in (None, "") else default


def set_setting(key: str, value: str) -> None:
    db_query("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))


def log_activity(user_id: int, action: str, details: str = "") -> None:
    try:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db_query(
            "INSERT INTO activity_logs (user_id, action, details, timestamp) VALUES (?, ?, ?, ?)",
            (user_id, action, details, ts),
        )
    except Exception as e:
        logger.error("Failed to log activity: %s", e)


def init_db() -> None:
    with db_transaction() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                phone TEXT,
                first_name TEXT,
                username TEXT,
                balance REAL DEFAULT 0.0,
                account_type TEXT DEFAULT 'Regular',
                orders_count INTEGER DEFAULT 0,
                spent REAL DEFAULT 0.0,
                last_spin TEXT,
                joined_date TEXT,
                is_reseller INTEGER DEFAULT 0,
                reseller_since TEXT,
                total_saved REAL DEFAULT 0.0,
                is_banned INTEGER DEFAULT 0,
                warnings INTEGER DEFAULT 0,
                is_vip INTEGER DEFAULT 0,
                vip_since TEXT
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT,
                panel_name TEXT DEFAULT '',
                name TEXT,
                price_inr REAL,
                reseller_price REAL DEFAULT 0.0,
                stock INTEGER DEFAULT 0,
                apk_link TEXT DEFAULT '',
                validity TEXT DEFAULT 'Lifetime',
                device_limit TEXT DEFAULT '1 Device',
                is_active INTEGER DEFAULT 1,
                api_product_id TEXT DEFAULT '',
                api_duration TEXT DEFAULT '',
                auto_gen INTEGER DEFAULT 0,
                key_prefix TEXT DEFAULT 'KEY'
            );

            CREATE TABLE IF NOT EXISTS product_keys (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER,
                key_text TEXT,
                is_used INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                product_name TEXT,
                price_paid REAL,
                delivered_key TEXT,
                purchase_date TEXT
            );

            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                message TEXT,
                status TEXT DEFAULT 'Open',
                created_at TEXT
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );

            CREATE TABLE IF NOT EXISTS coupons (
                code TEXT PRIMARY KEY,
                amount REAL,
                uses_left INTEGER
            );

            CREATE TABLE IF NOT EXISTS redeemed (
                user_id INTEGER,
                code TEXT,
                UNIQUE(user_id, code)
            );

            CREATE TABLE IF NOT EXISTS transactions (
                order_id TEXT PRIMARY KEY,
                user_id INTEGER,
                amount_inr REAL,
                status TEXT,
                timestamp INTEGER,
                qr_url TEXT,
                upi_id TEXT,
                expires_at INTEGER,
                checkout_url TEXT,
                chat_id INTEGER,
                message_id INTEGER,
                utr TEXT
            );

            CREATE TABLE IF NOT EXISTS crypto_txns (
                txid TEXT PRIMARY KEY,
                user_id INTEGER,
                amount_usdt REAL,
                timestamp INTEGER
            );

            CREATE TABLE IF NOT EXISTS activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT,
                details TEXT,
                timestamp TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_products_cat_active ON products(category, is_active);
            CREATE INDEX IF NOT EXISTS idx_keys_prod_used ON product_keys(product_id, is_used);
            CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id, id DESC);
            CREATE INDEX IF NOT EXISTS idx_txns_status ON transactions(status);
            """
        )

        migrations = [
            "ALTER TABLE users ADD COLUMN is_vip INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN vip_since TEXT",
            "ALTER TABLE users ADD COLUMN is_banned INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN warnings INTEGER DEFAULT 0",
            "ALTER TABLE products ADD COLUMN is_active INTEGER DEFAULT 1",
            "ALTER TABLE products ADD COLUMN panel_name TEXT DEFAULT ''",
            "ALTER TABLE products ADD COLUMN api_product_id TEXT DEFAULT ''",
            "ALTER TABLE products ADD COLUMN api_duration TEXT DEFAULT ''",
            "ALTER TABLE products ADD COLUMN auto_gen INTEGER DEFAULT 0",
            "ALTER TABLE products ADD COLUMN key_prefix TEXT DEFAULT 'KEY'",
            "ALTER TABLE tickets ADD COLUMN created_at TEXT",
            "ALTER TABLE transactions ADD COLUMN qr_url TEXT",
            "ALTER TABLE transactions ADD COLUMN upi_id TEXT",
            "ALTER TABLE transactions ADD COLUMN expires_at INTEGER",
            "ALTER TABLE transactions ADD COLUMN checkout_url TEXT",
            "ALTER TABLE transactions ADD COLUMN chat_id INTEGER",
            "ALTER TABLE transactions ADD COLUMN message_id INTEGER",
            "ALTER TABLE transactions ADD COLUMN utr TEXT",
        ]
        for mig in migrations:
            try:
                conn.execute(mig)
            except sqlite3.OperationalError:
                pass

        # Expire any legacy non-Razorpay pending orders on startup
        conn.execute("UPDATE transactions SET status='expired' WHERE status='pending' AND order_id NOT LIKE 'plink_%' AND order_id NOT LIKE 'PAYTM_%' AND order_id NOT LIKE 'ORD%'")

        defaults: List[Tuple[str, str]] = [
            ("reseller_system_status", "ON"),
            ("bot_status", "ON"),
            ("how_to_video", "None"),
            ("razorpay_key_id", CFG.razorpay_key_id),
            ("razorpay_key_secret", CFG.razorpay_key_secret),
            ("paytm_upi_id", CFG.paytm_upi_id),
            ("paytm_merchant_name", CFG.paytm_merchant_name),
            ("vc_api_key", CFG.vc_api_key),
            ("vc_upi_id", CFG.vc_upi_id or CFG.paytm_upi_id),
            ("vc_merchant_name", CFG.vc_merchant_name),
            ("binance_api", ""),
            ("binance_secret", ""),
            ("binance_address", ""),
            ("vip_status", "OFF"),
            ("reseller_setup_fee", "200.0"),
            ("reseller_min_balance", "500.0"),
            ("migration_done", "0"),
            ("support_telegram", "https://t.me/YourSupport"),
            ("support_whatsapp", "https://wa.me/YourNumber"),
            ("ui_start_menu", UI_TEXTS["start_menu"]),
            ("ui_vip_menu", UI_TEXTS["vip_menu"]),
            ("ui_add_balance_menu", UI_TEXTS["add_balance_menu"]),
        ]
        for slot, emoji_id in DEFAULT_EMOJIS.items():
            defaults.append((f"emoji_{slot}", emoji_id))
        for slot, (_, default_id) in START_MENU_EMOJIS.items():
            defaults.append((f"emoji_{slot}", default_id))

        conn.executemany("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", defaults)


def run_one_time_migrations() -> None:
    if get_setting("migration_done", "0") == "1":
        return

    logger.info("Running one-time database migration...")
    with db_transaction() as conn:
        for cat in FIXED_CATEGORIES:
            conn.execute("UPDATE products SET category=? WHERE LOWER(category)=?", (cat, cat.lower()))
        conn.execute(
            "UPDATE products SET category='ANDROID NON ROOT PANEL' WHERE LOWER(category) NOT IN (?, ?, ?)",
            tuple(c.lower() for c in FIXED_CATEGORIES),
        )
        rows = conn.execute("SELECT id, price_inr, reseller_price FROM products").fetchall()
        for row in rows:
            conn.execute(
                "UPDATE products SET price_inr=?, reseller_price=? WHERE id=?",
                (safe_float(row["price_inr"]), safe_float(row["reseller_price"]), row["id"]),
            )
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('migration_done', '1')")
    logger.info("One-time migration complete.")


# ==============================================================================
# 5. EMOJI & UI TEXT HELPERS
# ==============================================================================
def get_emoji_icon(slot: str, default_id: Optional[str] = None) -> str:
    stored = get_setting(f"emoji_{slot}", "")
    return stored if stored.isdigit() else (default_id or DEFAULT_EMOJIS.get(slot, ""))


def get_emoji(slot: str, default_id: Optional[str] = None) -> str:
    emoji_id = get_emoji_icon(slot, default_id)
    return f'<tg-emoji emoji-id="{emoji_id}">✨</tg-emoji>' if emoji_id else "✨"


def get_emoji_fb(slot: str, fallback: str, default_id: str = "") -> str:
    stored = get_setting(f"emoji_{slot}", "")
    emoji_id = stored if stored.isdigit() else default_id
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>' if emoji_id else fallback


def get_category_emoji(category: str) -> str:
    slot = CATEGORY_EMOJI_SLOTS.get(category)
    return get_emoji_icon(slot) if slot else ""


def get_panel_emoji(panel_name: str) -> str:
    stored = get_setting(f"panel_emoji_{panel_name}", "")
    return stored if stored.isdigit() else get_emoji_icon("product_store")


def get_ui_text(key: str, **kwargs: Any) -> str:
    template = get_setting(f"ui_{key}", "") or UI_TEXTS.get(key, "")

    for slot in (
        "product_store", "profile", "add_balance", "history", "tutorial", "support",
        "telegram", "whatsapp", "upi", "info_icon", "check_icon", "checkbox_icon",
        "shield_icon", "money_icon", "redeem_icon", "wallet_left", "wallet_right", "point_down",
    ):
        template = template.replace("{" + slot + "}", get_emoji(slot))

    for slot, (fb, default_id) in START_MENU_EMOJIS.items():
        template = template.replace("{" + slot + "}", get_emoji_fb(slot, fb, default_id))

    for k, v in kwargs.items():
        template = template.replace("{" + k + "}", str(v))
    return re.sub(r"\{e_[a-z0-9_]+\}", "", template)


# ==============================================================================
# 6. MIDDLEWARES & SECURITY
# ==============================================================================
class GlobalSecurityMiddleware(BaseMiddleware):
    def __init__(self, cooldown_sec: float = 0.3):
        super().__init__()
        self.cooldown_sec = cooldown_sec
        self.last_action_times: Dict[int, float] = {}

    async def __call__(self, handler, event, data):
        user = getattr(event, "from_user", None)
        if user is None:
            return await handler(event, data)

        user_id = user.id
        now = time.monotonic()

        if len(self.last_action_times) > 5000:
            cutoff = now - 60.0
            self.last_action_times = {k: t for k, t in self.last_action_times.items() if t > cutoff}

        prev = self.last_action_times.get(user_id)
        if prev is not None and (now - prev) < self.cooldown_sec:
            return
        self.last_action_times[user_id] = now

        if user_id != CFG.admin_id:
            user_row = db_query("SELECT is_banned FROM users WHERE user_id=?", (user_id,), fetchone=True, commit=False)
            if user_row and user_row["is_banned"] == 1:
                msg = "🚫 <b>ACCESS DENIED</b>\nYou have been banned from using this bot.\nContact support if you think this is a mistake."
                if isinstance(event, Message):
                    await event.answer(msg)
                elif isinstance(event, CallbackQuery):
                    await event.answer("Access denied: you are banned.", show_alert=True)
                return

            if get_setting("bot_status", "ON") == "OFF":
                msg = "⚠️ <b>Store Maintenance</b>\n\nThe store is currently offline for updates. Please check back later!"
                if isinstance(event, Message):
                    await event.answer(msg)
                elif isinstance(event, CallbackQuery):
                    await event.answer("⚠️ Bot is currently OFF for Maintenance.", show_alert=True)
                return

        return await handler(event, data)


dp.message.middleware(GlobalSecurityMiddleware())
dp.callback_query.middleware(GlobalSecurityMiddleware())


# ==============================================================================
# 7. FSM STATES
# ==============================================================================
class UserStates(StatesGroup):
    wait_for_ticket = State()
    wait_for_redeem = State()
    wait_for_crypto_txid = State()
    custom_amount_input = State()
    wait_for_paytm_utr = State()


class AdminStates(StatesGroup):
    add_prod_panel_name = State()
    add_prod_name = State()
    add_prod_validity = State()
    add_prod_device_limit = State()
    add_prod_price = State()
    add_prod_reseller_price = State()
    add_prod_apk = State()
    add_prod_keys = State()
    add_prod_api_pid = State()
    add_prod_api_duration = State()

    wait_for_api_pid = State()
    wait_for_api_duration = State()
    add_prod_auto_prefix = State()
    wait_for_auto_prefix = State()
    wait_for_new_value = State()
    wait_for_add_keys = State()
    wait_for_delete_key = State()

    broadcast_msg = State()
    add_coupon_code = State()
    add_coupon_amount = State()
    add_coupon_uses = State()

    wait_for_razorpay_key_id = State()
    wait_for_razorpay_key_secret = State()
    wait_for_paytm_upi_id = State()
    wait_for_paytm_merchant_name = State()
    wait_for_vc_api_key = State()
    wait_for_vc_upi_id = State()
    wait_for_vc_merchant_name = State()
    wait_for_binance_api = State()
    wait_for_binance_secret = State()
    wait_for_binance_address = State()

    ticket_reply_msg = State()
    reseller_manage_id = State()
    manage_target_user = State()
    wait_for_add_money = State()
    wait_for_minus_money = State()
    wait_for_warning = State()
    wait_for_howto_video = State()

    edit_ui_text = State()
    edit_reseller_price = State()
    wait_for_reseller_setup_fee = State()
    wait_for_reseller_min_balance = State()

    wait_for_support_telegram = State()
    wait_for_support_whatsapp = State()
    wait_for_category_emoji = State()
    wait_for_panel_emoji_id = State()
    wait_for_emoji_slot = State()


# ==============================================================================
# 8. KEYBOARDS
# ==============================================================================
def contact_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Verify Contact", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def main_menu_kb(user_id: Optional[int] = None) -> InlineKeyboardMarkup:
    sys_status = get_setting("reseller_system_status", "ON")
    vip_system = get_setting("vip_status", "OFF")

    is_reseller = False
    if user_id:
        row = db_query("SELECT is_reseller FROM users WHERE user_id=?", (user_id,), fetchone=True, commit=False)
        is_reseller = bool(row["is_reseller"]) if row else False

    rows = [
        [
            InlineKeyboardButton(
                text="Product Store",
                callback_data="menu_shop",
                icon_custom_emoji_id=get_emoji_icon("product_store"),
                style="danger",
            )
        ],
        [
            InlineKeyboardButton(
                text="My Profile",
                callback_data="menu_profile",
                icon_custom_emoji_id=get_emoji_icon("profile"),
                style="primary",
            ),
            InlineKeyboardButton(
                text="Add Balance",
                callback_data="menu_add_balance",
                icon_custom_emoji_id=get_emoji_icon("add_balance"),
                style="primary",
            ),
        ],
        [
            InlineKeyboardButton(
                text="Tutorials",
                callback_data="menu_how_to",
                icon_custom_emoji_id=get_emoji_icon("tutorial"),
                style="success",
            ),
            InlineKeyboardButton(
                text="Support",
                callback_data="menu_support",
                icon_custom_emoji_id=get_emoji_icon("support"),
                style="danger",
            ),
        ],
    ]

    extras: List[InlineKeyboardButton] = []
    if sys_status == "ON" or is_reseller:
        extras.append(
            InlineKeyboardButton(
                text="Reseller Panel",
                callback_data="menu_reseller_dash",
                icon_custom_emoji_id=get_emoji_icon("reseller"),
                style="primary",
            )
        )
    if vip_system == "ON":
        extras.append(InlineKeyboardButton(text="VIP Club", callback_data="menu_vip_dash", style="danger"))
    if extras:
        rows.append(extras)

    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_kb(callback: str = "back_main") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="BACK",
                    callback_data=callback,
                    icon_custom_emoji_id=get_emoji_icon("back"),
                    style="danger",
                )
            ]
        ]
    )


def admin_kb() -> InlineKeyboardMarkup:
    status_val = get_setting("bot_status", "ON")
    vip_val = get_setting("vip_status", "OFF")

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📊 Bot Statistics", callback_data="admin_view_stats", style="primary")],
            [InlineKeyboardButton(text="👥 User Control Panel", callback_data="admin_user_control_start", style="primary")],
            [
                InlineKeyboardButton(text="➕ Add Product", callback_data="admin_add_prod", style="primary"),
                InlineKeyboardButton(text="📦 Manage Products", callback_data="admin_manage_prods", style="primary"),
            ],
            [InlineKeyboardButton(text="👑 Reseller Mgmt", callback_data="admin_reseller_menu", style="primary")],
            [
                InlineKeyboardButton(text="🎟 Create Coupon", callback_data="admin_create_coupon", style="primary"),
                InlineKeyboardButton(text="📢 Broadcast", callback_data="admin_broadcast_btn", style="primary"),
            ],
            [
                InlineKeyboardButton(text="🎫 View Tickets", callback_data="admin_view_tickets", style="primary"),
                InlineKeyboardButton(text="📹 Tutorial Video", callback_data="admin_set_video", style="primary"),
            ],
            [InlineKeyboardButton(text="🎨 Edit All Emojis", callback_data="admin_edit_emojis", style="primary")],
            [
                InlineKeyboardButton(text="⚙️ Razorpay Setup", callback_data="admin_setup_razorpay", style="primary"),
                InlineKeyboardButton(text="📱 Paytm QR Setup", callback_data="admin_setup_paytm", style="primary"),
            ],
            [
                InlineKeyboardButton(text="⚡ VC Gateway Setup", callback_data="admin_setup_vc", style="primary"),
                InlineKeyboardButton(text="🪙 Binance Setup", callback_data="admin_setup_binance", style="primary"),
            ],
            [
                InlineKeyboardButton(text="✏️ Edit UI Texts", callback_data="admin_edit_ui_menu", style="primary"),
                InlineKeyboardButton(text="📝 Edit Reseller Price", callback_data="admin_edit_reseller_price", style="primary"),
            ],
            [
                InlineKeyboardButton(text="💰 Reseller Fee", callback_data="admin_set_reseller_fee", style="primary"),
                InlineKeyboardButton(text="💳 Min Balance", callback_data="admin_set_reseller_min", style="primary"),
            ],
            [
                InlineKeyboardButton(text="📞 Set Support Links", callback_data="admin_set_support_links", style="primary"),
                InlineKeyboardButton(text="🎨 Set Category Emojis", callback_data="admin_set_category_emojis", style="primary"),
            ],
            [InlineKeyboardButton(text="🖼 Set Panel Emojis", callback_data="admin_set_panel_emojis", style="primary")],
            [
                InlineKeyboardButton(
                    text=f"Bot Status: {status_val} {'🟢' if status_val == 'ON' else '🔴'}",
                    callback_data="admin_toggle_bot",
                    style="success" if status_val == "ON" else "danger",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"VIP System: {vip_val} {'🟢' if vip_val == 'ON' else '🔴'}",
                    callback_data="admin_toggle_vip_sys",
                    style="success" if vip_val == "ON" else "danger",
                )
            ],
        ]
    )


def admin_back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Back to Admin",
                    callback_data="admin_panel_back",
                    icon_custom_emoji_id=get_emoji_icon("back"),
                    style="danger",
                )
            ]
        ]
    )


# ==============================================================================
# 9. ADMIN NOTIFICATIONS
# ==============================================================================
async def send_advanced_notification(
    user_id: int,
    notif_type: str,
    amount: float,
    product: Optional[str] = None,
    key: Optional[str] = None,
    gateway: str = "Razorpay",
) -> None:
    u = db_query(
        "SELECT first_name, phone, username, is_reseller, is_vip FROM users WHERE user_id=?",
        (user_id,),
        fetchone=True,
        commit=False,
    )
    name = esc(u["first_name"]) if u else "Unknown"
    phone = esc(u["phone"]) if u and u["phone"] else "Not Provided"
    username = f"@{esc(u['username'])}" if u and u["username"] else "None"

    tags = []
    if u and u["is_reseller"]:
        tags.append("👑 Reseller")
    if u and u["is_vip"]:
        tags.append("🌟 VIP")
    tag_str = " | ".join(tags) if tags else "👤 Regular"
    time_now = datetime.now().strftime("%d-%m-%Y %I:%M %p")

    if notif_type == "ORDER":
        title = "🛒 <b>NEW ORDER PROCESSED!</b> 🛒"
        details = (
            f"📦 <b>Product:</b> {esc(product)}\n"
            f"🔑 <b>Key:</b> <code>{esc(key)}</code>\n"
            f"💰 <b>Amount Paid:</b> {fmt_curr(amount)}\n"
            f"📅 <b>Time:</b> {time_now}"
        )
    else:
        title = "💰 <b>NEW WALLET DEPOSIT!</b> 💰"
        details = (
            f"💵 <b>Amount Added:</b> {fmt_curr(amount)}\n"
            f"🧾 <b>Gateway:</b> {esc(gateway)}\n"
            f"🆔 <b>Reference:</b> <code>{esc(product)}</code>\n"
            f"📅 <b>Time:</b> {time_now}"
        )

    msg = (
        f"{title}\n━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Name:</b> {name}\n"
        f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
        f"📱 <b>Phone:</b> {phone}\n"
        f"🔗 <b>Username:</b> {username}\n"
        f"🏷 <b>Status:</b> {tag_str}\n"
        f"━━━━━━━━━━━━━━━━━━\n{details}"
    )
    try:
        await bot.send_message(CFG.admin_id, msg, parse_mode="HTML")
    except Exception as e:
        logger.error("Failed to send admin notification: %s", e)


# ==============================================================================
# 10. RAZORPAY PAYMENT GATEWAY FLOW
# ==============================================================================
_RP_MIN_GAP = 3.5
_rp_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}


def get_razorpay_creds() -> Tuple[str, str]:
    key_id = ""
    for val in (get_setting("razorpay_key_id", ""), CFG.razorpay_key_id):
        val = (val or "").strip()
        if val and not val.startswith("YOUR_"):
            key_id = val
            break

    key_secret = ""
    for val in (get_setting("razorpay_key_secret", ""), CFG.razorpay_key_secret):
        val = (val or "").strip()
        if val and not val.startswith("YOUR_"):
            key_secret = val
            break

    return key_id, key_secret


async def _rp_request(method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    key_id, key_secret = get_razorpay_creds()
    if not key_id or not key_secret:
        return {"_local_error": "Razorpay API credentials not configured"}

    url = f"{CFG.razorpay_base}{path}"
    session = get_http_session()
    auth = aiohttp.BasicAuth(key_id, key_secret)
    try:
        async with session.request(
            method,
            url,
            json=payload if payload is not None else None,
            auth=auth,
            timeout=aiohttp.ClientTimeout(total=20),
        ) as resp:
            try:
                data = await resp.json(content_type=None)
            except Exception:
                return {"_local_error": f"Invalid gateway response (HTTP {resp.status})"}
            if not isinstance(data, dict):
                return {"_local_error": "Unexpected gateway response"}
            if resp.status >= 400 or "error" in data:
                err_obj = data.get("error") if isinstance(data.get("error"), dict) else {}
                err_msg = err_obj.get("description") or err_obj.get("reason") or f"HTTP {resp.status}"
                return {"_local_error": str(err_msg), "raw": data}
            return data
    except asyncio.TimeoutError:
        return {"_local_error": "Gateway timeout, please try again"}
    except Exception as e:
        logger.error("Razorpay request failed (%s %s): %s", method, path, type(e).__name__)
        return {"_local_error": "Could not reach Razorpay gateway"}


async def create_razorpay_order(user_id: int, amount: float, cards_only: bool = False) -> Dict[str, Any]:
    now = int(time.time())
    expire_by = now + max(CFG.order_valid_seconds, 960)
    amount_paise = int(round(float(amount) * 100))
    callback_url = f"https://t.me/{CFG.bot_username.lstrip('@')}?start=paid"
    payload: Dict[str, Any] = {
        "amount": amount_paise,
        "currency": "INR",
        "accept_partial": False,
        "description": f"{'Card' if cards_only else 'Wallet'} Deposit - TG {user_id}",
        "reference_id": f"TG{user_id}_{now}"[:40],
        "customer": {"name": f"TG {user_id}"},
        "notify": {"sms": False, "email": False},
        "reminder_enable": False,
        "expire_by": expire_by,
        "callback_url": callback_url,
        "callback_method": "get",
    }
    if cards_only:
        payload["options"] = {
            "checkout": {
                "method": {
                    "card": True,
                    "upi": False,
                    "netbanking": False,
                    "wallet": False,
                }
            }
        }
    return await _rp_request("POST", "/payment_links", payload)


async def verify_razorpay_payment(plink_id: str) -> Dict[str, Any]:
    now = time.monotonic()
    cached = _rp_cache.get(plink_id)
    if cached and (now - cached[0]) < _RP_MIN_GAP:
        return cached[1]
    result = await _rp_request("GET", f"/payment_links/{plink_id}")
    _rp_cache[plink_id] = (time.monotonic(), result)
    if len(_rp_cache) > 500:
        for k in sorted(_rp_cache, key=lambda x: _rp_cache[x][0])[:250]:
            _rp_cache.pop(k, None)
    return result


def parse_rp_status(result: Dict[str, Any]) -> Tuple[str, Dict[str, Any], str]:
    if "_local_error" in result:
        return "error", result, str(result["_local_error"])
    st = str(result.get("status", "")).strip().lower()
    if st == "paid":
        return "success", result, ""
    if st in ("expired", "cancelled"):
        return "expired", result, ""
    if st in ("created", "partially_paid"):
        return "pending", result, ""
    return "error", result, f"Unknown status: {st or 'empty'}"


def credit_if_unpaid(order_id: str, user_id: int, amount: float, payment_ref: str) -> bool:
    try:
        with db_transaction() as conn:
            if payment_ref:
                dup = conn.execute(
                    "SELECT 1 FROM transactions WHERE utr=? AND status='paid' AND order_id!=?",
                    (payment_ref, order_id),
                ).fetchone()
                if dup:
                    logger.warning("Duplicate payment ref %s rejected for order %s", payment_ref, order_id)
                    return False
            cur = conn.execute(
                "UPDATE transactions SET status='paid', utr=? WHERE order_id=? AND status!='paid'",
                (payment_ref or None, order_id),
            )
            if cur.rowcount != 1:
                return False
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, user_id))
            return True
    except Exception as e:
        logger.error("credit_if_unpaid failed for %s: %s", order_id, e)
        return False


def _pay_kb(order_id: str, checkout_url: Optional[str]) -> InlineKeyboardMarkup:
    rows: List[List[InlineKeyboardButton]] = []
    if checkout_url:
        rows.append([InlineKeyboardButton(text="💳 Pay Now", url=checkout_url, style="success")])
    rows.append([InlineKeyboardButton(text="🔄 Verify Payment", callback_data=f"verify_{order_id}", style="primary")])
    rows.append(
        [
            InlineKeyboardButton(
                text="Cancel",
                callback_data="menu_add_balance",
                icon_custom_emoji_id=get_emoji_icon("back"),
                style="danger",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _expired_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ New Deposit", callback_data="gateway_inr", style="primary")],
            [
                InlineKeyboardButton(
                    text="BACK",
                    callback_data="back_main",
                    icon_custom_emoji_id=get_emoji_icon("back"),
                    style="danger",
                )
            ],
        ]
    )


async def _drop_payment_message(chat_id: Optional[int], message_id: Optional[int]) -> None:
    if not chat_id or not message_id:
        return
    try:
        await bot.delete_message(chat_id, message_id)
    except Exception:
        try:
            await bot.edit_message_reply_markup(chat_id=chat_id, message_id=message_id, reply_markup=None)
        except Exception:
            pass


def _success_text(amount: float, payment_ref: str, method: str, ptime: str, balance: float, auto: bool = False) -> str:
    head = "✨ <b>PAYMENT RECEIVED!</b>" if auto else "🎉 <b>PAYMENT VERIFIED!</b>"
    lines = [
        head,
        "",
        f"✅ {fmt_curr(amount)} has been added to your wallet.",
        f"💰 <b>New Balance:</b> {fmt_curr(balance)}",
    ]
    if payment_ref:
        lines.append(f"🧾 Payment ID: <code>{esc(payment_ref)}</code>")
    if method:
        lines.append(f"💳 Method: {esc(method.upper())}")
    if ptime:
        lines.append(f"📅 Time: {esc(ptime)}")
    return "\n".join(lines)


async def finalize_payment(order_id: str, gw_data: Dict[str, Any], source: str) -> Optional[Dict[str, Any]]:
    txn = db_query(
        "SELECT user_id, amount_inr, chat_id, message_id FROM transactions WHERE order_id=?",
        (order_id,),
        fetchone=True,
        commit=False,
    )
    if not txn:
        return None
    owner_id = txn["user_id"]

    amount_paise = safe_float(gw_data.get("amount_paid") or gw_data.get("amount"), 0.0)
    amount = round(amount_paise / 100.0, 2) if amount_paise > 0 else safe_float(txn["amount_inr"])
    if amount <= 0:
        amount = safe_float(txn["amount_inr"])

    payments = gw_data.get("payments") if isinstance(gw_data.get("payments"), list) else []
    latest_pay = payments[-1] if payments and isinstance(payments[-1], dict) else {}
    payment_id = str(latest_pay.get("payment_id") or "")
    method = str(latest_pay.get("method") or "")
    created_ts = latest_pay.get("created_at") or gw_data.get("updated_at")
    ptime = datetime.fromtimestamp(int(created_ts)).strftime("%d-%m-%Y %I:%M %p") if created_ts else ""

    credited = credit_if_unpaid(order_id, owner_id, amount, payment_id or order_id)
    bal_row = db_query("SELECT balance FROM users WHERE user_id=?", (owner_id,), fetchone=True, commit=False)
    balance = safe_float(bal_row["balance"]) if bal_row else 0.0
    text = _success_text(amount, payment_id or order_id, method, ptime, balance, auto=(source == "auto"))
    result = {"amount": amount, "payment_id": payment_id, "balance": balance, "text": text, "credited": credited, "owner": owner_id}
    if not credited:
        return result

    if source == "callback":
        try:
            await bot.edit_message_text(
                text, chat_id=txn["chat_id"], message_id=txn["message_id"], reply_markup=back_kb(), parse_mode="HTML"
            )
        except Exception:
            pass
    else:
        await _drop_payment_message(txn["chat_id"], txn["message_id"])
        if source == "auto":
            try:
                await bot.send_message(owner_id, text, reply_markup=back_kb(), parse_mode="HTML")
            except Exception as e:
                logger.warning("Could not notify user %s: %s", owner_id, e)

    await send_advanced_notification(owner_id, "DEPOSIT", amount, product=payment_id or order_id, gateway="Razorpay")
    log_activity(owner_id, "DEPOSIT_SUCCESS", f"Amount: {amount}, Gateway: Razorpay ({source}), Order: {order_id}, PayID: {payment_id}")
    return result


async def run_payment_verification(user_id: int, order_id: str, reply_target: Any) -> None:
    is_cb = isinstance(reply_target, CallbackQuery)

    async def say(text: str, kb: Optional[InlineKeyboardMarkup] = None, alert: bool = False) -> None:
        try:
            if is_cb and alert:
                await reply_target.answer(re.sub(r"<[^>]+>", "", text), show_alert=True)
            else:
                await safe_edit(reply_target, text, reply_markup=kb)
        except Exception as e:
            logger.warning("say() failed: %s", e)

    txn = db_query(
        "SELECT user_id, amount_inr, status, expires_at, checkout_url FROM transactions WHERE order_id=?",
        (order_id,),
        fetchone=True,
        commit=False,
    )
    if not txn or txn["user_id"] != user_id:
        await say("❌ Invalid order. Please create a new deposit request.", _expired_kb(), alert=is_cb)
        return

    if txn["status"] == "paid":
        bal = db_query("SELECT balance FROM users WHERE user_id=?", (user_id,), fetchone=True, commit=False)
        text = f"✅ This payment was already credited to your wallet.\n💰 <b>Balance:</b> {fmt_curr(safe_float(bal['balance']) if bal else 0)}"
        await say(text, back_kb(), alert=False)
        return

    if is_cb:
        try:
            await reply_target.answer("🔍 Checking payment...")
        except Exception:
            pass

    result = await verify_razorpay_payment(order_id)
    state, data, msg = parse_rp_status(result)

    if state == "success":
        info = await finalize_payment(order_id, data, "callback" if is_cb else "deeplink")
        if info is None:
            await say("❌ Invalid order.", _expired_kb())
            return
        if not is_cb or not info["credited"]:
            await say(info["text"], back_kb())
        return

    expires_at = txn["expires_at"]
    past_expiry = bool(expires_at) and time.time() > expires_at + CFG.expiry_grace_seconds
    if state == "expired" or (state in ("pending", "error") and past_expiry):
        db_query("UPDATE transactions SET status='expired' WHERE order_id=? AND status='pending'", (order_id,))
        await say(
            "⏳ <b>Payment link expired</b>\n\nNo payment was received for this order. "
            "If money was debited, it will be returned by your bank.\nPlease create a new deposit.",
            _expired_kb(),
        )
        return

    if state == "pending":
        text = (
            f"⏳ <b>Payment not received yet</b>\n\n"
            f"💵 <b>Amount:</b> {fmt_curr(safe_float(txn['amount_inr']))}\n"
            f"🆔 <b>Link ID:</b> <code>{esc(order_id)}</code>\n\n"
            "Complete the payment using <b>Pay Now</b>, then tap <b>Verify Payment</b>.\n"
            "<i>Already paid? Wait 10-20 seconds and verify again.</i>"
        )
        if is_cb:
            await reply_target.answer(
                "⏳ Payment not received yet.\nPay using the Pay Now button, then verify again.",
                show_alert=True,
            )
            return
        await say(text, _pay_kb(order_id, txn["checkout_url"]))
        return

    err = msg or "Gateway busy"
    if is_cb:
        await reply_target.answer(f"⚠️ {err}\nPlease try again in a few seconds.", show_alert=True)
        return
    await say(f"⚠️ <b>Gateway error:</b> {esc(err)}\nPlease tap Verify Payment again.", _pay_kb(order_id, txn["checkout_url"]))


async def auto_verify_task() -> None:
    while True:
        try:
            await asyncio.sleep(5)
            key_id, key_secret = get_razorpay_creds()
            if key_id and key_secret:
                pending = (
                    db_query(
                        "SELECT order_id, user_id, expires_at, chat_id, message_id FROM transactions "
                        "WHERE status='pending' AND order_id LIKE 'plink_%'",
                        fetchall=True,
                        commit=False,
                    )
                    or []
                )
                for row in pending:
                    order_id = row["order_id"]
                    try:
                        result = await verify_razorpay_payment(order_id)
                        state, data, _ = parse_rp_status(result)
                        if state == "success":
                            await finalize_payment(order_id, data, "auto")
                        elif state == "expired" or (
                            row["expires_at"] and time.time() > row["expires_at"] + CFG.expiry_grace_seconds
                        ):
                            db_query("UPDATE transactions SET status='expired' WHERE order_id=? AND status='pending'", (order_id,))
                            await _drop_payment_message(row["chat_id"], row["message_id"])
                            try:
                                await bot.send_message(
                                    row["user_id"],
                                    f"⏳ <b>Payment link expired</b>\nOrder <code>{esc(order_id)}</code> was not paid in time. "
                                    "Create a new deposit if you still want to add balance.",
                                    reply_markup=_expired_kb(),
                                    parse_mode="HTML",
                                )
                            except Exception:
                                pass
                    except Exception as e:
                        logger.error("auto_verify error for %s: %s", order_id, e)
                    await asyncio.sleep(0.4)

            vc_key, vc_upi, _ = get_vc_creds()
            if vc_key and vc_upi:
                vc_pending = (
                    db_query(
                        "SELECT order_id, user_id, amount_inr, expires_at, chat_id, message_id FROM transactions "
                        "WHERE status='pending' AND order_id LIKE 'ORD%'",
                        fetchall=True,
                        commit=False,
                    )
                    or []
                )
                for row in vc_pending:
                    order_id = row["order_id"]
                    try:
                        state, data, _ = await verify_vc_payment(order_id, safe_float(row["amount_inr"]))
                        if state == "success":
                            await finalize_vc_payment(order_id, data, "auto")
                        elif state == "failed" or (
                            row["expires_at"] and time.time() > row["expires_at"] + CFG.expiry_grace_seconds
                        ):
                            db_query("UPDATE transactions SET status='expired' WHERE order_id=? AND status='pending'", (order_id,))
                            await _drop_payment_message(row["chat_id"], row["message_id"])
                            try:
                                await bot.send_message(
                                    row["user_id"],
                                    f"⏳ <b>VC Gateway order expired</b>\nOrder <code>{esc(order_id)}</code> was not paid in time. "
                                    "Create a new deposit if you still want to add balance.",
                                    reply_markup=_vc_expired_kb(),
                                    parse_mode="HTML",
                                )
                            except Exception:
                                pass
                    except Exception as e:
                        logger.error("vc auto_verify error for %s: %s", order_id, e)
                    await asyncio.sleep(0.4)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error("auto_verify_task loop error: %s", e)


# ==============================================================================
# 11. ONBOARDING, /start & /cancel
# ==============================================================================
def ensure_user_exists(user_id: int, first_name: Optional[str], username: Optional[str]) -> None:
    uname = username or ""
    fname = first_name or "User"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with db_transaction() as conn:
        exists = conn.execute("SELECT 1 FROM users WHERE user_id=?", (user_id,)).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO users (user_id, first_name, username, joined_date) VALUES (?, ?, ?, ?)",
                (user_id, fname, uname, now),
            )
        else:
            conn.execute("UPDATE users SET first_name=?, username=? WHERE user_id=?", (fname, uname, user_id))


async def handle_payment_return(message: Message, payload: str) -> None:
    user_id = message.from_user.id
    if payload.startswith("v_") and len(payload) > 2:
        order_id = payload[2:]
    else:
        row = db_query(
            "SELECT order_id FROM transactions WHERE user_id=? AND order_id LIKE 'plink_%' ORDER BY timestamp DESC LIMIT 1",
            (user_id,),
            fetchone=True,
            commit=False,
        )
        if not row:
            await message.answer(
                "ℹ️ No recent deposit found. Use <b>Add Balance</b> to start one.",
                reply_markup=back_kb(),
                parse_mode="HTML",
            )
            return
        order_id = row["order_id"]
    msg = await message.answer("🔄 <b>Verifying your payment...</b>", parse_mode="HTML")
    await run_payment_verification(user_id, order_id, msg)


async def send_main_menu(ctx: Message | CallbackQuery) -> None:
    ensure_user_exists(ctx.from_user.id, ctx.from_user.first_name, ctx.from_user.username)
    bal_row = db_query("SELECT balance FROM users WHERE user_id=?", (ctx.from_user.id,), fetchone=True, commit=False)
    balance = safe_float(bal_row["balance"]) if bal_row else 0.0
    text = get_ui_text("start_menu", first_name=esc(ctx.from_user.first_name or "User"), balance=fmt_curr(balance))
    kb = main_menu_kb(ctx.from_user.id)

    async def _send(t: str):
        if isinstance(ctx, Message):
            return await ctx.answer(t, reply_markup=kb, parse_mode="HTML")
        return await safe_edit(ctx, t, reply_markup=kb)

    try:
        res = await _send(text)
        sent_entities = getattr(res, "entities", None) or []
        if "<tg-emoji" in text and not any(e.type == "custom_emoji" for e in sent_entities):
            logger.warning("Telegram dropped premium emojis in main menu. Check /testemoji.")
    except Exception as e:
        if "not modified" in str(e).lower():
            return
        logger.warning("Main menu send failed with premium emojis (%s); retrying plain.", e)
        plain = re.sub(r'<tg-emoji emoji-id="\d+">(.*?)</tg-emoji>', r"\1", text)
        await _send(plain)


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    parts = (message.text or "").split(maxsplit=1)
    payload = parts[1].strip() if len(parts) > 1 else ""
    if payload == "paid" or payload.startswith("v_"):
        await handle_payment_return(message, payload)
        return

    if CFG.welcome_sticker_id and not CFG.welcome_sticker_id.endswith("..."):
        try:
            await message.answer_sticker(CFG.welcome_sticker_id)
        except Exception:
            pass

    ensure_user_exists(message.from_user.id, message.from_user.first_name, message.from_user.username)
    log_activity(message.from_user.id, "CMD_START")
    await send_main_menu(message)


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    current = await state.get_state()
    await state.clear()
    if current:
        kb = admin_kb() if message.from_user.id == CFG.admin_id else main_menu_kb(message.from_user.id)
        await message.answer("❌ Action cancelled.", reply_markup=kb, parse_mode="HTML")
    else:
        await send_main_menu(message)


@dp.callback_query(F.data == "back_main")
async def back_main(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    log_activity(call.from_user.id, "RETURN_MAIN_MENU")
    await send_main_menu(call)


# ==============================================================================
# 12. ADD BALANCE & RAZORPAY CHECKOUT
# ==============================================================================
@dp.callback_query(F.data == "menu_add_balance")
async def select_gateway_menu(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    log_activity(call.from_user.id, "VIEW_ADD_BALANCE")
    text = get_ui_text("add_balance_menu")
    rows = [
        [
            InlineKeyboardButton(
                text="RAZORPAY (UPI / NETBANKING)",
                callback_data="gateway_inr",
                icon_custom_emoji_id=get_emoji_icon("upi"),
                style="primary",
            )
        ],
        [
            InlineKeyboardButton(
                text="💳 DEBIT / CREDIT CARDS",
                callback_data="gateway_cards",
                style="primary",
            ),
            InlineKeyboardButton(
                text="⚡ VC GATEWAY",
                callback_data="gateway_vc",
                style="success",
            ),
        ],
        [
            InlineKeyboardButton(
                text="📱 PAYTM QR",
                callback_data="gateway_paytm",
                style="primary",
            ),
        ],
    ]
    if get_setting("binance_address", ""):
        rows.append([InlineKeyboardButton(text="🪙 BINANCE USDT", callback_data="gateway_crypto", style="primary")])
    rows.append(
        [
            InlineKeyboardButton(
                text="BACK",
                callback_data="back_main",
                icon_custom_emoji_id=get_emoji_icon("back"),
                style="danger",
            )
        ]
    )
    await safe_edit(call, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


def _amount_picker_kb(prefix: str, custom_cb: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="₹10", callback_data=f"{prefix}_10", style="primary"),
                InlineKeyboardButton(text="₹50", callback_data=f"{prefix}_50", style="primary"),
                InlineKeyboardButton(text="₹100", callback_data=f"{prefix}_100", style="primary"),
            ],
            [
                InlineKeyboardButton(text="₹200", callback_data=f"{prefix}_200", style="primary"),
                InlineKeyboardButton(text="₹500", callback_data=f"{prefix}_500", style="primary"),
            ],
            [
                InlineKeyboardButton(text="₹1000", callback_data=f"{prefix}_1000", style="primary"),
                InlineKeyboardButton(text="₹2000", callback_data=f"{prefix}_2000", style="primary"),
            ],
            [InlineKeyboardButton(text="✏️ Custom Amount", callback_data=custom_cb, style="primary")],
            [
                InlineKeyboardButton(
                    text="BACK",
                    callback_data="menu_add_balance",
                    icon_custom_emoji_id=get_emoji_icon("back"),
                    style="danger",
                )
            ],
        ]
    )


@dp.callback_query(F.data == "gateway_inr")
async def add_balance_inr(call: CallbackQuery) -> None:
    text = (
        "<blockquote>💵 <b>RAZORPAY DEPOSIT</b></blockquote>\n"
        f"Range: <code>₹{CFG.min_deposit:g} – ₹{CFG.max_deposit:,.0f}</code>\n\n"
        "<blockquote>"
        "▸ Instant UPI, NetBanking &amp; Wallets\n"
        "▸ Auto-credited immediately after payment"
        "</blockquote>"
    )
    await safe_edit(call, text, reply_markup=_amount_picker_kb("pay", "custom_deposit_keypad"))


@dp.callback_query(F.data == "gateway_cards")
async def add_balance_cards(call: CallbackQuery) -> None:
    text = (
        "<blockquote>💳 <b>CARD DEPOSIT (VISA / MC / RUPAY)</b></blockquote>\n"
        f"Range: <code>₹{CFG.min_deposit:g} – ₹{CFG.max_deposit:,.0f}</code>\n\n"
        "<blockquote>"
        "▸ Supports Credit &amp; Debit Cards\n"
        "▸ 3D-Secure Razorpay Checkout\n"
        "▸ Auto-credited immediately after payment"
        "</blockquote>"
    )
    await safe_edit(call, text, reply_markup=_amount_picker_kb("cardpay", "cards_custom_keypad"))


@dp.callback_query(F.data.in_(["custom_deposit_keypad", "paytm_custom_keypad", "cards_custom_keypad", "vc_custom_keypad"]))
async def show_custom_keypad(call: CallbackQuery, state: FSMContext) -> None:
    if call.data == "paytm_custom_keypad":
        mode, back_cb = "paytm", "gateway_paytm"
    elif call.data == "cards_custom_keypad":
        mode, back_cb = "cards", "gateway_cards"
    elif call.data == "vc_custom_keypad":
        mode, back_cb = "vc", "gateway_vc"
    else:
        mode, back_cb = "razorpay", "gateway_inr"
    await state.set_state(UserStates.custom_amount_input)
    await state.update_data(amount_str="0", kp_mode=mode)
    await show_keypad(call.message, "0", back_cb=back_cb)


async def show_keypad(message: Message, amount_str: str = "0", back_cb: str = "gateway_inr") -> None:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="      1      ", callback_data="kp_1", style="primary"),
                InlineKeyboardButton(text="      2      ", callback_data="kp_2", style="primary"),
                InlineKeyboardButton(text="      3      ", callback_data="kp_3", style="primary"),
            ],
            [
                InlineKeyboardButton(text="      4      ", callback_data="kp_4", style="primary"),
                InlineKeyboardButton(text="      5      ", callback_data="kp_5", style="primary"),
                InlineKeyboardButton(text="      6      ", callback_data="kp_6", style="primary"),
            ],
            [
                InlineKeyboardButton(text="      7      ", callback_data="kp_7", style="primary"),
                InlineKeyboardButton(text="      8      ", callback_data="kp_8", style="primary"),
                InlineKeyboardButton(text="      9      ", callback_data="kp_9", style="primary"),
            ],
            [
                InlineKeyboardButton(text="    ⌫    ", callback_data="kp_backspace", style="danger"),
                InlineKeyboardButton(text="      0      ", callback_data="kp_0", style="primary"),
                InlineKeyboardButton(text="    C    ", callback_data="kp_clear", style="danger"),
            ],
            [InlineKeyboardButton(text=f"✅ Confirm (₹{amount_str})", callback_data="kp_confirm", style="success")],
            [
                InlineKeyboardButton(
                    text="Cancel",
                    callback_data=back_cb,
                    icon_custom_emoji_id=get_emoji_icon("back"),
                    style="danger",
                )
            ],
        ]
    )
    await safe_edit(message, f"💵 <b>Enter Amount (₹):</b>\n\nCurrent: ₹{amount_str}", reply_markup=kb)


@dp.callback_query(F.data.startswith("kp_"), UserStates.custom_amount_input)
async def keypad_handler(call: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    amount_str = data.get("amount_str", "0")
    action = call.data.split("_", 1)[1]

    if action == "confirm":
        if amount_str == "0":
            await call.answer("Amount cannot be zero.", show_alert=True)
            return
        try:
            amount = float(amount_str)
        except ValueError:
            await call.answer("Invalid amount.", show_alert=True)
            return
        if amount < CFG.min_deposit:
            await call.answer(f"Minimum deposit is ₹{CFG.min_deposit:g}.", show_alert=True)
            return
        if amount > CFG.max_deposit:
            await call.answer(f"Maximum deposit is ₹{CFG.max_deposit:,.0f}.", show_alert=True)
            return
        kp_mode = data.get("kp_mode", "razorpay")
        await state.clear()
        if kp_mode == "paytm":
            await safe_edit(call, "⏳ <b>Generating Paytm QR code...</b>")
            await generate_paytm_qr_order(call.from_user.id, amount, call.message)
        elif kp_mode == "vc":
            await safe_edit(call, "⏳ <b>Generating VC Gateway QR code...</b>")
            await generate_vc_qr_order(call.from_user.id, amount, call.message)
        elif kp_mode == "cards":
            await safe_edit(call, "⏳ <b>Creating secure Card checkout link...</b>")
            await generate_razorpay_order(call.from_user.id, amount, call.message, cards_only=True)
        else:
            await safe_edit(call, "⏳ <b>Creating secure Razorpay link...</b>")
            await generate_razorpay_order(call.from_user.id, amount, call.message, cards_only=False)
        return

    if action == "backspace":
        amount_str = amount_str[:-1] if len(amount_str) > 1 else "0"
    elif action == "clear":
        amount_str = "0"
    elif action.isdigit():
        amount_str = action if amount_str == "0" else amount_str + action
        if len(amount_str) > 6 or float(amount_str) > CFG.max_deposit:
            await call.answer(f"Maximum deposit is ₹{CFG.max_deposit:,.0f}.", show_alert=True)
            return

    await state.update_data(amount_str=amount_str)
    kp_mode = data.get("kp_mode", "razorpay")
    back_cb = {
        "paytm": "gateway_paytm",
        "cards": "gateway_cards",
        "vc": "gateway_vc",
    }.get(kp_mode, "gateway_inr")
    await show_keypad(call.message, amount_str, back_cb=back_cb)
    await call.answer()


@dp.callback_query(F.data.regexp(r"^(?:pay|cardpay)_\d+(?:\.\d+)?$"))
async def process_razorpay_payment_callback(call: CallbackQuery) -> None:
    prefix, amt_str = call.data.split("_", 1)
    cards_only = prefix == "cardpay"
    try:
        inr_amount = float(amt_str)
    except ValueError:
        await call.answer("Invalid amount.", show_alert=True)
        return
    if not (CFG.min_deposit <= inr_amount <= CFG.max_deposit):
        await call.answer(f"Deposit must be between ₹{CFG.min_deposit:g} and ₹{CFG.max_deposit:,.0f}.", show_alert=True)
        return
    await safe_edit(call, "⏳ <b>Creating secure Card checkout link...</b>" if cards_only else "⏳ <b>Creating secure Razorpay link...</b>")
    await generate_razorpay_order(call.from_user.id, inr_amount, call.message, cards_only=cards_only)


async def generate_razorpay_order(user_id: int, inr_amount: float, message_obj: Message, cards_only: bool = False) -> None:
    back_target = "gateway_cards" if cards_only else "gateway_inr"
    if not (CFG.min_deposit <= inr_amount <= CFG.max_deposit):
        await safe_edit(
            message_obj,
            f"❌ Deposit must be between ₹{CFG.min_deposit:g} and ₹{CFG.max_deposit:,.0f}.",
            reply_markup=back_kb(back_target),
        )
        return
    key_id, key_secret = get_razorpay_creds()
    if not key_id or not key_secret:
        await safe_edit(
            message_obj,
            "⚠️ Razorpay gateway is currently offline. Admin needs to set Key ID & Secret.",
            reply_markup=back_kb(back_target),
        )
        return

    result = await create_razorpay_order(user_id, inr_amount, cards_only=cards_only)
    if "_local_error" in result:
        error_msg = esc(result["_local_error"])
        await safe_edit(message_obj, f"❌ <b>Gateway Error:</b> {error_msg}", reply_markup=back_kb("gateway_inr"))
        return

    order_id = result.get("id")
    checkout_url = result.get("short_url")
    if not order_id or not checkout_url:
        await safe_edit(
            message_obj,
            "❌ <b>Gateway Error:</b> invalid order response. Please try again.",
            reply_markup=back_kb("gateway_inr"),
        )
        return

    now = int(time.time())
    expires_ts = int(result.get("expire_by") or (now + CFG.order_valid_seconds))
    db_query(
        "INSERT OR REPLACE INTO transactions "
        "(order_id, user_id, amount_inr, status, timestamp, qr_url, upi_id, expires_at, checkout_url, chat_id, message_id) "
        "VALUES (?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?)",
        (
            order_id,
            user_id,
            inr_amount,
            now,
            None,
            None,
            expires_ts,
            checkout_url,
            message_obj.chat.id,
            message_obj.message_id,
        ),
    )

    minutes = max(1, round((expires_ts - now) / 60))
    title = "💳 <b>CARD CHECKOUT READY</b>" if cards_only else "🧾 <b>RAZORPAY CHECKOUT READY</b>"
    method_hint = "Visa, Mastercard, or RuPay Card" if cards_only else "UPI, NetBanking, or Wallet"
    text = (
        f"<blockquote>{title}</blockquote>\n"
        f"<blockquote>"
        f"💵 <b>Amount:</b> <code>{fmt_curr(inr_amount)}</code>\n"
        f"🆔 <b>Link ID:</b> <code>{esc(order_id)}</code>\n"
        f"⏳ <b>Expires in:</b> {minutes} mins"
        f"</blockquote>\n\n"
        f"<blockquote>"
        f"▸ 1. Tap <b>Pay Now</b> and complete via {method_hint}\n"
        f"▸ 2. Return to the bot automatically after checkout\n"
        f"▸ 3. Balance credits instantly (or tap <b>Verify Payment</b>)"
        f"</blockquote>"
    )
    log_activity(user_id, "GENERATE_INVOICE_RAZORPAY", f"Amount: {inr_amount}, Link ID: {order_id}")
    await safe_edit(message_obj, text, reply_markup=_pay_kb(order_id, checkout_url))


@dp.callback_query(F.data.startswith("verify_"))
async def manual_verify_callback(call: CallbackQuery) -> None:
    order_id = call.data.split("_", 1)[1]
    await run_payment_verification(call.from_user.id, order_id, call)

# ==============================================================================
# 12B. PAYTM QR CODE PAYMENT FLOW
# ==============================================================================
def get_paytm_creds() -> Tuple[str, str]:
    upi_id = ""
    for val in (get_setting("paytm_upi_id", ""), CFG.paytm_upi_id):
        val = (val or "").strip()
        if val and not val.startswith("YOUR_"):
            upi_id = val
            break
    merchant_name = (get_setting("paytm_merchant_name", "") or CFG.paytm_merchant_name or "Merchant").strip()
    return upi_id, merchant_name


async def build_paytm_qr_bytes(upi_uri: str) -> Optional[bytes]:
    try:
        import qrcode  # type: ignore

        qr = qrcode.QRCode(version=1, box_size=10, border=3)
        qr.add_data(upi_uri)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        pass

    qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=450x450&data={quote(upi_uri, safe='')}"
    try:
        session = get_http_session()
        async with session.get(qr_url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status == 200:
                return await resp.read()
    except Exception as e:
        logger.error("QR generation fallback failed: %s", e)
    return None


@dp.callback_query(F.data == "gateway_paytm")
async def add_balance_paytm(call: CallbackQuery) -> None:
    upi_id, _ = get_paytm_creds()
    if not upi_id:
        await safe_edit(
            call,
            "⚠️ Paytm QR gateway is currently offline. Admin needs to set the Paytm UPI ID.",
            reply_markup=back_kb("menu_add_balance"),
        )
        return

    text = (
        "<blockquote>📱 <b>PAYTM QR DEPOSIT</b></blockquote>\n"
        f"Range: <code>₹{CFG.min_deposit:g} – ₹{CFG.max_deposit:,.0f}</code>\n\n"
        "<blockquote>"
        "▸ Scan the generated QR with Paytm or any UPI app\n"
        "▸ Submit your 12-digit UTR for fast verification"
        "</blockquote>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="₹10", callback_data="paytm_10", style="primary"),
                InlineKeyboardButton(text="₹50", callback_data="paytm_50", style="primary"),
                InlineKeyboardButton(text="₹100", callback_data="paytm_100", style="primary"),
            ],
            [
                InlineKeyboardButton(text="₹200", callback_data="paytm_200", style="primary"),
                InlineKeyboardButton(text="₹500", callback_data="paytm_500", style="primary"),
            ],
            [
                InlineKeyboardButton(text="₹1000", callback_data="paytm_1000", style="primary"),
                InlineKeyboardButton(text="₹2000", callback_data="paytm_2000", style="primary"),
            ],
            [InlineKeyboardButton(text="✏️ Custom Amount", callback_data="paytm_custom_keypad", style="primary")],
            [
                InlineKeyboardButton(
                    text="Back",
                    callback_data="menu_add_balance",
                    icon_custom_emoji_id=get_emoji_icon("back"),
                    style="danger",
                )
            ],
        ]
    )
    await safe_edit(call, text, reply_markup=kb)


@dp.callback_query(F.data.regexp(r"^paytm_\d+(?:\.\d+)?$"))
async def process_paytm_amount_callback(call: CallbackQuery) -> None:
    try:
        inr_amount = float(call.data.split("_", 1)[1])
    except ValueError:
        await call.answer("Invalid amount.", show_alert=True)
        return
    if not (CFG.min_deposit <= inr_amount <= CFG.max_deposit):
        await call.answer(f"Deposit must be between ₹{CFG.min_deposit:g} and ₹{CFG.max_deposit:,.0f}.", show_alert=True)
        return
    await safe_edit(call, "⏳ <b>Generating Paytm QR code...</b>")
    await generate_paytm_qr_order(call.from_user.id, inr_amount, call.message)


async def generate_paytm_qr_order(user_id: int, inr_amount: float, message_obj: Message) -> None:
    if not (CFG.min_deposit <= inr_amount <= CFG.max_deposit):
        await safe_edit(
            message_obj,
            f"❌ Deposit must be between ₹{CFG.min_deposit:g} and ₹{CFG.max_deposit:,.0f}.",
            reply_markup=back_kb("gateway_paytm"),
        )
        return

    upi_id, merchant_name = get_paytm_creds()
    if not upi_id:
        await safe_edit(
            message_obj,
            "⚠️ Paytm QR gateway is currently offline. Admin needs to set the Paytm UPI ID.",
            reply_markup=back_kb("gateway_paytm"),
        )
        return

    now = int(time.time())
    order_id = f"PAYTM_{user_id}_{now}"
    upi_uri = (
        f"upi://pay?pa={quote(upi_id, safe='')}"
        f"&pn={quote(merchant_name, safe='')}"
        f"&am={inr_amount:.2f}"
        f"&cu=INR"
        f"&tn={quote(order_id, safe='')}"
        f"&tr={quote(order_id, safe='')}"
    )

    qr_bytes = await build_paytm_qr_bytes(upi_uri)
    if not qr_bytes:
        await safe_edit(
            message_obj,
            "❌ <b>Could not generate Paytm QR image.</b> Please try again or use Razorpay.",
            reply_markup=back_kb("gateway_paytm"),
        )
        return

    caption = (
        "<blockquote>📱 <b>PAYTM QR PAYMENT</b></blockquote>\n"
        f"<blockquote>"
        f"💵 <b>Amount:</b> <code>{fmt_curr(inr_amount)}</code>\n"
        f"🆔 <b>Order ID:</b> <code>{esc(order_id)}</code>\n"
        f"🏦 <b>UPI ID:</b> <code>{esc(upi_id)}</code>"
        f"</blockquote>\n\n"
        f"<blockquote>"
        f"▸ 1. Scan QR in <b>Paytm</b> or any UPI app\n"
        f"▸ 2. Pay exact <b>{fmt_curr(inr_amount)}</b>\n"
        f"▸ 3. Tap <b>I Have Paid</b> &amp; enter your 12-digit UTR"
        f"</blockquote>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ I Have Paid (Submit UTR)", callback_data=f"paytm_submit_{order_id}", style="success")],
            [
                InlineKeyboardButton(
                    text="Cancel",
                    callback_data=f"paytm_cancel_{order_id}",
                    icon_custom_emoji_id=get_emoji_icon("back"),
                    style="danger",
                )
            ],
        ]
    )

    try:
        await message_obj.delete()
    except Exception:
        pass

    sent_msg = await bot.send_photo(
        chat_id=message_obj.chat.id,
        photo=BufferedInputFile(qr_bytes, filename=f"{order_id}.png"),
        caption=caption,
        reply_markup=kb,
        parse_mode="HTML",
    )

    db_query(
        "INSERT OR REPLACE INTO transactions "
        "(order_id, user_id, amount_inr, status, timestamp, qr_url, upi_id, expires_at, checkout_url, chat_id, message_id) "
        "VALUES (?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?)",
        (
            order_id,
            user_id,
            inr_amount,
            now,
            None,
            upi_id,
            now + 1800,
            None,
            sent_msg.chat.id,
            sent_msg.message_id,
        ),
    )
    log_activity(user_id, "GENERATE_INVOICE_PAYTM_QR", f"Amount: {inr_amount}, Order ID: {order_id}")


@dp.callback_query(F.data.startswith("paytm_cancel_"))
async def paytm_cancel_callback(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    order_id = call.data.split("paytm_cancel_", 1)[1]
    db_query("UPDATE transactions SET status='cancelled' WHERE order_id=? AND user_id=? AND status='pending'", (order_id, call.from_user.id))
    try:
        await call.message.delete()
    except Exception:
        pass
    await bot.send_message(
        call.from_user.id,
        "❌ Paytm QR deposit cancelled.",
        reply_markup=back_kb("menu_add_balance"),
        parse_mode="HTML",
    )


@dp.callback_query(F.data.startswith("paytm_submit_"))
async def paytm_submit_utr_prompt(call: CallbackQuery, state: FSMContext) -> None:
    order_id = call.data.split("paytm_submit_", 1)[1]
    txn = db_query(
        "SELECT user_id, amount_inr, status FROM transactions WHERE order_id=?",
        (order_id,),
        fetchone=True,
        commit=False,
    )
    if not txn or txn["user_id"] != call.from_user.id:
        await call.answer("❌ Invalid order.", show_alert=True)
        return
    if txn["status"] == "paid":
        await call.answer("✅ This order is already paid and credited!", show_alert=True)
        return
    if txn["status"] == "pending_review":
        await call.answer("⏳ UTR already submitted and awaiting admin verification.", show_alert=True)
        return

    await state.set_state(UserStates.wait_for_paytm_utr)
    await state.update_data(paytm_order_id=order_id)
    await call.answer()
    await bot.send_message(
        call.from_user.id,
        f"🧾 <b>Submit Paytm UTR / Reference ID</b>\n\n"
        f"🆔 <b>Order:</b> <code>{esc(order_id)}</code>\n"
        f"💵 <b>Amount:</b> {fmt_curr(safe_float(txn['amount_inr']))}\n\n"
        f"Please reply with your <b>12-digit UTR / UPI Reference Number</b>:\n"
        f"<i>(Type /cancel to abort)</i>",
        parse_mode="HTML",
    )


@dp.message(UserStates.wait_for_paytm_utr)
async def process_paytm_utr(m: Message, state: FSMContext) -> None:
    utr = re.sub(r"\s+", "", (m.text or "").strip())
    user_id = m.from_user.id
    order_id = (await state.get_data()).get("paytm_order_id", "")

    if not re.match(r"^[A-Za-z0-9]{8,30}$", utr):
        await m.answer("❌ Invalid UTR format. Send your 12-digit UTR / UPI Reference Number (alphanumeric, 8-30 chars) or /cancel.")
        return

    dup = db_query(
        "SELECT order_id FROM transactions WHERE utr=? AND status IN ('paid', 'pending_review') AND order_id!=?",
        (utr, order_id),
        fetchone=True,
        commit=False,
    )
    if dup:
        await m.answer("⚠️ This UTR has already been submitted or credited!", reply_markup=back_kb("menu_add_balance"), parse_mode="HTML")
        await state.clear()
        return

    txn = db_query(
        "SELECT user_id, amount_inr, status, chat_id, message_id FROM transactions WHERE order_id=?",
        (order_id,),
        fetchone=True,
        commit=False,
    )
    if not txn or txn["user_id"] != user_id or txn["status"] == "paid":
        await m.answer("❌ Order not found or already processed.", reply_markup=back_kb("menu_add_balance"), parse_mode="HTML")
        await state.clear()
        return

    amount = safe_float(txn["amount_inr"])
    db_query("UPDATE transactions SET status='pending_review', utr=? WHERE order_id=?", (utr, order_id))
    await state.clear()
    await _drop_payment_message(txn["chat_id"], txn["message_id"])

    await m.answer(
        f"⏳ <b>UTR SUBMITTED FOR VERIFICATION!</b>\n\n"
        f"💵 <b>Amount:</b> {fmt_curr(amount)}\n"
        f"🧾 <b>UTR:</b> <code>{esc(utr)}</code>\n"
        f"🆔 <b>Order:</b> <code>{esc(order_id)}</code>\n\n"
        "<i>Admin has been notified. Your wallet will be credited as soon as it is verified.</i>",
        reply_markup=main_menu_kb(user_id),
        parse_mode="HTML",
    )

    u = db_query("SELECT first_name, username FROM users WHERE user_id=?", (user_id,), fetchone=True, commit=False)
    uname = f"@{esc(u['username'])}" if u and u["username"] else "None"
    fname = esc(u["first_name"]) if u else "Unknown"
    admin_kb_review = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=f"✅ Approve {fmt_curr(amount)}", callback_data=f"paytm_approve_{order_id}", style="success"),
                InlineKeyboardButton(text="❌ Reject", callback_data=f"paytm_reject_{order_id}", style="danger"),
            ]
        ]
    )
    try:
        await bot.send_message(
            CFG.admin_id,
            f"📱 <b>NEW PAYTM QR DEPOSIT REQUEST</b>\n━━━━━━━━━━━━━━━━━━\n"
            f"👤 <b>User:</b> {fname} ({uname})\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
            f"💵 <b>Amount:</b> {fmt_curr(amount)}\n"
            f"🧾 <b>UTR:</b> <code>{esc(utr)}</code>\n"
            f"🆔 <b>Order ID:</b> <code>{esc(order_id)}</code>",
            reply_markup=admin_kb_review,
            parse_mode="HTML",
        )
    except Exception as e:
        logger.error("Failed to notify admin for Paytm UTR: %s", e)

    log_activity(user_id, "PAYTM_UTR_SUBMITTED", f"Order: {order_id}, Amount: {amount}, UTR: {utr}")


@dp.callback_query(F.data.startswith("paytm_approve_"))
async def admin_paytm_approve(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    order_id = call.data.split("paytm_approve_", 1)[1]
    txn = db_query(
        "SELECT user_id, amount_inr, status, utr FROM transactions WHERE order_id=?",
        (order_id,),
        fetchone=True,
        commit=False,
    )
    if not txn:
        await call.answer("❌ Order not found.", show_alert=True)
        return
    if txn["status"] == "paid":
        await call.answer("✅ Already approved and credited.", show_alert=True)
        return

    owner_id = txn["user_id"]
    amount = safe_float(txn["amount_inr"])
    utr = str(txn["utr"] or order_id)
    credited = credit_if_unpaid(order_id, owner_id, amount, utr)
    if not credited:
        await call.answer("⚠️ Could not credit (duplicate UTR or already paid).", show_alert=True)
        return

    bal_row = db_query("SELECT balance FROM users WHERE user_id=?", (owner_id,), fetchone=True, commit=False)
    balance = safe_float(bal_row["balance"]) if bal_row else 0.0

    await safe_edit(
        call,
        f"✅ <b>APPROVED &amp; CREDITED</b>\n\n"
        f"👤 User: <code>{owner_id}</code>\n"
        f"💵 Amount: {fmt_curr(amount)}\n"
        f"🧾 UTR: <code>{esc(utr)}</code>",
    )
    try:
        await bot.send_message(
            owner_id,
            _success_text(amount, utr, "PAYTM QR", datetime.now().strftime("%d-%m-%Y %I:%M %p"), balance, auto=False),
            reply_markup=back_kb(),
            parse_mode="HTML",
        )
    except Exception as e:
        logger.warning("Could not notify user %s on Paytm approval: %s", owner_id, e)

    log_activity(owner_id, "DEPOSIT_SUCCESS", f"Amount: {amount}, Gateway: Paytm QR, Order: {order_id}, UTR: {utr}")
    await call.answer("✅ Approved!", show_alert=False)


@dp.callback_query(F.data.startswith("paytm_reject_"))
async def admin_paytm_reject(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    order_id = call.data.split("paytm_reject_", 1)[1]
    txn = db_query("SELECT user_id, amount_inr, status, utr FROM transactions WHERE order_id=?", (order_id,), fetchone=True, commit=False)
    if not txn:
        await call.answer("❌ Order not found.", show_alert=True)
        return
    if txn["status"] == "paid":
        await call.answer("⚠️ Already paid; cannot reject.", show_alert=True)
        return

    db_query("UPDATE transactions SET status='rejected' WHERE order_id=?", (order_id,))
    owner_id = txn["user_id"]
    await safe_edit(
        call,
        f"❌ <b>REJECTED</b>\n\n"
        f"👤 User: <code>{owner_id}</code>\n"
        f"💵 Amount: {fmt_curr(safe_float(txn['amount_inr']))}\n"
        f"🧾 UTR: <code>{esc(txn['utr'])}</code>",
    )
    try:
        await bot.send_message(
            owner_id,
            f"❌ <b>Paytm QR Deposit Rejected</b>\n\n"
            f"Order <code>{esc(order_id)}</code> (UTR: <code>{esc(txn['utr'])}</code>) could not be verified.\n"
            f"Contact support if you already paid: {esc(CFG.admin_contact)}",
            reply_markup=back_kb("menu_add_balance"),
            parse_mode="HTML",
        )
    except Exception:
        pass
    log_activity(owner_id, "PAYTM_UTR_REJECTED", f"Order: {order_id}, UTR: {txn['utr']}")
    await call.answer("❌ Rejected.", show_alert=False)




# ==============================================================================
# 12C. VC GATEWAY PAYMENT FLOW (vcgatewaypro.com)
# ==============================================================================
_VC_MIN_GAP = 3.0
_vc_cache: Dict[str, Tuple[float, Tuple[str, Dict[str, Any], str]]] = {}


def get_vc_creds() -> Tuple[str, str, str]:
    api_key = ""
    for val in (get_setting("vc_api_key", ""), CFG.vc_api_key):
        val = (val or "").strip()
        if val and not val.startswith("YOUR_"):
            api_key = val
            break

    upi_id = ""
    for val in (get_setting("vc_upi_id", ""), CFG.vc_upi_id, get_setting("paytm_upi_id", ""), CFG.paytm_upi_id):
        val = (val or "").strip()
        if val and not val.startswith("YOUR_"):
            upi_id = val
            break

    merchant_name = (get_setting("vc_merchant_name", "") or CFG.vc_merchant_name or "Payee").strip()
    return api_key, upi_id, merchant_name


def generate_vc_order_id() -> str:
    date_part = datetime.now().strftime("%y%m%d")
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    rand_part = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"ORD{date_part}{rand_part}"


def _vc_amount_str(amount: float) -> str:
    return str(int(amount)) if float(amount).is_integer() else f"{amount:.2f}"


def _vc_expired_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ New VC Deposit", callback_data="gateway_vc", style="primary")],
            [
                InlineKeyboardButton(
                    text="BACK",
                    callback_data="back_main",
                    icon_custom_emoji_id=get_emoji_icon("back"),
                    style="danger",
                )
            ],
        ]
    )


async def verify_vc_payment(order_id: str, amount: float) -> Tuple[str, Dict[str, Any], str]:
    now = time.monotonic()
    cached = _vc_cache.get(order_id)
    if cached and (now - cached[0]) < _VC_MIN_GAP:
        return cached[1]

    api_key, _, _ = get_vc_creds()
    if not api_key:
        return "error", {}, "VC Gateway API key not configured"

    params = {
        "api_key": api_key,
        "order_id": order_id,
        "amount": _vc_amount_str(amount),
    }
    session = get_http_session()
    try:
        async with session.get(
            CFG.vc_api_url,
            params=params,
            timeout=aiohttp.ClientTimeout(total=20),
        ) as resp:
            raw_text = await resp.text()
            try:
                data = json.loads(raw_text)
            except ValueError:
                upper_raw = raw_text.strip().upper()
                if "SUCCESS" in upper_raw:
                    res: Tuple[str, Dict[str, Any], str] = ("success", {"status": "SUCCESS"}, "")
                elif "PENDING" in upper_raw:
                    res = ("pending", {"status": "PENDING"}, "")
                elif "FAILED" in upper_raw:
                    res = ("failed", {"status": "FAILED"}, "Payment verification failed")
                else:
                    res = ("error", {}, f"Invalid gateway response (HTTP {resp.status})")
                _vc_cache[order_id] = (time.monotonic(), res)
                return res

            if not isinstance(data, dict):
                return "error", {}, "Unexpected gateway response"

            st = str(data.get("status") or data.get("payment_status") or data.get("state") or "").strip().upper()
            if st in ("SUCCESS", "PAID", "COMPLETED"):
                res = ("success", data, "")
            elif st == "PENDING":
                res = ("pending", data, "")
            elif st in ("FAILED", "EXPIRED", "CANCELLED"):
                res = ("failed", data, str(data.get("message") or "Payment verification failed"))
            elif st in ("INVALID", "NOT_FOUND"):
                res = ("not_found", data, str(data.get("message") or st))
            else:
                res = ("error", data, str(data.get("message") or f"Unknown status: {st or 'empty'}"))

            _vc_cache[order_id] = (time.monotonic(), res)
            if len(_vc_cache) > 500:
                for k in sorted(_vc_cache, key=lambda x: _vc_cache[x][0])[:250]:
                    _vc_cache.pop(k, None)
            return res
    except asyncio.TimeoutError:
        return "error", {}, "Gateway timeout, please try again"
    except Exception as e:
        logger.error("VC Gateway request failed (%s): %s", order_id, type(e).__name__)
        return "error", {}, "Could not reach VC Gateway"


async def finalize_vc_payment(order_id: str, gw_data: Dict[str, Any], source: str) -> Optional[Dict[str, Any]]:
    txn = db_query(
        "SELECT user_id, amount_inr, chat_id, message_id FROM transactions WHERE order_id=?",
        (order_id,),
        fetchone=True,
        commit=False,
    )
    if not txn:
        return None
    owner_id = txn["user_id"]
    amount = safe_float(gw_data.get("amount"), safe_float(txn["amount_inr"]))
    if amount <= 0:
        amount = safe_float(txn["amount_inr"])

    payment_ref = str(
        gw_data.get("utr")
        or gw_data.get("txn_id")
        or gw_data.get("rrn")
        or gw_data.get("transaction_id")
        or order_id
    )
    credited = credit_if_unpaid(order_id, owner_id, amount, payment_ref)
    bal_row = db_query("SELECT balance FROM users WHERE user_id=?", (owner_id,), fetchone=True, commit=False)
    balance = safe_float(bal_row["balance"]) if bal_row else 0.0
    ptime = datetime.now().strftime("%d-%m-%Y %I:%M %p")
    text = _success_text(amount, payment_ref, "VC GATEWAY UPI", ptime, balance, auto=(source == "auto"))
    result = {"amount": amount, "payment_id": payment_ref, "balance": balance, "text": text, "credited": credited, "owner": owner_id}
    if not credited:
        return result

    await _drop_payment_message(txn["chat_id"], txn["message_id"])
    try:
        await bot.send_message(owner_id, text, reply_markup=back_kb(), parse_mode="HTML")
    except Exception as e:
        logger.warning("Could not notify user %s on VC payment: %s", owner_id, e)

    await send_advanced_notification(owner_id, "DEPOSIT", amount, product=payment_ref, gateway="VC Gateway")
    log_activity(owner_id, "DEPOSIT_SUCCESS", f"Amount: {amount}, Gateway: VC Gateway ({source}), Order: {order_id}, Ref: {payment_ref}")
    return result


@dp.callback_query(F.data == "gateway_vc")
async def add_balance_vc(call: CallbackQuery) -> None:
    api_key, upi_id, _ = get_vc_creds()
    if not api_key or not upi_id:
        await safe_edit(
            call,
            "⚠️ VC Gateway is currently offline. Admin needs to configure the VC API Key &amp; UPI ID.",
            reply_markup=back_kb("menu_add_balance"),
        )
        return

    text = (
        "<blockquote>⚡ <b>VC GATEWAY (UPI QR)</b></blockquote>\n"
        f"Range: <code>₹{CFG.min_deposit:g} – ₹{CFG.max_deposit:,.0f}</code>\n\n"
        "<blockquote>"
        "▸ Instant UPI QR — Paytm, PhonePe, GPay &amp; BHIM\n"
        "▸ Auto-verified &amp; credited to your wallet"
        "</blockquote>"
    )
    await safe_edit(call, text, reply_markup=_amount_picker_kb("vcpay", "vc_custom_keypad"))


@dp.callback_query(F.data.regexp(r"^vcpay_\d+(?:\.\d+)?$"))
async def process_vc_amount_callback(call: CallbackQuery) -> None:
    try:
        inr_amount = float(call.data.split("_", 1)[1])
    except ValueError:
        await call.answer("Invalid amount.", show_alert=True)
        return
    if not (CFG.min_deposit <= inr_amount <= CFG.max_deposit):
        await call.answer(f"Deposit must be between ₹{CFG.min_deposit:g} and ₹{CFG.max_deposit:,.0f}.", show_alert=True)
        return
    await safe_edit(call, "⏳ <b>Generating VC Gateway QR code...</b>")
    await generate_vc_qr_order(call.from_user.id, inr_amount, call.message)


async def generate_vc_qr_order(user_id: int, inr_amount: float, message_obj: Message) -> None:
    if not (CFG.min_deposit <= inr_amount <= CFG.max_deposit):
        await safe_edit(
            message_obj,
            f"❌ Deposit must be between ₹{CFG.min_deposit:g} and ₹{CFG.max_deposit:,.0f}.",
            reply_markup=back_kb("gateway_vc"),
        )
        return

    api_key, upi_id, merchant_name = get_vc_creds()
    if not api_key or not upi_id:
        await safe_edit(
            message_obj,
            "⚠️ VC Gateway is currently offline. Admin needs to configure the VC API Key &amp; UPI ID.",
            reply_markup=back_kb("gateway_vc"),
        )
        return

    now = int(time.time())
    expires_ts = now + CFG.vc_valid_seconds
    order_id = generate_vc_order_id()
    amt_str = _vc_amount_str(inr_amount)
    upi_uri = (
        f"upi://pay?pa={quote(upi_id, safe='')}"
        f"&pn={quote(merchant_name, safe='')}"
        f"&am={amt_str}"
        f"&cu=INR"
        f"&tn={quote(order_id, safe='')}"
    )

    qr_bytes = await build_paytm_qr_bytes(upi_uri)
    if not qr_bytes:
        await safe_edit(
            message_obj,
            "❌ <b>Could not generate VC Gateway QR image.</b> Please try again.",
            reply_markup=back_kb("gateway_vc"),
        )
        return

    minutes = max(1, round(CFG.vc_valid_seconds / 60))
    caption = (
        "<blockquote>⚡ <b>VC GATEWAY UPI PAYMENT</b></blockquote>\n"
        f"<blockquote>"
        f"💵 <b>Amount:</b> <code>{fmt_curr(inr_amount)}</code>\n"
        f"🆔 <b>Order ID:</b> <code>{esc(order_id)}</code>\n"
        f"🏦 <b>UPI ID:</b> <code>{esc(upi_id)}</code>\n"
        f"⏳ <b>Expires in:</b> {minutes} mins"
        f"</blockquote>\n\n"
        f"<blockquote>"
        f"▸ 1. Scan QR with <b>Paytm, PhonePe, GPay</b> or any UPI app\n"
        f"▸ 2. Pay exact <b>{fmt_curr(inr_amount)}</b>\n"
        f"▸ 3. Auto-credits in seconds (or tap <b>Verify Payment</b>)"
        f"</blockquote>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Verify Payment", callback_data=f"vc_verify_{order_id}", style="success")],
            [
                InlineKeyboardButton(
                    text="Cancel",
                    callback_data=f"vc_cancel_{order_id}",
                    icon_custom_emoji_id=get_emoji_icon("back"),
                    style="danger",
                )
            ],
        ]
    )

    try:
        await message_obj.delete()
    except Exception:
        pass

    sent_msg = await bot.send_photo(
        chat_id=message_obj.chat.id,
        photo=BufferedInputFile(qr_bytes, filename=f"{order_id}.png"),
        caption=caption,
        reply_markup=kb,
        parse_mode="HTML",
    )

    db_query(
        "INSERT OR REPLACE INTO transactions "
        "(order_id, user_id, amount_inr, status, timestamp, qr_url, upi_id, expires_at, checkout_url, chat_id, message_id) "
        "VALUES (?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?)",
        (
            order_id,
            user_id,
            inr_amount,
            now,
            None,
            upi_id,
            expires_ts,
            None,
            sent_msg.chat.id,
            sent_msg.message_id,
        ),
    )
    log_activity(user_id, "GENERATE_INVOICE_VC", f"Amount: {inr_amount}, Order ID: {order_id}")


@dp.callback_query(F.data.startswith("vc_verify_"))
async def vc_verify_callback(call: CallbackQuery) -> None:
    order_id = call.data.split("vc_verify_", 1)[1]
    user_id = call.from_user.id
    txn = db_query(
        "SELECT user_id, amount_inr, status, expires_at, chat_id, message_id FROM transactions WHERE order_id=?",
        (order_id,),
        fetchone=True,
        commit=False,
    )
    if not txn or txn["user_id"] != user_id:
        await call.answer("❌ Invalid order. Please create a new deposit.", show_alert=True)
        return
    if txn["status"] == "paid":
        bal = db_query("SELECT balance FROM users WHERE user_id=?", (user_id,), fetchone=True, commit=False)
        await _drop_payment_message(txn["chat_id"], txn["message_id"])
        await bot.send_message(
            user_id,
            f"✅ This payment was already credited to your wallet.\n💰 <b>Balance:</b> {fmt_curr(safe_float(bal['balance']) if bal else 0)}",
            reply_markup=back_kb(),
            parse_mode="HTML",
        )
        return

    try:
        await call.answer("🔍 Checking VC Gateway payment...")
    except Exception:
        pass

    state, data, msg = await verify_vc_payment(order_id, safe_float(txn["amount_inr"]))
    if state == "success":
        await finalize_vc_payment(order_id, data, "callback")
        return

    expires_at = txn["expires_at"]
    past_expiry = bool(expires_at) and time.time() > expires_at + CFG.expiry_grace_seconds
    if state == "failed" or past_expiry:
        db_query("UPDATE transactions SET status='expired' WHERE order_id=? AND status='pending'", (order_id,))
        await _drop_payment_message(txn["chat_id"], txn["message_id"])
        await bot.send_message(
            user_id,
            "⏳ <b>VC Gateway payment expired or failed</b>\n\nNo payment was confirmed for this order. Please create a new deposit.",
            reply_markup=_vc_expired_kb(),
            parse_mode="HTML",
        )
        return

    if state in ("pending", "not_found"):
        await call.answer(
            "⏳ Payment not received yet.\nScan & pay the QR first, then wait 10-20 seconds and tap Verify again.",
            show_alert=True,
        )
        return

    await call.answer(f"⚠️ {msg or 'Gateway busy'}\nPlease try again in a few seconds.", show_alert=True)


@dp.callback_query(F.data.startswith("vc_cancel_"))
async def vc_cancel_callback(call: CallbackQuery) -> None:
    order_id = call.data.split("vc_cancel_", 1)[1]
    db_query(
        "UPDATE transactions SET status='cancelled' WHERE order_id=? AND user_id=? AND status='pending'",
        (order_id, call.from_user.id),
    )
    try:
        await call.message.delete()
    except Exception:
        pass
    await bot.send_message(
        call.from_user.id,
        "❌ VC Gateway deposit cancelled.",
        reply_markup=back_kb("menu_add_balance"),
        parse_mode="HTML",
    )

# ==============================================================================
# 13. BINANCE CRYPTO PAYMENT
# ==============================================================================
@dp.callback_query(F.data == "gateway_crypto")
async def add_balance_crypto(call: CallbackQuery, state: FSMContext) -> None:
    deposit_address = get_setting("binance_address", "")
    if not deposit_address:
        await safe_edit(
            call,
            "⚠️ Binance Gateway is currently offline. Admin has not set a deposit address.",
            reply_markup=back_kb("menu_add_balance"),
        )
        return
    msg = (
        f"<blockquote>🪙 <b>BINANCE USDT DEPOSIT</b></blockquote>\n"
        f"<blockquote>"
        f"💵 <b>Rate:</b> <code>1 USDT = ₹{CFG.usdt_to_inr:g}</code>\n"
        "⚠️ <b>Network:</b> <b>TRC20</b> or <b>BEP20</b> only"
        f"</blockquote>\n\n"
        f"<blockquote>👇 <b>Deposit Address (Tap to Copy):</b>\n<code>{esc(deposit_address)}</code></blockquote>\n\n"
        "✅ <i>After sending USDT, reply here with your exact TxID to auto-claim your balance.</i>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Cancel",
                    callback_data="menu_add_balance",
                    icon_custom_emoji_id=get_emoji_icon("back"),
                    style="danger",
                )
            ]
        ]
    )
    await safe_edit(call, msg, reply_markup=kb)
    await state.set_state(UserStates.wait_for_crypto_txid)


@dp.message(UserStates.wait_for_crypto_txid)
async def process_crypto_txid(m: Message, state: FSMContext) -> None:
    txid = (m.text or "").strip()
    user_id = m.from_user.id
    if len(txid) < 10:
        await m.answer("❌ That doesn't look like a valid TxID. Please try again.")
        return
    if db_query("SELECT txid FROM crypto_txns WHERE txid=?", (txid,), fetchone=True, commit=False):
        await m.answer(
            "⚠️ This Transaction ID has already been claimed in the system!",
            reply_markup=back_kb("menu_add_balance"),
            parse_mode="HTML",
        )
        return

    api_key = get_setting("binance_api", "")
    secret_key = get_setting("binance_secret", "")
    if not api_key or not secret_key:
        await m.answer(
            "⚠️ Binance API is missing on the server. Contact Support.",
            reply_markup=back_kb("menu_add_balance"),
            parse_mode="HTML",
        )
        return

    await m.answer("🔄 <b>Verifying your TxID with Binance Blockchain...</b>\n<i>This may take up to 30 seconds...</i>", parse_mode="HTML")
    timestamp = int(time.time() * 1000)
    query_string = f"timestamp={timestamp}"
    signature = hmac.new(secret_key.encode("utf-8"), query_string.encode("utf-8"), hashlib.sha256).hexdigest()
    url = f"https://api.binance.com/sapi/v1/capital/deposit/hisrec?{query_string}&signature={signature}"

    try:
        session = get_http_session()
        async with session.get(url, headers={"X-MBX-APIKEY": api_key}) as resp:
            if resp.status != 200:
                await m.answer(f"⚠️ <b>Binance Server Error:</b> HTTP {resp.status}.", reply_markup=back_kb("menu_add_balance"), parse_mode="HTML")
                return
            history = await resp.json(content_type=None) or []
    except Exception as e:
        await m.answer(f"⚠️ <b>Connection Error:</b> {esc(e)}", reply_markup=back_kb("menu_add_balance"), parse_mode="HTML")
        return

    for deposit in history:
        if deposit.get("txId") == txid and deposit.get("status") == 1:
            usdt_amount = safe_float(deposit.get("amount"))
            inr_amount = usdt_amount * CFG.usdt_to_inr
            try:
                with db_transaction() as conn:
                    conn.execute(
                        "INSERT INTO crypto_txns (txid, user_id, amount_usdt, timestamp) VALUES (?, ?, ?, ?)",
                        (txid, user_id, usdt_amount, int(time.time())),
                    )
                    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (inr_amount, user_id))
            except sqlite3.IntegrityError:
                await m.answer("⚠️ This Transaction ID was already claimed.", reply_markup=back_kb("menu_add_balance"), parse_mode="HTML")
                return

            await m.answer(
                f"🎉 <b>CRYPTO DEPOSIT SUCCESSFUL!</b>\n\n"
                f"✅ We safely received <b>{usdt_amount} USDT</b>.\n"
                f"💰 <b>{fmt_curr(inr_amount)}</b> has been added to your balance!",
                reply_markup=main_menu_kb(user_id),
                parse_mode="HTML",
            )
            await send_advanced_notification(user_id, "DEPOSIT", inr_amount, product=txid, gateway="Binance Crypto")
            log_activity(user_id, "CRYPTO_DEPOSIT", f"TxID: {txid}, Amount: {inr_amount}")
            await state.clear()
            return

    await m.answer(
        "❌ <b>TxID Not Found or Still Pending!</b>\nMake sure the transaction is fully confirmed. Try again in 5 mins.",
        reply_markup=back_kb("menu_add_balance"),
        parse_mode="HTML",
    )


# ==============================================================================
# 14. SHOP & PURCHASE FLOW (ATOMIC + ARYAN API)
# ==============================================================================
USER_BUY_LOCKS: Dict[int, asyncio.Lock] = {}


def get_aryan_api_key() -> str:
    return get_setting("aryan_api_key", "") or CFG.aryan_api_key


def generate_license_key(prefix: str = "KEY", segments: int = 3, seg_len: int = 4) -> str:
    clean_prefix = re.sub(r"[^A-Z0-9]", "", (prefix or "KEY").upper())[:8] or "KEY"
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    parts = ["".join(secrets.choice(alphabet) for _ in range(seg_len)) for _ in range(segments)]
    return f"{clean_prefix}-" + "-".join(parts)


def generate_unique_key_in_tx(conn: sqlite3.Connection, prefix: str = "KEY") -> str:
    for _ in range(15):
        candidate = generate_license_key(prefix)
        used_in_orders = conn.execute("SELECT 1 FROM orders WHERE delivered_key=?", (candidate,)).fetchone()
        used_in_vault = conn.execute("SELECT 1 FROM product_keys WHERE key_text=?", (candidate,)).fetchone()
        if not used_in_orders and not used_in_vault:
            return candidate
    return generate_license_key(prefix, segments=4, seg_len=4)


async def aryan_request(action: str, **fields: Any) -> Tuple[bool, Any]:
    api_key = get_aryan_api_key()
    payload: Dict[str, Any] = {"api_key": api_key, "action": action}
    payload.update({k: v for k, v in fields.items() if v not in (None, "")})
    try:
        session = get_http_session()
        async with session.post(
            CFG.aryan_api_url,
            data=payload,
            headers={"X-API-Key": api_key},
            timeout=aiohttp.ClientTimeout(total=30),
        ) as r:
            text = await r.text()
            try:
                return True, json.loads(text)
            except ValueError:
                return False, f"Invalid response (HTTP {r.status}): {text[:200]}"
    except asyncio.TimeoutError:
        return False, "TIMEOUT"
    except aiohttp.ClientError as e:
        return False, f"Connection error: {e}"


async def aryan_buy(api_pid: str, duration: str = "", quantity: int = 1) -> Tuple[bool, str]:
    ok, data = await aryan_request("buy", product_id=str(api_pid), duration=duration, quantity=quantity)
    if not ok:
        return False, str(data)
    if isinstance(data, dict) and data.get("status") == "success":
        key = data.get("key") or ((data.get("keys") or [None])[0])
        if key:
            return True, str(key)
        logger.error("Aryan API success but no key in response: %s", data)
        return False, "API returned success but no key. Check supplier orders."
    msg = (data.get("message") or data.get("error") or "Request failed") if isinstance(data, dict) else "Request failed"
    return False, str(msg)


@dp.callback_query(F.data == "menu_shop")
async def view_shop_panels(call: CallbackQuery) -> None:
    log_activity(call.from_user.id, "VIEW_SHOP")
    cat_lines = []
    rows = []
    for idx, cat in enumerate(FIXED_CATEGORIES):
        cnt_row = db_query(
            "SELECT COUNT(*) AS c FROM products WHERE category=? AND is_active=1",
            (cat,),
            fetchone=True,
            commit=False,
        )
        cnt = cnt_row["c"] if cnt_row else 0
        cat_lines.append(f"▸ <b>{esc(cat)}</b> — <i>{cnt} package(s)</i>")
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{cat} ({cnt})",
                    callback_data=f"cat_{idx}",
                    icon_custom_emoji_id=get_category_emoji(cat),
                    style="primary",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="BACK",
                callback_data="back_main",
                icon_custom_emoji_id=get_emoji_icon("back"),
                style="danger",
            )
        ]
    )
    text = (
        f"<blockquote>{get_emoji('product_store')} <b>SAHID MODZ — PRODUCT STORE</b> {get_emoji('product_store')}</blockquote>\n"
        f"<blockquote>"
        f"⚡ <b>24/7 Instant Key Delivery</b>\n\n"
        + "\n".join(cat_lines)
        + "</blockquote>\n\n"
        f"{get_emoji('point_down')} <b>Select a category below to browse panels:</b>"
    )
    await safe_edit(call, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


def _resolve_category(token: str) -> Optional[str]:
    if token.isdigit():
        idx = int(token)
        if 0 <= idx < len(FIXED_CATEGORIES):
            return FIXED_CATEGORIES[idx]
    for cat in FIXED_CATEGORIES:
        if cat.startswith(token):
            return cat
    return None


@dp.callback_query(F.data.startswith("cat_"))
async def view_panel_names(call: CallbackQuery) -> None:
    cat_token = call.data.split("cat_", 1)[1]
    category = _resolve_category(cat_token)
    if not category:
        await call.answer("❌ Invalid category.", show_alert=True)
        return
    cat_idx = FIXED_CATEGORIES.index(category)

    panels = db_query(
        "SELECT DISTINCT panel_name FROM products WHERE category=? AND is_active=1 AND panel_name != '' ORDER BY panel_name",
        (category,),
        fetchall=True,
        commit=False,
    )
    if not panels:
        prods = db_query(
            "SELECT * FROM products WHERE category=? AND is_active=1 ORDER BY price_inr",
            (category,),
            fetchall=True,
            commit=False,
        )
        if not prods:
            await call.answer("❌ No products available in this category yet.", show_alert=True)
            return
        await show_products_for_panel(call, prods, category)
        return

    rows: List[List[InlineKeyboardButton]] = []
    panel_lines: List[str] = []
    for p_row in panels:
        panel = p_row["panel_name"]
        sample = db_query(
            "SELECT id FROM products WHERE category=? AND panel_name=? AND is_active=1 LIMIT 1",
            (category, panel),
            fetchone=True,
            commit=False,
        )
        if not sample:
            continue
        stats = db_query(
            "SELECT COUNT(*) AS c, MIN(price_inr) AS min_p FROM products WHERE category=? AND panel_name=? AND is_active=1",
            (category, panel),
            fetchone=True,
            commit=False,
        )
        cnt = stats["c"] if stats else 0
        min_p = safe_float(stats["min_p"]) if stats else 0.0
        panel_lines.append(f"▸ <b>{esc(panel)}</b> — {cnt} plan(s) from <code>{fmt_curr(min_p)}</code>")
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{panel} (From {fmt_curr(min_p)})",
                    callback_data=f"pnl_{cat_idx}_{sample['id']}",
                    icon_custom_emoji_id=get_panel_emoji(panel),
                    style="primary",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="BACK TO CATEGORIES",
                callback_data="menu_shop",
                icon_custom_emoji_id=get_emoji_icon("back"),
                style="danger",
            )
        ]
    )
    text = (
        f"<blockquote>{get_emoji('product_store')} <b>{esc(category)}</b></blockquote>\n"
        f"<blockquote>"
        + "\n".join(panel_lines)
        + "</blockquote>\n\n"
        f"{get_emoji('point_down')} <b>Choose a panel to view durations &amp; pricing:</b>"
    )
    await safe_edit(call, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("pnl_"))
async def view_products_for_panel(call: CallbackQuery) -> None:
    parts = call.data.split("_")
    if len(parts) < 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await call.answer("Invalid selection.", show_alert=True)
        return
    category = _resolve_category(parts[1])
    sample_id = int(parts[2])
    sample = db_query("SELECT panel_name FROM products WHERE id=?", (sample_id,), fetchone=True, commit=False)
    if not category or not sample:
        await call.answer("Panel not found.", show_alert=True)
        return
    panel_name = sample["panel_name"]
    prods = db_query(
        "SELECT * FROM products WHERE category=? AND panel_name=? AND is_active=1 ORDER BY price_inr",
        (category, panel_name),
        fetchall=True,
        commit=False,
    )
    if not prods:
        await call.answer("No products found for this panel.", show_alert=True)
        return
    await show_products_for_panel(call, prods, f"{category} - {panel_name}")


def calculate_user_price(normal_price: float, reseller_price: float, is_reseller: bool, is_vip: bool) -> float:
    base = reseller_price if (is_reseller and reseller_price > 0) else normal_price
    if is_vip:
        return round(base * (1.0 - CFG.vip_discount_percentage / 100.0), 2)
    return round(base, 2)


async def show_products_for_panel(call: CallbackQuery, prods: List[sqlite3.Row], header: str) -> None:
    user = db_query("SELECT is_reseller, is_vip FROM users WHERE user_id=?", (call.from_user.id,), fetchone=True, commit=False)
    is_reseller = bool(user["is_reseller"]) if user else False
    is_vip = bool(user["is_vip"]) if user else False

    kb_rows: List[List[InlineKeyboardButton]] = []
    text = f"<blockquote>{get_emoji('product_store')} <b>{esc(header.upper())}</b></blockquote>\n"

    for p in prods:
        prod_id = p["id"]
        package_name = p["name"]
        normal_price = safe_float(p["price_inr"])
        reseller_price = safe_float(p["reseller_price"])
        display_price = calculate_user_price(normal_price, reseller_price, is_reseller, is_vip)
        is_api = bool((p["api_product_id"] or "").strip())
        is_auto = bool(p["auto_gen"]) if "auto_gen" in p.keys() else False
        in_stock = is_api or is_auto or p["stock"] > 0
        stock_status = "⚡ Instant Auto" if (is_api or is_auto) else ("✅ In Stock" if in_stock else "❌ Out of Stock")

        card = f"{get_emoji('product_store')} <b>{esc(package_name)}</b>\n"
        if is_reseller or is_vip:
            card += f"💰 Regular: <s>{fmt_curr(normal_price)}</s>\n"
            if is_reseller and not is_vip:
                card += f"👑 <b>Reseller:</b> <code>{fmt_curr(display_price)}</code>\n"
            elif is_vip and not is_reseller:
                card += f"🌟 <b>VIP:</b> <code>{fmt_curr(display_price)}</code>\n"
            else:
                card += f"👑🌟 <b>Super Price:</b> <code>{fmt_curr(display_price)}</code>\n"
        else:
            card += f"💰 <b>Price:</b> <code>{fmt_curr(normal_price)}</code>\n"
        card += f"📱 {esc(p['device_limit'])} · {stock_status}"
        text += f"<blockquote>{card}</blockquote>\n"

        if in_stock:
            kb_rows.append(
                [
                    InlineKeyboardButton(
                        text=f"Buy {package_name} - {fmt_curr(display_price)}",
                        callback_data=f"buy_{prod_id}",
                        icon_custom_emoji_id=get_emoji_icon("product_store"),
                        style="success",
                    )
                ]
            )
        else:
            kb_rows.append(
                [
                    InlineKeyboardButton(
                        text=f"❌ {package_name} (Out of Stock)",
                        callback_data="ignore_stock_click",
                        style="danger",
                    )
                ]
            )

    text += f"{get_emoji('point_down')} <b>Select package below to instantly purchase:</b>"
    kb_rows.append(
        [
            InlineKeyboardButton(
                text="BACK TO PANELS",
                callback_data="menu_shop",
                icon_custom_emoji_id=get_emoji_icon("back"),
                style="danger",
            )
        ]
    )
    await safe_edit(call, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))


@dp.callback_query(F.data == "ignore_stock_click")
async def ignore_stock_click(call: CallbackQuery) -> None:
    await call.answer("⚠️ This duration is completely Out of Stock! Admins have been notified to refill.", show_alert=True)


@dp.callback_query(F.data.startswith("buy_"))
async def process_buy(call: CallbackQuery) -> None:
    lock = USER_BUY_LOCKS.setdefault(call.from_user.id, asyncio.Lock())
    if lock.locked():
        await call.answer("⏳ Your previous purchase is still processing...", show_alert=True)
        return
    async with lock:
        await _process_buy(call)


async def _process_buy(call: CallbackQuery) -> None:
    try:
        prod_id = int(call.data.split("_", 1)[1])
    except ValueError:
        await call.answer("❌ Invalid product.", show_alert=True)
        return

    user_id = call.from_user.id
    prod = db_query("SELECT * FROM products WHERE id=? AND is_active=1", (prod_id,), fetchone=True, commit=False)
    user = db_query("SELECT balance, is_reseller, is_vip FROM users WHERE user_id=?", (user_id,), fetchone=True, commit=False)
    if not prod or not user:
        await call.answer("❌ Product or user record not found.", show_alert=True)
        return

    normal_price = safe_float(prod["price_inr"])
    reseller_price = safe_float(prod["reseller_price"])
    final_price = calculate_user_price(normal_price, reseller_price, bool(user["is_reseller"]), bool(user["is_vip"]))
    savings = max(0.0, normal_price - final_price)

    if safe_float(user["balance"]) < final_price:
        await call.answer(
            f"❌ Insufficient Balance! You need {fmt_curr(final_price)}.\nPlease Top Up your wallet.",
            show_alert=True,
        )
        return

    api_pid = (prod["api_product_id"] or "").strip()
    api_dur = (prod["api_duration"] or "").strip()
    is_auto_gen = bool(prod["auto_gen"]) if "auto_gen" in prod.keys() else False
    auto_prefix = (prod["key_prefix"] or "KEY") if "key_prefix" in prod.keys() else "KEY"
    api_delivered = ""

    if api_pid:
        await call.answer("⏳ Generating your key, please wait...")
        ok, result = await aryan_buy(api_pid, api_dur, 1)
        if not ok:
            log_activity(user_id, "API_BUY_FAILED", f"prod={prod_id} api_pid={api_pid} err={result}")
            if result == "TIMEOUT":
                user_msg = "⚠️ Supplier took too long to respond. You were NOT charged. Please try again in a minute."
                admin_msg = f"⚠️ API TIMEOUT on product #{prod_id} (user <code>{user_id}</code>). Check supplier orders."
            else:
                user_msg = f"❌ Could not generate key right now. You were NOT charged.\nReason: {esc(result)}\nContact: {CFG.admin_contact}"
                admin_msg = f"⚠️ <b>API BUY FAILED</b>\nProduct #{prod_id} | User <code>{user_id}</code>\n<code>{esc(result)}</code>"
            try:
                await bot.send_message(CFG.admin_id, admin_msg, parse_mode="HTML")
            except Exception:
                pass
            await call.message.answer(user_msg, parse_mode="HTML")
            return
        api_delivered = result

    product_full_name = f"{prod['category']} - {prod['panel_name']} ({prod['name']})"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with db_transaction() as conn:
        fresh_user = conn.execute("SELECT balance FROM users WHERE user_id=?", (user_id,)).fetchone()
        if not fresh_user or safe_float(fresh_user["balance"]) < final_price:
            await call.answer("❌ Insufficient balance.", show_alert=True)
            return

        if api_delivered:
            delivered_key = api_delivered
        elif is_auto_gen:
            delivered_key = generate_unique_key_in_tx(conn, auto_prefix)
            conn.execute("INSERT INTO product_keys (product_id, key_text, is_used) VALUES (?, ?, 1)", (prod_id, delivered_key))
        else:
            key_row = conn.execute(
                "SELECT id, key_text FROM product_keys WHERE product_id=? AND is_used=0 LIMIT 1",
                (prod_id,),
            ).fetchone()
            if not key_row:
                conn.execute("UPDATE products SET stock=0 WHERE id=?", (prod_id,))
                await call.answer("❌ Sorry, this package just went out of stock! You were NOT charged.", show_alert=True)
                return
            delivered_key = key_row["key_text"]
            conn.execute("UPDATE product_keys SET is_used=1 WHERE id=?", (key_row["id"],))
            conn.execute(
                "UPDATE products SET stock=(SELECT COUNT(*) FROM product_keys WHERE product_id=? AND is_used=0) WHERE id=?",
                (prod_id, prod_id),
            )

        conn.execute(
            "UPDATE users SET balance=balance-?, spent=spent+?, orders_count=orders_count+1, total_saved=total_saved+? WHERE user_id=?",
            (final_price, final_price, savings, user_id),
        )
        conn.execute(
            "INSERT INTO orders (user_id, product_name, price_paid, delivered_key, purchase_date) VALUES (?, ?, ?, ?, ?)",
            (user_id, product_full_name, final_price, delivered_key, now_str),
        )

    log_activity(user_id, "PURCHASE_SUCCESS", f"Product: {product_full_name}, Paid: {final_price}")
    await send_advanced_notification(user_id, "ORDER", final_price, product=product_full_name, key=delivered_key)

    msg = (
        f"<blockquote>✅ <b>ORDER CONFIRMED</b></blockquote>\n"
        f"<blockquote>"
        f"📦 <b>Category:</b> {esc(prod['category'])}\n"
        f"📁 <b>Panel:</b> {esc(prod['panel_name'])}\n"
        f"⏱ <b>Package:</b> {esc(prod['name'])}\n"
        f"💰 <b>Paid:</b> <code>{fmt_curr(final_price)}</code>\n"
        f"📱 <b>Device Limit:</b> {esc(prod['device_limit'])}"
        f"</blockquote>\n\n"
    )
    if prod["apk_link"] and str(prod["apk_link"]).startswith("http"):
        msg += f"📥 <b>Download APK:</b> <a href='{esc(prod['apk_link'])}'>Tap here to download</a>\n\n"
    msg += (
        f"<blockquote>🔑 <b>Your License Key:</b>\n<code>{esc(delivered_key)}</code></blockquote>\n\n"
        f"<i>Need help? Tap Support or message {esc(CFG.admin_contact)}</i>"
    )
    await safe_edit(call, msg, reply_markup=back_kb("menu_shop"), disable_web_page_preview=True)


# ==============================================================================
# 15. VIP, RESELLER, ORDERS, PROFILE, REDEEM, TUTORIALS, SUPPORT
# ==============================================================================
@dp.callback_query(F.data == "menu_vip_dash")
async def vip_dashboard(call: CallbackQuery) -> None:
    u = db_query("SELECT balance, is_vip, vip_since FROM users WHERE user_id=?", (call.from_user.id,), fetchone=True, commit=False)
    is_vip = bool(u["is_vip"])
    status_str = "🟢 Active (Lifetime)" if is_vip else "🔴 Not Subscribed"
    text = get_ui_text(
        "vip_menu",
        vip_status=status_str,
        vip_discount=f"{CFG.vip_discount_percentage:g}",
        vip_price=fmt_curr(CFG.vip_price_inr),
    )
    rows: List[List[InlineKeyboardButton]] = []
    if is_vip:
        text += f"\n\n<blockquote>📅 <b>Member Since:</b> {esc(u['vip_since'])}\n✨ Enjoy your permanent {CFG.vip_discount_percentage:g}% discount!</blockquote>"
    else:
        bal = safe_float(u["balance"])
        text += f"\n\n<blockquote>💳 <b>Your Balance:</b> <code>{fmt_curr(bal)}</code></blockquote>\n"
        if bal >= CFG.vip_price_inr:
            rows.append([InlineKeyboardButton(text=f"✅ Purchase VIP for {fmt_curr(CFG.vip_price_inr)}", callback_data="execute_vip_upgrade", style="success")])
        else:
            rows.append([InlineKeyboardButton(text=f"❌ Need {fmt_curr(CFG.vip_price_inr)} to Upgrade", callback_data="ignore_stock_click", style="danger")])
            rows.append([InlineKeyboardButton(text="💳 Add Balance Now", callback_data="menu_add_balance", style="primary")])
    rows.append([InlineKeyboardButton(text="BACK", callback_data="back_main", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")])
    await safe_edit(call, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data == "execute_vip_upgrade")
async def execute_vip_upgrade(call: CallbackQuery) -> None:
    user_id = call.from_user.id
    with db_transaction() as conn:
        u = conn.execute("SELECT balance, is_vip FROM users WHERE user_id=?", (user_id,)).fetchone()
        if not u or u["is_vip"]:
            await call.answer("⚠️ You are already a VIP Member!", show_alert=True)
            return
        if safe_float(u["balance"]) < CFG.vip_price_inr:
            await call.answer(f"❌ Your balance is below {fmt_curr(CFG.vip_price_inr)}.", show_alert=True)
            return
        conn.execute(
            "UPDATE users SET balance=balance-?, is_vip=1, vip_since=? WHERE user_id=?",
            (CFG.vip_price_inr, datetime.now().strftime("%Y-%m-%d"), user_id),
        )
    log_activity(user_id, "UPGRADED_VIP")
    try:
        await bot.send_message(CFG.admin_id, f"🌟 <b>NEW VIP UPGRADE</b>\n👤 User ID: <code>{user_id}</code>", parse_mode="HTML")
    except Exception:
        pass
    await call.answer("🎉 Upgrade Successful! You are now a VIP Member.", show_alert=True)
    await vip_dashboard(call)


@dp.callback_query(F.data == "menu_reseller_dash")
async def reseller_dashboard(call: CallbackQuery) -> None:
    u = db_query(
        "SELECT balance, is_reseller, reseller_since, total_saved FROM users WHERE user_id=?",
        (call.from_user.id,),
        fetchone=True,
        commit=False,
    )
    sys_status = get_setting("reseller_system_status", "ON")
    setup_fee = safe_float(get_setting("reseller_setup_fee", "200.0"))
    min_balance = safe_float(get_setting("reseller_min_balance", "500.0"))

    if u["is_reseller"]:
        text = (
            f"<blockquote>{get_emoji('shield_icon')} <b>RESELLER DASHBOARD</b> {get_emoji('shield_icon')}</blockquote>\n"
            f"<blockquote>"
            f"🟢 <b>Status:</b> Active Partner\n"
            f"📅 <b>Member Since:</b> {esc(u['reseller_since'])}\n"
            f"{get_emoji('money_icon')} <b>Total Saved:</b> <code>{fmt_curr(safe_float(u['total_saved']))}</code>"
            f"</blockquote>\n\n"
            "🎉 <i>You are enjoying exclusive wholesale prices on all panels!</i>"
        )
        await safe_edit(call, text, reply_markup=back_kb())
        return

    if sys_status == "OFF":
        await call.answer("⚠️ Wholesale / Reseller registrations are currently closed by Admin.", show_alert=True)
        return

    bal = safe_float(u["balance"])
    text = (
        f"<blockquote>⚡ <b>BECOME A RESELLER</b> ⚡</blockquote>\n"
        "Unlock wholesale <b>Reseller Pricing</b> across every product.\n\n"
        f"<blockquote>"
        "📋 <b>Upgrade Requirements</b>\n"
        f"▸ Minimum Wallet Balance: <code>{fmt_curr(min_balance)}</code>\n"
        f"▸ One-time Setup Fee: <code>{fmt_curr(setup_fee)}</code>"
        "</blockquote>\n\n"
        f"<blockquote>💳 <b>Your Current Balance:</b> <code>{fmt_curr(bal)}</code></blockquote>"
    )
    rows: List[List[InlineKeyboardButton]] = []
    if bal >= min_balance and bal >= setup_fee:
        rows.append([InlineKeyboardButton(text=f"✅ Pay {fmt_curr(setup_fee)} & Become Reseller", callback_data="execute_reseller_upgrade", style="success")])
    else:
        rows.append([InlineKeyboardButton(text=f"❌ Insufficient Balance (Need {fmt_curr(min_balance)})", callback_data="ignore_stock_click", style="danger")])
        rows.append([InlineKeyboardButton(text="💳 Add Balance", callback_data="menu_add_balance", style="primary")])
    rows.append([InlineKeyboardButton(text="BACK", callback_data="back_main", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")])
    await safe_edit(call, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data == "execute_reseller_upgrade")
async def execute_reseller_upgrade(call: CallbackQuery) -> None:
    setup_fee = safe_float(get_setting("reseller_setup_fee", "200.0"))
    min_balance = safe_float(get_setting("reseller_min_balance", "500.0"))
    user_id = call.from_user.id

    with db_transaction() as conn:
        u = conn.execute("SELECT balance, is_reseller FROM users WHERE user_id=?", (user_id,)).fetchone()
        if not u or u["is_reseller"]:
            await call.answer("⚠️ You are already a Reseller!", show_alert=True)
            return
        if safe_float(u["balance"]) < max(min_balance, setup_fee):
            await call.answer(f"❌ Your balance dropped below {fmt_curr(min_balance)}. Please top up.", show_alert=True)
            return
        conn.execute(
            "UPDATE users SET balance=balance-?, is_reseller=1, reseller_since=?, account_type='Reseller' WHERE user_id=?",
            (setup_fee, datetime.now().strftime("%Y-%m-%d"), user_id),
        )

    log_activity(user_id, "UPGRADED_RESELLER")
    try:
        await bot.send_message(CFG.admin_id, f"👑 <b>NEW RESELLER UPGRADE</b>\n👤 User ID: <code>{user_id}</code>", parse_mode="HTML")
    except Exception:
        pass
    await call.answer("🎉 Upgrade Successful! Welcome to the Reseller tier.", show_alert=True)
    await reseller_dashboard(call)


@dp.callback_query(F.data == "menu_orders")
async def my_orders(call: CallbackQuery) -> None:
    orders = db_query(
        "SELECT product_name, delivered_key, purchase_date, price_paid FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 10",
        (call.from_user.id,),
        fetchall=True,
        commit=False,
    )
    if not orders:
        await safe_edit(call, "🧾 You haven't made any purchases yet. Your vault is empty.", reply_markup=back_kb())
        return
    text = "<blockquote>🧾 <b>RECENT ORDERS (LAST 10)</b></blockquote>\n"
    for o in orders:
        text += (
            f"<blockquote>"
            f"📦 <b>{esc(o['product_name'])}</b> · <code>{fmt_curr(safe_float(o['price_paid']))}</code>\n"
            f"🔑 <code>{esc(o['delivered_key'])}</code>\n"
            f"📅 <i>{esc(o['purchase_date'])}</i>"
            f"</blockquote>\n"
        )
    await safe_edit(call, text, reply_markup=back_kb())


@dp.callback_query(F.data == "menu_profile")
async def show_profile(call: CallbackQuery) -> None:
    u = db_query("SELECT * FROM users WHERE user_id=?", (call.from_user.id,), fetchone=True, commit=False)
    acc_types = []
    if u["is_reseller"]:
        acc_types.append(f"{get_emoji('reseller')} Reseller")
    if u["is_vip"]:
        acc_types.append(f"{get_emoji('vip')} VIP")
    type_str = " | ".join(acc_types) if acc_types else f"{get_emoji('regular_user')} Regular User"

    text = (
        f"<blockquote>{get_emoji('grid_id')} <b>ACCOUNT PROFILE</b> {get_emoji('grid_id')}</blockquote>\n"
        f"<blockquote>"
        f"{get_emoji('grid_id')} <b>User ID:</b> <code>{u['user_id']}</code>\n"
        f"{get_emoji('name')} <b>Name:</b> {esc(u['first_name'])}\n"
        f"{get_emoji('account_level')} <b>Tier:</b> {type_str}\n"
        f"{get_emoji('joined_grid')} <b>Joined:</b> {esc(u['joined_date'])}"
        f"</blockquote>\n\n"
        f"<blockquote>"
        f"{get_emoji('wallet_left')} <b>Wallet Balance:</b> <code>{fmt_curr(safe_float(u['balance']))}</code> {get_emoji('wallet_right')}\n"
        f"{get_emoji('total_orders')} <b>Total Orders:</b> {u['orders_count']}\n"
        f"{get_emoji('total_spent')} <b>Total Spent:</b> <code>{fmt_curr(safe_float(u['spent']))}</code>"
    )
    if u["is_reseller"]:
        text += f"\n{get_emoji('money_icon')} <b>Reseller Saved:</b> <code>{fmt_curr(safe_float(u['total_saved']))}</code>"
    text += "</blockquote>\n\n"

    orders = db_query(
        "SELECT delivered_key FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 10",
        (call.from_user.id,),
        fetchall=True,
        commit=False,
    )
    text += "🧾 <b>Recent Keys</b>\n"
    if orders:
        keys_block = "\n".join(f"🔑 <code>{esc(o['delivered_key'])}</code>" for o in orders)
        text += f"<blockquote expandable>{keys_block}</blockquote>\n"
    else:
        text += "<blockquote>📭 <i>No purchases yet.</i></blockquote>\n"

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Redeem Promo Code",
                    callback_data="redeem_coupon",
                    icon_custom_emoji_id=get_emoji_icon("redeem_icon"),
                    style="success",
                )
            ],
            [
                InlineKeyboardButton(
                    text="BACK",
                    callback_data="back_main",
                    icon_custom_emoji_id=get_emoji_icon("back"),
                    style="danger",
                )
            ],
        ]
    )
    await safe_edit(call, text, reply_markup=kb)


@dp.callback_query(F.data == "redeem_coupon")
async def redeem_coupon_start(call: CallbackQuery, state: FSMContext) -> None:
    await safe_edit(call, "🎟 <b>Please enter your VIP / Promo redeem code below:</b>", reply_markup=back_kb("menu_profile"))
    await state.set_state(UserStates.wait_for_redeem)


@dp.message(UserStates.wait_for_redeem)
async def process_redeem(m: Message, state: FSMContext) -> None:
    code = (m.text or "").strip().upper()
    user_id = m.from_user.id
    await state.clear()

    with db_transaction() as conn:
        if conn.execute("SELECT 1 FROM redeemed WHERE user_id=? AND code=?", (user_id, code)).fetchone():
            await m.answer("❌ Anti-Fraud Alert: You already redeemed this unique code!", reply_markup=main_menu_kb(user_id), parse_mode="HTML")
            return
        coupon = conn.execute("SELECT amount, uses_left FROM coupons WHERE code=?", (code,)).fetchone()
        if not coupon:
            await m.answer("❌ Invalid or Expired Code!", reply_markup=main_menu_kb(user_id), parse_mode="HTML")
            return
        if coupon["uses_left"] <= 0:
            await m.answer("❌ This code's usage limit has been fully claimed.", reply_markup=main_menu_kb(user_id), parse_mode="HTML")
            return
        amt = safe_float(coupon["amount"])
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amt, user_id))
        conn.execute("UPDATE coupons SET uses_left = uses_left - 1 WHERE code=?", (code,))
        conn.execute("INSERT INTO redeemed (user_id, code) VALUES (?, ?)", (user_id, code))

    log_activity(user_id, "PROMO_REDEEMED", f"Code: {code}, Amount: {amt}")
    await m.answer(f"🎉 <b>Success!</b>\nSafely added {fmt_curr(amt)} to your balance!", reply_markup=main_menu_kb(user_id), parse_mode="HTML")
    try:
        u = db_query("SELECT first_name FROM users WHERE user_id=?", (user_id,), fetchone=True, commit=False)
        uname = esc(u["first_name"]) if u else "Unknown User"
        await bot.send_message(
            CFG.admin_id,
            f"🎟 <b>PROMO CODE REDEEMED!</b>\n👤 User: {uname} (<code>{user_id}</code>)\n🔖 Code: <b>{esc(code)}</b>\n💵 Amount: {fmt_curr(amt)}",
            parse_mode="HTML",
        )
    except Exception:
        pass


@dp.callback_query(F.data == "menu_how_to")
async def tutorial_system(call: CallbackQuery) -> None:
    video_link = get_setting("how_to_video", "None")
    text = (
        f"<blockquote>{get_emoji('tutorial')} <b>TUTORIALS &amp; QUICK GUIDE</b> {get_emoji('tutorial')}</blockquote>\n"
        "<blockquote>"
        "1️⃣ Top up your wallet via <b>Add Balance</b>\n"
        "2️⃣ Open <b>Product Store</b> and pick a panel\n"
        "3️⃣ Select your duration &amp; tap <b>Buy</b>\n"
        "4️⃣ Your Key &amp; APK link arrive instantly"
        "</blockquote>"
    )
    rows: List[List[InlineKeyboardButton]] = []
    if video_link and video_link != "None" and video_link.startswith("http"):
        rows.append(
            [
                InlineKeyboardButton(
                    text="Watch Full Video Tutorial",
                    url=video_link,
                    icon_custom_emoji_id=get_emoji_icon("tutorial"),
                    style="primary",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="BACK", callback_data="back_main", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")])
    await safe_edit(call, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data == "menu_support")
async def support_center(call: CallbackQuery) -> None:
    telegram_link = get_setting("support_telegram", "https://t.me/YourSupport")
    whatsapp_link = get_setting("support_whatsapp", "https://wa.me/YourNumber")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Contact on Telegram", url=telegram_link, icon_custom_emoji_id=get_emoji_icon("telegram"), style="primary")],
            [InlineKeyboardButton(text="Contact on WhatsApp", url=whatsapp_link, icon_custom_emoji_id=get_emoji_icon("whatsapp"), style="primary")],
            [
                InlineKeyboardButton(text="🎫 Open New Ticket", callback_data="open_ticket", style="primary"),
                InlineKeyboardButton(text="📋 My Open Tickets", callback_data="my_tickets", style="primary"),
            ],
            [InlineKeyboardButton(text="BACK", callback_data="back_main", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")],
        ]
    )
    await safe_edit(
        call,
        f"<blockquote>{get_emoji('telegram')} <b>SUPPORT CENTER</b> {get_emoji('whatsapp')}</blockquote>\n"
        "<blockquote>"
        "▸ <b>Live Chat:</b> Reach us on Telegram or WhatsApp\n"
        "▸ <b>Ticket System:</b> Open a ticket for admin review"
        "</blockquote>",
        reply_markup=kb,
    )


@dp.callback_query(F.data == "my_tickets")
async def view_my_tickets(call: CallbackQuery) -> None:
    tickets = db_query(
        "SELECT id, message, status, created_at FROM tickets WHERE user_id=? ORDER BY id DESC LIMIT 5",
        (call.from_user.id,),
        fetchall=True,
        commit=False,
    )
    if not tickets:
        await safe_edit(call, "📋 You do not have any active or previous support tickets.", reply_markup=back_kb("menu_support"))
        return
    text = "<blockquote>📋 <b>YOUR RECENT TICKETS</b></blockquote>\n"
    for t in tickets:
        icon = "🟢" if t["status"] == "Open" else "🔴"
        text += (
            f"<blockquote>"
            f"🎫 <b>Ticket #{t['id']}</b> · {icon} <b>{esc(t['status'])}</b>\n"
            f"📅 <i>{esc(t['created_at'])}</i>\n"
            f"📝 {esc(t['message'][:80])}"
            f"</blockquote>\n"
        )
    await safe_edit(call, text, reply_markup=back_kb("menu_support"))


@dp.callback_query(F.data == "open_ticket")
async def open_ticket_start(call: CallbackQuery, state: FSMContext) -> None:
    await safe_edit(call, "📝 <b>Please type your issue/message below in detail:</b>", reply_markup=back_kb("menu_support"))
    await state.set_state(UserStates.wait_for_ticket)


@dp.message(UserStates.wait_for_ticket)
async def process_ticket(m: Message, state: FSMContext) -> None:
    msg_text = (m.text or "").strip()
    if not msg_text:
        await m.answer("❌ Please send a text message describing your issue.")
        return
    db_query(
        "INSERT INTO tickets (user_id, message, created_at) VALUES (?, ?, ?)",
        (m.from_user.id, msg_text, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
    await m.answer("✅ <b>Ticket Submitted Successfully!</b> Admins will reply soon.", reply_markup=main_menu_kb(m.from_user.id), parse_mode="HTML")
    try:
        await bot.send_message(CFG.admin_id, f"🚨 <b>NEW SUPPORT TICKET</b>\nFrom: <code>{m.from_user.id}</code>\nMsg: {esc(msg_text)}", parse_mode="HTML")
    except Exception:
        pass
    log_activity(m.from_user.id, "OPENED_TICKET")
    await state.clear()


# ==============================================================================
# 16. ADMIN PANEL & USER CONTROL
# ==============================================================================
@dp.message(Command("admin"))
async def admin_panel(message: Message, state: FSMContext) -> None:
    if message.from_user.id != CFG.admin_id:
        return
    await state.clear()
    await message.answer("⚙️ <b>Advanced Admin Terminal</b>\n<i>Authorized Access Granted.</i>", reply_markup=admin_kb(), parse_mode="HTML")


@dp.callback_query(F.data == "admin_panel_back")
async def back_to_admin(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    await state.clear()
    await safe_edit(call, "⚙️ <b>Advanced Admin Terminal</b>\n<i>Authorized Access Granted.</i>", reply_markup=admin_kb())


@dp.callback_query(F.data == "admin_toggle_vip_sys")
async def toggle_vip_sys(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    new_status = "ON" if get_setting("vip_status", "OFF") == "OFF" else "OFF"
    set_setting("vip_status", new_status)
    await call.message.edit_reply_markup(reply_markup=admin_kb())


@dp.callback_query(F.data == "admin_toggle_bot")
async def toggle_bot(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    new_status = "OFF" if get_setting("bot_status", "ON") == "ON" else "ON"
    set_setting("bot_status", new_status)
    await call.message.edit_reply_markup(reply_markup=admin_kb())


@dp.callback_query(F.data == "admin_user_control_start")
async def admin_user_control_start(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📋 Download Full User List", callback_data="admin_download_userlist", style="success")],
            [InlineKeyboardButton(text="Back to Admin", callback_data="admin_panel_back", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")],
        ]
    )
    await safe_edit(
        call,
        "💻 <b>User Control Terminal</b>\n\n✏️ Enter the <b>User ID</b> or <b>@Username</b> you want to investigate or manage:\n\n👇 <b>OR</b> download the full user list:",
        reply_markup=kb,
    )
    await state.set_state(AdminStates.manage_target_user)


@dp.callback_query(F.data == "admin_download_userlist")
async def admin_download_userlist(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    users = db_query("SELECT username, user_id, phone, balance, orders_count, is_vip, is_reseller FROM users", fetchall=True, commit=False)
    if not users:
        await call.answer("❌ No users found in the database.", show_alert=True)
        return
    lines = ["UID | USERNAME | PHONE | BALANCE | ORDERS | VIP | RESELLER", "=" * 80]
    for u in users:
        lines.append(
            f"{u['user_id']} | {u['username'] or 'No_Username'} | {u['phone'] or 'No_Phone'} | "
            f"₹{safe_float(u['balance']):.2f} | {u['orders_count']} | {'YES' if u['is_vip'] else 'NO'} | {'YES' if u['is_reseller'] else 'NO'}"
        )
    doc = BufferedInputFile("\n".join(lines).encode("utf-8"), filename=f"DB_{datetime.now().strftime('%Y%m%d')}.txt")
    await call.message.answer_document(document=doc, caption="📋 <b>Database export complete.</b>", parse_mode="HTML")
    await call.answer()


async def render_user_control(target_msg: Message, target_identifier: str, state: FSMContext, edit: bool = True) -> None:
    ident = target_identifier.strip().lstrip("@")
    user_q = db_query(
        "SELECT * FROM users WHERE user_id=? OR username=? COLLATE NOCASE",
        (ident, ident),
        fetchone=True,
        commit=False,
    )
    if not user_q:
        text = "❌ Target not found in the grid. Check ID/Username syntax."
        if edit:
            await safe_edit(target_msg, text, reply_markup=admin_back_kb())
        else:
            await target_msg.answer(text, reply_markup=admin_back_kb(), parse_mode="HTML")
        return

    u_id = user_q["user_id"]
    await state.update_data(target_u_id=u_id)
    status_emoji = "🔴 BANNED" if user_q["is_banned"] else "🟢 ACTIVE"
    tags = []
    if user_q["is_reseller"]:
        tags.append("👑 Reseller")
    if user_q["is_vip"]:
        tags.append("🌟 VIP")
    type_str = " | ".join(tags) if tags else "👤 Regular"

    text = (
        f"🛡 <b><u>USER CONTROL TERMINAL</u></b> 🛡\n━━━━━━━━━━━━━━━━━━\n"
        f"📛 <b>Name:</b> {esc(user_q['first_name'])} (@{esc(user_q['username'])})\n"
        f"🆔 <b>ID:</b> <code>{u_id}</code>\n"
        f"📊 <b>Status:</b> {status_emoji}\n"
        f"🔰 <b>Type:</b> {type_str}\n"
        f"⚠️ <b>Warnings Issued:</b> {user_q['warnings']}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"💰 <b>Wallet Balance:</b> {fmt_curr(safe_float(user_q['balance']))}\n"
        f"📦 <b>Orders:</b> {user_q['orders_count']} | 💸 <b>Total Spent:</b> {fmt_curr(safe_float(user_q['spent']))}\n"
        f"📅 <b>Joined:</b> {esc(user_q['joined_date'])}"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Add Funds ➕", callback_data=f"usrctrl_add_{u_id}", style="success"),
                InlineKeyboardButton(text="Minus Funds ➖", callback_data=f"usrctrl_min_{u_id}", style="danger"),
            ],
            [
                InlineKeyboardButton(text="Unban ✅" if user_q["is_banned"] else "Ban 🚫", callback_data=f"usrctrl_ban_{u_id}", style="danger"),
                InlineKeyboardButton(text="Warn User ⚠️", callback_data=f"usrctrl_warn_{u_id}", style="danger"),
            ],
            [
                InlineKeyboardButton(
                    text="Remove VIP 🚫" if user_q["is_vip"] else "Give VIP 🌟",
                    callback_data=f"usrctrl_vip_{u_id}",
                    style="success",
                )
            ],
            [InlineKeyboardButton(text="Back to Admin", callback_data="admin_panel_back", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")],
        ]
    )
    if edit:
        await safe_edit(target_msg, text, reply_markup=kb)
    else:
        await target_msg.answer(text, reply_markup=kb, parse_mode="HTML")


@dp.message(AdminStates.manage_target_user)
async def process_user_lookup(m: Message, state: FSMContext) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    await render_user_control(m, m.text or "", state, edit=False)


@dp.callback_query(F.data.startswith("usrctrl_"))
async def handle_user_actions(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    _, action, uid_str = call.data.split("_", 2)
    u_id = int(uid_str)
    await state.update_data(target_u_id=u_id)

    if action == "ban":
        row = db_query("SELECT is_banned FROM users WHERE user_id=?", (u_id,), fetchone=True, commit=False)
        if row and row["is_banned"] == 0:
            kb = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(text="✅ Yes, Ban", callback_data=f"confirm_ban_{u_id}", style="danger"),
                        InlineKeyboardButton(text="❌ Cancel", callback_data="admin_user_control_start", style="primary"),
                    ]
                ]
            )
            await safe_edit(call, f"⚠️ Are you sure you want to <b>BAN</b> user <code>{u_id}</code>?", reply_markup=kb)
        else:
            db_query("UPDATE users SET is_banned=0 WHERE user_id=?", (u_id,))
            await call.answer("✅ User unbanned successfully!", show_alert=True)
            await render_user_control(call.message, str(u_id), state, edit=True)
    elif action == "vip":
        row = db_query("SELECT is_vip FROM users WHERE user_id=?", (u_id,), fetchone=True, commit=False)
        if row and row["is_vip"] == 1:
            db_query("UPDATE users SET is_vip=0 WHERE user_id=?", (u_id,))
            await call.answer("✅ VIP Removed!", show_alert=True)
        else:
            db_query("UPDATE users SET is_vip=1, vip_since=? WHERE user_id=?", (datetime.now().strftime("%Y-%m-%d"), u_id))
            await call.answer("✅ VIP Granted!", show_alert=True)
        await render_user_control(call.message, str(u_id), state, edit=True)
    elif action == "add":
        await safe_edit(call, "💰 Enter the amount to <b>ADD</b> to this user's wallet:", reply_markup=admin_back_kb())
        await state.set_state(AdminStates.wait_for_add_money)
    elif action == "min":
        await safe_edit(call, "💸 Enter the amount to <b>DEDUCT</b> from this user's wallet:", reply_markup=admin_back_kb())
        await state.set_state(AdminStates.wait_for_minus_money)
    elif action == "warn":
        await safe_edit(call, "⚠️ Type the strict warning message you want to send directly to this user:", reply_markup=admin_back_kb())
        await state.set_state(AdminStates.wait_for_warning)


@dp.callback_query(F.data.startswith("confirm_ban_"))
async def confirm_ban(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    u_id = int(call.data.split("_", 2)[2])
    db_query("UPDATE users SET is_banned=1 WHERE user_id=?", (u_id,))
    await call.answer("🔴 User has been banned!", show_alert=True)
    await state.clear()
    await render_user_control(call.message, str(u_id), state, edit=True)


@dp.message(AdminStates.wait_for_add_money)
async def exec_add_money(m: Message, state: FSMContext) -> None:
    try:
        amt = float(m.text or "")
    except ValueError:
        await m.answer("❌ Input must be a valid number.")
        return
    u_id = (await state.get_data())["target_u_id"]
    db_query("UPDATE users SET balance = balance + ? WHERE user_id=?", (amt, u_id))
    await m.answer(f"✅ Added {fmt_curr(amt)} to <code>{u_id}</code>.", reply_markup=admin_kb(), parse_mode="HTML")
    try:
        await bot.send_message(u_id, f"💰 <b>Wallet Top-up!</b>\nAdmin has manually added {fmt_curr(amt)} to your wallet.", parse_mode="HTML")
    except Exception:
        pass
    await state.clear()


@dp.message(AdminStates.wait_for_minus_money)
async def exec_minus_money(m: Message, state: FSMContext) -> None:
    try:
        amt = float(m.text or "")
    except ValueError:
        await m.answer("❌ Input must be a valid number.")
        return
    u_id = (await state.get_data())["target_u_id"]
    db_query("UPDATE users SET balance = MAX(0.0, balance - ?) WHERE user_id=?", (amt, u_id))
    await m.answer(f"✅ Deducted up to {fmt_curr(amt)} from <code>{u_id}</code>.", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.message(AdminStates.wait_for_warning)
async def exec_warn_user(m: Message, state: FSMContext) -> None:
    u_id = (await state.get_data())["target_u_id"]
    warn_text = (m.text or "").strip()
    db_query("UPDATE users SET warnings = warnings + 1 WHERE user_id=?", (u_id,))
    await m.answer(f"✅ Official warning dispatched to <code>{u_id}</code>.", reply_markup=admin_kb(), parse_mode="HTML")
    try:
        await bot.send_message(
            u_id,
            f"⚠️ <b>OFFICIAL WARNING FROM SYSTEM ADMIN:</b>\n\n{esc(warn_text)}\n\n<i>Subsequent infractions may lead to an automated grid ban.</i>",
            parse_mode="HTML",
        )
    except Exception:
        pass
    await state.clear()


# ==============================================================================
# 17. ADMIN STATS & PRODUCT MANAGEMENT
# ==============================================================================
@dp.callback_query(F.data == "admin_view_stats")
async def admin_dashboard_stats(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    stats = db_query(
        """
        SELECT
            (SELECT COUNT(*) FROM users) AS t_users,
            (SELECT COUNT(*) FROM users WHERE is_reseller=1) AS t_resellers,
            (SELECT COUNT(*) FROM users WHERE is_vip=1) AS t_vip,
            (SELECT COUNT(*) FROM products) AS t_prods,
            (SELECT COUNT(*) FROM product_keys WHERE is_used=0) AS t_keys,
            (SELECT COALESCE(SUM(spent), 0) FROM users) AS t_rev
        """,
        fetchone=True,
        commit=False,
    )
    msg = (
        f"📊 <b><u>GRID INTELLIGENCE DASHBOARD</u></b> 📊\n━━━━━━━━━━━━━━━━━━\n"
        f"👥 <b>Total Grid Users:</b> {stats['t_users']}\n"
        f"👑 <b>Wholesale Resellers:</b> {stats['t_resellers']}\n"
        f"🌟 <b>Elite VIP Members:</b> {stats['t_vip']}\n━━━━━━━━━━━━━━━━━━\n"
        f"📦 <b>Active Products:</b> {stats['t_prods']}\n"
        f"🔑 <b>Unused Keys in Vault:</b> {stats['t_keys']}\n"
        f"💰 <b>Total Gross Revenue:</b> {fmt_curr(safe_float(stats['t_rev']))}\n━━━━━━━━━━━━━━━━━━"
    )
    await safe_edit(call, msg, reply_markup=admin_back_kb())


@dp.callback_query(F.data == "admin_add_prod")
async def add_prod_start(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    rows = [
        [InlineKeyboardButton(text=cat, callback_data=f"addprod_cat_{idx}", icon_custom_emoji_id=get_category_emoji(cat), style="primary")]
        for idx, cat in enumerate(FIXED_CATEGORIES)
    ]
    rows.append([InlineKeyboardButton(text="Cancel", callback_data="admin_panel_back", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")])
    await safe_edit(call, "<b>Step 1:</b> Choose the <b>Category</b> for this product:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("addprod_cat_"))
async def add_prod_category_selected(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    category = _resolve_category(call.data.split("addprod_cat_", 1)[1])
    if not category:
        await call.answer("Invalid category.", show_alert=True)
        return
    await state.update_data(cat=category)
    await safe_edit(call, "<b>Step 2:</b> Enter <b>PANEL NAME</b>\n(e.g., 'MST PANEL', 'DRIP PANEL'):", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.add_prod_panel_name)


@dp.message(AdminStates.add_prod_panel_name)
async def add_prod_panel_name(m: Message, state: FSMContext) -> None:
    await state.update_data(panel_name=(m.text or "").strip())
    await m.answer("<b>Step 3:</b> Enter <b>PACKAGE DURATION/DATE NAME</b>\n(e.g., '7 Days', '1 Month'):", parse_mode="HTML")
    await state.set_state(AdminStates.add_prod_name)


@dp.message(AdminStates.add_prod_name)
async def add_prod_name(m: Message, state: FSMContext) -> None:
    await state.update_data(name=(m.text or "").strip())
    await m.answer("⏳ Enter Time Validity String (e.g., '24 Hours'):", parse_mode="HTML")
    await state.set_state(AdminStates.add_prod_validity)


@dp.message(AdminStates.add_prod_validity)
async def add_prod_validity(m: Message, state: FSMContext) -> None:
    await state.update_data(validity=(m.text or "").strip())
    await m.answer("📱 Enter strict Device Enforcement Limit (e.g., '1 Device HWID'):", parse_mode="HTML")
    await state.set_state(AdminStates.add_prod_device_limit)


@dp.message(AdminStates.add_prod_device_limit)
async def add_prod_device_limit(m: Message, state: FSMContext) -> None:
    await state.update_data(device_limit=(m.text or "").strip())
    await m.answer("💰 Enter standard <b>User Price</b> in Rupees (₹) (e.g., 500):", parse_mode="HTML")
    await state.set_state(AdminStates.add_prod_price)


@dp.message(AdminStates.add_prod_price)
async def add_prod_price(m: Message, state: FSMContext) -> None:
    try:
        await state.update_data(price=float(m.text or ""))
        await m.answer("👑 Enter wholesale <b>Reseller Price</b> in Rupees (₹) (e.g., 300):", parse_mode="HTML")
        await state.set_state(AdminStates.add_prod_reseller_price)
    except ValueError:
        await m.answer("❌ Invalid input! Must be a number.")


@dp.message(AdminStates.add_prod_reseller_price)
async def add_prod_reseller_price(m: Message, state: FSMContext) -> None:
    try:
        await state.update_data(reseller_price=float(m.text or ""))
        await m.answer("🔗 Enter direct APK/Payload Download Link (or type 'none' to omit):", parse_mode="HTML")
        await state.set_state(AdminStates.add_prod_apk)
    except ValueError:
        await m.answer("❌ Invalid input! Must be a number.")


@dp.message(AdminStates.add_prod_apk)
async def add_prod_apk(m: Message, state: FSMContext) -> None:
    txt = (m.text or "").strip()
    await state.update_data(apk="" if txt.lower() == "none" else txt)
    await m.answer(
        "⚡ <b>Key Delivery Mode</b>\n\n"
        "• Type <code>auto</code> to enable <b>Built-in Auto Key Generator</b>\n"
        "• Send an <b>API PID</b> (e.g. <code>151</code>) for external supplier API\n"
        "• Or type <code>none</code> to paste manual keys",
        parse_mode="HTML",
    )
    await state.set_state(AdminStates.add_prod_api_pid)


@dp.message(AdminStates.add_prod_api_pid)
async def add_prod_api_pid(m: Message, state: FSMContext) -> None:
    txt = (m.text or "").strip()
    if txt.lower() in ("auto", "autogen", "generate"):
        await m.answer(
            "⚡ <b>Auto Key Prefix</b>\n\nSend a short prefix for generated keys (e.g. <code>DEMO</code> → <code>DEMO-XXXX-XXXX-XXXX</code>).\nType <code>none</code> for default <code>KEY</code>:",
            parse_mode="HTML",
        )
        await state.set_state(AdminStates.add_prod_auto_prefix)
        return
    if txt.lower() in ("none", "no", "skip", ""):
        await m.answer("📥 <b>Vault Injection Phase</b>\n\nPaste all the license <b>Keys</b> (1 key per newline):", parse_mode="HTML")
        await state.set_state(AdminStates.add_prod_keys)
        return
    await state.update_data(api_pid=txt)
    await m.answer("⏱ Send the API <b>duration</b> name (e.g. <code>1 Day</code>, <code>7 Days</code>).\nType <code>none</code> if not shared.", parse_mode="HTML")
    await state.set_state(AdminStates.add_prod_api_duration)




@dp.message(AdminStates.add_prod_auto_prefix)
async def add_prod_auto_prefix(m: Message, state: FSMContext) -> None:
    txt = (m.text or "").strip()
    prefix = "KEY" if txt.lower() in ("none", "no", "skip", "") else re.sub(r"[^A-Za-z0-9]", "", txt).upper()[:8] or "KEY"
    data = await state.get_data()
    db_query(
        "INSERT INTO products (category, panel_name, name, price_inr, reseller_price, stock, apk_link, validity, device_limit, auto_gen, key_prefix) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)",
        (data["cat"], data["panel_name"], data["name"], data["price"], data["reseller_price"], 999, data["apk"], data["validity"], data["device_limit"], prefix),
    )
    await m.answer(
        f"✅ <b>Product added with AUTO KEY GENERATOR!</b>\n\n"
        f"📦 {esc(data['cat'])} -> {esc(data['panel_name'])} -> {esc(data['name'])}\n"
        f"⚡ Key Format: <code>{esc(prefix)}-XXXX-XXXX-XXXX</code>\n"
        f"💰 User Price: {fmt_curr(data['price'])} | 👑 Reseller: {fmt_curr(data['reseller_price'])}",
        reply_markup=admin_kb(),
        parse_mode="HTML",
    )
    await state.clear()


@dp.message(AdminStates.add_prod_api_duration)
async def add_prod_api_duration(m: Message, state: FSMContext) -> None:
    txt = (m.text or "").strip()
    duration = "" if txt.lower() in ("none", "no", "skip", "") else txt
    data = await state.get_data()
    db_query(
        "INSERT INTO products (category, panel_name, name, price_inr, reseller_price, stock, apk_link, validity, device_limit, api_product_id, api_duration) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (data["cat"], data["panel_name"], data["name"], data["price"], data["reseller_price"], 999, data["apk"], data["validity"], data["device_limit"], data["api_pid"], duration),
    )
    await m.answer(
        f"✅ <b>Product added with AUTO KEY (API)!</b>\n\n"
        f"📦 {esc(data['cat'])} -> {esc(data['panel_name'])} -> {esc(data['name'])}\n"
        f"🔌 API PID: <code>{esc(data['api_pid'])}</code>{' | ' + esc(duration) if duration else ''}\n"
        f"💰 User Price: {fmt_curr(data['price'])} | 👑 Reseller: {fmt_curr(data['reseller_price'])}",
        reply_markup=admin_kb(),
        parse_mode="HTML",
    )
    await state.clear()


@dp.message(AdminStates.add_prod_keys)
async def add_prod_keys(m: Message, state: FSMContext) -> None:
    keys = [k.strip() for k in (m.text or "").strip().splitlines() if k.strip()]
    data = await state.get_data()
    stock = len(keys)
    with db_transaction() as conn:
        cur = conn.execute(
            "INSERT INTO products (category, panel_name, name, price_inr, reseller_price, stock, apk_link, validity, device_limit) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (data["cat"], data["panel_name"], data["name"], data["price"], data["reseller_price"], stock, data["apk"], data["validity"], data["device_limit"]),
        )
        prod_id = cur.lastrowid
        conn.executemany("INSERT INTO product_keys (product_id, key_text) VALUES (?, ?)", [(prod_id, k) for k in keys])

    await m.answer(
        f"✅ <b>Data Deployment Successful!</b>\n\n"
        f"📦 {esc(data['cat'])} -> {esc(data['panel_name'])} -> {esc(data['name'])}\n"
        f"🔒 Vault Stock: {stock} Keys injected.\n"
        f"💰 User Price: {fmt_curr(data['price'])} | 👑 Reseller: {fmt_curr(data['reseller_price'])}",
        reply_markup=admin_kb(),
        parse_mode="HTML",
    )
    await state.clear()


@dp.callback_query(F.data == "admin_manage_prods")
async def admin_manage_prods(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    prods = db_query("SELECT id, name, category, panel_name, stock, is_active FROM products ORDER BY category, panel_name", fetchall=True, commit=False)
    if not prods:
        await safe_edit(call, "📦 Store Database is completely empty.", reply_markup=admin_back_kb())
        return
    rows = [
        [
            InlineKeyboardButton(
                text=f"{'🟢' if p['is_active'] else '🔴'} [{p['category']}] {p['panel_name'] or ''} - {p['name']} (Stock: {p['stock']})",
                callback_data=f"admin_view_p_{p['id']}",
                style="primary",
            )
        ]
        for p in prods[:90]
    ]
    rows.append([InlineKeyboardButton(text="Back to Admin", callback_data="admin_panel_back", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")])
    await safe_edit(call, "📦 <b>Database Editor: Select Node to modify</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("admin_view_p_"))
async def admin_view_product(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    p_id = int(call.data.split("_")[3])
    prod = db_query("SELECT * FROM products WHERE id=?", (p_id,), fetchone=True, commit=False)
    if not prod:
        await call.answer("❌ Product not found!", show_alert=True)
        return
    api_pid_now = (prod["api_product_id"] or "").strip()
    api_dur_now = (prod["api_duration"] or "").strip()
    is_auto_now = bool(prod["auto_gen"]) if "auto_gen" in prod.keys() else False
    prefix_now = (prod["key_prefix"] or "KEY") if "key_prefix" in prod.keys() else "KEY"
    api_line = (
        f"<code>{esc(api_pid_now)}</code>{' | ' + esc(api_dur_now) if api_dur_now else ''} (API AUTO ✅)"
        if api_pid_now
        else (f"⚡ Built-in Auto Gen ON (<code>{esc(prefix_now)}-XXXX-XXXX-XXXX</code>)" if is_auto_now else "Manual Vault Keys")
    )
    text = (
        f"📦 <b><u>NODE DEEP DIVE DETAILS</u></b>\n━━━━━━━━━━━━━━━━━━\n"
        f"<b>ID:</b> <code>{prod['id']}</code>\n"
        f"<b>Panel Group:</b> {esc(prod['category'])}\n"
        f"<b>Panel Name:</b> {esc(prod['panel_name'])}\n"
        f"<b>Package Date/Time:</b> {esc(prod['name'])}\n"
        f"<b>Standard Price:</b> {fmt_curr(safe_float(prod['price_inr']))}\n"
        f"👑 <b>Wholesale Price:</b> {fmt_curr(safe_float(prod['reseller_price']))}\n"
        f"<b>Vault Stock:</b> {prod['stock']}\n"
        f"<b>Payload Link:</b> {esc(prod['apk_link'] or 'None')}\n"
        f"<b>Time Config:</b> {esc(prod['validity'])}\n"
        f"<b>HWID Limit:</b> {esc(prod['device_limit'])}\n"
        f"<b>Visibility:</b> {'Active' if prod['is_active'] else 'Hidden'}\n"
        f"🔌 <b>API PID:</b> {api_line}\n━━━━━━━━━━━━━━━━━━"
    )
    toggle_btn_text = "Hide Product 👁‍🗨" if prod["is_active"] else "Unhide Product 👁"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Edit Panel Group 🏷️", callback_data=f"edit_p_{p_id}_cat", style="primary"),
                InlineKeyboardButton(text="Edit Panel Name 🏷️", callback_data=f"edit_p_{p_id}_panel_name", style="primary"),
            ],
            [InlineKeyboardButton(text="Edit Package Name ✏️", callback_data=f"edit_p_{p_id}_name", style="primary")],
            [
                InlineKeyboardButton(text="Edit Price 💰", callback_data=f"edit_p_{p_id}_price", style="primary"),
                InlineKeyboardButton(text="Edit R-Price 👑", callback_data=f"edit_p_{p_id}_rprice", style="primary"),
            ],
            [
                InlineKeyboardButton(text="Edit Validity ⏳", callback_data=f"edit_p_{p_id}_validity", style="primary"),
                InlineKeyboardButton(text="Edit Device 📱", callback_data=f"edit_p_{p_id}_device", style="primary"),
            ],
            [
                InlineKeyboardButton(text="Edit APK Link 🔗", callback_data=f"edit_p_{p_id}_apk", style="primary"),
                InlineKeyboardButton(text="Add Keys ➕", callback_data=f"edit_p_{p_id}_keys", style="success"),
            ],
            [
                InlineKeyboardButton(text="⚡ Auto Key Gen", callback_data=f"edit_p_{p_id}_autogen", style="success"),
                InlineKeyboardButton(text="🔌 Set API PID", callback_data=f"edit_p_{p_id}_apipid", style="primary"),
            ],
            [
                InlineKeyboardButton(text="Delete Key 🗑", callback_data=f"delkey_p_{p_id}", style="danger"),
                InlineKeyboardButton(text=toggle_btn_text, callback_data=f"toggle_p_{p_id}", style="danger"),
            ],
            [
                InlineKeyboardButton(text="Nuke Full Node 🗑", callback_data=f"delete_p_{p_id}", style="danger"),
                InlineKeyboardButton(text="BACK", callback_data="admin_manage_prods", icon_custom_emoji_id=get_emoji_icon("back"), style="danger"),
            ],
        ]
    )
    await safe_edit(call, text, reply_markup=kb, disable_web_page_preview=True)


@dp.callback_query(F.data.startswith("toggle_p_"))
async def admin_toggle_product(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    p_id = int(call.data.split("_")[2])
    row = db_query("SELECT is_active FROM products WHERE id=?", (p_id,), fetchone=True, commit=False)
    if not row:
        return
    db_query("UPDATE products SET is_active=? WHERE id=?", (0 if row["is_active"] == 1 else 1, p_id))
    await call.answer("Visibility updated successfully!", show_alert=True)
    await admin_view_product(call)


@dp.callback_query(F.data.startswith("edit_p_"))
async def start_edit_product(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    parts = call.data.split("_", 3)
    if len(parts) < 4:
        await call.answer("Invalid callback data.", show_alert=True)
        return
    p_id, field = int(parts[2]), parts[3]
    await state.update_data(edit_p_id=p_id, edit_field=field)
    if field == "autogen":
        await safe_edit(
            call,
            "⚡ <b>Built-in Auto Key Generator</b>\n\n"
            "Send a <b>Key Prefix</b> (e.g. <code>DEMO</code>) to enable auto-generation on every purchase.\n"
            "Or type <code>off</code> to disable auto-generation and use manual keys.",
            reply_markup=admin_back_kb(),
        )
        await state.set_state(AdminStates.wait_for_auto_prefix)
    elif field == "apipid":
        await safe_edit(
            call,
            "🔌 Send the <b>API PID (CODE)</b> for this product (e.g. <code>151</code>).\n\nType <code>off</code> to remove API link and use manual keys.",
            reply_markup=admin_back_kb(),
        )
        await state.set_state(AdminStates.wait_for_api_pid)
    elif field == "keys":
        await safe_edit(call, "📥 <b>Vault Injection</b>\nPaste the <b>NEW KEYS</b> to append (1 key per line):", reply_markup=admin_back_kb())
        await state.set_state(AdminStates.wait_for_add_keys)
    else:
        labels = {
            "cat": "New Panel Group/Category Name",
            "panel_name": "New Panel Name",
            "name": "New Package/Date Name",
            "price": "New Standard Price in ₹",
            "rprice": "New Reseller Price in ₹",
            "validity": "New Time Validity String",
            "device": "New HWID Limit String",
            "apk": 'New Payload Link (or type "none")',
        }
        await safe_edit(call, f"✏️ Input the required data for: <b>{labels.get(field, field)}</b>", reply_markup=admin_back_kb())
        await state.set_state(AdminStates.wait_for_new_value)


@dp.message(AdminStates.wait_for_new_value)
async def process_edit_value(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    p_id, field = data["edit_p_id"], data["edit_field"]
    new_val: Any = (m.text or "").strip()

    if field in ("price", "rprice"):
        try:
            new_val = float(new_val)
        except ValueError:
            await m.answer("❌ Invalid number format. Please enter a valid price.")
            return
    elif field == "apk":
        new_val = "" if new_val.lower() == "none" else new_val

    col_map = {
        "cat": "category",
        "panel_name": "panel_name",
        "name": "name",
        "price": "price_inr",
        "rprice": "reseller_price",
        "validity": "validity",
        "device": "device_limit",
        "apk": "apk_link",
    }
    col = col_map.get(field)
    if col:
        db_query(f"UPDATE products SET {col}=? WHERE id=?", (new_val, p_id))
    await m.answer("✅ <b>Node updated gracefully!</b>", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()




@dp.message(AdminStates.wait_for_auto_prefix)
async def process_edit_auto_prefix(m: Message, state: FSMContext) -> None:
    p_id = (await state.get_data())["edit_p_id"]
    txt = (m.text or "").strip()
    if txt.lower() in ("off", "disable", "no"):
        with db_transaction() as conn:
            conn.execute("UPDATE products SET auto_gen=0 WHERE id=?", (p_id,))
            conn.execute(
                "UPDATE products SET stock=(SELECT COUNT(*) FROM product_keys WHERE product_id=? AND is_used=0) WHERE id=?",
                (p_id, p_id),
            )
        await state.clear()
        await m.answer("✅ Built-in Auto Key Gen disabled. Product now uses manual vault keys.", reply_markup=admin_kb(), parse_mode="HTML")
        return
    prefix = re.sub(r"[^A-Za-z0-9]", "", txt).upper()[:8] or "KEY"
    db_query("UPDATE products SET auto_gen=1, key_prefix=?, api_product_id='', stock=999 WHERE id=?", (prefix, p_id))
    await state.clear()
    await m.answer(
        f"✅ <b>Auto Key Generator enabled!</b>\nProduct #{p_id} will now generate keys like <code>{esc(prefix)}-XXXX-XXXX-XXXX</code> on every purchase.",
        reply_markup=admin_kb(),
        parse_mode="HTML",
    )


@dp.message(AdminStates.wait_for_api_pid)
async def process_edit_api_pid(m: Message, state: FSMContext) -> None:
    p_id = (await state.get_data())["edit_p_id"]
    txt = (m.text or "").strip()
    if txt.lower() in ("off", "none", "remove"):
        db_query("UPDATE products SET api_product_id='', api_duration='' WHERE id=?", (p_id,))
        await state.clear()
        await m.answer("✅ API link removed. This product uses manual keys again.", reply_markup=admin_kb(), parse_mode="HTML")
        return
    await state.update_data(new_api_pid=txt)
    await m.answer("⏱ Send the API <b>duration</b> name (e.g. <code>1 Day</code>).\nType <code>none</code> if not shared.", parse_mode="HTML")
    await state.set_state(AdminStates.wait_for_api_duration)


@dp.message(AdminStates.wait_for_api_duration)
async def process_edit_api_duration(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    p_id, pid = data["edit_p_id"], data["new_api_pid"]
    txt = (m.text or "").strip()
    duration = "" if txt.lower() in ("none", "no", "skip", "") else txt
    db_query("UPDATE products SET api_product_id=?, api_duration=?, stock=999 WHERE id=?", (pid, duration, p_id))
    await state.clear()
    await m.answer(
        f"✅ <b>API linked!</b> PID <code>{esc(pid)}</code>{' | ' + esc(duration) if duration else ''}\nKeys now come automatically on every purchase.",
        reply_markup=admin_kb(),
        parse_mode="HTML",
    )


@dp.message(AdminStates.wait_for_add_keys)
async def process_add_keys(m: Message, state: FSMContext) -> None:
    p_id = (await state.get_data())["edit_p_id"]
    keys = [k.strip() for k in (m.text or "").strip().splitlines() if k.strip()]
    if not keys:
        await m.answer("❌ Zero valid keys found.", reply_markup=admin_kb(), parse_mode="HTML")
        await state.clear()
        return
    with db_transaction() as conn:
        conn.executemany("INSERT INTO product_keys (product_id, key_text) VALUES (?, ?)", [(p_id, k) for k in keys])
        conn.execute(
            "UPDATE products SET stock=(SELECT COUNT(*) FROM product_keys WHERE product_id=? AND is_used=0) WHERE id=?",
            (p_id, p_id),
        )
    await m.answer(f"✅ <b>Vault Secure!</b> {len(keys)} new keys appended.", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data.startswith("delete_p_"))
async def admin_delete_product(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    p_id = int(call.data.split("_")[2])
    with db_transaction() as conn:
        conn.execute("DELETE FROM products WHERE id=?", (p_id,))
        conn.execute("DELETE FROM product_keys WHERE product_id=?", (p_id,))
    await call.answer("☢️ Node and vault deleted.", show_alert=True)
    await admin_manage_prods(call)


@dp.callback_query(F.data.startswith("delkey_p_"))
async def admin_delete_key_start(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    await state.update_data(del_p_id=int(call.data.split("_")[2]))
    await safe_edit(call, "🗑 Send the <b>exact string match</b> of the key you wish to purge from the vault:", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.wait_for_delete_key)


@dp.message(AdminStates.wait_for_delete_key)
async def process_delete_key(m: Message, state: FSMContext) -> None:
    p_id = (await state.get_data())["del_p_id"]
    key_to_delete = (m.text or "").strip()
    key_data = db_query(
        "SELECT id, is_used FROM product_keys WHERE product_id=? AND key_text=?",
        (p_id, key_to_delete),
        fetchone=True,
        commit=False,
    )
    if not key_data:
        await m.answer("❌ Key not found.", reply_markup=admin_back_kb(), parse_mode="HTML")
        return
    if key_data["is_used"] == 1:
        await m.answer("⚠️ Action Blocked: This key has already been dispatched to a user.", reply_markup=admin_back_kb(), parse_mode="HTML")
        return
    with db_transaction() as conn:
        conn.execute("DELETE FROM product_keys WHERE id=?", (key_data["id"],))
        conn.execute(
            "UPDATE products SET stock=(SELECT COUNT(*) FROM product_keys WHERE product_id=? AND is_used=0) WHERE id=?",
            (p_id, p_id),
        )
    await m.answer(f"✅ Key <code>{esc(key_to_delete)}</code> securely purged from vault.", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


# ==============================================================================
# 18. ADMIN TICKETS, BROADCAST, COUPONS, RESELLERS & SETTINGS
# ==============================================================================
@dp.callback_query(F.data == "admin_view_tickets")
async def admin_view_tickets(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    t = db_query("SELECT id, user_id, message, created_at FROM tickets WHERE status='Open' LIMIT 1", fetchone=True, commit=False)
    if not t:
        await call.answer("✅ Zero pending issues. Grid is clean!", show_alert=True)
        return
    text = f"🎫 <b><u>ACTIVE TICKET #{t['id']}</u></b>\n👤 <b>Origin UID:</b> <code>{t['user_id']}</code>\n📅 <b>Timestamp:</b> {esc(t['created_at'])}\n\n📝 <b>Payload:</b>\n{esc(t['message'])}"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💬 Formulate Reply", callback_data=f"reply_ticket_{t['id']}_{t['user_id']}", style="primary")],
            [InlineKeyboardButton(text="❌ Force Close Ticket", callback_data=f"close_ticket_{t['id']}", style="danger")],
            [InlineKeyboardButton(text="Back to Admin", callback_data="admin_panel_back", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")],
        ]
    )
    await safe_edit(call, text, reply_markup=kb)


@dp.callback_query(F.data.startswith("close_ticket_"))
async def close_ticket(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    db_query("UPDATE tickets SET status='Closed' WHERE id=?", (call.data.split("_")[2],))
    await call.answer("✅ Status set to Closed.", show_alert=True)
    await admin_view_tickets(call)


@dp.callback_query(F.data.startswith("reply_ticket_"))
async def reply_ticket_start(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    _, _, ticket_id, user_id = call.data.split("_")
    await state.update_data(ticket_id=ticket_id, user_id=int(user_id))
    await safe_edit(call, f"💬 Formulating reply for node <code>{user_id}</code>.\n\nType your message payload:", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.ticket_reply_msg)


@dp.message(AdminStates.ticket_reply_msg)
async def send_ticket_reply(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    try:
        await bot.send_message(data["user_id"], f"📞 <b>Admin Reply (Ref #{data['ticket_id']}):</b>\n\n{esc(m.text)}", parse_mode="HTML")
        db_query("UPDATE tickets SET status='Closed' WHERE id=?", (data["ticket_id"],))
        await m.answer("✅ Payload delivered and ticket closed.", reply_markup=admin_kb(), parse_mode="HTML")
    except Exception as e:
        await m.answer(f"❌ Transmission Error: {esc(e)}", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "admin_broadcast_btn")
async def admin_broadcast_start(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    await safe_edit(call, "📢 <b>Mass Broadcast Protocol</b>\n\nSend the rich message payload you wish to transmit globally:", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.broadcast_msg)


@dp.message(AdminStates.broadcast_msg)
async def admin_broadcast_send(message: Message, state: FSMContext) -> None:
    users = db_query("SELECT user_id FROM users", fetchall=True, commit=False) or []
    sent, failed = 0, 0
    status_msg = await message.answer("⏳ Broadcast protocol initiated... Do not interrupt.", parse_mode="HTML")
    for u in users:
        try:
            await message.send_copy(chat_id=u["user_id"])
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)
    await safe_edit(status_msg, f"✅ <b>Global Broadcast Complete!</b>\n\n🟢 Nodes reached: {sent}\n🔴 Nodes failed/blocked: {failed}", reply_markup=admin_kb())
    await state.clear()


@dp.callback_query(F.data == "admin_create_coupon")
async def admin_create_coupon_start(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    await safe_edit(call, "🎟 Enter an alphanumeric Promo Code:", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.add_coupon_code)


@dp.message(AdminStates.add_coupon_code)
async def admin_coupon_code(m: Message, state: FSMContext) -> None:
    await state.update_data(code=(m.text or "").strip().upper())
    await m.answer("💰 Enter the monetary reward in <b>RUPEES (₹)</b>:", parse_mode="HTML")
    await state.set_state(AdminStates.add_coupon_amount)


@dp.message(AdminStates.add_coupon_amount)
async def admin_coupon_amount(m: Message, state: FSMContext) -> None:
    try:
        await state.update_data(amount=float(m.text or ""))
        await m.answer("👥 Enter the maximum number of uses for this code:", parse_mode="HTML")
        await state.set_state(AdminStates.add_coupon_uses)
    except ValueError:
        await m.answer("❌ Non-numerical data detected. Aborting.")


@dp.message(AdminStates.add_coupon_uses)
async def admin_coupon_uses(m: Message, state: FSMContext) -> None:
    try:
        uses = int(m.text or "")
    except ValueError:
        await m.answer("❌ Non-numerical data detected. Aborting.")
        return
    data = await state.get_data()
    db_query("INSERT OR REPLACE INTO coupons (code, amount, uses_left) VALUES (?, ?, ?)", (data["code"], data["amount"], uses))
    await m.answer(
        f"✅ Protocol <b>{esc(data['code'])}</b> encoded!\nReward: {fmt_curr(data['amount'])}\nLimit: {uses} uses.",
        reply_markup=admin_kb(),
        parse_mode="HTML",
    )
    await state.clear()


@dp.callback_query(F.data == "admin_reseller_menu")
async def admin_reseller_menu(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    sys_status = get_setting("reseller_system_status", "ON")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="➕ Grant Reseller Rights", callback_data="reseller_make", style="success"),
                InlineKeyboardButton(text="➖ Revoke Reseller", callback_data="reseller_remove", style="danger"),
            ],
            [InlineKeyboardButton(text="📋 Audit Active Resellers", callback_data="reseller_view", style="primary")],
            [
                InlineKeyboardButton(
                    text=f"{'🟢' if sys_status == 'ON' else '🔴'} Auto-Upgrade System: {sys_status}",
                    callback_data="admin_toggle_reseller_sys",
                    style="success" if sys_status == "ON" else "danger",
                )
            ],
            [InlineKeyboardButton(text="Back to Admin", callback_data="admin_panel_back", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")],
        ]
    )
    await safe_edit(call, "👑 <b>Wholesale Reseller Protocols</b>\nSelect administrative action:", reply_markup=kb)


@dp.callback_query(F.data == "admin_toggle_reseller_sys")
async def toggle_reseller_sys(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    new_status = "OFF" if get_setting("reseller_system_status", "ON") == "ON" else "ON"
    set_setting("reseller_system_status", new_status)
    await admin_reseller_menu(call)


@dp.callback_query(F.data.in_(["reseller_make", "reseller_remove"]))
async def reseller_prompt_id(call: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(reseller_action=call.data)
    await safe_edit(call, "👤 Identify target node. Input <b>User ID</b> or <b>@username</b>:", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.reseller_manage_id)


@dp.message(AdminStates.reseller_manage_id)
async def process_reseller_manage(m: Message, state: FSMContext) -> None:
    action = (await state.get_data())["reseller_action"]
    target = (m.text or "").strip().lstrip("@")
    user_q = db_query("SELECT user_id, first_name FROM users WHERE user_id=? OR username=? COLLATE NOCASE", (target, target), fetchone=True, commit=False)
    if not user_q:
        await m.answer("❌ Target not found in database.", reply_markup=admin_back_kb(), parse_mode="HTML")
        return
    u_id, u_name = user_q["user_id"], esc(user_q["first_name"])
    if action == "reseller_make":
        db_query("UPDATE users SET is_reseller=1, reseller_since=?, account_type='Reseller' WHERE user_id=?", (datetime.now().strftime("%Y-%m-%d"), u_id))
        await m.answer(f"✅ Credentials upgraded. <b>{u_name}</b> (<code>{u_id}</code>) has reseller rights.", reply_markup=admin_kb(), parse_mode="HTML")
    else:
        db_query("UPDATE users SET is_reseller=0, account_type='Regular' WHERE user_id=?", (u_id,))
        await m.answer(f"✅ Credentials revoked. <b>{u_name}</b> (<code>{u_id}</code>) is back to regular user.", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "reseller_view")
async def reseller_view(call: CallbackQuery) -> None:
    resellers = db_query("SELECT user_id, first_name, username FROM users WHERE is_reseller=1", fetchall=True, commit=False)
    if not resellers:
        await safe_edit(call, "📋 Zero active resellers found.", reply_markup=admin_back_kb())
        return
    text = "👑 <b><u>ACTIVE RESELLER AUDIT LOG</u></b> 👑\n━━━━━━━━━━━━━━━━━━\n"
    for r in resellers:
        uname = f"(@{esc(r['username'])})" if r["username"] else ""
        text += f"👤 {esc(r['first_name'])} {uname}\n🆔 <code>{r['user_id']}</code>\n\n"
    await safe_edit(call, text, reply_markup=admin_back_kb())


@dp.callback_query(F.data == "admin_set_video")
async def admin_set_video_start(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    await safe_edit(call, "📹 Input direct streaming / YouTube Link for Tutorial system:\n<i>(Or type 'None' to clear registry):</i>", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.wait_for_howto_video)


@dp.message(AdminStates.wait_for_howto_video)
async def exec_set_video(m: Message, state: FSMContext) -> None:
    set_setting("how_to_video", (m.text or "").strip())
    await m.answer("✅ Routing complete. Video linked.", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "admin_edit_emojis")
async def admin_edit_emojis(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    rows = db_query("SELECT key, value FROM settings WHERE key LIKE 'emoji_%' ORDER BY key", fetchall=True, commit=False)
    kb_rows = [
        [InlineKeyboardButton(text=f"{r['key'].removeprefix('emoji_')} (ID: {r['value'] or 'Not set'})", callback_data=f"edit_emoji_{r['key'].removeprefix('emoji_')}", style="primary")]
        for r in rows[:90]
    ]
    kb_rows.append([InlineKeyboardButton(text="Back to Admin", callback_data="admin_panel_back", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")])
    await safe_edit(call, "🎨 <b>Edit All Emojis</b>\nChoose an emoji slot to change its ID:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))


@dp.callback_query(F.data.startswith("edit_emoji_"))
async def admin_edit_emoji_prompt(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    slot = call.data.split("edit_emoji_", 1)[1]
    await state.update_data(emoji_slot=slot)
    current = get_setting(f"emoji_{slot}", "Not set")
    await safe_edit(call, f"✏️ Enter new emoji ID for <b>{esc(slot)}</b>:\nCurrent: {esc(current)}\n(Type <code>reset</code> to restore default)", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.wait_for_emoji_slot)


@dp.message(AdminStates.wait_for_emoji_slot)
async def save_emoji_slot(m: Message, state: FSMContext) -> None:
    slot = (await state.get_data())["emoji_slot"]
    new_id = (m.text or "").strip()
    if new_id.lower() in ("", "reset", "default"):
        db_query("DELETE FROM settings WHERE key=?", (f"emoji_{slot}",))
        await m.answer(f"✅ Reset emoji for '{esc(slot)}' to default.", reply_markup=admin_kb(), parse_mode="HTML")
    elif not new_id.isdigit():
        await m.answer("❌ Invalid ID! Must be numeric.", reply_markup=admin_kb(), parse_mode="HTML")
    else:
        set_setting(f"emoji_{slot}", new_id)
        await m.answer(f"✅ Emoji for '{esc(slot)}' updated to ID {new_id}.", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "admin_edit_ui_menu")
async def admin_edit_ui_menu(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Edit Start Menu Text", callback_data="edit_ui_start_menu", style="primary")],
            [InlineKeyboardButton(text="Edit VIP Menu Text", callback_data="edit_ui_vip_menu", style="primary")],
            [InlineKeyboardButton(text="Edit Add Balance Text", callback_data="edit_ui_add_balance_menu", style="primary")],
            [InlineKeyboardButton(text="Back to Admin", callback_data="admin_panel_back", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")],
        ]
    )
    await safe_edit(call, "✏️ <b>Edit User Interface Texts</b>\nSelect which text you want to modify:", reply_markup=kb)


@dp.callback_query(F.data.startswith("edit_ui_"))
async def admin_edit_ui_prompt(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    ui_key = call.data.removeprefix("edit_ui_")
    await state.update_data(ui_key=ui_key)
    current_text = get_setting(f"ui_{ui_key}", UI_TEXTS.get(ui_key, ""))
    await safe_edit(
        call,
        f"📝 Send the new HTML template for <b>{esc(ui_key.upper())}</b>.\n\nCurrent template:\n<code>{esc(current_text[:3000])}</code>",
        reply_markup=admin_back_kb(),
    )
    await state.set_state(AdminStates.edit_ui_text)


@dp.message(AdminStates.edit_ui_text)
async def admin_save_ui_text(m: Message, state: FSMContext) -> None:
    ui_key = (await state.get_data())["ui_key"]
    set_setting(f"ui_{ui_key}", m.text or "")
    await m.answer(f"✅ UI text <b>{esc(ui_key)}</b> updated successfully!", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "admin_edit_reseller_price")
async def admin_edit_reseller_price_start(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    prods = db_query("SELECT id, name, category, panel_name, reseller_price FROM products ORDER BY category, panel_name", fetchall=True, commit=False)
    if not prods:
        await safe_edit(call, "No products to edit.", reply_markup=admin_back_kb())
        return
    rows = [
        [
            InlineKeyboardButton(
                text=f"{p['category']} - {p['panel_name'] or ''} - {p['name']} (₹{safe_float(p['reseller_price']):.2f})",
                callback_data=f"edit_reseller_{p['id']}",
                style="primary",
            )
        ]
        for p in prods[:90]
    ]
    rows.append([InlineKeyboardButton(text="Back to Admin", callback_data="admin_panel_back", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")])
    await safe_edit(call, "👑 <b>Edit Reseller Price per Product</b>\nSelect a product:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("edit_reseller_"))
async def admin_edit_reseller_price_prompt(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    await state.update_data(edit_reseller_prod_id=int(call.data.split("_")[2]))
    await safe_edit(call, "💰 Enter the new <b>Reseller Price</b> in Rupees (₹) for this product:", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.edit_reseller_price)


@dp.message(AdminStates.edit_reseller_price)
async def admin_save_reseller_price(m: Message, state: FSMContext) -> None:
    try:
        new_price = float(m.text or "")
    except ValueError:
        await m.answer("❌ Invalid number. Please enter a valid price.")
        return
    prod_id = (await state.get_data())["edit_reseller_prod_id"]
    db_query("UPDATE products SET reseller_price=? WHERE id=?", (new_price, prod_id))
    await m.answer(f"✅ Reseller price updated to {fmt_curr(new_price)} for product ID {prod_id}.", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "admin_set_reseller_fee")
async def admin_set_reseller_fee(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    await safe_edit(call, "💰 Enter the new <b>Reseller Setup Fee</b> in Rupees (₹):\nCurrent: " + get_setting("reseller_setup_fee", "200.0"), reply_markup=admin_back_kb())
    await state.set_state(AdminStates.wait_for_reseller_setup_fee)


@dp.message(AdminStates.wait_for_reseller_setup_fee)
async def admin_save_reseller_fee(m: Message, state: FSMContext) -> None:
    try:
        fee = float(m.text or "")
    except ValueError:
        await m.answer("❌ Invalid number.")
        return
    set_setting("reseller_setup_fee", str(fee))
    await m.answer(f"✅ Reseller setup fee updated to {fmt_curr(fee)}.", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "admin_set_reseller_min")
async def admin_set_reseller_min(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    await safe_edit(call, "💳 Enter the new <b>Minimum Balance</b> required to become reseller (₹):\nCurrent: " + get_setting("reseller_min_balance", "500.0"), reply_markup=admin_back_kb())
    await state.set_state(AdminStates.wait_for_reseller_min_balance)


@dp.message(AdminStates.wait_for_reseller_min_balance)
async def admin_save_reseller_min(m: Message, state: FSMContext) -> None:
    try:
        min_bal = float(m.text or "")
    except ValueError:
        await m.answer("❌ Invalid number.")
        return
    set_setting("reseller_min_balance", str(min_bal))
    await m.answer(f"✅ Minimum reseller balance updated to {fmt_curr(min_bal)}.", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "admin_set_support_links")
async def admin_set_support_links(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📞 Set Telegram Link", callback_data="admin_set_telegram", style="primary")],
            [InlineKeyboardButton(text="📱 Set WhatsApp Link", callback_data="admin_set_whatsapp", style="primary")],
            [InlineKeyboardButton(text="Back to Admin", callback_data="admin_panel_back", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")],
        ]
    )
    await safe_edit(call, "📌 <b>Support Contact Links</b>\nSet the URLs for Telegram and WhatsApp support:", reply_markup=kb)


@dp.callback_query(F.data == "admin_set_telegram")
async def admin_set_telegram(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    await safe_edit(call, "✈️ Enter the Telegram contact URL (e.g., https://t.me/YourSupport):", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.wait_for_support_telegram)


@dp.message(AdminStates.wait_for_support_telegram)
async def save_telegram_link(m: Message, state: FSMContext) -> None:
    set_setting("support_telegram", (m.text or "").strip())
    await m.answer("✅ Telegram support link updated!", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "admin_set_whatsapp")
async def admin_set_whatsapp(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    await safe_edit(call, "📱 Enter the WhatsApp contact URL (e.g., https://wa.me/1234567890):", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.wait_for_support_whatsapp)


@dp.message(AdminStates.wait_for_support_whatsapp)
async def save_whatsapp_link(m: Message, state: FSMContext) -> None:
    set_setting("support_whatsapp", (m.text or "").strip())
    await m.answer("✅ WhatsApp support link updated!", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "admin_set_category_emojis")
async def admin_set_category_emojis(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    rows = [
        [InlineKeyboardButton(text=f"{cat} (ID: {get_category_emoji(cat) or 'Not set'})", callback_data=f"set_cat_emoji_{idx}", style="primary")]
        for idx, cat in enumerate(FIXED_CATEGORIES)
    ]
    rows.append([InlineKeyboardButton(text="Back to Admin", callback_data="admin_panel_back", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")])
    await safe_edit(call, "🎨 <b>Set Category Emojis</b>\nChoose a category to set its custom emoji ID:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("set_cat_emoji_"))
async def admin_set_category_emoji_prompt(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    category = _resolve_category(call.data.split("set_cat_emoji_", 1)[1])
    if not category:
        return
    await state.update_data(cat_emoji_category=category)
    await safe_edit(call, f"🎨 Enter the emoji ID for <b>{esc(category)}</b>:\n(Type <code>reset</code> to restore default)", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.wait_for_category_emoji)


@dp.message(AdminStates.wait_for_category_emoji)
async def save_category_emoji(m: Message, state: FSMContext) -> None:
    category = (await state.get_data())["cat_emoji_category"]
    slot = CATEGORY_EMOJI_SLOTS[category]
    emoji_id = (m.text or "").strip()
    if emoji_id.lower() in ("", "reset", "default"):
        set_setting(f"emoji_{slot}", DEFAULT_EMOJIS[slot])
        await m.answer(f"✅ Reset emoji for {esc(category)} to default.", reply_markup=admin_kb(), parse_mode="HTML")
    elif not emoji_id.isdigit():
        await m.answer("❌ Invalid ID! Must be numeric.", reply_markup=admin_kb(), parse_mode="HTML")
    else:
        set_setting(f"emoji_{slot}", emoji_id)
        await m.answer(f"✅ Emoji set for {esc(category)} successfully!", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "admin_set_panel_emojis")
async def admin_set_panel_emojis(call: CallbackQuery) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    panels = db_query("SELECT DISTINCT panel_name FROM products WHERE panel_name != '' ORDER BY panel_name", fetchall=True, commit=False)
    if not panels:
        await safe_edit(call, "No panel names found in products.", reply_markup=admin_back_kb())
        return
    rows = []
    for p in panels[:90]:
        panel = p["panel_name"]
        sample = db_query("SELECT id FROM products WHERE panel_name=? LIMIT 1", (panel,), fetchone=True, commit=False)
        if sample:
            current = get_setting(f"panel_emoji_{panel}", "Not set")
            rows.append([InlineKeyboardButton(text=f"{panel} (ID: {current})", callback_data=f"set_panel_emoji_{sample['id']}", style="primary")])
    rows.append([InlineKeyboardButton(text="Back to Admin", callback_data="admin_panel_back", icon_custom_emoji_id=get_emoji_icon("back"), style="danger")])
    await safe_edit(call, "🖼 <b>Set Panel Emojis</b>\nChoose a panel name to set its custom emoji ID:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("set_panel_emoji_"))
async def admin_set_panel_emoji_prompt(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    sample_id = int(call.data.split("set_panel_emoji_", 1)[1])
    sample = db_query("SELECT panel_name FROM products WHERE id=?", (sample_id,), fetchone=True, commit=False)
    if not sample:
        return
    panel_name = sample["panel_name"]
    await state.update_data(panel_emoji_name=panel_name)
    await safe_edit(call, f"🎨 Enter the emoji ID for panel <b>{esc(panel_name)}</b>:\n(Type <code>reset</code> to restore default)", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.wait_for_panel_emoji_id)


@dp.message(AdminStates.wait_for_panel_emoji_id)
async def save_panel_emoji(m: Message, state: FSMContext) -> None:
    panel_name = (await state.get_data())["panel_emoji_name"]
    emoji_id = (m.text or "").strip()
    if emoji_id.lower() in ("", "reset", "default"):
        db_query("DELETE FROM settings WHERE key=?", (f"panel_emoji_{panel_name}",))
        await m.answer(f"✅ Reset emoji for panel '{esc(panel_name)}'.", reply_markup=admin_kb(), parse_mode="HTML")
    elif not emoji_id.isdigit():
        await m.answer("❌ Invalid ID! Must be numeric.", reply_markup=admin_kb(), parse_mode="HTML")
    else:
        set_setting(f"panel_emoji_{panel_name}", emoji_id)
        await m.answer(f"✅ Emoji set for panel '{esc(panel_name)}'!", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


# ==============================================================================
# 19. ADMIN PAYMENT GATEWAY SETUP & API COMMANDS
# ==============================================================================
@dp.callback_query(F.data == "admin_setup_razorpay")
async def setup_razorpay_start(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    key_id, key_secret = get_razorpay_creds()
    shown_id = f"{key_id[:10]}... (hidden)" if key_id else "Not set"
    shown_sec = "Configured (hidden)" if key_secret else "Not set"
    await safe_edit(
        call,
        f"⚙️ <b>RAZORPAY SETUP (Step 1/2)</b>\n\n"
        f"🔑 Current Key ID: {shown_id}\n"
        f"🔒 Current Key Secret: {shown_sec}\n\n"
        f"Send your <b>Razorpay Key ID</b> (starts with <code>rzp_live_</code> or <code>rzp_test_</code>):\n"
        f"<i>(Type /cancel to abort)</i>",
        reply_markup=admin_back_kb(),
    )
    await state.set_state(AdminStates.wait_for_razorpay_key_id)


@dp.message(AdminStates.wait_for_razorpay_key_id)
async def setup_razorpay_key_id(m: Message, state: FSMContext) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    key_id = (m.text or "").strip()
    if len(key_id) < 10 or " " in key_id:
        await m.answer("❌ Invalid Key ID. Send the <code>rzp_...</code> Key ID again or /cancel.", parse_mode="HTML")
        return
    set_setting("razorpay_key_id", key_id)
    try:
        await m.delete()
    except Exception:
        pass
    await m.answer(
        "⚙️ <b>RAZORPAY SETUP (Step 2/2)</b>\n\n"
        "✅ Key ID saved.\nNow send your <b>Razorpay Key Secret</b>:\n<i>(Type /cancel to abort)</i>",
        parse_mode="HTML",
    )
    await state.set_state(AdminStates.wait_for_razorpay_key_secret)


@dp.message(AdminStates.wait_for_razorpay_key_secret)
async def setup_razorpay_key_secret(m: Message, state: FSMContext) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    key_secret = (m.text or "").strip()
    if len(key_secret) < 10 or " " in key_secret:
        await m.answer("❌ Invalid Key Secret. Send it again or /cancel.", parse_mode="HTML")
        return
    set_setting("razorpay_key_secret", key_secret)
    try:
        await m.delete()
    except Exception:
        pass
    await m.answer(
        "✅ <b>Razorpay configured!</b>\n\n🔑 Key ID &amp; Secret: Saved\nPayments are now live.",
        reply_markup=admin_kb(),
        parse_mode="HTML",
    )
    await state.clear()

@dp.callback_query(F.data == "admin_setup_paytm")
async def setup_paytm_start(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    upi_id, merchant_name = get_paytm_creds()
    shown_upi = esc(upi_id) if upi_id else "Not set"
    await safe_edit(
        call,
        f"📱 <b>PAYTM QR SETUP (Step 1/2)</b>\n\n"
        f"🏦 Current Paytm UPI ID: <code>{shown_upi}</code>\n"
        f"🏷 Merchant Name: {esc(merchant_name)}\n\n"
        f"Send your <b>Paytm UPI ID</b> (e.g. <code>yourname@paytm</code> or <code>paytmqr...@paytm</code>):\n"
        f"<i>(Type /cancel to abort)</i>",
        reply_markup=admin_back_kb(),
    )
    await state.set_state(AdminStates.wait_for_paytm_upi_id)


@dp.message(AdminStates.wait_for_paytm_upi_id)
async def setup_paytm_upi_id(m: Message, state: FSMContext) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    upi_id = (m.text or "").strip()
    if "@" not in upi_id or " " in upi_id or len(upi_id) < 5:
        await m.answer("❌ Invalid UPI ID. Send a valid Paytm UPI ID (e.g. <code>name@paytm</code>) or /cancel.", parse_mode="HTML")
        return
    set_setting("paytm_upi_id", upi_id)
    await m.answer(
        "📱 <b>PAYTM QR SETUP (Step 2/2)</b>\n\n"
        "✅ Paytm UPI ID saved.\nNow send your <b>Merchant / Store Display Name</b> (shown on the QR payment):",
        parse_mode="HTML",
    )
    await state.set_state(AdminStates.wait_for_paytm_merchant_name)


@dp.message(AdminStates.wait_for_paytm_merchant_name)
async def setup_paytm_merchant_name(m: Message, state: FSMContext) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    name = (m.text or "").strip() or "DEMO MODZ STORE"
    set_setting("paytm_merchant_name", name)
    await m.answer(
        f"✅ <b>Paytm QR configured!</b>\n\n"
        f"🏦 UPI ID: <code>{esc(get_setting('paytm_upi_id'))}</code>\n"
        f"🏷 Name: {esc(name)}",
        reply_markup=admin_kb(),
        parse_mode="HTML",
    )
    await state.clear()




@dp.callback_query(F.data == "admin_setup_vc")
async def setup_vc_start(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    api_key, upi_id, merchant_name = get_vc_creds()
    shown_key = f"{api_key[:8]}... (hidden)" if api_key else "Not set"
    shown_upi = esc(upi_id) if upi_id else "Not set"
    await safe_edit(
        call,
        f"⚡ <b>VC GATEWAY SETUP (Step 1/3)</b>\n\n"
        f"🔑 Current API Key: {shown_key}\n"
        f"🏦 Current UPI ID: <code>{shown_upi}</code>\n"
        f"🏷 Merchant Name: {esc(merchant_name)}\n\n"
        f"Send your <b>VC Gateway API Key</b> from vcgatewaypro.com:\n"
        f"<i>(Type /cancel to abort)</i>",
        reply_markup=admin_back_kb(),
    )
    await state.set_state(AdminStates.wait_for_vc_api_key)


@dp.message(AdminStates.wait_for_vc_api_key)
async def setup_vc_api_key(m: Message, state: FSMContext) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    api_key = (m.text or "").strip()
    if len(api_key) < 8 or " " in api_key:
        await m.answer("❌ Invalid VC API Key. Send it again or /cancel.", parse_mode="HTML")
        return
    set_setting("vc_api_key", api_key)
    try:
        await m.delete()
    except Exception:
        pass
    await m.answer(
        "⚡ <b>VC GATEWAY SETUP (Step 2/3)</b>\n\n"
        "✅ API Key saved.\nNow send your <b>Paytm Business UPI ID</b> (used on the VC Gateway QR):",
        parse_mode="HTML",
    )
    await state.set_state(AdminStates.wait_for_vc_upi_id)


@dp.message(AdminStates.wait_for_vc_upi_id)
async def setup_vc_upi_id(m: Message, state: FSMContext) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    upi_id = (m.text or "").strip()
    if "@" not in upi_id or " " in upi_id or len(upi_id) < 5:
        await m.answer("❌ Invalid UPI ID. Send a valid UPI ID (e.g. <code>name@ptyes</code>) or /cancel.", parse_mode="HTML")
        return
    set_setting("vc_upi_id", upi_id)
    await m.answer(
        "⚡ <b>VC GATEWAY SETUP (Step 3/3)</b>\n\n"
        "✅ UPI ID saved.\nNow send your <b>Merchant / Store Display Name</b>:",
        parse_mode="HTML",
    )
    await state.set_state(AdminStates.wait_for_vc_merchant_name)


@dp.message(AdminStates.wait_for_vc_merchant_name)
async def setup_vc_merchant_name(m: Message, state: FSMContext) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    name = (m.text or "").strip() or "SAHID STORE"
    set_setting("vc_merchant_name", name)
    await m.answer(
        f"✅ <b>VC Gateway configured!</b>\n\n"
        f"🏦 UPI ID: <code>{esc(get_setting('vc_upi_id'))}</code>\n"
        f"🏷 Name: {esc(name)}",
        reply_markup=admin_kb(),
        parse_mode="HTML",
    )
    await state.clear()

@dp.callback_query(F.data == "admin_setup_binance")
async def setup_binance_start(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != CFG.admin_id:
        return
    await safe_edit(call, "🪙 <b>CRYPTO NODE INIT: Step 1/3</b>\nInput Master <b>Binance API Key</b>:\n<i>(Type /cancel to halt)</i>", reply_markup=admin_back_kb())
    await state.set_state(AdminStates.wait_for_binance_api)


@dp.message(AdminStates.wait_for_binance_api)
async def setup_binance_api(m: Message, state: FSMContext) -> None:
    set_setting("binance_api", (m.text or "").strip())
    await m.answer("🪙 <b>CRYPTO NODE INIT: Step 2/3</b>\nNow inject the <b>Binance Secret Key</b>:", parse_mode="HTML")
    await state.set_state(AdminStates.wait_for_binance_secret)


@dp.message(AdminStates.wait_for_binance_secret)
async def setup_binance_secret(m: Message, state: FSMContext) -> None:
    set_setting("binance_secret", (m.text or "").strip())
    await m.answer("🪙 <b>CRYPTO NODE INIT: Step 3/3</b>\nSet the public <b>USDT Deposit Address (TRC20/BEP20)</b>:", parse_mode="HTML")
    await state.set_state(AdminStates.wait_for_binance_address)


@dp.message(AdminStates.wait_for_binance_address)
async def setup_binance_address(m: Message, state: FSMContext) -> None:
    set_setting("binance_address", (m.text or "").strip())
    await m.answer("✅ <b>Blockchain node synchronized.</b> Crypto gateway is armed.", reply_markup=admin_kb(), parse_mode="HTML")
    await state.clear()


@dp.message(Command("testemoji"))
async def cmd_testemoji(m: Message) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    lines = []
    for slot, (fb, default_id) in START_MENU_EMOJIS.items():
        stored = get_setting(f"emoji_{slot}", "")
        emoji_id = stored if stored.isdigit() else default_id
        lines.append(f"{get_emoji_fb(slot, fb, default_id)} {slot} — <code>{emoji_id}</code>")
    try:
        res = await m.answer("🧪 <b>Premium emoji test</b>\n" + "\n".join(lines), parse_mode="HTML")
    except Exception as e:
        await m.answer(f"❌ Telegram rejected the message:\n<code>{esc(e)}</code>", parse_mode="HTML")
        return
    accepted = sum(1 for e in (res.entities or []) if e.type == "custom_emoji")
    total = len(START_MENU_EMOJIS)
    if accepted >= total:
        await m.answer(f"✅ Telegram accepted all {accepted}/{total} premium emojis.", parse_mode="HTML")
    elif accepted == 0:
        await m.answer("⚠️ Telegram accepted 0 premium emojis (requires bot owner Telegram Premium or Fragment username).", parse_mode="HTML")
    else:
        await m.answer(f"⚠️ Telegram accepted {accepted}/{total}. Check the remaining IDs above.", parse_mode="HTML")


@dp.message(Command("emojiid"))
async def cmd_emojiid(m: Message) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    src = m.reply_to_message or m
    ents = list(src.entities or []) + list(src.caption_entities or [])
    src_text = src.text or src.caption or ""
    u16 = src_text.encode("utf-16-le")
    lines = []
    for e in ents:
        if e.type == "custom_emoji" and e.custom_emoji_id:
            ch = u16[e.offset * 2 : (e.offset + e.length) * 2].decode("utf-16-le", errors="ignore")
            lines.append(f"{len(lines) + 1}. {ch} → <code>{e.custom_emoji_id}</code>")
    if not lines:
        await m.answer("Send <code>/emojiid</code> with premium emojis, or reply to a message containing them.", parse_mode="HTML")
        return
    await m.answer("🎨 <b>Premium emoji IDs</b>\n" + "\n".join(lines), parse_mode="HTML")




@dp.message(Command("genkeys"))
async def cmd_genkeys(m: Message) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    parts = (m.text or "").split(maxsplit=3)
    if len(parts) < 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await m.answer("Usage: <code>/genkeys PRODUCT_ID COUNT [PREFIX]</code>\nExample: <code>/genkeys 1 10 DEMO</code>", parse_mode="HTML")
        return
    p_id = int(parts[1])
    count = min(max(1, int(parts[2])), 200)
    prefix = parts[3].strip() if len(parts) > 3 else "KEY"
    if not db_query("SELECT id FROM products WHERE id=?", (p_id,), fetchone=True, commit=False):
        await m.answer("❌ Product not found.")
        return
    generated: List[str] = []
    with db_transaction() as conn:
        for _ in range(count):
            k = generate_unique_key_in_tx(conn, prefix)
            conn.execute("INSERT INTO product_keys (product_id, key_text, is_used) VALUES (?, ?, 0)", (p_id, k))
            generated.append(k)
        conn.execute(
            "UPDATE products SET stock=(SELECT COUNT(*) FROM product_keys WHERE product_id=? AND is_used=0) WHERE id=?",
            (p_id, p_id),
        )
    preview = "\n".join(f"<code>{esc(k)}</code>" for k in generated[:15])
    extra = f"\n<i>...and {count - 15} more added to vault.</i>" if count > 15 else ""
    await m.answer(f"✅ <b>Generated {count} keys for Product #{p_id}:</b>\n\n{preview}{extra}", parse_mode="HTML")


@dp.message(Command("linkapi"))
async def cmd_linkapi(m: Message) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    parts = (m.text or "").split(maxsplit=3)
    if len(parts) < 3:
        await m.answer("Usage:\n<code>/linkapi BOT_PRODUCT_ID API_PID [DURATION]</code>\nUnlink: <code>/linkapi 5 off</code>", parse_mode="HTML")
        return
    try:
        p_id = int(parts[1])
    except ValueError:
        await m.answer("❌ BOT_PRODUCT_ID must be a number.")
        return
    if not db_query("SELECT id FROM products WHERE id=?", (p_id,), fetchone=True, commit=False):
        await m.answer("❌ Product not found in bot.")
        return
    if parts[2].lower() == "off":
        db_query("UPDATE products SET api_product_id='', api_duration='' WHERE id=?", (p_id,))
        await m.answer(f"✅ Product #{p_id} unlinked from API.")
        return
    api_pid = parts[2].strip()
    duration = parts[3].strip() if len(parts) > 3 else ""
    db_query("UPDATE products SET api_product_id=?, api_duration=?, stock=999 WHERE id=?", (api_pid, duration, p_id))
    await m.answer(
        f"✅ Product #{p_id} linked to API PID <code>{esc(api_pid)}</code>"
        f"{' | duration <code>' + esc(duration) + '</code>' if duration else ''}",
        parse_mode="HTML",
    )


@dp.message(Command("apibalance"))
async def cmd_apibalance(m: Message) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    ok, data = await aryan_request("balance")
    if not ok:
        await m.answer(f"❌ {esc(data)}", parse_mode="HTML")
        return
    await m.answer(f"💰 <b>Supplier wallet</b>\n<code>{esc(json.dumps(data, indent=2)[:3500])}</code>", parse_mode="HTML")


@dp.message(Command("apiproducts"))
async def cmd_apiproducts(m: Message) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    ok, data = await aryan_request("products")
    if not ok:
        await m.answer(f"❌ {esc(data)}", parse_mode="HTML")
        return
    raw = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
    await m.answer_document(BufferedInputFile(raw, filename="api_products.json"), caption="Supplier products (PIDs & stock)")


# ==============================================================================
# 20. GLOBAL PREMIUM EMOJI ENGINE
# ==============================================================================
AUTO_EMOJI_MAP: Dict[str, str] = {}
_AUTO_EMOJI_RE: Optional[re.Pattern] = None
_AUTO_EMOJI_ONLY_RE: Optional[re.Pattern] = None


def _norm_emoji(ch: str) -> str:
    return ch.replace("\ufe0f", "").strip()


def rebuild_auto_emoji() -> None:
    global AUTO_EMOJI_MAP, _AUTO_EMOJI_RE, _AUTO_EMOJI_ONLY_RE
    m: Dict[str, str] = {}
    for _, (fb, default_id) in START_MENU_EMOJIS.items():
        m.setdefault(_norm_emoji(fb), default_id)
    try:
        m.update(json.loads(get_setting("auto_emoji_map", "{}") or "{}"))
    except ValueError:
        logger.warning("auto_emoji_map setting is corrupted; using defaults only.")
    AUTO_EMOJI_MAP = {k: str(v) for k, v in m.items() if k and str(v).isdigit()}
    if not AUTO_EMOJI_MAP:
        _AUTO_EMOJI_RE = _AUTO_EMOJI_ONLY_RE = None
        return
    alt = "|".join(re.escape(k) + "\ufe0f?" for k in sorted(AUTO_EMOJI_MAP, key=len, reverse=True))
    _AUTO_EMOJI_ONLY_RE = re.compile("(" + alt + ")")
    _AUTO_EMOJI_RE = re.compile(r"(<tg-emoji\b[^>]*>.*?</tg-emoji>)|(<[^>]+>)|(" + alt + ")", re.DOTALL)


def load_custom_auto_emoji() -> Dict[str, str]:
    try:
        return json.loads(get_setting("auto_emoji_map", "{}") or "{}")
    except ValueError:
        return {}


def save_auto_emoji_map(custom: Dict[str, str]) -> None:
    set_setting("auto_emoji_map", json.dumps(custom, ensure_ascii=False))
    rebuild_auto_emoji()


def premium_ify(text: str) -> str:
    if not text or _AUTO_EMOJI_RE is None:
        return text
    count = 0

    def _repl(mo: re.Match) -> str:
        nonlocal count
        if mo.group(1) or mo.group(2):
            return mo.group(0)
        emoji_id = AUTO_EMOJI_MAP.get(_norm_emoji(mo.group(3)))
        if not emoji_id or count >= 90:
            return mo.group(0)
        count += 1
        return f'<tg-emoji emoji-id="{emoji_id}">{mo.group(3)}</tg-emoji>'

    return _AUTO_EMOJI_RE.sub(_repl, text)


def premium_buttons(markup: Any) -> Any:
    if _AUTO_EMOJI_ONLY_RE is None or not isinstance(markup, InlineKeyboardMarkup):
        return markup
    changed = False
    rows = []
    for row in markup.inline_keyboard:
        new_row = []
        for b in row:
            if not getattr(b, "icon_custom_emoji_id", None) and b.text:
                mo = _AUTO_EMOJI_ONLY_RE.match(b.text.lstrip())
                if mo:
                    rest = b.text.lstrip()[mo.end():].strip()
                    emoji_id = AUTO_EMOJI_MAP.get(_norm_emoji(mo.group(1)))
                    if emoji_id and rest:
                        b = b.model_copy(update={"text": rest, "icon_custom_emoji_id": emoji_id})
                        changed = True
            new_row.append(b)
        rows.append(new_row)
    return InlineKeyboardMarkup(inline_keyboard=rows) if changed else markup


class PremiumEmojiMiddleware(BaseRequestMiddleware):
    TEXT_METHODS = (SendMessage, EditMessageText)
    CAPTION_METHODS = (EditMessageCaption, SendPhoto, SendDocument, SendVideo, SendAnimation)

    async def __call__(self, make_request, bot_instance, method):
        field = "text" if isinstance(method, self.TEXT_METHODS) else ("caption" if isinstance(method, self.CAPTION_METHODS) else None)
        if field is None:
            return await make_request(bot_instance, method)

        orig_text = getattr(method, field, None)
        orig_markup = getattr(method, "reply_markup", None)
        pm = getattr(method, "parse_mode", None)
        html_mode = pm is not None and not (isinstance(pm, str) and pm.upper() != "HTML")
        new_text = premium_ify(orig_text) if (isinstance(orig_text, str) and html_mode) else orig_text
        new_markup = premium_buttons(orig_markup) if orig_markup is not None else orig_markup

        if new_text == orig_text and new_markup is orig_markup:
            return await make_request(bot_instance, method)

        try:
            setattr(method, field, new_text)
            if new_markup is not orig_markup:
                method.reply_markup = new_markup
            return await make_request(bot_instance, method)
        except TelegramBadRequest as e:
            msg = str(e).lower()
            if "not modified" in msg or not any(w in msg for w in ("entit", "emoji", "parse", "button", "icon")):
                raise
            logger.warning("Premium emoji conversion rejected (%s); sending original.", e)
            setattr(method, field, orig_text)
            method.reply_markup = orig_markup
            return await make_request(bot_instance, method)


def _entity_emojis(m: Message) -> List[Tuple[str, str]]:
    src = m.reply_to_message or m
    text = src.text or src.caption or ""
    ents = list(src.entities or []) + list(src.caption_entities or [])
    u16 = text.encode("utf-16-le")
    out = []
    for e in ents:
        if e.type == "custom_emoji" and e.custom_emoji_id:
            ch = u16[e.offset * 2 : (e.offset + e.length) * 2].decode("utf-16-le", errors="ignore")
            out.append((_norm_emoji(ch), e.custom_emoji_id))
    return out


@dp.message(Command("learnemoji"))
async def cmd_learnemoji(m: Message) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    found = _entity_emojis(m)
    if not found:
        await m.answer(
            "Send <code>/learnemoji</code> with premium emojis, or reply to a message containing them.",
            parse_mode="HTML",
        )
        return
    custom = load_custom_auto_emoji()
    for ch, cid in found:
        custom[ch] = cid
    save_auto_emoji_map(custom)
    await m.answer(
        f"✅ <b>Learned {len(found)} premium emoji(s)</b>\n{' '.join(c for c, _ in found)}",
        parse_mode="HTML",
    )


@dp.message(Command("setemoji"))
async def cmd_setemoji(m: Message) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    parts = (m.text or "").split()
    if len(parts) != 3 or not parts[2].isdigit():
        await m.answer("Usage: <code>/setemoji ✅ 5368324170671202286</code>", parse_mode="HTML")
        return
    custom = load_custom_auto_emoji()
    custom[_norm_emoji(parts[1])] = parts[2]
    save_auto_emoji_map(custom)
    await m.answer(f"✅ {parts[1]} will now show as premium emoji <code>{parts[2]}</code>.", parse_mode="HTML")


@dp.message(Command("delemoji"))
async def cmd_delemoji(m: Message) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    parts = (m.text or "").split()
    if len(parts) != 2:
        await m.answer("Usage: <code>/delemoji ✅</code>", parse_mode="HTML")
        return
    custom = load_custom_auto_emoji()
    custom.pop(_norm_emoji(parts[1]), None)
    save_auto_emoji_map(custom)
    await m.answer("✅ Removed.")


@dp.message(Command("listemoji"))
async def cmd_listemoji(m: Message) -> None:
    if m.from_user.id != CFG.admin_id:
        return
    lines = [f"{k} → <code>{v}</code>" for k, v in AUTO_EMOJI_MAP.items()]
    await m.answer(
        f"🎨 <b>Auto premium emojis ({len(lines)})</b>\n" + ("\n".join(lines) if lines else "none"),
        parse_mode="HTML",
    )


# ==============================================================================
# 21. BOOTSTRAP & LIFECYCLE
# ==============================================================================
async def main() -> None:
    logger.info("Initializing DB structure...")
    init_db()
    run_one_time_migrations()
    rebuild_auto_emoji()

    bot.session.middleware(PremiumEmojiMiddleware())
    logger.info("Global premium emoji engine active (%d emojis).", len(AUTO_EMOJI_MAP))

    verifier_task = asyncio.create_task(auto_verify_task())
    logger.info("Razorpay Auto-Verifier Daemon Running in Background.")
    logger.info("🚀 CORE SYSTEM IS FULLY OPERATIONAL...")

    try:
        await dp.start_polling(bot)
    except Exception as err:
        logger.error("Critical System Failure in Polling: %s", err)
    finally:
        verifier_task.cancel()
        try:
            await verifier_task
        except asyncio.CancelledError:
            pass
        if _http_session and not _http_session.closed:
            await _http_session.close()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("System shutting down gracefully. Goodbye.")