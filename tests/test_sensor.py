"""Tests for sensor entity platform (sensor.py)."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from typing import ClassVar
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiorainpoint import (
    BATTERY_FLAG_STATES,
    SINGLE_OUTLET_GALLONS_PER_COUNT,
    RainPointApiError,
    battery_flag_state,
    decode_generic,
    decode_htv213frf_valve,
    models,
)
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfTime
from homeassistant.helpers.entity import EntityCategory

from custom_components.rainpoint import (
    _drop_removed_bookkeeping,
    _resolve_doomed_rows,
    binary_sensor as binary_sensor_module,
    coordinator as coord_module,
    generic_control as generic_control_module,
    generic_entities as generic_entities_module,
)
from custom_components.rainpoint.binary_sensor import RainPointBatteryLowBinarySensor
from custom_components.rainpoint.const import (
    CONF_GENERIC_ENTITIES_ENABLED,
    CONF_HIDS,
    DOMAIN,
    GENERIC_UNIQUE_ID_MARKER,
)
from custom_components.rainpoint.coordinator import (
    DECODE_ERROR_DATA_TYPE,
    SILENT_DATA_TYPE,
    SILENT_DEBOUNCE_POLLS,
    RainPointCoordinator,
)
from custom_components.rainpoint.entity import LateEntityAdder, late_adders, register_late_adder
from custom_components.rainpoint.sensor import (
    DisplayHubReadingSensor,
    RainPointBatteryStateSensor,
    RainPointCatalogReadingsSensor,
    RainPointCO2HighSensor,
    RainPointCO2HumiditySensor,
    RainPointCO2LowSensor,
    RainPointCO2Sensor,
    RainPointCO2TempSensor,
    RainPointFirmwareVersionSensor,
    RainPointFlowCurrentDurationSensor,
    RainPointFlowCurrentUsedSensor,
    RainPointFlowLastUsedDurationSensor,
    RainPointFlowLastUsedSensor,
    RainPointFlowRateSensor,
    RainPointFlowTotalSensor,
    RainPointFlowTotalTodaySensor,
    RainPointHicCurrentStationSensor,
    RainPointHicProgramStationsCompletedSensor,
    RainPointHicProgramStationsSensor,
    RainPointHicRunDurationSensor,
    RainPointHicRunEndsAtSensor,
    RainPointIlluminanceSensor,
    RainPointLastUpdatedSensor,
    RainPointMoisturePercentSensor,
    RainPointNotReportingSensor,
    RainPointPoolCurrentTempSensor,
    RainPointPoolPlusAmbientCurrentTempSensor,
    RainPointPoolPlusAmbientHighTempSensor,
    RainPointPoolPlusAmbientLowTempSensor,
    RainPointPoolPlusHumidityCurrentSensor,
    RainPointPoolPlusHumidityHighSensor,
    RainPointPoolPlusHumidityLowSensor,
    RainPointPoolPlusPoolCurrentTempSensor,
    RainPointPoolPlusPoolHighTempSensor,
    RainPointPoolPlusPoolLowTempSensor,
    RainPointRainSensor,
    RainPointRawPayloadSensor,
    RainPointRSSISensor,
    RainPointTemperatureSensor,
    RainPointTempHumCurrentSensor,
    RainPointTempHumHighSensor,
    RainPointTempHumHumidityCurrentSensor,
    RainPointTempHumHumidityHighSensor,
    RainPointTempHumHumidityLowSensor,
    RainPointTempHumLowSensor,
    RainPointUnknownSensor,
    RainPointZoneRunDurationSensor,
    RainPointZoneStateSensor,
    RainPointZoneWaterUsageSensor,
    _build_battery_state_entities,
    _create_hub_entities,
    _create_sensor_entities,
    _factory_for,
    _LateSensorEntityAdder,
    _make_co2_entities,
    _make_diagnostic_entities,
    _make_display_hub_entities,
    _make_flowmeter_entities,
    _make_hcs_moisture_only_entities,
    _make_hcs_multisensor_entities,
    _make_moisture_full_entities,
    _make_moisture_simple_entities,
    _make_pool_entities,
    _make_pool_plus_entities,
    _make_rain_entities,
    _make_temphum_entities,
    _make_unknown_entities,
    _render_station_list,
    _slugify,
    async_setup_entry,
)
from tests.helpers import (
    decode_hic801w_as_stored,
    make_coordinator_data,
    make_hub_info,
    make_sensor_entry,
    make_silent_wrapper_hub_record,
    platform_with_hub,
    registered_parent_id,
)
from tests.payload_samples import (
    HWS019WRF_V2_PAYLOAD,
    SAMPLE_HIC801W_IDLE_PAYLOAD,
    SAMPLE_HIC801W_REPORTER_FRAMES,
    SAMPLE_HIC801W_SECOND_UNIT_FRAMES,
    SAMPLE_HIC801W_STATION3_PAYLOAD,
    SAMPLE_HTV113_IDLE_PAYLOAD,
    SAMPLE_HTV245_ASCII_PAYLOAD,
    SAMPLE_HTV245_FULL_IDLE_PAYLOAD,
    SAMPLE_HTV245_FULL_ZONE2_ACTIVE_PAYLOAD,
    SAMPLE_HTV245_TLV_PAYLOAD,
    SAMPLE_HTV345_TLV_PAYLOAD,
    SAMPLE_HTV405_TLV_PAYLOAD,
    SAMPLE_HTV445_TLV_PAYLOAD,
)

# ---------------------------------------------------------------------------
# _slugify helper
# ---------------------------------------------------------------------------


class TestSlugify:
    """Tests for the _slugify helper."""

    def test_slugify_basic(self):
        """Slugify basic."""
        assert _slugify("Hello World") == "hello_world"

    def test_slugify_special_chars(self):
        """Slugify special chars."""
        assert _slugify("Sensor #1 (test)") == "sensor_1_test"

    def test_slugify_multiple_underscores(self):
        """Slugify multiple underscores."""
        assert _slugify("a---b___c") == "a_b_c"

    def test_slugify_leading_trailing(self):
        """Slugify leading trailing."""
        assert _slugify("__hello__") == "hello"

    def test_slugify_already_clean(self):
        """Slugify already clean."""
        assert _slugify("hello_world") == "hello_world"


# ---------------------------------------------------------------------------
# async_setup_entry dispatch tests
# ---------------------------------------------------------------------------


def _make_mock_coordinator(data):
    """Make mock coordinator helper."""
    mock = MagicMock()
    mock.data = data
    return mock


def _make_hass(coordinator):
    """Make hass helper."""
    hass = MagicMock()
    entry = MagicMock()
    entry.entry_id = "test_entry"
    # Without this, entry.options.get(...) on a bare MagicMock returns a
    # truthy mock, silently running every dispatch test with the generic
    # sensor path enabled.
    entry.options = {}
    hass.data = {DOMAIN: {"test_entry": {"coordinator": coordinator}}}
    return hass, entry


class TestAsyncSetupEntryDispatch:
    """Tests for async_setup_entry entity creation dispatch logic."""

    @pytest.mark.asyncio
    async def test_setup_entry_moisture_simple_creates_correct_entities(self):
        """models.HCS026FRF -> 1 moisture + 4 diagnostic = 5 entities + raw payload = 6 total."""
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=models.HCS026FRF,
            sub_name="Soil 1",
            data={"type": "moisture_simple", "moisture_percent": 50, "rssi_dbm": -80, "battery_percent": 75},
        )
        coordinator = _make_mock_coordinator(
            make_coordinator_data(
                sensors={sensor_key: sensor_info},
            )
        )
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        # 1 moisture + 3 diagnostics (RSSI, firmware, last_updated) + 1 raw payload + 1 catalog coverage = 6
        assert async_add_entities.called
        assert len(captured) == 6

    @pytest.mark.asyncio
    async def test_setup_entry_moisture_full_creates_correct_entities(self):
        """models.HCS021FRF -> 3 reading sensors + 3 diagnostic + 1 raw payload = 7."""
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=models.HCS021FRF,
            sub_name="Soil Full",
            data={
                "type": "moisture_full",
                "moisture_percent": 42,
                "temperature_c": 20.5,
                "illuminance_lux": 1000,
                "rssi_dbm": -75,
                "battery_percent": 80,
            },
        )
        coordinator = _make_mock_coordinator(
            make_coordinator_data(
                sensors={sensor_key: sensor_info},
            )
        )
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        # 3 reading (moisture, temp, lux) + 3 diagnostics + 1 raw payload + 1 catalog coverage = 8
        assert len(captured) == 8

    @pytest.mark.asyncio
    async def test_setup_entry_rain_creates_4_rain_sensors(self):
        """models.HCS012ARF -> 4 rain sensors + 1 raw payload + 1 catalog coverage = 6."""
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=models.HCS012ARF,
            sub_name="Rain Gauge",
            data={
                "type": "rain",
                "rain_last_hour_mm": 0.5,
                "rain_last_24h_mm": 18.7,
                "rain_last_7d_mm": 42.0,
                "rain_total_mm": 100.0,
            },
        )
        coordinator = _make_mock_coordinator(
            make_coordinator_data(
                sensors={sensor_key: sensor_info},
            )
        )
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        # 4 rain sensors + 1 raw payload + 1 catalog coverage = 6
        assert len(captured) == 6
        rain_sensors = [e for e in captured if isinstance(e, RainPointRainSensor)]
        assert len(rain_sensors) == 4

    @pytest.mark.asyncio
    async def test_setup_entry_display_hub_creates_reading_sensors(self):
        """models.HWS019WRF_V2 -> 3 reading sensors (from readings dict) + 1 raw payload = 4."""
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=models.HWS019WRF_V2,
            sub_name="Display Hub",
            data={
                "type": "display_hub",
                "readings": {"temp": "707", "humidity": "42", "P": "9709"},
            },
        )
        coordinator = _make_mock_coordinator(
            make_coordinator_data(
                sensors={sensor_key: sensor_info},
            )
        )
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        # 3 reading sensors + 1 raw payload + 1 catalog coverage = 5
        assert len(captured) == 5
        display_sensors = [e for e in captured if isinstance(e, DisplayHubReadingSensor)]
        assert len(display_sensors) == 3

    @pytest.mark.asyncio
    async def test_setup_entry_hub_sensors_created(self):
        """Hub list -> 4 hub sensors (DeviceID, Firmware, MAC, RSSI) per hub."""
        from custom_components.rainpoint.hub_entities import (
            RainPointHubDeviceIDSensor,
            RainPointHubFirmwareSensor,
            RainPointHubMACSensor,
            RainPointHubRSSISensor,
        )

        hub = make_hub_info(hid=100)
        coordinator = _make_mock_coordinator(
            make_coordinator_data(
                hubs=[hub],
                sensors={},
            )
        )
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        assert len(captured) == 4
        types = {type(e) for e in captured}
        assert RainPointHubDeviceIDSensor in types
        assert RainPointHubFirmwareSensor in types
        assert RainPointHubMACSensor in types
        assert RainPointHubRSSISensor in types
        # The real coordinator, not a stand-in, reaches every hub entity.
        assert all(e.coordinator is coordinator for e in captured)

    @pytest.mark.asyncio
    async def test_bluetooth_wrapper_does_not_displace_the_real_hub(self):
        """Two top-level records in one home must not collapse onto each other.

        Pairing a Bluetooth valve makes getDeviceByHid return a second parent
        record under the same hid whose identity fields are all empty strings.
        Keying the hub map by hid collapsed the two and let the wrapper win, so
        the real hub's page showed no name and fell back to the home id for its
        device id. Only the real hub may produce hub entities.
        """
        from custom_components.rainpoint.hub_entities import RainPointHubDeviceIDSensor

        real_hub = {
            "hid": 100001,
            "mid": 300011,
            "name": "Hub",
            "did": "10000102",
            "mac": "A0:B0:C0:D0:00:03",
            "model": "HWG023WBRF-V2",
            "productKey": "FakePrdKy9Z",
            "softVer": "1.1.1041",
        }
        wrapper = {
            "hid": 100001,
            "mid": 300012,
            "name": "",
            "did": "",
            "mac": "",
            "model": "",
            "productKey": "",
            "softVer": "",
        }
        # Wrapper last, which is the order that used to overwrite the real hub.
        coordinator = _make_mock_coordinator(make_coordinator_data(hubs=[real_hub, wrapper], sensors={}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        # One hub's worth of entities, not two and not the wrapper's.
        assert len(captured) == 4
        device_id = next(e for e in captured if isinstance(e, RainPointHubDeviceIDSensor))
        assert device_id.native_value == "10000102"
        assert device_id._attr_name == "Device ID"
        assert device_id.device_info["name"] == "Hub"

    @pytest.mark.asyncio
    async def test_setup_entry_adds_push_last_message_sensor_when_push_enabled(self):
        """When push is enabled (mqtt_client present), one last-message entity is added per hub."""
        from custom_components.rainpoint.hub_entities import RainPointPushLastMessageSensor

        hub = make_hub_info(hid=100)
        coordinator = _make_mock_coordinator(make_coordinator_data(hubs=[hub], sensors={}))
        hass, entry = _make_hass(coordinator)
        mqtt_client = MagicMock()
        hass.data[DOMAIN]["test_entry"]["mqtt_client"] = mqtt_client
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        last_message = [e for e in captured if isinstance(e, RainPointPushLastMessageSensor)]
        assert len(last_message) == 1
        # The real client, not a stand-in, reaches the entity.
        assert last_message[0]._mqtt_client is mqtt_client

    @pytest.mark.asyncio
    async def test_setup_entry_unknown_model_creates_no_reading_entities(self):
        """Unknown model does not create reading entities, only raw payload."""
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model="UNKNOWN_XYZ",
            sub_name="Mystery Sensor",
            data={"type": "other"},
        )
        coordinator = _make_mock_coordinator(
            make_coordinator_data(
                sensors={sensor_key: sensor_info},
            )
        )
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        # Only raw payload sensor created (unknown model, data type != "unknown")
        assert len(captured) == 1

    @pytest.mark.asyncio
    async def test_setup_entry_no_entities_skips_add_call(self):
        """Empty data -> no add_entities call."""
        coordinator = _make_mock_coordinator(make_coordinator_data(hubs=[], sensors={}))
        hass, entry = _make_hass(coordinator)
        async_add_entities = MagicMock()

        await async_setup_entry(hass, entry, async_add_entities)

        assert not async_add_entities.called

    @pytest.mark.asyncio
    async def test_a_snapshot_missing_hubs_and_sensors_keys_entirely_degrades_to_empty(self):
        """ "hubs" and "sensors" default to a list/dict, not None: coordinator.data
        is a real dict that always carries both keys, but the default is what a
        malformed or partial snapshot falls back to, and a None default would
        crash the very next .items()/.values() call instead of finding nothing."""
        coordinator = _make_mock_coordinator({"status": {}})
        hass, entry = _make_hass(coordinator)
        async_add_entities = MagicMock()

        await async_setup_entry(hass, entry, async_add_entities)

        assert not async_add_entities.called

    @pytest.mark.asyncio
    async def test_setup_entry_multiple_sensors(self):
        """Multiple sensors each dispatch correctly."""
        sensors = {
            "100_200_1": make_sensor_entry(
                hid=100,
                mid=200,
                addr=1,
                model=models.HCS026FRF,
                data={"type": "moisture_simple", "moisture_percent": 50, "rssi_dbm": -80, "battery_percent": 75},
            ),
            "100_200_2": make_sensor_entry(
                hid=100,
                mid=200,
                addr=2,
                model=models.HCS012ARF,
                data={"type": "rain", "rain_last_hour_mm": 0, "rain_last_24h_mm": 0, "rain_last_7d_mm": 0, "rain_total_mm": 0},
            ),
        }
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors=sensors))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        # sensor 1: 6 entities; sensor 2: 6 entities = 12 total
        assert len(captured) == 12


# ---------------------------------------------------------------------------
# Representative sensor class unit tests
# ---------------------------------------------------------------------------


def _make_sensor_base(sensor_cls, sensor_key, data, sensor_info_overrides=None, extra_attrs=None):
    """Create a sensor instance via __new__ with mock coordinator."""
    info = {
        "hid": 100,
        "mid": 200,
        "addr": 1,
        "sub_name": "Test Sensor",
        "model": "HCS026FRF",
        "firmware_version": "1.0.0",
        "raw_status": {"value": "test", "time": 1700000000000},
    }
    if sensor_info_overrides:
        info.update(sensor_info_overrides)

    mock_coordinator = MagicMock()
    mock_coordinator.data = {
        "sensors": {
            sensor_key: {
                **info,
                "data": data,
            }
        }
    }

    sensor = sensor_cls.__new__(sensor_cls)
    sensor.coordinator = mock_coordinator
    sensor._sensor_key = sensor_key
    sensor._sensor_info = info
    sensor._base_slug = "100_200_1"
    if extra_attrs:
        for k, v in extra_attrs.items():
            setattr(sensor, k, v)
    return sensor


class TestMoisturePercentSensor:
    """Tests for RainPointMoisturePercentSensor."""

    def _make(self, moisture_percent=42, simple=True):
        """Make helper."""
        sensor = _make_sensor_base(
            RainPointMoisturePercentSensor,
            "100_200_1",
            {"type": "moisture_simple", "moisture_percent": moisture_percent, "rssi_dbm": -80, "battery_percent": 75},
        )
        sensor._simple = simple
        sensor._attr_unique_id = "rainpoint_100_200_1_moisture_percent"
        sensor._attr_name = "Moisture Percent"
        return sensor

    def test_moisture_sensor_native_value(self):
        """Moisture sensor native value."""
        sensor = self._make(moisture_percent=42)
        assert sensor.native_value == 42

    def test_moisture_sensor_unique_id(self):
        """Moisture sensor unique id."""
        sensor = self._make()
        assert "moisture" in sensor._attr_unique_id

    def test_moisture_sensor_native_value_none_when_no_data(self):
        """Moisture sensor native value none when no data."""
        sensor = _make_sensor_base(
            RainPointMoisturePercentSensor,
            "100_200_1",
            None,
        )
        sensor._simple = True
        sensor._attr_unique_id = "rainpoint_100_200_1_moisture_percent"
        sensor._attr_name = "Moisture Percent"
        assert sensor.native_value is None

    def test_moisture_sensor_available_with_data(self):
        """Moisture sensor available with data."""
        sensor = self._make()
        assert sensor.available is True

    def test_moisture_sensor_device_info_manufacturer(self):
        """Moisture sensor device info manufacturer."""
        sensor = self._make()
        assert sensor.device_info["manufacturer"] == "RainPoint"


class TestSensorPlatformToleranceOfHubConnectivity:
    """A hub_connectivity record's presence, absence, or disconnected state
    never changes a sensor's own reading or availability; only the
    hub_connected attribute this platform's shared extra_state_attributes
    already merges in changes.
    """

    def _moisture_sensor(self, hub_connectivity=None):
        sensor = _make_sensor_base(
            RainPointMoisturePercentSensor,
            "100_200_1",
            {"type": "moisture_simple", "moisture_percent": 42, "rssi_dbm": -80, "battery_percent": 75},
        )
        sensor._simple = True
        sensor._attr_unique_id = "rainpoint_100_200_1_moisture_percent"
        sensor._attr_name = "Moisture Percent"
        if hub_connectivity is not None:
            sensor.coordinator.data["hub_connectivity"] = hub_connectivity
        return sensor

    def test_reading_and_availability_unaffected_by_a_disconnected_hub(self):
        """A stale-but-present reading keeps reporting exactly as before an outage."""
        sensor = self._moisture_sensor(hub_connectivity={200: {"state": "disconnected", "changed_at": None, "state_raw": None}})
        assert sensor.native_value == 42
        assert sensor.available is True

    def test_extra_state_attributes_carries_hub_connected_false_when_disconnected(self):
        sensor = self._moisture_sensor(hub_connectivity={200: {"state": "disconnected", "changed_at": None, "state_raw": None}})
        assert sensor.extra_state_attributes["hub_connected"] is False

    def test_extra_state_attributes_tolerates_a_coordinator_snapshot_with_no_hub_connectivity_key(self):
        """No hub_connectivity key at all is what every pre-existing fake in this suite supplies."""
        sensor = self._moisture_sensor(hub_connectivity=None)
        assert "hub_connectivity" not in sensor.coordinator.data
        attrs = sensor.extra_state_attributes
        assert attrs["hub_connected"] is None
        assert sensor.native_value == 42

    def test_not_reporting_sensor_stays_available_on_a_disconnected_hub(self):
        """RainPointNotReportingSensor's own always-True override is unaffected."""
        sensor = _make_not_reporting_sensor({"type": SILENT_DATA_TYPE, "silent_state": "never_reported"})
        sensor.coordinator.data["hub_connectivity"] = {200: {"state": "disconnected", "changed_at": None, "state_raw": None}}
        assert sensor.available is True
        assert sensor.extra_state_attributes["hub_connected"] is False


class TestRainSensor:
    """Tests for RainPointRainSensor."""

    def _make(self, data_key="rain_last_24h_mm", rain_value=18.7):
        """Make helper."""
        sensor = _make_sensor_base(
            RainPointRainSensor,
            "100_200_1",
            {
                "type": "rain",
                "rain_last_hour_mm": 0.5,
                "rain_last_24h_mm": rain_value,
                "rain_last_7d_mm": 42.0,
                "rain_total_mm": 100.0,
            },
        )
        sensor._data_key = data_key
        sensor._attr_unique_id = f"rainpoint_100_200_1_{data_key}"
        sensor._attr_name = "Rain (Last 24 Hours)"
        return sensor

    def test_rain_sensor_native_value(self):
        """Rain sensor native value."""
        sensor = self._make(data_key="rain_last_24h_mm", rain_value=18.7)
        assert sensor.native_value == 18.7

    def test_rain_sensor_native_value_rounded(self):
        """Rain sensor native value rounded."""
        sensor = self._make(data_key="rain_last_24h_mm", rain_value=18.723)
        assert sensor.native_value == 18.7

    def test_rain_sensor_device_info(self):
        """Rain sensor device info."""
        sensor = self._make()
        assert sensor.device_info["manufacturer"] == "RainPoint"

    def test_rain_sensor_returns_none_when_no_data(self):
        """Rain sensor returns none when no data."""
        sensor = _make_sensor_base(RainPointRainSensor, "100_200_1", None)
        sensor._data_key = "rain_last_24h_mm"
        sensor._attr_unique_id = "rainpoint_100_200_1_rain_last_24h_mm"
        sensor._attr_name = "Rain"
        assert sensor.native_value is None

    def test_rain_sensor_last_hour(self):
        """Rain sensor last hour."""
        sensor = self._make(data_key="rain_last_hour_mm", rain_value=0.5)
        assert sensor.native_value == 0.5

    def test_rain_sensor_returns_none_when_key_value_is_none(self):
        """Data dict present but the specific data_key maps to None -> native_value is None."""
        sensor = _make_sensor_base(
            RainPointRainSensor,
            "100_200_1",
            {"type": "rain", "rain_last_24h_mm": None},
        )
        sensor._data_key = "rain_last_24h_mm"
        sensor._attr_unique_id = "rainpoint_100_200_1_rain_last_24h_mm"
        sensor._attr_name = "Rain (Last 24 Hours)"
        assert sensor.native_value is None

    def test_a_window_outside_the_map_falls_back_to_its_own_title_case(self):
        """window_map only covers the four canonical windows; __init__ still
        has to name any other window rather than defaulting to a missing name."""
        key = "100_200_1"
        info = make_sensor_entry(hid=100, mid=200, addr=1, model=models.HCS012ARF, data={"type": "rain"})
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={key: info}))

        sensor = RainPointRainSensor(coordinator, key, info, key, "rain_custom_mm", "rain custom window")

        assert sensor._attr_name == "Rain (Custom Window)"


class TestTemperatureSensor:
    """Tests for RainPointTemperatureSensor."""

    def _make(self, temperature_c=22.5):
        """Make helper."""
        sensor = _make_sensor_base(
            RainPointTemperatureSensor,
            "100_200_1",
            {"type": "moisture_full", "moisture_percent": 42, "temperature_c": temperature_c, "illuminance_lux": 1000},
        )
        sensor._attr_unique_id = "rainpoint_100_200_1_temperature"
        sensor._attr_name = "Temperature"
        return sensor

    def test_temperature_sensor_native_value(self):
        """Temperature sensor native value."""
        sensor = self._make(temperature_c=22.5)
        assert sensor.native_value == 22.5

    def test_temperature_sensor_native_value_rounded(self):
        """Temperature sensor native value rounded."""
        sensor = self._make(temperature_c=22.567)
        assert sensor.native_value == 22.6

    def test_temperature_sensor_none_when_missing(self):
        """Temperature sensor none when missing."""
        sensor = _make_sensor_base(
            RainPointTemperatureSensor,
            "100_200_1",
            {"type": "moisture_full", "moisture_percent": 42},
        )
        sensor._attr_unique_id = "rainpoint_100_200_1_temperature"
        sensor._attr_name = "Temperature"
        assert sensor.native_value is None

    def test_temperature_sensor_device_info(self):
        """Temperature sensor device info."""
        sensor = self._make()
        assert sensor.device_info["manufacturer"] == "RainPoint"


class TestDisplayHubReadingSensor:
    """Tests for DisplayHubReadingSensor."""

    def _make(self, reading_key="temp", readings=None):
        """Make helper."""
        if readings is None:
            readings = {"temp": "707", "humidity": "42", "P": "9709"}
        sensor = _make_sensor_base(
            DisplayHubReadingSensor,
            "100_200_1",
            {"type": "display_hub", "readings": readings},
        )
        sensor._reading_key = reading_key
        sensor._attr_unique_id = f"rainpoint_100_200_1_displayhub_{reading_key}"
        sensor._attr_name = str(reading_key)
        return sensor

    def test_display_hub_reading_sensor_returns_float_for_numeric(self):
        """Display hub reading sensor returns float for numeric."""
        sensor = self._make(reading_key="temp", readings={"temp": "707"})
        assert sensor.native_value == 707.0

    def test_display_hub_reading_sensor_returns_string_for_non_numeric(self):
        """Display hub reading sensor returns string for non numeric."""
        sensor = self._make(reading_key="status", readings={"status": "ok"})
        assert sensor.native_value == "ok"

    def test_display_hub_reading_sensor_none_when_no_data(self):
        """Display hub reading sensor none when no data."""
        sensor = _make_sensor_base(DisplayHubReadingSensor, "100_200_1", None)
        sensor._reading_key = "temp"
        sensor._attr_unique_id = "rainpoint_100_200_1_displayhub_temp"
        sensor._attr_name = "temp"
        assert sensor.native_value is None

    def test_display_hub_reading_sensor_unique_id(self):
        """Display hub reading sensor unique id."""
        sensor = self._make(reading_key="temp")
        assert "displayhub" in sensor._attr_unique_id
        assert "temp" in sensor._attr_unique_id


class TestIlluminanceSensor:
    """Tests for RainPointIlluminanceSensor."""

    def _make(self, illuminance_lux=1000):
        """Make helper."""
        sensor = _make_sensor_base(
            RainPointIlluminanceSensor,
            "100_200_1",
            {"type": "moisture_full", "moisture_percent": 42, "temperature_c": 20.0, "illuminance_lux": illuminance_lux},
        )
        sensor._attr_unique_id = "rainpoint_100_200_1_illuminance"
        sensor._attr_name = "Illuminance"
        return sensor

    def test_illuminance_sensor_native_value(self):
        """Illuminance sensor native value."""
        sensor = self._make(illuminance_lux=1500)
        assert sensor.native_value == 1500

    def test_illuminance_sensor_none_when_missing(self):
        """Illuminance sensor none when missing."""
        sensor = _make_sensor_base(
            RainPointIlluminanceSensor,
            "100_200_1",
            {"type": "moisture_full"},
        )
        sensor._attr_unique_id = "rainpoint_100_200_1_illuminance"
        sensor._attr_name = "Illuminance"
        assert sensor.native_value is None


_SENSOR_BASE_DATA = {"type": "moisture_simple", "moisture_percent": 50, "rssi_dbm": -80, "battery_percent": 75}
_SENSOR_BASE_SENTINEL = object()  # sentinel to distinguish "not passed" from None


class TestSensorBaseProperties:
    """Tests for RainPointSensorBase common properties."""

    def _make_base(self, data=_SENSOR_BASE_SENTINEL):
        """Make base helper."""
        if data is _SENSOR_BASE_SENTINEL:
            data = _SENSOR_BASE_DATA
        sensor = _make_sensor_base(
            RainPointMoisturePercentSensor,
            "100_200_1",
            data,
        )
        sensor._simple = True
        sensor._attr_unique_id = "rainpoint_100_200_1_moisture_percent"
        sensor._attr_name = "Moisture Percent"
        return sensor

    def test_available_true_with_data(self):
        """Available true with data."""
        sensor = self._make_base()
        assert sensor.available is True

    def test_available_false_with_none_data(self):
        """available returns False when sensor key is absent from coordinator sensors."""
        sensor = self._make_base()
        # Remove the sensor entry entirely so _sensor_data returns None
        sensor.coordinator.data["sensors"].clear()
        assert sensor.available is False

    def test_device_info_identifiers(self):
        """Device info identifiers."""
        sensor = self._make_base()
        identifiers = sensor.device_info["identifiers"]
        assert (DOMAIN, "100_200_1") in identifiers

    def test_device_info_carries_firmware_and_identity(self):
        """Firmware and a stable device id reach the sensor's device page."""
        sensor = self._make_base()
        info = sensor.device_info
        assert info["sw_version"] == "1.0.0"
        assert "serial_number" not in info

    async def test_device_info_links_to_the_hub(self, hass):
        """The device row links to the hub row by registry id."""
        sensor = self._make_base()
        sensor.platform, hub_id = platform_with_hub(hass)
        assert registered_parent_id(sensor.platform, sensor.device_info) == hub_id

    def test_extra_state_attributes_rssi(self):
        """Extra state attributes rssi."""
        sensor = self._make_base(data={"type": "moisture_simple", "moisture_percent": 50, "rssi_dbm": -80})
        attrs = sensor.extra_state_attributes
        assert attrs.get("rssi_dbm") == -80

    def test_extra_state_attributes_battery(self):
        """Extra state attributes battery."""
        sensor = self._make_base(data={"type": "moisture_simple", "moisture_percent": 50, "battery_percent": 75})
        attrs = sensor.extra_state_attributes
        assert attrs.get("battery_percent") == 75

    def test_extra_state_attributes_battery_flag_without_percent(self):
        """An uncorroborated flag is still surfaced when no percentage is derived."""
        sensor = self._make_base(data={"type": "x", "battery_flag": 3, "battery_percent": None})
        attrs = sensor.extra_state_attributes
        assert attrs.get("battery_flag") == 3
        assert "battery_percent" not in attrs

    def test_extra_state_attributes_report_time(self):
        """The device's own wall clock is surfaced when the frame carries it."""
        sensor = self._make_base(data={"type": "x", "report_time": "2026-07-29T12:19:33"})
        attrs = sensor.extra_state_attributes
        assert attrs.get("report_time") == "2026-07-29T12:19:33"

    def test_extra_state_attributes_server_timestamp_fallback(self):
        """server_timestamp is reported as device_timestamp when device_timestamp missing."""
        sensor = self._make_base(
            data={"type": "x", "server_timestamp": "2024-01-01T00:00:00+00:00", "timestamp_source": "server"}
        )
        attrs = sensor.extra_state_attributes
        assert attrs["device_timestamp"] == "2024-01-01T00:00:00+00:00"
        assert attrs["timestamp_source"] == "server"

    def test_extra_state_attributes_device_timestamp_present(self):
        """device_timestamp field flows through with timestamp_method/source."""
        sensor = self._make_base(
            data={
                "type": "x",
                "device_timestamp": "2024-06-06T00:00:00+00:00",
                "timestamp_method": "rtc",
                "timestamp_source": "device",
            }
        )
        attrs = sensor.extra_state_attributes
        assert attrs["device_timestamp"] == "2024-06-06T00:00:00+00:00"
        assert attrs["timestamp_method"] == "rtc"
        assert attrs["timestamp_source"] == "device"

    def test_extra_state_attributes_legacy_last_updated_from_raw_status(self):
        """raw_status.time (ms since epoch) is exposed as last_updated ISO string."""
        sensor = self._make_base()
        attrs = sensor.extra_state_attributes
        assert attrs["last_updated"] == "2023-11-14T22:13:20+00:00"

    def test_extra_state_attributes_legacy_last_updated_bad_time_swallowed(self):
        """A non-numeric raw_status.time does not raise; last_updated is omitted."""
        sensor = self._make_base()
        # inject a bad time value via info dict
        key = sensor._sensor_key
        sensor.coordinator.data["sensors"][key]["raw_status"] = {"time": "notanumber"}
        attrs = sensor.extra_state_attributes
        # last_updated must not be present for bad time; no exception
        assert "last_updated" not in attrs

    def test_extra_state_attributes_no_firmware_or_raw_time(self):
        """Covers the 'skip firmware_version' and 'skip last_updated' no-op branches."""
        sensor = self._make_base()
        key = sensor._sensor_key
        # Drop firmware_version entirely + empty raw_status so no `ts` is set.
        sensor.coordinator.data["sensors"][key].pop("firmware_version", None)
        sensor.coordinator.data["sensors"][key]["raw_status"] = {}
        attrs = sensor.extra_state_attributes
        assert "firmware_version" not in attrs
        assert "last_updated" not in attrs

    def test_extra_state_attributes_does_not_raise_for_a_silent_entry(self):
        """A battery/RSSI/generic sensor already bound to a key that
        turns silent must not raise while reading its attributes, and the
        legacy last_updated fallback (raw_status.get("time")) must be omitted
        since raw_status is {}."""
        sensor = self._make_base(data={"type": SILENT_DATA_TYPE, "silent_state": "never_reported"})
        key = sensor._sensor_key
        sensor.coordinator.data["sensors"][key]["raw_status"] = {}

        attrs = sensor.extra_state_attributes

        assert "last_updated" not in attrs
        assert "rssi_dbm" not in attrs
        assert "battery_percent" not in attrs


# ---------------------------------------------------------------------------
# Parametrized native_value coverage for simple "return data.get(KEY)" sensors.
# This collapses 32 near-identical one-liners into 32 table-driven assertions
# without re-implementing each sensor's init signature.
# ---------------------------------------------------------------------------


# (class, data_key, unique_id_suffix, sample_value)
_NATIVE_VALUE_CASES = [
    # TempHum
    (RainPointTempHumCurrentSensor, "tempcurrent", "temphum_current", 21.4),
    (RainPointTempHumHighSensor, "temphigh", "temphum_high", 29.1),
    (RainPointTempHumLowSensor, "templow", "temphum_low", 8.2),
    (RainPointTempHumHumidityCurrentSensor, "humiditycurrent", "temphum_humidity_current", 55),
    (RainPointTempHumHumidityHighSensor, "humidityhigh", "temphum_humidity_high", 80),
    (RainPointTempHumHumidityLowSensor, "humiditylow", "temphum_humidity_low", 30),
    # Flow
    (RainPointFlowRateSensor, "flowrate", "flow_rate", 6.4),
    (RainPointFlowCurrentUsedSensor, "flowcurrentused", "flow_current_used", 3.5),
    (RainPointFlowCurrentDurationSensor, "flowcurrenduration", "flow_current_duration", 60),
    (RainPointFlowLastUsedSensor, "flowlastused", "flow_last_used", 12.0),
    (RainPointFlowLastUsedDurationSensor, "flowlastusedduration", "flow_last_used_duration", 600),
    (RainPointFlowTotalTodaySensor, "flowtotaltoday", "flow_total_today", 42.0),
    (RainPointFlowTotalSensor, "flowtotal", "flow_total", 999.0),
    # CO2
    (RainPointCO2Sensor, "co2", "co2", 450),
    (RainPointCO2LowSensor, "co2low", "co2_low", 400),
    (RainPointCO2HighSensor, "co2high", "co2_high", 500),
    (RainPointCO2TempSensor, "co2temp", "co2_temp", 22.5),
    (RainPointCO2HumiditySensor, "co2humidity", "co2_humidity", 45),
    # Pool
    (RainPointPoolCurrentTempSensor, "tempcurrent", "pool_current_temp", 24.0),
    # Pool Plus
    (RainPointPoolPlusPoolCurrentTempSensor, "pool_tempcurrent", "pool_plus_pool_current_temp", 25.5),
    (RainPointPoolPlusPoolHighTempSensor, "pool_temphigh", "pool_plus_pool_high_temp", 30.0),
    (RainPointPoolPlusPoolLowTempSensor, "pool_templow", "pool_plus_pool_low_temp", 15.0),
    (RainPointPoolPlusAmbientCurrentTempSensor, "ambient_tempcurrent", "pool_plus_ambient_current_temp", 22.0),
    (RainPointPoolPlusAmbientHighTempSensor, "ambient_temphigh", "pool_plus_ambient_high_temp", 35.0),
    (RainPointPoolPlusAmbientLowTempSensor, "ambient_templow", "pool_plus_ambient_low_temp", -5.0),
    (RainPointPoolPlusHumidityCurrentSensor, "humidity_current", "pool_plus_humidity_current", 65),
    (RainPointPoolPlusHumidityHighSensor, "humidity_high", "pool_plus_humidity_high", 95),
    (RainPointPoolPlusHumidityLowSensor, "humidity_low", "pool_plus_humidity_low", 10),
]


@pytest.mark.parametrize(("cls", "data_key", "uid_suffix", "value"), _NATIVE_VALUE_CASES)
def test_native_value_returns_data_key(cls, data_key, uid_suffix, value):
    """Each simple sensor reads its dedicated data key and returns that value."""
    sensor = _make_sensor_base(cls, "100_200_1", {"type": "x", data_key: value})
    sensor._attr_unique_id = f"rainpoint_100_200_1_{uid_suffix}"
    sensor._attr_name = uid_suffix
    assert sensor.native_value == value


@pytest.mark.parametrize(("cls", "data_key", "uid_suffix", "_value"), _NATIVE_VALUE_CASES)
def test_native_value_none_when_data_missing(cls, data_key, uid_suffix, _value):
    """Each simple sensor returns None when _sensor_data is None."""
    sensor = _make_sensor_base(cls, "100_200_1", None)
    sensor._attr_unique_id = f"rainpoint_100_200_1_{uid_suffix}"
    sensor._attr_name = uid_suffix
    assert sensor.native_value is None


# ---------------------------------------------------------------------------
# RainPointUnknownSensor + RainPointRawPayloadSensor
# ---------------------------------------------------------------------------


_UNK_SENTINEL = object()


def _make_unknown_sensor(data=_UNK_SENTINEL, model="MYSTERY"):
    """Build a RainPointUnknownSensor, shared by the classes that exercise it."""
    if data is _UNK_SENTINEL:
        data = {"type": "unknown", "model": model, "raw_value": "10#ABC"}
    sensor = _make_sensor_base(
        RainPointUnknownSensor,
        "100_200_1",
        data,
        sensor_info_overrides={"model": model, "sub_name": "Mystery"},
    )
    sensor._attr_unique_id = f"rainpoint_100_200_1_unknown_{model}"
    sensor._attr_name = f"Unsupported ({model})"
    return sensor


def _make_unknown_sensor_with_model_code(model, model_code, data=_UNK_SENTINEL):
    """Build a RainPointUnknownSensor whose sensor_info also carries a model_code.

    _make_unknown_sensor doesn't expose model_code, but describe_control_gate
    keys the catalog lookup on (model, model_code), so a real-catalog "admits"
    test needs it set.
    """
    if data is _UNK_SENTINEL:
        data = {"type": "unknown", "model": model, "raw_value": "10#ABC"}
    sensor = _make_sensor_base(
        RainPointUnknownSensor,
        "100_200_1",
        data,
        sensor_info_overrides={"model": model, "model_code": model_code, "sub_name": "Mystery"},
    )
    sensor._attr_unique_id = f"rainpoint_100_200_1_unknown_{model}"
    sensor._attr_name = f"Unsupported ({model})"
    return sensor


class TestUnknownSensor:
    """Tests for RainPointUnknownSensor."""

    _make = staticmethod(_make_unknown_sensor)

    def test_native_value_reports_model_when_data_present(self):
        # native_value reads data["model"], not sensor_info["model"], so pass
        # the model in the data dict explicitly.
        sensor = self._make(model="WIDGET", data={"type": "unknown", "model": "WIDGET", "raw_value": "10#"})
        assert sensor.native_value == "Unsupported: WIDGET"

    def test_native_value_reports_unknown_when_model_missing(self):
        sensor = self._make(data={"type": "unknown"})
        assert sensor.native_value == "Unsupported: unknown"

    def test_native_value_no_data(self):
        sensor = self._make(data=None)
        assert sensor.native_value == "No data"

    def test_extra_state_attributes_includes_model_and_raw_payload(self):
        sensor = self._make(model="MODELX", data={"type": "unknown", "model": "MODELX", "raw_value": "10#ZZ"})
        attrs = sensor.extra_state_attributes
        assert attrs["model"] == "MODELX"
        assert attrs["raw_payload"] == "10#ZZ"
        assert "report_url" in attrs
        assert "instructions" in attrs

    def test_report_url_is_the_prefilled_form_not_the_bare_issue_list(self):
        """The durable surface gets the good link.

        The unsupported-model notification fires once per variant and can be
        dismissed, so a user returning to the device later finds only this
        attribute. Pointing it at the bare issue list would leave the lasting
        path worse than the transient one.
        """
        sensor = self._make(model="MODELX", data={"type": "unknown", "model": "MODELX", "raw_value": "10#ZZ"})

        report_url = sensor.extra_state_attributes["report_url"]

        assert "/issues/new?" in report_url
        assert "template=new_device.yml" in report_url
        assert "model=MODELX" in report_url
        assert "primary_payload=10%23ZZ" in report_url

    def test_report_url_survives_a_missing_model(self):
        """A payload with no model name still yields a usable link rather than raising."""
        sensor = self._make(model=None, data={"type": "unknown", "raw_value": "10#ZZ"})

        assert "/issues/new?" in sensor.extra_state_attributes["report_url"]

    def test_extra_state_attributes_surfaces_generic_decode(self):
        """A generic structural decode is exposed as decoded_fields/_values."""
        generic = {
            "decoder": "generic-tlv",
            "field_names": ["STA_BAT", "STA_WKSTATE"],
            "fields": [
                {"name": "STA_BAT", "index": 31, "dp_id": 24, "raw": "01", "value": 1},
                {"name": "STA_WKSTATE", "index": 30, "dp_id": 25, "raw": "00", "value": 0},
            ],
        }
        sensor = self._make(data={"type": "unknown", "model": "MODELX", "raw_value": "11#x", "generic": generic})
        attrs = sensor.extra_state_attributes
        assert attrs["decoded_fields"] == ["STA_BAT", "STA_WKSTATE"]
        assert attrs["decoded_values"] == generic["fields"]

    def test_extra_state_attributes_omits_generic_when_no_fields(self):
        """An empty/failed generic decode adds no decoded_* attributes."""
        sensor = self._make(
            data={
                "type": "unknown",
                "model": "MODELX",
                "raw_value": "10#ZZ",
                "generic": {"decoder": "generic-tlv", "error": "bad"},
            }
        )
        attrs = sensor.extra_state_attributes
        assert "decoded_fields" not in attrs
        assert "decoded_values" not in attrs

    def test_ascii_framed_payload_with_a_negative_header_rssi_exposes_decoded_fields(self):
        """A declined ASCII body still yields decoded_fields for its one header field.

        SAMPLE_HTV245_ASCII_PAYLOAD's header rssi is negative, so decode_generic
        surfaces one synthetic STA_RSSI field even though the body is declined.
        """
        sensor = self._make(
            data={
                "type": "unknown",
                "model": "MODELX",
                "raw_value": SAMPLE_HTV245_ASCII_PAYLOAD,
                "generic": decode_generic(SAMPLE_HTV245_ASCII_PAYLOAD),
            }
        )
        attrs = sensor.extra_state_attributes
        assert attrs["decoded_fields"] == ["STA_RSSI"]

    def test_ascii_framed_payload_with_a_non_negative_header_rssi_exposes_neither_attribute(self):
        """Nothing was read, so nothing is claimed: this is the intended outcome, not a defect.

        HWS019WRF_V2_PAYLOAD's header rssi is 0 (non-negative), so
        decode_generic's ASCII branch yields an empty fields list, and the
        gate on field_names truthiness produces no decoded_* attribute at all.
        """
        sensor = self._make(
            data={
                "type": "unknown",
                "model": "MODELX",
                "raw_value": HWS019WRF_V2_PAYLOAD,
                "generic": decode_generic(HWS019WRF_V2_PAYLOAD),
            }
        )
        attrs = sensor.extra_state_attributes
        assert "decoded_fields" not in attrs
        assert "decoded_values" not in attrs

    def test_unmapped_identity_attributes_present_regardless_of_toggle_state(self, monkeypatch):
        """The two new attributes never depend on the generic-entities options toggle."""
        dp_entries = [{"identity": "STA_TEM", "dpPort": 0}]
        monkeypatch.setattr(generic_entities_module, "get_catalog_entry", lambda model, model_code=None: dp_entries)
        sensor = self._make(model="MYSTERY")

        attrs = sensor.extra_state_attributes

        assert "unmapped_generic_identities" in attrs
        assert "generic_gate_blocked_by" in attrs
        # No toggle is ever read here - the value is identical whether or not
        # an options entry even exists for this sensor.
        assert attrs["unmapped_generic_identities"] == []
        assert attrs["generic_gate_blocked_by"] == []

    def test_unmapped_list_contains_exactly_the_uncurated_identity(self, monkeypatch):
        dp_entries = [{"identity": "STA_TEM", "dpPort": 0}, {"identity": "STA_ALARM", "dpPort": 0, "dpCode": 2}]
        monkeypatch.setattr(generic_entities_module, "get_catalog_entry", lambda model, model_code=None: dp_entries)
        sensor = self._make(model="MYSTERY")

        attrs = sensor.extra_state_attributes

        assert attrs["unmapped_generic_identities"] == ["STA_ALARM"]
        assert len(attrs["generic_gate_blocked_by"]) == 1
        assert "1 of this device's 2 status readings" in attrs["generic_gate_blocked_by"][0]

    def test_fully_curated_variant_reports_no_unmapped_identities_and_no_reason(self, monkeypatch):
        dp_entries = [{"identity": "STA_TEM", "dpPort": 0}]
        monkeypatch.setattr(generic_entities_module, "get_catalog_entry", lambda model, model_code=None: dp_entries)
        monkeypatch.setattr(generic_entities_module, "get_catalog_port_number", lambda model, model_code=None: 1)
        sensor = self._make(model="MYSTERY")

        attrs = sensor.extra_state_attributes

        assert attrs["unmapped_generic_identities"] == []
        assert attrs["generic_gate_blocked_by"] == []

    def test_model_absent_from_catalog_reports_a_blocked_reason(self, monkeypatch):
        monkeypatch.setattr(generic_entities_module, "get_catalog_entry", lambda model, model_code=None: None)
        sensor = self._make(model="MYSTERY")

        attrs = sensor.extra_state_attributes

        assert attrs["unmapped_generic_identities"] == []
        assert attrs["generic_gate_blocked_by"]

    def test_duplicate_identity_and_port_names_the_identity_in_the_reason(self, monkeypatch):
        dp_entries = [
            {"identity": "STA_RH", "dpPort": 0, "dpCode": 1},
            {"identity": "STA_RH", "dpPort": 0, "dpCode": 2},
        ]
        monkeypatch.setattr(generic_entities_module, "get_catalog_entry", lambda model, model_code=None: dp_entries)
        sensor = self._make(model="MYSTERY")

        attrs = sensor.extra_state_attributes

        assert attrs["generic_gate_blocked_by"]
        assert any("STA_RH" in reason for reason in attrs["generic_gate_blocked_by"])

    def test_preexisting_attributes_are_unchanged_alongside_the_new_keys(self, monkeypatch):
        dp_entries = [{"identity": "STA_RH", "dpPort": 0}]
        monkeypatch.setattr(generic_entities_module, "get_catalog_entry", lambda model, model_code=None: dp_entries)
        sensor = self._make(model="MODELX", data={"type": "unknown", "model": "MODELX", "raw_value": "10#ZZ"})

        attrs = sensor.extra_state_attributes

        assert attrs["model"] == "MODELX"
        assert attrs["raw_payload"] == "10#ZZ"
        assert "report_url" in attrs
        assert "instructions" in attrs
        assert "unmapped_generic_identities" in attrs
        assert "generic_gate_blocked_by" in attrs

    def test_no_generic_sub_dict_does_not_raise(self):
        """No decoded payload at all still yields the two always-on keys, never an exception."""
        sensor = self._make(data=None)

        attrs = sensor.extra_state_attributes

        assert "unmapped_generic_identities" in attrs
        assert "generic_gate_blocked_by" in attrs


class TestUnknownSensorAttributeCost:
    """extra_state_attributes is read on every state write and every template render.

    Two of the values it returns are expensive: a full catalog gate
    evaluation, and a report link that restructures the payload. Neither
    input changes between most reads, so both are memoised. These cases fix
    what the memo is keyed on, so a later change cannot make it stale.
    """

    def test_re_reading_attributes_evaluates_the_catalog_gate_no_further_times(self, monkeypatch):
        """Both memoised values are gate-backed, so a repeat read must cost nothing.

        The report link builds its own catalog summary, so the first read
        evaluates the gate more than once. What matters is that the second
        read adds none.
        """
        calls = []

        def _counting(model, model_code=None):
            """Replace describe_generic_gate, recording every call it receives."""
            calls.append((model, model_code))
            return {"unmapped_generic_identities": ["STA_X"], "generic_gate_blocked_by": ["nope"]}

        monkeypatch.setattr(generic_entities_module, "describe_generic_gate", _counting)
        sensor = _make_unknown_sensor(model="MODELX")

        first = sensor.extra_state_attributes
        after_first_read = len(calls)
        second = sensor.extra_state_attributes

        assert after_first_read >= 1
        assert len(calls) == after_first_read
        assert first["unmapped_generic_identities"] == ["STA_X"]
        assert second["generic_gate_blocked_by"] == ["nope"]

    def test_editing_the_returned_lists_cannot_reach_the_memo(self, monkeypatch):
        """The attributes dict is handed out; the cached lists behind it stay intact."""
        monkeypatch.setattr(
            generic_entities_module,
            "describe_generic_gate",
            lambda model, model_code=None: {"unmapped_generic_identities": ["STA_X"], "generic_gate_blocked_by": []},
        )
        sensor = _make_unknown_sensor(model="MODELX")

        sensor.extra_state_attributes["unmapped_generic_identities"].append("STA_INJECTED")

        assert sensor.extra_state_attributes["unmapped_generic_identities"] == ["STA_X"]

    def test_the_report_link_is_rebuilt_only_when_the_payload_changes(self, monkeypatch):
        import custom_components.rainpoint.sensor as sensor_module

        calls = []

        def _counting(model, raw_value, model_code=None):
            """Replace _build_new_device_issue_url, recording each raw_value it is given."""
            calls.append(raw_value)
            return f"https://example.invalid/{raw_value}"

        monkeypatch.setattr(sensor_module, "_build_new_device_issue_url", _counting)
        sensor = _make_unknown_sensor(model="MODELX", data={"type": "unknown", "model": "MODELX", "raw_value": "10#AA"})

        assert sensor.extra_state_attributes["report_url"].endswith("10#AA")
        assert sensor.extra_state_attributes["report_url"].endswith("10#AA")
        assert calls == ["10#AA"]

        sensor.coordinator.data["sensors"]["100_200_1"]["data"]["raw_value"] = "10#BB"

        assert sensor.extra_state_attributes["report_url"].endswith("10#BB")
        assert calls == ["10#AA", "10#BB"]


class TestUnknownSensorControlGateAttribute:
    """The control-gate reasons attribute (generic_control_blocked_by) is
    toggle-independent, exactly like the sensor-gate attributes it merges
    alongside -- it is computed from the catalog and the in-source allowlist
    alone, so a user who never enabled generic control still sees it.
    """

    def test_key_present_with_no_options_entry_at_all(self):
        """No config-entry option is ever read here -- the key's presence and
        value are identical whether or not an options entry even exists for
        this sensor, matching the two sensor-gate attributes it sits beside.
        """
        sensor = _make_unknown_sensor(model="MYSTERY")

        attrs = sensor.extra_state_attributes

        assert "generic_control_blocked_by" in attrs
        assert isinstance(attrs["generic_control_blocked_by"], list)

    def test_value_is_empty_list_for_a_model_the_control_gate_admits(self):
        """HTV103FRF/31 is the anchor variant the control-gate test suite
        proves admits exactly one CTL_WATER datapoint.
        """
        sensor = _make_unknown_sensor_with_model_code("HTV103FRF", 31)

        attrs = sensor.extra_state_attributes

        assert attrs["generic_control_blocked_by"] == []

    def test_value_is_non_empty_list_for_a_model_the_control_gate_refuses(self):
        sensor = _make_unknown_sensor(model="MYSTERY")

        attrs = sensor.extra_state_attributes

        assert attrs["generic_control_blocked_by"]

    def test_reasons_match_the_order_describe_control_gate_produces(self, monkeypatch):
        monkeypatch.setattr(
            generic_control_module,
            "describe_control_gate",
            lambda model, model_code=None: {"generic_control_blocked_by": ["first reason", "second reason"]},
        )
        sensor = _make_unknown_sensor(model="MODELX")

        attrs = sensor.extra_state_attributes

        assert attrs["generic_control_blocked_by"] == ["first reason", "second reason"]

    def test_computed_once_and_cached_alongside_the_sensor_gate_description(self, monkeypatch):
        calls = []

        def _counting(model, model_code=None):
            """Replace describe_control_gate, recording every call it receives."""
            calls.append((model, model_code))
            return {"generic_control_blocked_by": ["nope"]}

        monkeypatch.setattr(generic_control_module, "describe_control_gate", _counting)
        sensor = _make_unknown_sensor(model="MODELX")

        first = sensor.extra_state_attributes
        after_first_read = len(calls)
        second = sensor.extra_state_attributes

        assert after_first_read >= 1
        assert len(calls) == after_first_read
        assert first["generic_control_blocked_by"] == ["nope"]
        assert second["generic_control_blocked_by"] == ["nope"]

    def test_mutating_the_returned_list_does_not_reach_the_cached_value(self):
        sensor = _make_unknown_sensor(model="MYSTERY")

        sensor.extra_state_attributes["generic_control_blocked_by"].append("INJECTED")

        assert "INJECTED" not in sensor.extra_state_attributes["generic_control_blocked_by"]

    def test_a_raising_projection_does_not_break_the_rest_of_the_attributes(self, monkeypatch):
        monkeypatch.setattr(
            generic_control_module,
            "get_catalog_entry",
            lambda model, model_code=None: (_ for _ in ()).throw(RuntimeError("boom")),
        )
        sensor = _make_unknown_sensor(model="MYSTERY")

        attrs = sensor.extra_state_attributes

        # evaluate_control_gate never raises (it degrades to a fail-closed
        # result internally), so the sensor's other attributes are still
        # present and the gate reason list is simply non-empty.
        assert attrs["model"] == "MYSTERY"
        assert "generic_control_blocked_by" in attrs
        assert attrs["generic_control_blocked_by"]


class TestRawPayloadSensor:
    """Tests for RainPointRawPayloadSensor."""

    def _make(self, raw_value="10#AABBCC"):
        sensor = _make_sensor_base(
            RainPointRawPayloadSensor,
            "100_200_1",
            {"type": "x"},
        )
        # Inject raw_status.value for this test
        key = sensor._sensor_key
        sensor.coordinator.data["sensors"][key]["raw_status"] = {"value": raw_value}
        sensor._attr_unique_id = "rainpoint_100_200_1_raw_payload"
        sensor._attr_name = "Raw Payload"
        return sensor

    def test_native_value_returns_raw_payload(self):
        sensor = self._make(raw_value="10#CAFE")
        assert sensor.native_value == "10#CAFE"

    def test_native_value_none_when_missing(self):
        sensor = self._make(raw_value=None)
        # raw_status.value is None -> returns None
        assert sensor.native_value is None

    def test_native_value_none_when_sensor_key_absent(self):
        sensor = self._make()
        sensor.coordinator.data["sensors"].clear()
        assert sensor.native_value is None

    def test_real_init_sets_name(self):
        """_make_sensor_base bypasses __init__ everywhere else in this class,
        so the name string itself is only pinned by constructing for real."""
        info = make_sensor_entry(hid=100, mid=200, addr=1)
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={"100_200_1": info}))
        sensor = RainPointRawPayloadSensor(coordinator, "100_200_1", info, "100_200_1")
        assert sensor._attr_name == "Raw Payload"


# ---------------------------------------------------------------------------
# HCS sensor model dispatch in async_setup_entry (covers elif branches 176-286)
# ---------------------------------------------------------------------------


class TestHCSSensorDispatch:
    """Verify async_setup_entry creates the right entities for each HCS model."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("model", "data", "expected_moisture_like"),
        [
            (models.HCS005FRF, {"moisture_percent": 50}, 1),
            (models.HCS024FRF_V1, {"moisture_percent": 50, "temperature_c": 20, "illuminance_lux": 1000}, 3),
        ],
    )
    async def test_hcs_moisture_like_models(self, model, data, expected_moisture_like):
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(hid=100, mid=200, addr=1, model=model, sub_name="Sensor", data=data)
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        # expected_moisture_like reading entities + 1 raw payload + 1 catalog coverage
        assert len(captured) == expected_moisture_like + 2

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "model",
        [
            models.HCS015ARF,
            models.HCS0528ARF,
        ],
    )
    async def test_hcs_pool_like_models(self, model):
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=model,
            sub_name="Pool",
            data={"tempcurrent": 24, "battery_percent": 80},
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        # 1 pool entity + 1 raw payload sensor. No high/low pair: the device
        # reports a single STA_TEM reading, and its battery is a low/normal flag.
        assert len(captured) == 3

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("model", "count"),
        [
            ("HCS010WRF", 10),  # models.HCS008FRF -> 7 flow + 3 shared diagnostics + 1 raw
            ("HCS0530THO", 5),  # models.HCS0530THO -> 5 + 1 raw
            ("HCS014ARF", 6),  # models.HCS014ARF -> 6 + 1 raw
        ],
    )
    async def test_core_models_dispatch(self, model, count):
        """Core non-HCS-variant models also dispatch to their entity classes."""
        from aiorainpoint import models

        MODEL_TO_CONST = {
            "HCS010WRF": models.HCS008FRF,
            "HCS0530THO": models.HCS0530THO,
            "HCS014ARF": models.HCS014ARF,
        }
        real_model = MODEL_TO_CONST[model]
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=real_model,
            sub_name="Device",
            data={"foo": 1},
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        assert len(captured) == count + 2

    @pytest.mark.asyncio
    async def test_unknown_model_with_unknown_type_creates_unknown_sensor(self):
        """An unrecognized model + data.type=='unknown' spawns RainPointUnknownSensor."""
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model="ZZZ_NO_SUCH_MODEL",
            sub_name="Mystery",
            data={"type": "unknown", "model": "ZZZ_NO_SUCH_MODEL", "raw_value": "10#"},
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        # 1 unknown diagnostic + 1 raw payload
        assert len(captured) == 2
        assert any(isinstance(e, RainPointUnknownSensor) for e in captured)

    @pytest.mark.asyncio
    async def test_pool_plus_creates_9_entities(self):
        """models.HCS015ARF_PLUS creates 9 reading sensors + 1 raw payload."""
        from aiorainpoint import models

        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=models.HCS015ARF_PLUS,
            sub_name="Pool+",
            data={
                "pool_tempcurrent": 25,
                "pool_temphigh": 30,
                "pool_templow": 20,
                "ambient_tempcurrent": 22,
                "ambient_temphigh": 30,
                "ambient_templow": 15,
                "humidity_current": 55,
                "humidity_high": 70,
                "humidity_low": 30,
            },
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        assert len(captured) == 11

    @pytest.mark.asyncio
    async def test_pool_creates_its_one_reading_entity(self):
        """models.HCS0528ARF creates 1 reading sensor + 1 raw payload."""
        from aiorainpoint import models

        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=models.HCS0528ARF,
            sub_name="Pool",
            data={"tempcurrent": 24, "battery_percent": 85},
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        assert len(captured) == 3


class TestHtvValveDiagnosticDispatch:
    """The HTV213/245 valve family gets a signal sensor from the sensor platform.

    No battery reading here: STA_BAT is a low/normal flag, so the battery
    signal is the Battery Low binary sensor on the binary_sensor platform.
    """

    @pytest.mark.asyncio
    @pytest.mark.parametrize("model", [models.HTV213FRF, models.HTV245FRF, models.HTV345FRF, models.HTV405FRF, models.HTV445FRF])
    async def test_valve_family_creates_the_rssi_sensor_and_no_battery_reading(self, model):
        """A valve entry yields an RSSI sensor plus the raw payload sensor, and no battery."""
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=model,
            sub_name="Valve",
            data={"type": "valve_hub", "zones": {}, "rssi_dbm": -37, "battery_percent": 100},
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)

        rssi = [e for e in captured if isinstance(e, RainPointRSSISensor)]
        assert len(rssi) == 1
        assert rssi[0].native_value == -37
        # The sub-device's own info, not a stand-in, reached this entity.
        assert rssi[0].device_info["manufacturer"] == "RainPoint"
        assert not any(getattr(e, "_attr_unique_id", "").endswith("_battery") for e in captured)
        # 1 RSSI + 1 raw payload + 1 catalog coverage, nothing else from this platform.
        assert len(captured) == 3


class TestSingleOutletTimerDispatch:
    """The single-outlet timers get a signal and a run-duration sensor."""

    @staticmethod
    def _timer_entry(model, data):
        return make_sensor_entry(hid=100, mid=200, addr=1, model=model, sub_name="Timer", data=data)

    @staticmethod
    async def _setup(sensor_info):
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={"100_200_1": sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        return captured

    @pytest.mark.asyncio
    @pytest.mark.parametrize("model", [models.HTV113FRF, models.HTV145FRF, models.HTV157B, models.HTP160FRF, models.HTP115FRF])
    async def test_creates_rssi_and_run_duration(self, model):
        """All four models yield the same three entities off one reported outlet."""
        captured = await self._setup(
            self._timer_entry(
                model,
                {
                    "type": "valve_hub",
                    "zones": {1: {"open": True, "duration_seconds": 1200}},
                    "rssi_dbm": -62,
                    "battery_percent": 100,
                },
            )
        )

        rssi = [e for e in captured if isinstance(e, RainPointRSSISensor)]
        duration = [e for e in captured if isinstance(e, RainPointZoneRunDurationSensor)]
        assert rssi[0].native_value == -62
        assert duration[0].native_value == 1200
        assert rssi[0]._attr_unique_id == "rainpoint_100_200_1_rssi"
        assert duration[0]._attr_unique_id == "rainpoint_100_200_1_zone1_run_duration"
        # The sub-device's own info, not a stand-in, reached both entities.
        assert rssi[0].device_info["manufacturer"] == "RainPoint"
        assert duration[0].device_info["manufacturer"] == "RainPoint"
        # 1 RSSI + 1 run duration + 1 raw payload + 1 catalog coverage, plus Water Used on the HTV113FRF and HTV145FRF.
        assert len(captured) == (5 if model in (models.HTV113FRF, models.HTV145FRF) else 4)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("model", [models.HTV157B, models.HTP160FRF, models.HTP115FRF])
    async def test_no_water_usage_entity(self, model):
        """No usage entity: STA_LASTUSAGE is uncalibrated on the HTV157B and HTP115FRF, absent on the HTP160FRF.

        Asserted per model rather than once, because the water-usage entity
        is a per-model registration; only the HTV113FRF and HTV145FRF have an
        app-paired calibration.
        """
        captured = await self._setup(
            self._timer_entry(
                model,
                {
                    "type": "valve_hub",
                    "zones": {1: {"open": False, "duration_seconds": 0, "last_usage_counts": 219, "last_usage_gallons": 5.785}},
                    "rssi_dbm": -62,
                    "battery_percent": 100,
                },
            )
        )

        assert [e for e in captured if isinstance(e, RainPointZoneWaterUsageSensor)] == []

    @pytest.mark.asyncio
    async def test_htv145frf_gets_a_water_usage_entity(self):
        """The HTV145FRF's calibrated last-run usage becomes the zone's Water Used entity."""
        captured = await self._setup(
            self._timer_entry(
                models.HTV145FRF,
                {
                    "type": "valve_hub",
                    "zones": {
                        1: {
                            "open": False,
                            "duration_seconds": 0,
                            "last_usage_counts": 219,
                            "last_usage_gallons": 5.785,
                        }
                    },
                    "rssi_dbm": -82,
                    "battery_percent": 100,
                },
            )
        )

        usage = [e for e in captured if isinstance(e, RainPointZoneWaterUsageSensor)]
        assert len(usage) == 1
        assert usage[0].native_value == 5.785
        assert usage[0]._attr_unique_id == "rainpoint_100_200_1_zone1_water_used"
        attrs = usage[0].extra_state_attributes
        assert attrs["last_usage_counts"] == 219
        assert attrs["gallons_per_count"] == SINGLE_OUTLET_GALLONS_PER_COUNT
        # The single-outlet entities are all still there alongside it.
        assert any(isinstance(e, RainPointZoneRunDurationSensor) for e in captured)

    @pytest.mark.asyncio
    async def test_htv113frf_gets_a_water_usage_entity(self):
        """The HTV113FRF shares the HTV145FRF calibration: 2282 counts is 228.2 L."""
        gallons = 2282 * SINGLE_OUTLET_GALLONS_PER_COUNT
        captured = await self._setup(
            self._timer_entry(
                models.HTV113FRF,
                {
                    "type": "valve_hub",
                    "zones": {
                        1: {"open": False, "duration_seconds": 0, "last_usage_counts": 2282, "last_usage_gallons": gallons}
                    },
                    "rssi_dbm": -63,
                    "battery_percent": 100,
                },
            )
        )

        usage = [e for e in captured if isinstance(e, RainPointZoneWaterUsageSensor)]
        assert len(usage) == 1
        assert usage[0].native_value * 3.785411784 == pytest.approx(228.2, abs=0.05)
        assert usage[0].extra_state_attributes["last_usage_counts"] == 2282
        assert usage[0].extra_state_attributes["gallons_per_count"] == SINGLE_OUTLET_GALLONS_PER_COUNT

    @pytest.mark.asyncio
    async def test_real_htv113frf_frame_builds_water_used_reading_zero(self):
        """The committed idle frame decodes through the real path to a Water Used entity at 0 counts."""
        decoded = coord_module._decode_subdevice_payload(models.HTV113FRF, SAMPLE_HTV113_IDLE_PAYLOAD)
        captured = await self._setup(self._timer_entry(models.HTV113FRF, decoded))

        usage = [e for e in captured if isinstance(e, RainPointZoneWaterUsageSensor)]
        assert len(usage) == 1
        assert usage[0].extra_state_attributes["last_usage_counts"] == 0
        assert usage[0].native_value == 0

    @pytest.mark.asyncio
    async def test_htv145frf_without_a_usage_record_still_gets_a_usage_entity(self):
        """A first frame without STA_LASTUSAGE must not lose the entity for the session; it reads unknown."""
        captured = await self._setup(
            self._timer_entry(
                models.HTV145FRF,
                {"type": "valve_hub", "zones": {1: {"open": False, "duration_seconds": 0}}, "rssi_dbm": -62},
            )
        )

        usage = [e for e in captured if isinstance(e, RainPointZoneWaterUsageSensor)]
        assert len(usage) == 1
        assert usage[0].native_value is None
        assert usage[0].extra_state_attributes["gallons_per_count"] == SINGLE_OUTLET_GALLONS_PER_COUNT

    @pytest.mark.asyncio
    async def test_a_battery_flag_grows_no_sensor_entity(self):
        """A frame carrying STA_BAT builds nothing on this platform.

        The flag is a low/normal condition, so it belongs to the Battery Low
        binary sensor. A percentage entity here would report 100 or nothing and
        never the number its unit promises.
        """
        captured = await self._setup(
            self._timer_entry(
                models.HTV157B,
                {"type": "valve_hub", "zones": {1: {"open": False, "duration_seconds": 0}}, "rssi_dbm": -90, "battery_flag": 2},
            )
        )

        assert not any(getattr(e, "_attr_unique_id", "").endswith("_battery") for e in captured)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("zones", [{}, None], ids=["empty", "absent"])
    async def test_frame_with_no_outlet_grows_no_duration_entity(self, zones):
        """A frame that reported no zone gets the signal sensor but no run duration.

        Both shapes the decoder can hand over: an empty mapping from a frame
        with no work-state record, and no mapping at all from a decode that
        errored before building one.
        """
        captured = await self._setup(
            self._timer_entry(models.HTV145FRF, {"type": "valve_hub", "zones": zones, "rssi_dbm": -62, "battery_percent": 100})
        )

        assert [e for e in captured if isinstance(e, RainPointZoneRunDurationSensor)] == []
        assert len(captured) == 3


class TestZoneWaterUsageSensor:
    """One water-usage entity per reported zone on the HTV213/245 valve family."""

    @staticmethod
    def _valve_entry(zones):
        return make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=models.HTV245FRF,
            sub_name="Valve",
            data={"type": "valve_hub", "zones": zones, "rssi_dbm": -37, "battery_percent": 100},
        )

    @staticmethod
    def _first_usage(entities):
        return next(e for e in entities if isinstance(e, RainPointZoneWaterUsageSensor))

    async def _setup(self, zones):
        """Run platform setup against these zones, returning the entities it registered."""
        sensor_key = "100_200_1"
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: self._valve_entry(zones)}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        return captured

    @pytest.mark.asyncio
    async def test_one_usage_entity_per_reported_zone(self):
        """Two reported zones yield two usage entities, named and keyed per zone."""
        zones = {
            1: {"open": False, "last_usage_counts": 421, "last_usage_gallons": 0.842},
            2: {"open": False, "last_usage_counts": 48, "last_usage_gallons": 0.096},
        }
        usage = [e for e in await self._setup(zones) if isinstance(e, RainPointZoneWaterUsageSensor)]
        assert len(usage) == 2
        assert [e.native_value for e in usage] == [0.842, 0.096]
        assert usage[0]._attr_unique_id == "rainpoint_100_200_1_zone1_water_used"
        assert usage[0]._attr_name == "Zone 1 Water Used"
        # The sub-device's own info, not a stand-in, reached this entity.
        assert usage[0].device_info["manufacturer"] == "RainPoint"

    @pytest.mark.asyncio
    async def test_no_usage_entities_when_no_zones_reported(self):
        """A frame reporting no zones grows no phantom usage entities."""
        usage = [e for e in await self._setup({}) if isinstance(e, RainPointZoneWaterUsageSensor)]
        assert usage == []

    @pytest.mark.asyncio
    async def test_no_usage_entities_when_zones_are_malformed(self):
        """A decode that yields no usable zones dict still produces the signal sensor."""
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=models.HTV245FRF,
            sub_name="Valve",
            data={"type": "valve_hub", "rssi_dbm": -37, "battery_percent": 100},
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)

        assert [e for e in captured if isinstance(e, RainPointZoneWaterUsageSensor)] == []
        assert len(captured) == 3

    @pytest.mark.asyncio
    async def test_stays_out_of_long_term_statistics(self):
        """No state class and no device class: the conversion factor is not settled enough for either."""
        zones = {1: {"open": False, "last_usage_counts": 421, "last_usage_gallons": 0.842}}
        usage = self._first_usage(await self._setup(zones))
        # Asserted through the _attr_ declarations rather than the public
        # properties: the entity is never added to hass here, and the test
        # harness leaves the cached-property side of that pair unresolvable.
        assert usage._attr_state_class is None
        assert getattr(usage, "_attr_device_class", None) is None
        assert usage._attr_native_unit_of_measurement == "gal"

    @pytest.mark.asyncio
    async def test_raw_count_is_exposed_for_auditing(self):
        """The count and the factor ride along so the conversion can be checked against the app."""
        zones = {1: {"open": False, "last_usage_counts": 421, "last_usage_gallons": 0.842}}
        usage = self._first_usage(await self._setup(zones))
        attrs = usage.extra_state_attributes
        assert attrs["zone"] == 1
        assert attrs["last_usage_counts"] == 421
        assert attrs["gallons_per_count"] == 1 / 500

    @pytest.mark.asyncio
    async def test_missing_zone_record_reads_unknown(self):
        """A zone that drops out of a later frame reads unknown rather than stale or zero."""
        zones = {1: {"open": False, "last_usage_counts": 421, "last_usage_gallons": 0.842}}
        usage = self._first_usage(await self._setup(zones))
        usage.coordinator.data["sensors"]["100_200_1"]["data"]["zones"] = {}
        assert usage.native_value is None
        assert usage.extra_state_attributes["last_usage_counts"] is None

    @pytest.mark.asyncio
    async def test_malformed_zones_payload_reads_unknown(self):
        """A non-dict zones value degrades to unknown instead of raising into the state machine."""
        zones = {1: {"open": False, "last_usage_counts": 421, "last_usage_gallons": 0.842}}
        usage = self._first_usage(await self._setup(zones))
        usage.coordinator.data["sensors"]["100_200_1"]["data"]["zones"] = ["not", "a", "dict"]
        assert usage.native_value is None

    @pytest.mark.asyncio
    async def test_malformed_zone_record_reads_unknown(self):
        """A zones mapping whose record for this zone is not a dict degrades to unknown, not an AttributeError."""
        zones = {1: {"open": False, "last_usage_counts": 421, "last_usage_gallons": 0.842}}
        usage = self._first_usage(await self._setup(zones))
        usage.coordinator.data["sensors"]["100_200_1"]["data"]["zones"] = {1: "not a dict"}
        assert usage.native_value is None


class TestZoneRunDurationSensor:
    """One run-duration entity per reported zone on the HTV213/245 valve family.

    Mirrors TestZoneWaterUsageSensor's _setup and _valve_entry helper shape
    rather than inventing a second one, since both entities are built by the
    same factory from the same reported-zones source.
    """

    @staticmethod
    def _valve_entry(zones):
        return make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=models.HTV245FRF,
            sub_name="Valve",
            data={"type": "valve_hub", "zones": zones, "rssi_dbm": -37, "battery_percent": 100},
        )

    @staticmethod
    def _first_duration(entities):
        return next(e for e in entities if isinstance(e, RainPointZoneRunDurationSensor))

    async def _setup(self, zones):
        """Run platform setup against these zones, returning the entities it registered."""
        sensor_key = "100_200_1"
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: self._valve_entry(zones)}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        return captured

    @pytest.mark.asyncio
    async def test_one_duration_entity_per_reported_zone(self):
        """Two reported zones yield two duration entities, named and keyed per zone, in ascending order."""
        zones = {
            1: {"open": False, "duration_seconds": 0},
            2: {"open": True, "duration_seconds": 2940},
        }
        durations = [e for e in await self._setup(zones) if isinstance(e, RainPointZoneRunDurationSensor)]
        assert len(durations) == 2
        assert [e.native_value for e in durations] == [0, 2940]
        assert durations[0]._attr_unique_id == "rainpoint_100_200_1_zone1_run_duration"
        assert durations[0]._attr_name == "Zone 1 Run Duration"
        assert durations[1]._attr_unique_id == "rainpoint_100_200_1_zone2_run_duration"
        assert durations[1]._attr_name == "Zone 2 Run Duration"
        # The sub-device's own info, not a stand-in, reached this entity.
        assert durations[0].device_info["manufacturer"] == "RainPoint"

    @pytest.mark.asyncio
    async def test_duration_is_displayed_as_whole_seconds(self):
        """The reading is whole seconds, so it declares zero decimal places rather than letting the frontend pick.

        Without this the duration device class renders an integer 0 as
        "0.00 s" on the device page, which implies a precision the device
        never reported.
        """
        zones = {1: {"open": False, "duration_seconds": 0}}
        duration = next(e for e in await self._setup(zones) if isinstance(e, RainPointZoneRunDurationSensor))
        assert duration._attr_suggested_display_precision == 0
        assert RainPointHicRunDurationSensor._attr_suggested_display_precision == 0

    @pytest.mark.asyncio
    async def test_duration_is_reported_in_seconds_and_displayed_in_minutes(self):
        """The native reading stays in the device's own unit while the default display matches how a run is set.

        The wire is second-resolution, so seconds is what gets recorded and
        history holds the reported number rather than a derived one. Minutes
        is only the suggested display, which a user can override per entity.
        """
        zones = {1: {"open": False, "duration_seconds": 0}}
        duration = next(e for e in await self._setup(zones) if isinstance(e, RainPointZoneRunDurationSensor))
        assert duration._attr_native_unit_of_measurement == UnitOfTime.SECONDS
        assert duration._attr_suggested_unit_of_measurement == UnitOfTime.MINUTES
        assert RainPointHicRunDurationSensor._attr_native_unit_of_measurement == UnitOfTime.SECONDS
        assert RainPointHicRunDurationSensor._attr_suggested_unit_of_measurement == UnitOfTime.MINUTES

    @pytest.mark.asyncio
    async def test_no_duration_entities_when_no_zones_reported(self):
        """A frame reporting no zones grows no phantom duration entities."""
        durations = [e for e in await self._setup({}) if isinstance(e, RainPointZoneRunDurationSensor)]
        assert durations == []

    @pytest.mark.asyncio
    async def test_no_duration_entities_when_zones_are_malformed(self):
        """A decode without a usable zones dict still produces signal, no duration entities."""
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=models.HTV245FRF,
            sub_name="Valve",
            data={"type": "valve_hub", "rssi_dbm": -37, "battery_percent": 100},
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)

        assert [e for e in captured if isinstance(e, RainPointZoneRunDurationSensor)] == []
        assert len(captured) == 3

    @pytest.mark.asyncio
    async def test_declarations(self):
        """DURATION device class, seconds unit, MEASUREMENT state class."""
        zones = {1: {"open": False, "duration_seconds": 0}}
        duration = self._first_duration(await self._setup(zones))
        assert duration._attr_device_class == SensorDeviceClass.DURATION
        assert duration._attr_native_unit_of_measurement == UnitOfTime.SECONDS
        assert duration._attr_state_class == SensorStateClass.MEASUREMENT

    @pytest.mark.asyncio
    async def test_present_record_missing_duration_key_reads_none(self):
        """A zone record present but missing duration_seconds reads None, distinct from an explicit 0."""
        zones = {1: {"open": False}}
        duration = self._first_duration(await self._setup(zones))
        assert duration.native_value is None

    @pytest.mark.asyncio
    async def test_present_record_with_zero_duration_reads_zero(self):
        """A zone record explicitly carrying duration_seconds of 0 reads 0."""
        zones = {1: {"open": False, "duration_seconds": 0}}
        duration = self._first_duration(await self._setup(zones))
        assert duration.native_value == 0

    @pytest.mark.asyncio
    async def test_missing_zone_record_reads_none(self):
        """A zone that drops out of a later frame reads None rather than stale or zero."""
        zones = {1: {"open": False, "duration_seconds": 120}}
        duration = self._first_duration(await self._setup(zones))
        duration.coordinator.data["sensors"]["100_200_1"]["data"]["zones"] = {}
        assert duration.native_value is None

    @pytest.mark.asyncio
    async def test_malformed_zones_payload_reads_none(self):
        """A non-dict zones value degrades to no state instead of raising into the state machine."""
        zones = {1: {"open": False, "duration_seconds": 120}}
        duration = self._first_duration(await self._setup(zones))
        duration.coordinator.data["sensors"]["100_200_1"]["data"]["zones"] = ["not", "a", "dict"]
        assert duration.native_value is None


class TestWiderValveFamilyUsageEntities:
    """The 3- and 4-zone family members get the same per-zone usage entities."""

    @staticmethod
    async def _setup(model, payload):
        """Run platform setup for this model, returning only the water-usage entities it registered."""
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=model,
            sub_name="Valve",
            data=decode_htv213frf_valve(payload),
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        return [e for e in captured if isinstance(e, RainPointZoneWaterUsageSensor)]

    @pytest.mark.asyncio
    async def test_htv345_gets_one_usage_entity_per_zone(self):
        """The 3-zone capture carries usage records, so all three read a value."""
        usage = await self._setup(models.HTV345FRF, SAMPLE_HTV345_TLV_PAYLOAD)
        assert len(usage) == 3
        assert [e.native_value for e in usage] == [0.0, 0.0, 0.0]

    @pytest.mark.asyncio
    async def test_htv405_zones_read_unknown_when_the_frame_omits_usage(self):
        """The 4-zone capture carries no usage records: four entities, all unknown.

        Creating them anyway is the deliberate choice - an entity reading
        unknown says "this zone reports no usage", where a missing entity
        would read as "this zone was not reported at all".
        """
        usage = await self._setup(models.HTV405FRF, SAMPLE_HTV405_TLV_PAYLOAD)
        assert len(usage) == 4
        assert all(e.native_value is None for e in usage)
        assert all(e.extra_state_attributes["last_usage_counts"] is None for e in usage)

    @pytest.mark.asyncio
    async def test_htv445_reads_usage_on_the_one_zone_that_reported_it(self):
        """The HTV445FRF capture carries usage on zone 4 only, so the other three read zero."""
        usage = await self._setup(models.HTV445FRF, SAMPLE_HTV445_TLV_PAYLOAD)
        assert len(usage) == 4
        assert [e.native_value for e in usage] == [0.0, 0.0, 0.0, pytest.approx(0.232)]
        assert [e.extra_state_attributes["last_usage_counts"] for e in usage] == [0, 0, 0, 116]


class TestWiderValveFamilyRunDurationEntities:
    """The 3- and 4-zone family members get the same per-zone run-duration entities."""

    @staticmethod
    async def _setup(model, payload):
        """Run platform setup for this model, returning only the run-duration entities it registered."""
        sensor_key = "100_200_1"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=model,
            sub_name="Valve",
            data=decode_htv213frf_valve(payload),
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        return [e for e in captured if isinstance(e, RainPointZoneRunDurationSensor)]

    @pytest.mark.asyncio
    async def test_htv345_gets_one_duration_entity_per_zone_in_ascending_order(self):
        """The 3-zone capture yields three duration entities, numbered 1 through 3, all idle."""
        durations = await self._setup(models.HTV345FRF, SAMPLE_HTV345_TLV_PAYLOAD)
        assert len(durations) == 3
        assert [e._zone_num for e in durations] == [1, 2, 3]
        assert [e.native_value for e in durations] == [0, 0, 0]

    @pytest.mark.asyncio
    async def test_htv405_gets_one_duration_entity_per_zone_in_ascending_order(self):
        """The 4-zone capture yields four duration entities, numbered 1 through 4, all idle, no gap and no extra."""
        durations = await self._setup(models.HTV405FRF, SAMPLE_HTV405_TLV_PAYLOAD)
        assert len(durations) == 4
        assert [e._zone_num for e in durations] == [1, 2, 3, 4]
        assert [e.native_value for e in durations] == [0, 0, 0, 0]

    @pytest.mark.asyncio
    async def test_htv445_gets_one_duration_entity_per_zone_in_ascending_order(self):
        """The HTV445FRF capture yields four duration entities, numbered 1 through 4, all idle."""
        durations = await self._setup(models.HTV445FRF, SAMPLE_HTV445_TLV_PAYLOAD)
        assert len(durations) == 4
        assert [e._zone_num for e in durations] == [1, 2, 3, 4]
        assert [e.native_value for e in durations] == [0, 0, 0, 0]


class TestZoneRunDurationAcrossAFailedPoll:
    """The new run-duration entity, proven end to end across a failed poll.

    Drives the real construct-then-first-refresh-then-setup-then-refresh
    order rather than injecting a coordinator.data snapshot, the same
    discipline TestSilentEntityAppearsWithinTheSession uses and for the same
    reason: a snapshot pre-set past whatever threshold matters can certify
    behaviour a live sequence never reaches.
    """

    _MID = 200
    _ADDR = 1
    _SENSOR_KEY = "100_200_1"

    @classmethod
    def _hub_record(cls):
        """One real HTV245 hub record listing its single zone-bearing child."""
        return {
            "mid": cls._MID,
            "name": "Hub A",
            "deviceName": "d",
            "productKey": "pk",
            "homeName": "H",
            "subDevices": [{"addr": cls._ADDR, "name": "Valve", "model": models.HTV245FRF, "softVer": "127"}],
        }

    @classmethod
    def _status(cls):
        """A multipleDeviceStatus reading for the hub: zone 1 closed, zone 2 mid-run."""
        return [
            {
                "mid": cls._MID,
                "subDeviceStatus": [{"id": "D01", "value": SAMPLE_HTV245_FULL_ZONE2_ACTIVE_PAYLOAD, "time": 1785420002247}],
            }
        ]

    @classmethod
    def _build(cls):
        """Return (coordinator, hass, entry, client) for one real HTV245 hub."""
        client = AsyncMock()
        client.get_devices_by_hid.return_value = [cls._hub_record()]
        client.get_multiple_device_status.return_value = cls._status()

        entry = MagicMock()
        entry.entry_id = "test_entry"
        entry.data = {CONF_HIDS: [100]}
        entry.options = {}

        hass = MagicMock()
        hass.data = {DOMAIN: {"test_entry": {}}}

        coordinator = RainPointCoordinator(hass, client, entry)
        hass.data[DOMAIN]["test_entry"]["coordinator"] = coordinator
        return coordinator, hass, entry, client

    @staticmethod
    def _durations(captured):
        """Return every RainPointZoneRunDurationSensor offered so far, in capture order."""
        return [e for e in captured if isinstance(e, RainPointZoneRunDurationSensor)]

    @pytest.mark.asyncio
    async def test_run_duration_survives_a_failed_poll(self):
        """Construct, first refresh, setup, then a failing refresh, asserted between every step."""
        coordinator, hass, entry, client = self._build()
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await coordinator.async_config_entry_first_refresh()
        await async_setup_entry(hass, entry, async_add_entities)

        durations = self._durations(captured)
        assert len(durations) == 2
        assert [e.native_value for e in durations] == [0, 2940]
        assert durations[0]._attr_unique_id == "rainpoint_100_200_1_zone1_run_duration"
        assert durations[0]._attr_name == "Zone 1 Run Duration"

        data_before = coordinator.data
        client.get_multiple_device_status.side_effect = RainPointApiError("boom")

        await coordinator.async_refresh()

        assert coordinator.last_update_success is False
        assert coordinator.data is data_before
        assert [e.native_value for e in durations] == [0, 2940]
        assert all(entity.available for entity in durations)


class TestTheStubsFailedPollContract:
    """The shared coordinator stub's failed-poll behaviour, proven against a real RainPointCoordinator.

    Each case mirrors a documented real DataUpdateCoordinator behaviour
    rather than an invented one: optimistic last_update_success at
    construction, ConfigEntryNotReady from a failed first refresh,
    UpdateFailed swallowed by a later refresh with the previous data kept
    and every listener still notified, last_update_success restored by a
    following success, and a genuinely unexpected exception still
    propagating rather than being silently absorbed.
    """

    _MID = 200
    _ADDR = 1

    @classmethod
    def _hub_record(cls):
        """One real HTV245 hub record listing its single zone-bearing child."""
        return {
            "mid": cls._MID,
            "name": "Hub A",
            "deviceName": "d",
            "productKey": "pk",
            "homeName": "H",
            "subDevices": [{"addr": cls._ADDR, "name": "Valve", "model": models.HTV245FRF, "softVer": "127"}],
        }

    @classmethod
    def _status(cls, value=SAMPLE_HTV245_TLV_PAYLOAD):
        """A multipleDeviceStatus reading for the hub carrying this raw value."""
        return [{"mid": cls._MID, "subDeviceStatus": [{"id": "D01", "value": value, "time": 1785420002247}]}]

    @classmethod
    def _build(cls):
        """Return (coordinator, hass, entry, client) for one real HTV245 hub, unrefreshed."""
        client = AsyncMock()
        client.get_devices_by_hid.return_value = [cls._hub_record()]
        client.get_multiple_device_status.return_value = cls._status()

        entry = MagicMock()
        entry.entry_id = "test_entry"
        entry.data = {CONF_HIDS: [100]}
        entry.options = {}

        hass = MagicMock()
        hass.data = {DOMAIN: {"test_entry": {}}}

        coordinator = RainPointCoordinator(hass, client, entry)
        hass.data[DOMAIN]["test_entry"]["coordinator"] = coordinator
        return coordinator, hass, entry, client

    @pytest.mark.asyncio
    async def test_constructed_and_never_refreshed_starts_optimistic(self):
        """A coordinator that has never refreshed reads last_update_success True and data None."""
        coordinator, _hass, _entry, _client = self._build()
        assert coordinator.last_update_success is True
        assert coordinator.data is None

    @pytest.mark.asyncio
    async def test_first_refresh_failure_raises_config_entry_not_ready(self):
        """A first refresh whose update fails raises ConfigEntryNotReady and leaves no data."""
        from homeassistant.exceptions import ConfigEntryNotReady

        coordinator, _hass, _entry, client = self._build()
        client.get_multiple_device_status.side_effect = RainPointApiError("boom")

        with pytest.raises(ConfigEntryNotReady):
            await coordinator.async_config_entry_first_refresh()

        assert coordinator.last_update_success is False
        assert coordinator.data is None

    @pytest.mark.asyncio
    async def test_mid_session_failure_keeps_previous_data_and_still_notifies_listeners(self):
        """A refresh failing after a good first refresh does not raise, keeps data, and still notifies."""
        coordinator, _hass, _entry, client = self._build()
        await coordinator.async_config_entry_first_refresh()
        data_before = coordinator.data

        notified = []
        coordinator.async_add_listener(lambda: notified.append(True))

        client.get_multiple_device_status.side_effect = RainPointApiError("boom")
        await coordinator.async_refresh()

        assert coordinator.last_update_success is False
        assert coordinator.data is data_before
        assert notified == [True]

    @pytest.mark.asyncio
    async def test_a_successful_refresh_after_a_failure_restores_success_and_replaces_data(self):
        """A refresh that succeeds after a prior failure sets last_update_success back to True and swaps data."""
        coordinator, _hass, _entry, client = self._build()
        await coordinator.async_config_entry_first_refresh()

        client.get_multiple_device_status.side_effect = RainPointApiError("boom")
        await coordinator.async_refresh()
        assert coordinator.last_update_success is False
        failed_data = coordinator.data

        client.get_multiple_device_status.side_effect = None
        client.get_multiple_device_status.return_value = self._status(SAMPLE_HTV245_FULL_ZONE2_ACTIVE_PAYLOAD)
        await coordinator.async_refresh()

        assert coordinator.last_update_success is True
        assert coordinator.data is not failed_data
        zones = coordinator.data["sensors"]["100_200_1"]["data"]["zones"]
        assert zones[2]["duration_seconds"] == 2940

    @pytest.mark.asyncio
    async def test_a_non_update_failed_exception_still_propagates(self):
        """An exception the coordinator's own update path never wraps into UpdateFailed still escapes async_refresh."""
        coordinator, _hass, _entry, _client = self._build()
        coordinator._async_update_data = AsyncMock(side_effect=RuntimeError("not an UpdateFailed"))

        with pytest.raises(RuntimeError):
            await coordinator.async_refresh()

    @pytest.mark.asyncio
    async def test_available_across_a_failed_poll_is_characterized_not_changed(self):
        """A sub-device entity keeps reading available through a failed poll: a pinned fact, not a fix.

        RainPointSubDeviceEntity.available replaces
        homeassistant.helpers.update_coordinator.CoordinatorEntity.available
        wholesale and drops its last_update_success term, so a sub-device
        entity shows its last reading as available through a poll failure
        rather than flipping to unavailable. This test records that current
        behaviour; whether it is right is a separate backlog question, and
        it is deliberately left unchanged.
        """
        coordinator, hass, entry, client = self._build()
        await coordinator.async_config_entry_first_refresh()

        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        durations = [e for e in captured if isinstance(e, RainPointZoneRunDurationSensor)]
        assert durations, "the setup produced no run-duration entity, so this test proves nothing"

        client.get_multiple_device_status.side_effect = RainPointApiError("boom")
        await coordinator.async_refresh()

        assert coordinator.last_update_success is False
        assert all(entity.available for entity in durations)


class TestRunDurationUniqueIdDisjointness:
    """No unique_id collides across the platforms that build entities for one HTV245 key.

    binary_sensor.py builds nothing for the valve family (it is HIC801W
    station-only), and switch.py builds only hub-level switches here because
    entry.options leaves generic controls off, so sensor, number and valve are
    the whole set for this model. The expected set is written out explicitly
    rather than only counted, so a future rename of any one id fails here.
    """

    _SENSOR_KEY = "100_200_1"

    @classmethod
    def _entry(cls):
        """One HTV245 key reporting a single zone, enough to exercise all three platforms."""
        return make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=models.HTV245FRF,
            sub_name="Valve",
            data={
                "type": "valve_hub",
                "zones": {1: {"open": False, "duration_seconds": 0, "last_usage_counts": 0, "last_usage_gallons": 0.0}},
                "rssi_dbm": -37,
                "battery_percent": 100,
            },
        )

    @pytest.mark.asyncio
    async def test_no_id_collides_and_every_pre_phase_id_survives(self):
        """Collect every unique_id sensor, number, and valve build for the key; compare against the exact expected set."""
        from custom_components.rainpoint.number import async_setup_entry as number_async_setup_entry
        from custom_components.rainpoint.valve import async_setup_entry as valve_async_setup_entry

        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={self._SENSOR_KEY: self._entry()}))
        hass, entry = _make_hass(coordinator)

        sensor_captured: list = []
        number_captured: list = []
        valve_captured: list = []
        await async_setup_entry(hass, entry, MagicMock(side_effect=lambda ents, **kw: sensor_captured.extend(ents)))
        await number_async_setup_entry(hass, entry, MagicMock(side_effect=lambda ents, **kw: number_captured.extend(ents)))
        await valve_async_setup_entry(hass, entry, MagicMock(side_effect=lambda ents, **kw: valve_captured.extend(ents)))

        all_ids = [
            entity._attr_unique_id
            for entity in (*sensor_captured, *number_captured, *valve_captured)
            if getattr(entity, "_attr_unique_id", None)
        ]
        assert len(all_ids) == len(set(all_ids)), "a unique_id was offered by more than one entity"

        # Written explicitly, not derived, so a rename of any pre-existing id
        # (in particular the number-platform duration and the sensor-platform
        # water-used id) fails this assertion rather than silently passing.
        expected = {
            "rainpoint_100_200_1_rssi",
            "rainpoint_100_200_1_raw_payload",
            "rainpoint_100_200_1_catalog_readings",
            "rainpoint_100_200_1_zone1_water_used",
            "rainpoint_100_200_1_zone1_run_duration",
            "rainpoint_100_200_1_zone1_duration",
            "rainpoint_100_200_1_zone1",
        }
        assert set(all_ids) == expected


class TestZoneRunDurationLateArrival:
    """A zone appearing for the first time on an already-added key gets no new entity this session.

    _LateSensorEntityAdder's add-once gate is per sensor key, not per zone, so
    a key that already has its model entities never triggers a second
    collect() call to react to a newly-reported zone. This is
    RainPointZoneWaterUsageSensor's existing behaviour, exercised here for
    the run-duration entity because both are built by the same factory and
    gated by the same key.
    """

    _ONE_ZONE_TLV_PAYLOAD = "11#18dc0119d80025ad3c00"
    """Hand-built HTV245 TLV frame reporting zone 1 closed with a 60 second run duration, and no zone 2 record at all."""

    @staticmethod
    def _hub_record(mid=200, addr=1):
        return {
            "mid": mid,
            "name": "Hub A",
            "deviceName": "d",
            "productKey": "pk",
            "homeName": "H",
            "subDevices": [{"addr": addr, "name": "Valve", "model": models.HTV245FRF, "softVer": "127"}],
        }

    @staticmethod
    def _status(value, mid=200, sid="D01"):
        return [{"mid": mid, "subDeviceStatus": [{"id": sid, "value": value, "time": 1785420002247}]}]

    @pytest.mark.asyncio
    async def test_a_zone_added_mid_session_grows_no_new_entity(self):
        """One zone at first refresh, a second zone at a later refresh: the key gates the addition, not the zone."""
        client = AsyncMock()
        client.get_devices_by_hid.return_value = [self._hub_record()]
        client.get_multiple_device_status.return_value = self._status(self._ONE_ZONE_TLV_PAYLOAD)

        entry = MagicMock()
        entry.entry_id = "test_entry"
        entry.data = {CONF_HIDS: [100]}
        entry.options = {}

        hass = MagicMock()
        hass.data = {DOMAIN: {"test_entry": {}}}

        coordinator = RainPointCoordinator(hass, client, entry)
        hass.data[DOMAIN]["test_entry"]["coordinator"] = coordinator

        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await coordinator.async_config_entry_first_refresh()
        await async_setup_entry(hass, entry, async_add_entities)

        first_durations = [e for e in captured if isinstance(e, RainPointZoneRunDurationSensor)]
        assert len(first_durations) == 1
        assert first_durations[0]._attr_unique_id == "rainpoint_100_200_1_zone1_run_duration"
        assert first_durations[0].native_value == 60

        client.get_multiple_device_status.return_value = self._status(SAMPLE_HTV245_TLV_PAYLOAD)
        await coordinator.async_refresh()

        assert [e for e in captured if isinstance(e, RainPointZoneRunDurationSensor)] == first_durations
        assert first_durations[0].native_value == 60


class TestHtv210bDispatch:
    """The HTV210B gets signal + per-zone state sensors, no usage entities."""

    @staticmethod
    def _entry(zones):
        """Build an HTV210B sensor entry carrying zones."""
        return make_sensor_entry(
            hid=100,
            mid=200,
            addr=3,
            model=models.HTV210B,
            sub_name="BT Valve",
            data={"type": "valve_hub", "zones": zones, "rssi_dbm": -76, "battery_percent": 100},
        )

    async def _setup(self, zones):
        """Run sensor setup for an HTV210B entry and capture the created entities."""
        sensor_key = "100_200_3"
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: self._entry(zones)}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        return captured

    @pytest.mark.asyncio
    async def test_creates_diagnostics_and_one_state_sensor_per_zone(self):
        """Two zones yield signal, two state sensors, and the raw payload sensor."""
        zones = {
            1: {"open": False, "duration_seconds": 0, "state_raw": 0x00, "event_time": None},
            2: {"open": False, "duration_seconds": 0, "state_raw": 0x00, "event_time": None},
        }
        captured = await self._setup(zones)
        assert len([e for e in captured if isinstance(e, RainPointRSSISensor)]) == 1
        states = [e for e in captured if isinstance(e, RainPointZoneStateSensor)]
        assert len(states) == 2
        assert states[0]._attr_unique_id == "rainpoint_100_200_3_zone1_state"
        assert states[0]._attr_name == "Zone 1 State"
        # The sub-device's own info, not a stand-in, reached this entity.
        assert states[0].device_info["manufacturer"] == "RainPoint"
        # RSSI + 2 zone states + raw payload + catalog coverage, nothing else.
        assert len(captured) == 5
        rssi = next(e for e in captured if isinstance(e, RainPointRSSISensor))
        assert rssi._attr_unique_id == "rainpoint_100_200_3_rssi"
        assert rssi.native_value == -76
        assert rssi.device_info["manufacturer"] == "RainPoint"

    @pytest.mark.asyncio
    async def test_no_usage_entities_for_this_model(self):
        """No flow meter: the usage entity the HTV213 factory adds must not appear."""
        zones = {1: {"open": False, "duration_seconds": 0, "state_raw": 0x00, "event_time": None}}
        captured = await self._setup(zones)
        assert [e for e in captured if isinstance(e, RainPointZoneWaterUsageSensor)] == []

    @pytest.mark.asyncio
    async def test_malformed_zones_still_yield_diagnostics(self):
        """A decode without a usable zones dict still produces the signal sensor."""
        sensor_key = "100_200_3"
        sensor_info = make_sensor_entry(
            hid=100,
            mid=200,
            addr=3,
            model=models.HTV210B,
            sub_name="BT Valve",
            data={"type": "valve_hub", "rssi_dbm": -76, "battery_percent": 100},
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        assert [e for e in captured if isinstance(e, RainPointZoneStateSensor)] == []
        assert len(captured) == 3


class TestHic801wDispatch:
    """The HIC801W gets exactly the five sensor.py entities the factory names
    (Current Station, Run Duration, Run Ends At, Program Stations, Program
    Stations Completed), no RSSI diagnostic (the platform has no reading for
    it), and no generic or unsupported fallback."""

    @staticmethod
    def _entry(current_station=3):
        """Build an HIC801W sensor entry with a decoded happy-path payload."""
        return make_sensor_entry(
            hid=100,
            mid=200,
            addr=3,
            model=models.HIC801W,
            sub_name="Irrigation Controller",
            data={
                "type": "irrigation_controller",
                "rssi_dbm": None,
                "raw_bytes": b"",
                "current_station": current_station,
                "program_stations": [1, 2, 3],
                "program_stations_completed": [1],
                "run_duration_seconds": 60,
                "run_ends_at": "2026-08-10T20:28:04",
                "decoder": "hic801w_hex",
            },
        )

    async def _setup(self, current_station=3):
        """Run sensor setup for an HIC801W entry and capture the created entities."""
        sensor_key = "100_200_3"
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: self._entry(current_station)}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        return captured

    @pytest.mark.asyncio
    async def test_creates_exactly_one_of_each_locked_sensor_plus_raw_payload(self):
        """One of each of the five sensor.py entities, in the locked
        unique-ID order, plus the unconditional raw payload diagnostic,
        nothing else."""
        captured = await self._setup()
        stations = [e for e in captured if isinstance(e, RainPointHicCurrentStationSensor)]
        assert len(stations) == 1
        assert stations[0]._attr_unique_id == "rainpoint_100_200_3_current_station"
        assert stations[0]._attr_name == "Current Station"
        assert len([e for e in captured if isinstance(e, RainPointHicRunDurationSensor)]) == 1
        assert len([e for e in captured if isinstance(e, RainPointHicRunEndsAtSensor)]) == 1
        assert len([e for e in captured if isinstance(e, RainPointHicProgramStationsSensor)]) == 1
        assert len([e for e in captured if isinstance(e, RainPointHicProgramStationsCompletedSensor)]) == 1
        assert len([e for e in captured if isinstance(e, RainPointRawPayloadSensor)]) == 1
        assert len(captured) == 7

    @pytest.mark.asyncio
    async def test_make_hic801w_entities_emits_its_suffixes_in_declared_order(self):
        """_make_hic801w_entities returns the five sensors in the order its
        docstring declares, so the emitted unique-ID suffixes read in that
        same sequence."""
        captured = await self._setup()
        hic_classes = (
            RainPointHicCurrentStationSensor,
            RainPointHicRunDurationSensor,
            RainPointHicRunEndsAtSensor,
            RainPointHicProgramStationsSensor,
            RainPointHicProgramStationsCompletedSensor,
        )
        hic_entities = [e for e in captured if isinstance(e, hic_classes)]
        hic_suffixes = [e._attr_unique_id.removeprefix("rainpoint_100_200_3_") for e in hic_entities]
        assert hic_suffixes == [
            "current_station",
            "run_duration",
            "run_ends_at",
            "program_stations",
            "program_stations_completed",
        ]

    @pytest.mark.asyncio
    async def test_no_rssi_unknown_or_zone_state_entities(self):
        """No diagnostic pair and no fallback entity: this model has a real
        factory, so RainPointUnknownSensor must never appear for it either."""
        captured = await self._setup()
        assert [e for e in captured if isinstance(e, RainPointRSSISensor)] == []
        assert [e for e in captured if isinstance(e, RainPointUnknownSensor)] == []
        assert [e for e in captured if isinstance(e, RainPointZoneStateSensor)] == []

    @pytest.mark.asyncio
    async def test_current_station_unique_id_is_the_base_slug_plus_its_suffix(self):
        """RainPointHicCurrentStationSensor's id is the base slug for this
        fixture's hid/mid/addr followed by _current_station."""
        captured = await self._setup()
        stations = [e for e in captured if isinstance(e, RainPointHicCurrentStationSensor)]
        assert stations[0]._attr_unique_id == "rainpoint_100_200_3_current_station"


_HIC801W_DATA_MISSING = object()


class TestHicCurrentStationSensor:
    """native_value's four branches, driven directly against constructed
    entities rather than through platform setup."""

    @staticmethod
    def _sensor(current_station):
        sensor_key = "100_200_3"
        entry = make_sensor_entry(
            hid=100,
            mid=200,
            addr=3,
            model=models.HIC801W,
            sub_name="Irrigation Controller",
            data=None
            if current_station is _HIC801W_DATA_MISSING
            else {"type": "irrigation_controller", "current_station": current_station},
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: entry}))
        return RainPointHicCurrentStationSensor(coordinator, sensor_key, entry, "100_200_3")

    def test_idle_reads_none_string(self):
        """b0 == 0 reads the declared ENUM option "none", not a numeric 0."""
        assert self._sensor(0).native_value == "none"

    def test_in_range_station_reads_its_number_as_a_string(self):
        """b0 in 1..8 reads str(b0)."""
        assert self._sensor(5).native_value == "5"

    def test_out_of_range_station_reads_no_state(self):
        """A current_station outside the closed 0..8 option list yields no
        state rather than a fabricated new option string."""
        assert self._sensor(9).native_value is None

    def test_missing_data_reads_no_state(self):
        """A failed shape check leaves current_station absent, which
        must read as no state rather than "none"."""
        assert self._sensor(_HIC801W_DATA_MISSING).native_value is None


class TestHicRunTimingSensors:
    """RainPointHicRunDurationSensor and RainPointHicRunEndsAtSensor, driven
    through decode_hic801w on the real committed frames so a change to
    either field's reading fails here too, not just in test_decoders.py."""

    @staticmethod
    def _entities(raw_payload):
        """Decode one raw HIC801W frame and build both run-timing sensors for it."""
        sensor_key = "100_200_3"
        decoded = decode_hic801w_as_stored(raw_payload)
        entry = make_sensor_entry(
            hid=100,
            mid=200,
            addr=3,
            model=models.HIC801W,
            sub_name="Irrigation Controller",
            data=decoded,
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: entry}))
        duration = RainPointHicRunDurationSensor(coordinator, sensor_key, entry, "100_200_3")
        ends_at = RainPointHicRunEndsAtSensor(coordinator, sensor_key, entry, "100_200_3")
        return decoded, duration, ends_at

    def test_run_duration_on_the_reporters_st3_frame(self):
        """STA_DURATION 0x3C little-endian is 60 seconds."""
        _, duration, _ = self._entities(SAMPLE_HIC801W_REPORTER_FRAMES["2026-08-10 st3"])
        assert duration.native_value == 60

    def test_run_duration_on_the_second_units_zone_3_frame(self):
        """A longer real-world duration than the reporter's one-minute sweep."""
        _, duration, _ = self._entities(SAMPLE_HIC801W_SECOND_UNIT_FRAMES["unit2 zone 3"])
        assert duration.native_value == 36000

    def test_run_ends_at_on_the_reporters_st3_frame_is_tz_aware_and_matches_the_wall_clock(self):
        """The comparison strips tzinfo before comparing so the test does not
        encode the harness's default timezone as a contract: only that a
        timezone is attached, and that the naive wall-clock fields are the
        ones the ground-truth document records."""
        _, _, ends_at = self._entities(SAMPLE_HIC801W_REPORTER_FRAMES["2026-08-10 st3"])
        result = ends_at.native_value
        assert result is not None
        assert result.tzinfo is not None
        assert result.replace(tzinfo=None) == datetime(2026, 8, 10, 20, 28, 4)

    def test_idle_frame_reads_zero_duration_and_no_run_ends_at(self):
        """Also asserts the decoder's own run_ends_at is None for this frame,
        so the test would still fail if a future change moved the sentinel
        suppression out of the decoder and into the entity, where a second
        code path could miss it."""
        decoded, duration, ends_at = self._entities(SAMPLE_HIC801W_IDLE_PAYLOAD)
        assert decoded["run_ends_at"] is None
        assert duration.native_value == 0
        assert ends_at.native_value is None

    def test_rejected_frame_reads_no_state_on_both_sensors_but_stays_available(self):
        """A failed shape check (STA_WATER_ZONES b3 mutated non-zero)
        yields no state on either sensor, and both stay available because the
        coordinator stores the decode-error marker rather than None."""
        mutated = SAMPLE_HIC801W_STATION3_PAYLOAD.replace("F703FF0300F9", "F703FF0301F9")
        assert mutated != SAMPLE_HIC801W_STATION3_PAYLOAD
        decoded, duration, ends_at = self._entities(mutated)
        assert decoded["type"] == DECODE_ERROR_DATA_TYPE
        assert duration.native_value is None
        assert ends_at.native_value is None
        assert duration.available is True
        assert ends_at.available is True

    def test_run_ends_at_degrades_to_none_on_a_string_fromisoformat_cannot_parse(self):
        """Defensive guard: not a shape decode_hic801w can currently produce,
        but native_value must degrade rather than raise out of a state write."""
        sensor_key = "100_200_3"
        entry = make_sensor_entry(
            hid=100,
            mid=200,
            addr=3,
            model=models.HIC801W,
            sub_name="Irrigation Controller",
            data={"type": "irrigation_controller", "run_ends_at": "not-a-timestamp"},
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: entry}))
        ends_at = RainPointHicRunEndsAtSensor(coordinator, sensor_key, entry, "100_200_3")
        assert ends_at.native_value is None

    def test_run_duration_device_class_and_unit(self):
        assert RainPointHicRunDurationSensor._attr_device_class == SensorDeviceClass.DURATION
        assert RainPointHicRunDurationSensor._attr_native_unit_of_measurement == UnitOfTime.SECONDS

    def test_run_ends_at_device_class(self):
        assert RainPointHicRunEndsAtSensor._attr_device_class == SensorDeviceClass.TIMESTAMP

    def test_names(self):
        """Run Duration and Run Ends At each carry their own display name."""
        _, duration, ends_at = self._entities(SAMPLE_HIC801W_IDLE_PAYLOAD)
        assert duration._attr_name == "Run Duration"
        assert ends_at._attr_name == "Run Ends At"

    def test_run_duration_state_class_is_measurement_and_program_sensors_are_none(self):
        """The one deliberate state-class divergence in the HIC801W entity
        set: Run Duration is a real quantity and takes MEASUREMENT, while
        both program-list sensors carry a string state and take None."""
        assert RainPointHicRunDurationSensor._attr_state_class is SensorStateClass.MEASUREMENT
        assert RainPointHicProgramStationsSensor._attr_state_class is None
        assert RainPointHicProgramStationsCompletedSensor._attr_state_class is None


class TestRenderStationList:
    """The three-way distinction _render_station_list guarantees, pinned in
    one place: None in, None out; [] in, "none" out; a populated list joins
    ascending and comma-space separated."""

    def test_none_in_none_out(self):
        assert _render_station_list(None) is None

    def test_empty_list_in_none_string_out(self):
        assert _render_station_list([]) == "none"

    def test_single_station_in_bare_number_out(self):
        assert _render_station_list([1]) == "1"

    def test_multiple_stations_join_ascending_comma_space(self):
        assert _render_station_list([1, 2, 3, 4]) == "1, 2, 3, 4"

    def test_rendering_preserves_the_order_it_is_given(self):
        """The renderer joins in the order it receives and never sorts.

        The ascending guarantee belongs to _hic801w_stations_from_mask and is
        pinned there directly. This pins the other half of that seam: a sort
        added here would hide a regression in the decoder's ordering behind a
        renderer that quietly corrects it, so the two tests together are what
        prove a station list reaches the entity in ascending order.
        """
        assert _render_station_list([8, 2, 5]) == "8, 2, 5"


class TestHicProgramStationSensors:
    """RainPointHicProgramStationsSensor and RainPointHicProgramStationsCompletedSensor,
    driven through decode_hic801w on the real committed frames so a change to
    either mask's reading fails here too, not just in test_decoders.py."""

    @staticmethod
    def _entities(raw_payload):
        """Decode one raw HIC801W frame and build both program-list sensors for it."""
        sensor_key = "100_200_3"
        decoded = decode_hic801w_as_stored(raw_payload)
        entry = make_sensor_entry(
            hid=100,
            mid=200,
            addr=3,
            model=models.HIC801W,
            sub_name="Irrigation Controller",
            data=decoded,
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: entry}))
        stations = RainPointHicProgramStationsSensor(coordinator, sensor_key, entry, "100_200_3")
        completed = RainPointHicProgramStationsCompletedSensor(coordinator, sensor_key, entry, "100_200_3")
        return decoded, stations, completed

    def test_program_stations_on_the_second_units_zone_1_frame(self):
        """b1 0F: a 4-station program, station 1 running, none done."""
        _, stations, _ = self._entities(SAMPLE_HIC801W_SECOND_UNIT_FRAMES["unit2 zone 1"])
        assert stations.native_value == "1, 2, 3, 4"

    def test_program_stations_on_the_second_units_zone_2_frame_is_a_single_station_run(self):
        """b1 02: a single-station run of station 2, no master-valve mask could produce this."""
        _, stations, _ = self._entities(SAMPLE_HIC801W_SECOND_UNIT_FRAMES["unit2 zone 2"])
        assert stations.native_value == "2"

    def test_program_stations_completed_on_the_reporters_st8_frame(self):
        """b2 7F: stations 1 through 7 already completed by the time station 8 runs."""
        _, _, completed = self._entities(SAMPLE_HIC801W_REPORTER_FRAMES["2026-08-10 st8"])
        assert completed.native_value == "1, 2, 3, 4, 5, 6, 7"

    def test_program_stations_completed_on_the_reporters_st1_frame_reads_none(self):
        """b2 00: the first station of a fresh program has completed nothing yet."""
        _, _, completed = self._entities(SAMPLE_HIC801W_REPORTER_FRAMES["2026-08-10 st1"])
        assert completed.native_value == "none"

    def test_idle_frame_reads_none_on_both_sensors(self):
        """An idle controller's program lists are empty (not absent), so
        both sensors read the literal "none"."""
        _, stations, completed = self._entities(SAMPLE_HIC801W_IDLE_PAYLOAD)
        assert stations.native_value == "none"
        assert completed.native_value == "none"

    def test_names(self):
        """Program Stations and Program Stations Completed each carry their own display name."""
        _, stations, completed = self._entities(SAMPLE_HIC801W_IDLE_PAYLOAD)
        assert stations._attr_name == "Program Stations"
        assert completed._attr_name == "Program Stations Completed"

    def test_rejected_frame_reads_no_state_on_either_sensor(self):
        """A failed shape check yields None (not "none") on both sensors."""
        mutated = SAMPLE_HIC801W_STATION3_PAYLOAD.replace("F703FF0300F9", "F703FF0301F9")
        assert mutated != SAMPLE_HIC801W_STATION3_PAYLOAD
        decoded, stations, completed = self._entities(mutated)
        assert decoded["type"] == DECODE_ERROR_DATA_TYPE
        assert stations.native_value is None
        assert completed.native_value is None

    def test_neither_program_class_defines_a_device_class(self):
        assert getattr(RainPointHicProgramStationsSensor, "_attr_device_class", None) is None
        assert getattr(RainPointHicProgramStationsCompletedSensor, "_attr_device_class", None) is None


class TestSilentSensorDispatch:
    """A "silent" sensor entry always yields exactly one RainPointNotReportingSensor."""

    @staticmethod
    def _silent_entry(model, **data_overrides):
        """A coordinator entry for a device the hub lists but never reports on."""
        data = {"type": SILENT_DATA_TYPE, "model": model, "silent_state": "never_reported", "last_seen": None, "missed_polls": 3}
        data.update(data_overrides)
        return make_sensor_entry(hid=100, mid=200, addr=1, model=model, sub_name="BT Valve", data=data)

    async def _setup(self, entry):
        """Run platform setup against this sensor entry, returning the entities it registered."""
        sensor_key = "100_200_1"
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: entry}))
        hass, entry_obj = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry_obj, async_add_entities)
        return captured

    @pytest.mark.asyncio
    async def test_silent_entry_yields_exactly_one_not_reporting_entity(self):
        """A model with no factory yields exactly the one diagnostic entity."""
        captured = await self._setup(self._silent_entry("MYSTERY_SILENT"))

        assert len(captured) == 1
        assert isinstance(captured[0], RainPointNotReportingSensor)
        assert captured[0]._attr_unique_id == "rainpoint_100_200_1_not_reporting"

    @pytest.mark.asyncio
    async def test_htv210b_silent_entry_yields_not_reporting_not_the_factory_pair(self):
        """models.HTV210B has a factory (_make_htv210b_entities), but a silent entry
        must never reach it: the silent dispatch runs first, so no battery/RSSI
        pair, no zone sensors, and no Raw Payload sensor appear."""
        captured = await self._setup(self._silent_entry(models.HTV210B))

        assert len(captured) == 1
        assert isinstance(captured[0], RainPointNotReportingSensor)
        assert not any(isinstance(e, RainPointRSSISensor) for e in captured)
        assert not any(isinstance(e, RainPointRawPayloadSensor) for e in captured)


def _make_not_reporting_sensor(data, sub_name="BT Valve"):
    """Build a RainPointNotReportingSensor, bypassing entity setup for unit tests."""
    return _make_sensor_base(
        RainPointNotReportingSensor,
        "100_200_1",
        data,
        sensor_info_overrides={"model": "HTV210B", "sub_name": sub_name},
    )


class TestNotReportingSensor:
    """Tests for RainPointNotReportingSensor."""

    def test_constructor_sets_unique_id_and_name_with_sub_name_present(self):
        """The entity's own name is fixed; the device page carries the sub-device identity instead."""
        coordinator = MagicMock()
        coordinator.data = {"sensors": {}}
        sensor = RainPointNotReportingSensor(coordinator, "100_200_1", {"addr": 1, "sub_name": "BT Valve"}, "100_200_1")

        assert sensor._attr_unique_id == "rainpoint_100_200_1_not_reporting"
        assert sensor._attr_name == "Not Reporting"

    def test_constructor_name_is_unaffected_by_missing_sub_name(self):
        """A nameless sub-device's own entity name is unaffected; only its device page falls back."""
        coordinator = MagicMock()
        coordinator.data = {"sensors": {}}
        sensor = RainPointNotReportingSensor(coordinator, "100_200_1", {"addr": 1}, "100_200_1")

        assert sensor._attr_name == "Not Reporting"

    def test_always_available(self):
        """The absence of a reading is exactly what this entity reports, so it
        is never itself unavailable, unlike every other entity bound to the
        same silent sensor key."""
        sensor = _make_not_reporting_sensor(None)
        assert sensor.available is True

    def test_native_value_never_reported(self):
        """The state vocabulary must distinguish never-seen from stopped."""
        sensor = _make_not_reporting_sensor({"type": SILENT_DATA_TYPE, "silent_state": "never_reported"})
        assert sensor.native_value == "never_reported"

    def test_native_value_stopped_reporting(self):
        """The state vocabulary must distinguish never-seen from stopped."""
        sensor = _make_not_reporting_sensor({"type": SILENT_DATA_TYPE, "silent_state": "stopped_reporting"})
        assert sensor.native_value == "stopped_reporting"

    def test_native_value_no_data_is_none(self):
        """No entry at all reports nothing rather than raising."""
        sensor = _make_not_reporting_sensor(None)
        assert sensor.native_value is None

    def test_recovered_device_keeps_the_entity_with_no_state(self):
        """What the README promises about recovery, pinned.

        Nothing removes this entity when the device starts reporting again:
        the add-once bookkeeping keeps the key forever and no registry
        cleanup runs. The entry it reads is simply a decoded reading now,
        which carries no silent_state, so the entity stays put, stays
        available, and reports nothing. The README says exactly that, and
        used to claim the entity was cleared alongside the Repairs issue.
        """
        sensor = _make_not_reporting_sensor({"type": SILENT_DATA_TYPE, "silent_state": "never_reported"})
        assert sensor.native_value == "never_reported"

        sensor.coordinator.data["sensors"][sensor._sensor_key]["data"] = {
            "type": "valve",
            "zone1_state": "closed",
        }

        assert sensor.native_value is None
        assert sensor.available is True

    def test_extra_state_attributes_carries_model_last_seen_missed_polls(self):
        """The attributes are the evidence a maintainer needs from a report."""
        sensor = _make_not_reporting_sensor(
            {
                "type": SILENT_DATA_TYPE,
                "model": "HTV210B",
                "silent_state": "stopped_reporting",
                "last_seen": "2026-01-01T00:00:00+00:00",
                "missed_polls": 5,
            }
        )
        attrs = sensor.extra_state_attributes
        assert attrs["model"] == "HTV210B"
        assert attrs["last_seen"] == "2026-01-01T00:00:00+00:00"
        assert attrs["missed_polls"] == 5

    def test_report_url_carries_model_and_no_status_marker(self):
        """report_url is the same one-click report path an unsupported payload gets,
        except the payload field states plainly there is no payload."""
        sensor = _make_not_reporting_sensor({"type": SILENT_DATA_TYPE, "silent_state": "never_reported"})
        attrs = sensor.extra_state_attributes

        assert "report_url" in attrs
        assert "template=new_device.yml" in attrs["report_url"]
        assert "model=HTV210B" in attrs["report_url"]
        assert "returns+no+status" in attrs["report_url"]
        assert "instructions" in attrs

    def test_report_url_includes_model_code_when_known(self):
        """A model string can map to several modelCodes, so the code disambiguates."""
        sensor = _make_sensor_base(
            RainPointNotReportingSensor,
            "100_200_1",
            {"type": SILENT_DATA_TYPE, "silent_state": "never_reported"},
            sensor_info_overrides={"model": "HTV210B", "model_code": 360, "sub_name": "BT Valve"},
        )
        assert "model_code=360" in sensor.extra_state_attributes["report_url"]

    def test_report_url_omits_model_code_when_absent(self):
        """An unknown code must be omitted rather than sent as a literal None."""
        sensor = _make_not_reporting_sensor({"type": SILENT_DATA_TYPE, "silent_state": "never_reported"})
        assert "model_code=" not in sensor.extra_state_attributes["report_url"]

    def test_report_url_is_computed_once_across_reads(self, monkeypatch):
        """The URL's inputs are fixed at construction, so a repeat read must cost nothing."""
        import custom_components.rainpoint.sensor as sensor_module

        calls = []

        def _counting(model, raw_value, model_code=None, *, payload_note=None):
            """Replace _build_new_device_issue_url, recording the full argument tuple."""
            calls.append((model, raw_value, model_code, payload_note))
            return "https://example.invalid/report"

        monkeypatch.setattr(sensor_module, "_build_new_device_issue_url", _counting)
        sensor = _make_not_reporting_sensor({"type": SILENT_DATA_TYPE, "silent_state": "never_reported"})

        first = sensor.extra_state_attributes["report_url"]
        second = sensor.extra_state_attributes["report_url"]

        assert first == second == "https://example.invalid/report"
        assert len(calls) == 1
        assert calls[0] == ("HTV210B", None, None, sensor_module.NO_STATUS_PAYLOAD_MARKER)


class TestZoneStateSensor:
    """The read-only per-zone open/closed enum sensor."""

    @staticmethod
    def _entry(zones):
        """Build an HTV210B sensor entry carrying zones."""
        return make_sensor_entry(
            hid=100,
            mid=200,
            addr=3,
            model=models.HTV210B,
            sub_name="BT Valve",
            data={"type": "valve_hub", "zones": zones, "rssi_dbm": -76, "battery_percent": 100},
        )

    async def _first_state(self, zones):
        """Set up an HTV210B entry and return its first zone state sensor."""
        sensor_key = "100_200_3"
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: self._entry(zones)}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        return next(e for e in captured if isinstance(e, RainPointZoneStateSensor))

    @pytest.mark.asyncio
    async def test_running_zone_reads_open_with_run_attributes(self):
        """A running zone reads open and carries its run details as attributes."""
        zones = {1: {"open": True, "duration_seconds": 120, "state_raw": 0x21, "event_time": "2026-07-29T19:08:17"}}
        state = await self._first_state(zones)
        assert state.native_value == "open"
        attrs = state.extra_state_attributes
        assert attrs["zone"] == 1
        assert attrs["duration_seconds"] == 120
        assert attrs["event_time"] == "2026-07-29T19:08:17"
        assert attrs["state_raw"] == 0x21

    @pytest.mark.asyncio
    async def test_idle_zone_reads_closed(self):
        """An idle zone reads closed even with the latched high bit set."""
        zones = {1: {"open": False, "duration_seconds": 0, "state_raw": 0x20, "event_time": None}}
        state = await self._first_state(zones)
        assert state.native_value == "closed"

    @pytest.mark.asyncio
    async def test_is_an_enum_outside_long_term_statistics(self):
        """Enum device class with exactly the two states; no state class to record."""
        zones = {1: {"open": False, "duration_seconds": 0, "state_raw": 0x00, "event_time": None}}
        state = await self._first_state(zones)
        assert state._attr_device_class == SensorDeviceClass.ENUM
        assert state._attr_options == ["closed", "open"]
        assert getattr(state, "_attr_state_class", None) is None

    @pytest.mark.asyncio
    async def test_missing_zone_record_reads_unknown(self):
        """A zone that drops out of a later frame reads unknown rather than stale."""
        zones = {1: {"open": True, "duration_seconds": 120, "state_raw": 0x21, "event_time": None}}
        state = await self._first_state(zones)
        state.coordinator.data["sensors"]["100_200_3"]["data"]["zones"] = {}
        assert state.native_value is None
        assert state.extra_state_attributes["duration_seconds"] is None

    @pytest.mark.asyncio
    async def test_malformed_zones_payload_reads_unknown(self):
        """A non-dict zones value degrades to unknown instead of raising."""
        zones = {1: {"open": True, "duration_seconds": 120, "state_raw": 0x21, "event_time": None}}
        state = await self._first_state(zones)
        state.coordinator.data["sensors"]["100_200_3"]["data"]["zones"] = ["not", "a", "dict"]
        assert state.native_value is None


# ---------------------------------------------------------------------------
# Late entity creation: the coordinator listener
# ---------------------------------------------------------------------------


def _silent_wrapper_hub_record():
    """The cloud's Bluetooth wrapper record: one child, every identity field empty.

    Empty identity fields make is_hub_record return False, so no hub entities
    are created and the captured entity list holds sub-device entities only.
    """
    return make_silent_wrapper_hub_record(model=models.HTV210B)


class TestSilentEntityAppearsWithinTheSession:
    """A device silent since before the session started still gets its entity.

    Every earlier test for this path injected a coordinator.data snapshot that
    was already past the silent debounce threshold, which is how a suite at
    full branch coverage still shipped an entity that could never be created:
    entities are built once, from the snapshot taken right after the first
    refresh, and the debounce needs three refreshes to be satisfied. So this
    drives the real order instead: construct the coordinator, first refresh,
    platform setup, then further refreshes, asserting between the steps.
    """

    @staticmethod
    def _build():
        """Return (coordinator, hass, entry, captured, async_add_entities)."""
        client = AsyncMock()
        client.get_devices_by_hid.return_value = [_silent_wrapper_hub_record()]
        # Arrived but named nobody: the debounce increments rather than the
        # outage path firing.
        client.get_multiple_device_status.return_value = [{"mid": 200, "subDeviceStatus": []}]

        entry = MagicMock()
        entry.entry_id = "test_entry"
        entry.data = {CONF_HIDS: [100]}
        # Real dicts, not MagicMock attributes: a bare MagicMock options would
        # silently enable the generic sensor path.
        entry.options = {}

        hass = MagicMock()
        hass.data = {DOMAIN: {"test_entry": {}}}

        coordinator = RainPointCoordinator(hass, client, entry)
        hass.data[DOMAIN]["test_entry"]["coordinator"] = coordinator

        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        return coordinator, hass, entry, captured, async_add_entities

    @staticmethod
    def _not_reporting(captured):
        """Return every RainPointNotReportingSensor offered so far."""
        return [e for e in captured if isinstance(e, RainPointNotReportingSensor)]

    @pytest.mark.asyncio
    async def test_entity_absent_at_setup_and_present_after_the_debounce(self):
        """The whole timeline in one body: absent at poll 1, present at poll 3, once only."""
        coordinator, hass, entry, captured, async_add_entities = self._build()

        await coordinator.async_config_entry_first_refresh()
        await async_setup_entry(hass, entry, async_add_entities)

        assert self._not_reporting(captured) == []

        await coordinator.async_refresh()
        await coordinator.async_refresh()

        assert len(self._not_reporting(captured)) == 1
        assert self._not_reporting(captured)[0]._attr_unique_id == "rainpoint_100_200_1_not_reporting"

        await coordinator.async_refresh()
        await coordinator.async_refresh()

        assert len(self._not_reporting(captured)) == 1

    @pytest.mark.asyncio
    async def test_listener_is_registered_even_with_no_entities_at_setup(self):
        """Zero entities at setup is exactly the install the late-add path exists for."""
        coordinator, hass, entry, captured, async_add_entities = self._build()

        await coordinator.async_config_entry_first_refresh()
        await async_setup_entry(hass, entry, async_add_entities)

        assert captured == []
        assert coordinator._listeners
        assert entry.async_on_unload.call_count == 2

    @pytest.mark.asyncio
    async def test_late_added_not_reporting_entity_has_no_via_device(self):
        """The real reported hardware shape: an HTV210B under the Bluetooth
        wrapper record that reports no status at all. The not-reporting
        entity is created several polls after setup by the coordinator
        listener, so this proves the parenting holds on the late-add path,
        not only on the setup-snapshot path
        TestSubDeviceParentingRealTimeline in tests/test_device.py covers."""
        coordinator, hass, entry, captured, async_add_entities = self._build()

        await coordinator.async_config_entry_first_refresh()
        await async_setup_entry(hass, entry, async_add_entities)
        await coordinator.async_refresh()
        await coordinator.async_refresh()

        not_reporting = self._not_reporting(captured)
        assert len(not_reporting) == 1
        assert "via_device" not in not_reporting[0].device_info


class TestLateSensorEntityAdder:
    """The add-once bookkeeping behind the coordinator listener."""

    @staticmethod
    def _reporting_entry():
        """A normally decoded moisture entry."""
        return make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=models.HCS026FRF,
            sub_name="Soil",
            data={"type": "moisture", "moisture_percent": 42},
        )

    @staticmethod
    def _silent_entry(model=models.HTV210B):
        """A silent entry for the same key."""
        return make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=model,
            sub_name="BT Valve",
            data={
                "type": SILENT_DATA_TYPE,
                "model": model,
                "silent_state": "never_reported",
                "last_seen": None,
                "missed_polls": 3,
            },
        )

    async def _setup(self, sensors, options=None):
        """Run platform setup and return (coordinator, captured, async_add_entities, listener)."""
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors=sensors))
        hass, entry = _make_hass(coordinator)
        if options is not None:
            entry.options = options
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)
        # The first listener is the main adder's; the second is Battery State's.
        listener = coordinator.async_add_listener.call_args_list[0][0][0]
        return coordinator, captured, async_add_entities, listener

    @pytest.mark.asyncio
    async def test_device_that_goes_quiet_after_setup_gains_its_entity(self):
        """The reporting-then-silent half of the lifecycle."""
        key = "100_200_1"
        coordinator, captured, _add, listener = await self._setup({key: self._reporting_entry()})
        before = len(captured)

        coordinator.data["sensors"][key] = self._silent_entry()
        listener()

        added = captured[before:]
        assert len(added) == 1
        assert isinstance(added[0], RainPointNotReportingSensor)
        assert added[0]._attr_unique_id == "rainpoint_100_200_1_not_reporting"

    @pytest.mark.asyncio
    async def test_a_key_that_went_quiet_is_never_given_a_second_entity(self):
        """Further updates with the same silent entry add nothing."""
        key = "100_200_1"
        coordinator, captured, _add, listener = await self._setup({key: self._reporting_entry()})

        coordinator.data["sensors"][key] = self._silent_entry()
        listener()
        after_first = len(captured)
        listener()
        listener()

        assert len(captured) == after_first

    @pytest.mark.asyncio
    async def test_silent_device_that_recovers_gains_its_model_entities(self):
        """The silent-then-reporting half: the real entity set arrives, the diagnostic is not repeated."""
        key = "100_200_1"
        coordinator, captured, _add, listener = await self._setup({key: self._silent_entry()})
        assert len(captured) == 1

        coordinator.data["sensors"][key] = self._reporting_entry()
        listener()

        added = captured[1:]
        assert any(isinstance(e, RainPointRawPayloadSensor) for e in added)
        assert len([e for e in captured if isinstance(e, RainPointNotReportingSensor)]) == 1

    @pytest.mark.asyncio
    async def test_setup_skips_a_malformed_record_without_dropping_the_valid_ones(self):
        """A bad record at setup must not abort the platform, matching valve.py and number.py.

        The listener has always filtered these; setup did not, so a single
        non-dict record would raise inside _create_sensor_entities and cost the
        installation every sensor entity rather than one.
        """
        good = "100_200_1"
        _coordinator, captured, _add, _listener = await self._setup(
            {"100_200_9": "not a dict", good: self._reporting_entry()},
        )

        assert captured
        assert all(getattr(e, "_sensor_key", None) != "100_200_9" for e in captured)

    @pytest.mark.asyncio
    async def test_a_malformed_record_is_skipped_without_stopping_the_others(self):
        """One bad record must not break late registration for every other key.

        This listener runs on every coordinator update, so raising here would
        take down the whole update rather than skipping a single entry.
        """
        good = "100_200_1"
        coordinator, captured, _add, listener = await self._setup({good: self._reporting_entry()})
        before = len(captured)

        coordinator.data["sensors"]["100_200_9"] = "not a dict"
        coordinator.data["sensors"]["100_200_2"] = self._silent_entry()
        listener()

        assert len(captured) > before
        assert all(getattr(e, "_sensor_key", None) != "100_200_9" for e in captured)

    @pytest.mark.asyncio
    async def test_an_update_that_changes_nothing_adds_nothing(self):
        """Steady-state polling must not call async_add_entities again."""
        key = "100_200_1"
        _coordinator, _captured, async_add_entities, listener = await self._setup({key: self._reporting_entry()})
        before = async_add_entities.call_count

        listener()

        assert async_add_entities.call_count == before

    @pytest.mark.asyncio
    async def test_a_key_first_seen_after_setup_is_added(self):
        """A sensors dict that was empty at setup still gains entities later."""
        key = "100_200_1"
        coordinator, captured, _add, listener = await self._setup({})
        assert captured == []
        assert coordinator.async_add_listener.call_count == 2

        coordinator.data["sensors"][key] = self._silent_entry()
        listener()

        assert len(captured) == 1
        assert isinstance(captured[0], RainPointNotReportingSensor)

    @pytest.mark.asyncio
    async def test_late_added_silent_key_yields_one_entity_with_generics_enabled(self):
        """The late path must not widen the admission the silent type string blocks."""
        key = "100_200_1"
        coordinator, captured, _add, listener = await self._setup({}, options={CONF_GENERIC_ENTITIES_ENABLED: True})

        coordinator.data["sensors"][key] = self._silent_entry()
        listener()

        assert len(captured) == 1
        assert isinstance(captured[0], RainPointNotReportingSensor)
        assert not any(isinstance(e, RainPointRSSISensor) for e in captured)
        assert not any(isinstance(e, RainPointRawPayloadSensor) for e in captured)
        assert not any(isinstance(e, generic_entities_module.RainPointGenericSensor) for e in captured)

    @pytest.mark.asyncio
    async def test_late_path_feeds_the_generic_gate_the_same_value_setup_does(self):
        """Pins the trust boundary across the new path rather than re-proving the gate."""
        key = "100_200_1"
        info = self._silent_entry()
        coordinator, _captured, _add, listener = await self._setup({})
        coordinator.data["sensors"][key] = info
        listener()

        assert (info["data"] or {}).get("type") == SILENT_DATA_TYPE
        assert (info["data"] or {}).get("type") != "unknown"
        assert generic_entities_module.build_generic_entities(coordinator, key, info, "100_200_1") == []


class TestLateSensorEntityAdderLedger:
    """What the sensor platform's adder emitted, indexed by the key that produced it.

    The two add-once sets record which keys were served but not what was
    handed to Home Assistant for them, so the removal path cannot name a
    key's rows without this. Generic rows arrive through the same collect
    call as the trusted ones, which is what makes the key govern rather than
    the namespace.
    """

    # A real committed catalog variant the generic sensor gate admits, reused
    # from tests/test_generic_entities.py rather than a monkeypatched entry,
    # so the generic half of the ledger is proven against the same ground
    # truth the generic platform is.
    _GENERIC_MODEL = "HWG004WRF"
    _GENERIC_MODEL_CODE = 34

    @staticmethod
    def _adder(generic_enabled=False):
        """Return a bare adder over a coordinator stub with no sensors."""
        coordinator = MagicMock()
        coordinator.data = make_coordinator_data(sensors={})
        return _LateSensorEntityAdder(coordinator, lambda ents: None, generic_enabled)

    @classmethod
    def _generic_entry(cls):
        """An entry for a catalog-recognized model with no hand-written decoder."""
        entry = make_sensor_entry(
            hid=100,
            mid=200,
            addr=1,
            model=cls._GENERIC_MODEL,
            sub_name="Outlet 1",
            data={
                "type": "unknown",
                "model": cls._GENERIC_MODEL,
                "raw_value": "10#00",
                "generic": {"decoder": "generic-tlv", "fields": [], "field_names": []},
            },
        )
        entry["model_code"] = cls._GENERIC_MODEL_CODE
        return entry

    def test_a_silent_then_model_emission_lands_under_one_key(self):
        """The append rule on the one platform whose key can be served twice:
        a device silent at setup and reporting later emits two disjoint entity
        sets, and both sets' rows have to be removable together."""
        adder = self._adder()
        key = "100_200_1"

        silent = adder.collect(key, TestLateSensorEntityAdder._silent_entry())
        model = adder.collect(key, TestLateSensorEntityAdder._reporting_entry())

        emitted = {e._attr_unique_id for e in silent + model}
        assert len(emitted) > 1
        assert adder.ledger.unique_ids_for(key) == frozenset(emitted)

    def test_a_suppressed_emission_records_nothing_new(self):
        """The gate runs first, so a repeat collect adds no ids to the entry."""
        adder = self._adder()
        key = "100_200_1"

        adder.collect(key, TestLateSensorEntityAdder._reporting_entry())
        first = adder.ledger.unique_ids_for(key)
        assert adder.collect(key, TestLateSensorEntityAdder._reporting_entry()) == []

        assert adder.ledger.unique_ids_for(key) == first

    def test_a_key_whose_entities_carry_no_unique_id_stays_out_of_the_ledger(self):
        """No unique_id means no registry row, so the key has nothing to remove."""
        adder = self._adder()
        adder.collect("100_200_1", TestLateSensorEntityAdder._reporting_entry())
        for entity in list(adder.ledger.unique_ids_for("100_200_1")):
            assert entity  # every real sensor entity carries one

        bare = self._adder()
        bare.ledger.record("empty", {}, [SimpleNamespace(_attr_unique_id=None)])

        assert "empty" not in bare.ledger.keys()  # noqa: SIM118 -- a named accessor, not a mapping

    def test_the_descriptor_names_the_device_after_its_key_is_gone(self):
        """The card has to name a device whose key has left the poll entirely."""
        adder = self._adder()

        adder.collect("100_200_1", TestLateSensorEntityAdder._reporting_entry())

        assert adder.ledger.descriptor_for("100_200_1")["sub_name"] == "Soil"

    def test_generic_rows_land_in_the_same_entry_as_the_trusted_ones(self):
        """The key governs, not the namespace: an aged-out key's generic rows
        are offered for removal alongside its unsupported and raw-payload
        rows, because all three came back from one collect call."""
        adder = self._adder(generic_enabled=True)
        key = "100_200_1"

        emitted = adder.collect(key, self._generic_entry())
        generic_ids = [e._attr_unique_id for e in emitted if GENERIC_UNIQUE_ID_MARKER in e._attr_unique_id]

        assert generic_ids
        recorded = adder.ledger.unique_ids_for(key)
        assert recorded == {e._attr_unique_id for e in emitted}
        assert set(generic_ids) <= recorded

    def test_forget_releases_the_generic_rows_with_the_rest_of_the_key(self):
        """The observable behind the key governing: an aged-out key's generic
        rows are dropped and re-offered exactly once alongside its trusted
        ones, without _remove_stale_generic_entities being involved at all."""
        adder = self._adder(generic_enabled=True)
        key = "100_200_1"
        first = adder.collect(key, self._generic_entry())
        generic_ids = {e._attr_unique_id for e in first if GENERIC_UNIQUE_ID_MARKER in e._attr_unique_id}
        assert generic_ids

        adder.forget(key)
        assert adder.ledger.unique_ids_for(key) == frozenset()

        second = adder.collect(key, self._generic_entry())
        reoffered = [e._attr_unique_id for e in second if GENERIC_UNIQUE_ID_MARKER in e._attr_unique_id]

        assert sorted(reoffered) == sorted(generic_ids)
        assert len(reoffered) == len(set(reoffered))


class TestLateSensorEntityAdderForget:
    """Dropping one key's record, in lockstep with an actual removal of its rows."""

    @staticmethod
    def _adder():
        """Return a bare adder over a coordinator stub with no sensors."""
        coordinator = MagicMock()
        coordinator.data = make_coordinator_data(sensors={})
        return _LateSensorEntityAdder(coordinator, lambda ents: None, False)

    def test_forget_clears_the_ledger_entry_and_both_add_once_sets(self):
        """One call, both sets, unconditionally."""
        adder = self._adder()
        key = "100_200_1"
        adder.collect(key, TestLateSensorEntityAdder._silent_entry())
        adder.collect(key, TestLateSensorEntityAdder._reporting_entry())
        assert key in adder._keys_with_silent_entity
        assert key in adder._keys_with_model_entities

        adder.forget(key)

        assert adder.ledger.unique_ids_for(key) == frozenset()
        assert adder.ledger.descriptor_for(key) == {}
        assert key not in adder._keys_with_silent_entity
        assert key not in adder._keys_with_model_entities

    def test_a_key_that_returns_after_a_forget_gains_both_entity_sets_again(self):
        """A half-forget would leave the other set permanently gating an
        emission whose rows no longer exist, so the device could never regain
        one of its two possible entity sets without a reload."""
        adder = self._adder()
        key = "100_200_1"
        adder.collect(key, TestLateSensorEntityAdder._silent_entry())
        adder.collect(key, TestLateSensorEntityAdder._reporting_entry())

        adder.forget(key)

        assert adder.collect(key, TestLateSensorEntityAdder._silent_entry()) != []
        assert adder.collect(key, TestLateSensorEntityAdder._reporting_entry()) != []

    def test_forgetting_an_unrecorded_key_is_a_no_op(self):
        """The remover calls forget on every registered adder, including the
        ones that never emitted anything for that key."""
        adder = self._adder()
        key = "100_200_1"
        adder.collect(key, TestLateSensorEntityAdder._reporting_entry())

        adder.forget("100_200_9")

        assert adder.ledger.unique_ids_for(key) != frozenset()
        assert key in adder._keys_with_model_entities

    def test_a_key_with_any_failed_row_is_held_whole(self):
        """This adder is the one that cannot express a partial forget.

        Its two add-once marks are the sensor key itself, so clearing them
        would re-offer every id under the key, including the one whose row is
        still registered and still holds its unique_id. Holding the key whole
        is the coarser cost and the recoverable one: a returning key gains
        nothing here until a reload, where releasing a live id is a collision
        Home Assistant answers by dropping the entity outright.
        """
        adder = self._adder()
        key = "100_200_1"
        recorded = {e._attr_unique_id for e in adder.collect(key, TestLateSensorEntityAdder._reporting_entry())}
        assert len(recorded) > 1

        adder.forget(key, frozenset({next(iter(recorded))}))

        assert adder.ledger.unique_ids_for(key) == recorded
        assert key in adder._keys_with_model_entities
        assert adder.collect(key, TestLateSensorEntityAdder._reporting_entry()) == []

    def test_a_failure_under_another_key_leaves_this_one_forgotten(self):
        """The held set is intersected against the key's own ids, so a failure
        recorded elsewhere in the same domain cannot gate an unrelated key."""
        adder = self._adder()
        key = "100_200_1"
        adder.collect(key, TestLateSensorEntityAdder._reporting_entry())

        adder.forget(key, frozenset({"rainpoint_100_200_9_battery"}))

        assert adder.ledger.unique_ids_for(key) == frozenset()
        assert key not in adder._keys_with_model_entities


class TestSensorAdderRegistration:
    """The sensor platform publishes its adder where the removal sweep reads."""

    @staticmethod
    def _hass_and_entry():
        """A hass/entry pair whose entry store is a real dict, not a mock."""
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={}))
        hass, entry = _make_hass(coordinator)
        return hass, entry

    @pytest.mark.asyncio
    async def test_setup_registers_exactly_the_adder_it_built(self):
        """The sweep reaches every platform's adder through one entry slot."""
        hass, entry = self._hass_and_entry()

        await async_setup_entry(hass, entry, MagicMock())

        registered = late_adders(hass.data[DOMAIN][entry.entry_id])
        assert len(registered) == 2
        assert isinstance(registered[0], _LateSensorEntityAdder)
        assert isinstance(registered[1], LateEntityAdder)
        assert {a.domain for a in registered} == {"sensor"}

    @pytest.mark.asyncio
    async def test_a_second_platforms_registration_appends(self):
        """Three platforms share one slot, and the sweep needs all three."""
        hass, entry = self._hass_and_entry()
        store = hass.data[DOMAIN][entry.entry_id]
        register_late_adder(store, "an earlier platform")

        await async_setup_entry(hass, entry, MagicMock())

        registered = late_adders(store)
        assert registered[0] == "an earlier platform"
        assert isinstance(registered[1], _LateSensorEntityAdder)


class TestFlowMeterEndToEnd:
    """The captured HCS008FRF frame, carried all the way to entity state.

    Worth its own class because the defect this model shipped with was not in
    the decoder or in the entities but between them: the placeholder wrote
    `flowtoday` while the entity read `flowtotaltoday`, and no test that
    exercised only one side could see it. Every assertion here is the number
    the reporter read off the RainPoint app in the same minute the frame was
    sent.
    """

    @pytest.mark.asyncio
    async def test_captured_frame_reaches_every_flow_entity(self):
        """Decode the real payload, run the real platform setup, read the states back."""
        from aiorainpoint import decode_flow_meter, models

        from tests.payload_samples import FLOWMETER_IDLE_HEX

        sensor_key = "233182_318806_1"
        sensor_info = make_sensor_entry(
            hid=233182,
            mid=318806,
            addr=1,
            model=models.HCS008FRF,
            sub_name="Water Flow Meter",
            data=decode_flow_meter(FLOWMETER_IDLE_HEX),
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        by_name = {entity._attr_name: entity.native_value for entity in captured}
        assert by_name["Flow Total"] == 2869.3
        assert by_name["Flow Total Today"] == 0.5
        assert by_name["Flow Last Used"] == 0.2
        assert by_name["Flow Last Used Duration"] == 17
        assert by_name["Flow Rate"] == 0.0
        assert by_name["Signal Strength"] == -79
        # No Flow Battery: STA_BAT is a low/normal flag, and the Battery Low
        # binary sensor reports it.
        assert "Flow Battery" not in by_name

    @pytest.mark.asyncio
    async def test_no_flow_entity_reads_unknown_on_a_complete_frame(self):
        """A complete frame must leave nothing unknown, which is the state the placeholder left them all in."""
        from aiorainpoint import decode_flow_meter, models

        from tests.payload_samples import FLOWMETER_FLOWING_HEX

        sensor_key = "233182_318806_1"
        sensor_info = make_sensor_entry(
            hid=233182,
            mid=318806,
            addr=1,
            model=models.HCS008FRF,
            sub_name="Water Flow Meter",
            data=decode_flow_meter(FLOWMETER_FLOWING_HEX),
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={sensor_key: sensor_info}))
        hass, entry = _make_hass(coordinator)
        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        unknown = [
            entity._attr_name for entity in captured if str(entity._attr_name).startswith("Flow") and entity.native_value is None
        ]
        assert unknown == []


class TestEveryDecodableModelIsServed:
    """A model this integration can decode must build reading entities for it.

    The unknown-model fallback returns [] unless the decode flagged the model
    unknown, so a model that decodes cleanly and has no factory builds none. That
    is how the HTV0540FRF shipped with no reading entities.
    """

    # Decodable but deliberately unserved, each with the reason it is here.
    # Empty is the goal; an entry is a known gap, not a licence to add more.
    KNOWN_UNSERVED: ClassVar[frozenset] = frozenset(
        {
            # Its frame carries no signal record, and nothing confirms its zone
            # durations match the other hubs' run duration.
            models.HTV0540FRF,
        }
    )

    @staticmethod
    def _decodable_models() -> set:
        """Every model reaching a hand-written decode."""
        return set(models.MODELS)

    @staticmethod
    def _has_factory(model: str) -> bool:
        """Look the model up the way the platform does."""
        return _factory_for(model) is not None

    def test_a_record_with_no_model_has_no_factory(self):
        """A sub-device record missing its model resolves to no factory."""
        assert _factory_for(None) is None

    def test_no_decodable_model_silently_builds_nothing(self):
        """Necessary but not sufficient: a factory can still return []."""
        unserved = {model for model in self._decodable_models() if not self._has_factory(model)}

        assert unserved - self.KNOWN_UNSERVED == set(), (
            f"{sorted(unserved - self.KNOWN_UNSERVED)} decode but have no reading entities. "
            "Add a factory to _MODEL_FACTORIES, or list the model in "
            "KNOWN_UNSERVED with the reason."
        )

    def test_the_known_gap_list_carries_nothing_already_fixed(self):
        """A stale exemption hides the next regression behind a name nobody rechecks."""
        unserved = {model for model in self._decodable_models() if not self._has_factory(model)}

        assert self.KNOWN_UNSERVED - unserved == set(), (
            f"{sorted(self.KNOWN_UNSERVED - unserved)} now build entities; drop them from KNOWN_UNSERVED."
        )

    def test_an_unserved_model_really_does_build_no_readings(self):
        """Pins what the platform produces, which the map check cannot see."""
        info = {"data": {"type": "valve_hub", "zones": {}}, "model": models.HTV0540FRF, "model_code": None}

        built = _create_sensor_entities(MagicMock(), "100_200_1", info, generic_enabled=False)

        assert [type(entity).__name__ for entity in built] == ["RainPointRawPayloadSensor"]
        assert _make_unknown_entities(MagicMock(), "100_200_1", info, "slug") == []


class TestCatalogReadingsSensor:
    """The state counts declared readings only. Counting decoded keys was tried
    and reverted: the number rose when a decode failed."""

    @staticmethod
    def _sensor(model="HTV245FRF", model_code="303", data=None, raw=None):
        info = {
            "model": model,
            "model_code": model_code,
            "data": data if data is not None else {"type": "valve", "rssi_dbm": -45, "battery_flag": 1},
        }
        if raw is not None:
            info["raw_status"] = {"value": raw}
        coordinator = MagicMock()
        coordinator.data = {"sensors": {"100_200_1": info}}
        return RainPointCatalogReadingsSensor(coordinator, "100_200_1", info, "100_200_1")

    def test_the_state_counts_what_the_catalog_declares(self):
        """Against the committed catalog, not a stub."""
        sensor = self._sensor()
        attrs = sensor.extra_state_attributes

        assert "STA_BAT" in attrs["catalog_identities"]
        assert sensor.native_value == len(attrs["catalog_identities"])

    def test_control_datapoints_are_not_counted_as_readings(self):
        """HTV245FRF declares CTL_WATER and CTL_SET_DELAY; a command is not a reading."""
        attrs = self._sensor().extra_state_attributes

        assert not [identity for identity in attrs["catalog_identities"] if not identity.startswith("STA_")]

    def test_a_rejected_frame_does_not_change_the_count(self):
        """The defect this design replaced: counting keys reported more on a
        failed frame than a good one."""
        good = self._sensor(data={"type": "hic801w", "current_station": 3, "rssi_dbm": -45})
        rejected = self._sensor(data={"type": DECODE_ERROR_DATA_TYPE, "error": "bad frame"})

        assert good.native_value == rejected.native_value

    def test_decoded_keys_are_listed_without_claiming_a_count(self):
        """No exclusion list stands behind this, so nothing here can drift."""
        attrs = self._sensor(data={"type": "valve", "raw_bytes": b"\x01", "battery_flag": 1}).extra_state_attributes

        assert attrs["decoded_keys"] == ["battery_flag", "raw_bytes", "type"]

    def test_a_model_the_catalog_does_not_carry_says_so_rather_than_zero(self):
        attrs = self._sensor(model="ZZZ-NOT-A-MODEL", model_code=None).extra_state_attributes

        assert attrs["catalog_status"] == "model_not_in_catalog"
        assert self._sensor(model="ZZZ-NOT-A-MODEL", model_code=None).native_value is None

    def test_a_model_whose_variant_the_device_did_not_identify_says_so(self):
        """HIC801W has two modelCodes declaring different identities, so without
        one the catalog cannot answer. Reporting 0 would read as "declares nothing"."""
        sensor = self._sensor(model="HIC801W", model_code=None)

        assert sensor.extra_state_attributes["catalog_status"] == "variant_not_identified"
        assert sensor.native_value is None

    def test_a_variant_that_genuinely_declares_nothing_reports_zero(self):
        """The third zero case, and the only one that is a real count."""
        sensor = self._sensor(model="HWS019WRF-V2", model_code="78")

        assert sensor.extra_state_attributes["catalog_status"] == "resolved"
        assert sensor.native_value == 0

    def test_the_model_is_read_live_rather_than_from_the_construction_snapshot(self):
        """Creation is one-shot and a key can be re-keyed to a different model.

        The re-key lands after a first read, not before it: reading first is what
        fills the cache, and a swap made before that one is picked up by a stale
        entity too. Asserting the model afterwards is the whole point of the
        property, so the timeline is the test.
        """
        sensor = self._sensor(model="HTV245FRF", model_code="303", raw=SAMPLE_HTV245_FULL_IDLE_PAYLOAD)
        assert sensor.native_value == 11

        sensor.coordinator.data = {
            "sensors": {
                "100_200_1": {
                    "model": "HWS019WRF-V2",
                    "model_code": "78",
                    "raw_status": {"value": SAMPLE_HTV245_FULL_IDLE_PAYLOAD},
                    "data": {},
                }
            }
        }

        assert sensor.native_value == 0
        assert "received_identities" not in sensor.extra_state_attributes

    def test_no_addressing_identifier_reaches_an_attribute(self):
        """The model exemption does not extend to productKey."""
        info = {
            "model": "HTV245FRF",
            "model_code": "303",
            "product_key": "SECRET_PK",
            "device_name": "MAC-A0B0C0D00003",
            "data": {"type": "valve", "battery_flag": 1},
        }
        coordinator = MagicMock()
        coordinator.data = {"sensors": {"100_200_1": info}}
        sensor = RainPointCatalogReadingsSensor(coordinator, "100_200_1", info, "100_200_1")

        rendered = repr(sensor.extra_state_attributes)

        assert "SECRET_PK" not in rendered
        assert "MAC-A0B0C0D00003" not in rendered

    def test_the_catalog_is_resolved_once_per_model_rather_than_once_per_read(self):
        """extra_state_attributes is read on every state write, so the lookup is
        cached. It is keyed on the model, not pinned for the entity's life."""
        sensor = self._sensor()

        with patch("custom_components.rainpoint.sensor.get_catalog_entry") as get_entry:
            assert sensor.extra_state_attributes is not None
            assert sensor.extra_state_attributes is not None
            assert get_entry.call_count == 1

            sensor.coordinator.data = {"sensors": {"100_200_1": {"model": "HWS019WRF-V2", "model_code": "78"}}}
            assert sensor.extra_state_attributes is not None

            assert get_entry.call_count == 2

    def test_the_frame_says_which_declared_readings_the_hardware_sends(self):
        """A real capture, since an invented frame would only prove the walk runs.

        The maintainer's HTV245FRF sends STA_ALARM and nothing reads it, and
        never sends STA_RSRP or STA_EVTIME2 at all. Those are different findings
        and only the frame tells them apart.
        """
        attrs = self._sensor(raw=SAMPLE_HTV245_FULL_IDLE_PAYLOAD).extra_state_attributes

        assert "STA_ALARM" in attrs["received_identities"]
        assert attrs["declared_not_received"] == ["STA_EVTIME2", "STA_OTHER_TOTAL", "STA_RSRP"]

    @pytest.mark.parametrize(
        "raw",
        [
            None,
            SAMPLE_HTV245_ASCII_PAYLOAD,
            "16,-84,1;0,149,0,0,0,0|0,6,0,0,0,0",
            "11#ABC",
            "11#",
        ],
        ids=[
            "no payload",
            "ascii framing",
            "ascii framing, two-digit header",
            "truncated hex body",
            "empty body",
        ],
    )
    def test_a_frame_that_cannot_be_walked_claims_nothing_either_way(self, raw):
        """Reporting an empty received set would suggest the device sent
        nothing, which is a finding this has not earned.

        Every committed ASCII capture opens with a one-character header token, so
        the hex parse rejects it for odd length and the routing is never reached.
        The two-digit case is the one that parses as hex and walks a frame the
        device never sent, so it is what the ASCII guard is actually for.
        """
        attrs = self._sensor(raw=raw).extra_state_attributes

        assert "received_identities" not in attrs
        assert "declared_not_received" not in attrs
        assert attrs["catalog_identities"]

    def test_a_model_the_catalog_does_not_carry_claims_nothing_about_its_frame(self):
        """No declared side means no comparison, however good the payload is."""
        attrs = self._sensor(model="ZZZ-NOT-A-MODEL", model_code=None, raw=SAMPLE_HTV245_FULL_IDLE_PAYLOAD).extra_state_attributes

        assert "received_identities" not in attrs

    def test_it_is_a_disabled_diagnostic_so_nobody_gets_it_unasked(self):
        sensor = self._sensor()

        assert sensor._attr_entity_registry_enabled_default is False
        assert sensor._attr_entity_category == EntityCategory.DIAGNOSTIC
        assert sensor._attr_unique_id == "rainpoint_100_200_1_catalog_readings"

    def test_name_is_catalog_readings(self):
        """The diagnostic sensor's display name is the fixed literal "Catalog Readings"."""
        assert self._sensor()._attr_name == "Catalog Readings"


# ---------------------------------------------------------------------------
# _create_hub_entities argument wiring
# ---------------------------------------------------------------------------


class TestCreateHubEntitiesArgWiring:
    """_create_hub_entities hands the same (coordinator, hub_info) pair to all
    four hub sensors; nothing here checks that a wrong pair still produces the
    right count, only that each entity actually holds its own arguments."""

    def test_the_real_coordinator_reaches_every_hub_sensor(self):
        """The same coordinator instance passed in is the one every hub entity holds."""
        hub = make_hub_info(hid=100, mid=555)
        coordinator = _make_mock_coordinator(make_coordinator_data(hubs=[hub]))

        entities = _create_hub_entities(coordinator, [hub])

        assert len(entities) == 4
        assert all(e.coordinator is coordinator for e in entities)

    def test_a_non_hub_record_is_skipped_not_aborted(self):
        """continue, not break: one bad record before a real hub must not
        swallow every hub that follows it in the list."""
        wrapper = make_silent_wrapper_hub_record()
        hub = make_hub_info(hid=100, mid=555)
        coordinator = _make_mock_coordinator(make_coordinator_data(hubs=[wrapper, hub]))

        entities = _create_hub_entities(coordinator, [wrapper, hub])

        assert len(entities) == 4

    def test_duplicate_mid_across_two_list_records_collapses_to_the_last(self):
        """Keyed by mid, not by list position: two top-level records sharing one
        mid must produce one hub's worth of entities, not two."""
        first = make_hub_info(hid=100, mid=555, name="First")
        second = make_hub_info(hid=100, mid=555, name="Second")
        coordinator = _make_mock_coordinator(make_coordinator_data(hubs=[first, second]))

        entities = _create_hub_entities(coordinator, [first, second])

        assert len(entities) == 4


# ---------------------------------------------------------------------------
# _create_sensor_entities argument wiring
# ---------------------------------------------------------------------------


class TestCreateSensorEntitiesArgWiring:
    """Covers what the model-count dispatch tests do not: that each branch of
    _create_sensor_entities hands its OWN coordinator/key/info/base_slug to the
    entities it builds, not a neighboring branch's."""

    def test_missing_identity_fields_default_to_empty_strings_not_none(self):
        """hid/mid/addr default to "", not None: base_slug must never render the
        literal word "None" into an entity's unique_id."""
        info = {"model": "UNKNOWN_XYZ", "data": {"type": "other"}}
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={"k": info}))

        entities = _create_sensor_entities(coordinator, "k", info)

        expected_base_slug = f"{info.get('hid', '')}_{info.get('mid', '')}_{info.get('addr', '')}"
        raw_payload = next(e for e in entities if isinstance(e, RainPointRawPayloadSensor))
        assert raw_payload._attr_unique_id == f"rainpoint_{expected_base_slug}_raw_payload"

    def test_the_silent_path_wires_the_real_coordinator_and_key(self):
        """A silent sensor's not-reporting entity holds this call's own key and unique_id."""
        key = "5_6_7"
        info = make_sensor_entry(hid=5, mid=6, addr=7, data={"type": SILENT_DATA_TYPE, "silent_state": "stopped_reporting"})
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={key: info}))

        entities = _create_sensor_entities(coordinator, key, info)

        assert len(entities) == 1
        sensor = entities[0]
        assert isinstance(sensor, RainPointNotReportingSensor)
        assert sensor._attr_unique_id == f"rainpoint_{key}_not_reporting"
        assert sensor.native_value == "stopped_reporting"

    def test_the_unsupported_model_path_wires_the_real_coordinator_key_info_and_base_slug(self):
        """An unrecognized model's unknown-sensor entity is built from this call's own key, info and base_slug."""
        key = "11_22_3"
        info = make_sensor_entry(
            hid=11,
            mid=22,
            addr=3,
            model="TOTALLY_UNKNOWN",
            data={"type": "unknown", "model": "TOTALLY_UNKNOWN", "raw_value": "10#00"},
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={key: info}))

        entities = _create_sensor_entities(coordinator, key, info)
        unknown = next(e for e in entities if isinstance(e, RainPointUnknownSensor))

        assert unknown._attr_unique_id == f"rainpoint_{key}_unknown_TOTALLY_UNKNOWN"
        assert unknown.native_value == "Unsupported: TOTALLY_UNKNOWN"
        assert unknown.device_info["manufacturer"] == "RainPoint"

    def test_the_generic_path_wires_the_real_coordinator_key_info_and_base_slug(self):
        """HWG004WRF/34 is the same real catalog-admitted pair TestLateSensorEntityAdder
        uses; reused here rather than inventing a second one."""
        key = "42_43_1"
        info = make_sensor_entry(
            hid=42,
            mid=43,
            addr=1,
            model="HWG004WRF",
            sub_name="Outlet 1",
            data={
                "type": "unknown",
                "model": "HWG004WRF",
                "raw_value": "10#00",
                "generic": {"decoder": "generic-tlv", "fields": [], "field_names": []},
            },
        )
        info["model_code"] = 34
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={key: info}))

        entities = _create_sensor_entities(coordinator, key, info, generic_enabled=True)
        generic = [e for e in entities if GENERIC_UNIQUE_ID_MARKER in getattr(e, "_attr_unique_id", "")]

        assert generic
        entity = generic[0]
        assert entity._attr_unique_id.startswith(f"rainpoint_{key}")
        assert entity.device_info["manufacturer"] == "RainPoint"
        # raw_status.time only resolves through the real coordinator and key.
        assert "last_updated" in entity.extra_state_attributes

    def test_generic_enabled_defaults_to_false_when_the_caller_omits_it(self):
        """A caller that omits generic_enabled must get no generic entities,
        even for a catalog-admitted model that would otherwise offer them."""
        key = "42_43_1"
        info = make_sensor_entry(
            hid=42,
            mid=43,
            addr=1,
            model="HWG004WRF",
            sub_name="Outlet 1",
            data={
                "type": "unknown",
                "model": "HWG004WRF",
                "raw_value": "10#00",
                "generic": {"decoder": "generic-tlv", "fields": [], "field_names": []},
            },
        )
        info["model_code"] = 34
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={key: info}))

        entities = _create_sensor_entities(coordinator, key, info)

        assert not [e for e in entities if GENERIC_UNIQUE_ID_MARKER in getattr(e, "_attr_unique_id", "")]


# ---------------------------------------------------------------------------
# Real __init__ contract: unique_id, name, and device_info for every class
# that this test file otherwise only ever builds through _make_sensor_base,
# which bypasses __init__ entirely and leaves these three untested.
# ---------------------------------------------------------------------------

_PLAIN_INIT_CASES = [
    (RainPointTemperatureSensor, "temperature", "Temperature"),
    (RainPointIlluminanceSensor, "illuminance", "Illuminance"),
    (RainPointTempHumCurrentSensor, "temphum_current", "Current Temperature"),
    (RainPointTempHumHighSensor, "temphum_high", "High Temperature"),
    (RainPointTempHumLowSensor, "temphum_low", "Low Temperature"),
    (RainPointTempHumHumidityCurrentSensor, "temphum_humidity_current", "Current Humidity"),
    (RainPointTempHumHumidityHighSensor, "temphum_humidity_high", "High Humidity"),
    (RainPointTempHumHumidityLowSensor, "temphum_humidity_low", "Low Humidity"),
    (RainPointFlowRateSensor, "flow_rate", "Flow Rate"),
    (RainPointFlowCurrentUsedSensor, "flow_current_used", "Flow Current Used"),
    (RainPointFlowCurrentDurationSensor, "flow_current_duration", "Flow Current Duration"),
    (RainPointFlowLastUsedSensor, "flow_last_used", "Flow Last Used"),
    (RainPointFlowLastUsedDurationSensor, "flow_last_used_duration", "Flow Last Used Duration"),
    (RainPointFlowTotalTodaySensor, "flow_total_today", "Flow Total Today"),
    (RainPointFlowTotalSensor, "flow_total", "Flow Total"),
    (RainPointCO2Sensor, "co2", "CO2"),
    (RainPointCO2LowSensor, "co2_low", "CO2 Low"),
    (RainPointCO2HighSensor, "co2_high", "CO2 High"),
    (RainPointCO2TempSensor, "co2_temp", "CO2 Temperature"),
    (RainPointCO2HumiditySensor, "co2_humidity", "CO2 Humidity"),
    (RainPointPoolCurrentTempSensor, "pool_current_temp", "Pool Current Temperature"),
    (RainPointPoolPlusPoolCurrentTempSensor, "pool_plus_pool_current_temp", "Pool Temperature"),
    (RainPointPoolPlusPoolHighTempSensor, "pool_plus_pool_high_temp", "Pool High Temperature"),
    (RainPointPoolPlusPoolLowTempSensor, "pool_plus_pool_low_temp", "Pool Low Temperature"),
    (RainPointPoolPlusAmbientCurrentTempSensor, "pool_plus_ambient_current_temp", "Ambient Temperature"),
    (RainPointPoolPlusAmbientHighTempSensor, "pool_plus_ambient_high_temp", "Ambient High Temperature"),
    (RainPointPoolPlusAmbientLowTempSensor, "pool_plus_ambient_low_temp", "Ambient Low Temperature"),
    (RainPointPoolPlusHumidityCurrentSensor, "pool_plus_humidity_current", "Ambient Humidity"),
    (RainPointPoolPlusHumidityHighSensor, "pool_plus_humidity_high", "Ambient High Humidity"),
    (RainPointPoolPlusHumidityLowSensor, "pool_plus_humidity_low", "Ambient Low Humidity"),
]


class TestSensorInitWiring:
    """Every class below is built elsewhere in this file only through
    _make_sensor_base (bypasses __init__) or not at all, so unique_id, name,
    and the sensor_info handed to device_info are otherwise never pinned
    against the real constructor."""

    @pytest.mark.parametrize(("cls", "unique_suffix", "name"), _PLAIN_INIT_CASES, ids=[c[0].__name__ for c in _PLAIN_INIT_CASES])
    def test_real_init_sets_unique_id_name_and_device_info(self, cls, unique_suffix, name):
        """Each plain sensor class's real __init__ sets unique_id, name and device_info from its own args."""
        base_slug = "31_32_1"
        info = make_sensor_entry(hid=31, mid=32, addr=1)
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={base_slug: info}))

        sensor = cls(coordinator, base_slug, info, base_slug)

        assert sensor._attr_unique_id == f"rainpoint_{base_slug}_{unique_suffix}"
        assert sensor._attr_name == name
        # sensor_info reaches device_info: device.py indexes it directly and
        # raises on a None or otherwise wrong info dict.
        assert sensor.device_info["manufacturer"] == "RainPoint"


class TestZoneSensorClassesRealInitDeviceInfo:
    """RainPointZoneSensorBase and its three subclasses: device_info is never
    accessed by the async_setup_entry dispatch tests that already build these
    with real args, so a wrong sensor_info there goes unnoticed."""

    @staticmethod
    def _entry():
        """Return a valve_hub sensor entry with one open zone."""
        return make_sensor_entry(hid=40, mid=41, addr=1, data={"type": "valve_hub", "zones": {1: {"open": True}}})

    def test_zone_water_usage_device_info(self):
        """The zone water usage sensor's device_info is built from the real sensor_info, not skipped."""
        info = self._entry()
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={"40_41_1": info}))
        sensor = RainPointZoneWaterUsageSensor(coordinator, "40_41_1", info, "40_41_1", 1)
        assert sensor.device_info["manufacturer"] == "RainPoint"

    def test_zone_run_duration_device_info(self):
        """The zone run duration sensor's device_info is built from the real sensor_info, not skipped."""
        info = self._entry()
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={"40_41_1": info}))
        sensor = RainPointZoneRunDurationSensor(coordinator, "40_41_1", info, "40_41_1", 1)
        assert sensor.device_info["manufacturer"] == "RainPoint"

    def test_zone_state_device_info(self):
        """The zone state sensor's device_info is built from the real sensor_info, not skipped."""
        info = self._entry()
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={"40_41_1": info}))
        sensor = RainPointZoneStateSensor(coordinator, "40_41_1", info, "40_41_1", 1)
        assert sensor.device_info["manufacturer"] == "RainPoint"


class TestDisplayHubReadingSensorRealInit:
    """DisplayHubReadingSensor is only ever built through _make_sensor_base
    elsewhere in this file, which bypasses __init__ entirely."""

    def test_real_init_sets_unique_id_name_and_device_info(self):
        """DisplayHubReadingSensor's real __init__ sets unique_id, name and device_info from its own args."""
        info = make_sensor_entry(
            hid=50, mid=51, addr=1, model=models.HWS019WRF_V2, data={"type": "display_hub", "readings": {"temp": "707"}}
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={"50_51_1": info}))

        sensor = DisplayHubReadingSensor(coordinator, "50_51_1", info, "50_51_1", "temp")

        assert sensor._attr_unique_id == "rainpoint_50_51_1_displayhub_temp"
        assert sensor._attr_name == "temp"
        assert sensor.device_info["manufacturer"] == "RainPoint"
        assert sensor.native_value == 707.0


class TestUnknownSensorModelDefault:
    """RainPointUnknownSensor's own sensor_info.get("model", "unknown") default,
    which _make_unknown_sensor's sensor_info_overrides always sets a model for
    elsewhere in this file, so the missing-key default is never exercised."""

    def test_falls_back_to_the_literal_unknown_when_the_model_key_is_absent(self):
        """A sensor_info with no "model" key falls back to the literal "unknown", not a crash."""
        info = {"hid": 1, "mid": 2, "addr": 3, "data": {"type": "unknown"}}
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={"1_2_3": info}))

        sensor = RainPointUnknownSensor(coordinator, "1_2_3", info, "1_2_3")

        assert sensor._attr_unique_id == "rainpoint_1_2_3_unknown_unknown"
        assert sensor._attr_name == "Unsupported (unknown)"


class TestNotReportingSensorRealInit:
    """RainPointNotReportingSensor is only ever built through _make_sensor_base
    elsewhere in this file (see _make_not_reporting_sensor), which bypasses
    __init__ and leaves the coordinator/key wiring unverified."""

    def test_real_init_reads_state_through_the_given_coordinator_and_key(self):
        """native_value is read through the coordinator and key passed to the real __init__, not a bypass."""
        info = make_sensor_entry(
            hid=60, mid=61, addr=1, model="HTV210B", data={"type": SILENT_DATA_TYPE, "silent_state": "never_reported"}
        )
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={"60_61_1": info}))

        sensor = RainPointNotReportingSensor(coordinator, "60_61_1", info, "60_61_1")

        assert sensor.native_value == "never_reported"


# ---------------------------------------------------------------------------
# _make_rain_entities: the window label formatting and the argument wiring
# live in the factory, not in RainPointRainSensor itself, so both need a real
# call into the factory rather than direct construction of the sensor.
# ---------------------------------------------------------------------------


class TestMakeRainEntities:
    """_make_rain_entities builds all four rain window sensors from real data."""

    _EXPECTED: ClassVar[list[tuple[str, str, float]]] = [
        ("rain_last_hour_mm", "Rain (Last Hour)", 0.5),
        ("rain_last_24h_mm", "Rain (Last 24 Hours)", 18.7),
        ("rain_last_7d_mm", "Rain (Last 7 Days)", 42.0),
        ("rain_total_mm", "Rain (Total)", 100.0),
    ]

    def test_all_four_windows_are_named_keyed_and_read_from_the_real_data(self):
        """Each of the four rain window sensors gets its own unique_id, name and value."""
        base_slug = "70_71_1"
        data = {
            "type": "rain",
            "rain_last_hour_mm": 0.5,
            "rain_last_24h_mm": 18.7,
            "rain_last_7d_mm": 42.0,
            "rain_total_mm": 100.0,
        }
        info = make_sensor_entry(hid=70, mid=71, addr=1, model=models.HCS012ARF, data=data)
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={base_slug: info}))

        entities = _make_rain_entities(coordinator, base_slug, info, base_slug)

        assert len(entities) == 4
        for entity, (data_key, name, value) in zip(entities, self._EXPECTED, strict=True):
            assert entity._attr_unique_id == f"rainpoint_{base_slug}_{data_key}"
            assert entity._attr_name == name
            assert entity.native_value == value
            assert entity.device_info["manufacturer"] == "RainPoint"


# ---------------------------------------------------------------------------
# Remaining _make_*_entities factories: argument wiring not already covered
# by an async_setup_entry dispatch test that inspects individual entities.
# ---------------------------------------------------------------------------


class TestFactoryEntityWiring:
    """The remaining _make_*_entities factories hand their own coordinator, key, info and base_slug to every entity they build."""

    @staticmethod
    def _coordinator_and_info(hid, mid, addr, model, data):
        """Build a sensor entry and its coordinator for a single fixed key."""
        key = f"{hid}_{mid}_{addr}"
        info = make_sensor_entry(hid=hid, mid=mid, addr=addr, model=model, data=data)
        coordinator = _make_mock_coordinator(make_coordinator_data(sensors={key: info}))
        return key, info, coordinator

    @staticmethod
    def _assert_all_wired(entities, base_slug, coordinator=None):
        """Assert every entity carries base_slug, manufacturer and coordinator."""
        for entity in entities:
            assert base_slug in entity._attr_unique_id
            assert entity.device_info["manufacturer"] == "RainPoint"
            if coordinator is not None:
                assert entity.coordinator is coordinator

    def test_make_diagnostic_entities(self):
        """_make_diagnostic_entities wires RSSI, firmware and last-updated to the real data."""
        key, info, coordinator = self._coordinator_and_info(
            81, 82, 1, models.HCS044FRF, {"rssi_dbm": -55, "device_timestamp": "2024-01-01T00:00:00+00:00"}
        )
        entities = _make_diagnostic_entities(coordinator, key, info, key)
        assert len(entities) == 3
        self._assert_all_wired(entities, key, coordinator)
        rssi = next(e for e in entities if isinstance(e, RainPointRSSISensor))
        firmware = next(e for e in entities if isinstance(e, RainPointFirmwareVersionSensor))
        last_updated = next(e for e in entities if isinstance(e, RainPointLastUpdatedSensor))
        assert rssi.native_value == -55
        assert firmware.native_value == "1.0.0"
        assert last_updated.native_value is not None

    def test_make_moisture_simple_entities(self):
        """_make_moisture_simple_entities wires a simple moisture reading plus diagnostics to the real data."""
        key, info, coordinator = self._coordinator_and_info(
            83,
            84,
            1,
            models.HCS026FRF,
            {
                "type": "moisture_simple",
                "moisture_percent": 33,
                "rssi_dbm": -60,
                "device_timestamp": "2024-01-01T00:00:00+00:00",
            },
        )
        entities = _make_moisture_simple_entities(coordinator, key, info, key)
        assert len(entities) == 4
        self._assert_all_wired(entities, key, coordinator)
        moisture = next(e for e in entities if isinstance(e, RainPointMoisturePercentSensor))
        assert moisture._simple is True
        assert moisture.native_value == 33
        rssi = next(e for e in entities if isinstance(e, RainPointRSSISensor))
        firmware = next(e for e in entities if isinstance(e, RainPointFirmwareVersionSensor))
        last_updated = next(e for e in entities if isinstance(e, RainPointLastUpdatedSensor))
        assert rssi.native_value == -60
        assert firmware.native_value == "1.0.0"
        assert last_updated.native_value is not None

    def test_make_moisture_full_entities(self):
        """_make_moisture_full_entities wires moisture, temperature and illuminance plus diagnostics to the real data."""
        key, info, coordinator = self._coordinator_and_info(
            85,
            86,
            1,
            models.HCS021FRF,
            {
                "type": "moisture_full",
                "moisture_percent": 44,
                "temperature_c": 21.0,
                "illuminance_lux": 500,
                "rssi_dbm": -60,
                "device_timestamp": "2024-01-01T00:00:00+00:00",
            },
        )
        entities = _make_moisture_full_entities(coordinator, key, info, key)
        assert len(entities) == 6
        self._assert_all_wired(entities, key, coordinator)
        moisture = next(e for e in entities if isinstance(e, RainPointMoisturePercentSensor))
        assert moisture._simple is False
        assert moisture.native_value == 44
        temp = next(e for e in entities if isinstance(e, RainPointTemperatureSensor))
        assert temp.native_value == 21.0
        illuminance = next(e for e in entities if isinstance(e, RainPointIlluminanceSensor))
        assert illuminance.native_value == 500
        rssi = next(e for e in entities if isinstance(e, RainPointRSSISensor))
        firmware = next(e for e in entities if isinstance(e, RainPointFirmwareVersionSensor))
        last_updated = next(e for e in entities if isinstance(e, RainPointLastUpdatedSensor))
        assert rssi.native_value == -60
        assert firmware.native_value == "1.0.0"
        assert last_updated.native_value is not None

    def test_make_temphum_entities(self):
        """_make_temphum_entities wires all six temperature/humidity readings to the real data, in order."""
        key, info, coordinator = self._coordinator_and_info(
            87,
            88,
            1,
            models.HCS014ARF,
            {
                "tempcurrent": 20,
                "temphigh": 25,
                "templow": 15,
                "humiditycurrent": 40,
                "humidityhigh": 60,
                "humiditylow": 20,
            },
        )
        entities = _make_temphum_entities(coordinator, key, info, key)
        assert len(entities) == 6
        self._assert_all_wired(entities, key, coordinator)
        expected = [
            (RainPointTempHumCurrentSensor, 20),
            (RainPointTempHumHighSensor, 25),
            (RainPointTempHumLowSensor, 15),
            (RainPointTempHumHumidityCurrentSensor, 40),
            (RainPointTempHumHumidityHighSensor, 60),
            (RainPointTempHumHumidityLowSensor, 20),
        ]
        for entity, (cls, value) in zip(entities, expected, strict=True):
            assert isinstance(entity, cls)
            assert entity.native_value == value

    def test_make_flowmeter_entities(self):
        """_make_flowmeter_entities wires all flow readings plus diagnostics to the real data."""
        key, info, coordinator = self._coordinator_and_info(
            89,
            90,
            1,
            models.HCS008FRF,
            {
                "flowrate": 1.1,
                "flowcurrentused": 2.2,
                "flowcurrenduration": 30,
                "flowlastused": 3.3,
                "flowlastusedduration": 40,
                "flowtotaltoday": 4.4,
                "flowtotal": 5.5,
                "rssi_dbm": -50,
                "device_timestamp": "2024-01-01T00:00:00+00:00",
            },
        )
        entities = _make_flowmeter_entities(coordinator, key, info, key)
        assert len(entities) == 10
        self._assert_all_wired(entities, key, coordinator)
        rate = next(e for e in entities if isinstance(e, RainPointFlowRateSensor))
        assert rate.native_value == 1.1
        firmware = next(e for e in entities if isinstance(e, RainPointFirmwareVersionSensor))
        last_updated = next(e for e in entities if isinstance(e, RainPointLastUpdatedSensor))
        assert firmware.native_value == "1.0.0"
        assert last_updated.native_value is not None

    def test_make_co2_entities(self):
        """_make_co2_entities wires all five CO2 readings to the real data, in order."""
        key, info, coordinator = self._coordinator_and_info(
            91, 92, 1, models.HCS0530THO, {"co2": 600, "co2low": 400, "co2high": 800, "co2temp": 22, "co2humidity": 45}
        )
        entities = _make_co2_entities(coordinator, key, info, key)
        assert len(entities) == 5
        self._assert_all_wired(entities, key, coordinator)
        expected = [
            (RainPointCO2Sensor, 600),
            (RainPointCO2LowSensor, 400),
            (RainPointCO2HighSensor, 800),
            (RainPointCO2TempSensor, 22),
            (RainPointCO2HumiditySensor, 45),
        ]
        for entity, (cls, value) in zip(entities, expected, strict=True):
            assert isinstance(entity, cls)
            assert entity.native_value == value

    def test_make_pool_entities(self):
        """_make_pool_entities wires the single pool temperature reading to the real data."""
        key, info, coordinator = self._coordinator_and_info(93, 94, 1, models.HCS0528ARF, {"tempcurrent": 27})
        entities = _make_pool_entities(coordinator, key, info, key)
        assert len(entities) == 1
        self._assert_all_wired(entities, key, coordinator)
        assert entities[0].native_value == 27

    def test_make_pool_plus_entities(self):
        """_make_pool_plus_entities wires all nine pool/ambient readings to the real data, in order."""
        key, info, coordinator = self._coordinator_and_info(
            95,
            96,
            1,
            models.HCS015ARF_PLUS,
            {
                "pool_tempcurrent": 27,
                "pool_temphigh": 29,
                "pool_templow": 25,
                "ambient_tempcurrent": 22,
                "ambient_temphigh": 24,
                "ambient_templow": 20,
                "humidity_current": 50,
                "humidity_high": 55,
                "humidity_low": 45,
            },
        )
        entities = _make_pool_plus_entities(coordinator, key, info, key)
        assert len(entities) == 9
        self._assert_all_wired(entities, key, coordinator)
        expected = [
            (RainPointPoolPlusPoolCurrentTempSensor, 27),
            (RainPointPoolPlusPoolHighTempSensor, 29),
            (RainPointPoolPlusPoolLowTempSensor, 25),
            (RainPointPoolPlusAmbientCurrentTempSensor, 22),
            (RainPointPoolPlusAmbientHighTempSensor, 24),
            (RainPointPoolPlusAmbientLowTempSensor, 20),
            (RainPointPoolPlusHumidityCurrentSensor, 50),
            (RainPointPoolPlusHumidityHighSensor, 55),
            (RainPointPoolPlusHumidityLowSensor, 45),
        ]
        for entity, (cls, value) in zip(entities, expected, strict=True):
            assert isinstance(entity, cls)
            assert entity.native_value == value

    def test_make_hcs_moisture_only_entities(self):
        """_make_hcs_moisture_only_entities wires the single simple moisture reading to the real data."""
        key, info, coordinator = self._coordinator_and_info(97, 98, 1, models.HCS005FRF, {"moisture_percent": 55})
        entities = _make_hcs_moisture_only_entities(coordinator, key, info, key)
        assert len(entities) == 1
        self._assert_all_wired(entities, key, coordinator)
        assert entities[0]._simple is True
        assert entities[0].native_value == 55

    def test_make_hcs_multisensor_entities(self):
        """_make_hcs_multisensor_entities wires moisture, temperature and illuminance to the real data."""
        key, info, coordinator = self._coordinator_and_info(
            99, 100, 1, models.HCS024FRF_V1, {"moisture_percent": 66, "temperature_c": 19.0, "illuminance_lux": 300}
        )
        entities = _make_hcs_multisensor_entities(coordinator, key, info, key)
        assert len(entities) == 3
        self._assert_all_wired(entities, key, coordinator)
        moisture = next(e for e in entities if isinstance(e, RainPointMoisturePercentSensor))
        assert moisture._simple is False
        assert moisture.native_value == 66
        temp = next(e for e in entities if isinstance(e, RainPointTemperatureSensor))
        assert temp.native_value == 19.0
        illuminance = next(e for e in entities if isinstance(e, RainPointIlluminanceSensor))
        assert illuminance.native_value == 300

    def test_make_display_hub_entities(self):
        """_make_display_hub_entities builds one entity per reading key and reads its real value."""
        key, info, coordinator = self._coordinator_and_info(
            101, 102, 1, models.HWS019WRF_V2, {"type": "display_hub", "readings": {"temp": "707", "humidity": "42"}}
        )
        entities = _make_display_hub_entities(coordinator, key, info, key)
        assert len(entities) == 2
        self._assert_all_wired(entities, key, coordinator)
        temp = next(e for e in entities if e._reading_key == "temp")
        assert temp.native_value == 707.0

    def test_make_display_hub_entities_with_no_readings_key_yields_no_entities(self):
        """readings defaults to {}, not None: iterating it must never raise."""
        key, info, coordinator = self._coordinator_and_info(103, 104, 1, models.HWS019WRF_V2, {"type": "display_hub"})
        entities = _make_display_hub_entities(coordinator, key, info, key)
        assert entities == []

    def test_make_unknown_entities_yields_nothing_for_a_non_unknown_type(self):
        """A sensor whose data type is not "unknown" gets no unknown-sensor entity at all."""
        key, info, coordinator = self._coordinator_and_info(105, 106, 1, "SOME_MODEL", {"type": "other"})
        assert _make_unknown_entities(coordinator, key, info, key) == []

    def test_make_unknown_entities_wires_the_real_coordinator_key_and_base_slug(self):
        """_make_unknown_entities wires the unknown-sensor entity to the real coordinator, key and base_slug."""
        key, info, coordinator = self._coordinator_and_info(
            107, 108, 1, "SOME_MODEL", {"type": "unknown", "model": "SOME_MODEL", "raw_value": "10#00"}
        )
        entities = _make_unknown_entities(coordinator, key, info, key)
        assert len(entities) == 1
        self._assert_all_wired(entities, key, coordinator)
        assert entities[0].native_value == "Unsupported: SOME_MODEL"


# ---------------------------------------------------------------------------
# Battery state sensor
# ---------------------------------------------------------------------------


def _battery_info(flag, model=models.HCS044FRF, addr=1, **data):
    return make_sensor_entry(hid=100, mid=200, addr=addr, model=model, data={"type": "valve_hub", "battery_flag": flag, **data})


class TestBatteryStateSensor:
    """The STA_BAT enum sensor and its gate."""

    @pytest.mark.parametrize(
        ("flag", "expected"),
        [(1, "ok"), (2, "low"), (3, "too_low_to_operate"), (4, None), (None, None)],
    )
    def test_native_value_follows_the_flag(self, flag, expected):
        info = _battery_info(flag if flag is not None else 1)
        info["data"]["battery_flag"] = flag
        sensor = RainPointBatteryStateSensor(
            MagicMock(data=make_coordinator_data(sensors={"100_200_1": info})), "100_200_1", info, "100_200_1"
        )
        assert sensor.native_value == expected

    def test_shape(self):
        info = _battery_info(2)
        sensor = RainPointBatteryStateSensor(MagicMock(), "100_200_1", info, "100_200_1")
        assert sensor._attr_unique_id == "rainpoint_100_200_1_battery_state"
        assert sensor._attr_device_class is SensorDeviceClass.ENUM
        assert sensor._attr_options == list(BATTERY_FLAG_STATES)
        assert sensor._attr_translation_key == "battery_state"
        assert sensor._attr_entity_category == EntityCategory.DIAGNOSTIC
        assert getattr(sensor, "_attr_state_class", None) is None

    def test_no_data_reads_unknown(self):
        info = dict(_battery_info(2), data=None)
        sensor = RainPointBatteryStateSensor(
            MagicMock(data=make_coordinator_data(sensors={"100_200_1": info})), "100_200_1", info, "100_200_1"
        )
        assert sensor.native_value is None

    def test_translations_declare_every_option(self):
        import json
        from pathlib import Path

        import custom_components.rainpoint as pkg

        en = json.loads((Path(pkg.__file__).parent / "translations" / "en.json").read_text(encoding="utf-8"))
        node = en["entity"]["sensor"]["battery_state"]
        assert node["name"] == "Battery State"
        assert set(node["state"]) == set(RainPointBatteryStateSensor._attr_options)

    def test_htv113_captured_frame_reads_too_low_to_operate(self):
        """The committed HTV113FRF capture carries flag 3 through the real decode path."""
        decoded = coord_module._decode_subdevice_payload(models.HTV113FRF, SAMPLE_HTV113_IDLE_PAYLOAD)
        info = make_sensor_entry(model=models.HTV113FRF, data=decoded)
        (sensor,) = _build_battery_state_entities(
            MagicMock(data=make_coordinator_data(sensors={"100_200_1": info})), "100_200_1", info
        )
        assert sensor.native_value == "too_low_to_operate"

    def test_every_mapped_flag_is_a_declared_option(self):
        """A state the library adds must not reach an ENUM sensor undeclared."""
        mapped = {battery_flag_state(f) for f in range(256)} - {None}
        assert mapped <= set(RainPointBatteryStateSensor._attr_options)


_HTV113_HUB_MID = 200


def _htv113_devices():
    return [
        {
            "mid": _HTV113_HUB_MID,
            "name": "Hub A",
            "deviceName": "d",
            "productKey": "pk",
            "homeName": "H",
            "subDevices": [{"addr": 1, "name": "Timer", "model": models.HTV113FRF, "modelCode": 0, "softVer": "1"}],
        }
    ]


def _htv113_status(value):
    """One poll's status: the HTV113 entry carrying value, or no entry at all when None."""
    entries = [] if value is None else [{"id": "D01", "value": value, "time": 1785420002247}]
    return [{"mid": _HTV113_HUB_MID, "subDeviceStatus": entries}]


class TestBatteryStateTimeline:
    """Real coordinator, both platforms set up once, then further refreshes."""

    async def _start(self, first_value):
        client = AsyncMock()
        client.get_devices_by_hid.return_value = _htv113_devices()
        client.get_multiple_device_status.return_value = _htv113_status(first_value)
        entry = MagicMock()
        entry.entry_id = "e1"
        entry.data = {CONF_HIDS: [100]}
        entry.options = {}
        hass = MagicMock()
        hass.data = {DOMAIN: {"e1": {}}}
        coordinator = RainPointCoordinator(hass, client, entry)
        hass.data[DOMAIN]["e1"]["coordinator"] = coordinator

        with patch.object(coord_module, "async_create"):
            await coordinator.async_config_entry_first_refresh()
            captured: list = []
            add = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
            await async_setup_entry(hass, entry, add)
            await binary_sensor_module.async_setup_entry(hass, entry, add)
        return coordinator, client, captured

    @staticmethod
    def _battery(captured):
        return (
            [e for e in captured if isinstance(e, RainPointBatteryStateSensor)],
            [e for e in captured if isinstance(e, RainPointBatteryLowBinarySensor)],
        )

    @pytest.mark.asyncio
    @pytest.mark.parametrize("first_value", ["", "10#00"])
    async def test_unusable_first_frame_then_flag_adds_both_together(self, first_value):
        """No value (None data) or a partial frame with no battery flag first, then a flag-3 frame."""
        coordinator, client, captured = await self._start(first_value)
        state, low = self._battery(captured)
        assert state == []
        assert low == []

        client.get_multiple_device_status.return_value = _htv113_status(SAMPLE_HTV113_IDLE_PAYLOAD)
        with patch.object(coord_module, "async_create"):
            await coordinator.async_refresh()

        state, low = self._battery(captured)
        assert len(state) == 1
        assert len(low) == 1
        assert state[0].native_value == "too_low_to_operate"
        assert low[0].is_on is True

        with patch.object(coord_module, "async_create"):
            await coordinator.async_refresh()
        state, low = self._battery(captured)
        assert len(state) == 1
        assert len(low) == 1

    @pytest.mark.asyncio
    async def test_silent_three_polls_then_reporting_adds_both_together(self):
        """Neither appears while the device is absent or only Not Reporting."""
        coordinator, client, captured = await self._start(None)
        assert self._battery(captured) == ([], [])

        with patch.object(coord_module, "async_create"):
            for _ in range(SILENT_DEBOUNCE_POLLS):
                await coordinator.async_refresh()
                assert self._battery(captured) == ([], [])

            assert any(isinstance(e, RainPointNotReportingSensor) for e in captured)
            client.get_multiple_device_status.return_value = _htv113_status(SAMPLE_HTV113_IDLE_PAYLOAD)
            await coordinator.async_refresh()

        state, low = self._battery(captured)
        assert len(state) == 1
        assert len(low) == 1
        assert state[0].native_value == "too_low_to_operate"

    @pytest.mark.asyncio
    async def _sweep_setup(self):
        coordinator, *_ = await self._start(SAMPLE_HTV113_IDLE_PAYLOAD)
        key = "100_200_1"
        adders = late_adders(coordinator.hass.data[DOMAIN]["e1"])
        sensor_adders = [a for a in adders if a.domain == "sensor"]
        assert len(sensor_adders) == 2
        main = next(a for a in sensor_adders if not isinstance(a, LateEntityAdder))
        battery = next(a for a in sensor_adders if isinstance(a, LateEntityAdder))
        doomed, resolved = _resolve_doomed_rows(adders, key)
        battery_pair = ("sensor", "rainpoint_100_200_1_battery_state")
        assert battery_pair in doomed
        assert all(a in resolved for a in sensor_adders)
        # Both adders hold ids before the sweep, so the empty-after asserts below can fail.
        main_ids = main.ledger.unique_ids_for(key)
        assert main_ids
        assert battery_pair[1] not in main_ids
        assert key in main._keys_with_model_entities
        assert battery.ledger.unique_ids_for(key) == {battery_pair[1]}
        assert battery._emitted == {battery_pair[1]}
        return key, main, battery, doomed, resolved, battery_pair, main_ids

    async def test_sweep_handles_two_sensor_adders_per_key(self):
        """Both sensor adders resolve for one key; a failed Battery State row is held by its adder alone."""
        key, main, battery, doomed, resolved, battery_pair, _ = await self._sweep_setup()

        _drop_removed_bookkeeping(key, resolved, doomed, frozenset(doomed), {battery_pair})

        assert main.ledger.unique_ids_for(key) == frozenset()
        assert key not in main._keys_with_model_entities
        assert battery.ledger.unique_ids_for(key) == {battery_pair[1]}
        assert battery._emitted == {battery_pair[1]}

    async def test_sweep_releases_battery_id_when_a_main_row_fails(self):
        """A failed main-adder row is held by the main adder; the Battery State adder releases its own id."""
        key, main, battery, doomed, resolved, _, main_ids = await self._sweep_setup()
        failed_pair = ("sensor", sorted(main_ids)[0])

        _drop_removed_bookkeeping(key, resolved, doomed, frozenset(doomed), {failed_pair})

        assert failed_pair[1] in main.ledger.unique_ids_for(key)
        assert key in main._keys_with_model_entities
        assert battery.ledger.unique_ids_for(key) == frozenset()
        assert battery._emitted == set()

    async def test_sweep_releases_both_adders_without_failures(self):
        """No failed rows: both sensor adders end empty."""
        key, main, battery, doomed, resolved, _, _ = await self._sweep_setup()

        _drop_removed_bookkeeping(key, resolved, doomed, frozenset(doomed), set())

        assert main.ledger.unique_ids_for(key) == frozenset()
        assert key not in main._keys_with_model_entities
        assert battery.ledger.unique_ids_for(key) == frozenset()
        assert battery._emitted == set()
