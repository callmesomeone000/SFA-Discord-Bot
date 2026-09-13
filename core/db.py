"""
SQLite storage for matches, registrations and field reports.

Everything stored here was typed into Discord by a member. There is no imported
game data.

Design notes:
  * Match state is persisted, not held in memory, so a restart mid-match doesn't
    strand a channel with a dead panel. Views are re-attached on boot from the
    rows in `matches`.
  * Field reports are kept after archive so per-player career stats (games,
    win rate, average score) can be computed later. Nothing reads them yet, but
    throwing the history away would be unrecoverable.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any, Iterable

import aiosqlite

import config

SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS matches (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id        INTEGER NOT NULL,
    channel_id      INTEGER NOT NULL UNIQUE,
    panel_message_id INTEGER,
    event_id        INTEGER,

    game_type       TEXT    NOT NULL,
    mode            TEXT    NOT NULL DEFAULT 'Normal',
    region          TEXT    NOT NULL,
    speed           TEXT,
    max_players     INTEGER NOT NULL,

    leader_id       INTEGER NOT NULL,
    tz_name         TEXT    NOT NULL,
    start_utc       TEXT    NOT NULL,
    end_utc         TEXT    NOT NULL,

    -- signups -> locked -> live -> ended -> archived, or cancelled
    state           TEXT    NOT NULL DEFAULT 'signups',
    game_code       TEXT,
    result          TEXT,               -- 'win' | 'loss'
    overall_comments TEXT,

    created_utc     TEXT    NOT NULL,
    locked_utc      TEXT,
    started_utc     TEXT,
    ended_utc       TEXT,
    archived_utc    TEXT,

    reminders_sent  TEXT    NOT NULL DEFAULT ''   -- csv of minute offsets
);

CREATE INDEX IF NOT EXISTS idx_matches_state ON matches(state);
CREATE INDEX IF NOT EXISTS idx_matches_start ON matches(start_utc);

CREATE TABLE IF NOT EXISTS registrations (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id          INTEGER NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    user_id           INTEGER NOT NULL,
    squad_role        TEXT    NOT NULL,
    military_role     TEXT,
    primary_country   TEXT    NOT NULL,
    secondary_country TEXT,
    kept              INTEGER NOT NULL DEFAULT 1,
    registered_utc    TEXT    NOT NULL,
    UNIQUE(match_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_reg_match ON registrations(match_id);
CREATE INDEX IF NOT EXISTS idx_reg_user  ON registrations(user_id);

CREATE TABLE IF NOT EXISTS field_reports (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id         INTEGER NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    user_id          INTEGER NOT NULL,
    rank_name        TEXT,
    nation           TEXT,
    squad_role       TEXT,
    military_role    TEXT,

    strategy         REAL,
    strength         REAL,
    activeness       REAL,
    communication    REAL,
    leadership       REAL,   -- leaders only
    followed_orders  REAL,   -- everyone else
    difference_maker REAL,
    score            REAL,

    comments         TEXT,
    written_by       INTEGER NOT NULL,
    written_utc      TEXT    NOT NULL,
    UNIQUE(match_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_fr_user ON field_reports(user_id);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def parse_utc(value: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


@dataclass
class Match:
    id: int
    guild_id: int
    channel_id: int
    panel_message_id: int | None
    event_id: int | None
    game_type: str
    mode: str
    region: str
    speed: str | None
    max_players: int
    leader_id: int
    tz_name: str
    start_utc: str
    end_utc: str
    state: str
    game_code: str | None
    result: str | None
    overall_comments: str | None
    created_utc: str
    locked_utc: str | None
    started_utc: str | None
    ended_utc: str | None
    archived_utc: str | None
    reminders_sent: str

    @classmethod
    def from_row(cls, row: aiosqlite.Row) -> "Match":
        return cls(**{k: row[k] for k in row.keys()})

    @property
    def start(self) -> dt.datetime:
        return parse_utc(self.start_utc)

    @property
    def end(self) -> dt.datetime:
        return parse_utc(self.end_utc)

    @property
    def sent_reminders(self) -> set[int]:
        return {int(x) for x in self.reminders_sent.split(",") if x.strip()}


@dataclass
class Registration:
    id: int
    match_id: int
    user_id: int
    squad_role: str
    military_role: str | None
    primary_country: str
    secondary_country: str | None
    kept: int
    registered_utc: str

    @classmethod
    def from_row(cls, row: aiosqlite.Row) -> "Registration":
        return cls(**{k: row[k] for k in row.keys()})

    @property
    def countries(self) -> list[str]:
        out = [self.primary_country]
        if self.secondary_country:
            out.append(self.secondary_country)
        return out


class Database:
    def __init__(self, path=None):
        self._path = str(path or config.DB_PATH)
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self._path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database.connect() was never awaited")
        return self._conn

    # --- matches -------------------------------------------------------------

    async def create_match(self, **fields: Any) -> int:
        fields.setdefault("created_utc", utcnow())
        cols = ", ".join(fields)
        placeholders = ", ".join("?" for _ in fields)
        cur = await self.conn.execute(
            f"INSERT INTO matches ({cols}) VALUES ({placeholders})",
            tuple(fields.values()),
        )
        await self.conn.commit()
        return cur.lastrowid

    async def get_match(self, match_id: int) -> Match | None:
        async with self.conn.execute(
            "SELECT * FROM matches WHERE id = ?", (match_id,)
        ) as cur:
            row = await cur.fetchone()
        return Match.from_row(row) if row else None

    async def get_match_by_channel(self, channel_id: int) -> Match | None:
        async with self.conn.execute(
            "SELECT * FROM matches WHERE channel_id = ?", (channel_id,)
        ) as cur:
            row = await cur.fetchone()
        return Match.from_row(row) if row else None

    async def update_match(self, match_id: int, **fields: Any) -> None:
        if not fields:
            return
        assignments = ", ".join(f"{k} = ?" for k in fields)
        await self.conn.execute(
            f"UPDATE matches SET {assignments} WHERE id = ?",
            (*fields.values(), match_id),
        )
        await self.conn.commit()

    async def active_matches(self) -> list[Match]:
        """Anything not finished -- used to re-attach views after a restart."""
        async with self.conn.execute(
            "SELECT * FROM matches WHERE state IN "
            "('signups','locked','live','ended') ORDER BY start_utc"
        ) as cur:
            rows = await cur.fetchall()
        return [Match.from_row(r) for r in rows]

    async def matches_needing_reminders(self) -> list[Match]:
        async with self.conn.execute(
            "SELECT * FROM matches WHERE state IN ('signups','locked') "
            "ORDER BY start_utc"
        ) as cur:
            rows = await cur.fetchall()
        return [Match.from_row(r) for r in rows]

    async def mark_reminder_sent(self, match_id: int, offset: int) -> None:
        match = await self.get_match(match_id)
        if match is None:
            return
        sent = match.sent_reminders | {offset}
        await self.update_match(
            match_id, reminders_sent=",".join(str(x) for x in sorted(sent))
        )

    async def delete_match(self, match_id: int) -> None:
        await self.conn.execute("DELETE FROM matches WHERE id = ?", (match_id,))
        await self.conn.commit()

    # --- registrations -------------------------------------------------------

    async def register(
        self,
        match_id: int,
        user_id: int,
        squad_role: str,
        military_role: str | None,
        primary_country: str,
        secondary_country: str | None,
    ) -> None:
        await self.conn.execute(
            """
            INSERT INTO registrations
                (match_id, user_id, squad_role, military_role,
                 primary_country, secondary_country, kept, registered_utc)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            ON CONFLICT(match_id, user_id) DO UPDATE SET
                squad_role        = excluded.squad_role,
                military_role     = excluded.military_role,
                primary_country   = excluded.primary_country,
                secondary_country = excluded.secondary_country,
                kept              = 1
            """,
            (
                match_id,
                user_id,
                squad_role,
                military_role,
                primary_country,
                secondary_country,
                utcnow(),
            ),
        )
        await self.conn.commit()

    async def withdraw(self, match_id: int, user_id: int) -> None:
        await self.conn.execute(
            "DELETE FROM registrations WHERE match_id = ? AND user_id = ?",
            (match_id, user_id),
        )
        await self.conn.commit()

    async def registrations(
        self, match_id: int, *, kept_only: bool = False
    ) -> list[Registration]:
        sql = "SELECT * FROM registrations WHERE match_id = ?"
        if kept_only:
            sql += " AND kept = 1"
        sql += " ORDER BY registered_utc"
        async with self.conn.execute(sql, (match_id,)) as cur:
            rows = await cur.fetchall()
        return [Registration.from_row(r) for r in rows]

    async def registration(
        self, match_id: int, user_id: int
    ) -> Registration | None:
        async with self.conn.execute(
            "SELECT * FROM registrations WHERE match_id = ? AND user_id = ?",
            (match_id, user_id),
        ) as cur:
            row = await cur.fetchone()
        return Registration.from_row(row) if row else None

    async def set_kept(self, match_id: int, user_id: int, kept: bool) -> None:
        await self.conn.execute(
            "UPDATE registrations SET kept = ? WHERE match_id = ? AND user_id = ?",
            (1 if kept else 0, match_id, user_id),
        )
        await self.conn.commit()

    async def taken_countries(self, match_id: int) -> set[str]:
        """Both primary and secondary picks are off the board for everyone else."""
        async with self.conn.execute(
            "SELECT primary_country, secondary_country FROM registrations "
            "WHERE match_id = ?",
            (match_id,),
        ) as cur:
            rows = await cur.fetchall()
        taken: set[str] = set()
        for row in rows:
            taken.add(row["primary_country"])
            if row["secondary_country"]:
                taken.add(row["secondary_country"])
        return taken

    async def taken_squad_roles(self, match_id: int) -> dict[str, int]:
        async with self.conn.execute(
            "SELECT squad_role, COUNT(*) AS n FROM registrations "
            "WHERE match_id = ? GROUP BY squad_role",
            (match_id,),
        ) as cur:
            rows = await cur.fetchall()
        return {r["squad_role"]: r["n"] for r in rows}

    async def taken_military_roles(self, match_id: int) -> set[str]:
        async with self.conn.execute(
            "SELECT DISTINCT military_role FROM registrations "
            "WHERE match_id = ? AND military_role IS NOT NULL",
            (match_id,),
        ) as cur:
            rows = await cur.fetchall()
        return {r["military_role"] for r in rows}

    # --- field reports -------------------------------------------------------

    async def save_field_report(self, match_id: int, user_id: int, **fields: Any) -> None:
        fields["match_id"] = match_id
        fields["user_id"] = user_id
        fields.setdefault("written_utc", utcnow())

        cols = ", ".join(fields)
        placeholders = ", ".join("?" for _ in fields)
        updates = ", ".join(
            f"{k} = excluded.{k}"
            for k in fields
            if k not in ("match_id", "user_id")
        )
        await self.conn.execute(
            f"INSERT INTO field_reports ({cols}) VALUES ({placeholders}) "
            f"ON CONFLICT(match_id, user_id) DO UPDATE SET {updates}",
            tuple(fields.values()),
        )
        await self.conn.commit()

    async def field_reports(self, match_id: int) -> list[dict]:
        async with self.conn.execute(
            "SELECT * FROM field_reports WHERE match_id = ? ORDER BY id",
            (match_id,),
        ) as cur:
            rows = await cur.fetchall()
        return [dict(r) for r in rows]

    # --- career stats (nothing reads these yet; the data accrues from day one) -

    async def player_stats(self, user_id: int) -> dict:
        async with self.conn.execute(
            """
            SELECT
                COUNT(DISTINCT fr.match_id)                       AS games,
                AVG(fr.score)                                     AS avg_score,
                SUM(CASE WHEN m.result = 'win'  THEN 1 ELSE 0 END) AS wins,
                SUM(CASE WHEN m.result = 'loss' THEN 1 ELSE 0 END) AS losses
            FROM field_reports fr
            JOIN matches m ON m.id = fr.match_id
            WHERE fr.user_id = ?
            """,
            (user_id,),
        ) as cur:
            row = await cur.fetchone()

        games = row["games"] or 0
        wins = row["wins"] or 0
        losses = row["losses"] or 0
        decided = wins + losses
        return {
            "games": games,
            "wins": wins,
            "losses": losses,
            "win_rate": (wins / decided) if decided else None,
            "avg_score": row["avg_score"],
        }

    async def leaderboard(self, *, limit: int = 10, min_games: int = 3) -> list[dict]:
        async with self.conn.execute(
            """
            SELECT fr.user_id,
                   COUNT(DISTINCT fr.match_id) AS games,
                   AVG(fr.score)               AS avg_score
            FROM field_reports fr
            GROUP BY fr.user_id
            HAVING games >= ?
            ORDER BY avg_score DESC
            LIMIT ?
            """,
            (min_games, limit),
        ) as cur:
            rows = await cur.fetchall()
        return [dict(r) for r in rows]

    # --- settings ------------------------------------------------------------

    async def get_setting(self, key: str, default: str | None = None) -> str | None:
        async with self.conn.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ) as cur:
            row = await cur.fetchone()
        return row["value"] if row else default

    async def set_setting(self, key: str, value: str) -> None:
        await self.conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        await self.conn.commit()


db = Database()
