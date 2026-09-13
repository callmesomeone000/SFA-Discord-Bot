"""
Field report flow.

Run by the map leader (or an admin override) at End Game, one kept player at
a time, then a single Overall Comments block. Posted as the last message(s)
in the match channel before it archives.

Squad role, nation and military role are carried through automatically from
the registration -- never typed by hand, so they can't drift.
"""

from __future__ import annotations

from dataclasses import dataclass

import discord

import config
from core import channels, permissions
from core.db import Match, db, utcnow
from views import common


def _score_options(max_value: float) -> list[discord.SelectOption]:
    options = []
    steps = int(max_value / 0.5) + 1
    for i in range(steps):
        value = i * 0.5
        options.append(discord.SelectOption(label=common.fmt_score(value), value=str(value)))
    return options


@dataclass
class ReportDraft:
    strategy: float | None = None
    strength: float | None = None
    activeness: float | None = None
    communication: float | None = None
    leadership: float | None = None
    followed_orders: float | None = None
    difference_maker: float | None = None
    comments: str = ""


_drafts: dict[tuple[int, int], ReportDraft] = {}


def _next_subject(match: Match, kept: list, done_ids: set[int]) -> int | None:
    for r in kept:
        if r.user_id not in done_ids:
            return r.user_id
    return None


async def continue_flow(interaction: discord.Interaction, match: Match) -> None:
    kept = await db.registrations(match.id, kept_only=True)
    reports = await db.field_reports(match.id)
    done_ids = {r["user_id"] for r in reports}
    subject_id = _next_subject(match, kept, done_ids)

    if subject_id is not None:
        embed, view = _category_step_1(match, subject_id)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        return

    if not match.overall_comments:
        await interaction.response.send_modal(_OverallCommentsModal(match))
        return

    await _finalize(interaction, match)


# --- Per-player scoring --------------------------------------------------------


def _draft(match_id: int, user_id: int) -> ReportDraft:
    return _drafts.setdefault((match_id, user_id), ReportDraft())


def _category_step_1(match: Match, subject_id: int):
    draft = _draft(match.id, subject_id)
    e = common.embed(
        f"✍ Field Report · <@{subject_id}>",
        "Strategy / Strength / Activeness / Communication (0–3, in 0.5 steps).",
    )
    view = discord.ui.View(timeout=600)
    view.add_item(_CategorySelect(match, subject_id, "strategy", "Strategy", 3, draft.strategy, row=0))
    view.add_item(_CategorySelect(match, subject_id, "strength", "Strength", 3, draft.strength, row=1))
    view.add_item(_CategorySelect(match, subject_id, "activeness", "Activeness", 3, draft.activeness, row=2))
    view.add_item(_CategorySelect(match, subject_id, "communication", "Communication", 3, draft.communication, row=3))

    ready = all(
        getattr(draft, f) is not None
        for f in ("strategy", "strength", "activeness", "communication")
    )
    next_btn = discord.ui.Button(
        label="Next →", style=discord.ButtonStyle.primary, disabled=not ready, row=4
    )

    async def next_cb(interaction: discord.Interaction) -> None:
        embed, view2 = _category_step_2(match, subject_id)
        await common.edit(interaction, embed, view2)

    next_btn.callback = next_cb
    view.add_item(next_btn)
    return e, view


class _CategorySelect(discord.ui.Select):
    def __init__(self, match, subject_id, field_name, label, max_value, current, row):
        self.match, self.subject_id, self.field_name = match, subject_id, field_name
        options = _score_options(max_value)
        for o in options:
            o.default = current is not None and float(o.value) == current
        placeholder = f"{label}: {common.fmt_score(current)}" if current is not None else f"{label}…"
        super().__init__(placeholder=placeholder[:100], options=options, row=row)

    async def callback(self, interaction: discord.Interaction) -> None:
        draft = _draft(self.match.id, self.subject_id)
        setattr(draft, self.field_name, float(self.values[0]))
        embed, view = _category_step_1(self.match, self.subject_id)
        await common.edit(interaction, embed, view)


def _category_step_2(match: Match, subject_id: int):
    draft = _draft(match.id, subject_id)
    is_leader = subject_id == match.leader_id
    e = common.embed(
        f"✍ Field Report · <@{subject_id}>",
        ("Leadership (2, leader only)" if is_leader else "Followed Orders (2)")
        + " and Difference Maker (1).",
    )
    view = discord.ui.View(timeout=600)
    if is_leader:
        view.add_item(_CategorySelect(match, subject_id, "leadership", "Leadership", 2, draft.leadership, row=0))
    else:
        view.add_item(_CategorySelect(match, subject_id, "followed_orders", "Followed Orders", 2, draft.followed_orders, row=0))
    view.add_item(_CategorySelect(match, subject_id, "difference_maker", "Difference Maker", 1, draft.difference_maker, row=1))

    back_btn = discord.ui.Button(label="◀ Back", style=discord.ButtonStyle.secondary, row=2)

    async def back_cb(interaction: discord.Interaction) -> None:
        embed, view2 = _category_step_1(match, subject_id)
        await common.edit(interaction, embed, view2)

    back_btn.callback = back_cb
    view.add_item(back_btn)

    comments_btn = discord.ui.Button(label="💬 Comments", style=discord.ButtonStyle.secondary, row=2)

    async def comments_cb(interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(_CommentsModal(match, subject_id))

    comments_btn.callback = comments_cb
    view.add_item(comments_btn)

    last_field = "leadership" if is_leader else "followed_orders"
    ready = getattr(draft, last_field) is not None and draft.difference_maker is not None
    submit_btn = discord.ui.Button(
        label="✅ Submit Report", style=discord.ButtonStyle.success, disabled=not ready, row=2
    )

    async def submit_cb(interaction: discord.Interaction) -> None:
        await _save_report(interaction, match, subject_id)

    submit_btn.callback = submit_cb
    view.add_item(submit_btn)
    return e, view


class _CommentsModal(discord.ui.Modal, title="Comments"):
    text = discord.ui.TextInput(
        label="Comments", style=discord.TextStyle.paragraph, required=False, max_length=1000
    )

    def __init__(self, match: Match, subject_id: int):
        super().__init__()
        self.match, self.subject_id = match, subject_id
        draft = _draft(match.id, subject_id)
        self.text.default = draft.comments

    async def on_submit(self, interaction: discord.Interaction) -> None:
        draft = _draft(self.match.id, self.subject_id)
        draft.comments = str(self.text.value)
        embed, view = _category_step_2(self.match, self.subject_id)
        await interaction.response.edit_message(embed=embed, view=view)


async def _save_report(interaction: discord.Interaction, match: Match, subject_id: int) -> None:
    draft = _draft(match.id, subject_id)
    is_leader = subject_id == match.leader_id
    reg = await db.registration(match.id, subject_id)
    guild = interaction.guild
    member = guild.get_member(subject_id)

    total = sum(
        v for v in (
            draft.strategy, draft.strength, draft.activeness, draft.communication,
            draft.leadership if is_leader else draft.followed_orders,
            draft.difference_maker,
        ) if v is not None
    )

    await db.save_field_report(
        match.id,
        subject_id,
        rank_name=permissions.member_rank_name(member) if member else None,
        nation=reg.primary_country if reg else None,
        squad_role=reg.squad_role if reg else None,
        military_role=reg.military_role if reg else None,
        strategy=draft.strategy,
        strength=draft.strength,
        activeness=draft.activeness,
        communication=draft.communication,
        leadership=draft.leadership if is_leader else None,
        followed_orders=draft.followed_orders if not is_leader else None,
        difference_maker=draft.difference_maker,
        score=total,
        comments=draft.comments,
        written_by=interaction.user.id,
    )
    _drafts.pop((match.id, subject_id), None)

    await interaction.response.send_message(
        embed=common.embed(
            "✅ Report saved", f"<@{subject_id}> — {common.fmt_score(total)}/{config.FIELD_REPORT_TOTAL}",
            colour=config.EMBED_COLOUR_SUCCESS,
        ),
        ephemeral=True,
    )
    updated = await db.get_match(match.id)
    await continue_flow(interaction, updated)


# --- Overall comments + finalize ----------------------------------------------


class _OverallCommentsModal(discord.ui.Modal, title="Overall Comments"):
    text = discord.ui.TextInput(
        label="Overall comments for the match",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=1500,
    )

    def __init__(self, match: Match):
        super().__init__()
        self.match = match

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await db.update_match(self.match.id, overall_comments=str(self.text.value) or "—")
        updated = await db.get_match(self.match.id)
        await interaction.response.send_message(
            embed=common.embed("✅ Overall comments saved", "Archiving the channel…"),
            ephemeral=True,
        )
        await _finalize(interaction, updated)


def _report_embed(report: dict, match: Match) -> discord.Embed:
    is_leader = report["squad_role"] == "Leader"
    e = discord.Embed(
        title=f"Field Report — {report['squad_role'] or 'Player'}",
        colour=config.EMBED_COLOUR_SUCCESS if match.result == "win" else config.EMBED_COLOUR_DANGER,
    )
    e.add_field(name="ID", value=f"<@{report['user_id']}>", inline=True)
    e.add_field(name="Rank", value=report.get("rank_name") or "—", inline=True)
    e.add_field(name="Nation", value=report.get("nation") or "—", inline=True)
    e.add_field(name="Squad Role", value=report.get("squad_role") or "—", inline=True)
    e.add_field(name="Military Role", value=report.get("military_role") or "—", inline=True)
    e.add_field(name="Strategy", value=f"{common.fmt_score(report['strategy'])}/3", inline=True)
    e.add_field(name="Strength", value=f"{common.fmt_score(report['strength'])}/3", inline=True)
    e.add_field(name="Activeness", value=f"{common.fmt_score(report['activeness'])}/3", inline=True)
    e.add_field(name="Communication", value=f"{common.fmt_score(report['communication'])}/3", inline=True)
    if is_leader:
        e.add_field(name="Leadership", value=f"{common.fmt_score(report['leadership'])}/2", inline=True)
    else:
        e.add_field(name="Followed Orders", value=f"{common.fmt_score(report['followed_orders'])}/2", inline=True)
    e.add_field(name="Difference Maker", value=f"{common.fmt_score(report['difference_maker'])}/1", inline=True)
    e.add_field(
        name="Score",
        value=f"**{common.fmt_score(report['score'])}/{config.FIELD_REPORT_TOTAL}**",
        inline=True,
    )
    if report.get("comments"):
        e.add_field(name="Comments", value=report["comments"][:1024], inline=False)
    return e


async def _finalize(interaction: discord.Interaction, match: Match) -> None:
    from views.command_center import refresh_command_center

    guild = interaction.guild
    channel = guild.get_channel(match.channel_id)
    reports = await db.field_reports(match.id)

    if isinstance(channel, discord.TextChannel):
        embeds = [_report_embed(r, match) for r in reports]
        overall = common.embed(
            "🏆 Victory!" if match.result == "win" else "💀 Defeat",
            match.overall_comments or "—",
            colour=config.EMBED_COLOUR_SUCCESS if match.result == "win" else config.EMBED_COLOUR_DANGER,
        )
        for chunk in [embeds[i:i + 9] for i in range(0, len(embeds), 9)] or [[]]:
            await channel.send(embeds=chunk)
        await channel.send(embed=overall)

        await channels.archive_channel(channel, guild, won=(match.result == "win"))

    await db.update_match(match.id, state="archived", archived_utc=utcnow())
    await refresh_command_center(interaction.client, match.id)
