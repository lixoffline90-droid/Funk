"""Map the bot's rarity text to a glow tier + build card dicts."""
import re

_TIER_BY_NAME = {
    "common": "common", "medium": "common",
    "rare": "rare", "special": "rare", "tribe": "rare", "skyrise": "rare",
    "galaxies": "epic", "galactic": "epic", "exotic": "epic", "exclusive": "epic",
    "corrupted": "epic", "crochet edition": "epic",
    "legendary": "legendary", "marvelous": "legendary",
    "mythical": "mythic",
    "summer": "event", "christmas": "event", "x-mas": "event", "holi edition": "event",
    "diwali edition": "event", "valentine": "event", "winters": "event", "manga rush": "event",
    # legacy names stored on old characters
    "special edition": "epic", "premium edition": "mythic", "supreme": "legendary",
}
TIERS = ("common", "rare", "epic", "legendary", "mythic", "event")


def tier_of(rarity) -> str:
    text = str(rarity or "").lower()
    name = re.sub(r"^[^a-z0-9]+", "", text).strip()
    return _TIER_BY_NAME.get(name, "common")


def card(c: dict) -> dict:
    return {
        "id": str(c.get("id", c.get("waifu_id", ""))),
        "name": str(c.get("name", "Unknown")),
        "anime": str(c.get("anime", "")),
        "rarity": str(c.get("rarity", "")),
        "tier": tier_of(c.get("rarity")),
        "img": str(c.get("img_url", "") or ""),
    }
