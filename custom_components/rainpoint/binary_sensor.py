"""Binary sensor entities for RainPoint integration."""

import logging

from aiorainpoint import battery_flag_is_low, models
from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, HIC801W_STATION_COUNT
from .coordinator import SILENT_DATA_TYPE, RainPointCoordinator
from .entity import LateEntityAdder, RainPointSubDeviceEntity, hic801w_station_is_running, register_late_adder
from .hub_entities import (
    RainPointHubConnectivityBinarySensor,
    RainPointPushConnectedBinarySensor,
    resolve_connectivity_hubs,
    resolve_push_diagnostic_hubs,
)

_LOGGER = logging.getLogger(__name__)


class RainPointHicStationWateringBinarySensor(RainPointSubDeviceEntity, BinarySensorEntity):
    """One HIC801W station's watering state, as a boolean per station.

    A plain ``binary_sensor`` with ``device_class`` RUNNING, not an ENUM
    open/closed sensor mirroring ``RainPointZoneStateSensor``: that precedent
    exists to hold valve vocabulary in reserve for a model whose control half
    was unproven, and it models an irrigation station as a valve it is not.
    Whether a station is watering is literally a boolean. Station control has
    since shipped, and its valve entities were added alongside these rather
    than replacing them, the same way the HTV210B keeps its read-only per-zone
    state sensor even after gaining a valve entity: deleting these would
    strand persisted registry rows rather than remove them.

    The eight entities are a fan-out this integration invents, not one the
    wire hands it: the 279 accessory sends one aggregate record carrying a
    single running-station number, even though its portNumber is 8, and the
    eight entities are that one number projected per station.
    """

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
        station_num: int,
    ) -> None:
        """Bind to one station number on an HIC801W sensor key."""
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._station_num = station_num
        self._attr_unique_id = f"rainpoint_{base_slug}_station{station_num}_watering"
        # The name is the bare label, never prefixed with a device name:
        # Home Assistant's device page strips an exact device-name prefix,
        # and a device rename breaks that match. The only value interpolated
        # is the integer station number.
        self._attr_name = f"Station {station_num} Watering"

    @property
    def is_on(self) -> bool | None:
        """Return whether this station is the one currently running.

        The shared reading, so this sensor and the station valve beside it can
        never disagree about whether a station is watering. Its three-way
        answer and the reasoning behind it live on the helper.

        `available` deliberately stays True when that answer is None because a
        frame failed its shape check: the device is reachable and still
        polling and it is the payload that did not parse, so `unavailable`
        would misreport the cause.
        """
        return hic801w_station_is_running(self._sensor_data, self._station_num)


class RainPointRainDetectedBinarySensor(RainPointSubDeviceEntity, BinarySensorEntity):
    """The HCS044FRF's wet/dry state.

    None whenever the frame's STA_RAIN byte is not one of the two proven
    values, so an unrecognised reading shows as unknown rather than as dry.
    """

    _attr_device_class = BinarySensorDeviceClass.MOISTURE

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
    ) -> None:
        """Bind to one HCS044FRF sensor key."""
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_rain_detected"
        self._attr_name = "Rain Detected"

    @property
    def is_on(self) -> bool | None:
        """Return whether the detector is currently wet."""
        data = self._sensor_data
        return data.get("rain_detected") if data else None


class RainPointBatteryLowBinarySensor(RainPointSubDeviceEntity, BinarySensorEntity):
    """Whether a sub-device is reporting a low battery.

    Reads STA_BAT, the only battery signal the cloud sends, and treats it as a
    condition rather than a level: across every capture this repo holds, from
    roughly fourteen models, the byte reads 1, once 2 and once 3, and never a
    value in between. So this answers low or not rather than how much is left,
    and it is unknown on any value that has never been paired with a known
    battery state. Note what that leaves open. Fifty-nine catalog models
    declare STA_BAT as a one-byte U8, which fits a percentage as readily as a
    flag, and most of them have never been captured. A model whose byte really
    is a level would have 1 read here as not-low, which is a confident wrong
    answer on an entity people build alerts against; the shape of a capture
    from an uncaptured model is the thing to check before trusting this on
    one. The battery percentage entities
    that used to sit beside this one reported that flag as 100 or nothing, and
    were removed for saying more than the wire does.
    """

    _attr_device_class = BinarySensorDeviceClass.BATTERY
    # Diagnostic: it reports on the hardware rather than on the garden, and it
    # is now the only battery signal on a hand-written model.
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
    ) -> None:
        """Bind to one sub-device key."""
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_battery_low"
        self._attr_name = "Battery Low"

    @property
    def is_on(self) -> bool | None:
        """Return True when the flag reads low, None when it is unmapped."""
        data = self._sensor_data
        return battery_flag_is_low(data.get("battery_flag")) if data else None


def _build_battery_low_entities(coordinator: RainPointCoordinator, key: str, info: dict) -> list:
    """Return the low-battery sensor for any key whose frame carries STA_BAT.

    Keyed on the decoded flag rather than a model list, because STA_BAT is a
    catalog-level datapoint that ten decoders already read the same way. A
    mains-powered device omits the field and gets no entity.
    """
    data = info.get("data") or {}
    if data.get("type") == SILENT_DATA_TYPE:
        return []
    if data.get("battery_flag") is None:
        return []

    base_slug = f"{info.get('hid', '')}_{info.get('mid', '')}_{info.get('addr', '')}"
    return [RainPointBatteryLowBinarySensor(coordinator, key, info, base_slug)]


def _build_rain_detector_entities(coordinator: RainPointCoordinator, key: str, info: dict) -> list:
    """Return the wet/dry sensor for one HCS044FRF key.

    Returns [] for any other model, and [] for a silent entry, for the same
    reason the HIC801W factory below does.
    """
    if info.get("model") != models.HCS044FRF:
        return []
    if (info.get("data") or {}).get("type") == SILENT_DATA_TYPE:
        return []

    base_slug = f"{info.get('hid', '')}_{info.get('mid', '')}_{info.get('addr', '')}"
    return [RainPointRainDetectedBinarySensor(coordinator, key, info, base_slug)]


# Listed by model, not family: the station count below is fixed at eight.
_EIGHT_STATION_CONTROLLERS = frozenset({models.HIC801W, models.HIC1208W})


def _build_hic801w_station_entities(coordinator: RainPointCoordinator, key: str, info: dict) -> list:
    """Return the eight station-watering entities for one station-controller sensor key.

    Covers the eight-station controllers (HIC801W, HIC1208W). Returns [] for
    any other model, and [] for a silent entry. The silent
    guard is not decorative: eight entities on a device that has never
    reported would read available-shaped with no state, the "looks wired up
    while reading nothing" outcome the sensor platform's own guard
    (sensor.py's silent-entry check in `_create_sensor_entities`) exists to
    prevent. Returning [] here is also what makes the late-add path do the
    right thing, since the adder records nothing for a poll that built
    nothing and offers all eight on the poll the device starts reporting.

    The count is fixed at eight from the model rather than derived from the
    payload, unlike the HTV valve factories which derive zones from the
    decoded frame: this frame carries one aggregate record and no
    per-station enumeration to derive from, and variant 279 declares
    portNumber 8.
    """
    if info.get("model") not in _EIGHT_STATION_CONTROLLERS:
        return []
    if (info.get("data") or {}).get("type") == SILENT_DATA_TYPE:
        return []

    base_slug = f"{info.get('hid', '')}_{info.get('mid', '')}_{info.get('addr', '')}"
    return [
        RainPointHicStationWateringBinarySensor(coordinator, key, info, base_slug, station_num)
        for station_num in range(1, HIC801W_STATION_COUNT + 1)
    ]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up RainPoint binary sensor entities.

    The cloud-connectivity entity is built for every real hub unconditionally:
    a hub that has fallen off the cloud is worth surfacing whether or not the
    user opted into push. The push connection-state entity is still gated on
    push being enabled, so it is only added when mqtt_client is present in
    the entry's object graph.

    Three further populations, the HIC801W's eight per-station watering
    sensors, the HCS044FRF's wet/dry sensor and a low-battery sensor for every
    sub-device whose frame carries STA_BAT, are added through a LateEntityAdder the
    same way valve.py and number.py already do. Entity creation is otherwise one-shot from the single
    post-first-refresh snapshot, so a controller that is silent at setup
    would be unreachable rather than delayed without the adder also armed as
    a coordinator listener.
    """
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator: RainPointCoordinator = data["coordinator"]
    mqtt_client = data.get("mqtt_client")

    entities: list[BinarySensorEntity] = [
        RainPointHubConnectivityBinarySensor(coordinator, hub_info) for hub_info in resolve_connectivity_hubs(coordinator)
    ]
    if mqtt_client is not None:
        entities.extend(
            RainPointPushConnectedBinarySensor(mqtt_client, hub_info) for hub_info in resolve_push_diagnostic_hubs(coordinator)
        )

    def build(key: str, info: dict) -> list:
        return [
            *_build_hic801w_station_entities(coordinator, key, info),
            *_build_rain_detector_entities(coordinator, key, info),
            *_build_battery_low_entities(coordinator, key, info),
        ]

    # The literal the PLATFORMS list and every entity_id prefix already use,
    # and what the removal sweep matches on alongside the unique ID, since
    # registry uniqueness is per domain.
    adder = LateEntityAdder(coordinator, async_add_entities, build, "binary_sensor")
    # Published before anything is emitted, so the removal sweep can ask this
    # adder what it created for a key that later vanishes.
    register_late_adder(data, adder)

    # Skip any record that is not a dict, matching the defensive filter
    # valve.py and sensor.py already apply at setup.
    for key, info in coordinator.data.get("sensors", {}).items():
        if not isinstance(info, dict):
            continue
        entities.extend(adder.collect(key, info))

    _LOGGER.debug("Added %d binary sensor entities", len(entities))
    if entities:
        async_add_entities(entities)

    # Registered unconditionally. An HIC801W that is silent at setup produces
    # nothing here, and that is exactly the install this path exists for:
    # its entities appear when it starts reporting, with no reload.
    entry.async_on_unload(coordinator.async_add_listener(adder.async_on_coordinator_update))
