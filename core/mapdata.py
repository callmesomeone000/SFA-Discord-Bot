"""
Map reference data: game types -> regions -> countries.

Static reference data about CoN maps, typed in by hand and edited from inside
Discord by admins. Nothing here is fetched from Bytro.

The file is the source of truth. It is read into memory on boot and rewritten
atomically on every edit, so a crash mid-write can't leave you with a truncated
maps.json and a dead bot.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

import config


@dataclass(frozen=True)
class Country:
    name: str
    doctrine: str
    cities: int

    @property
    def colour(self) -> str:
        return config.DOCTRINE_COLOURS.get(self.doctrine, config.DOCTRINE_COLOURS[""])

    def label(self) -> str:
        """'Brazil' -- the select option's title line."""
        return self.name

    def description(self) -> str:
        """'European · 8 cities' -- the select option's subtitle."""
        doctrine = self.doctrine or "Doctrine unknown"
        return f"{doctrine} · {self.cities} cities"

    def inline(self) -> str:
        """'🟦 Brazil (8)' -- for the Command Center's free-countries list."""
        return f"{self.colour} **{self.name}** ({self.cities})"


@dataclass(frozen=True)
class GameType:
    name: str
    speed: str | None
    modes: list[str]
    max_players: int
    regions: dict[str, list[Country]]

    @property
    def has_data(self) -> bool:
        return any(self.regions.values())

    @property
    def region_names(self) -> list[str]:
        return sorted(self.regions.keys())

    def countries(self, region: str) -> list[Country]:
        return sorted(self.regions.get(region, []), key=lambda c: c.name)

    def all_countries(self) -> list[Country]:
        """
        Every country on this map, deduplicated by name.

        Used for the Spy, who plays against another region and so isn't
        restricted to the match's own region. Regions overlap (Russia appears in
        both Asia and Nordic Europe), so dedupe by name, keeping the first seen.
        """
        seen: dict[str, Country] = {}
        for region in sorted(self.regions):
            for country in self.regions[region]:
                seen.setdefault(country.name, country)
        return sorted(seen.values(), key=lambda c: c.name)


class MapData:
    """Thread-safe accessor over data/maps.json."""

    def __init__(self, path: Path | None = None):
        self._path = path or config.MAPS_PATH
        self._lock = threading.RLock()
        self._raw: dict = {"game_types": {}}
        self.reload()

    # --- loading -------------------------------------------------------------

    def reload(self) -> None:
        with self._lock:
            if self._path.exists():
                self._raw = json.loads(self._path.read_text(encoding="utf-8"))
            else:
                self._raw = {"game_types": {}}
            self._raw.setdefault("game_types", {})

    def _save(self) -> None:
        """Atomic write: temp file in the same dir, then rename over the target."""
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self._path.parent, suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(self._raw, fh, indent=2, ensure_ascii=False)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, self._path)
            except Exception:
                if os.path.exists(tmp):
                    os.unlink(tmp)
                raise

    # --- reads ---------------------------------------------------------------

    def game_type(self, name: str) -> GameType | None:
        with self._lock:
            payload = self._raw["game_types"].get(name)
            if payload is None:
                return None
            return GameType(
                name=name,
                speed=payload.get("speed"),
                modes=list(payload.get("modes") or ["Normal"]),
                max_players=int(
                    payload.get("max_players") or config.DEFAULT_MAX_PLAYERS
                ),
                regions={
                    region: [
                        Country(
                            name=c["name"],
                            doctrine=c.get("doctrine", ""),
                            cities=int(c.get("cities", 0)),
                        )
                        for c in countries
                    ]
                    for region, countries in (payload.get("regions") or {}).items()
                },
            )

    def all_game_types(self, *, only_with_data: bool = False) -> list[GameType]:
        with self._lock:
            names = list(self._raw["game_types"].keys())
        out = [gt for name in names if (gt := self.game_type(name))]
        if only_with_data:
            out = [gt for gt in out if gt.has_data]
        return out

    def playable_game_types(self) -> list[GameType]:
        """
        What the Create Match wizard offers.

        A game type with no country data would produce an empty region menu and
        a dead end, so it stays hidden until an admin fills it in.
        """
        return self.all_game_types(only_with_data=True)

    def empty_game_types(self) -> list[str]:
        return [gt.name for gt in self.all_game_types() if not gt.has_data]

    # --- writes (admin map editor) -------------------------------------------

    def add_game_type(
        self,
        name: str,
        *,
        speed: str | None = None,
        modes: list[str] | None = None,
        max_players: int | None = None,
    ) -> bool:
        """Returns False if it already exists."""
        with self._lock:
            if name in self._raw["game_types"]:
                return False
            self._raw["game_types"][name] = {
                "speed": speed,
                "modes": modes or ["Normal"],
                "max_players": max_players or config.DEFAULT_MAX_PLAYERS,
                "regions": {},
            }
            self._save()
            return True

    def update_game_type(
        self,
        name: str,
        *,
        speed: str | None = ...,  # type: ignore[assignment]
        modes: list[str] | None = ...,  # type: ignore[assignment]
        max_players: int | None = ...,  # type: ignore[assignment]
    ) -> bool:
        with self._lock:
            payload = self._raw["game_types"].get(name)
            if payload is None:
                return False
            if speed is not ...:
                payload["speed"] = speed
            if modes is not ...:
                payload["modes"] = modes
            if max_players is not ...:
                payload["max_players"] = max_players
            self._save()
            return True

    def add_region(self, game_type: str, region: str) -> bool:
        with self._lock:
            payload = self._raw["game_types"].get(game_type)
            if payload is None or region in payload["regions"]:
                return False
            payload["regions"][region] = []
            self._save()
            return True

    def remove_region(self, game_type: str, region: str) -> bool:
        with self._lock:
            payload = self._raw["game_types"].get(game_type)
            if payload is None or region not in payload["regions"]:
                return False
            del payload["regions"][region]
            self._save()
            return True

    def upsert_country(
        self, game_type: str, region: str, name: str, doctrine: str, cities: int
    ) -> bool:
        """Adds the country, or updates it in place if the name already exists."""
        with self._lock:
            payload = self._raw["game_types"].get(game_type)
            if payload is None:
                return False
            countries = payload["regions"].setdefault(region, [])
            for entry in countries:
                if entry["name"].lower() == name.lower():
                    entry["doctrine"] = doctrine
                    entry["cities"] = cities
                    self._save()
                    return True
            countries.append(
                {"name": name, "doctrine": doctrine, "cities": cities}
            )
            countries.sort(key=lambda c: c["name"])
            self._save()
            return True

    def remove_country(self, game_type: str, region: str, name: str) -> bool:
        with self._lock:
            payload = self._raw["game_types"].get(game_type)
            if payload is None:
                return False
            countries = payload["regions"].get(region)
            if not countries:
                return False
            before = len(countries)
            payload["regions"][region] = [
                c for c in countries if c["name"].lower() != name.lower()
            ]
            if len(payload["regions"][region]) == before:
                return False
            self._save()
            return True

    def bulk_import(self, game_type: str, region: str, rows: list[dict]) -> int:
        """
        Import many countries at once from pasted text.

        Each row: {"name": str, "doctrine": str, "cities": int}
        Returns the number written.
        """
        count = 0
        for row in rows:
            if self.upsert_country(
                game_type,
                region,
                row["name"],
                row.get("doctrine", ""),
                int(row.get("cities", 0)),
            ):
                count += 1
        return count

    # --- stats ---------------------------------------------------------------

    def summary(self) -> dict:
        types = self.all_game_types()
        return {
            "game_types": len(types),
            "populated": sum(1 for t in types if t.has_data),
            "regions": sum(len(t.regions) for t in types),
            "countries": sum(
                len(c) for t in types for c in t.regions.values()
            ),
            "empty": [t.name for t in types if not t.has_data],
        }


def parse_bulk_countries(text: str) -> tuple[list[dict], list[str]]:
    """
    Parse pasted country lines into rows.

    Accepts, one per line, either:
        Brazil, European, 8
        Brazil | European | 8
        Brazil - European - 8

    Doctrine may be blank ("Brazil,,8"). Cities must be a whole number.
    Returns (rows, errors) so the admin sees exactly which lines failed rather
    than the whole paste silently doing nothing.
    """
    rows: list[dict] = []
    errors: list[str] = []

    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue

        for sep in (",", "|", "-"):
            if sep in line:
                parts = [p.strip() for p in line.split(sep)]
                break
        else:
            errors.append(f"line {lineno}: no separator found -- {line!r}")
            continue

        if len(parts) < 3:
            errors.append(f"line {lineno}: expected 'name, doctrine, cities' -- {line!r}")
            continue

        name = parts[0]
        doctrine = parts[1].title() if parts[1] else ""
        cities_raw = parts[2]

        if not name:
            errors.append(f"line {lineno}: missing country name")
            continue
        if doctrine and doctrine not in config.DOCTRINES:
            errors.append(
                f"line {lineno}: unknown doctrine {doctrine!r} "
                f"(use {', '.join(config.DOCTRINES)}, or leave blank)"
            )
            continue
        try:
            cities = int(cities_raw)
        except ValueError:
            errors.append(f"line {lineno}: cities must be a number, got {cities_raw!r}")
            continue

        rows.append({"name": name, "doctrine": doctrine, "cities": cities})

    return rows, errors


# Module-level singleton, loaded on import.
maps = MapData()
