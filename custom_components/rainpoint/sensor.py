from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, cast

from aiorainpoint import (
    BATTERY_FLAG_STATES,
    SINGLE_OUTLET_GALLONS_PER_COUNT,
    USAGE_GALLONS_PER_COUNT,
    battery_flag_state,
    get_catalog_entry,
    get_catalog_variant_codes,
    is_ascii_payload,
    models,
    parse_entries,
    split_prefix,
)
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EntityCategory,
    UnitOfTime,
    UnitOfVolume,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import (
    CONF_GENERIC_ENTITIES_ENABLED,
    DOMAIN,
)
from .coordinator import (
    NO_STATUS_PAYLOAD_MARKER,
    SILENT_DATA_TYPE,
    RainPointCoordinator,
    _build_new_device_issue_url,
    is_hub_record,
)
from .diagnostic_sensors import (
    RainPointFirmwareVersionSensor,
    RainPointLastUpdatedSensor,
    RainPointRSSISensor,
)
from .entity import (
    EmittedEntityLedger,
    LateEntityAdder,
    RainPointSubDeviceEntity,
    register_late_adder,
    sub_device_attributes,
)
from .hub_entities import (
    RainPointHubDeviceIDSensor,
    RainPointHubFirmwareSensor,
    RainPointHubMACSensor,
    RainPointHubRSSISensor,
    RainPointPushLastMessageSensor,
    resolve_push_diagnostic_hubs,
)

_LOGGER = logging.getLogger(__name__)

# Icons shared by more than one entity class. Named here so a water reading and
# a run-length reading keep the same glyph wherever they appear, rather than
# drifting apart one literal at a time.
_ICON_WATER = "mdi:water"
_ICON_DURATION = "mdi:timer-outline"


def _slugify(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text)
    return text.strip("_")


def _make_display_hub_entities(coordinator, key, info, base_slug):
    """One sensor per key in the display hub's decoded readings, so the set follows the payload."""
    data = info.get("data", {})
    readings = data.get("readings", {}) if data else {}
    return [DisplayHubReadingSensor(coordinator, key, info, base_slug, reading_key) for reading_key in readings]


def _make_diagnostic_entities(coordinator, key, info, base_slug):
    """Generic RSSI / firmware / last-updated diagnostic set."""
    return [
        RainPointRSSISensor(coordinator, key, info, base_slug),
        RainPointFirmwareVersionSensor(coordinator, key, info, base_slug),
        RainPointLastUpdatedSensor(coordinator, key, info, base_slug),
    ]


def _make_moisture_simple_entities(coordinator, key, info, base_slug):
    """Moisture plus the generic diagnostic set."""
    return [
        RainPointMoisturePercentSensor(coordinator, key, info, base_slug, simple=True),
        *_make_diagnostic_entities(coordinator, key, info, base_slug),
    ]


def _make_moisture_full_entities(coordinator, key, info, base_slug):
    """Moisture, temperature and illuminance plus the generic diagnostic set."""
    return [
        RainPointMoisturePercentSensor(coordinator, key, info, base_slug, simple=False),
        RainPointTemperatureSensor(coordinator, key, info, base_slug),
        RainPointIlluminanceSensor(coordinator, key, info, base_slug),
        *_make_diagnostic_entities(coordinator, key, info, base_slug),
    ]


def _make_rain_entities(coordinator, key, info, base_slug):
    """The four rainfall windows, without the generic diagnostic set."""
    rain_specs = (
        ("rain_last_hour_mm", "rain last hour"),
        ("rain_last_24h_mm", "rain last 24h"),
        ("rain_last_7d_mm", "rain last 7d"),
        ("rain_total_mm", "rain total"),
    )
    return [RainPointRainSensor(coordinator, key, info, base_slug, data_key, label) for data_key, label in rain_specs]


def _make_temphum_entities(coordinator, key, info, base_slug):
    """Temperature and humidity, each current, high and low, without the generic diagnostic set."""
    return [
        RainPointTempHumCurrentSensor(coordinator, key, info, base_slug),
        RainPointTempHumHighSensor(coordinator, key, info, base_slug),
        RainPointTempHumLowSensor(coordinator, key, info, base_slug),
        RainPointTempHumHumidityCurrentSensor(coordinator, key, info, base_slug),
        RainPointTempHumHumidityHighSensor(coordinator, key, info, base_slug),
        RainPointTempHumHumidityLowSensor(coordinator, key, info, base_slug),
    ]


def _make_flowmeter_entities(coordinator, key, info, base_slug):
    """Flow rate, run and lifetime volumes, and diagnostics for the HCS008FRF meter.

    The seven Flow entities kept their shipped unique IDs through the move off
    the placeholder decoder that never read the payload, so an install that has
    been carrying them since before they had values keeps its history and any
    automation referencing them. Only the flow-rate entity is new.

    No battery entity: the meter's Flow Battery rendered the STA_BAT byte as a
    percentage, and no capture from this model pairs that byte with a charge
    level. The Battery Low binary sensor carries the signal instead, and the
    leftover Flow Battery row is surfaced by the orphaned-entity repair flow.
    """
    return [
        RainPointFlowRateSensor(coordinator, key, info, base_slug),
        RainPointFlowCurrentUsedSensor(coordinator, key, info, base_slug),
        RainPointFlowCurrentDurationSensor(coordinator, key, info, base_slug),
        RainPointFlowLastUsedSensor(coordinator, key, info, base_slug),
        RainPointFlowLastUsedDurationSensor(coordinator, key, info, base_slug),
        RainPointFlowTotalTodaySensor(coordinator, key, info, base_slug),
        RainPointFlowTotalSensor(coordinator, key, info, base_slug),
        RainPointRSSISensor(coordinator, key, info, base_slug),
        RainPointFirmwareVersionSensor(coordinator, key, info, base_slug),
        RainPointLastUpdatedSensor(coordinator, key, info, base_slug),
    ]


def _make_co2_entities(coordinator, key, info, base_slug):
    """CO2 with its low and high, plus temperature and humidity, without the generic diagnostic set."""
    return [
        RainPointCO2Sensor(coordinator, key, info, base_slug),
        RainPointCO2LowSensor(coordinator, key, info, base_slug),
        RainPointCO2HighSensor(coordinator, key, info, base_slug),
        RainPointCO2TempSensor(coordinator, key, info, base_slug),
        RainPointCO2HumiditySensor(coordinator, key, info, base_slug),
    ]


def _make_pool_entities(coordinator, key, info, base_slug):
    """Entities for the HCS0528ARF / HCS015ARF pool temperature sensor.

    No high/low pair: the frame carries a single STA_TEM reading, and the
    daily min and max the RainPoint app shows are computed by the app itself
    rather than reported by the device. The two entities that used to be built
    here read keys no decoder ever wrote, so they were permanently unknown;
    leftover rows are surfaced by the orphaned-entity repair flow.
    """
    return [
        RainPointPoolCurrentTempSensor(coordinator, key, info, base_slug),
    ]


def _make_pool_plus_entities(coordinator, key, info, base_slug):
    """Pool and air temperature, each current, high and low, plus air humidity."""
    return [
        RainPointPoolPlusPoolCurrentTempSensor(coordinator, key, info, base_slug),
        RainPointPoolPlusPoolHighTempSensor(coordinator, key, info, base_slug),
        RainPointPoolPlusPoolLowTempSensor(coordinator, key, info, base_slug),
        RainPointPoolPlusAmbientCurrentTempSensor(coordinator, key, info, base_slug),
        RainPointPoolPlusAmbientHighTempSensor(coordinator, key, info, base_slug),
        RainPointPoolPlusAmbientLowTempSensor(coordinator, key, info, base_slug),
        RainPointPoolPlusHumidityCurrentSensor(coordinator, key, info, base_slug),
        RainPointPoolPlusHumidityHighSensor(coordinator, key, info, base_slug),
        RainPointPoolPlusHumidityLowSensor(coordinator, key, info, base_slug),
    ]


def _make_htv_valve_diagnostic_entities(coordinator, key, info, base_slug):
    """Signal, and per-zone water usage and run duration, for the HTV213/245/345/405 valve family.

    All four models share decode_htv213frf_valve and declare the same catalog
    identities, differing only in port count, so they share this factory too.

    Zone control lives on the valve/number platforms; the sensor platform
    surfaces the RSSI these hubs carry in their status frame, plus one
    water-usage entity and one run-duration entity per zone the frame actually
    reports. The decoder leaves rssi_dbm absent when the frame lacks it, so the
    entity reads unknown rather than a false value. The battery status word
    decodes as a low/normal condition on every capture from this family rather
    than as a level, so it is the Battery Low binary sensor rather than a
    reading here.

    Zones come from the decoded payload rather than the model name, mirroring
    valve.py and number.py, so a hub that reports fewer zones than its model
    implies grows no phantom entities. A zone the frame reports but carries no
    usage record for still gets its entities, reading unknown: the only
    captured HTV405FRF frame omits the usage records entirely, and an entity
    that reads unknown states that plainly, where a missing entity would look
    like the zone itself was not reported.
    """
    entities = [
        RainPointRSSISensor(coordinator, key, info, base_slug),
    ]
    zones = (info.get("data") or {}).get("zones")
    if isinstance(zones, dict):
        entities.extend(RainPointZoneWaterUsageSensor(coordinator, key, info, base_slug, zone_num) for zone_num in sorted(zones))
        entities.extend(RainPointZoneRunDurationSensor(coordinator, key, info, base_slug, zone_num) for zone_num in sorted(zones))
    return entities


def _make_single_outlet_timer_entities(coordinator, key, info, base_slug):
    """Signal and the outlet's run duration for the single-outlet timers.

    The HTV113FRF, HTV145FRF, HTV157B, HTP160FRF and HTP115FRF share one decoder and one
    outlet, so they share this factory. No battery reading, for the reason the
    HTV213 factory documents: STA_BAT decodes as a low/normal condition on every
    capture from these models, and the Battery Low binary sensor is what carries
    it.

    No water-usage entity here: STA_LASTUSAGE's unit is uncalibrated on the
    HTV157B and HTP115FRF, and the HTP160FRF frame carries none. The HTV113FRF and HTV145FRF get one from
    _make_htv145frf_entities.

    The zone comes from the decoded payload rather than the model name, the
    same as every other valve factory here, so a frame that reported no
    outlet grows no run-duration entity.
    """
    entities = [
        RainPointRSSISensor(coordinator, key, info, base_slug),
    ]
    zones = (info.get("data") or {}).get("zones")
    if isinstance(zones, dict):
        entities.extend(RainPointZoneRunDurationSensor(coordinator, key, info, base_slug, zone_num) for zone_num in sorted(zones))
    return entities


def _make_htv145frf_entities(coordinator, key, info, base_slug):
    """Single-outlet timer entities plus Water Used, for the models with a calibrated STA_LASTUSAGE.

    Built per reported zone, reading unknown until a frame carries usage, as the HTV213 factory does.
    """
    entities = _make_single_outlet_timer_entities(coordinator, key, info, base_slug)
    zones = (info.get("data") or {}).get("zones")
    if isinstance(zones, dict):
        entities.extend(
            RainPointZoneWaterUsageSensor(coordinator, key, info, base_slug, zone_num, SINGLE_OUTLET_GALLONS_PER_COUNT)
            for zone_num in sorted(zones)
        )
    return entities


def _make_htv210b_entities(coordinator, key, info, base_slug):
    """Signal and per-zone state for the HTV210B Bluetooth valve.

    Hub-paired, this valve reports the same status-frame family as the HTV213
    group, and now also gets valve and duration entities, commanded over the
    datapoint endpoint. The zone-state sensor built here stays anyway: its
    unique IDs are already persisted in users' entity registries, automations
    and dashboard cards may reference them, and this integration removes
    nothing outside the Repairs orphaned-entity flow with a user confirming
    the removal. A code deletion here would strand those rows rather than
    remove them. This leaves the model as the only one carrying both a
    zone-state sensor and a valve entity, which is an accepted outcome. No
    per-zone water-usage entities either; the device has no flow meter, and
    its usage records read zero on every capture.

    Zones come from the decoded payload rather than the model name, mirroring
    the HTV213 factory, so only zones the frame reports grow entities.
    """
    entities = [
        RainPointRSSISensor(coordinator, key, info, base_slug),
    ]
    zones = (info.get("data") or {}).get("zones")
    if isinstance(zones, dict):
        entities.extend(RainPointZoneStateSensor(coordinator, key, info, base_slug, zone_num) for zone_num in sorted(zones))
    return entities


def _render_station_list(stations: list[int] | None) -> str | None:
    """Render a decoded HIC801W station list for RainPointHicProgramStationsSensor
    and RainPointHicProgramStationsCompletedSensor.

    The three-way return is the whole point: None means the frame did not
    parse and the entity has no state at all, "none" means the frame
    parsed and the answer is genuinely no stations (an idle controller), and
    a non-empty list joins as "1, 2, 3". These are different facts a user
    templating against the entity has to be able to tell apart; collapsing
    them would publish wrong state where there should be no state, seen from
    the entity side rather than the decoder side.

    The order is the caller's: this joins what it is given and never sorts.
    The ascending guarantee belongs to _hic801w_stations_from_mask.
    """
    if stations is None:
        return None
    if not stations:
        return "none"
    return ", ".join(str(n) for n in stations)


def _make_hic801w_entities(coordinator, key, info, base_slug):
    """The read-only entities for the HIC801W 8-station irrigation controller.

    Five entities, the complete sensor.py set for this model: the
    current-station ENUM, the two run-timing sensors, and the two
    program-list sensors. The model's remaining entities (the
    eight per-station binary sensors) live in binary_sensor.py, a different
    platform, since registry uniqueness is per (domain, platform,
    unique_id) and a binary_sensor row is a distinct identity from a sensor
    row even when both wrap the same station number.

    The 279 accessory record is one sub-device row parented under the 278 hub
    by the existing sub-device parenting; there is no per-station device
    fan-out. The wire carries one aggregate record rather than eight
    per-station records even though the catalog's portNumber is 8 -- the
    per-station entities this platform eventually builds are a fan-out this
    integration invents, not one the wire hands it.

    Deliberately emits no diagnostic entities: the payload carries no RSSI
    and no battery and variant 279 declares neither, so a battery or signal
    entity here would read available with a native_value of None while the
    real values already exist on the 278 hub record.
    """
    return [
        RainPointHicCurrentStationSensor(coordinator, key, info, base_slug),
        RainPointHicRunDurationSensor(coordinator, key, info, base_slug),
        RainPointHicRunEndsAtSensor(coordinator, key, info, base_slug),
        RainPointHicProgramStationsSensor(coordinator, key, info, base_slug),
        RainPointHicProgramStationsCompletedSensor(coordinator, key, info, base_slug),
    ]


def _make_hcs_moisture_only_entities(coordinator, key, info, base_slug):
    """Moisture alone, without the generic diagnostic set the simple moisture model gets."""
    return [RainPointMoisturePercentSensor(coordinator, key, info, base_slug, simple=True)]


def _make_hcs_multisensor_entities(coordinator, key, info, base_slug):
    """Multi-sensor (moisture + temperature + illuminance).

    Distinct from models.HCS021FRF: this group does not emit the generic
    RSSI, battery, firmware, and last-updated diagnostic entities.
    """
    return [
        RainPointMoisturePercentSensor(coordinator, key, info, base_slug, simple=False),
        RainPointTemperatureSensor(coordinator, key, info, base_slug),
        RainPointIlluminanceSensor(coordinator, key, info, base_slug),
    ]


def _make_unknown_entities(coordinator, key, info, base_slug):
    """Fallback: only emit a diagnostic entity when the decoder flagged the model unknown."""
    data = info.get("data", {})
    if data and data.get("type") == "unknown":
        return [RainPointUnknownSensor(coordinator, key, info, base_slug)]
    return []


# Maps a sensor model to a factory that yields its entity list.
_MODEL_FACTORIES: dict[str, Callable[..., list]] = {
    models.HWS019WRF_V2: _make_display_hub_entities,
    models.HCS026FRF: _make_moisture_simple_entities,
    models.HCS021FRF: _make_moisture_full_entities,
    models.HCS012ARF: _make_rain_entities,
    models.HCS014ARF: _make_temphum_entities,
    models.HCS008FRF: _make_flowmeter_entities,
    models.HCS0530THO: _make_co2_entities,
    models.HCS0528ARF: _make_pool_entities,
    models.HCS015ARF: _make_pool_entities,  # shares the HCS0528ARF layout
    models.HCS015ARF_PLUS: _make_pool_plus_entities,
    models.HCS005FRF: _make_hcs_moisture_only_entities,
    models.HCS024FRF_V1: _make_hcs_multisensor_entities,
    # Diagnostics only: the wet/dry reading is a binary sensor, and the frame's
    # other two datapoints are unproven and go unread.
    models.HCS044FRF: _make_diagnostic_entities,
    # Overrides its family's factory for the water-used sensor.
    models.HTV113FRF: _make_htv145frf_entities,
    models.HTV145FRF: _make_htv145frf_entities,
}

# Valve and controller models resolve by family when no model row matches. The
# HTV0540FRF valve hub matches neither, so it gets only Raw Payload.
_FAMILY_FACTORIES: dict[models.Family, Callable[..., list]] = {
    models.Family.SINGLE_OUTLET_TIMER: _make_single_outlet_timer_entities,
    models.Family.ZONE_VALVE: _make_htv_valve_diagnostic_entities,
    models.Family.BT_VALVE: _make_htv210b_entities,
    models.Family.STATION_CONTROLLER: _make_hic801w_entities,
}


def _factory_for(model: str | None) -> Callable[..., list] | None:
    """Return the model's own factory, else its family's, else None."""
    if model is None:
        return None
    factory = _MODEL_FACTORIES.get(model)
    if factory is None and (spec := models.MODELS.get(model)) is not None:
        factory = _FAMILY_FACTORIES.get(spec.family)
    return factory


def _create_hub_entities(coordinator, hubs_cfg):
    """Create the per-hub diagnostic entities for every real hub returned by the API.

    Keyed by mid, not hid: a home has one hid but can hold several top-level
    records, so keying by hid collapsed them and let the last record win over
    the real hub. Records that carry no hub identity are skipped outright.
    """
    hubs_dict = {str(hub.get("mid", i)): hub for i, hub in enumerate(hubs_cfg)} if isinstance(hubs_cfg, list) else hubs_cfg
    entities: list = []
    for hub_info in hubs_dict.values():
        if not is_hub_record(hub_info):
            continue
        entities.extend(
            (
                RainPointHubDeviceIDSensor(coordinator, hub_info),
                RainPointHubFirmwareSensor(coordinator, hub_info),
                RainPointHubMACSensor(coordinator, hub_info),
                RainPointHubRSSISensor(coordinator, hub_info),
            )
        )
    return entities


def _create_sensor_entities(coordinator, key, info, generic_enabled: bool = False):
    """Resolve a sub-device's canonical model and produce its entity list.

    A model with a hand-written factory always wins by lookup order; a model
    with none falls back to the always-on Unsupported diagnostic and, only
    when generic_enabled is true, is additionally offered to the opt-in
    generic sensor factory. A model with a factory also gets Catalog Readings,
    which the Unsupported diagnostic already covers for models without one.
    Always appends a per-device raw-payload diagnostic entity at the end.
    """
    model = info.get("model")
    hid = info.get("hid", "")
    mid = info.get("mid", "")
    addr = info.get("addr", "")
    base_slug = f"{hid}_{mid}_{addr}"
    # Keys and the numeric model code only. The model string and the cloud's
    # own name for the device are free text the cloud supplies, and this
    # integration's logging rule keeps both out of every cloud-record path.
    _LOGGER.debug(
        "Creating sensor entity: key=%s, model_code=%s, base_slug=%s",
        key,
        info.get("model_code"),
        base_slug,
    )

    if (info.get("data") or {}).get("type") == SILENT_DATA_TYPE:
        # Must run before the factory lookup: a silent entry has no payload of
        # any kind, but models.HTV210B -- the device this guard was written for --
        # HAS a factory (_make_htv210b_entities), and reaching it here would
        # emit a signal sensor that reads available with a native_value of
        # None, exactly the "looks wired up while reading nothing" outcome this
        # guard exists to prevent. No generic entities and no Raw Payload
        # sensor either: there
        # is nothing for either to hold.
        return [RainPointNotReportingSensor(coordinator, key, info, base_slug)]

    factory = _factory_for(model)
    if factory is not None:
        entities = list(factory(coordinator, key, info, base_slug))
        # Only on the served path: RainPointUnknownSensor already carries the
        # catalog gate for a model with no decoder.
        entities.append(RainPointCatalogReadingsSensor(coordinator, key, info, base_slug))
    else:
        entities = list(_make_unknown_entities(coordinator, key, info, base_slug))
        if generic_enabled:
            # Imported locally to avoid a circular import: generic_entities
            # subclasses RainPointSensorBase, which is defined later in this
            # module than this function.
            from .generic_entities import build_generic_entities

            entities.extend(build_generic_entities(coordinator, key, info, base_slug))
    entities.append(RainPointRawPayloadSensor(coordinator, key, info, base_slug))
    return entities


# Not LateEntityAdder: that admits new ids under a known key on any later poll, this freezes a key's set at first emission.
class _LateSensorEntityAdder:
    """Add a sub-device's entities the first time its key is worth entities.

    Entity construction used to happen exactly once, from the single snapshot
    taken right after the first refresh. A device the hub lists but the cloud
    never reports on only turns into a "silent" entry after three consecutive
    polls, so its diagnostic entity could never be built inside a running
    session. Registering this as a coordinator listener closes that gap.

    Two add-once sets rather than one, and that split matters. A device
    that was reporting when the platform was set up and later goes quiet must
    still gain its Not Reporting entity, and a device that was silent and later
    starts reporting must still gain its real model entities. Neither may be
    handed what it already has, because a repeated unique_id is an error in
    Home Assistant.
    """

    def __init__(self, coordinator, async_add_entities, generic_enabled: bool):
        """Init helper."""
        self._coordinator = coordinator
        self._async_add_entities = async_add_entities
        self._generic_enabled = generic_enabled
        # Fixed, unlike LateEntityAdder's, because this class serves exactly
        # one platform and both the trusted and the generic rows it emits are
        # sensors. The removal sweep matches on it alongside the unique_id,
        # since registry uniqueness is per domain. It cannot be read off an
        # entity: these are recorded before Home Assistant registers them, and
        # an unregistered entity has no domain.
        self.domain = "sensor"
        # Neither set is pruned on key absence, unlike the coordinator's
        # _silent_poll_counts, and that asymmetry still holds. That counter is
        # per-poll state a returning device must restart from zero. These are a
        # record of what has already been handed to Home Assistant, and a key
        # leaving coordinator.data does not remove the entities registered for
        # it, so forgetting the key there would let the same unique_id be
        # offered a second time if the key came back. Once those rows genuinely
        # no longer exist that reasoning inverts, so both sets are cleared
        # through forget, in lockstep with an actual removal and never on
        # absence alone. Bounded by the number of distinct sensor keys the
        # installation produces in one session.
        self._keys_with_model_entities: set[str] = set()
        self._keys_with_silent_entity: set[str] = set()
        self.ledger = EmittedEntityLedger()

    def collect(self, key: str, info: dict) -> list:
        """Return the entities to add for one sensor key, recording that they were added.

        The single place the add-once bookkeeping is written, so the setup path
        and the listener path cannot disagree about what already exists.
        """
        if (info.get("data") or {}).get("type") == SILENT_DATA_TYPE:
            if key in self._keys_with_silent_entity:
                return []
            self._keys_with_silent_entity.add(key)
        else:
            if key in self._keys_with_model_entities:
                return []
            self._keys_with_model_entities.add(key)
        built = list(_create_sensor_entities(self._coordinator, key, info, self._generic_enabled))
        # Recorded after the gate, so an emission this call suppressed adds
        # nothing. Generic rows come back in the same list as the trusted ones,
        # which is what makes the key govern the removal rather than the
        # namespace a row happens to sit in.
        self.ledger.record(key, info, built)
        return built

    def forget(self, key: str, kept_ids: frozenset[str] = frozenset()) -> None:
        """Drop one key's ledger entry and both add-once marks for it.

        Called only alongside an actual removal of those registry rows, from
        the sweep's remover, which is the coupling that keeps the
        never-offer-twice property the two sets exist to protect.

        Both discards are unconditional and neither depends on the other. A
        device that was silent at setup and started reporting later is recorded
        in both sets, so clearing only the one matching its current state would
        leave the other permanently gating an emission whose rows no longer
        exist, and that half of its entity set could never come back without a
        reload.

        ``kept_ids`` names the ids whose rows the sweep failed to remove, and
        this class cannot honour a partial the way LateEntityAdder can. Both
        add-once marks are the sensor key itself, so clearing them would
        re-offer every id under the key, including the ones whose rows are
        still registered; holding them while dropping the ledger's other ids
        would gate an emission with no record left of what it was gating. So a
        key with any failed row is held whole. That is the coarser of the two
        costs and the recoverable one: a returning key gains nothing here until
        a reload, where releasing a live id is a unique_id collision Home
        Assistant answers by dropping the entity outright.
        """
        if self.ledger.unique_ids_for(key) & kept_ids:
            return
        self.ledger.forget(key)
        self._keys_with_model_entities.discard(key)
        self._keys_with_silent_entity.discard(key)

    @callback
    def async_on_coordinator_update(self) -> None:
        """Add entities for any sensor key that has become eligible since the last update."""
        sensors_cfg = (self._coordinator.data or {}).get("sensors", {})
        new: list = []
        for key, info in sensors_cfg.items():
            # Matches the defensive filter valve.py and switch.py already apply
            # at setup. It matters more here: this runs on every coordinator
            # update, and raising inside the listener would break the update
            # for every other key rather than just skipping one bad record.
            if not isinstance(info, dict):
                continue
            new.extend(self.collect(key, info))
        if new:
            self._async_add_entities(new)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create this entry's sensor entities and register the later-arrival sweeps."""
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator: RainPointCoordinator = data["coordinator"]

    sensors_cfg = {key: info for key, info in coordinator.data.get("sensors", {}).items() if isinstance(info, dict)}
    hubs_cfg = coordinator.data.get("hubs", [])
    generic_enabled = entry.options.get(CONF_GENERIC_ENTITIES_ENABLED, False)

    adder = _LateSensorEntityAdder(coordinator, async_add_entities, generic_enabled)
    # Published before anything is emitted, so the removal sweep can ask this
    # adder what it created for a key that later vanishes.
    register_late_adder(data, adder)

    # Id-indexed like Battery Low, so a key whose first frame carries no flag
    # still gains the entity on a later poll.
    battery_adder = LateEntityAdder(
        coordinator,
        async_add_entities,
        lambda key, info: _build_battery_state_entities(coordinator, key, info),
        "sensor",
    )
    register_late_adder(data, battery_adder)

    entities: list[SensorEntity] = []
    entities.extend(_create_hub_entities(coordinator, hubs_cfg))
    for key, info in sensors_cfg.items():
        # Routed through the adder so the setup snapshot seeds the same
        # bookkeeping the listener reads, which is what keeps the two paths
        # from ever offering the same unique_id twice.
        entities.extend(adder.collect(key, info))
        entities.extend(battery_adder.collect(key, info))

    # The push last-message age entity only exists when push is enabled (it reads
    # the MQTT client's liveness clock, not coordinator.data).
    mqtt_client = data.get("mqtt_client")
    if mqtt_client is not None:
        for hub_info in resolve_push_diagnostic_hubs(coordinator):
            entities.append(RainPointPushLastMessageSensor(mqtt_client, hub_info))

    if entities:
        async_add_entities(entities)

    # Registered unconditionally: a hub whose every child is silent from the
    # first poll produces zero entities here, and that is precisely the install
    # the late-add path exists for.
    entry.async_on_unload(coordinator.async_add_listener(adder.async_on_coordinator_update))
    entry.async_on_unload(coordinator.async_add_listener(battery_adder.async_on_coordinator_update))


def _build_battery_state_entities(coordinator: RainPointCoordinator, key: str, info: dict) -> list:
    """Return the battery state sensor for any non-silent key whose frame carries STA_BAT."""
    data = info.get("data") or {}
    if data.get("type") == SILENT_DATA_TYPE or data.get("battery_flag") is None:
        return []
    base_slug = f"{info.get('hid', '')}_{info.get('mid', '')}_{info.get('addr', '')}"
    return [RainPointBatteryStateSensor(coordinator, key, info, base_slug)]


class RainPointSensorBase(RainPointSubDeviceEntity, SensorEntity):
    """Base class for RainPoint sensors."""

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Signal, battery and report time from the decoded record, plus sub-device attributes and a fallback last_updated."""
        data = self._sensor_data or {}
        attrs: dict[str, Any] = {}
        if "rssi_dbm" in data:
            attrs["rssi_dbm"] = data["rssi_dbm"]
        if data.get("battery_percent") is not None:
            attrs["battery_percent"] = data["battery_percent"]
        if data.get("battery_flag") is not None:
            # Surfaced alongside the percentage rather than only as a fallback:
            # it is the raw reading, and it is the only thing to look at when a
            # flag we have no charge level for leaves battery_percent unset.
            attrs["battery_flag"] = data["battery_flag"]
        if data.get("report_time") is not None:
            attrs["report_time"] = data["report_time"]

        attrs.update(sub_device_attributes(self.coordinator, self._sensor_key))
        if "device_timestamp" not in attrs:
            _LOGGER.debug("No timestamp found in sensor data: %s", data)

        # Legacy timestamp from raw_status (fallback)
        info = (self.coordinator.data or {}).get("sensors", {}).get(self._sensor_key) or {}
        raw_status = info.get("raw_status") or {}
        ts = raw_status.get("time")
        if ts:
            try:
                dt = datetime.fromtimestamp(ts / 1000, tz=UTC)
                attrs["last_updated"] = dt.isoformat()
            except Exception:
                # If anything goes wrong, we simply omit last_updated
                pass

        _LOGGER.debug("Sensor %s attributes: %s", self._sensor_key, attrs)
        return attrs


class RainPointMoisturePercentSensor(RainPointSensorBase):
    """Moisture % sensor."""

    _attr_device_class = SensorDeviceClass.MOISTURE
    _attr_native_unit_of_measurement = "%"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:water-percent"

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
        simple: bool,
    ) -> None:
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._simple = simple
        self._attr_unique_id = f"rainpoint_{base_slug}_moisture_percent"
        self._attr_name = "Moisture Percent"

    @property
    def native_value(self) -> float | None:
        data = self._sensor_data
        value = data.get("moisture_percent") if data else None
        _LOGGER.debug("native_value for %s (moisture_percent): %s", self._sensor_key, value)
        return value


class RainPointTemperatureSensor(RainPointSensorBase):
    """Temperature sensor for HCS021FRF."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = "°C"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
    ) -> None:
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_temperature"
        self._attr_name = "Temperature"

    @property
    def native_value(self) -> float | None:
        data = self._sensor_data
        temperature = data.get("temperature_c") if data else None
        value = round(temperature, 1) if temperature is not None else None
        _LOGGER.debug("native_value for %s (temperature_c): %s", self._sensor_key, value)
        return value


class RainPointIlluminanceSensor(RainPointSensorBase):
    """Illuminance sensor for HCS021FRF."""

    _attr_device_class = SensorDeviceClass.ILLUMINANCE
    _attr_native_unit_of_measurement = "lx"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:brightness-5"

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
    ) -> None:
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_illuminance"
        self._attr_name = "Illuminance"

    @property
    def native_value(self) -> float | None:
        data = self._sensor_data
        value = data.get("illuminance_lux") if data else None
        _LOGGER.debug("native_value for %s (illuminance_lux): %s", self._sensor_key, value)
        return value


class RainPointRainSensor(RainPointSensorBase):
    """Rain total over one window: last hour, last 24 hours, last 7 days, or total."""

    _attr_device_class = SensorDeviceClass.PRECIPITATION
    _attr_native_unit_of_measurement = "mm"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:weather-rainy"

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
        data_key: str,
        label: str,
    ) -> None:
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._data_key = data_key
        slug_suffix = data_key
        self._attr_unique_id = f"rainpoint_{base_slug}_{slug_suffix}"
        # Format rain labels: convert to "Rain (Last X)" style
        window = label.replace("rain", "").strip()
        window_map = {
            "last hour": "Last Hour",
            "last 24h": "Last 24 Hours",
            "last 7d": "Last 7 Days",
            "total": "Total",
        }
        window_fmt = window_map.get(window, window.title())
        self._attr_name = f"Rain ({window_fmt})"

    @property
    def native_value(self) -> float | None:
        data = self._sensor_data
        if not data:
            return None
        val = data.get(self._data_key)
        if val is None:
            return None
        return round(val, 1)


# HWS019WRF-V2 (Display Hub)
class DisplayHubReadingSensor(RainPointSensorBase):
    """Sensor for each Display Hub reading."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug, reading_key):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._reading_key = reading_key
        self._attr_unique_id = f"rainpoint_{base_slug}_displayhub_{reading_key}"
        self._attr_name = str(reading_key)

    @property
    def native_value(self):
        """The reading as a float, or the raw value when it is not numeric."""
        data = self._sensor_data
        if not data:
            return None
        readings = data.get("readings", {})
        value = readings.get(self._reading_key)
        try:
            return float(value)
        except (TypeError, ValueError):
            return value


# HCS014ARF (Temperature/Humidity)
class RainPointTempHumCurrentSensor(RainPointSensorBase):
    """Current temperature, from the decoded tempcurrent field."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = "°C"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_temphum_current"
        self._attr_name = "Current Temperature"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("tempcurrent") if data else None


class RainPointTempHumHighSensor(RainPointSensorBase):
    """High temperature, from the decoded temphigh field."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = "°C"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_temphum_high"
        self._attr_name = "High Temperature"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("temphigh") if data else None


class RainPointTempHumLowSensor(RainPointSensorBase):
    """Low temperature, from the decoded templow field."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = "°C"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_temphum_low"
        self._attr_name = "Low Temperature"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("templow") if data else None


class RainPointTempHumHumidityCurrentSensor(RainPointSensorBase):
    """Current relative humidity, from the decoded humiditycurrent field."""

    _attr_device_class = SensorDeviceClass.HUMIDITY
    _attr_native_unit_of_measurement = "%"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_temphum_humidity_current"
        self._attr_name = "Current Humidity"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("humiditycurrent") if data else None


class RainPointTempHumHumidityHighSensor(RainPointSensorBase):
    """High relative humidity, from the decoded humidityhigh field."""

    _attr_device_class = SensorDeviceClass.HUMIDITY
    _attr_native_unit_of_measurement = "%"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_temphum_humidity_high"
        self._attr_name = "High Humidity"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("humidityhigh") if data else None


class RainPointTempHumHumidityLowSensor(RainPointSensorBase):
    """Low relative humidity, from the decoded humiditylow field."""

    _attr_device_class = SensorDeviceClass.HUMIDITY
    _attr_native_unit_of_measurement = "%"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_temphum_humidity_low"
        self._attr_name = "Low Humidity"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("humiditylow") if data else None


# HCS008FRF (Flowmeter)
class RainPointFlowRateSensor(RainPointSensorBase):
    """Water passing through the meter right now.

    The only entity here without a shipped unique ID, because the placeholder
    decoder never surfaced a rate at all. The meter reports it to a tenth of a
    liter per minute, matching what the RainPoint app displays.
    """

    _attr_device_class = SensorDeviceClass.VOLUME_FLOW_RATE
    _attr_native_unit_of_measurement = UnitOfVolumeFlowRate.LITERS_PER_MINUTE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:water-pump"

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_flow_rate"
        self._attr_name = "Flow Rate"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("flowrate") if data else None


class RainPointFlowCurrentUsedSensor(RainPointSensorBase):
    """Water used so far by the run in progress, zero between runs.

    No device_class: SensorDeviceClass.WATER accepts only TOTAL and
    TOTAL_INCREASING, and this reading returns to zero at the end of every run,
    so it would corrupt any meter built on it. The same reasoning as
    RainPointZoneWaterUsageSensor, reached for the same reason.
    """

    _attr_native_unit_of_measurement = UnitOfVolume.LITERS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1
    _attr_icon = _ICON_WATER

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_flow_current_used"
        self._attr_name = "Flow Current Used"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("flowcurrentused") if data else None


class RainPointFlowCurrentDurationSensor(RainPointSensorBase):
    """How long the run in progress has been going, zero between runs."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = _ICON_DURATION

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_flow_current_duration"
        self._attr_name = "Flow Current Duration"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("flowcurrenduration") if data else None


class RainPointFlowLastUsedSensor(RainPointSensorBase):
    """Water used by the last completed run.

    No device_class, for the same reason as the current-run volume: this is a
    per-run figure, not a meter, and it steps down as often as up.
    """

    _attr_native_unit_of_measurement = UnitOfVolume.LITERS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1
    _attr_icon = _ICON_WATER

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_flow_last_used"
        self._attr_name = "Flow Last Used"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("flowlastused") if data else None


class RainPointFlowLastUsedDurationSensor(RainPointSensorBase):
    """How long the last completed run lasted."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = _ICON_DURATION

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_flow_last_used_duration"
        self._attr_name = "Flow Last Used Duration"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("flowlastusedduration") if data else None


class RainPointFlowTotalTodaySensor(RainPointSensorBase):
    """Water the meter has passed since midnight.

    TOTAL_INCREASING rather than TOTAL, so the drop back to zero at midnight is
    decoded as the meter reset it is instead of as negative consumption.
    """

    _attr_device_class = SensorDeviceClass.WATER
    _attr_native_unit_of_measurement = UnitOfVolume.LITERS
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_flow_total_today"
        self._attr_name = "Flow Total Today"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("flowtotaltoday") if data else None


class RainPointFlowTotalSensor(RainPointSensorBase):
    """Water the meter has passed over its lifetime.

    This is the entity to point Home Assistant's water dashboard at. It is a
    real metered volume the device calibrates itself, not a converted pulse
    count, so unlike the valve family's per-zone usage it belongs in long-term
    statistics. TOTAL_INCREASING also absorbs the app's own Reset Water Usage
    action, which sets the meter back to zero.
    """

    _attr_device_class = SensorDeviceClass.WATER
    _attr_native_unit_of_measurement = UnitOfVolume.LITERS
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_flow_total"
        self._attr_name = "Flow Total"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("flowtotal") if data else None


# HCS0530THO (CO2/Temp/Humidity)
class RainPointCO2Sensor(RainPointSensorBase):
    """Current CO2 concentration, from the decoded co2 field."""

    _attr_device_class = SensorDeviceClass.CO2
    _attr_native_unit_of_measurement = "ppm"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_co2"
        self._attr_name = "CO2"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("co2") if data else None


class RainPointCO2LowSensor(RainPointSensorBase):
    """Low CO2 concentration, from the decoded co2low field."""

    _attr_device_class = SensorDeviceClass.CO2
    _attr_native_unit_of_measurement = "ppm"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_co2_low"
        self._attr_name = "CO2 Low"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("co2low") if data else None


class RainPointCO2HighSensor(RainPointSensorBase):
    """High CO2 concentration, from the decoded co2high field."""

    _attr_device_class = SensorDeviceClass.CO2
    _attr_native_unit_of_measurement = "ppm"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_co2_high"
        self._attr_name = "CO2 High"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("co2high") if data else None


class RainPointCO2TempSensor(RainPointSensorBase):
    """The CO2 monitor's temperature, from the decoded co2temp field."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = "°C"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_co2_temp"
        self._attr_name = "CO2 Temperature"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("co2temp") if data else None


class RainPointCO2HumiditySensor(RainPointSensorBase):
    """The CO2 monitor's relative humidity, from the decoded co2humidity field."""

    _attr_device_class = SensorDeviceClass.HUMIDITY
    _attr_native_unit_of_measurement = "%"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_co2_humidity"
        self._attr_name = "CO2 Humidity"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("co2humidity") if data else None


# HCS0528ARF (Pool/Temperature)
class RainPointPoolCurrentTempSensor(RainPointSensorBase):
    """Pool water temperature, from the decoded tempcurrent field."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = "°C"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_pool_current_temp"
        self._attr_name = "Pool Current Temperature"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("tempcurrent") if data else None


# HCS015ARF+ (Pool + Ambient temp/humidity)
class RainPointPoolPlusPoolCurrentTempSensor(RainPointSensorBase):
    """Pool water temperature, from the decoded pool_tempcurrent field."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = "°C"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_pool_plus_pool_current_temp"
        self._attr_name = "Pool Temperature"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("pool_tempcurrent") if data else None


class RainPointPoolPlusPoolHighTempSensor(RainPointSensorBase):
    """Pool high temperature, from the decoded pool_temphigh field."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = "°C"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_pool_plus_pool_high_temp"
        self._attr_name = "Pool High Temperature"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("pool_temphigh") if data else None


class RainPointPoolPlusPoolLowTempSensor(RainPointSensorBase):
    """Pool low temperature, from the decoded pool_templow field."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = "°C"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_pool_plus_pool_low_temp"
        self._attr_name = "Pool Low Temperature"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("pool_templow") if data else None


class RainPointPoolPlusAmbientCurrentTempSensor(RainPointSensorBase):
    """Air temperature at the unit, from the decoded ambient_tempcurrent field."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = "°C"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_pool_plus_ambient_current_temp"
        self._attr_name = "Ambient Temperature"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("ambient_tempcurrent") if data else None


class RainPointPoolPlusAmbientHighTempSensor(RainPointSensorBase):
    """Air high temperature, from the decoded ambient_temphigh field."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = "°C"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_pool_plus_ambient_high_temp"
        self._attr_name = "Ambient High Temperature"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("ambient_temphigh") if data else None


class RainPointPoolPlusAmbientLowTempSensor(RainPointSensorBase):
    """Air low temperature, from the decoded ambient_templow field."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = "°C"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_pool_plus_ambient_low_temp"
        self._attr_name = "Ambient Low Temperature"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("ambient_templow") if data else None


class RainPointPoolPlusHumidityCurrentSensor(RainPointSensorBase):
    """Relative humidity at the unit, from the decoded humidity_current field."""

    _attr_device_class = SensorDeviceClass.HUMIDITY
    _attr_native_unit_of_measurement = "%"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_pool_plus_humidity_current"
        self._attr_name = "Ambient Humidity"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("humidity_current") if data else None


class RainPointPoolPlusHumidityHighSensor(RainPointSensorBase):
    """High relative humidity, from the decoded humidity_high field."""

    _attr_device_class = SensorDeviceClass.HUMIDITY
    _attr_native_unit_of_measurement = "%"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_pool_plus_humidity_high"
        self._attr_name = "Ambient High Humidity"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("humidity_high") if data else None


class RainPointPoolPlusHumidityLowSensor(RainPointSensorBase):
    """Low relative humidity, from the decoded humidity_low field."""

    _attr_device_class = SensorDeviceClass.HUMIDITY
    _attr_native_unit_of_measurement = "%"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_pool_plus_humidity_low"
        self._attr_name = "Ambient Low Humidity"

    @property
    def native_value(self):
        data = self._sensor_data
        return data.get("humidity_low") if data else None


class RainPointUnknownSensor(RainPointSensorBase):
    """Diagnostic sensor for unknown/unsupported models.

    This sensor surfaces raw payload data in Home Assistant so users can
    easily copy it when reporting issues for new sensor support.
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:help-circle-outline"

    # extra_state_attributes is read on every state write and every template
    # render, and two of the values it returns cost a full catalog gate
    # evaluation (plus, for the link, a structural decode of the payload).
    # The gate answer depends only on this entity's fixed model and modelCode,
    # and the link only on those and the current payload, so both are computed
    # once and reused until their inputs change. Declared on the class so an
    # instance built without __init__ still starts from an empty memo.
    _gate_description: dict | None = None
    _report_url_for_payload: tuple[str | None, str] | None = None

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        model = sensor_info.get("model", "unknown")
        self._attr_unique_id = f"rainpoint_{base_slug}_unknown_{model}"
        self._attr_name = f"Unsupported ({model})"

    @property
    def native_value(self) -> str:
        """Return the model name as the state."""
        data = self._sensor_data
        if data:
            return f"Unsupported: {data.get('model', 'unknown')}"
        return "No data"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Include raw payload and instructions for reporting."""
        attrs = super().extra_state_attributes
        data = self._sensor_data or {}

        attrs["model"] = data.get("model")
        attrs["raw_payload"] = data.get("raw_value")

        # Best-effort structural decode of the unsupported payload. These field
        # names/values are unverified (no per-model decoder exists yet); they
        # exist to speed up adding support, not to be relied on.
        generic = data.get("generic") or {}
        field_names = generic.get("field_names")
        if field_names:
            attrs["decoded_fields"] = field_names
            attrs["decoded_values"] = generic.get("fields")

        model = self._sensor_info.get("model")
        model_code = self._sensor_info.get("model_code")
        if self._gate_description is None:
            # Both imported locally to avoid a circular import: generic_entities
            # subclasses RainPointSensorBase, which is defined later in this
            # module than this class, and generic_control reaches
            # generic_entities the same way (it imports _IDENTITY_SPECS and
            # friends from it). Both are genuinely cycle-breaking for that
            # reason, unlike the deferral-of-convenience import in the options
            # flow.
            from .generic_control import describe_control_gate
            from .generic_entities import describe_generic_gate

            self._gate_description = {**describe_generic_gate(model, model_code), **describe_control_gate(model, model_code)}
        # Always present, regardless of either the generic entities or the
        # generic control options toggle: computed from the catalog and the
        # curated table alone, involves no entity creation, and is most
        # valuable to a user who has not opted in to either. Copied out so a
        # consumer editing the attributes cannot reach back into the cached
        # lists.
        attrs.update({key: list(value) for key, value in self._gate_description.items()})

        # The same pre-filled report link the unsupported-model notification
        # uses. This attribute is the durable surface: the notification fires
        # once per variant and can be dismissed, so a user who comes back to
        # the device later finds only this. Pointing it at the bare issue list
        # would make the lasting path the worse one.
        raw_value = data.get("raw_value")
        if self._report_url_for_payload is None or self._report_url_for_payload[0] != raw_value:
            self._report_url_for_payload = (raw_value, _build_new_device_issue_url(model or "unknown", raw_value, model_code))
        attrs["report_url"] = self._report_url_for_payload[1]
        attrs["instructions"] = (
            "This sensor model is not yet supported. Open report_url to file a pre-filled support request, "
            "then add what the RainPoint app shows for this device."
        )

        return attrs


class RainPointNotReportingSensor(RainPointSensorBase):
    """Diagnostic sensor for a sub-device the hub lists but no status response ever mentions.

    "never_reported" means this integration has observed no reading from this
    device since it started; "stopped_reporting" means it observed one at
    last_seen and has since stopped. That distinction stays true across a
    Home Assistant restart, which a bare "never seen" state would not report
    honestly. No state class is set, matching RainPointUnknownSensor:
    an entity with no readable state must never enter long-term statistics.
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options: list[str] = ["never_reported", "stopped_reporting"]  # noqa: RUF012
    _attr_icon = "mdi:message-off-outline"

    # The report link's inputs (model, modelCode) are fixed once this entity is
    # constructed, so it is computed once and reused rather than rebuilt on
    # every attribute read. Declared on the class so an instance built without
    # __init__ still starts from an empty memo, matching RainPointUnknownSensor.
    _report_url: str | None = None

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        """Carry the entity's own short label and let the device page identify the device.

        A silent device has no reading to identify it by, so the label a user
        recognises has to come from somewhere other than this entity's own
        name. It now comes from the device page this entity sits under, which
        Home Assistant composes in front of the short name. Do not restore a
        device-name prefix here on the strength of the older argument: an
        inlined prefix survives verbatim the moment a user renames the
        device, which is the display defect the short names removed.
        """
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_not_reporting"
        self._attr_name = "Not Reporting"

    @property
    def available(self) -> bool:
        """Always available: reporting the absence of a reading is this entity's job."""
        return True

    @property
    def native_value(self) -> str | None:
        """Report which kind of silence this is, or nothing once it recovers.

        A recovered device keeps this entity (nothing removes it) but its
        entry no longer carries silent_state, so the state goes empty rather
        than reporting a stale "not reporting".
        """
        data = self._sensor_data or {}
        return data.get("silent_state")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Carry the report link and the evidence a maintainer needs with it."""
        attrs = super().extra_state_attributes
        data = self._sensor_data or {}
        attrs["model"] = data.get("model")
        attrs["last_seen"] = data.get("last_seen")
        attrs["missed_polls"] = data.get("missed_polls")

        # The same one-click report path an unsupported-payload device gets,
        # except the payload field states plainly that there is no payload
        # at all: the absence of one is itself the finding a maintainer needs.
        if self._report_url is None:
            model = self._sensor_info.get("model")
            model_code = self._sensor_info.get("model_code")
            self._report_url = _build_new_device_issue_url(
                model or "unknown", None, model_code, payload_note=NO_STATUS_PAYLOAD_MARKER
            )
        attrs["report_url"] = self._report_url
        attrs["instructions"] = (
            "This device is listed by RainPoint but returns no readings. Opening report_url files a "
            "pre-filled support request that already states the device reports no status."
        )
        return attrs


class RainPointCatalogReadingsSensor(RainPointSensorBase):
    """What the catalog says this model reports, beside what the frame carries.

    The state counts declared readings, never decoded ones, so a rejected
    frame cannot change it. No count is claimed for `decoded_keys`.
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:clipboard-list-outline"
    _attr_entity_registry_enabled_default = False

    # Resolved once per (model, modelCode). Re-keying a sub-device to another
    # model must not leave a stale declared side to compare a live frame against.
    _catalog: tuple[str, tuple[str, ...], dict[int | None, set[str]]] | None = None
    _catalog_key: tuple[Any, Any] | None = None

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug) -> None:
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_catalog_readings"
        self._attr_name = "Catalog Readings"

    @property
    def _live_info(self) -> dict:
        """Read the model live, so a re-keyed addr is not compared against the
        model it used to carry."""
        return (self.coordinator.data or {}).get("sensors", {}).get(self._sensor_key) or self._sensor_info

    def _resolve_catalog(self) -> tuple[str, tuple[str, ...], dict[int | None, set[str]]]:
        """Return (status, declared status identities, {dpCode: identities}).

        The three zero cases stay apart: absent model, unidentified variant, and a
        variant that declares nothing. Control datapoints are not readings. The
        count comes from the identities and never from the dpCode map, so a
        variant the vendor ships without a dpCode cannot quietly lower it, and the
        map holds a set per dpCode so a refreshed catalog that ever declares two
        identities on one code reports both rather than silently dropping one.
        """
        info = self._live_info
        key = (info.get("model"), info.get("model_code"))
        if self._catalog_key != key:
            entries = get_catalog_entry(*key)
            if entries is None:
                status = "variant_not_identified" if get_catalog_variant_codes(key[0]) else "model_not_in_catalog"
                self._catalog = (status, (), {})
            else:
                by_code: dict[int | None, set[str]] = {}
                for entry in entries:
                    if isinstance(entry, dict) and str(entry.get("identity", "")).startswith("STA_"):
                        by_code.setdefault(entry.get("dpCode"), set()).add(entry["identity"])
                identities = {identity for group in by_code.values() for identity in group}
                self._catalog = ("resolved", tuple(sorted(identities)), by_code)
            self._catalog_key = key
        return cast(tuple[str, tuple[str, ...], dict[int | None, set[str]]], self._catalog)

    def _received_identities(self, by_code: dict[int | None, set[str]]) -> list[str] | None:
        """Return the declared identities this frame carries, or None if it cannot say.

        A record's structural index is the catalog's dpCode on both the flat and
        the dp_id-prefixed framing, so the frame itself answers which declared
        readings the hardware sends. Ports are not resolved: this is the set that
        arrived, not how many of each. A reading declared and never received is
        the catalog overstating the product line, which is a different finding
        from one received and left unread, and worth telling apart before anyone
        goes hunting for a decoder that was never owed.
        """
        raw = (self._live_info.get("raw_status") or {}).get("value")
        if not by_code or not isinstance(raw, str) or is_ascii_payload(raw):
            # The ASCII framing is routed out by name rather than left to fail
            # the hex parse: its header token is decimal, and a two-digit one
            # parses as hex and walks into records the device never sent.
            return None
        body, dp_id_prefixed = split_prefix(raw)
        try:
            data = list(bytes.fromhex(body))
        except ValueError:
            return None
        if not data:
            return None
        received: set[str] = set()
        for entry in parse_entries(data, dp_id_prefixed):
            received |= by_code.get(entry["field"], set())
        return sorted(received)

    @property
    def native_value(self) -> int | None:
        """Return how many readings the catalog declares, or None if it cannot say."""
        status, identities, _ = self._resolve_catalog()
        return len(identities) if status == "resolved" else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Carry both sides of the comparison, as identity and key names only."""
        attrs = super().extra_state_attributes
        status, identities, by_code = self._resolve_catalog()
        declared = list(identities)
        attrs["catalog_status"] = status
        attrs["catalog_identities"] = declared
        received = self._received_identities(by_code)
        if received is not None:
            # Both omitted when the frame cannot be walked: an empty received set
            # would render every declared reading as missing from the hardware.
            attrs["received_identities"] = received
            attrs["declared_not_received"] = [name for name in declared if name not in received]
        attrs["decoded_keys"] = sorted(self._sensor_data or {})
        return attrs


class RainPointBatteryStateSensor(RainPointSensorBase):
    """STA_BAT as ok, low or too low to operate; unknown on any unmapped value."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options: list[str] = list(BATTERY_FLAG_STATES)  # noqa: RUF012
    _attr_translation_key = "battery_state"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, sensor_key, sensor_info, base_slug):
        """Bind to one sub-device key."""
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_battery_state"

    @property
    def native_value(self) -> str | None:
        """Return the state for the flag, or None when it is missing or unmapped."""
        data = self._sensor_data
        return battery_flag_state(data.get("battery_flag")) if data else None


class RainPointRawPayloadSensor(RainPointSensorBase):
    """Raw hex payload sensor (diagnostic, disabled by default)."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:code-braces"
    _attr_entity_registry_enabled_default = False  # Disabled by default

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
    ) -> None:
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_raw_payload"
        self._attr_name = "Raw Payload"

    @property
    def native_value(self) -> str | None:
        """Return the raw hex payload string."""
        sensors = self.coordinator.data.get("sensors", {})
        info = sensors.get(self._sensor_key) or {}
        raw_status = info.get("raw_status") or {}
        value = raw_status.get("value")
        _LOGGER.debug("native_value for %s (raw_payload): %s", self._sensor_key, value)
        return value


class RainPointZoneSensorBase(RainPointSensorBase):
    """Shared per-zone plumbing: the zone number and the guarded record lookup.

    Every per-zone sensor reads its record the same way, so the zones-shape
    guard lives here once rather than once per class.
    """

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
        zone_num: int,
    ) -> None:
        """Bind the sensor to its sub-device and remember which zone it reads."""
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._zone_num = zone_num

    @property
    def _zone_data(self) -> dict | None:
        """Return this zone's decoded record, or None when the frame omits it.

        A zone entry that is present but not a mapping is treated as absent,
        so a malformed record reads unknown instead of raising out of the
        state machine on every subclass that calls .get on it.
        """
        data = self._sensor_data or {}
        zones = data.get("zones")
        if not isinstance(zones, dict):
            return None
        zone = zones.get(self._zone_num)
        return zone if isinstance(zone, dict) else None


class RainPointZoneWaterUsageSensor(RainPointZoneSensorBase):
    """Water used by one valve zone during its last completed run.

    The value is a converted flow count, not a metered volume: the device
    reports a raw count and the gallons-per-count factor is calibrated from a
    single RainPoint-app reading per model family (see aiorainpoint/_decoders.py).
    Two consequences follow, and both are deliberate.

    There is no device_class. SensorDeviceClass.WATER accepts only the TOTAL
    and TOTAL_INCREASING state classes, and this reading is neither: it is a
    per-run value that returns to zero while the zone is running, so it would
    corrupt any meter built on it.

    _attr_state_class is None, so the reading stays out of long-term
    statistics. A finer calibration from a longer run would rescale every past
    value, which recorded statistics cannot retroactively absorb; recent-state
    history and graphs are unaffected. The raw count is exposed as an
    attribute so the conversion stays auditable against the app.
    """

    _attr_native_unit_of_measurement = UnitOfVolume.GALLONS
    _attr_state_class = None
    _attr_suggested_display_precision = 2
    _attr_icon = _ICON_WATER

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
        zone_num: int,
        gallons_per_count: float = USAGE_GALLONS_PER_COUNT,
    ) -> None:
        """Name and key the water-usage sensor for one zone."""
        super().__init__(coordinator, sensor_key, sensor_info, base_slug, zone_num)
        self._gallons_per_count = gallons_per_count
        self._attr_unique_id = f"rainpoint_{base_slug}_zone{zone_num}_water_used"
        self._attr_name = f"Zone {zone_num} Water Used"

    @property
    def native_value(self) -> float | None:
        zone = self._zone_data
        if not zone:
            return None
        return zone.get("last_usage_gallons")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the zone number, raw flow count, and conversion factor for auditing."""
        attrs = dict(super().extra_state_attributes)
        zone = self._zone_data or {}
        attrs["zone"] = self._zone_num
        attrs["last_usage_counts"] = zone.get("last_usage_counts")
        attrs["gallons_per_count"] = self._gallons_per_count
        return attrs


class RainPointZoneRunDurationSensor(RainPointZoneSensorBase):
    """The current run's length for one valve zone, recorded in seconds and shown in minutes.

    Seconds is what the wire reports and so is what gets stored: the TLV
    duration values are second-resolution, and converting on the way in
    would put a derived number into recorder history in place of the
    reported one. No commanding surface known today can produce a value
    that is not a whole number of minutes, since the RainPoint app offers
    only minutes and hours and this integration's own duration number is
    fixed to whole minutes, so the minute display is exact rather than
    rounded. Minutes is only the suggested display and any user can
    override it per entity.

    This is not a memory of the previous run. Every captured frame from the
    HTV245FRF and HTV345FRF/HTV405FRF reporters decodes the same way, and the
    single-outlet HTV145FRF pair agrees independently (1200 s open against 0
    closed, with that frame's own report time plus 1200 s landing exactly on
    its event time): an open zone carries a non-zero duration_seconds and a
    closed zone carries 0, so the value returns to 0 the moment the zone
    closes rather than holding the last run's length. A user wanting "how long did this zone
    last run" answers it from this entity's own recorder history, not from
    its live state.

    SensorStateClass.MEASUREMENT is correct here for the same reason it is
    correct on RainPointHicRunDurationSensor and wrong on
    RainPointZoneWaterUsageSensor: this is a real quantity sampled over time,
    not a per-run total that resets mid-cycle and would corrupt a meter if
    recorded into long-term statistics.

    A 0 reading is ambiguous by construction and that ambiguity is inherited
    rather than fixable here: _extract_dp_zones defaults a missing or
    wrongly-typed duration datapoint to 0 rather than to absent, so a 0 read
    from a live device cannot be told apart from a duration the frame never
    reported. What this entity can and does guarantee is the absent case: a
    missing zone record, or a frame whose decode produced no zones dict at
    all, reads no state rather than a substituted 0.
    """

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_suggested_unit_of_measurement = UnitOfTime.MINUTES
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0
    _attr_icon = _ICON_DURATION

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
        zone_num: int,
    ) -> None:
        """Name and key the run-duration sensor for one zone."""
        super().__init__(coordinator, sensor_key, sensor_info, base_slug, zone_num)
        self._attr_unique_id = f"rainpoint_{base_slug}_zone{zone_num}_run_duration"
        self._attr_name = f"Zone {zone_num} Run Duration"

    @property
    def native_value(self) -> int | None:
        """Return the zone's current run length in seconds, or None when the frame omits the zone."""
        zone = self._zone_data
        if not zone:
            return None
        return zone.get("duration_seconds")


class RainPointZoneStateSensor(RainPointZoneSensorBase):
    """Open/closed state of one valve zone, read-only.

    Exists for valve models whose decode is trusted but whose control path is
    not: a valve entity would advertise open/close it cannot deliver, so the
    state ships as an enum sensor until the control half is proven on real
    hardware. The commanded run length and the packed end-of-run time ride
    along as attributes rather than separate entities, since both describe
    the same run the state refers to; the raw state word stays visible so a
    latched high bit is auditable against future captures.
    """

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options: list[str] = ["closed", "open"]  # noqa: RUF012
    _attr_icon = "mdi:valve"

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
        zone_num: int,
    ) -> None:
        """Name and key the state sensor for one zone."""
        super().__init__(coordinator, sensor_key, sensor_info, base_slug, zone_num)
        self._attr_unique_id = f"rainpoint_{base_slug}_zone{zone_num}_state"
        self._attr_name = f"Zone {zone_num} State"

    @property
    def native_value(self) -> str | None:
        """Return "open" or "closed", or None when the frame omits the zone."""
        zone = self._zone_data
        if not zone:
            return None
        return "open" if zone.get("open") else "closed"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the zone number plus the run's duration, end time, and raw state word."""
        attrs = dict(super().extra_state_attributes)
        zone = self._zone_data or {}
        attrs["zone"] = self._zone_num
        attrs["duration_seconds"] = zone.get("duration_seconds")
        attrs["event_time"] = zone.get("event_time")
        attrs["state_raw"] = zone.get("state_raw")
        return attrs


class RainPointHic801wSensorBase(RainPointSensorBase):
    """Shared plumbing for the HIC801W's device-level sensors.

    Unlike RainPointZoneSensorBase, there is no per-station number to carry:
    every HIC801W sensor.py entity is a singleton per device, reading one
    aggregate record rather than a per-zone one, so the one guarded read
    every subclass needs is a `_hic_data` property returning the decoded
    dict, so each subclass's value property is a single `.get`. On a failed
    decode that dict is the coordinator's decode-error marker, and `{}` is
    returned when the sensor key has no reading at all. Both give a
    subclass's `.get` back None, so callers need not tell them apart.
    """

    @property
    def _hic_data(self) -> dict:
        return self._sensor_data or {}


class RainPointHicCurrentStationSensor(RainPointHic801wSensorBase):
    """The currently-watering station, as a closed-option ENUM sensor.

    ENUM rather than numeric: the device class makes the idle case a
    declared value ("none") instead of a magic zero, and a station number is
    not a quantity worth trending. The closed option list also means a `b0`
    outside 0 through 8 -- which the settled evidence has never shown but
    the shape check does not itself exclude -- yields no state rather than a
    fabricated new option string.
    """

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options: list[str] = ["none", "1", "2", "3", "4", "5", "6", "7", "8"]  # noqa: RUF012
    _attr_icon = "mdi:sprinkler"

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
    ) -> None:
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_current_station"
        self._attr_name = "Current Station"

    @property
    def native_value(self) -> str | None:
        """Return "none", the station number as a string, or None.

        None covers two distinct cases: a failed shape check, where
        current_station is None, and a current_station outside 0
        through 8, where the closed option list means no state rather than a
        new state string. RainPointHicStationWateringBinarySensor.is_on
        applies the same range guard to the same field.
        """
        value = self._hic_data.get("current_station")
        if value == 0:
            return "none"
        if isinstance(value, int) and 1 <= value <= 8:
            return str(value)
        return None


class RainPointHicRunDurationSensor(RainPointHic801wSensorBase):
    """The commanded length, in seconds, of the run as a whole.

    Not per station: the wire carries one aggregate STA_DURATION record
    rather than eight per-station records, so this is the run's total
    commanded length, not any one station's share of it.

    This is the one reading in the phase that takes SensorStateClass.
    MEASUREMENT (contrast RainPointHicProgramStationsSensor and its sibling,
    which deliberately take None). It is a real quantity sampled over time,
    and unlike RainPointZoneWaterUsageSensor's per-run total it is not being
    asked to accumulate across runs, so recording it into long-term
    statistics does not corrupt a meter the way a per-run total that resets
    mid-cycle would. A genuinely idle controller reads 0, a real reading
    (STA_DURATION genuinely reads 0 when idle), and a failed shape check
    reads no state at all, never a substituted 0.
    """

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_suggested_unit_of_measurement = UnitOfTime.MINUTES
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0
    _attr_icon = _ICON_DURATION

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
    ) -> None:
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_run_duration"
        self._attr_name = "Run Duration"

    @property
    def native_value(self) -> int | None:
        """Return the run's commanded length in seconds, or None when the frame did not parse."""
        return self._hic_data.get("run_duration_seconds")


class RainPointHicRunEndsAtSensor(RainPointHic801wSensorBase):
    """The wall-clock time the current run ends.

    Three facts make this entity correct, and each is a trap:

    STA_EVTIME is the run's END time, not its start. Every station in the
    reporter's 2026-08-10 sweep decodes to that frame's own log timestamp
    plus its 60 second duration, and decode_packed_timestamp's docstring
    already records the same meaning for the HTV213 and HTV210B families.
    Remaining run time is therefore this entity's value minus now, not this
    entity's value minus STA_DURATION.

    It is a packed wall clock, not epoch seconds, so a raw delta between two
    STA_EVTIME words is not a second delta. STA_DURATION alongside it *is*
    plain little-endian seconds. The two fields encode time in different
    ways and must never be arithmetic on each other's terms.

    The decoder's run_ends_at is a deliberately naive local wall-clock ISO
    string (aiorainpoint/_decoders.py's decode_packed_timestamp docstring), and Home
    Assistant raises ValueError on a naive datetime for a TIMESTAMP sensor
    (homeassistant/components/sensor/__init__.py:620-624). dt_util.as_local
    attaches Home Assistant's own configured timezone to a naive input
    rather than converting from UTC, which is exactly right for a
    device-reported local clock; datetime.astimezone() would attach the
    system timezone instead, which can differ from Home Assistant's
    configured one.

    The decoder already returns None for an idle controller and for
    the idle STA_EVTIME sentinel, so this entity never has to recognise the
    sentinel itself, and a 2020 timestamp in a TIMESTAMP entity would be
    wrong state rather than absent state. A run_ends_at that fails to parse
    (should the decoder's contract ever change) degrades to None rather than
    raising out of a state write.
    """

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:timer-sand-complete"

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
    ) -> None:
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_run_ends_at"
        self._attr_name = "Run Ends At"

    @property
    def native_value(self) -> datetime | None:
        """Return the run's end time as a tz-aware datetime, or None.

        None covers an idle controller, a failed shape check (both already
        collapsed to None by the decoder), and the defensive case of a
        run_ends_at string fromisoformat cannot parse, so this property never
        raises out of a state write.
        """
        value = self._hic_data.get("run_ends_at")
        if not value:
            return None
        try:
            naive = datetime.fromisoformat(value)
        except (TypeError, ValueError):
            _LOGGER.debug("HIC801W run_ends_at failed to parse: %r", value)
            return None
        return dt_util.as_local(naive)


class RainPointHicProgramStationsSensor(RainPointHic801wSensorBase):
    """Which stations the currently running program covers.

    STA_WATER_ZONES b1 is the bitmask of stations enrolled in the running
    program, bit 0 meaning station 1, established across 22 captures on two
    units. The second unit's evidence is what kills the master-valve
    confound: b1 takes five distinct values across its captures, including
    single-station masks (0x02, 0x04, 0x08) no master-valve flag could
    produce.

    The state is the station list rendered as a string, not a count with the
    list in an attribute: this answers "which stations" at a glance with no
    attribute drilling, and an attribute has no history graph and is
    second-class in automations. Two alternatives were rejected at context
    time: 16 binary sensors (registry rows only meaningful mid-program) and
    attributes only.

    No device_class and _attr_state_class is None: this state is a string,
    not a quantity, and long-term statistics over a station list are
    meaningless. Contrast RainPointHicRunDurationSensor, which does take
    MEASUREMENT, so the divergence between the two reads as deliberate
    rather than an oversight.

    b0 and b1 are consistent in all 22 captures, in the sense that bit
    b0 - 1 of b1 is set whenever a station is running, but this is
    deliberately not enforced anywhere: no frame in the corpus violates it,
    so rejecting on it would add a failure mode the evidence cannot justify.
    """

    _attr_state_class = None
    _attr_icon = "mdi:format-list-numbered"

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
    ) -> None:
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_program_stations"
        self._attr_name = "Program Stations"

    @property
    def native_value(self) -> str | None:
        """Return the enrolled stations as "1, 2, 3", "none", or None. See _render_station_list."""
        return _render_station_list(self._hic_data.get("program_stations"))


class RainPointHicProgramStationsCompletedSensor(RainPointHic801wSensorBase):
    """Which stations the currently running program has already completed.

    STA_WATER_ZONES b2 is the bitmask of stations already completed in the
    running program, bit 0 meaning station 1, established on the same
    22-capture corpus as RainPointHicProgramStationsSensor. See that class's
    docstring for the full reasoning behind the string state, the state-class
    divergence from RainPointHicRunDurationSensor, and the deliberately
    unenforced b0/b1 consistency note, none of which is repeated here.
    """

    _attr_state_class = None
    _attr_icon = "mdi:format-list-checks"

    def __init__(
        self,
        coordinator: RainPointCoordinator,
        sensor_key: str,
        sensor_info: dict,
        base_slug: str,
    ) -> None:
        super().__init__(coordinator, sensor_key, sensor_info, base_slug)
        self._attr_unique_id = f"rainpoint_{base_slug}_program_stations_completed"
        self._attr_name = "Program Stations Completed"

    @property
    def native_value(self) -> str | None:
        """Return the completed stations as "1, 2, 3", "none", or None. See _render_station_list."""
        return _render_station_list(self._hic_data.get("program_stations_completed"))
