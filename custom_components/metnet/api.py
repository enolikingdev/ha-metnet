"""Client for the official MetNet.hu widget JSON API.

Documented at https://www.metnet.hu/elviheto-tartalmak. No key is needed.
Terms of use: query at most once per minute, and show
"Forrás: MetNet.hu" with a link to https://www.metnet.hu/.

This module has no Home Assistant dependency (it only needs aiohttp), so it
can be reused by other tools.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp

BASE_URL = "https://www.metnet.hu/api/widget/v1"
ATTRIBUTION_TEXT = "Forrás: MetNet.hu"
ATTRIBUTION_URL = "https://www.metnet.hu/"

USER_AGENT = "HomeAssistant-metnet (+https://github.com/enolikingdev/ha-metnet)"
TIMEOUT = aiohttp.ClientTimeout(total=30)

# The settlement search returns at most this many matches.
MAX_SEARCH_RESULTS = 8

# Times in the forecast are Hungarian local wall-clock times.
TZ = ZoneInfo("Europe/Budapest")

# MetNet: "please do not query more than once per minute".
MIN_REQUEST_SPACING = 60.0


class RateLimiter:
    """Keeps at least ``spacing`` seconds between requests, process-wide.

    Share one instance between every client that talks to the API, so that
    several configured places together still respect the limit.
    """

    def __init__(self, spacing: float = MIN_REQUEST_SPACING) -> None:
        self._spacing = spacing
        self._lock = asyncio.Lock()
        self._last: float | None = None

    async def wait(self) -> None:
        async with self._lock:
            if self._last is not None:
                delay = self._last + self._spacing - time.monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)
            self._last = time.monotonic()

    def note_request(self) -> None:
        """Record a request made without waiting (interactive setup)."""
        self._last = time.monotonic()


class MetnetError(Exception):
    """Base error."""


class MetnetConnectionError(MetnetError):
    """The API could not be reached."""


class MetnetNotFoundError(MetnetError):
    """Unknown place."""


class MetnetResponseError(MetnetError):
    """The API answered with something we did not expect."""


@dataclass(slots=True, frozen=True)
class Place:
    """A Hungarian settlement known to MetNet."""

    name: str
    region: str | None
    latitude: float
    longitude: float
    elevation: float | None = None

    @property
    def label(self) -> str:
        return f"{self.name} ({self.region})" if self.region else self.name

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> Place:
        return cls(
            name=data["name"],
            region=data.get("region"),
            latitude=float(data["latitude"]),
            longitude=float(data["longitude"]),
            elevation=data.get("elevation"),
        )


@dataclass(slots=True)
class StationReading:
    """Measurement of the automatic station nearest to a place."""

    name: str | None
    distance: float | None
    time: datetime | None
    temperature: float | None
    humidity: float | None
    wind_speed: float | None
    pressure: float | None
    url: str | None


@dataclass(slots=True)
class Conditions:
    """Model weather for the settlement right now (the ``now`` block)."""

    icon: str | None
    weather: str | None
    temperature: float | None
    feels_like: float | None
    humidity: float | None
    wind_speed: float | None
    wind_gust: float | None
    wind_bearing: float | None
    precipitation: float | None


@dataclass(slots=True)
class ForecastHour:
    """One step of the short-range forecast (MetNet uses 3-hour steps)."""

    time: datetime
    icon: str | None
    weather: str | None
    temperature: float | None
    precipitation: float | None
    precipitation_probability: float | None
    wind_speed: float | None
    wind_bearing: float | None


@dataclass(slots=True)
class ForecastDay:
    """One day of the forecast."""

    date: datetime
    label: str | None
    icon: str | None
    weather: str | None
    temperature_min: float | None
    temperature_max: float | None
    precipitation: float | None
    precipitation_probability: float | None
    summary: str | None


@dataclass(slots=True)
class Forecast:
    """Response of the /szamitogepes endpoint."""

    place: Place
    now: Conditions | None
    hours: list[ForecastHour]
    days: list[ForecastDay]
    url: str | None


@dataclass(slots=True)
class Current:
    """Response of the /most endpoint."""

    place: Place
    station: StationReading | None
    raw: dict[str, Any]
    now: Conditions | None = None


def _float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_current(data: dict[str, Any]) -> Current:
    """Parse a /most response."""
    try:
        place = Place.from_api(data["place"])
    except (KeyError, TypeError, ValueError) as err:
        raise MetnetResponseError(f"Unexpected /most response: {err}") from err

    station = None
    if isinstance(st := data.get("station"), dict) and st:
        time = None
        if st.get("time"):
            try:
                time = datetime.fromisoformat(st["time"])
            except ValueError:
                time = None
        url = st.get("url")
        if url:
            url = url.split("?", 1)[0]
        station = StationReading(
            name=st.get("name"),
            distance=_float(st.get("distance")),
            time=time,
            temperature=_float(st.get("temperature")),
            humidity=_float(st.get("humidity")),
            wind_speed=_float(st.get("wind")),
            pressure=_float(st.get("pressure")),
            url=url,
        )
    return Current(place=place, station=station, raw=data, now=_conditions(data.get("now")))


def _str(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _conditions(now: Any) -> Conditions | None:
    if not isinstance(now, dict) or not now:
        return None
    return Conditions(
        icon=_str(now.get("icon")),
        weather=_str(now.get("weather")),
        temperature=_float(now.get("temperature")),
        feels_like=_float(now.get("feelsLike")),
        humidity=_float(now.get("humidity")),
        wind_speed=_float(now.get("wind")),
        wind_gust=_float(now.get("gust")),
        wind_bearing=_float(now.get("direction")),
        precipitation=_float(now.get("precipitation")),
    )


def _hour_minute(value: Any) -> tuple[int, int] | None:
    try:
        hour, minute = str(value).split(":", 1)
        return int(hour), int(minute)
    except (TypeError, ValueError):
        return None


def parse_forecast(data: dict[str, Any], now: datetime | None = None) -> Forecast:
    """Parse a /szamitogepes response.

    The API gives local (Hungarian) wall-clock times without a date: hours as
    ``"19:00"`` in ascending order starting at or after the current hour, days
    as ``"12.19."``. ``now`` (timezone-aware, Europe/Budapest) anchors them.
    """
    try:
        place = Place.from_api(data["place"])
    except (KeyError, TypeError, ValueError) as err:
        raise MetnetResponseError(f"Unexpected /szamitogepes response: {err}") from err

    now = (now or datetime.now(TZ)).astimezone(TZ)

    hours: list[ForecastHour] = []
    previous: datetime | None = None
    for item in data.get("hours") or []:
        if not isinstance(item, dict) or (hm := _hour_minute(item.get("time"))) is None:
            continue
        when = now.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
        if previous is None:
            # The first step is the next one: a time far behind "now" is tomorrow.
            if when < now - timedelta(hours=3):
                when += timedelta(days=1)
        else:
            while when <= previous:
                when += timedelta(days=1)
        previous = when
        hours.append(
            ForecastHour(
                time=when,
                icon=_str(item.get("icon")),
                weather=_str(item.get("weather")),
                temperature=_float(item.get("temperature")),
                precipitation=_float(item.get("precipitation")),
                precipitation_probability=_float(item.get("pop")),
                wind_speed=_float(item.get("wind")),
                wind_bearing=_float(item.get("direction")),
            )
        )

    days: list[ForecastDay] = []
    for item in data.get("days") or []:
        if not isinstance(item, dict):
            continue
        try:
            month, day = (int(x) for x in str(item.get("date")).strip(".").split(".")[:2])
            year = now.year + 1 if month < now.month - 6 else now.year
            date = datetime(year, month, day, tzinfo=TZ)
        except (TypeError, ValueError):
            continue
        days.append(
            ForecastDay(
                date=date,
                label=_str(item.get("label")),
                icon=_str(item.get("icon")),
                weather=_str(item.get("weather")),
                temperature_min=_float(item.get("min")),
                temperature_max=_float(item.get("max")),
                precipitation=_float(item.get("precipitation")),
                precipitation_probability=_float(item.get("pop")),
                summary=_str(item.get("summary")),
            )
        )

    url = _str(data.get("url"))
    if url:
        url = url.split("?", 1)[0]
    return Forecast(place=place, now=_conditions(data.get("now")), hours=hours, days=days, url=url)


class MetnetClient:
    """Async client. Pass in a shared aiohttp session.

    With a ``limiter`` every request waits for its turn; without one the
    request is sent at once (use only for rare, user-triggered calls).
    """

    def __init__(
        self, session: aiohttp.ClientSession, limiter: RateLimiter | None = None
    ) -> None:
        self._session = session
        self._limiter = limiter

    async def _get(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        if self._limiter is not None:
            await self._limiter.wait()
        try:
            async with self._session.get(
                f"{BASE_URL}/{endpoint}",
                params=params,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                timeout=TIMEOUT,
            ) as resp:
                if resp.status == 404:
                    raise MetnetNotFoundError(f"{endpoint}: not found ({params})")
                resp.raise_for_status()
                data = await resp.json(content_type=None)
        except aiohttp.ClientResponseError as err:
            raise MetnetConnectionError(f"HTTP {err.status} for {endpoint}") from err
        except (aiohttp.ClientError, TimeoutError) as err:
            raise MetnetConnectionError(f"Error fetching {endpoint}: {err}") from err
        except ValueError as err:
            raise MetnetResponseError(f"{endpoint}: invalid JSON") from err
        if not isinstance(data, dict):
            raise MetnetResponseError(f"{endpoint}: unexpected response")
        return data

    async def async_search_places(self, query: str) -> list[Place]:
        """Search settlements by name."""
        data = await self._get("telepulesek", {"q": query})
        return [Place.from_api(p) for p in data.get("places", [])]

    async def async_nearest_places(self, latitude: float, longitude: float) -> list[Place]:
        """Settlement(s) nearest to a coordinate."""
        data = await self._get(
            "telepulesek", {"lat": round(latitude, 4), "lon": round(longitude, 4)}
        )
        return [Place.from_api(p) for p in data.get("places", [])]

    async def async_get_current(self, latitude: float, longitude: float) -> Current:
        """Current weather of a place and its nearest station's measurement."""
        data = await self._get("most", {"lat": round(latitude, 4), "lon": round(longitude, 4)})
        return parse_current(data)

    async def async_get_forecast(self, latitude: float, longitude: float) -> Forecast:
        """Computer forecast of a place: 3-hourly for about a day, then daily."""
        data = await self._get(
            "szamitogepes", {"lat": round(latitude, 4), "lon": round(longitude, 4)}
        )
        return parse_forecast(data)
