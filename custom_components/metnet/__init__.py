"""The MetNet.hu integration."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import DOMAIN
from .coordinator import (
    MetnetConfigEntry,
    MetnetCoordinator,
    MetnetData,
    MetnetForecastCoordinator,
)

PLATFORMS = [Platform.SENSOR, Platform.WEATHER]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

CARD_URL = "/metnet/metnet-card.js"
CARD_PATH = Path(__file__).parent / "frontend" / "metnet-card.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the MetNet dashboard card and load it on every dashboard."""
    integration = await async_get_integration(hass, DOMAIN)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(CARD_PATH), cache_headers=False)]
    )
    add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: MetnetConfigEntry) -> bool:
    """Set up one place from a config entry."""
    data = MetnetData(
        current=MetnetCoordinator(hass, entry),
        forecast=MetnetForecastCoordinator(hass, entry),
    )
    entry.runtime_data = data
    # Do not block setup on the first fetch: the shared rate limiter may hold
    # it back for up to a minute per configured place. Entities stay
    # unavailable until the first answer arrives.
    entry.async_create_background_task(
        hass, data.current.async_refresh(), f"metnet first refresh {entry.title}"
    )
    entry.async_create_background_task(
        hass, data.forecast.async_refresh(), f"metnet first forecast {entry.title}"
    )
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_reload(hass: HomeAssistant, entry: MetnetConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: MetnetConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
