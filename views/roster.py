"""Roster panel (Lock Roster) and the quick Remove Player action."""

from __future__ import annotations

import discord

import config
from core import channels, permissions
from core.db import Match, db, utcnow
from views import common


async def open_roster_panel(interaction: discord.Interaction, match: Match) -> None:
    try:
        permissions.require_match_control(interaction.user, match.leader_id)  # type: ignore[arg-type]
    except permissions.MissingPermission as exc:
        await common.deny(interaction, exc)
        return
    if match.state != "signups":
        await interaction.response.send_message(
            "The roster is already locked.", ephemeral=True
        )
        return
    embed, view = await _panel(match, interaction.guild)
    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


async def _panel(match: Match, guild: discord.Guild):
    regs = await db.registrations(match.id)
    kept = sum(1 for r in regs if r.kept)
    e = common.embed(
        "🔒 Roster",
        f"Toggle players to keep or cut, then Lock Roster.\n\n"
        f"**Selected: {kept} / {len(regs)}**",
    )
    view = discord.ui.View(timeout=300)
    for r in regs[:20]:
        member = guild.get_member(r.user_id)
        name = member.display_name if member else str(r.user_id)
        view.add_item(_ToggleButton(match, guild, r.user_id, name, bool(r.kept)))
    view.add_item(_LockButton(match))
    view.add_item(_CloseButton())
    return e, view


class _ToggleButton(discord.ui.Button):
    def __init__(self, match: Match, guild: discord.Guild, user_id: int, name: str, kept: bool):
        self.match = match
        self.guild = guild
        self.user_id = user_id
        style = discord.ButtonStyle.success if kept else discord.ButtonStyle.danger
        label = f"{'✅' if kept else '❌'} {name}"[:80]
        super().__init__(label=label, style=style)

    async def callback(self, interaction: discord.Interaction) -> None:
        reg = await db.registration(self.match.id, self.user_id)
        if reg is None:
            await interaction.response.send_message("Already removed.", ephemeral=True)
            return
        await db.set_kept(self.match.id, self.user_id, not bool(reg.kept))
        embed, view = await _panel(self.match, self.guild)
        await common.edit(interaction, embed, view)


class _LockButton(discord.ui.Button):
    def __init__(self, match: Match):
        super().__init__(label="🔒 Lock Roster", style=discord.ButtonStyle.primary)
        self.match = match

    async def callback(self, interaction: discord.Interaction) -> None:
        from views.command_center import refresh_command_center

        match = self.match
        regs = await db.registrations(match.id, kept_only=True)
        kept_ids = {r.user_id for r in regs}
        guild = interaction.guild
        channel = guild.get_channel(match.channel_id)
        leader = guild.get_member(match.leader_id)
        if isinstance(channel, discord.TextChannel):
            await channels.lock_channel(
                channel, guild, leader=leader, kept_ids=kept_ids
            )
        await db.update_match(match.id, state="locked", locked_utc=utcnow())
        await common.edit(
            interaction,
            common.embed(
                "🔒 Roster locked",
                f"{len(kept_ids)} player(s) kept.",
                colour=config.EMBED_COLOUR_LOCKED,
            ),
            None,
        )
        await refresh_command_center(interaction.client, match.id)


class _CloseButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label="Close", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction) -> None:
        await common.edit(interaction, common.embed("Closed"), None)


# --- Remove Player (quick kick during sign-ups) --------------------------------


async def open_remove_player(interaction: discord.Interaction, match: Match) -> None:
    try:
        permissions.require_match_control(interaction.user, match.leader_id)  # type: ignore[arg-type]
    except permissions.MissingPermission as exc:
        await common.deny(interaction, exc)
        return
    if match.state != "signups":
        await interaction.response.send_message(
            "Registrations are locked; use the roster panel instead.", ephemeral=True
        )
        return

    regs = await db.registrations(match.id)
    if not regs:
        await interaction.response.send_message("Nobody is registered.", ephemeral=True)
        return

    e = common.embed("🚪 Remove Player", "This withdraws them entirely and frees their countries.")
    view = discord.ui.View(timeout=300)
    options = []
    guild = interaction.guild
    for r in regs[:25]:
        member = guild.get_member(r.user_id)
        name = member.display_name if member else str(r.user_id)
        options.append(discord.SelectOption(label=name, value=str(r.user_id)))
    select = discord.ui.Select(placeholder="Choose a player to remove…", options=options)

    async def callback(interaction: discord.Interaction) -> None:
        from views.command_center import refresh_command_center

        user_id = int(select.values[0])
        await db.withdraw(match.id, user_id)
        await common.edit(
            interaction, common.embed("🚪 Removed", f"<@{user_id}> was removed."), None
        )
        await refresh_command_center(interaction.client, match.id)

    select.callback = callback
    view.add_item(select)
    await interaction.response.send_message(embed=e, view=view, ephemeral=True)
