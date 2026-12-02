"""Tests for valve entity platform (valve.py)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiorainpoint import decode_hic801w, encode_dp_duration_param, models
from homeassistant.components.valve import ValveDeviceClass, ValveEntityFeature

from custom_components.rainpoint.const import (
    CONF_GENERIC_CONTROL_ENABLED,
    DOMAIN,
    HIC801W_STATION_COUNT,
)
from custom_components.rainpoint.coordinator import (
    SILENT_DATA_TYPE,
    SILENT_DEBOUNCE_POLLS,
    _decode_subdevice_payload,
)
from custom_components.rainpoint.valve import (
    DEFAULT_DURATION_SECONDS,
    DEFAULT_HIC_DURATION_MINUTES,
    RainPointDpValveEntity,
    RainPointHicStationValveEntity,
    RainPointValveEntity,
    _build_hic801w_station_valves,
    _build_trusted_valve_entities,
    _duration_number_value,
)
from tests.helpers import (
    decode_hic801w_as_stored,
    hic_hub_devices,
    hic_status,
    htv210b_hub_devices,
    htv210b_silent_status,
    htv210b_status,
    make_coordinator_data,
    make_mock_session_client,
    make_sensor_coordinator,
    make_sensor_entry,
    make_valve_zone_status,
    mock_json_response,
    platform_with_hub,
    registered_parent_id,
)
from tests.payload_samples import (
    SAMPLE_HIC801W_COMMAND_RESPONSE_START_STATION1,
    SAMPLE_HIC801W_COMMAND_RESPONSE_STOP,
    SAMPLE_HIC801W_IDLE_PAYLOAD,
    SAMPLE_HIC801W_STATION3_PAYLOAD,
    SAMPLE_HIC1208W_IDLE_PAYLOAD,
    SAMPLE_HIC1208W_ZONE1_PAYLOAD,
    SAMPLE_HIC1208W_ZONE5_PAYLOAD,
    SAMPLE_HTP115_IDLE_PAYLOAD,
    SAMPLE_HTP160_IDLE_PAYLOAD,
    SAMPLE_HTV145_OPEN_PAYLOAD,
    SAMPLE_HTV157B_IDLE_PAYLOAD,
    SAMPLE_HTV245_ASCII_PAYLOAD,
    SAMPLE_HTV445_TLV_PAYLOAD,
)

_UNSET = object()
"""Sentinel telling the HIC helpers below to decode their payload argument.

Distinct from None, which those helpers have to be able to pass through as a
real "the decoder produced nothing" reading.
"""

ONE_ZONE_TLV_PAYLOAD = "11#17E1D70018DC0119D8001D20"
"""The shared two-zone TLV frame with zone 2's state and duration entries removed.

Lives here rather than in tests/helpers.py because only the ledger's
append-across-polls timeline needs a valve that reports one zone now and two
later; every other module drives off the captured frame unmodified.
"""


def _make_valve(zone_data=None, hub_online=True, model="HTV245FRF"):
    """Create a RainPointValveEntity with mock coordinator, bypassing __init__."""
    sensor_key = "100_200_1"
    sensor_info = {
        "hid": 100,
        "mid": 200,
        "addr": 1,
        "sub_name": "Valve Hub 1",
        "model": model,
        "device_name": "dev1",
        "product_key": "pk1",
        "firmware_version": "1.0",
    }
    decoded = {
        "hub_online": hub_online,
        "zones": {1: zone_data if zone_data is not None else {"open": True, "duration_seconds": 300, "state_raw": 1}},
    }
    mock_coordinator = make_sensor_coordinator(
        model=model,
        data=decoded,
        sub_name="Valve Hub 1",
        firmware_version="1.0",
        extra_sensor_info={"device_name": "dev1", "product_key": "pk1"},
    )

    valve = RainPointValveEntity.__new__(RainPointValveEntity)
    valve.coordinator = mock_coordinator
    valve._sensor_key = sensor_key
    valve._sensor_info = sensor_info
    valve._zone_num = 1
    valve.hass = MagicMock()
    valve._attr_unique_id = "rainpoint_100_200_1_zone1"
    valve._attr_name = "Zone 1"
    return valve


def _patch_decoder(monkeypatch, model, decoder):
    """Swap one model row's decoder in aiorainpoint's MODELS table."""
    import dataclasses

    row = dataclasses.replace(models.MODELS[model], decoder=decoder)
    monkeypatch.setattr(models, "MODELS", {**models.MODELS, model: row})


class TestValveProperties:
    async def test_device_info_carries_firmware_and_identity(self, hass):
        """The valve's device page shows firmware and a stable device id."""
        valve = _make_valve()
        valve.platform, hub_id = platform_with_hub(hass)
        info = valve.device_info
        assert info["sw_version"] == "1.0"
        assert any(value.endswith("_200_1") for _, value in info["identifiers"])
        assert "serial_number" not in info
        assert registered_parent_id(valve.platform, info) == hub_id

    """Tests for RainPointValveEntity properties."""

    def test_is_closed_when_open(self):
        """Zone open=True should give is_closed == False."""
        valve = _make_valve(zone_data={"open": True, "duration_seconds": 300, "state_raw": 1})
        assert valve.is_closed is False

    def test_is_closed_when_closed(self):
        """Zone open=False should give is_closed == True."""
        valve = _make_valve(zone_data={"open": False, "duration_seconds": 0, "state_raw": 0})
        assert valve.is_closed is True

    def test_is_closed_when_none(self):
        """Zone open=None should give is_closed == None."""
        valve = _make_valve(zone_data={"open": None, "duration_seconds": 0, "state_raw": None})
        assert valve.is_closed is None

    def test_available_when_hub_online(self):
        """hub_online=True should give available == True."""
        valve = _make_valve(hub_online=True)
        assert valve.available is True

    def test_unavailable_when_hub_offline(self):
        """hub_online=False should give available == False."""
        valve = _make_valve(hub_online=False)
        assert valve.available is False

    def test_unavailable_when_hub_online_missing(self):
        """Decoder error dicts do not include hub_online and should be unavailable."""
        valve = _make_valve()
        del valve.coordinator.data["sensors"]["100_200_1"]["data"]["hub_online"]
        assert valve.available is False

    def test_unavailable_when_no_data(self):
        """No data in sensors should give available == False."""
        valve = _make_valve()
        valve.coordinator.data["sensors"]["100_200_1"]["data"] = None
        assert valve.available is False

    def test_unavailable_when_sensor_entry_turns_silent(self):
        """A valve already bound to a key that goes silent reports
        unavailable rather than raising: raw_status={} carries no hub_online."""
        valve = _make_valve()
        valve.coordinator.data["sensors"]["100_200_1"]["raw_status"] = {}
        valve.coordinator.data["sensors"]["100_200_1"]["data"] = {
            "type": SILENT_DATA_TYPE,
            "silent_state": "stopped_reporting",
        }
        assert valve.available is False

    def test_available_when_hub_online_and_cloud_connected(self):
        """hub_online True and the hub's record connected: available True,
        unchanged from before this correction."""
        valve = _make_valve(hub_online=True)
        valve.coordinator.data["hub_connectivity"] = {200: {"state": "connected"}}
        assert valve.available is True

    def test_unavailable_when_hub_online_but_cloud_disconnected(self):
        """hub_online True but the cloud already reports this hub as
        disconnected: available False. This is the specific lie the cloud
        connectivity gate exists to stop -- hub_online is payload-derived and
        stays healthy off a frozen frame during an outage."""
        valve = _make_valve(hub_online=True)
        valve.coordinator.data["hub_connectivity"] = {200: {"state": "disconnected"}}
        assert valve.available is False

    def test_available_when_hub_online_and_cloud_connectivity_unknown(self):
        """An unknown tri-state marks nothing unavailable: available stays
        True."""
        valve = _make_valve(hub_online=True)
        valve.coordinator.data["hub_connectivity"] = {200: {"state": "unknown"}}
        assert valve.available is True

    def test_available_when_hub_online_and_no_hub_connectivity_key_at_all(self):
        """No hub_connectivity key at all (every pre-existing test fake):
        available stays True, exactly what it was before this plan."""
        valve = _make_valve(hub_online=True)
        assert "hub_connectivity" not in valve.coordinator.data
        assert valve.available is True

    def test_unavailable_when_hub_offline_even_though_cloud_connected(self):
        """hub_online False with a connected cloud report: available False,
        proving the payload-derived signal was not replaced by the cloud
        read."""
        valve = _make_valve(hub_online=False)
        valve.coordinator.data["hub_connectivity"] = {200: {"state": "connected"}}
        assert valve.available is False

    def test_available_false_when_sensor_missing_even_with_connected_hub(self):
        """The early sensor-missing return still wins; the new condition is
        never reached."""
        valve = _make_valve(hub_online=True)
        valve.coordinator.data["hub_connectivity"] = {200: {"state": "connected"}}
        valve._sensor_key = "missing"
        assert valve.available is False

    def test_extra_state_attributes_includes_duration(self):
        """Zone with duration_seconds should appear in extra_state_attributes."""
        valve = _make_valve(zone_data={"open": True, "duration_seconds": 300, "state_raw": 1})
        attrs = valve.extra_state_attributes
        assert attrs["duration_seconds"] == 300

    def test_extra_state_attributes_includes_event_time_when_running(self):
        """A running zone surfaces the moment its run ends."""
        valve = _make_valve(
            zone_data={"open": True, "duration_seconds": 2940, "state_raw": 0x21, "event_time": "2026-07-04T18:29:51"}
        )
        assert valve.extra_state_attributes["event_time"] == "2026-07-04T18:29:51"

    def test_event_time_omitted_when_the_zone_reports_none(self):
        """An idle zone omits the attribute rather than publishing a null one."""
        valve = _make_valve(zone_data={"open": False, "duration_seconds": 0, "state_raw": 0, "event_time": None})
        assert "event_time" not in valve.extra_state_attributes

    def test_device_info_identifiers(self):
        """device_info should contain the correct identifier tuple."""
        valve = _make_valve()
        identifiers = valve.device_info["identifiers"]
        assert (DOMAIN, "100_200_1") in identifiers

    def test_unique_id_format(self):
        """unique_id should match the expected format."""
        valve = _make_valve()
        assert valve._attr_unique_id == "rainpoint_100_200_1_zone1"

    def test_is_closed_when_zone_absent(self):
        """If zone not in zones dict, _zone_data is None, is_closed returns None."""
        valve = _make_valve()
        valve._zone_num = 99  # Zone 99 doesn't exist
        assert valve.is_closed is None


class TestValveControl:
    """Tests for RainPointValveEntity control methods."""

    @pytest.mark.asyncio
    async def test_async_open_valve(self):
        """async_open_valve should call control_work_mode with mode=1."""
        valve = _make_valve()
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode = mock_control
        valve._get_configured_duration_seconds = MagicMock(return_value=600)

        await valve.async_open_valve()

        mock_control.assert_called_once_with(
            mid=200,
            addr=1,
            device_name="dev1",
            product_key="pk1",
            port=1,
            mode=1,
            duration=600,
        )

    @pytest.mark.asyncio
    async def test_async_open_valve_applies_response_state_end_to_end(self):
        """control_work_mode response is decoded and pushed to coordinator, bypassing the next poll.

        Covered end to end in one test: control_work_mode returns a real ASCII
        payload and async_set_updated_data is asserted directly, rather than
        exercising the decode and coordinator-push halves separately.
        """
        valve = _make_valve(model=models.HTV245FRF)
        valve.coordinator.async_set_updated_data = MagicMock()
        valve._get_configured_duration_seconds = MagicMock(return_value=600)
        mock_control = AsyncMock(return_value=SAMPLE_HTV245_ASCII_PAYLOAD)
        valve.coordinator._client.control_work_mode = mock_control

        await valve.async_open_valve()

        mock_control.assert_called_once()
        valve.coordinator.async_set_updated_data.assert_called_once()
        updated = valve.coordinator.async_set_updated_data.call_args.args[0]
        assert updated["sensors"]["100_200_1"]["data"]["zones"]

    @pytest.mark.asyncio
    async def test_async_open_valve_with_kwargs_duration(self):
        """async_open_valve with duration kwarg should use that value, not configured."""
        valve = _make_valve()
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode = mock_control

        await valve.async_open_valve(duration=120)

        mock_control.assert_called_once()
        _, kwargs = mock_control.call_args
        assert kwargs["duration"] == 120
        assert kwargs["mode"] == 1

    @pytest.mark.asyncio
    async def test_async_close_valve(self):
        """async_close_valve should call control_work_mode with mode=0, duration=0."""
        valve = _make_valve()
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode = mock_control

        await valve.async_close_valve()

        mock_control.assert_called_once_with(
            mid=200,
            addr=1,
            device_name="dev1",
            product_key="pk1",
            port=1,
            mode=0,
            duration=0,
        )

    @pytest.mark.asyncio
    async def test_async_open_valve_falls_back_to_empty_identity_when_absent(self):
        """A sensor_info with no device_name/product_key sends empty strings, not "XXXX"."""
        valve = _make_valve()
        del valve._sensor_info["device_name"]
        del valve._sensor_info["product_key"]
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode = mock_control
        valve._get_configured_duration_seconds = MagicMock(return_value=600)

        await valve.async_open_valve()

        assert mock_control.call_args.kwargs["device_name"] == ""
        assert mock_control.call_args.kwargs["product_key"] == ""

    @pytest.mark.asyncio
    async def test_async_close_valve_falls_back_to_empty_identity_when_absent(self):
        """A sensor_info with no device_name/product_key sends empty strings, not "XXXX"."""
        valve = _make_valve()
        del valve._sensor_info["device_name"]
        del valve._sensor_info["product_key"]
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode = mock_control

        await valve.async_close_valve()

        assert mock_control.call_args.kwargs["device_name"] == ""
        assert mock_control.call_args.kwargs["product_key"] == ""

    @pytest.mark.asyncio
    async def test_async_close_valve_applies_closed_response_state(self, monkeypatch):
        """A successful close response immediately updates coordinator state."""

        valve = _make_valve(model=models.HTV245FRF)
        valve.coordinator.async_set_updated_data = MagicMock()
        valve.coordinator.record_valve_command = MagicMock()
        valve.coordinator._client.control_work_mode = AsyncMock(return_value="close-response")
        _patch_decoder(
            monkeypatch,
            models.HTV245FRF,
            MagicMock(
                return_value={
                    "type": "valve_hub",
                    "hub_online": True,
                    "zones": {1: {"open": False, "duration_seconds": 0, "state_raw": 0}},
                }
            ),
        )

        await valve.async_close_valve()

        valve.coordinator.record_valve_command.assert_called_once_with("100_200_1", 1)
        updated = valve.coordinator.async_set_updated_data.call_args.args[0]
        assert updated["sensors"]["100_200_1"]["data"]["zones"][1]["open"] is False
        assert updated["sensors"]["100_200_1"]["data"]["zones"][1]["duration_seconds"] == 0

    def test_apply_response_state_updates_coordinator(self):
        """_apply_response_state should call async_set_updated_data when raw_state given."""
        valve = _make_valve(model=models.HTV245FRF)
        valve.coordinator.async_set_updated_data = MagicMock()

        # Canonical two-zone ASCII payload from maintainer's HTV245FRF
        valve._apply_response_state(SAMPLE_HTV245_ASCII_PAYLOAD)

        valve.coordinator.async_set_updated_data.assert_called_once()
        updated = valve.coordinator.async_set_updated_data.call_args.args[0]
        assert updated["sensors"]["100_200_1"]["data"]["zones"]  # non-empty

    def test_apply_response_state_routes_htv145(self):
        """HTV145FRF control responses decode via the HTV145 decoder."""
        valve = _make_valve(model=models.HTV145FRF)
        valve.coordinator.async_set_updated_data = MagicMock()

        valve._apply_response_state(SAMPLE_HTV145_OPEN_PAYLOAD)

        valve.coordinator.async_set_updated_data.assert_called_once()
        updated = valve.coordinator.async_set_updated_data.call_args.args[0]
        zones = updated["sensors"]["100_200_1"]["data"]["zones"]
        assert zones[1]["open"] is True
        assert zones[1]["duration_seconds"] == 1200

    def test_apply_response_state_routes_htv157b(self):
        """HTV157B control responses decode via the same single-outlet decoder.

        A wrong decoder here would inject an empty zones dict over the zone
        the poll had just read.
        """
        valve = _make_valve(model=models.HTV157B)
        valve.coordinator.async_set_updated_data = MagicMock()

        valve._apply_response_state(SAMPLE_HTV157B_IDLE_PAYLOAD)

        valve.coordinator.async_set_updated_data.assert_called_once()
        updated = valve.coordinator.async_set_updated_data.call_args.args[0]
        zones = updated["sensors"]["100_200_1"]["data"]["zones"]
        assert zones[1]["open"] is False

    def test_apply_response_state_routes_htp115frf(self):
        """HTP115FRF control responses decode via the single-outlet decoder, keeping the zone."""
        valve = _make_valve(model=models.HTP115FRF)
        valve.coordinator.async_set_updated_data = MagicMock()

        valve._apply_response_state(SAMPLE_HTP115_IDLE_PAYLOAD)

        valve.coordinator.async_set_updated_data.assert_called_once()
        updated = valve.coordinator.async_set_updated_data.call_args.args[0]
        zones = updated["sensors"]["100_200_1"]["data"]["zones"]
        assert zones[1]["open"] is False

    def test_apply_response_state_routes_htp160frf(self):
        """HTP160FRF control responses decode via the same single-outlet decoder.

        A wrong decoder here would inject an empty zones dict over the zone
        the poll had just read.
        """
        valve = _make_valve(model=models.HTP160FRF)
        valve.coordinator.async_set_updated_data = MagicMock()

        valve._apply_response_state(SAMPLE_HTP160_IDLE_PAYLOAD)

        valve.coordinator.async_set_updated_data.assert_called_once()
        updated = valve.coordinator.async_set_updated_data.call_args.args[0]
        zones = updated["sensors"]["100_200_1"]["data"]["zones"]
        assert zones[1]["open"] is False

    def test_apply_response_state_none_skips(self):
        """_apply_response_state with None should not call async_set_updated_data."""
        valve = _make_valve()
        valve.coordinator.async_set_updated_data = MagicMock()

        valve._apply_response_state(None)

        valve.coordinator.async_set_updated_data.assert_not_called()

    def test_apply_response_state_empty_skips(self):
        """_apply_response_state with empty string should not call async_set_updated_data."""
        valve = _make_valve()
        valve.coordinator.async_set_updated_data = MagicMock()

        valve._apply_response_state("")

        valve.coordinator.async_set_updated_data.assert_not_called()

    def test_apply_response_state_no_sensors_key_at_all_does_not_raise(self):
        """coordinator.data with no "sensors" key must not crash a live response decode."""
        valve = _make_valve(model=models.HTV245FRF)
        valve.coordinator.async_set_updated_data = MagicMock()
        del valve.coordinator.data["sensors"]

        valve._apply_response_state(SAMPLE_HTV245_ASCII_PAYLOAD)  # must not raise

        valve.coordinator.async_set_updated_data.assert_not_called()

    def test_get_configured_duration_when_entity_id_not_registered(self, monkeypatch):
        """Registry returns None (duration entity not yet registered) -> fall back to default.

        Covers the ``if entity_id:`` falsy branch at valve.py:187->195, which fires
        on the first open_valve call before the companion number entity has been
        added to the registry.
        """
        import sys

        valve = _make_valve()

        mock_registry = MagicMock()
        mock_registry.async_get_entity_id.return_value = None
        mock_er_module = MagicMock()
        mock_er_module.async_get.return_value = mock_registry

        # Binding via sys.modules alone isn't enough when the parent stub
        # already cached an auto-MagicMock attribute for entity_registry on
        # first access; rebind the parent attr so ``from homeassistant.helpers
        # import entity_registry as er`` resolves to our mock.
        monkeypatch.setitem(sys.modules, "homeassistant.helpers.entity_registry", mock_er_module)
        monkeypatch.setattr(
            sys.modules["homeassistant.helpers"],
            "entity_registry",
            mock_er_module,
            raising=False,
        )

        assert valve._get_configured_duration_seconds() == DEFAULT_DURATION_SECONDS

    def test_get_configured_duration_falls_back_to_default(self, monkeypatch):
        """If entity registry lookup finds entity_id but state is None, fall back to default."""
        import sys

        valve = _make_valve()

        # Mock the entity registry import chain: entity_id found but state is None
        mock_registry = MagicMock()
        mock_registry.async_get_entity_id.return_value = "number.rainpoint_valve_zone1_duration"
        mock_er_module = MagicMock()
        mock_er_module.async_get.return_value = mock_registry

        # hass.states.get returns None, state not available yet
        valve.hass.states.get.return_value = None

        # Use monkeypatch.setitem so that if conftest later adds
        # homeassistant.helpers.entity_registry to _HA_STUBS, pytest's
        # teardown restores the original stub rather than deleting it
        # (which would break tests running after this one in the same session).
        monkeypatch.setitem(sys.modules, "homeassistant.helpers.entity_registry", mock_er_module)

        assert valve._get_configured_duration_seconds() == DEFAULT_DURATION_SECONDS

    def test_get_configured_duration_parses_numeric_state(self, monkeypatch):
        """Entity registry finds entity, state is numeric minutes -> returns minutes*60."""
        import sys

        valve = _make_valve()

        mock_registry = MagicMock()
        mock_registry.async_get_entity_id.return_value = "number.rainpoint_valve_zone1_duration"
        mock_er_module = MagicMock()
        mock_er_module.async_get.return_value = mock_registry

        fake_state = MagicMock()
        fake_state.state = "5"  # 5 minutes -> 300 seconds
        valve.hass.states.get.return_value = fake_state

        monkeypatch.setitem(sys.modules, "homeassistant.helpers.entity_registry", mock_er_module)

        assert valve._get_configured_duration_seconds() == 300

    def test_get_configured_duration_rejects_non_numeric_state(self, monkeypatch):
        """Non-numeric state ('unknown') falls through to the default."""
        import sys

        valve = _make_valve()

        mock_registry = MagicMock()
        mock_registry.async_get_entity_id.return_value = "number.rainpoint_valve_zone1_duration"
        mock_er_module = MagicMock()
        mock_er_module.async_get.return_value = mock_registry

        fake_state = MagicMock()
        fake_state.state = "unknown"
        valve.hass.states.get.return_value = fake_state

        monkeypatch.setitem(sys.modules, "homeassistant.helpers.entity_registry", mock_er_module)

        assert valve._get_configured_duration_seconds() == DEFAULT_DURATION_SECONDS

    def test_get_configured_duration_min_floor_of_one_second(self, monkeypatch):
        """Fractional minutes always produce at least 1 second (min-floor guard)."""
        import sys

        valve = _make_valve()

        mock_registry = MagicMock()
        mock_registry.async_get_entity_id.return_value = "number.rainpoint_valve_zone1_duration"
        mock_er_module = MagicMock()
        mock_er_module.async_get.return_value = mock_registry

        fake_state = MagicMock()
        fake_state.state = "0.001"  # ~0.06s rounds to 0 -> floor to 1
        valve.hass.states.get.return_value = fake_state

        monkeypatch.setitem(sys.modules, "homeassistant.helpers.entity_registry", mock_er_module)

        assert valve._get_configured_duration_seconds() == 1

    def test_configured_duration_looks_up_this_zones_own_unique_id(self, monkeypatch):
        """The companion number lookup is keyed on this zone's own hid/mid/addr/zone, not a stray None."""
        from custom_components.rainpoint import valve as valve_mod

        valve = _make_valve()
        mock_lookup = MagicMock(return_value=None)
        monkeypatch.setattr(valve_mod, "_duration_number_value", mock_lookup)

        valve._get_configured_duration_seconds()

        mock_lookup.assert_called_once_with(valve.hass, "rainpoint_100_200_1_zone1_duration")


class TestDurationNumberValue:
    """Direct coverage of _duration_number_value's own entity-registry lookup."""

    def test_reads_state_for_the_resolved_entity_id(self, monkeypatch):
        """hass.states.get is called with the entity_id the registry actually resolved, not a constant."""
        import sys

        hass = MagicMock()
        mock_registry = MagicMock()
        mock_registry.async_get_entity_id.return_value = "number.rainpoint_valve_zone1_duration"
        mock_er_module = MagicMock()
        mock_er_module.async_get.return_value = mock_registry

        fake_state = MagicMock()
        fake_state.state = "5"
        hass.states.get.return_value = fake_state

        monkeypatch.setitem(sys.modules, "homeassistant.helpers.entity_registry", mock_er_module)
        monkeypatch.setattr(
            sys.modules["homeassistant.helpers"],
            "entity_registry",
            mock_er_module,
            raising=False,
        )

        result = _duration_number_value(hass, "rainpoint_100_200_1_zone1_duration")

        hass.states.get.assert_called_once_with("number.rainpoint_valve_zone1_duration")
        assert result == 5.0


class TestValveInit:
    """Tests for RainPointValveEntity.__init__ (lines 75-86)."""

    def test_init_builds_unique_id_and_name(self):
        """__init__ populates unique_id and name using hid/mid/addr/sub_name/zone."""
        from custom_components.rainpoint.valve import RainPointValveEntity

        mock_coordinator = MagicMock()
        mock_coordinator.data = {"sensors": {}}
        sensor_info = {
            "hid": 10,
            "mid": 20,
            "addr": 3,
            "sub_name": "Backyard",
            "model": "HTV245FRF",
        }

        valve = RainPointValveEntity(mock_coordinator, "10_20_3", sensor_info, 2)

        assert valve._sensor_key == "10_20_3"
        assert valve._zone_num == 2
        assert valve._attr_unique_id == "rainpoint_10_20_3_zone2"
        assert valve._attr_name == "Zone 2"

    def test_init_defaults_sub_name_when_missing(self):
        """Missing sub_name leaves the entity name unaffected.

        The device page falls back to '{model} {addr}' instead, since the
        display name is now composed by Home Assistant from device_info
        rather than interpolated here.
        """
        from custom_components.rainpoint.valve import RainPointValveEntity

        mock_coordinator = MagicMock()
        mock_coordinator.data = {"sensors": {}}
        sensor_info = {"hid": 1, "mid": 2, "addr": 7, "model": "HTV245FRF"}

        valve = RainPointValveEntity(mock_coordinator, "1_2_7", sensor_info, 1)

        assert valve._attr_name == "Zone 1"
        assert valve.device_info["name"] == "HTV245FRF 7"


class TestValveSetupEntry:
    """Tests for valve.async_setup_entry (lines 31-58)."""

    @pytest.mark.asyncio
    async def test_setup_entry_creates_one_entity_per_zone(self):
        """One valve entity per zone reported in the decoded payload."""
        from custom_components.rainpoint.valve import async_setup_entry

        sensors = {
            "10_20_1": {
                "hid": 10,
                "mid": 20,
                "addr": 1,
                "sub_name": "Hub A",
                "model": models.HTV245FRF,
                "data": {
                    "hub_online": True,
                    "zones": {
                        1: {"open": False, "duration_seconds": 0, "state_raw": 0},
                        2: {"open": True, "duration_seconds": 300, "state_raw": 1},
                    },
                },
            }
        }
        mock_coordinator = MagicMock()
        mock_coordinator.data = {"sensors": sensors}

        hass = MagicMock()
        entry = MagicMock()
        entry.entry_id = "e1"
        hass.data = {DOMAIN: {"e1": {"coordinator": mock_coordinator}}}

        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        assert len(captured) == 2
        # Zones are processed in sorted order
        assert captured[0]._zone_num == 1
        assert captured[1]._zone_num == 2

    @pytest.mark.asyncio
    async def test_setup_entry_creates_entities_for_valve_345(self):
        """HTV345FRF creates one valve entity per reported zone."""
        from custom_components.rainpoint.valve import async_setup_entry

        sensors = {
            "10_20_1": {
                "hid": 10,
                "mid": 20,
                "addr": 1,
                "sub_name": "HTV345",
                "model": models.HTV345FRF,
                "data": {
                    "hub_online": True,
                    "zones": {
                        1: {"open": False, "duration_seconds": 0, "state_raw": 0},
                        2: {"open": False, "duration_seconds": 0, "state_raw": 0},
                        3: {"open": True, "duration_seconds": 300, "state_raw": 1},
                    },
                },
            }
        }
        mock_coordinator = MagicMock()
        mock_coordinator.data = {"sensors": sensors}

        hass = MagicMock()
        entry = MagicMock()
        entry.entry_id = "e1"
        hass.data = {DOMAIN: {"e1": {"coordinator": mock_coordinator}}}

        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        assert [entity._zone_num for entity in captured] == [1, 2, 3]
        assert all(entity._sensor_info["model"] == models.HTV345FRF for entity in captured)

    @pytest.mark.asyncio
    async def test_setup_entry_creates_four_valves_from_a_real_htv445_frame(self):
        """HTV445FRF gets one valve per zone, decoded from the reporter's own capture.

        Driven off the real payload rather than a hand-built zones dict, so the
        registry entry, the decoder and the zone fan-out are proven together.
        """
        from custom_components.rainpoint.valve import async_setup_entry

        sensors = {
            "10_20_1": {
                "hid": 10,
                "mid": 20,
                "addr": 1,
                "sub_name": "HTV445",
                "model": models.HTV445FRF,
                "data": _decode_subdevice_payload(models.HTV445FRF, SAMPLE_HTV445_TLV_PAYLOAD),
            }
        }
        mock_coordinator = MagicMock()
        mock_coordinator.data = {"sensors": sensors}

        hass = MagicMock()
        entry = MagicMock()
        entry.entry_id = "e1"
        hass.data = {DOMAIN: {"e1": {"coordinator": mock_coordinator}}}

        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await async_setup_entry(hass, entry, async_add_entities)

        assert [entity._zone_num for entity in captured] == [1, 2, 3, 4]
        assert all(entity.is_closed for entity in captured)

    @pytest.mark.asyncio
    async def test_setup_entry_skips_non_valve_models(self):
        """Non-valve models are skipped; no entities created."""
        from custom_components.rainpoint.valve import async_setup_entry

        sensors = {
            "10_20_1": {
                "hid": 10,
                "mid": 20,
                "addr": 1,
                "model": "HCS021FRF",  # not a valve model
                "data": {"hub_online": True, "zones": {1: {"open": False}}},
            }
        }
        mock_coordinator = MagicMock()
        mock_coordinator.data = {"sensors": sensors}

        hass = MagicMock()
        entry = MagicMock()
        entry.entry_id = "e1"
        hass.data = {DOMAIN: {"e1": {"coordinator": mock_coordinator}}}

        async_add_entities = MagicMock()
        await async_setup_entry(hass, entry, async_add_entities)

        assert not async_add_entities.called

    @pytest.mark.asyncio
    async def test_setup_entry_creates_no_valve_for_a_silent_entry(self):
        """A valve model with no status at all (raw_status={}) has no
        zones to walk, so it produces no valve entity rather than raising."""
        from custom_components.rainpoint.valve import async_setup_entry

        sensors = {
            "10_20_1": {
                "hid": 10,
                "mid": 20,
                "addr": 1,
                "sub_name": "Hub A",
                "model": models.HTV245FRF,
                "raw_status": {},
                "data": {"type": SILENT_DATA_TYPE, "silent_state": "never_reported"},
            }
        }
        mock_coordinator = MagicMock()
        mock_coordinator.data = {"sensors": sensors}

        hass = MagicMock()
        entry = MagicMock()
        entry.entry_id = "e1"
        entry.options = {}
        hass.data = {DOMAIN: {"e1": {"coordinator": mock_coordinator}}}

        async_add_entities = MagicMock()
        await async_setup_entry(hass, entry, async_add_entities)

        assert not async_add_entities.called

    @pytest.mark.asyncio
    async def test_setup_entry_skips_non_dict_sensor_records(self):
        """A malformed sub-device record must not abort setup and drop valid valve entities."""
        from custom_components.rainpoint.valve import async_setup_entry

        sensors = {
            "bad": "not-a-dict",
            "10_20_1": {
                "hid": 10,
                "mid": 20,
                "addr": 1,
                "model": models.HTV245FRF,
                "data": {"hub_online": True, "zones": {1: {"open": False, "duration_seconds": 0, "state_raw": 0}}},
            },
        }
        mock_coordinator = MagicMock()
        mock_coordinator.data = {"sensors": sensors}

        hass = MagicMock()
        entry = MagicMock()
        entry.entry_id = "e1"
        entry.options = {}
        hass.data = {DOMAIN: {"e1": {"coordinator": mock_coordinator}}}

        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)

        assert len(captured) == 1
        assert captured[0]._zone_num == 1

    @pytest.mark.asyncio
    async def test_setup_entry_skips_when_no_zones(self):
        """Valve model with empty zones dict produces no entities."""
        from custom_components.rainpoint.valve import async_setup_entry

        sensors = {
            "10_20_1": {
                "hid": 10,
                "mid": 20,
                "addr": 1,
                "model": models.HTV245FRF,
                "data": {"hub_online": False, "zones": {}},
            }
        }
        mock_coordinator = MagicMock()
        mock_coordinator.data = {"sensors": sensors}

        hass = MagicMock()
        entry = MagicMock()
        entry.entry_id = "e1"
        hass.data = {DOMAIN: {"e1": {"coordinator": mock_coordinator}}}

        async_add_entities = MagicMock()
        await async_setup_entry(hass, entry, async_add_entities)

        assert not async_add_entities.called

    @pytest.mark.asyncio
    async def test_setup_entry_handles_missing_data(self):
        """Sensor entry with no 'data' key yields empty zones -> no entities."""
        from custom_components.rainpoint.valve import async_setup_entry

        sensors = {
            "10_20_1": {
                "hid": 10,
                "mid": 20,
                "addr": 1,
                "model": models.HTV245FRF,
                # No "data" key at all
            }
        }
        mock_coordinator = MagicMock()
        mock_coordinator.data = {"sensors": sensors}

        hass = MagicMock()
        entry = MagicMock()
        entry.entry_id = "e1"
        hass.data = {DOMAIN: {"e1": {"coordinator": mock_coordinator}}}

        async_add_entities = MagicMock()
        await async_setup_entry(hass, entry, async_add_entities)

        assert not async_add_entities.called

    @pytest.mark.asyncio
    async def test_missing_sensors_key_is_treated_as_no_sensors(self):
        """coordinator.data with no "sensors" key at all must not crash setup."""
        from custom_components.rainpoint.valve import async_setup_entry

        mock_coordinator = MagicMock()
        mock_coordinator.data = {}
        hass = MagicMock()
        entry = MagicMock()
        entry.entry_id = "e1"
        entry.options = {}
        hass.data = {DOMAIN: {"e1": {"coordinator": mock_coordinator}}}

        async_add_entities = MagicMock()
        await async_setup_entry(hass, entry, async_add_entities)  # must not raise

        assert not async_add_entities.called

    @pytest.mark.asyncio
    async def test_hic801w_station_valves_get_the_real_coordinator_and_key(self):
        """The HIC801W station-valve builder is called with this setup's own coordinator and key."""
        from custom_components.rainpoint.valve import async_setup_entry

        sensors = {
            "10_20_1": {
                "hid": 10,
                "mid": 20,
                "addr": 1,
                "sub_name": "Controller",
                "model": models.HIC801W,
                "device_name": "dev1",
                "product_key": "pk1",
                "data": decode_hic801w(SAMPLE_HIC801W_IDLE_PAYLOAD),
            }
        }
        mock_coordinator = MagicMock()
        mock_coordinator.data = {"sensors": sensors}

        hass = MagicMock()
        entry = MagicMock()
        entry.entry_id = "e1"
        entry.options = {}
        hass.data = {DOMAIN: {"e1": {"coordinator": mock_coordinator}}}

        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)

        assert len(captured) == HIC801W_STATION_COUNT
        assert all(v.coordinator is mock_coordinator for v in captured)
        assert all(v._sensor_key == "10_20_1" for v in captured)


class TestValveSetupEntryGenericControl:
    """The generic-control branch: build_generic_valve_entities wiring."""

    @staticmethod
    def _hass_entry(sensors):
        """Build a mock hass and config entry with generic control enabled over sensors."""
        mock_coordinator = MagicMock()
        mock_coordinator.data = {"sensors": sensors}
        hass = MagicMock()
        entry = MagicMock()
        entry.entry_id = "e1"
        entry.options = {CONF_GENERIC_CONTROL_ENABLED: True}
        hass.data = {DOMAIN: {"e1": {"coordinator": mock_coordinator}}}
        return hass, entry, mock_coordinator

    @pytest.mark.asyncio
    async def test_builder_receives_the_coordinator_key_and_full_slug(self, monkeypatch):
        """build_generic_valve_entities gets this call's own coordinator, key and slug."""
        from custom_components.rainpoint.valve import async_setup_entry

        sensor_info = {"hid": 300, "mid": 400, "addr": 1}
        hass, entry, mock_coordinator = self._hass_entry({"300_400_1": sensor_info})

        captured_calls: list = []
        mock_builder = MagicMock(side_effect=lambda *args: captured_calls.append(args) or [])
        monkeypatch.setattr("custom_components.rainpoint.generic_control.build_generic_valve_entities", mock_builder)

        await async_setup_entry(hass, entry, MagicMock())

        [call_coordinator, call_key, call_info, call_slug] = captured_calls[0]
        assert call_coordinator is mock_coordinator
        assert call_key == "300_400_1"
        assert call_info is sensor_info
        assert call_slug == "300_400_1"

    @pytest.mark.asyncio
    async def test_base_slug_falls_back_to_empty_string_for_a_missing_hid(self, monkeypatch):
        """A sub-device record with no hid leaves that slug segment empty, not "None"."""
        from custom_components.rainpoint.valve import async_setup_entry

        hass, entry, _coord = self._hass_entry({"key1": {"mid": 500, "addr": 2}})

        captured_calls: list = []
        mock_builder = MagicMock(side_effect=lambda *args: captured_calls.append(args) or [])
        monkeypatch.setattr("custom_components.rainpoint.generic_control.build_generic_valve_entities", mock_builder)

        await async_setup_entry(hass, entry, MagicMock())

        assert captured_calls[0][3] == "_500_2"

    @pytest.mark.asyncio
    async def test_base_slug_falls_back_to_empty_string_for_a_missing_mid(self, monkeypatch):
        """A sub-device record with no mid leaves that slug segment empty, not "None"."""
        from custom_components.rainpoint.valve import async_setup_entry

        hass, entry, _coord = self._hass_entry({"key1": {"hid": 300, "addr": 2}})

        captured_calls: list = []
        mock_builder = MagicMock(side_effect=lambda *args: captured_calls.append(args) or [])
        monkeypatch.setattr("custom_components.rainpoint.generic_control.build_generic_valve_entities", mock_builder)

        await async_setup_entry(hass, entry, MagicMock())

        assert captured_calls[0][3] == "300__2"

    @pytest.mark.asyncio
    async def test_base_slug_falls_back_to_empty_string_for_a_missing_addr(self, monkeypatch):
        """A sub-device record with no addr leaves that slug segment empty, not "None"."""
        from custom_components.rainpoint.valve import async_setup_entry

        hass, entry, _coord = self._hass_entry({"key1": {"hid": 300, "mid": 500}})

        captured_calls: list = []
        mock_builder = MagicMock(side_effect=lambda *args: captured_calls.append(args) or [])
        monkeypatch.setattr("custom_components.rainpoint.generic_control.build_generic_valve_entities", mock_builder)

        await async_setup_entry(hass, entry, MagicMock())

        assert captured_calls[0][3] == "300_500_"


class TestValveExtraAttributes:
    """Cover branches in extra_state_attributes (lines 131-150)."""

    def test_extra_attrs_device_timestamp_present(self):
        """device_timestamp in data flows through with method/source."""
        valve = _make_valve()
        sensors = valve.coordinator.data["sensors"]
        sensors["100_200_1"]["data"]["device_timestamp"] = "2024-01-01T00:00:00+00:00"
        sensors["100_200_1"]["data"]["timestamp_method"] = "rtc"
        sensors["100_200_1"]["data"]["timestamp_source"] = "device"

        attrs = valve.extra_state_attributes
        assert attrs["device_timestamp"] == "2024-01-01T00:00:00+00:00"
        assert attrs["timestamp_method"] == "rtc"
        assert attrs["timestamp_source"] == "device"

    def test_extra_attrs_server_timestamp_fallback(self):
        """server_timestamp used when device_timestamp missing."""
        valve = _make_valve()
        sensors = valve.coordinator.data["sensors"]
        sensors["100_200_1"]["data"]["server_timestamp"] = "2024-02-02T00:00:00+00:00"

        attrs = valve.extra_state_attributes
        assert attrs["device_timestamp"] == "2024-02-02T00:00:00+00:00"
        assert attrs["timestamp_source"] == "server"

    def test_extra_attrs_no_zone_no_firmware(self):
        """No zone data and no firmware_version -> empty attrs (aside from possibly timestamps)."""
        valve = _make_valve()
        sensors = valve.coordinator.data["sensors"]
        sensors["100_200_1"]["data"]["zones"] = {}  # zone 1 vanishes
        sensors["100_200_1"].pop("firmware_version", None)

        attrs = valve.extra_state_attributes
        assert "duration_seconds" not in attrs
        assert "firmware_version" not in attrs
        assert "device_timestamp" not in attrs

    def test_extra_attrs_zone_without_duration_still_emits_state_raw(self):
        """Zone dict without duration_seconds still sets state_raw."""
        valve = _make_valve(zone_data={"open": True, "state_raw": 9})
        attrs = valve.extra_state_attributes
        assert attrs["state_raw"] == 9
        assert "duration_seconds" not in attrs


class TestApplyResponseStateBranches:
    """Cover _apply_response_state edge branches (lines 213, 215, 219)."""

    def test_apply_response_state_uses_the_model_rows_decoder(self, monkeypatch):
        """The valve hub's response decodes through its own MODELS row."""
        valve = _make_valve(model=models.HTV0540FRF)
        valve.coordinator.async_set_updated_data = MagicMock()

        spy = MagicMock(side_effect=ValueError("bad frame"))
        _patch_decoder(monkeypatch, models.HTV0540FRF, spy)

        valve._apply_response_state("whatever-payload")

        spy.assert_called_once_with("whatever-payload")
        valve.coordinator.async_set_updated_data.assert_not_called()

    def test_apply_response_state_uses_htv_decoder_for_valve_345(self, monkeypatch):
        """HTV345FRF routes control responses through its row's decoder."""
        valve = _make_valve(model=models.HTV345FRF)
        valve.coordinator.async_set_updated_data = MagicMock()

        decoded = {
            "type": "valve_hub",
            "hub_online": True,
            "zones": {1: {"open": False, "duration_seconds": 0, "state_raw": 0}},
        }
        spy = MagicMock(return_value=decoded)
        _patch_decoder(monkeypatch, models.HTV345FRF, spy)

        valve._apply_response_state("whatever-payload")

        spy.assert_called_once_with("whatever-payload")
        valve.coordinator.async_set_updated_data.assert_called_once()

    def test_apply_response_state_key_missing_in_sensors(self):
        """If the sensor_key is not in coordinator.data['sensors'], return without update."""
        valve = _make_valve(model=models.HTV245FRF)
        valve._sensor_key = "not_in_data"
        valve.coordinator.async_set_updated_data = MagicMock()

        valve._apply_response_state("1,-84,1;1,0,0,300;0,0,0,0")

        valve.coordinator.async_set_updated_data.assert_not_called()

    def test_apply_response_state_decoder_rejects(self, monkeypatch):
        """A response the decoder rejects short-circuits before async_set_updated_data."""
        valve = _make_valve(model=models.HTV245FRF)
        valve.coordinator.async_set_updated_data = MagicMock()

        _patch_decoder(monkeypatch, models.HTV245FRF, MagicMock(side_effect=ValueError("bad frame")))
        valve._apply_response_state("anything")

        valve.coordinator.async_set_updated_data.assert_not_called()


class TestValveZoneDataEdges:
    """Cover _zone_data/available branches when sensors/info/data missing."""

    def test_zone_data_returns_none_when_sensor_key_absent(self):
        """Sensor key not in coordinator.data['sensors'] -> _zone_data is None."""
        valve = _make_valve()
        valve._sensor_key = "missing"
        assert valve._zone_data is None

    def test_zone_data_returns_none_when_data_absent(self):
        """Sensor entry present but 'data' is falsy -> _zone_data is None."""
        valve = _make_valve()
        valve.coordinator.data["sensors"]["100_200_1"]["data"] = None
        assert valve._zone_data is None

    def test_available_false_when_sensor_key_absent(self):
        """available returns False when sensor key not in sensors dict."""
        valve = _make_valve()
        valve._sensor_key = "missing"
        assert valve.available is False

    def test_empty_coordinator_data_reads_as_no_reading(self):
        """A None coordinator.data yields no zone and an unavailable valve rather than raising."""
        valve = _make_valve()
        valve.coordinator.data = None
        assert valve._zone_data is None
        assert valve.available is False


class TestValveEntitiesAppearWithinTheSession:
    """A valve reporting no zones at setup still gains them later.

    Drives the real order rather than injecting a ready-made snapshot:
    construct, first refresh, platform setup, then further refreshes. The
    entity set is otherwise frozen at the first refresh, so a valve that is
    silent or zone-less when the platform sets up would never gain a control
    entity in that session no matter how long it ran.
    """

    @staticmethod
    def _hub(zones_reported):
        """A valve hub record whose child reports zones only when asked to."""
        return make_valve_zone_status(zones_reported=zones_reported)

    @pytest.mark.asyncio
    async def test_zones_arriving_after_setup_create_their_valve_entities(self):
        """The listener is what turns a later poll into a control entity."""
        from custom_components.rainpoint.const import CONF_HIDS
        from custom_components.rainpoint.coordinator import RainPointCoordinator
        from custom_components.rainpoint.valve import async_setup_entry

        client = AsyncMock()
        client.get_devices_by_hid.return_value = [
            {
                "mid": 20,
                "name": "Hub A",
                "deviceName": "d",
                "productKey": "pk",
                "homeName": "H",
                "subDevices": [{"addr": 1, "name": "Hub A", "model": models.HTV245FRF, "softVer": "127"}],
            }
        ]
        client.get_multiple_device_status.return_value = self._hub(zones_reported=False)

        entry = MagicMock()
        entry.entry_id = "e1"
        entry.data = {CONF_HIDS: [10]}
        entry.options = {}
        hass = MagicMock()
        hass.data = {DOMAIN: {"e1": {}}}

        coordinator = RainPointCoordinator(hass, client, entry)
        hass.data[DOMAIN]["e1"]["coordinator"] = coordinator

        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))

        await coordinator.async_config_entry_first_refresh()
        await async_setup_entry(hass, entry, async_add_entities)

        assert captured == []
        assert coordinator._listeners

        client.get_multiple_device_status.return_value = self._hub(zones_reported=True)
        await coordinator.async_refresh()

        assert [e._zone_num for e in captured] == [1, 2]

        # Steady state must not offer the same zones a second time.
        await coordinator.async_refresh()
        assert [e._zone_num for e in captured] == [1, 2]

    @pytest.mark.asyncio
    async def test_a_zone_arriving_later_joins_the_first_zones_ledger_entry(self):
        """The append rule, driven through a real coordinator timeline.

        A per-zone platform emits for one key across several polls, so a
        ledger that replaced rather than appended would leave the first zone's
        row unrecorded and therefore unremovable, while every other test in
        the suite still passed.
        """
        from custom_components.rainpoint.const import CONF_HIDS
        from custom_components.rainpoint.coordinator import RainPointCoordinator
        from custom_components.rainpoint.entity import late_adders
        from custom_components.rainpoint.valve import async_setup_entry

        client = AsyncMock()
        client.get_devices_by_hid.return_value = [
            {
                "mid": 20,
                "name": "Hub A",
                "deviceName": "d",
                "productKey": "pk",
                "homeName": "H",
                "subDevices": [{"addr": 1, "name": "Hub A", "model": models.HTV245FRF, "softVer": "127"}],
            }
        ]
        # The captured two-zone frame with zone 2's entries removed, so the
        # first poll reports one zone and the second reports both.
        one_zone = [{"mid": 20, "subDeviceStatus": [{"id": "D01", "value": ONE_ZONE_TLV_PAYLOAD, "time": 1785420002247}]}]
        client.get_multiple_device_status.return_value = one_zone

        entry = MagicMock()
        entry.entry_id = "e1"
        entry.data = {CONF_HIDS: [10]}
        entry.options = {}
        hass = MagicMock()
        hass.data = {DOMAIN: {"e1": {}}}

        coordinator = RainPointCoordinator(hass, client, entry)
        hass.data[DOMAIN]["e1"]["coordinator"] = coordinator

        offered = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: offered.extend(e._attr_unique_id for e in ents))

        await coordinator.async_config_entry_first_refresh()
        await async_setup_entry(hass, entry, async_add_entities)

        key = "10_20_1"
        adder = late_adders(hass.data[DOMAIN]["e1"])[0]
        assert adder.ledger.unique_ids_for(key) == frozenset({"rainpoint_10_20_1_zone1"})

        client.get_multiple_device_status.return_value = make_valve_zone_status(zones_reported=True)
        await coordinator.async_refresh()

        assert adder.ledger.unique_ids_for(key) == frozenset({"rainpoint_10_20_1_zone1", "rainpoint_10_20_1_zone2"})
        assert offered.count("rainpoint_10_20_1_zone1") == 1


def _valve_hub_status(connected_value):
    """One valve hub whose D01 sub-device reports open zones on every poll
    (never silent) and whose hub-level connected id carries connected_value."""
    return [
        {
            "mid": 200,
            "subDeviceStatus": [
                {"id": "D01", "value": SAMPLE_HTV245_ASCII_PAYLOAD, "time": 1785420002247},
                {"id": "connected", "value": connected_value, "time": 1785420002247},
            ],
        }
    ]


async def _build_valve_availability_timeline():
    """Drive construct -> first refresh (connected) -> platform setup and
    return (coordinator, client, valve).

    The shared preamble of every valve-availability timeline test: a real
    entity object built by the real platform setup off a real first refresh,
    rather than an injected coordinator.data snapshot. Callers keep their own
    assertions and drive their own subsequent polls and pushes off the
    returned client and coordinator.
    """
    from custom_components.rainpoint.const import CONF_HIDS
    from custom_components.rainpoint.coordinator import RainPointCoordinator
    from custom_components.rainpoint.valve import async_setup_entry

    client = AsyncMock()
    client.get_devices_by_hid.return_value = [
        {
            "mid": 200,
            "name": "Hub A",
            "deviceName": "d",
            "productKey": "pk",
            "homeName": "H",
            "subDevices": [{"addr": 1, "name": "Hub A", "model": models.HTV245FRF, "softVer": "127"}],
        }
    ]
    client.get_multiple_device_status.return_value = _valve_hub_status(connected_value="1")

    entry = MagicMock()
    entry.entry_id = "e1"
    entry.data = {CONF_HIDS: [100]}
    entry.options = {}
    hass = MagicMock()
    hass.data = {DOMAIN: {"e1": {}}}

    coordinator = RainPointCoordinator(hass, client, entry)
    hass.data[DOMAIN]["e1"]["coordinator"] = coordinator

    await coordinator.async_config_entry_first_refresh()

    captured = []
    async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
    await async_setup_entry(hass, entry, async_add_entities)

    assert len(captured) >= 1
    return coordinator, client, captured[0]


class TestValveAvailabilityRealTimeline:
    """Drives the real construct -> first refresh -> platform setup ->
    refresh sequence rather than an injected coordinator.data snapshot, so
    the connected-to-disconnected transition is proven on an
    already-constructed entity object."""

    @pytest.mark.asyncio
    async def test_connected_to_disconnected_transition_moves_available(self):
        """Construct, first refresh with connected '1', platform setup,
        assert available True, then a refresh with connected flipped to '0'
        moves the same entity object to available False -- no reload, no
        second setup."""
        coordinator, client, valve = await _build_valve_availability_timeline()
        assert valve.available is True

        client.get_multiple_device_status.return_value = _valve_hub_status(connected_value="0")
        await coordinator.async_refresh()

        assert valve.available is False


class TestValveAvailabilityPushedReconnect:
    """A pushed reconnect must close the valve-availability gate at
    push latency, with no async_refresh() between the pushed dispatch and
    the read that follows it. Companion to TestValveAvailabilityRealTimeline
    above (poll-only) and to TestHubConnectivityPushClearInterleavedTimeline
    in tests/test_coordinator.py, which asserts the Repairs-card
    raise/clear call counts on a fixture that deliberately carries no
    sub-device -- this class's fixture reports the valve sub-device on
    every poll instead, so the two never collide. Do not assert
    ir.async_create_issue / ir.async_delete_issue call counts here, and do
    not merge the two classes back together."""

    @pytest.mark.asyncio
    async def test_pushed_reconnect_flips_availability_and_hub_connected_before_any_poll(self):
        """Construct, first refresh connected, platform setup, poll to
        disconnected (unavailable), then a pushed reconnect with no
        async_refresh() in between moves the same entity object to
        available True and its hub_connected attribute to True."""
        coordinator, client, valve = await _build_valve_availability_timeline()
        assert valve.available is True

        client.get_multiple_device_status.return_value = _valve_hub_status(connected_value="0")
        await coordinator.async_refresh()

        assert valve.available is False
        assert valve.extra_state_attributes["hub_connected"] is False

        # The pushed reconnect: the third pipe-delimited field of
        # SAMPLE_HUB_RECONNECT_FRAME (tests/payload_samples.py), strictly
        # newer than the held poll moment (1785420002247 ms) so the ordering
        # guard admits it. No async_refresh() runs between this dispatch and
        # the reads below.
        coordinator.apply_hub_push_update(200, True, 1785523062039)

        assert valve.available is True
        assert valve.extra_state_attributes["hub_connected"] is True


async def _build_dp_valve_tracer_timeline(model_code=41):
    """Construct -> first refresh -> platform setup for a hub-paired HTV210B.

    Returns (coordinator, client, entities), entities sorted by zone number.
    Mirrors _build_valve_availability_timeline's shape for the DP endpoint's
    own fixture rather than reusing it, since this one needs a different
    model and a different subDevices shape (modelCode carried).

    model_code reaches the fixture so a caller can run the same timeline with
    a code the committed catalog does not list.
    """
    from custom_components.rainpoint.const import CONF_HIDS
    from custom_components.rainpoint.coordinator import RainPointCoordinator
    from custom_components.rainpoint.valve import async_setup_entry

    client = AsyncMock()
    client.get_devices_by_hid.return_value = htv210b_hub_devices(model_code=model_code)
    client.get_multiple_device_status.return_value = htv210b_status()

    entry = MagicMock()
    entry.entry_id = "e1"
    entry.data = {CONF_HIDS: [10]}
    entry.options = {}
    hass = MagicMock()
    hass.data = {DOMAIN: {"e1": {}}}

    coordinator = RainPointCoordinator(hass, client, entry)
    hass.data[DOMAIN]["e1"]["coordinator"] = coordinator

    await coordinator.async_config_entry_first_refresh()

    captured = []
    async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
    await async_setup_entry(hass, entry, async_add_entities)

    captured.sort(key=lambda e: e._zone_num)
    return coordinator, client, captured


def _bind_real_dp_control(client, response_body):
    """Point client.control_work_mode_dp at a real client method reading response_body.

    Returns the real client so a test can assert on the exact JSON body its
    session.post received -- the far end of the stack, not a mocked call.
    """
    real_client = make_mock_session_client()
    real_client.ensure_logged_in = AsyncMock()
    real_client._session.post = MagicMock(return_value=mock_json_response(response_body))
    client.control_work_mode_dp = real_client.control_work_mode_dp
    return real_client


class TestDpValveTracer:
    """End to end: open one HTV210B zone through controlWorkModeDP and decode
    the response's own state blob.

    Covers the open path only. TestDpValveCloseAndCodeFour covers close and the
    code-4 response, and TestDpApplyResponseStateBranches covers
    _apply_response_state's guard clauses.
    """

    @pytest.mark.asyncio
    async def test_setup_builds_dp_entities_for_both_zones(self):
        """A hub-paired HTV210B produces RainPointDpValveEntity for zones 1 and 2."""
        _coordinator, _client, entities = await _build_dp_valve_tracer_timeline()

        assert [e._zone_num for e in entities] == [1, 2]
        assert all(isinstance(e, RainPointDpValveEntity) for e in entities)

    @pytest.mark.asyncio
    async def test_setup_still_builds_dp_entities_under_a_drifted_model_code(self):
        """The same hardware reported under a model code the catalog does not
        list. The pair no longer resolves to a variant, and the model answers
        for it: both zones keep the datapoint endpoint. Routing them to the RF
        endpoint instead would build valves that look healthy and are rejected
        by the cloud on every command, which is what this install had before
        the DP path existed at all.
        """
        _coordinator, _client, entities = await _build_dp_valve_tracer_timeline(model_code=999)

        assert [e._zone_num for e in entities] == [1, 2]
        assert all(isinstance(e, RainPointDpValveEntity) for e in entities)

    @pytest.mark.asyncio
    async def test_open_posts_captured_body_and_applies_response_state(self):
        """Opening zone 1 posts the captured controlWorkModeDP body and the
        response is decoded straight into that entity's read-back state."""
        _coordinator, client, entities = await _build_dp_valve_tracer_timeline()
        zone1 = entities[0]

        real_client = _bind_real_dp_control(client, {"code": 0, "data": {"state": "1,D821AF3C000000B7D1230B1A"}})

        await zone1.async_open_valve(duration=60)

        real_client._session.post.assert_called_once()
        call = real_client._session.post.call_args
        url = call.args[0]
        body = call.kwargs["json"]

        assert url.endswith("/app/device/controlWorkModeDP")
        assert set(body.keys()) == {"mid", "productKey", "deviceName", "mode", "addr", "port", "param", "dpCode"}
        assert body["mode"] == 1
        assert body["port"] == 1
        assert body["dpCode"] == 1
        assert body["param"] == "3C000000"
        assert "duration" not in body

        assert zone1.is_closed is False
        attrs = zone1.extra_state_attributes
        assert attrs["duration_seconds"] == 60
        assert attrs["state_raw"] == 0x21
        assert attrs["event_time"] == "2026-08-05T18:15:17"

    @pytest.mark.asyncio
    async def test_open_merges_zone_and_leaves_the_rest_of_the_poll_intact(self):
        """The merge preserves battery/rssi/hub_online and zone 2's poll-derived entry."""
        coordinator, client, entities = await _build_dp_valve_tracer_timeline()
        zone1 = entities[0]
        key = "10_20_1"
        before = coordinator.data["sensors"][key]["data"]
        assert before["battery_flag"] is not None
        assert before["rssi_dbm"] is not None
        zone2_before = before["zones"][2]

        _bind_real_dp_control(client, {"code": 0, "data": {"state": "1,D821AF3C000000B7D1230B1A"}})

        await zone1.async_open_valve(duration=60)

        after = coordinator.data["sensors"][key]["data"]
        assert after["battery_flag"] == before["battery_flag"]
        assert after["rssi_dbm"] == before["rssi_dbm"]
        assert after["hub_online"] == before["hub_online"]
        assert after["zones"][2] == zone2_before
        assert after["zones"][1]["open"] is True


class TestSilentUnitGuardRealTimeline:
    """The explicit silent-type guard in valve.py's build(), proven through the
    real coordinator-then-setup-then-refresh sequence rather than an injected
    coordinator.data snapshot.

    A Bluetooth-only HTV210B carries model == HTV210B on its silent entry, so
    the model-set check in build() alone would admit it; the silent type is
    what actually discriminates. These tests drive the real timeline so the
    silence genuinely develops (SILENT_DEBOUNCE_POLLS consecutive
    arrived-but-silent polls) before asserting the guard, and the
    silent-then-reporting / reporting-then-silent halves prove the guard
    blocks creation only, never removal.
    """

    @staticmethod
    async def _build_silent_timeline():
        """Construct -> first refresh -> platform setup for an HTV210B that
        never reports. Returns (coordinator, client, hass, entry, captured)."""
        from custom_components.rainpoint.const import CONF_HIDS
        from custom_components.rainpoint.coordinator import RainPointCoordinator
        from custom_components.rainpoint.valve import async_setup_entry

        client = AsyncMock()
        client.get_devices_by_hid.return_value = htv210b_hub_devices()
        client.get_multiple_device_status.return_value = htv210b_silent_status()

        entry = MagicMock()
        entry.entry_id = "e1"
        entry.data = {CONF_HIDS: [10]}
        entry.options = {}
        hass = MagicMock()
        hass.data = {DOMAIN: {"e1": {}}}

        coordinator = RainPointCoordinator(hass, client, entry)
        hass.data[DOMAIN]["e1"]["coordinator"] = coordinator

        await coordinator.async_config_entry_first_refresh()

        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)

        return coordinator, client, hass, entry, captured

    @staticmethod
    async def _build_reporting_timeline():
        """Construct -> first refresh -> platform setup for an HTV210B that
        reports normally from the start. Returns (coordinator, client, hass, entry, captured)."""
        from custom_components.rainpoint.const import CONF_HIDS
        from custom_components.rainpoint.coordinator import RainPointCoordinator
        from custom_components.rainpoint.valve import async_setup_entry

        client = AsyncMock()
        client.get_devices_by_hid.return_value = htv210b_hub_devices()
        client.get_multiple_device_status.return_value = htv210b_status()

        entry = MagicMock()
        entry.entry_id = "e1"
        entry.data = {CONF_HIDS: [10]}
        entry.options = {}
        hass = MagicMock()
        hass.data = {DOMAIN: {"e1": {}}}

        coordinator = RainPointCoordinator(hass, client, entry)
        hass.data[DOMAIN]["e1"]["coordinator"] = coordinator

        await coordinator.async_config_entry_first_refresh()

        captured = []
        async_add_entities = MagicMock(side_effect=lambda ents, **kw: captured.extend(ents))
        await async_setup_entry(hass, entry, async_add_entities)

        return coordinator, client, hass, entry, captured

    @pytest.mark.asyncio
    async def test_a_silent_from_the_start_htv210b_never_offers_a_valve_entity(self):
        """No valve entity across the whole silence timeline, even once the
        debounce elapses and the entry's model alone would have admitted it."""
        coordinator, _client, _hass, _entry, captured = await self._build_silent_timeline()
        key = "10_20_1"
        assert captured == []

        # Every refresh short of the debounce: the key has no trace at all yet.
        for _ in range(SILENT_DEBOUNCE_POLLS - 2):
            await coordinator.async_refresh()
            assert key not in coordinator.data["sensors"]
            assert captured == []

        # The debounce elapses: a silent entry appears, proving the model-set
        # gate alone would have admitted it, and still no entity is offered.
        await coordinator.async_refresh()
        entry = coordinator.data["sensors"][key]
        assert entry["data"]["type"] == SILENT_DATA_TYPE
        assert entry["model"] == models.HTV210B
        assert captured == []

    @pytest.mark.asyncio
    async def test_a_silent_htv210b_that_starts_reporting_gains_its_valve_entities(self):
        """The late adder promotes the entry the moment it stops being silent,
        through the same coordinator listener, with no reload and no second
        async_setup_entry call."""
        coordinator, client, _hass, _entry, captured = await self._build_silent_timeline()
        for _ in range(SILENT_DEBOUNCE_POLLS - 1):
            await coordinator.async_refresh()
        key = "10_20_1"
        assert coordinator.data["sensors"][key]["data"]["type"] == SILENT_DATA_TYPE
        assert captured == []

        client.get_multiple_device_status.return_value = htv210b_status()
        await coordinator.async_refresh()

        assert [e._zone_num for e in captured] == [1, 2]
        assert all(isinstance(e, RainPointDpValveEntity) for e in captured)

    @pytest.mark.asyncio
    async def test_a_reporting_htv210b_that_goes_silent_keeps_its_valve_entities(self):
        """The guard blocks creation only: entities already offered are never
        withdrawn once the same device later goes silent."""
        from custom_components.rainpoint.entity import late_adders

        coordinator, client, hass, entry, captured = await self._build_reporting_timeline()
        assert [e._zone_num for e in captured] == [1, 2]
        offered_before = list(captured)

        client.get_multiple_device_status.return_value = htv210b_silent_status()
        for _ in range(SILENT_DEBOUNCE_POLLS):
            await coordinator.async_refresh()

        key = "10_20_1"
        assert coordinator.data["sensors"][key]["data"]["type"] == SILENT_DATA_TYPE
        assert captured == offered_before

        adder = late_adders(hass.data[DOMAIN][entry.entry_id])[0]
        assert adder.ledger.unique_ids_for(key) == frozenset({"rainpoint_10_20_1_zone1", "rainpoint_10_20_1_zone2"})


class TestDpValveCloseAndCodeFour:
    """Close, and the code-4 already-in-state response, on the DP entity."""

    @pytest.mark.asyncio
    async def test_close_posts_zeroed_param_and_applies_response(self):
        """A close posts mode 0 and param 00000000 with no duration key, and
        the closed response blob is applied to the entity's read-back state."""
        _coordinator, client, entities = await _build_dp_valve_tracer_timeline()
        zone1 = entities[0]

        real_client = _bind_real_dp_control(client, {"code": 0, "data": {"state": "0,D800AF00000000B700000000"}})

        await zone1.async_close_valve()

        body = real_client._session.post.call_args.kwargs["json"]
        assert body["mode"] == 0
        assert body["param"] == "00000000"
        assert "duration" not in body
        assert zone1.is_closed is True

    @pytest.mark.asyncio
    async def test_code_4_response_still_records_command_and_applies_state(self):
        """Code 4 (already in the state asked for) completes the command exactly
        as code 0 does: the staleness guard is armed and the blob is applied."""
        coordinator, client, entities = await _build_dp_valve_tracer_timeline()
        zone1 = entities[0]

        _bind_real_dp_control(client, {"code": 4, "data": {"state": "1,D821AF3C000000B7D1230B1A"}})

        await zone1.async_open_valve(duration=60)

        assert ("10_20_1", 1) in coordinator._last_valve_command_at
        assert zone1.is_closed is False
        assert zone1.extra_state_attributes["duration_seconds"] == 60


def _make_dp_valve(zone_data=None, hub_online=True):
    """Create a RainPointDpValveEntity with a mock coordinator, bypassing __init__.

    A lighter-weight sibling of _make_valve for the DP subclass's own
    _apply_response_state guard-clause branches, which do not need the full
    real-coordinator timeline the tracer tests above drive.
    """
    sensor_key = "100_200_1"
    sensor_info = {
        "hid": 100,
        "mid": 200,
        "addr": 1,
        "sub_name": "BT Valve",
        "model": models.HTV210B,
        "device_name": "dev1",
        "product_key": "pk1",
        "firmware_version": "1.0",
    }
    decoded = {
        "hub_online": hub_online,
        "battery_flag": 1,
        "rssi_dbm": -70,
        "zones": {
            1: zone_data
            if zone_data is not None
            else {"open": True, "duration_seconds": 60, "state_raw": 0x21, "event_time": None}
        },
    }
    mock_coordinator = make_sensor_coordinator(
        model=models.HTV210B,
        data=decoded,
        sub_name="BT Valve",
        firmware_version="1.0",
        extra_sensor_info={"device_name": "dev1", "product_key": "pk1"},
    )

    valve = RainPointDpValveEntity.__new__(RainPointDpValveEntity)
    valve.coordinator = mock_coordinator
    valve._sensor_key = sensor_key
    valve._sensor_info = sensor_info
    valve._zone_num = 1
    valve.hass = MagicMock()
    valve._attr_unique_id = "rainpoint_100_200_1_zone1"
    valve._attr_name = "Zone 1"
    return valve


class TestDpApplyResponseStateBranches:
    """Cover RainPointDpValveEntity._apply_response_state's guard clauses."""

    def test_apply_response_state_none_skips(self):
        """A None response is a no-op, matching the RF parent's shape."""
        valve = _make_dp_valve()
        valve.coordinator.async_set_updated_data = MagicMock()

        valve._apply_response_state(None)

        valve.coordinator.async_set_updated_data.assert_not_called()

    def test_apply_response_state_empty_skips(self):
        """An empty-string response is a no-op."""
        valve = _make_dp_valve()
        valve.coordinator.async_set_updated_data = MagicMock()

        valve._apply_response_state("")

        valve.coordinator.async_set_updated_data.assert_not_called()

    def test_apply_response_state_decoder_rejects_skips(self, monkeypatch):
        """A malformed blob the decoder rejects short-circuits before the merge."""
        from custom_components.rainpoint import valve as valve_mod

        valve = _make_dp_valve()
        valve.coordinator.async_set_updated_data = MagicMock()
        monkeypatch.setattr(valve_mod, "decode_htv210b_dp_state", MagicMock(side_effect=ValueError("bad blob")))

        valve._apply_response_state("garbage")

        valve.coordinator.async_set_updated_data.assert_not_called()

    def test_apply_response_state_key_missing_in_sensors(self):
        """If the sensor_key is not in coordinator.data['sensors'], return without update."""
        valve = _make_dp_valve()
        valve._sensor_key = "not_in_data"
        valve.coordinator.async_set_updated_data = MagicMock()

        valve._apply_response_state("1,D821AF3C000000B7D1230B1A")

        valve.coordinator.async_set_updated_data.assert_not_called()

    def test_apply_response_state_no_sensors_key_at_all_does_not_raise(self):
        """coordinator.data with no "sensors" key must not crash a live response decode."""
        valve = _make_dp_valve()
        valve.coordinator.async_set_updated_data = MagicMock()
        del valve.coordinator.data["sensors"]

        valve._apply_response_state("1,D821AF3C000000B7D1230B1A")  # must not raise

        valve.coordinator.async_set_updated_data.assert_not_called()


class TestDpValveControlArgs:
    """Direct unit coverage of the DP entity's own open/close kwargs.

    Lighter-weight than the real-client tracer above: these check the exact
    identity and param values sent, and that a genuinely missing device_name
    or product_key sends an empty string rather than "XXXX" or None.
    """

    @pytest.mark.asyncio
    async def test_open_sends_the_real_identity_zone_and_encoded_duration(self):
        """Opening the DP valve sends the real mid, addr, device identity and hex-encoded duration."""
        valve = _make_dp_valve()
        valve._get_configured_duration_seconds = MagicMock(return_value=60)
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode_dp = mock_control

        await valve.async_open_valve()

        mock_control.assert_called_once_with(
            mid=200,
            addr=1,
            device_name="dev1",
            product_key="pk1",
            port=1,
            mode=1,
            param="3C000000",
        )

    @pytest.mark.asyncio
    async def test_open_falls_back_to_empty_identity_when_absent(self):
        """A missing device_name or product_key sends an empty string, not a placeholder or None."""
        valve = _make_dp_valve()
        valve._sensor_info = dict(valve._sensor_info)
        del valve._sensor_info["device_name"]
        del valve._sensor_info["product_key"]
        valve._get_configured_duration_seconds = MagicMock(return_value=60)
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode_dp = mock_control

        await valve.async_open_valve()

        assert mock_control.call_args.kwargs["device_name"] == ""
        assert mock_control.call_args.kwargs["product_key"] == ""

    @pytest.mark.asyncio
    async def test_open_applies_the_actual_response_returned_by_the_client(self):
        """The valve applies the exact response string the client returned, not a synthesized one."""
        valve = _make_dp_valve()
        valve._get_configured_duration_seconds = MagicMock(return_value=60)
        valve.coordinator._client.control_work_mode_dp = AsyncMock(return_value="1,D821AF3C000000B7D1230B1A")
        valve._apply_response_state = MagicMock()

        await valve.async_open_valve()

        valve._apply_response_state.assert_called_once_with("1,D821AF3C000000B7D1230B1A")

    @pytest.mark.asyncio
    async def test_close_sends_the_real_identity_and_zeroed_param(self):
        """Closing the DP valve sends the real device identity with a zeroed duration param."""
        valve = _make_dp_valve()
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode_dp = mock_control

        await valve.async_close_valve()

        mock_control.assert_called_once_with(
            mid=200,
            addr=1,
            device_name="dev1",
            product_key="pk1",
            port=1,
            mode=0,
            param="00000000",
        )

    @pytest.mark.asyncio
    async def test_close_falls_back_to_empty_identity_when_absent(self):
        """A missing device_name or product_key sends an empty string, not a placeholder or None."""
        valve = _make_dp_valve()
        valve._sensor_info = dict(valve._sensor_info)
        del valve._sensor_info["device_name"]
        del valve._sensor_info["product_key"]
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode_dp = mock_control

        await valve.async_close_valve()

        assert mock_control.call_args.kwargs["device_name"] == ""
        assert mock_control.call_args.kwargs["product_key"] == ""

    @pytest.mark.asyncio
    async def test_close_applies_the_actual_response_returned_by_the_client(self):
        """The valve applies the exact response string the client returned, not a synthesized one."""
        valve = _make_dp_valve()
        valve.coordinator._client.control_work_mode_dp = AsyncMock(return_value="0,D800AF00000000B700000000")
        valve._apply_response_state = MagicMock()

        await valve.async_close_valve()

        valve._apply_response_state.assert_called_once_with("0,D800AF00000000B700000000")


class TestEncodeDpDurationParam:
    """The pure seconds-to-param hex encoder."""

    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [
            (60, "3C000000"),
            (120, "78000000"),
            (0, "00000000"),
            (600, "58020000"),
            (3600, "100E0000"),
        ],
    )
    def test_known_values(self, seconds, expected):
        """Established encoding checkpoints from the capture."""
        assert encode_dp_duration_param(seconds) == expected

    def test_repeated_calls_return_identical_string(self):
        """The encoder holds no state, so an interleaved call cannot disturb a repeat.

        Both halves assert against the expected literal rather than against
        each other. Comparing one call to another would pass just as happily if
        the encoder returned the same wrong answer twice, and the interleaved
        call is what actually distinguishes a stateless encoder from one whose
        output depends on what it was asked last.
        """
        expected = "58020000"

        assert encode_dp_duration_param(600) == expected
        encode_dp_duration_param(120)
        assert encode_dp_duration_param(600) == expected

    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [
            (-1, "00000000"),
            (-86400, "00000000"),
            (0xFFFFFFFF, "FFFFFFFF"),
            (0x100000000, "FFFFFFFF"),
            (2**40, "FFFFFFFF"),
        ],
    )
    def test_out_of_range_clamps_rather_than_raising(self, seconds, expected):
        """Out-of-range durations clamp to the 4-byte range instead of raising.

        This is the boundary the encoder's own docstring promises, and the
        reason it promises it: ``int.to_bytes`` raises OverflowError outside
        four unsigned bytes, and an exception on this path would reach the user
        as a valve command that failed with no indication that the duration was
        the problem. Clamping keeps the command well formed.
        """
        assert encode_dp_duration_param(seconds) == expected

    def test_every_output_is_eight_hex_characters(self):
        """The wire format is fixed width, so no input may shorten or lengthen it.

        A short string here would silently shift every field the server reads
        after it.
        """
        for seconds in (-1, 0, 1, 59, 60, 3600, 86400, 0xFFFFFFFF, 0x100000000):
            encoded = encode_dp_duration_param(seconds)
            assert len(encoded) == 8
            assert encoded == encoded.upper()
            int(encoded, 16)

    def test_boolean_is_accepted_as_its_integer_value(self):
        """bool is an int subclass, so it encodes rather than raising.

        Pinned because the coercion is silent: this records what the encoder
        does today rather than endorsing a caller that passes one.
        """
        assert encode_dp_duration_param(True) == encode_dp_duration_param(1)


class TestDpClassDispatch:
    """build() picks the class from the model row's control endpoint rather than
    replacing the RF class for every VALVE_MODELS member."""

    @pytest.mark.asyncio
    async def test_non_bluetooth_model_still_builds_rf_entity(self):
        """A VALVE_MODELS member on controlWorkMode (models.HTV245FRF)
        still builds the plain RF entity, not the DP subclass."""
        _coordinator, _client, valve = await _build_valve_availability_timeline()

        assert isinstance(valve, RainPointValveEntity)
        assert not isinstance(valve, RainPointDpValveEntity)


class TestBuildTrustedValveEntities:
    """Direct unit coverage of _build_trusted_valve_entities' own guards."""

    def test_silent_type_produces_nothing(self):
        """A silent entry is never offered a control, even with zones present."""
        coordinator = MagicMock()
        info = {
            "hid": 10,
            "mid": 20,
            "addr": 1,
            "model": models.HTV245FRF,
            "data": {"type": SILENT_DATA_TYPE, "zones": {1: {"open": False}}},
        }
        assert _build_trusted_valve_entities(coordinator, "10_20_1", info) == []

    def test_dp_endpoint_row_builds_the_dp_class(self, monkeypatch):
        """The row's control endpoint picks the class, whatever the catalog says."""
        import dataclasses

        dp_row = dataclasses.replace(models.MODELS[models.HTV245FRF], control_endpoint=models.ControlEndpoint.WORK_MODE_DP)
        monkeypatch.setattr(models, "MODELS", {**models.MODELS, models.HTV245FRF: dp_row})
        coordinator = MagicMock()
        info = {
            "hid": 10,
            "mid": 20,
            "addr": 1,
            "model": models.HTV245FRF,
            "model_code": 41,
            "data": {"zones": {1: {"open": False}}},
        }

        built = _build_trusted_valve_entities(coordinator, "10_20_1", info)

        assert [type(entity) for entity in built] == [RainPointDpValveEntity]

    def test_htv210b_keeps_the_dp_class_when_the_catalog_is_empty(self, monkeypatch):
        """A catalog that failed to load cannot send the HTV210B to controlWorkMode."""
        from aiorainpoint import _product_catalog, has_bluetooth_control_identity

        monkeypatch.setattr(_product_catalog, "_CATALOG", {})
        assert has_bluetooth_control_identity(models.HTV210B, 41) is False
        info = {
            "hid": 10,
            "mid": 20,
            "addr": 1,
            "model": models.HTV210B,
            "model_code": 41,
            "data": {"zones": {1: {"open": False}}},
        }

        built = _build_trusted_valve_entities(MagicMock(), "10_20_1", info)

        assert [type(entity) for entity in built] == [RainPointDpValveEntity]


class TestHicStationValveBuilder:
    """Which sensor keys grow station valves, and how many."""

    @staticmethod
    def _entry(model=models.HIC801W, payload=SAMPLE_HIC801W_IDLE_PAYLOAD, data=_UNSET):
        """Return a coordinator sensor entry for an HIC801W, decoded from `payload`."""
        entry = make_sensor_entry(
            hid=100,
            mid=200,
            addr=3,
            model=model,
            sub_name="Irrigation Controller",
            data=decode_hic801w_as_stored(payload) if data is _UNSET else data,
        )
        entry["device_name"] = "dev1"
        entry["product_key"] = "pk1"
        return entry

    def _build(self, entry):
        """Run the station valve factory against one sensor entry."""
        coordinator = MagicMock()
        coordinator.data = make_coordinator_data(sensors={"100_200_3": entry})
        return _build_hic801w_station_valves(coordinator, "100_200_3", entry)

    def test_eight_valves_with_the_locked_unique_ids_and_names(self):
        """Eight valves, with the unique IDs and names the registry persists."""
        valves = self._build(self._entry())
        assert len(valves) == HIC801W_STATION_COUNT
        assert [v._attr_unique_id for v in valves] == [f"rainpoint_100_200_3_station{n}" for n in range(1, 9)]
        assert [v._attr_name for v in valves] == [f"Station {n}" for n in range(1, 9)]

    def test_each_valve_is_bound_to_the_real_sensor_key(self):
        """Every station valve reads back through the sensor key it was built for, not None."""
        valves = self._build(self._entry())
        assert all(v._sensor_key == "100_200_3" for v in valves)

    def test_all_eight_are_water_valves_that_open_and_close(self):
        """Every station is a water valve that opens and closes."""
        valves = self._build(self._entry())
        assert all(v._attr_device_class is ValveDeviceClass.WATER for v in valves)
        assert all(v._attr_supported_features == (ValveEntityFeature.OPEN | ValveEntityFeature.CLOSE) for v in valves)

    def test_another_model_builds_nothing(self):
        """The builder is dispatched on the model, so a valve hub sharing this
        platform never grows station entities."""
        assert self._build(self._entry(model=models.HTV245FRF)) == []

    def test_a_silent_controller_builds_nothing(self):
        """A controller the integration cannot currently reach is never offered
        a control, matching the zone-shaped path's own silent guard."""
        entry = self._entry(data={"type": SILENT_DATA_TYPE, "silent_state": "stopped_reporting"})
        assert self._build(entry) == []

    def test_a_controller_with_an_empty_decode_still_builds(self):
        """An empty decode is not the silent type. Creation is one-shot, so the
        valves are built and report unavailable until a frame arrives, rather
        than being withheld and never offered again."""
        built = self._build(self._entry(data={}))
        assert len(built) == HIC801W_STATION_COUNT
        assert all(v.available is False for v in built)


def _make_station_valve(payload=SAMPLE_HIC801W_IDLE_PAYLOAD, data=_UNSET, station_num=1):
    """Build one station valve over a decoded frame, with a mock coordinator."""
    sensor_key = "100_200_3"
    sensor_info = make_sensor_entry(
        hid=100,
        mid=200,
        addr=3,
        model=models.HIC801W,
        sub_name="Irrigation Controller",
        data=decode_hic801w_as_stored(payload) if data is _UNSET else data,
    )
    sensor_info["device_name"] = "dev1"
    sensor_info["product_key"] = "pk1"
    coordinator = MagicMock()
    coordinator.data = make_coordinator_data(sensors={sensor_key: sensor_info})
    valve = RainPointHicStationValveEntity(coordinator, sensor_key, sensor_info, station_num)
    valve.hass = MagicMock()
    return valve


class TestHicStationValveState:
    """What each of the eight reports, from the real committed frames."""

    def test_the_running_station_reads_open_and_the_rest_read_closed(self):
        """The reporter's station-3 capture: exactly one valve is open."""
        valves = [_make_station_valve(SAMPLE_HIC801W_STATION3_PAYLOAD, station_num=n) for n in range(1, 9)]
        assert [v.is_closed for v in valves] == [True, True, False, True, True, True, True, True]

    def test_an_idle_frame_reads_closed_on_all_eight(self):
        """An idle frame reads closed on all eight."""
        valves = [_make_station_valve(SAMPLE_HIC801W_IDLE_PAYLOAD, station_num=n) for n in range(1, 9)]
        assert all(v.is_closed is True for v in valves)

    def test_a_rejected_frame_reads_no_state_but_stays_available(self):
        """A b3-mutated frame is stored as the decode-error marker. Every station
        reads unknown rather than a confident closed, and availability stays
        True because the controller is reachable and it is the payload that
        did not parse."""
        mutated = SAMPLE_HIC801W_STATION3_PAYLOAD.replace("F703FF0300F9", "F703FF0301F9")
        assert mutated != SAMPLE_HIC801W_STATION3_PAYLOAD
        valve = _make_station_valve(mutated)
        assert valve.is_closed is None
        assert valve.available is True

    def test_a_missing_reading_reads_no_state(self):
        """No reading at all reads unknown rather than closed."""
        valve = _make_station_valve(data=None)
        assert valve.is_closed is None

    def test_a_key_that_has_left_the_poll_reads_no_state(self):
        """A key that has left the poll reads unknown."""
        valve = _make_station_valve()
        valve.coordinator.data["sensors"] = {}
        assert valve.is_closed is None

    def test_no_coordinator_data_at_all_reads_no_state(self):
        """DataUpdateCoordinator.data is None before the first update."""
        valve = _make_station_valve()
        valve.coordinator.data = None
        assert valve.is_closed is None

    def test_a_station_number_outside_the_declared_range_reads_no_state(self):
        """The decoder's shape check rejects only on a non-zero b3, so an
        out-of-range running station reaches the entity inside an otherwise
        valid envelope. Reporting closed there would be an invented state."""
        decoded = decode_hic801w(SAMPLE_HIC801W_STATION3_PAYLOAD)
        decoded["current_station"] = 9
        valve = _make_station_valve(data=decoded)
        assert valve.is_closed is None

    def test_a_non_integer_station_reads_no_state(self):
        """A non-integer running station reads unknown."""
        decoded = decode_hic801w(SAMPLE_HIC801W_STATION3_PAYLOAD)
        decoded["current_station"] = "3"
        valve = _make_station_valve(data=decoded)
        assert valve.is_closed is None


class TestHicStationValveAvailability:
    """Availability is the cloud's verdict on the hub, and nothing else."""

    def test_available_with_no_hub_connectivity_record_at_all(self):
        """Unknown connectivity must leave availability alone: only an explicit
        disconnected takes a control away."""
        valve = _make_station_valve()
        assert "hub_connectivity" not in valve.coordinator.data
        assert valve.available is True

    def test_available_when_the_cloud_reports_the_hub_connected(self):
        """A hub the cloud reports as connected leaves the valve available."""
        valve = _make_station_valve()
        valve.coordinator.data["hub_connectivity"] = {200: {"state": "connected"}}
        assert valve.available is True

    def test_unavailable_when_the_cloud_reports_the_hub_disconnected(self):
        """A hub the cloud reports as disconnected takes the valve away."""
        valve = _make_station_valve()
        valve.coordinator.data["hub_connectivity"] = {200: {"state": "disconnected"}}
        assert valve.available is False

    def test_available_when_the_cloud_connectivity_is_unknown(self):
        """Unknown cloud connectivity leaves availability alone."""
        valve = _make_station_valve()
        valve.coordinator.data["hub_connectivity"] = {200: {"state": "unknown"}}
        assert valve.available is True

    def test_unavailable_when_the_key_has_left_the_poll(self):
        """A key that has left the poll is unavailable."""
        valve = _make_station_valve()
        valve.coordinator.data["sensors"] = {}
        assert valve.available is False

    def test_unavailable_when_the_entry_carries_no_reading(self):
        """An entry carrying no reading is unavailable."""
        valve = _make_station_valve(data=None)
        assert valve.available is False

    def test_unavailable_once_the_controller_goes_silent(self):
        """A controller that has gone silent is unavailable."""
        valve = _make_station_valve(data={"type": SILENT_DATA_TYPE, "silent_state": "stopped_reporting"})
        assert valve.available is False

    async def test_device_info_parents_the_valve_under_its_hub(self, hass):
        """The valve sits on its sub-device page under the hub."""
        valve = _make_station_valve()
        valve.platform, hub_id = platform_with_hub(hass)
        info = valve.device_info
        assert any(value.endswith("_200_3") for _, value in info["identifiers"])
        assert "serial_number" not in info
        assert registered_parent_id(valve.platform, info) == hub_id


class TestHicStationValveAttributes:
    """The controller reports one run, so only the running station carries it."""

    def test_the_running_station_carries_the_run_numbers(self):
        """The running station carries the run's duration and end time."""
        valve = _make_station_valve(SAMPLE_HIC801W_COMMAND_RESPONSE_START_STATION1, station_num=1)
        attrs = valve.extra_state_attributes
        assert attrs["duration_seconds"] == 120
        assert attrs["run_ends_at"] == "2026-08-19T13:20:50"

    def test_the_other_stations_carry_none_of_them(self):
        """Seven stations are not having the run the eighth is having."""
        valve = _make_station_valve(SAMPLE_HIC801W_COMMAND_RESPONSE_START_STATION1, station_num=2)
        attrs = valve.extra_state_attributes
        assert "duration_seconds" not in attrs
        assert "run_ends_at" not in attrs

    def test_an_idle_controller_carries_no_run_numbers(self):
        """An idle controller carries no run numbers."""
        valve = _make_station_valve(SAMPLE_HIC801W_IDLE_PAYLOAD, station_num=1)
        assert "duration_seconds" not in valve.extra_state_attributes

    def test_a_missing_end_time_omits_its_key_rather_than_rendering_null(self):
        """A missing reading omits its key rather than rendering a null."""
        decoded = decode_hic801w(SAMPLE_HIC801W_COMMAND_RESPONSE_START_STATION1)
        decoded["run_ends_at"] = None
        decoded["run_duration_seconds"] = None
        valve = _make_station_valve(data=decoded, station_num=1)
        attrs = valve.extra_state_attributes
        assert "run_ends_at" not in attrs
        assert "duration_seconds" not in attrs

    def test_the_sub_device_attributes_are_layered_on_top(self):
        """The shared sub-device keys ride on this entity the same way they
        ride on every other control in the integration."""
        valve = _make_station_valve(SAMPLE_HIC801W_IDLE_PAYLOAD)
        assert valve.extra_state_attributes["firmware_version"] == "1.0.0"


def _bind_entity_registry(monkeypatch, entity_id):
    """Point the duration lookup's deferred entity-registry import at a mock.

    The same sys.modules rebinding the zone-shaped duration tests above use,
    and for the same reason: valve.py imports entity_registry inside the
    lookup, and the parent stub may already have cached an auto-MagicMock
    attribute for it, so the parent attribute has to be rebound too.
    """
    import sys

    registry = MagicMock()
    registry.async_get_entity_id.return_value = entity_id
    module = MagicMock()
    module.async_get.return_value = registry
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.entity_registry", module)
    monkeypatch.setattr(sys.modules["homeassistant.helpers"], "entity_registry", module, raising=False)
    return registry


class TestHicStationValveDuration:
    """Resolving how long a start should run for."""

    def test_the_companion_setpoint_reaches_the_wire_unscaled(self, monkeypatch):
        """The number entity is in minutes and so is the command field, so this
        is the one family where no conversion happens."""
        valve = _make_station_valve()
        _bind_entity_registry(monkeypatch, "number.station_1_duration")
        valve.hass.states.get.return_value = MagicMock(state="7")
        assert valve._get_configured_duration_minutes() == 7

    def test_the_setpoint_is_resolved_by_the_valve_s_own_unique_id(self, monkeypatch):
        """The lookup asks for this station's own companion, not another's."""
        valve = _make_station_valve(station_num=4)
        registry = _bind_entity_registry(monkeypatch, "number.station_4_duration")
        valve.hass.states.get.return_value = MagicMock(state="3")

        valve._get_configured_duration_minutes()

        registry.async_get_entity_id.assert_called_once_with("number", "rainpoint", "rainpoint_100_200_3_station4_duration")

    def test_no_companion_entity_falls_back_to_the_default(self, monkeypatch):
        """No companion entity yet falls back to the default."""
        valve = _make_station_valve()
        _bind_entity_registry(monkeypatch, None)
        assert valve._get_configured_duration_minutes() == DEFAULT_HIC_DURATION_MINUTES

    def test_a_companion_with_no_state_falls_back_to_the_default(self, monkeypatch):
        """A companion with no state falls back to the default."""
        valve = _make_station_valve()
        _bind_entity_registry(monkeypatch, "number.station_1_duration")
        valve.hass.states.get.return_value = None
        assert valve._get_configured_duration_minutes() == DEFAULT_HIC_DURATION_MINUTES

    def test_an_unparsable_state_falls_back_to_the_default(self, monkeypatch):
        """A state that will not parse falls back to the default."""
        valve = _make_station_valve()
        _bind_entity_registry(monkeypatch, "number.station_1_duration")
        valve.hass.states.get.return_value = MagicMock(state="unknown")
        assert valve._get_configured_duration_minutes() == DEFAULT_HIC_DURATION_MINUTES

    def test_a_setpoint_below_one_minute_is_floored_at_one(self, monkeypatch):
        """The controller cannot express a shorter run, and a request must not
        silently become a request for none."""
        valve = _make_station_valve()
        _bind_entity_registry(monkeypatch, "number.station_1_duration")
        valve.hass.states.get.return_value = MagicMock(state="0")
        assert valve._get_configured_duration_minutes() == 1

    def test_a_service_call_duration_stays_in_seconds_and_converts_here(self):
        """`duration` means seconds on every valve this integration exposes, so
        one service does not change units with the model behind it."""
        valve = _make_station_valve()
        assert valve._wire_duration_minutes({"duration": 600}) == 10

    def test_a_service_call_duration_rounds_to_the_nearest_minute(self):
        """A duration that is not a whole number of minutes rounds to the nearest."""
        valve = _make_station_valve()
        assert valve._wire_duration_minutes({"duration": 90}) == 2

    def test_a_service_call_duration_shorter_than_a_minute_is_floored_at_one(self):
        """A duration under a minute is floored at one rather than becoming none."""
        valve = _make_station_valve()
        assert valve._wire_duration_minutes({"duration": 20}) == 1

    def test_no_service_call_duration_reads_the_companion_setpoint(self):
        """With no duration in the call, the companion setpoint decides."""
        valve = _make_station_valve()
        valve._get_configured_duration_minutes = MagicMock(return_value=5)
        assert valve._wire_duration_minutes({}) == 5


class TestHicStationValveControl:
    """The commands the settled encoding sends."""

    @pytest.mark.asyncio
    async def test_open_falls_back_to_empty_identity_when_absent(self):
        """A controller entry with no device_name/product_key sends empty strings, not "XXXX"."""
        valve = _make_station_valve()
        del valve._sensor_info["device_name"]
        del valve._sensor_info["product_key"]
        valve._get_configured_duration_minutes = MagicMock(return_value=2)
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode = mock_control

        await valve.async_open_valve()

        assert mock_control.call_args.kwargs["device_name"] == ""
        assert mock_control.call_args.kwargs["product_key"] == ""

    @pytest.mark.asyncio
    async def test_close_falls_back_to_empty_identity_when_absent(self):
        """A controller entry with no device_name/product_key sends empty strings, not "XXXX"."""
        valve = _make_station_valve()
        del valve._sensor_info["device_name"]
        del valve._sensor_info["product_key"]
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode = mock_control

        await valve.async_close_valve()

        assert mock_control.call_args.kwargs["device_name"] == ""
        assert mock_control.call_args.kwargs["product_key"] == ""

    @pytest.mark.asyncio
    async def test_open_starts_the_station_with_the_duration_in_minutes(self):
        """A start sends mode 1 with the run length in minutes."""
        valve = _make_station_valve()
        valve._get_configured_duration_minutes = MagicMock(return_value=2)
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode = mock_control

        await valve.async_open_valve()

        mock_control.assert_called_once_with(
            mid=200,
            addr=3,
            device_name="dev1",
            product_key="pk1",
            port=1,
            mode=1,
            duration=2,
        )

    @pytest.mark.asyncio
    async def test_open_addresses_the_station_in_port(self):
        """The station number rides in `port`, which is what the encoding run
        confirmed against a real controller."""
        valve = _make_station_valve(station_num=6)
        valve._get_configured_duration_minutes = MagicMock(return_value=2)
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode = mock_control

        await valve.async_open_valve()

        assert mock_control.call_args.kwargs["port"] == 6

    @pytest.mark.asyncio
    async def test_close_stops_the_station(self):
        """A stop sends mode 0 with a zero duration."""
        valve = _make_station_valve()
        mock_control = AsyncMock(return_value=None)
        valve.coordinator._client.control_work_mode = mock_control

        await valve.async_close_valve()

        mock_control.assert_called_once_with(
            mid=200,
            addr=3,
            device_name="dev1",
            product_key="pk1",
            port=1,
            mode=0,
            duration=0,
        )

    @pytest.mark.asyncio
    async def test_a_start_records_the_command_against_its_own_station(self):
        """The command is recorded against the station that caused it."""
        valve = _make_station_valve(station_num=4)
        valve.coordinator._client.control_work_mode = AsyncMock(return_value=SAMPLE_HIC801W_COMMAND_RESPONSE_START_STATION1)
        valve._get_configured_duration_minutes = MagicMock(return_value=2)

        await valve.async_open_valve()

        valve.coordinator.record_valve_command.assert_called_once_with("100_200_3", 4)
        valve.coordinator.forget_valve_commands.assert_not_called()

    @pytest.mark.asyncio
    async def test_an_unapplied_response_drops_protection_instead(self):
        """A command whose response was not applied records nothing and forgets earlier commands."""
        valve = _make_station_valve(station_num=4)
        valve.coordinator._client.control_work_mode = AsyncMock(return_value=None)
        valve._get_configured_duration_minutes = MagicMock(return_value=2)

        await valve.async_open_valve()

        valve.coordinator.record_valve_command.assert_not_called()
        valve.coordinator.forget_valve_commands.assert_called_once_with("100_200_3")

    @pytest.mark.asyncio
    async def test_a_start_applies_the_response_frame_without_waiting_for_a_poll(self):
        """The real start capture, end to end: the command's own response frame
        is decoded straight into coordinator data."""
        valve = _make_station_valve(station_num=1)
        valve.coordinator.async_set_updated_data = MagicMock()
        valve._get_configured_duration_minutes = MagicMock(return_value=2)
        valve.coordinator._client.control_work_mode = AsyncMock(return_value=SAMPLE_HIC801W_COMMAND_RESPONSE_START_STATION1)

        await valve.async_open_valve()

        updated = valve.coordinator.async_set_updated_data.call_args.args[0]
        assert updated["sensors"]["100_200_3"]["data"]["current_station"] == 1
        assert updated["sensors"]["100_200_3"]["data"]["run_duration_seconds"] == 120

    @pytest.mark.asyncio
    async def test_a_stop_applies_the_response_frame_too(self):
        """The stop capture taken thirteen seconds after the start above."""
        valve = _make_station_valve(SAMPLE_HIC801W_COMMAND_RESPONSE_START_STATION1, station_num=1)
        valve.coordinator.async_set_updated_data = MagicMock()
        valve.coordinator._client.control_work_mode = AsyncMock(return_value=SAMPLE_HIC801W_COMMAND_RESPONSE_STOP)

        await valve.async_close_valve()

        updated = valve.coordinator.async_set_updated_data.call_args.args[0]
        assert updated["sensors"]["100_200_3"]["data"]["current_station"] == 0
        assert updated["sensors"]["100_200_3"]["data"]["run_duration_seconds"] == 0


class TestHicStationValveResponseHandling:
    """What a command response has to be before it is written to state."""

    def test_no_response_writes_nothing(self):
        """No response leaves coordinator data untouched."""
        valve = _make_station_valve()
        valve.coordinator.async_set_updated_data = MagicMock()
        valve._apply_response_state(None)
        valve.coordinator.async_set_updated_data.assert_not_called()

    def test_a_frame_that_did_not_parse_writes_nothing(self):
        """A response the decoder rejects is dropped, since writing it would
        blank all eight stations on a command that may well have worked."""
        valve = _make_station_valve()
        valve.coordinator.async_set_updated_data = MagicMock()
        valve._apply_response_state("11#not-an-hic-frame")
        valve.coordinator.async_set_updated_data.assert_not_called()

    def test_a_key_that_has_left_the_poll_writes_nothing(self):
        """A key that has left the poll is never written back to."""
        valve = _make_station_valve()
        valve.coordinator.async_set_updated_data = MagicMock()
        valve.coordinator.data["sensors"] = {}
        valve._apply_response_state(SAMPLE_HIC801W_COMMAND_RESPONSE_START_STATION1)
        valve.coordinator.async_set_updated_data.assert_not_called()

    def test_no_sensors_key_at_all_does_not_raise(self):
        """coordinator.data with no "sensors" key must not crash a live response decode."""
        valve = _make_station_valve()
        valve.coordinator.async_set_updated_data = MagicMock()
        del valve.coordinator.data["sensors"]
        valve._apply_response_state(SAMPLE_HIC801W_COMMAND_RESPONSE_START_STATION1)  # must not raise
        valve.coordinator.async_set_updated_data.assert_not_called()

    def test_the_write_is_copy_on_write(self):
        """The record handed to the coordinator is a new mapping, never the one
        the entity was reading."""
        valve = _make_station_valve()
        original_sensors = valve.coordinator.data["sensors"]
        valve.coordinator.async_set_updated_data = MagicMock()
        valve._apply_response_state(SAMPLE_HIC801W_COMMAND_RESPONSE_START_STATION1)
        updated = valve.coordinator.async_set_updated_data.call_args.args[0]
        assert updated["sensors"] is not original_sensors


class TestHic1208wStationControlTimeline:
    """The HIC1208W gets the HIC801W's station valves, driven through the real setup sequence."""

    @pytest.mark.asyncio
    async def test_open_and_close_a_station(self):
        from custom_components.rainpoint.const import CONF_HIDS, DOMAIN
        from custom_components.rainpoint.coordinator import RainPointCoordinator
        from custom_components.rainpoint.valve import async_setup_entry

        client = AsyncMock()
        hub = hic_hub_devices()
        hub[0]["subDevices"][0].update(model=models.HIC1208W, modelCode=356)
        client.get_devices_by_hid.return_value = hub
        client.get_multiple_device_status.return_value = hic_status(payload=SAMPLE_HIC1208W_ZONE5_PAYLOAD)

        entry = MagicMock()
        entry.entry_id = "e1"
        entry.data = {CONF_HIDS: [100]}
        entry.options = {}
        hass = MagicMock()
        hass.data = {DOMAIN: {"e1": {}}}
        coordinator = RainPointCoordinator(hass, client, entry)
        hass.data[DOMAIN]["e1"]["coordinator"] = coordinator
        await coordinator.async_config_entry_first_refresh()

        captured = []
        await async_setup_entry(hass, entry, MagicMock(side_effect=lambda ents, **kw: captured.extend(ents)))
        stations = [e for e in captured if isinstance(e, RainPointHicStationValveEntity)]
        assert len(stations) == 8
        assert [e._station_num for e in stations if e.is_closed is False] == [5]

        from custom_components.rainpoint.number import RainPointHicStationDurationNumber, async_setup_entry as number_setup_entry

        numbers = []
        await number_setup_entry(hass, entry, MagicMock(side_effect=lambda ents, **kw: numbers.extend(ents)))
        durations = [n for n in numbers if isinstance(n, RainPointHicStationDurationNumber)]
        assert [n._attr_unique_id for n in durations] == [f"{v._attr_unique_id}_duration" for v in stations]

        station1 = stations[0]
        station1.hass = hass
        client.control_work_mode.return_value = SAMPLE_HIC1208W_ZONE1_PAYLOAD
        with patch("custom_components.rainpoint.valve._duration_number_value", return_value=10.0) as lookup:
            await station1.async_open_valve()
        assert lookup.call_args.args[1] == f"{station1._attr_unique_id}_duration"
        assert client.control_work_mode.call_args.kwargs == {
            "mid": 200,
            "addr": 1,
            "device_name": "d",
            "product_key": "pk",
            "port": 1,
            "mode": 1,
            "duration": 10,
        }
        assert [e._station_num for e in stations if e.is_closed is False] == [1]

        # The next poll still carries the pre-command frame; the command's state must survive it.
        await coordinator.async_refresh()
        assert [e._station_num for e in stations if e.is_closed is False] == [1]

        client.control_work_mode.return_value = SAMPLE_HIC1208W_IDLE_PAYLOAD
        await station1.async_close_valve()
        assert client.control_work_mode.call_args.kwargs == {
            "mid": 200,
            "addr": 1,
            "device_name": "d",
            "product_key": "pk",
            "port": 1,
            "mode": 0,
            "duration": 0,
        }
        assert all(e.is_closed is True for e in stations)

        # A later command whose response is not applied must not leave the
        # earlier command's record protected against the next poll.
        client.control_work_mode.return_value = None
        await stations[1].async_open_valve(duration=600)
        await coordinator.async_refresh()
        assert [e._station_num for e in stations if e.is_closed is False] == [5]
