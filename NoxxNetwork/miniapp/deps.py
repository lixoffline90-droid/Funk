"""Single place that touches the bot package, so the Mini App stays easy to test."""
import os

from NoxxNetwork import (  # noqa: F401
    BOT_USERNAME, CHARA_CHANNEL_ID, LOGGER, OWNER_ID, SUPPORT_CHAT, TOKEN, UPDATE_CHAT,
    application, collection, db, sudo_users, user_collection,
)

coins_col = db["user_coins"]
banned_users_col = db["banned_users"]
banned_groups_col = db["banned_groups"]
market_col = db["marketplace_listings"]
market_txn_col = db["marketplace_transactions"]
market_stats_col = db["marketplace_stats"]
market_locks_col = db["marketplace_locks"]
pm_users_col = db["total_pm_users"]
groups_col = db["top_global_groups"]

shop_items = db["webshop_items"]
shop_purchases = db["webshop_purchases"]
mines_col = db["webgames_mines"]
daily_col = db["webapp_daily"]
badges_col = db["webapp_badges"]
settings_col = db["webapp_users"]
banners_col = db["webapp_banners"]
admin_log_col = db["webapp_admin_log"]
redeem_col = db["redeem_codes"]            # shared with the bot's /redeem
browser_tokens_col = db["webapp_browser_tokens"]

WEBROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "webapp"))
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip()
MARKET_TAX_RATE = 0.05          # same value the chat marketplace stores on listings
MARKET_MIN_PRICE = 1
MARKET_MAX_PRICE = 10_000_000


def is_admin(uid: int) -> bool:
    try:
        if OWNER_ID is not None and int(uid) == int(OWNER_ID):
            return True
    except (TypeError, ValueError):
        pass
    return str(uid) in {str(s) for s in (sudo_users or [])}

wheel_col = db["webapp_wheel"]
referrals_col = db["webapp_referrals"]
ad_tickets_col = db["webapp_ad_tickets"]
ad_stats_col = db["webapp_ad_stats"]
wishlist_col = db["webapp_wishlist"]
events_col = db["webapp_events"]
sequences_col = db["sequences"]

econ_col = db["webapp_econ"]
dau_col = db["webapp_dau"]
friends_col = db["webapp_friends"]
guilds_col = db["webapp_guilds"]
guild_members_col = db["webapp_guild_members"]
bundles_col = db["webapp_bundles"]
bundle_buys_col = db["webapp_bundle_buys"]

mail_col = db["webapp_mail"]
mail_state_col = db["webapp_mail_state"]
flags_col = db["webapp_flags"]
user_day_col = db["webapp_user_day"]
group_stats_col = db["group_spawn_stats"]
profile_views_col = db["webapp_profile_views"]
