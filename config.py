"""
Configuration for the Strike Force WW3 match bot.

Everything environment-specific lives here or in .env. Names (roles,
categories) are matched case-insensitively against the live server, so you can
rename things in Discord without editing code -- as long as the name still
matches.

SCOPE NOTE, deliberately load-bearing:
This bot talks to Discord and nothing else. It has no HTTP client pointed at
Conflict of Nations, no game credentials, and no knowledge of game state beyond
what a human types into a form. Any future feature that would read from Bytro's
servers does not belong in this codebase.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

# --- secrets -----------------------------------------------------------------

TOKEN = os.getenv("DISCORD_TOKEN", "")
GUILD_ID = int(os.getenv("GUILD_ID", "0"))

# --- storage -----------------------------------------------------------------

DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "strikeforce.db"
MAPS_PATH = DATA_DIR / "maps.json"

# --- channels & categories ---------------------------------------------------

MATCH_HUB_CHANNEL = "match-hub"
PREGAME_CATEGORY = "PREGAME"

# Live games land in "<speed> GAMES" -- 1X GAMES / 4X GAMES / 8X GAMES.
LIVE_CATEGORY_TEMPLATE = "{speed} GAMES"
LIVE_CATEGORY_FALLBACK = "GAMES"  # game types with no speed set

# Archives roll over as they fill: "Victory Wall I", "Victory Wall II", ...
VICTORY_CATEGORY_PREFIX = "Victory Wall"
LOSS_CATEGORY_PREFIX = "Loss Log"

# Discord's hard cap is 50 channels per category. Leave headroom so a match
# never fails to archive because the wall filled up mid-move.
CATEGORY_CHANNEL_CAP = 48

# --- ranks -------------------------------------------------------------------
# Ordered low -> high. Index is the rank's power level.

RANKS = [
    "Unverified",
    "Recruit",
    "Soldier",
    "Corporal",
    "Corporal First Class",
    "Brigade",
    "Sergeant",
    "Sergeant First Class",
    "Master Sergeant",
    "Second Lieutenant",
    "Lieutenant",
    "Captain",
    "Commander",
    "Colonel",
    "General",
    "General Captain",
    "Chief of Staff",
]

RANK_LEVEL = {name.lower(): i for i, name in enumerate(RANKS)}

# Minimum rank required to create a match / lead a map.
MIN_RANK_TO_LEAD = "Corporal"

# Minimum rank to see match channels at all (i.e. "verified").
MIN_RANK_VERIFIED = "Recruit"

# Roles that can do anything a match leader can, in any match.
ADMIN_ROLES = [
    "Admin",
    "Commander",
    "Colonel",
    "General",
    "General Captain",
    "Chief of Staff",
]

# Roles allowed to edit map data (game types, regions, countries).
MAP_EDITOR_ROLES = ADMIN_ROLES + ["Map Master", "Systems Officer"]

# --- match rules -------------------------------------------------------------

SQUAD_ROLES = ["Leader", "Scout", "Spy", "Soldier"]

# Hard caps per match. None = unlimited.
SQUAD_ROLE_LIMITS = {
    "Leader": 1,
    "Scout": 1,
    "Spy": 1,
    "Soldier": None,
}

MILITARY_ROLES = [
    "Ground Support",
    "Strike Group",
    "Task Force",
    "Aerial Command",
    "Combat Wing",
]

# The Spy plays against another region, so is not restricted to the match's
# region when picking a country.
REGION_EXEMPT_SQUAD_ROLES = {"Spy"}

# The Spy may also register without a military role.
MILITARY_ROLE_OPTIONAL_FOR = {"Spy"}

DEFAULT_MAX_PLAYERS = 5
DEFAULT_MATCH_DURATION_MINUTES = 60

# --- doctrines ---------------------------------------------------------------

DOCTRINE_COLOURS = {
    "Eastern": "\U0001F7E5",   # red
    "European": "\U0001F7E6",  # blue
    "Western": "\U0001F7E8",   # yellow
    "": "\U00002B1C",          # white - doctrine not yet recorded
}

DOCTRINES = ["Eastern", "European", "Western"]

# --- field report scoring ----------------------------------------------------
# Every category is scored in 0.5 steps from 0 to its max. Totals are /15.
# Leaders are marked on Leadership; everyone else on Followed Orders.

FIELD_REPORT_COMMON = [
    ("strategy", "Strategy", 3),
    ("strength", "Strength", 3),
    ("activeness", "Activeness", 3),
    ("communication", "Communication", 3),
]

FIELD_REPORT_LEADER_ONLY = ("leadership", "Leadership", 2)
FIELD_REPORT_NON_LEADER = ("followed_orders", "Followed Orders", 2)
FIELD_REPORT_FINAL = ("difference_maker", "Difference Maker", 1)

FIELD_REPORT_TOTAL = 15
FIELD_REPORT_STANDARD = 10  # "Remember 10/15 is a standard game"

# --- reminders ---------------------------------------------------------------

REMINDER_OFFSETS_MINUTES = [60, 15]

# --- misc --------------------------------------------------------------------

EMBED_COLOUR_PRIMARY = 0x5865F2   # blurple
EMBED_COLOUR_SUCCESS = 0x57F287   # green
EMBED_COLOUR_WARNING = 0xFEE75C   # yellow
EMBED_COLOUR_DANGER = 0xED4245    # red
EMBED_COLOUR_LOCKED = 0xE67E22    # orange


def rank_level(name: str) -> int:
    """Power level for a role name, or -1 if it isn't a rank."""
    return RANK_LEVEL.get(name.strip().lower(), -1)
