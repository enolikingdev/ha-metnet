"""Data update coordinators for one place: current reading and forecast."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import Current, Forecast, MetnetClient, MetnetError, RateLimiter
from .const import (
    CONF_PLACE,
    CONF_SCAN_INTERVAL,
    DATA_LIMITER,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    FORECAST_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class MetnetData:
    """Runtime data of one config entry."""

    current: MetnetCoordinator
    forecast: MetnetForecastCoordinator


type MetnetConfigEntry = ConfigEntry[MetnetData]


class MetnetCoordinator(DataUpdateCoordinator[Current]):
    """Polls the /most endpoint for one place."""

    config_entry: MetnetConfigEntry

    def __init__(self, hass: HomeAssistant, entry: MetnetConfigEntry) -> None:
        minutes = entry.options.get(CONF_SCAN_INTERVAL)
        interval = timedelta(minutes=minutes) if minutes else DEFAULT_SCAN_INTERVAL
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.data[CONF_PLACE]}",
            update_interval=interval,
        )
        self.latitude: float = entry.data[CONF_LATITUDE]
        self.longitude: float = entry.data[CONF_LONGITUDE]
        self.client = MetnetClient(async_get_clientsession(hass), get_limiter(hass))

    async def _async_update_data(self) -> Current:
        try:
            return await self.client.async_get_current(self.latitude, self.longitude)
        except MetnetError as err:
            raise UpdateFailed(str(err)) from err


class MetnetForecastCoordinator(DataUpdateCoordinator[Forecast]):
    """Polls the /szamitogepes (computer forecast) endpoint for one place.

    The forecast changes a few times a day, so it is fetched far less often
    than the current reading; it shares the same rate limiter.
    """

    config_entry: MetnetConfigEntry

    def __init__(self, hass: HomeAssistant, entry: MetnetConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.data[CONF_PLACE]}_forecast",
            update_interval=FORECAST_SCAN_INTERVAL,
        )
        self.latitude: float = entry.data[CONF_LATITUDE]
        self.longitude: float = entry.data[CONF_LONGITUDE]
        self.client = MetnetClient(async_get_clientsession(hass), get_limiter(hass))

    async def _async_update_data(self) -> Forecast:
        try:
            return await self.client.async_get_forecast(self.latitude, self.longitude)
        except MetnetError as err:
            raise UpdateFailed(str(err)) from err


def get_limiter(hass: HomeAssistant) -> RateLimiter:
    """One rate limiter for every configured place."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if DATA_LIMITER not in domain_data:
        domain_data[DATA_LIMITER] = RateLimiter()
    return domain_data[DATA_LIMITER]
