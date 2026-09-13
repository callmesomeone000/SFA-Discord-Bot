"""
The Command Center -- pinned in every match channel, re-summonable, and
rebuilt every time the roster changes. This module owns rendering the embed
for each lifecycle state and the buttons available in that state.
"""

from __future__ import annotations

import discord

import config
from core.db import Match, db
from core.mapdata import maps
from views import common

ROLE_ICON = {"Leader": "👑", "Scout": "🔭", "Spy": "🕵", "Soldier": "🪖"}

STATE_TITLE = {
    "signups": "📝 Sign-ups open",
    "locked": "🔒 Roster locked",
    "live": "🚀 Game live",
    "ended": "🏁 Writing field reports",
    "archived": "📦 Archived",
    "cancelled": "❌ Cancelled",
}


async def build_embed(match: Match) -> discord.Embed:
    gt = maps.game_type(match.game_type)
    regs = await db.registrations(match.id)
    kept = [r for r in regs if r.kept]

    colour = {
        "signups": config.EMBED_COLOUR_PRIMARY,
        "locked": config.EMBED_COLOUR_LOCKED,
        "live": config.EMBED_COLOUR_WARNING,
        "ended": config.EMBED_COLOUR_WARNING,
        "archived": config.EMBED_COLOUR_SUCCESS
        if match.result == "win"
        else config.EMBED_COLOUR_DANGER,
    }.get(match.state, config.EMBED_COLOUR_PRIMARY)

    e = discord.Embed(
        title=f"🎯 Command Center · {match.region}",
        colour=colour,
    )
    mode_bit = f" ({match.mode})" if gt and len(gt.modes) > 1 else ""
    e.description = (
        f"{match.game_type}{mode_bit} · 👑 <@{match.leader_id}>\n"
        f"{STATE_TITLE.get(match.state, match.state)} — {len(regs)} registered\n"
        f"Starts {common.ts(match.start)} ({common.ts(match.start, 'R')})"
    )

    roster_source = regs if match.state == "signups" else kept
    if roster_source:
        lines = []
        for r in roster_source:
            icon = ROLE_ICON.get(r.squad_role, "•")
            bits = [f"{icon} <@{r.user_id}> — **{r.squad_role}**"]
            if r.military_role:
                bits.append(r.military_role)
            countries = r.primary_country
            if r.secondary_country:
                countries += f" / {r.secondary_country}"
            bits.append(countries)
            mark = "" if (match.state == "signups" or r.kept) else " ~~cut~~"
            lines.append(" · ".join(bits) + mark)
        common.add_long_field(e, f"🪖 Squad ({len(roster_source)})", lines)
    else:
        e.add_field(
            name="🪖 Squad (0)",
            value="Nobody yet — click Register below.",
            inline=False,
        )

    if match.state == "signups" and gt:
        taken = await db.taken_countries(match.id)
        free = [c for c in gt.countries(match.region) if c.name not in taken]
        if free:
            common.add_long_field(
                e, f"🌍 Countries free ({len(free)})", [c.inline() for c in free]
            )
        else:
            e.add_field(name="🌍 Countries free (0)", value="None left.", inline=False)

        taken_military = await db.taken_military_roles(match.id)
        military_left = len(config.MILITARY_ROLES) - len(
            taken_military & set(config.MILITARY_ROLES)
        )
        squad_left = max(match.max_players - len(regs), 0)
        e.add_field(
            name="🎖 Slots left",
            value=f"Military: {military_left}\nSquad: {squad_left}",
            inline=False,
        )

    actions = _actions_text(match.state)
    if actions:
        e.add_field(name="Available Actions", value=actions, inline=False)

    if match.state == "signups":
        e.set_footer(text="🟥 Eastern · 🟦 European · 🟨 Western · (n) = cities")

    return e


def _actions_text(state: str) -> str:
    if state == "signups":
        return (
            "**Anyone** — 📋 Register · 👥 Print Registrations\n"
            "**Leader/Admin** — 🔒 Lock Roster · 🚪 Remove Player · "
            "📅 Edit Schedule · ❌ Cancel Match"
        )
    if state == "locked":
        return (
            "**Anyone (kept)** — 👥 Print Registrations\n"
            "**Leader/Admin** — 🚀 Start Game · 📅 Edit Schedule · ❌ Cancel Match"
        )
    if state == "live":
        return "**Leader/Admin** — 🏁 End Game"
    if state == "ended":
        return "**Leader/Admin** — ✍ Continue Field Reports"
    return ""


def build_view(match: Match) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    mid = match.id

    if match.state == "signups":
        view.add_item(_btn("📋 Register", f"cc:register:{mid}", discord.ButtonStyle.success))
        view.add_item(_btn("👥 Print Registrations", f"cc:print:{mid}", discord.ButtonStyle.secondary))
        view.add_item(_btn("🔒 Lock Roster", f"cc:lock:{mid}", discord.ButtonStyle.primary))
        view.add_item(_btn("🚪 Remove Player", f"cc:remove:{mid}", discord.ButtonStyle.danger))
        view.add_item(_btn("📅 Edit Schedule", f"cc:reschedule:{mid}", discord.ButtonStyle.secondary))
        view.add_item(_btn("❌ Cancel Match", f"cc:cancel:{mid}", discord.ButtonStyle.danger))
    elif match.state == "locked":
        view.add_item(_btn("👥 Print Registrations", f"cc:print:{mid}", discord.ButtonStyle.secondary))
        view.add_item(_btn("🚀 Start Game", f"cc:start:{mid}", discord.ButtonStyle.success))
        view.add_item(_btn("📅 Edit Schedule", f"cc:reschedule:{mid}", discord.ButtonStyle.secondary))
        view.add_item(_btn("❌ Cancel Match", f"cc:cancel:{mid}", discord.ButtonStyle.danger))
    elif match.state == "live":
        view.add_item(_btn("🏁 End Game", f"cc:end:{mid}", discord.ButtonStyle.danger))
    elif match.state == "ended":
        view.add_item(_btn("✍ Continue Field Reports", f"cc:fieldreport:{mid}", discord.ButtonStyle.primary))

    for item in view.children:
        item.callback = _dispatch  # type: ignore[assignment]
    return view


def _btn(label: str, custom_id: str, style: discord.ButtonStyle) -> discord.ui.Button:
    return discord.ui.Button(label=label, custom_id=custom_id, style=style)


async def _dispatch(interaction: discord.Interaction) -> None:
    """Every Command Center button routes through here by custom_id prefix."""
    from views import lifecycle, registration, roster  # local: avoid cycles

    custom_id = interaction.data["custom_id"]  # type: ignore[index]
    parts = custom_id.split(":")
    action = parts[1]
    match_id = int(parts[2])

    match = await db.get_match(match_id)
    if match is None:
        await interaction.response.send_message(
            "This match no longer exists.", ephemeral=True
        )
        return

    member = interaction.user
    assert isinstance(member, discord.Member)

    handlers = {
        "register": registration.open_registration,
        "print": registration.print_registrations,
        "lock": roster.open_roster_panel,
        "remove": roster.open_remove_player,
        "reschedule": lifecycle.open_reschedule,
        "cancel": lifecycle.open_cancel_confirm,
        "start": lifecycle.open_start_game,
        "end": lifecycle.open_end_game,
        "fieldreport": lifecycle.resume_field_reports,
    }
    handler = handlers.get(action)
    if handler is None:
        await interaction.response.send_message("Unknown action.", ephemeral=True)
        return
    await handler(interaction, match)


async def post_command_center(
    client: discord.Client, channel: discord.TextChannel, match_id: int
) -> discord.Message:
    match = await db.get_match(match_id)
    assert match is not None
    embed = await build_embed(match)
    view = build_view(match)
    message = await channel.send(embed=embed, view=view)
    try:
        await message.pin()
    except discord.HTTPException:
        pass
    client.add_view(view, message_id=message.id)
    return message


async def refresh_command_center(client: discord.Client, match_id: int) -> None:
    match = await db.get_match(match_id)
    if match is None or match.panel_message_id is None:
        return
    guild = client.get_guild(match.guild_id)
    if guild is None:
        return
    channel = guild.get_channel(match.channel_id)
    if not isinstance(channel, discord.TextChannel):
        return
    try:
        message = channel.get_partial_message(match.panel_message_id)
        embed = await build_embed(match)
        view = build_view(match)
        await message.edit(embed=embed, view=view)
        client.add_view(view, message_id=message.id)
    except discord.HTTPException:
        pass
