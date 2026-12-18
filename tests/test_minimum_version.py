"""Exercise the MetNet config flow and sensor platform in the official HA image."""

import unittest
from unittest.mock import patch

from homeassistant import bootstrap, loader
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

PLACE = {"name": "Eger", "region": "HE", "latitude": 47.9, "longitude": 20.38}
READING = {
    "place": PLACE,
    "station": {
        "name": "Eger",
        "temperature": 8.1,
        "humidity": 70,
        "wind": 8,
        "pressure": None,
        "distance": 0.6,
        "time": "2025-01-01T14:00:00+01:00",
    },
}


class TestMinimumVersion(unittest.IsolatedAsyncioTestCase):
    async def test_configure_and_load_sensors(self):
        hass = HomeAssistant("/config")
        loader.async_setup(hass)
        self.addAsyncCleanup(hass.async_stop, force=True)
        self.assertIsNotNone(await bootstrap.async_from_config_dict({}, hass))

        flow = hass.config_entries.flow
        result = await flow.async_init("metnet", context={"source": SOURCE_USER})
        with patch(
            "custom_components.metnet.api.MetnetClient._get",
            side_effect=[{"places": [PLACE]}, READING, READING],
        ):
            result = await flow.async_configure(result["flow_id"], {"query": "Eger"})
            self.assertEqual(result["step_id"], "confirm")
            result = await flow.async_configure(result["flow_id"], {})
            self.assertEqual(result["type"], FlowResultType.CREATE_ENTRY)
            await hass.async_block_till_done()

        entry = result["result"]
        entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        self.assertEqual(len(entities), 7)
        sensors = {entity.translation_key: entity for entity in entities}
        self.assertTrue(sensors["station_distance"].disabled)
        self.assertEqual(hass.states.get(sensors["temperature"].entity_id).state, "8.1")
        self.assertEqual(hass.states.get(sensors["pressure"].entity_id).state, "unknown")
        self.assertTrue(await hass.config_entries.async_unload(entry.entry_id))
