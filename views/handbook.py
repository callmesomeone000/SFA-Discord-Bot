"""Static handbook shown by the Help button and /handbook."""

from __future__ import annotations

import discord

import config
from views import common


def handbook_embed() -> discord.Embed:
    e = common.embed("📖 Match Bot Handbook", colour=config.EMBED_COLOUR_PRIMARY)

    e.add_field(
        name="🗺 Create Match",
        value=(
            f"**{config.MIN_RANK_TO_LEAD}**+ only. In #match-hub, click "
            "**Create Match** and follow the wizard: Game Type → (Mode, if the "
            "type has more than one) → Region → Timezone → Time → Confirm. "
            "This makes your channel and pins the Command Center there."
        ),
        inline=False,
    )
    e.add_field(
        name="📋 Register",
        value=(
            "In an open match channel, click **Register**. Pick your squad "
            "role (Scout/Spy/Soldier — the leader is auto-assigned Leader), "
            "then your military role, then your countries. Spy can pick from "
            "anywhere on the map; everyone else is limited to that match's "
            "region."
        ),
        inline=False,
    )
    e.add_field(
        name="🚪 Withdraw",
        value="Open your registration confirmation again and click **Withdraw** "
        "to free your slot and countries.",
        inline=False,
    )
    e.add_field(
        name="🔒 Lock Roster (leader/admin)",
        value=(
            "Toggle each registered player to ✅ keep or ❌ cut, then **Lock "
            "Roster**. The channel then only shows to kept players and admins."
        ),
        inline=False,
    )
    e.add_field(
        name="🚀 Start Game (leader/admin)",
        value=(
            "Once you've found a lobby in-game, click **Start Game** and enter "
            "the game's numeric ID. The channel renames and moves to the "
            "matching speed category."
        ),
        inline=False,
    )
    e.add_field(
        name="🏁 End Game (leader/admin)",
        value=(
            "Choose **Won** or **Lost**, then the bot walks the leader through "
            "a field report for every kept player, then one overall comments "
            "box. The channel then archives to the Victory Wall or Loss Log."
        ),
        inline=False,
    )
    e.add_field(
        name="📅 Edit Schedule / ❌ Cancel (leader/admin)",
        value=(
            "**Edit Schedule** changes the start time, updates the scheduled "
            "event, and pings everyone registered. **Cancel Match** deletes "
            "the channel — there's no undo, so it asks you to confirm."
        ),
        inline=False,
    )
    e.add_field(
        name="⏰ Reminders",
        value="Automatic, 1 hour and 15 minutes before start. No action needed.",
        inline=False,
    )
    e.add_field(
        name="🗺 Map data missing?",
        value=(
            "Map editors (admins, Map Master, Systems Officer) can add or edit "
            "game types, regions and countries with `/mapeditor` — no code "
            "change needed. Country lines can be pasted in bulk as "
            "`Name, Doctrine, Cities`."
        ),
        inline=False,
    )
    e.set_footer(text="Still stuck? Ping an admin.")
    return e
