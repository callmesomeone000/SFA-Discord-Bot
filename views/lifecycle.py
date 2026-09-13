"""Edit Schedule, Cancel Match, Start Game, End Game."""

from __future__ import annotations

import datetime as dt

import discord

import config
from core import channels, permissions, scheduling
from core.db import Match, db, utcnow
from core.mapdata import maps
from views import common
from views.wizard import MONTHS


def _guard_control(interaction: discord.Interaction, match: Match) -> bool:
    try:
        permissions.require_match_control(interaction.user, match.leader_id)  # type: ignore[arg-type]
        return True
    except permissions.MissingPermission:
        return False


# --- Edit Schedule -------------------------------------------------------------


async def open_reschedule(interaction: discord.Interaction, match: Match) -> None:
    try:
        permissions.require_match_control(interaction.user, match.leader_id)  # type: ignore[arg-type]
    except permissions.MissingPermission as exc:
        await common.deny(interaction, exc)
        return
    if match.state not in ("signups", "locked"):
        await interaction.response.send_message(
            "This match can't be rescheduled anymore.", ephemeral=True
        )
        return
    embed, view = _reschedule_step(match, None, None, None)
    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


def _reschedule_step(match: Match, date, hour, minute):
    e = common.embed(
        "📅 Edit Schedule",
        f"Current start: {common.ts(match.start)}\nTimezone: {match.tz_name}",
    )
    if date and hour is not None and minute is not None:
        preview = scheduling.local_to_utc(
            date.year, date.month, date.day, hour, minute, match.tz_name
        )
        e.add_field(name="New start", value=common.ts(preview), inline=False)
    view = discord.ui.View(timeout=300)
    view.add_item(_RescheduleDateSelect(match, date, hour, minute))
    view.add_item(_RescheduleHourSelect(match, date, hour, minute))
    view.add_item(_RescheduleMinuteSelect(match, date, hour, minute))
    ready = date is not None and hour is not None and minute is not None
    confirm = discord.ui.Button(
        label="✅ Confirm New Time", style=discord.ButtonStyle.success,
        disabled=not ready, row=3,
    )

    async def confirm_cb(interaction: discord.Interaction) -> None:
        from views.command_center import refresh_command_center

        start = scheduling.local_to_utc(
            date.year, date.month, date.day, hour, minute, match.tz_name
        )
        end = start + dt.timedelta(minutes=config.DEFAULT_MATCH_DURATION_MINUTES)
        await db.update_match(
            match.id,
            start_utc=start.isoformat(),
            end_utc=end.isoformat(),
            reminders_sent="",
        )
        guild = interaction.guild
        await scheduling.update_scheduled_event(guild, match.event_id, start=start, end=end)

        channel = guild.get_channel(match.channel_id)
        regs = await db.registrations(match.id)
        if isinstance(channel, discord.TextChannel) and regs:
            mentions = " ".join(f"<@{r.user_id}>" for r in regs)
            await channel.send(
                f"📅 Schedule changed — new start {common.ts(start)}. {mentions}"
            )

        await common.edit(
            interaction, common.embed("📅 Schedule updated", common.ts(start)), None
        )
        await refresh_command_center(interaction.client, match.id)

    confirm.callback = confirm_cb
    view.add_item(confirm)
    return e, view


class _RescheduleDateSelect(discord.ui.Select):
    def __init__(self, match, date, hour, minute):
        self.match, self.hour, self.minute = match, hour, minute
        options = []
        for d in scheduling.upcoming_dates(14):
            label = f"{d.strftime('%a')} {d.day} {MONTHS[d.month - 1]}"
            options.append(discord.SelectOption(label=label, value=d.isoformat(), default=(d == date)))
        super().__init__(placeholder="New date…", options=options, row=0)

    async def callback(self, interaction: discord.Interaction) -> None:
        date = dt.date.fromisoformat(self.values[0])
        embed, view = _reschedule_step(self.match, date, self.hour, self.minute)
        await common.edit(interaction, embed, view)


class _RescheduleHourSelect(discord.ui.Select):
    def __init__(self, match, date, hour, minute):
        self.match, self.date, self.minute = match, date, minute
        options = [discord.SelectOption(label=f"{h:02d}:00", value=str(h), default=(h == hour)) for h in range(24)]
        super().__init__(placeholder="New hour…", options=options, row=1)

    async def callback(self, interaction: discord.Interaction) -> None:
        hour = int(self.values[0])
        embed, view = _reschedule_step(self.match, self.date, hour, self.minute)
        await common.edit(interaction, embed, view)


class _RescheduleMinuteSelect(discord.ui.Select):
    def __init__(self, match, date, hour, minute):
        self.match, self.date, self.hour = match, date, hour
        options = [discord.SelectOption(label=f":{m:02d}", value=str(m), default=(m == minute)) for m in (0, 15, 30, 45)]
        super().__init__(placeholder="New minute…", options=options, row=2)

    async def callback(self, interaction: discord.Interaction) -> None:
        minute = int(self.values[0])
        embed, view = _reschedule_step(self.match, self.date, self.hour, minute)
        await common.edit(interaction, embed, view)


# --- Cancel Match ----------------------------------------------------------------


async def open_cancel_confirm(interaction: discord.Interaction, match: Match) -> None:
    try:
        permissions.require_match_control(interaction.user, match.leader_id)  # type: ignore[arg-type]
    except permissions.MissingPermission as exc:
        await common.deny(interaction, exc)
        return
    e = common.embed(
        "❌ Cancel match?",
        "This deletes the channel. There is no undo.",
        colour=config.EMBED_COLOUR_DANGER,
    )
    view = discord.ui.View(timeout=120)

    async def yes_cb(interaction: discord.Interaction) -> None:
        guild = interaction.guild
        await scheduling.delete_scheduled_event(guild, match.event_id)
        await db.delete_match(match.id)
        await interaction.response.send_message("Match cancelled. Deleting channel…", ephemeral=True)
        channel = guild.get_channel(match.channel_id)
        if isinstance(channel, discord.TextChannel):
            await channel.delete(reason=f"Match cancelled by {interaction.user}")

    async def no_cb(interaction: discord.Interaction) -> None:
        await common.edit(interaction, common.embed("Kept", "Match was not cancelled."), None)

    yes = discord.ui.Button(label="Yes, cancel it", style=discord.ButtonStyle.danger)
    no = discord.ui.Button(label="No, keep it", style=discord.ButtonStyle.secondary)
    yes.callback, no.callback = yes_cb, no_cb
    view.add_item(yes)
    view.add_item(no)
    await interaction.response.send_message(embed=e, view=view, ephemeral=True)


# --- Start Game ------------------------------------------------------------------


class _GameCodeModal(discord.ui.Modal, title="Start Game"):
    game_code = discord.ui.TextInput(
        label="Game code", placeholder="e.g. 10884719", max_length=32
    )

    def __init__(self, match: Match):
        super().__init__()
        self.match = match

    async def on_submit(self, interaction: discord.Interaction) -> None:
        from views.command_center import refresh_command_center

        match = self.match
        gt = maps.game_type(match.game_type)
        speed = (gt.speed if gt and gt.speed else None) or "1X"
        guild = interaction.guild
        channel = guild.get_channel(match.channel_id)
        leader = guild.get_member(match.leader_id)
        code = str(self.game_code.value).strip()

        if isinstance(channel, discord.TextChannel):
            new_name = f"{code}-{channels.slugify(leader.display_name if leader else str(match.leader_id))}"
            await channels.move_to_live(channel, guild, speed=speed)
            await channels.rename_channel(channel, new_name)

        await db.update_match(
            match.id, state="live", game_code=code, speed=speed, started_utc=utcnow()
        )
        await interaction.response.send_message(
            embed=common.embed(
                "🚀 Game started", f"Game code `{code}` recorded.",
                colour=config.EMBED_COLOUR_SUCCESS,
            ),
            ephemeral=True,
        )
        await refresh_command_center(interaction.client, match.id)


async def open_start_game(interaction: discord.Interaction, match: Match) -> None:
    if not _guard_control(interaction, match):
        await interaction.response.send_message(
            "Only the **match leader** or an **admin** can do that.", ephemeral=True
        )
        return
    if match.state != "locked":
        await interaction.response.send_message(
            "The roster must be locked before starting.", ephemeral=True
        )
        return
    await interaction.response.send_modal(_GameCodeModal(match))


# --- End Game ----------------------------------------------------------------------


async def open_end_game(interaction: discord.Interaction, match: Match) -> None:
    if not _guard_control(interaction, match):
        await interaction.response.send_message(
            "Only the **match leader** or an **admin** can do that.", ephemeral=True
        )
        return
    if match.state != "live":
        await interaction.response.send_message("This game isn't live.", ephemeral=True)
        return

    e = common.embed("🏁 End Game", "Did the squad win or lose?")
    view = discord.ui.View(timeout=300)

    async def result_cb(won: bool):
        async def cb(interaction: discord.Interaction) -> None:
            from views.command_center import refresh_command_center
            from views import fieldreport

            await db.update_match(
                match.id,
                state="ended",
                result="win" if won else "loss",
                ended_utc=utcnow(),
            )
            await refresh_command_center(interaction.client, match.id)
            updated = await db.get_match(match.id)
            await fieldreport.continue_flow(interaction, updated)

        return cb

    won_btn = discord.ui.Button(label="🏆 Won", style=discord.ButtonStyle.success)
    lost_btn = discord.ui.Button(label="💀 Lost", style=discord.ButtonStyle.danger)
    won_btn.callback = await result_cb(True)
    lost_btn.callback = await result_cb(False)
    view.add_item(won_btn)
    view.add_item(lost_btn)
    await interaction.response.send_message(embed=e, view=view, ephemeral=True)


async def resume_field_reports(interaction: discord.Interaction, match: Match) -> None:
    from views import fieldreport

    if not _guard_control(interaction, match):
        await interaction.response.send_message(
            "Only the **match leader** or an **admin** can do that.", ephemeral=True
        )
        return
    await fieldreport.continue_flow(interaction, match)
