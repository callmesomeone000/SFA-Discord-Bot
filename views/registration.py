"""
Registration flow (2 steps) + Print Registrations + Withdraw.

Step 1 -- Squad Role: the leader is auto-assigned Leader; everyone else picks
Scout (max 1) / Spy (max 1) / Soldier (unlimited), then a Military Role (one
of exactly five -- optional only for Spy).

Step 2 -- Countries: Primary (required) + Secondary (optional). Taken
countries drop off everyone's list. Spy is exempt from the region
restriction, so gets a region select first, then a country select from that
region across the whole game type.
"""

from __future__ import annotations

from dataclasses import dataclass

import discord

import config
from core import permissions
from core.db import Match, db
from core.mapdata import maps, Country
from views import common


@dataclass
class RegState:
    match_id: int
    user_id: int
    squad_role: str | None = None
    military_role: str | None = None
    spy_region: str | None = None
    primary_country: str | None = None
    secondary_country: str | None = None


async def open_registration(interaction: discord.Interaction, match: Match) -> None:
    if match.state != "signups":
        await interaction.response.send_message(
            "Sign-ups are closed for this match.", ephemeral=True
        )
        return
    if not permissions.is_verified(interaction.user):  # type: ignore[arg-type]
        await interaction.response.send_message(
            f"You need to be **{config.MIN_RANK_VERIFIED}** or above to register.",
            ephemeral=True,
        )
        return

    existing = await db.registration(match.id, interaction.user.id)
    if existing is not None:
        embed, view = _confirmation(match, existing)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        return

    state = RegState(match_id=match.id, user_id=interaction.user.id)
    is_leader = interaction.user.id == match.leader_id
    if is_leader:
        state.squad_role = "Leader"
        embed, view = await _military_role_step(match, state)
    else:
        embed, view = await _squad_role_step(match, state)
    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


# --- Step 1: Squad Role -------------------------------------------------------


async def _squad_role_step(match: Match, state: RegState):
    taken = await db.taken_squad_roles(match.id)
    e = common.embed("Register · Squad Role", f"{match.game_type} · {match.region}")
    view = discord.ui.View(timeout=300)

    options = []
    for role in ("Scout", "Spy", "Soldier"):
        limit = config.SQUAD_ROLE_LIMITS.get(role)
        count = taken.get(role, 0)
        if limit is not None and count >= limit:
            continue
        options.append(discord.SelectOption(label=role))
    if not options:
        e.description += "\n\nNo squad roles are available right now."
        return e, view

    select = discord.ui.Select(placeholder="Choose your squad role…", options=options)

    async def callback(interaction: discord.Interaction) -> None:
        state.squad_role = select.values[0]
        embed, next_view = await _military_role_step(match, state)
        await common.edit(interaction, embed, next_view)

    select.callback = callback
    view.add_item(select)
    return e, view


# --- Step 1b: Military Role ---------------------------------------------------


async def _military_role_step(match: Match, state: RegState):
    e = common.embed(
        "Register · Military Role", f"Squad role: **{state.squad_role}**"
    )
    view = discord.ui.View(timeout=300)

    optional = state.squad_role in config.MILITARY_ROLE_OPTIONAL_FOR
    options = [discord.SelectOption(label=r) for r in config.MILITARY_ROLES]
    if optional:
        options.append(discord.SelectOption(label="— None —", value="__none__"))

    select = discord.ui.Select(placeholder="Choose your military role…", options=options)

    async def callback(interaction: discord.Interaction) -> None:
        value = select.values[0]
        state.military_role = None if value == "__none__" else value
        if state.squad_role in config.REGION_EXEMPT_SQUAD_ROLES:
            embed, next_view = await _spy_region_step(match, state)
        else:
            embed, next_view = await _country_step(match, state)
        await common.edit(interaction, embed, next_view)

    select.callback = callback
    view.add_item(select)
    return e, view


# --- Step 2 (Spy only): pick a region first -----------------------------------


async def _spy_region_step(match: Match, state: RegState):
    gt = maps.game_type(match.game_type)
    e = common.embed(
        "Register · Countries (Spy)",
        "The Spy isn't limited to this match's region. Pick a region first, "
        "then a country from it.",
    )
    view = discord.ui.View(timeout=300)
    options = [discord.SelectOption(label=r) for r in gt.region_names[:25]]
    select = discord.ui.Select(placeholder="Choose a region…", options=options)

    async def callback(interaction: discord.Interaction) -> None:
        state.spy_region = select.values[0]
        embed, next_view = await _country_step(match, state)
        await common.edit(interaction, embed, next_view)

    select.callback = callback
    view.add_item(select)
    return e, view


# --- Step 2: Countries ---------------------------------------------------------


async def _available_countries(match: Match, state: RegState) -> list[Country]:
    gt = maps.game_type(match.game_type)
    region = state.spy_region if state.spy_region else match.region
    pool = gt.countries(region)
    taken = await db.taken_countries(match.id)
    # Don't let a user's own current picks (when editing) block themselves.
    existing = await db.registration(match.id, state.user_id)
    own = set()
    if existing:
        own = {existing.primary_country}
        if existing.secondary_country:
            own.add(existing.secondary_country)
    return [c for c in pool if c.name not in (taken - own)]


def _country_option(c: Country) -> discord.SelectOption:
    return discord.SelectOption(label=c.label(), description=c.description())


async def _country_step(match: Match, state: RegState):
    free = await _available_countries(match, state)
    e = common.embed(
        "Register · Primary Country",
        f"Squad role: **{state.squad_role}**"
        + (f" · {state.military_role}" if state.military_role else ""),
    )
    view = discord.ui.View(timeout=300)
    if not free:
        e.description += "\n\nNo countries are free in this region right now."
        return e, view

    select = discord.ui.Select(
        placeholder="Primary country…", options=[_country_option(c) for c in free[:25]]
    )

    async def callback(interaction: discord.Interaction) -> None:
        state.primary_country = select.values[0]
        embed, next_view = await _secondary_country_step(match, state)
        await common.edit(interaction, embed, next_view)

    select.callback = callback
    view.add_item(select)
    return e, view


async def _secondary_country_step(match: Match, state: RegState):
    free = await _available_countries(match, state)
    free = [c for c in free if c.name != state.primary_country]
    e = common.embed(
        "Register · Secondary Country (optional)",
        f"Primary: **{state.primary_country}**",
    )
    view = discord.ui.View(timeout=300)

    options = [discord.SelectOption(label="— None —", value="__none__")]
    options += [_country_option(c) for c in free[:24]]
    select = discord.ui.Select(placeholder="Secondary country (optional)…", options=options)

    async def callback(interaction: discord.Interaction) -> None:
        value = select.values[0]
        state.secondary_country = None if value == "__none__" else value
        await _finish_registration(interaction, match, state)

    select.callback = callback
    view.add_item(select)
    return e, view


async def _finish_registration(
    interaction: discord.Interaction, match: Match, state: RegState
) -> None:
    from views.command_center import refresh_command_center

    await db.register(
        match.id,
        state.user_id,
        state.squad_role,
        state.military_role,
        state.primary_country,
        state.secondary_country,
    )
    reg = await db.registration(match.id, state.user_id)
    embed, view = _confirmation(match, reg)
    await common.edit(interaction, embed, view)
    await refresh_command_center(interaction.client, match.id)


# --- Confirmation card + withdraw ---------------------------------------------


def _confirmation(match: Match, reg):
    e = common.embed("✅ Registered", colour=config.EMBED_COLOUR_SUCCESS)
    e.add_field(name="Squad Role", value=reg.squad_role, inline=True)
    e.add_field(name="Military Role", value=reg.military_role or "—", inline=True)
    e.add_field(
        name="Primary",
        value=reg.primary_country,
        inline=True,
    )
    if reg.secondary_country:
        e.add_field(name="Secondary", value=reg.secondary_country, inline=True)
    view = discord.ui.View(timeout=300)
    view.add_item(WithdrawButton(match.id, reg.user_id))
    return e, view


class WithdrawButton(discord.ui.Button):
    def __init__(self, match_id: int, user_id: int):
        super().__init__(label="🚪 Withdraw", style=discord.ButtonStyle.danger)
        self.match_id = match_id
        self.user_id = user_id

    async def callback(self, interaction: discord.Interaction) -> None:
        from views.command_center import refresh_command_center

        await db.withdraw(self.match_id, self.user_id)
        await common.edit(
            interaction,
            common.embed("🚪 Withdrawn", "Your registration was removed."),
            None,
        )
        await refresh_command_center(interaction.client, self.match_id)


# --- Print Registrations -------------------------------------------------------


async def print_registrations(interaction: discord.Interaction, match: Match) -> None:
    regs = await db.registrations(match.id)
    e = common.embed(f"👥 Registrations · {match.region}")

    if regs:
        lines = []
        for r in regs:
            bits = [f"<@{r.user_id}> — **{r.squad_role}**"]
            if r.military_role:
                bits.append(r.military_role)
            countries = r.primary_country
            if r.secondary_country:
                countries += f" / {r.secondary_country}"
            bits.append(countries)
            lines.append(" · ".join(bits))
        common.add_long_field(e, "Players", lines)
    else:
        e.add_field(name="Players", value="Nobody registered yet.", inline=False)

    gt = maps.game_type(match.game_type)
    if gt:
        taken = await db.taken_countries(match.id)
        free = [c for c in gt.countries(match.region) if c.name not in taken]
        if free:
            common.add_long_field(e, "🌍 Countries free", [c.inline() for c in free])

    e.set_footer(text=f"{len(regs)} player(s) registered")
    await interaction.response.send_message(embed=e, ephemeral=True)
