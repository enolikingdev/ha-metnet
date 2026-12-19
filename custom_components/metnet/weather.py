"""Weather entity: MetNet computer forecast plus the nearest station's reading."""

from __future__ import annotations

import re
from typing import Any

from homeassistant.components.weather import (
    ATTR_CONDITION_CLEAR_NIGHT,
    ATTR_CONDITION_CLOUDY,
    ATTR_CONDITION_FOG,
    ATTR_CONDITION_LIGHTNING_RAINY,
    ATTR_CONDITION_PARTLYCLOUDY,
    ATTR_CONDITION_POURING,
    ATTR_CONDITION_RAINY,
    ATTR_CONDITION_SNOWY,
    ATTR_CONDITION_SNOWY_RAINY,
    ATTR_CONDITION_SUNNY,
    ATTR_CONDITION_WINDY,
    Forecast,
    SingleCoordinatorWeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.const import (
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import Conditions, StationReading
from .const import ATTRIBUTION, DOMAIN
from .coordinator import MetnetConfigEntry, MetnetCoordinator, MetnetForecastCoordinator

# MetNet describes the weather in Hungarian ("Borult", "Kisebb eső", ...).
# Its icon codes are not documented, so the condition is taken from the text.
# First match wins, so the more specific phrases come first.
_CONDITIONS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.IGNORECASE), condition)
    for pattern, condition in (
        (r"zivatar", ATTR_CONDITION_LIGHTNING_RAINY),
        (r"havas eső|ónos", ATTR_CONDITION_SNOWY_RAINY),
        (r"\bhó|havazás", ATTR_CONDITION_SNOWY),
        (r"felhőszakadás|heves", ATTR_CONDITION_POURING),
        (r"eső|zápor|szitál", ATTR_CONDITION_RAINY),
        (r"köd", ATTR_CONDITION_FOG),
        (r"erősen felhős|borult", ATTR_CONDITION_CLOUDY),
        (r"felhős|fátyolfelh", ATTR_CONDITION_PARTLYCLOUDY),
        (r"derült|napos|tiszta", ATTR_CONDITION_SUNNY),
        (r"szél|viharos", ATTR_CONDITION_WINDY),
    )
)


def metnet_condition(weather: str | None, icon: str | None) -> str | None:
    """Home Assistant condition for a MetNet weather description."""
    if not weather:
        return None
    for pattern, condition in _CONDITIONS:
        if pattern.search(weather):
            # Night icons carry an "_e" suffix (e.g. "02_e" in the evening).
            if condition == ATTR_CONDITION_SUNNY and icon and icon.endswith("_e"):
                return ATTR_CONDITION_CLEAR_NIGHT
            return condition
    return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MetnetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    data = entry.runtime_data
    async_add_entities([MetnetWeather(data.current, data.forecast)])


class MetnetWeather(SingleCoordinatorWeatherEntity[MetnetCoordinator]):
    """Current weather and forecast of one settlement.

    Temperature, humidity, pressure and wind come from the nearest station's
    measurement when it reports them, otherwise from MetNet's model ("now").
    The condition, feels-like temperature and gusts always come from the model.
    """

    _attr_has_entity_name = True
    _attr_name = None
    _attr_attribution = ATTRIBUTION
    _unrecorded_attributes = frozenset({"forecast_summary", "forecast_url"})
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_wind_speed_unit = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_HOURLY | WeatherEntityFeature.FORECAST_DAILY
    )

    def __init__(
        self, coordinator: MetnetCoordinator, forecast: MetnetForecastCoordinator
    ) -> None:
        super().__init__(coordinator)
        self._forecast = forecast
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.unique_id}_weather"
        # Same device as the sensors (they register its name and model).
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id or entry.entry_id)}
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._forecast.async_add_listener(self._handle_forecast_update))

    @callback
    def _handle_forecast_update(self) -> None:
        self.async_write_ha_state()
        self.hass.async_create_task(self.async_update_listeners(("daily", "hourly")))

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data is not None

    @property
    def _station(self) -> StationReading | None:
        return self.coordinator.data.station if self.coordinator.data else None

    @property
    def _now(self) -> Conditions | None:
        return self.coordinator.data.now if self.coordinator.data else None

    def _measured(self, station_attr: str, now_attr: str) -> float | None:
        if (st := self._station) is not None and (v := getattr(st, station_attr)) is not None:
            return v
        return getattr(self._now, now_attr) if self._now else None

    @property
    def condition(self) -> str | None:
        now = self._now
        return metnet_condition(now.weather, now.icon) if now else None

    @property
    def native_temperature(self) -> float | None:
        return self._measured("temperature", "temperature")

    @property
    def humidity(self) -> float | None:
        return self._measured("humidity", "humidity")

    @property
    def native_pressure(self) -> float | None:
        st = self._station
        return st.pressure if st else None

    @property
    def native_wind_speed(self) -> float | None:
        return self._measured("wind_speed", "wind_speed")

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """MetNet's written daily summaries (Hungarian), e.g. for a markdown card."""
        if not (fc := self._forecast.data) or not fc.days:
            return None
        return {
            "forecast_summary": [
                {"date": d.date.date().isoformat(), "label": d.label, "summary": d.summary}
                for d in fc.days
            ],
            "forecast_url": fc.url,
        }

    @property
    def native_apparent_temperature(self) -> float | None:
        return self._now.feels_like if self._now else None

    @property
    def native_wind_gust_speed(self) -> float | None:
        return self._now.wind_gust if self._now else None

    @property
    def wind_bearing(self) -> float | None:
        return self._now.wind_bearing if self._now else None

    @callback
    def _async_forecast_hourly(self) -> list[Forecast] | None:
        if not (fc := self._forecast.data):
            return None
        return [
            Forecast(
                datetime=h.time.isoformat(),
                condition=metnet_condition(h.weather, h.icon),
                native_temperature=h.temperature,
                native_precipitation=h.precipitation,
                precipitation_probability=h.precipitation_probability,
                native_wind_speed=h.wind_speed,
                wind_bearing=h.wind_bearing,
            )
            for h in fc.hours
        ]

    @callback
    def _async_forecast_daily(self) -> list[Forecast] | None:
        if not (fc := self._forecast.data):
            return None
        return [
            Forecast(
                datetime=d.date.isoformat(),
                condition=metnet_condition(d.weather, d.icon),
                native_temperature=d.temperature_max,
                native_templow=d.temperature_min,
                native_precipitation=d.precipitation,
                precipitation_probability=d.precipitation_probability,
            )
            for d in fc.days
        ]
