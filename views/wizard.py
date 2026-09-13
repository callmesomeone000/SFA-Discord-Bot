"""
Create Match wizard.

Ephemeral, single message edited in place at every step, breadcrumb always
visible, Back available throughout. Mode only appears when the chosen game
type has more than one -- most types have exactly one, so the common path
stays five steps.

    Game Type -> [Mode] -> Region -> Timezone -> Time -> Confirm
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import discord

import config
from core import channels, scheduling
from core.db import db
from core.mapdata import maps
from views import common

MONTHS = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


@dataclass
class WizardState:
    leader_id: int
    game_type: str | None = None
    mode: str | None = None
    region: str | None = None
    tz_name: str | None = None
    date: dt.date | None = None
    hour: int | None = None
    minute: int | None = None

    def steps(self) -> list[str]:
        out = ["Game Type"]
        gt = maps.game_type(self.game_type) if self.game_type else None
        if gt and len(gt.modes) > 1:
            out.append("Mode")
        out += ["Region", "Timezone", "Time", "Confirm"]
        return out


def _needs_mode(state: WizardState) -> bool:
    gt = maps.game_type(state.game_type) if state.game_type else None
    return bool(gt and len(gt.modes) > 1)


def _crumb(state: WizardState, current: str) -> str:
    return common.breadcrumb(state.steps(), current)


async def start_wizard(interaction: discord.Interaction) -> None:
    state = WizardState(leader_id=interaction.user.id)
    embed, view = game_type_step(state)
    if interaction.response.is_done():
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)
    else:
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


# --- Step: Game Type -----------------------------------------------------


def game_type_step(state: WizardState):
    e = common.embed("Create Match", _crumb(state, "Game Type"))
    types = maps.playable_game_types()
    if not types:
        e.description += (
            "\n\n⚠ No game types have map data yet. Ask a map editor to add one."
        )
        return e, discord.ui.View()
    e.add_field(
        name="Choose a game type", value="Only types with map data are shown.", inline=False
    )
    view = discord.ui.View(timeout=300)
    view.add_item(GameTypeSelect(state, types))
    return e, view


class GameTypeSelect(discord.ui.Select):
    def __init__(self, state: WizardState, types):
        self.state = state
        options = [
            discord.SelectOption(label=gt.name, description=f"{len(gt.regions)} region(s)")
            for gt in types[:25]
        ]
        super().__init__(placeholder="Select a game type…", options=options)

    async def callback(self, interaction: discord.Interaction) -> None:
        self.state.game_type = self.values[0]
        self.state.mode = None
        self.state.region = None
        if _needs_mode(self.state):
            embed, view = mode_step(self.state)
        else:
            embed, view = region_step(self.state)
        await common.edit(interaction, embed, view)


# --- Step: Mode ------------------------------------------------------------


def mode_step(state: WizardState):
    gt = maps.game_type(state.game_type)
    e = common.embed("Create Match", _crumb(state, "Mode"))
    e.add_field(name="Game type", value=state.game_type, inline=False)
    view = discord.ui.View(timeout=300)
    view.add_item(ModeSelect(state, gt.modes))
    view.add_item(BackButton(game_type_step, state))
    return e, view


class ModeSelect(discord.ui.Select):
    def __init__(self, state: WizardState, modes: list[str]):
        self.state = state
        options = [discord.SelectOption(label=m) for m in modes[:25]]
        super().__init__(placeholder="Select a mode…", options=options)

    async def callback(self, interaction: discord.Interaction) -> None:
        self.state.mode = self.values[0]
        embed, view = region_step(self.state)
        await common.edit(interaction, embed, view)


# --- Step: Region ------------------------------------------------------------


def region_step(state: WizardState):
    gt = maps.game_type(state.game_type)
    if state.mode is None and gt.modes:
        state.mode = gt.modes[0]
    e = common.embed("Create Match", _crumb(state, "Region"))
    e.add_field(name="Game type", value=state.game_type, inline=True)
    if _needs_mode(state):
        e.add_field(name="Mode", value=state.mode, inline=True)
    view = discord.ui.View(timeout=300)
    view.add_item(RegionSelect(state, gt.region_names))
    back_step = mode_step if _needs_mode(state) else game_type_step
    view.add_item(BackButton(back_step, state))
    return e, view


class RegionSelect(discord.ui.Select):
    def __init__(self, state: WizardState, regions: list[str]):
        self.state = state
        options = [discord.SelectOption(label=r) for r in regions[:25]]
        super().__init__(placeholder="Select a region…", options=options)

    async def callback(self, interaction: discord.Interaction) -> None:
        self.state.region = self.values[0]
        embed, view = timezone_step(self.state)
        await common.edit(interaction, embed, view)


# --- Step: Timezone ----------------------------------------------------------


def timezone_step(state: WizardState):
    e = common.embed("Create Match", _crumb(state, "Timezone"))
    e.add_field(name="Game type", value=state.game_type, inline=True)
    e.add_field(name="Region", value=state.region, inline=True)
    e.add_field(
        name="Pick your local timezone",
        value="Shown as a UTC offset. This is only used to make the Time step "
        "line up with your clock -- the schedule is stored and shown to "
        "everyone else in their own local time automatically.",
        inline=False,
    )
    view = discord.ui.View(timeout=300)
    view.add_item(TimezoneSelect(state))
    view.add_item(BackButton(region_step, state))
    return e, view


class TimezoneSelect(discord.ui.Select):
    def __init__(self, state: WizardState):
        self.state = state
        options = [
            discord.SelectOption(label=tz, default=(tz == state.tz_name))
            for tz in scheduling.UTC_OFFSETS
        ]
        super().__init__(placeholder="Select your timezone…", options=options)

    async def callback(self, interaction: discord.Interaction) -> None:
        self.state.tz_name = self.values[0]
        embed, view = time_step(self.state)
        await common.edit(interaction, embed, view)


# --- Step: Time ---------------------------------------------------------------


def time_step(state: WizardState):
    e = common.embed("Create Match", _crumb(state, "Time"))
    e.add_field(name="Game type", value=state.game_type, inline=True)
    e.add_field(name="Region", value=state.region, inline=True)
    e.add_field(name="Timezone", value=state.tz_name, inline=True)
    if state.date and state.hour is not None and state.minute is not None:
        preview = scheduling.local_to_utc(
            state.date.year, state.date.month, state.date.day,
            state.hour, state.minute, state.tz_name,
        )
        e.add_field(name="Selected start", value=common.ts(preview), inline=False)
    else:
        e.add_field(
            name="Pick a date, hour and minute",
            value="`Confirm Time` unlocks once all three are set. "
            "The match runs for 1 hour.",
            inline=False,
        )
    view = TimeView(state)
    return e, view


class TimeView(discord.ui.View):
    def __init__(self, state: WizardState):
        super().__init__(timeout=300)
        self.state = state
        self.add_item(DateSelect(state))
        self.add_item(HourSelect(state))
        self.add_item(MinuteSelect(state))
        self.add_item(BackButton(timezone_step, state))
        self.add_item(self._confirm_button())

    def _confirm_button(self) -> discord.ui.Button:
        ready = (
            self.state.date is not None
            and self.state.hour is not None
            and self.state.minute is not None
        )
        button = discord.ui.Button(
            label="Confirm Time →",
            style=discord.ButtonStyle.success,
            disabled=not ready,
            row=4,
        )

        async def _callback(interaction: discord.Interaction) -> None:
            embed, view = confirm_step(self.state)
            await common.edit(interaction, embed, view)

        button.callback = _callback
        return button


class DateSelect(discord.ui.Select):
    def __init__(self, state: WizardState):
        self.state = state
        options = []
        for d in scheduling.upcoming_dates(14):
            label = f"{d.strftime('%a')} {d.day} {MONTHS[d.month - 1]}"
            options.append(
                discord.SelectOption(
                    label=label, value=d.isoformat(), default=(d == state.date)
                )
            )
        super().__init__(placeholder="Date…", options=options, row=0)

    async def callback(self, interaction: discord.Interaction) -> None:
        self.state.date = dt.date.fromisoformat(self.values[0])
        embed, view = time_step(self.state)
        await common.edit(interaction, embed, view)


class HourSelect(discord.ui.Select):
    def __init__(self, state: WizardState):
        self.state = state
        options = [
            discord.SelectOption(label=f"{h:02d}:00", value=str(h), default=(h == state.hour))
            for h in range(24)
        ]
        super().__init__(placeholder="Hour…", options=options, row=1)

    async def callback(self, interaction: discord.Interaction) -> None:
        self.state.hour = int(self.values[0])
        embed, view = time_step(self.state)
        await common.edit(interaction, embed, view)


class MinuteSelect(discord.ui.Select):
    def __init__(self, state: WizardState):
        self.state = state
        options = [
            discord.SelectOption(label=f":{m:02d}", value=str(m), default=(m == state.minute))
            for m in (0, 15, 30, 45)
        ]
        super().__init__(placeholder="Minute…", options=options, row=2)

    async def callback(self, interaction: discord.Interaction) -> None:
        self.state.minute = int(self.values[0])
        embed, view = time_step(self.state)
        await common.edit(interaction, embed, view)


# --- Step: Confirm -------------------------------------------------------------


def confirm_step(state: WizardState):
    start = scheduling.local_to_utc(
        state.date.year, state.date.month, state.date.day,
        state.hour, state.minute, state.tz_name,
    )
    end = start + dt.timedelta(minutes=config.DEFAULT_MATCH_DURATION_MINUTES)

    e = common.embed(
        "Create Match", _crumb(state, "Confirm"), colour=config.EMBED_COLOUR_SUCCESS
    )
    e.add_field(name="Game type", value=state.game_type, inline=True)
    if _needs_mode(state):
        e.add_field(name="Mode", value=state.mode, inline=True)
    e.add_field(name="Region", value=state.region, inline=True)
    e.add_field(name="Starts", value=common.ts(start), inline=False)
    e.add_field(name="Ends (approx.)", value=common.ts(end), inline=False)

    view = discord.ui.View(timeout=300)
    view.add_item(ConfirmButton(state, start, end))
    view.add_item(BackButton(time_step, state))
    view.add_item(CancelButton())
    return e, view


class ConfirmButton(discord.ui.Button):
    def __init__(self, state: WizardState, start: dt.datetime, end: dt.datetime):
        super().__init__(label="✅ Confirm & Create", style=discord.ButtonStyle.success)
        self.state = state
        self.start = start
        self.end = end

    async def callback(self, interaction: discord.Interaction) -> None:
        from views.command_center import post_command_center  # avoid cycle

        guild = interaction.guild
        assert guild is not None
        member = interaction.user
        assert isinstance(member, discord.Member)
        state = self.state
        gt = maps.game_type(state.game_type)

        channel = await channels.create_match_channel(
            guild, game_type=state.game_type, region=state.region, leader=member
        )

        event = await scheduling.create_scheduled_event(
            guild,
            name=f"{state.game_type} · {state.region}",
            start=self.start,
            end=self.end,
            description=f"Led by {member.display_name}. Sign up in {channel.mention}.",
            channel=channel,
        )

        match_id = await db.create_match(
            guild_id=guild.id,
            channel_id=channel.id,
            event_id=event.id if event else None,
            game_type=state.game_type,
            mode=state.mode or "Normal",
            region=state.region,
            speed=gt.speed,
            max_players=gt.max_players,
            leader_id=member.id,
            tz_name=state.tz_name,
            start_utc=self.start.isoformat(),
            end_utc=self.end.isoformat(),
        )

        panel = await post_command_center(interaction.client, channel, match_id)
        await db.update_match(match_id, panel_message_id=panel.id)

        await common.edit(
            interaction,
            common.embed(
                "✅ Match created!",
                f"{channel.mention} is ready. Sign-ups are open.",
                colour=config.EMBED_COLOUR_SUCCESS,
            ),
            None,
        )


class CancelButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label="❌ Cancel", style=discord.ButtonStyle.danger)

    async def callback(self, interaction: discord.Interaction) -> None:
        await common.edit(
            interaction, common.embed("Cancelled", "No match was created."), None
        )


class BackButton(discord.ui.Button):
    def __init__(self, step_fn, state: WizardState):
        super().__init__(label="◀ Back", style=discord.ButtonStyle.secondary, row=3)
        self.step_fn = step_fn
        self.state = state

    async def callback(self, interaction: discord.Interaction) -> None:
        embed, view = self.step_fn(self.state)
        await common.edit(interaction, embed, view)
