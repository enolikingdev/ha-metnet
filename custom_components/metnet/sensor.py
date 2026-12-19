"""Sensors: measurements of the MetNet station nearest to a settlement."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    UnitOfLength,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import ATTRIBUTION_URL, StationReading
from .const import ATTRIBUTION, CONF_PLACE, CONF_REGION, DOMAIN
from .coordinator import MetnetConfigEntry, MetnetCoordinator


@dataclass(frozen=True, kw_only=True)
class MetnetSensorDescription(SensorEntityDescription):
    value_fn: Callable[[StationReading], float | str | datetime | None]


SENSORS: tuple[MetnetSensorDescription, ...] = (
    MetnetSensorDescription(
        key="temperature",
        translation_key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda s: s.temperature,
    ),
    MetnetSensorDescription(
        key="humidity",
        translation_key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=lambda s: s.humidity,
    ),
    MetnetSensorDescription(
        key="wind_speed",
        translation_key="wind_speed",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        suggested_display_precision=0,
        value_fn=lambda s: s.wind_speed,
    ),
    MetnetSensorDescription(
        key="pressure",
        translation_key="pressure",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.HPA,
        suggested_display_precision=1,
        value_fn=lambda s: s.pressure,
    ),
    MetnetSensorDescription(
        key="last_update",
        translation_key="last_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda s: s.time,
    ),
    MetnetSensorDescription(
        key="station",
        translation_key="station",
        value_fn=lambda s: s.name,
    ),
    MetnetSensorDescription(
        key="station_distance",
        translation_key="station_distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda s: s.distance,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MetnetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.current
    async_add_entities(MetnetSensor(coordinator, description) for description in SENSORS)


class MetnetSensor(CoordinatorEntity[MetnetCoordinator], SensorEntity):
    """One measurement of the station nearest to a settlement."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    entity_description: MetnetSensorDescription

    def __init__(self, coordinator: MetnetCoordinator, description: MetnetSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.unique_id}_{description.key}"
        place = entry.data[CONF_PLACE]
        region = entry.data.get(CONF_REGION)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id or entry.entry_id)},
            name=f"MetNet {place}",
            manufacturer="MetNet.hu",
            model=f"Legközelebbi automata állomás ({place}{', ' + region if region else ''})",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=ATTRIBUTION_URL,
        )

    @property
    def _station(self) -> StationReading | None:
        return self.coordinator.data.station if self.coordinator.data else None

    @property
    def available(self) -> bool:
        return super().available and self._station is not None

    @property
    def native_value(self) -> float | str | datetime | None:
        station = self._station
        return self.entity_description.value_fn(station) if station else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        station = self._station
        if station is None:
            return None
        return {
            "station": station.name,
            "station_distance_km": station.distance,
            "station_url": station.url,
            "source_url": ATTRIBUTION_URL,
        }
