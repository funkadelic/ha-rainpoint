import logging
import re
from collections.abc import Collection, Mapping, Set as AbstractSet
from typing import Any, Literal, NoReturn, cast

import voluptuous as vol
from aiorainpoint import RainPointClient, RainPointMqttClient, is_hand_written_model
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_RESTORED
from homeassistant.core import HomeAssistant, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, device_registry as dr, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .const import (
    CONF_GENERIC_CONTROL_ENABLED,
    CONF_GENERIC_ENTITIES_ENABLED,
    CONF_PUSH_ENABLED,
    CONF_TOKEN,
    DOMAIN,
    GENERIC_CONTROL_OVERRIDE_DISABLED,
    GENERIC_CONTROL_UNIQUE_ID_MARKER,
    GENERIC_UNIQUE_ID_MARKER,
    HUB_IDENTIFIER_PREFIX,
    HUB_UNIQUE_ID_PREFIX,
    LEFTOVER_ROW_DEBOUNCE_UPDATES,
    PUSH_CONNECTED_UNIQUE_ID_SUFFIX,
    PUSH_LAST_MESSAGE_UNIQUE_ID_SUFFIX,
    UNIQUE_ID_PREFIX,
)
from .coordinator import ORPHANED_KEY_DEBOUNCE_POLLS, SILENT_DATA_TYPE, first_hub_record, is_hub_record
from .device import build_hub_device_info, hub_display_name, shown_model, sub_device_display_name
from .entity import late_adders
from .repairs import (
    OrphanedEntitiesRecord,
    RainPointOrphanedEntityIssues,
    async_sync_push_hub_identity_issue,
    async_withdraw_entry_cards,
    async_withdraw_new_controls_cards,
)

_LOGGER = logging.getLogger(__name__)

_RELOAD_FAILED_MSG = "Failed to reload RainPoint integration"

_NOTIF_SUCCESS = ("RainPoint Reload Complete", "rainpoint_reload_success")
_NOTIF_PARTIAL = ("RainPoint Reload Partial", "rainpoint_reload_partial")
_NOTIF_FAILED = ("RainPoint Reload Failed", "rainpoint_reload_error")

_ReloadStatus = Literal["success", "partial", "failed"]
_RELOAD_STATUS_NOTIFS: dict[_ReloadStatus, tuple[str, str]] = {
    "success": _NOTIF_SUCCESS,
    "partial": _NOTIF_PARTIAL,
    "failed": _NOTIF_FAILED,
}

PLATFORMS: list[str] = ["sensor", "binary_sensor", "select", "valve", "number", "switch", "button", "update"]

# Hub identity is spelled {hid}_{mid} everywhere: hub entity unique ids as
# rainpoint_hub_{hid}_{mid}_{suffix}, the hub device identifier as
# hub_{hid}_{mid}, and the sub-device via_device tuple as the same identifier.
# Aliased from const.py rather than spelled again here: device.py and
# hub_entities.py (the writers) build from the same two constants, so this
# migration's matcher cannot silently drift from what the platforms actually
# write. tests/test_hub_identity.py pins the equality, in the same spirit as
# TestMigratableSuffixSet pins the suffix set below.
_HUB_UNIQUE_ID_PREFIX = HUB_UNIQUE_ID_PREFIX
_HUB_IDENTIFIER_PREFIX = HUB_IDENTIFIER_PREFIX

# A closed set, not a prefix-plus-remainder test. hid is shared by every hub in
# a home, so a two-hub home already holds two rows matching the hub unique-id
# prefix, and a rule of the form "migrate any remainder that does not already
# start with this hub's mid" would rewrite the sibling hub's
# {mid}_connectivity row into a row carrying a foreign mid segment, destroying
# that entity's identity and orphaning its recorder history. Exact membership
# cannot do that on any hub's pass. tests/test_hub_identity.py asserts this set
# equals the suffixes the platforms actually build, so it cannot drift.
_HUB_MIGRATABLE_SUFFIXES = frozenset(
    {
        "rssi",
        "device_id",
        "firmware",
        "firmware_update",
        "mac",
        "channel",
        "broadcast",
        PUSH_CONNECTED_UNIQUE_ID_SUFFIX,
        PUSH_LAST_MESSAGE_UNIQUE_ID_SUFFIX,
    }
)

# The per-outlet segment every outlet-scoped unique_id this integration writes
# carries: "_zone{n}" or "_station{n}", either at the end of the id or followed
# by a further segment ("_duration", "_water_used", "_run_duration", "_state",
# "_watering"). It is used in exactly one place, _build_leftover_row_pairs, and
# only ever to EXCLUDE a candidate. That direction is the whole of its safety: a
# zone produces its entities only once that zone reports, so a zone nobody has
# watered since the last restart is indistinguishable from one that is gone for
# good, and this is the one surface whose confirmation deletes recorder history
# permanently. It may never be used to bring a row into scope, and removal
# itself stays an exact (domain, unique_id) pair match with no string reasoning
# in it.
#
# Stations are here because the HIC family spells the same idea with a different
# word: its eight "_station{n}_watering" rows are built for a fixed fan-out from
# the catalog's portNumber and are skipped whole while the record reads silent,
# so a restart landing in that window leaves them registered with no entity
# behind them, which is precisely the shape this exclusion exists for. Nothing
# reachable today produces that combination, so this closes the hole before a
# payload-derived fan-out opens it rather than after.
_OUTLET_UNIQUE_ID_RE = re.compile(r"_(?:zone|station)\d+(?:_|$)")
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Legacy YAML setup - not used."""
    return True


def _resolve_hub_identity(coordinator) -> tuple[str | None, str | None, int | None, int | None]:
    """Resolve the first hub's deviceName/productKey/mid/hid for the MQTT client.

    Hub discovery already scans all configured homes; this just picks the first
    hub record the coordinator collected. The mid and hid are returned alongside
    the credential-fetch identity because the subscribeStatus envelope needs
    both, and the observer topic's deviceName is ephemeral, so the client must
    be told which hub opened its session at construction.

    That identity no longer bounds what the session reports for. Push frames do
    carry the mid, in a fixed slot confirmed by a 2026-08-25 capture, so the
    client routes each frame on the mid the frame names and one session serves
    every hub on the account. See aiorainpoint/_mqtt.py's _frame_mid.
    """
    hubs = (coordinator.data or {}).get("hubs", [])
    hub = first_hub_record(hubs)
    if hub is None:
        return None, None, None, None
    return hub.get("deviceName"), hub.get("productKey"), hub.get("mid"), hub.get("hid")


def _persist_tokens(hass: HomeAssistant, entry: ConfigEntry, client: RainPointClient) -> None:
    """Write the client's current token back to the config entry.

    The login endpoint is aggressively rate-limited: a single login succeeds,
    but repeated logins in quick succession escalate to a sustained HTTP 403
    block. Runtime re-logins rotate the in-memory token, so persisting it lets a
    later restart, reload, or setup retry reuse a valid token instead of logging
    in again. Only token fields change here, so this must not trigger a reload
    (async_reload_entry ignores data-only changes).
    """
    token_data = client.export_tokens()
    if not token_data.get(CONF_TOKEN):
        return
    if all(entry.data.get(key) == value for key, value in token_data.items()):
        return
    hass.config_entries.async_update_entry(entry, data={**entry.data, **token_data})


def _generic_row_removal_reason(unique_id, generic_enabled: bool, sensors: dict) -> str | None:
    """Return why this registry row should be removed, or None to keep it.

    The prefix-and-marker match is the second of the sweep's two independent
    scoping guards, so a row belonging to another integration is rejected
    here even if the config-entry-scoped lookup that produced it ever
    regressed.
    """
    if not isinstance(unique_id, str):
        return None
    if not unique_id.startswith(UNIQUE_ID_PREFIX) or GENERIC_UNIQUE_ID_MARKER not in unique_id:
        return None
    if not generic_enabled:
        return "generic entities are disabled"

    base_slug = unique_id[len(UNIQUE_ID_PREFIX) :].split(GENERIC_UNIQUE_ID_MARKER, 1)[0]
    model = (sensors.get(base_slug) or {}).get("model")
    # A base slug absent from the current sensor data resolves to no model,
    # which is not evidence that the model graduated. This falls out of
    # is_hand_written_model(None) being False on its own, but is stated here
    # so a later reader does not "fix" it into a removal.
    if not is_hand_written_model(model):
        return None
    return "the model now has a hand-written decoder"


def _generic_control_row_removal_reason(unique_id, control_enabled: bool, sensors: dict) -> str | None:
    """Return why this control-namespace registry row should be removed, or None to keep it.

    Shaped exactly like _generic_row_removal_reason, and scoped by the same
    prefix-and-marker guard -- a row belonging to another integration is
    rejected here even if the config-entry-scoped lookup that produced it
    ever regressed. A companion duration row matches the same guard: it
    carries the control marker too, so it is decided by this function
    alongside the control row it companions.

    Three removal conditions, in order: the control option is off, which
    removes every control-namespace row for this entry regardless of
    resolvability; the base slug's model is now in the hand-written set
    (graduation, mirroring the sensor branch's rule); and the base slug's
    model paired with its modelCode is in the committed override set, so a
    maintainer force-disabling a misrouted variant cannot leave its
    actuating entities behind even while the option stays on. A base slug
    absent from the current sensor data resolves to no model and no
    modelCode, which is not evidence of graduation or of an override, and
    keeps the row -- same reasoning the sensor branch already documents.
    """
    if not isinstance(unique_id, str):
        return None
    if not unique_id.startswith(UNIQUE_ID_PREFIX) or GENERIC_CONTROL_UNIQUE_ID_MARKER not in unique_id:
        return None
    if not control_enabled:
        return "generic control is disabled"

    base_slug = unique_id[len(UNIQUE_ID_PREFIX) :].split(GENERIC_CONTROL_UNIQUE_ID_MARKER, 1)[0]
    record = sensors.get(base_slug) or {}
    model = record.get("model")
    if is_hand_written_model(model):
        return "the model now has a hand-written decoder"

    # Deferred import: generic_control reaches sensor.py's RainPointSensorBase
    # transitively through generic_entities, so a top-level import here would
    # pull the whole sensor platform into this module's import graph.
    from .generic_control import _override_key

    if _override_key(model, record.get("model_code")) in GENERIC_CONTROL_OVERRIDE_DISABLED:
        return "generic control for this variant has been force-disabled by the maintainer"
    return None


def _fetch_registry_rows(
    get_registry, entries_for_config_entry, hass: HomeAssistant, entry: ConfigEntry, sweep: str
) -> tuple[Any | None, list]:
    """Return (registry, rows) for one config entry, or (None, []) if unreadable.

    Shared by both registry sweeps. The registry accessors are passed in
    rather than chosen here so each sweep keeps its own registry (entity vs
    device) and its own patch surface, while the guard around them exists
    once. Failure returns a registry of None, which every caller treats as
    "skip this sweep entirely", rather than raising into config-entry setup.
    That nullable first element is the part of the return type that matters:
    both callers branch on it.

    `sweep` names the caller in the failure log and does nothing else.
    """
    try:
        registry = get_registry(hass)
        return registry, list(entries_for_config_entry(registry, entry.entry_id))
    except Exception as exc:
        _LOGGER.debug("Registry lookup failed; skipping %s: %s", sweep, exc)
        return None, []


def _read_current_sensors(coordinator, consequence: str) -> dict:
    """Return the current poll's sensor records, or {} if they cannot be read.

    Shared by both registry sweeps, which degrade to {} to opposite effect.
    Nothing here implements that difference: `consequence` is a log-only
    label, and the divergence lives entirely in what each caller does with an
    empty mapping. In the generic sweep, each row-removal reason function
    returns its toggle-off reason before it ever looks at `sensors`, so the
    toggle-off path still removes every row; in the parenting sweep, the
    membership guard fails for every row, so nothing is cleared.
    """
    try:
        return (coordinator.data or {}).get("sensors", {}) if coordinator is not None else {}
    except Exception as exc:
        _LOGGER.debug("Coordinator data unreadable; %s: %s", consequence, exc)
        return {}


def _enumerated_keys_or_none(coordinator) -> frozenset[str] | None:
    """Return the keys the last device list enumerated, or None if unknown.

    The removal confirm's own reader, and the thing it must not be is a read of
    ``coordinator.data["sensors"]``. The question this guard asks is whether
    RainPoint still lists the addr whose rows are about to be deleted, which is
    exactly what the orphan counter counts, and ``sensors`` is a different fact:
    a device that has merely gone quiet leaves ``sensors`` for up to
    SILENT_DEBOUNCE_POLLS polls while still being enumerated. A guard reading
    ``sensors`` therefore reads a briefly quiet device as departed and clears
    the way to deleting a live device's rows and their recorder history. The
    coordinator's own docstring rules that conflation out for the counter; this
    is the same rule applied to the guard that has to agree with it.

    Everything uncertain answers None, which the caller turns into "remove
    nothing": a coordinator that is absent, that raises, that has no accessor at
    all, that has not yet carried a device list, or that answers with something
    other than a set of keys. An empty frozenset is a real observation of an
    enumeration with nothing in it and is not the same answer.
    """
    try:
        keys = coordinator.enumerated_sensor_keys() if coordinator is not None else None
    except Exception as exc:
        _LOGGER.debug("Could not read the enumeration while confirming a removal; removing nothing: %s", exc)
        return None
    return frozenset(keys) if isinstance(keys, (set, frozenset)) else None


def _read_current_hubs(coordinator) -> list | None:
    """Return the current poll's top-level hub records, or None if unreadable.

    Sibling of _read_current_sensors with one deliberate difference in the
    return type: None means only that the read raised, and nothing else. A poll
    that legitimately carried no hub records returns an empty list, which is a
    successful observation of zero candidates.

    That distinction matters. A getDeviceByHid
    response can omit a hub the previous poll listed, and the coordinator builds
    its hub list purely from that response, so a real install can poll an empty
    or hub-less list repeatedly. Collapsing that into None would make the
    residual re-key's caller treat every such poll as "could not look" and
    re-run a full two-registry sweep on every poll and every pushed frame,
    indefinitely, on exactly the installs that already hold a residual. Callers
    must test `is None`, never `not hubs`.

    A None coordinator raises into the same handler and gets the same verdict,
    so no separate None test is needed here.

    The shape is normalized here rather than at each consumer. Every caller
    reaches straight for hub.get(...), and is_hub_record is typed for a dict, so
    a record that is not one raises AttributeError inside the caller rather than
    inside this guard. That escapes the residual re-key, which documents that it
    never raises, and aborts config entry setup. The records come from cloud
    JSON that nothing validates on the way in, so their type is assumed rather
    than known. select.py already refuses a non-list hubs value for the same
    reason.
    """
    try:
        hubs = (coordinator.data or {}).get("hubs", []) or []
        if not isinstance(hubs, list):
            _LOGGER.debug("Coordinator hub records are not a list; treating this pass as zero candidates")
            return []
        return [hub for hub in hubs if isinstance(hub, dict)]
    except Exception as exc:
        _LOGGER.debug("Coordinator hub records unreadable; treating this pass as unable to look: %s", exc)
        return None


def _remove_stale_generic_entities(hass: HomeAssistant, entry: ConfigEntry, coordinator) -> None:
    """Remove generic-namespace registry rows that should no longer exist.

    Runs on every config-entry setup, not only on a toggle transition, so a
    row orphaned by a crash mid-toggle-off is cleaned on the next start.
    Covers two independently governed unique_id namespaces sharing one sweep:
    the read-only sensor namespace (CONF_GENERIC_ENTITIES_ENABLED) and the
    control namespace (CONF_GENERIC_CONTROL_ENABLED), the latter also
    covering its companion duration rows. When a namespace's own toggle is
    off, every row in that namespace for this entry is removed; when it is
    on, a row is removed only when its model has since gained a hand-written
    decoder (graduation) or -- control namespace only -- its (model,
    modelCode) variant is in the committed override list, so a graduated or
    force-disabled model can never keep a stale or actuating unverified
    entity beside its new trusted state. Neither toggle can reach the
    other's namespace: the control marker nests inside the sensor marker,
    so every row is dispatched to the control reason
    function first and only falls through to the sensor reason function when
    the control marker is absent -- reversing that order would let the
    sensor toggle govern control rows it was never supposed to touch.

    Scoped by two independent guards -- the config-entry-scoped registry
    lookup and a unique_id prefix-and-marker match -- so the sweep can never
    reach another config entry or another integration even if the prefix
    logic itself has a bug. There is no whole-registry scan.

    Synchronous on purpose: both registry helpers it uses are callbacks, so
    there is nothing to await and no suspension point at which a reload
    could interleave with a partially completed removal set. Never raises:
    the registry lookup (_fetch_registry_rows), the read of the coordinator's
    current sensors (_read_current_sensors), and each row's keep-or-remove
    decision and removal are guarded independently, so none of them can
    propagate out of config-entry setup.
    """
    generic_enabled = entry.options.get(CONF_GENERIC_ENTITIES_ENABLED, False)
    control_enabled = entry.options.get(CONF_GENERIC_CONTROL_ENABLED, False)

    # The new-controls notices go with the controls they announced. They are
    # persistent and nothing re-evaluates them, so leaving them would both
    # strand cards naming deleted entities and, because that notice dedupes
    # against the issue registry, suppress the fresh one a later re-enable
    # owes every device once the consent stamp is cleared. Ahead of the
    # entity-registry lookup because it reads and writes only the issue
    # registry, so an unreadable entity registry must not skip it too.
    if not control_enabled:
        async_withdraw_new_controls_cards(hass, entry.entry_id)

    registry, rows = _fetch_registry_rows(
        er.async_get, er.async_entries_for_config_entry, hass, entry, "the generic entity sweep"
    )
    if registry is None:
        return

    # Degrades to no sensors rather than aborting the sweep. This data only
    # feeds the graduation check on the toggle-on path, where an unresolvable
    # model already means "leave the row alone"; aborting instead would also
    # abandon the toggle-off path, which must remove every generic row and
    # needs none of this data to do it.
    sensors = _read_current_sensors(coordinator, "sweeping without graduation data")

    for row in rows:
        # The reason lookup reads the coordinator's sensor records, which come
        # from the RainPoint payload and are only assumed to be dicts. A row whose
        # record is malformed is skipped like any other unremovable row rather
        # than abandoning the rest of the sweep.
        try:
            unique_id = getattr(row, "unique_id", None)
            # Dispatch order matters: the control marker nests
            # inside the sensor marker, so a control-namespace unique_id also
            # contains the sensor marker substring. Testing for the control
            # marker first, and only falling through to the sensor reason
            # function when it is absent, is what keeps each option confined
            # to its own namespace -- reversed, the sensor toggle could delete
            # or spare control rows it was never supposed to touch.
            if isinstance(unique_id, str) and GENERIC_CONTROL_UNIQUE_ID_MARKER in unique_id:
                reason = _generic_control_row_removal_reason(unique_id, control_enabled, sensors)
            else:
                reason = _generic_row_removal_reason(unique_id, generic_enabled, sensors)
        except Exception as exc:
            _LOGGER.debug("Could not decide on generic entity row %s: %s", getattr(row, "entity_id", None), exc)
            continue
        if reason is None:
            continue
        try:
            registry.async_remove(row.entity_id)
            _LOGGER.debug("Removed stale generic entity %s: %s", row.entity_id, reason)
        except Exception as exc:
            _LOGGER.debug("Failed to remove stale generic entity %s: %s", row.entity_id, exc)


# The unique_id suffixes the withdrawn HIC control-encoding probe gave its two
# buttons. The probe was an opt-in diagnostic that only ever shipped in
# prerelease builds, and station control replaced it, but a tester who turned
# it on still has its rows persisted in the entity registry, where they would
# sit unavailable forever with nothing left to create them.
_WITHDRAWN_PROBE_SUFFIXES = ("_probe_rain_delay", "_probe_station")

# The store the probe parked its recorded runs in, so removing the feature
# removes its file rather than leaving one behind under .storage.
_WITHDRAWN_PROBE_STORE_KEY = f"{DOMAIN}.hic_control_probe"
_WITHDRAWN_PROBE_STORE_VERSION = 1


def _remove_withdrawn_probe_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove the registry rows left behind by the withdrawn HIC probe buttons.

    This is a one-way cleanup of a feature that no longer exists, not a
    debounced judgement about a device that may come back, which is why it
    does not go through the Repairs flow that governs every other removal in
    this integration. Nothing can recreate these rows: the platform that made
    them is deleted, so there is no state in which keeping one is right and no
    user decision left to ask for.

    Scoped exactly as narrowly as the generic sweep beside it: the rows come
    from the config-entry-scoped registry lookup, and each is matched on this
    integration's own unique_id prefix plus one of two literal suffixes, so it
    can reach neither another config entry nor another integration.

    Synchronous and non-raising for the same reasons the generic sweep is:
    the registry helper is a callback with nothing to await, and every step is
    guarded independently so a registry problem degrades to leaving a row in
    place rather than aborting config-entry setup.
    """
    registry, rows = _fetch_registry_rows(
        er.async_get, er.async_entries_for_config_entry, hass, entry, "the withdrawn probe sweep"
    )
    if registry is None:
        return

    for row in rows:
        unique_id = getattr(row, "unique_id", None)
        if not isinstance(unique_id, str) or not unique_id.startswith(UNIQUE_ID_PREFIX):
            continue
        if not unique_id.endswith(_WITHDRAWN_PROBE_SUFFIXES):
            continue
        try:
            registry.async_remove(row.entity_id)
            _LOGGER.debug("Removed withdrawn HIC probe entity %s", row.entity_id)
        except Exception as exc:
            _LOGGER.debug("Failed to remove withdrawn HIC probe entity %s: %s", row.entity_id, exc)


async def _async_remove_withdrawn_probe_store(hass: HomeAssistant) -> None:
    """Delete the withdrawn probe's saved runs, if a tester ever produced any.

    Never raises: this is housekeeping for a feature that is gone, and a store
    that will not delete is not worth failing a setup over. The file is
    account-wide rather than entry-scoped, matching how the probe wrote it.
    """
    try:
        await Store(hass, _WITHDRAWN_PROBE_STORE_VERSION, _WITHDRAWN_PROBE_STORE_KEY).async_remove()
    except Exception as exc:
        _LOGGER.debug("Could not remove the withdrawn HIC probe store: %s", type(exc).__name__)


def _domain_sensor_key(row) -> str | None:
    """Return the row's DOMAIN-scoped identifier value, or None.

    None covers both a row carrying no DOMAIN identifier and a row whose
    identifiers value is not a collection of 2-tuples, so the malformed case
    has one named home rather than reaching the caller's broad guard.
    """
    for identifier in row.identifiers:
        if isinstance(identifier, tuple) and len(identifier) == 2 and identifier[0] == DOMAIN:
            return identifier[1]
    return None


def _reconcile_sub_device_parents(hass: HomeAssistant, entry: ConfigEntry, coordinator) -> None:
    """Clear a stale via_device_id on an already-registered sub-device.

    Exists because dropping a DeviceInfo's via_device key cannot, on its own,
    correct a device that is already in the registry: Home Assistant resolves
    both an omitted via_device and an explicit via_device=None to UNDEFINED
    when building a DeviceInfo, and its own device-update path skips every
    UNDEFINED value. A registry row that already carries a via_device_id
    therefore keeps it forever unless something writes an explicit None over
    it -- only DeviceRegistry.async_update_device, called through the object
    dr.async_get(hass) returns, with via_device_id passed as None explicitly,
    does that.

    Only the clearing direction is swept here, and the opposite direction is
    repaired on a narrower schedule than this once claimed. A device that
    should gain a link it does not have is handled by the ordinary DeviceInfo
    path, because a real tuple value is not UNDEFINED, but Home Assistant
    writes a DeviceInfo only while adding an entity. So the gaining direction
    lands at first registration or after a reload, not on any sweep: when
    _reconcile_sub_device_parents_on_updates calls this from its listener,
    there is no platform setup following it to repair anything. Nothing here
    ever writes a via_device_id other than None.

    Idempotent, and run on every setup plus, through that listener, on an
    update that surfaces a new sensor key. It re-evaluates every time rather
    than running once at a boundary, and it has to: a later cloud re-key can
    mis-parent a device again, so this sweep must self-heal. Hub identity is
    the opposite case and is handled by async_migrate_entry instead, because
    nothing upstream has any say in this integration's id scheme, so it can
    only be wrong once.

    Scoped to devices present in the current poll on purpose. A registry row
    whose sensor key the current poll does not mention is left alone rather
    than swept: widening this to every registry row regardless of the
    current poll would treat a device absent for a single poll as
    parentless, deciding by side effect a question this phase deliberately
    leaves open. This scope also makes a hub device row unreachable without
    any explicit exclusion: a hub's identifier carries no addr segment and is
    therefore never a sensor key, so the lookup below simply never finds it.

    Synchronous and never raises, for the same reasons
    _remove_stale_generic_entities is, and through the same two shared
    guards: the registry fetch (_fetch_registry_rows), the coordinator data
    read (_read_current_sensors), and each row's decision are guarded
    independently, so a registry or payload problem can never abort
    config-entry setup or leave the remaining rows unswept.
    """
    registry, rows = _fetch_registry_rows(
        dr.async_get, dr.async_entries_for_config_entry, hass, entry, "the sub-device parenting reconcile"
    )
    if registry is None:
        return

    # Degrades to no sensors rather than aborting the sweep. This is the
    # opposite degradation direction from the generic-entity sweep: there,
    # empty data must still let the toggle-off path remove rows; here, the
    # only mutation available is destructive, so empty data must mean "clear
    # nothing".
    sensors = _read_current_sensors(coordinator, "clearing nothing this setup")

    for row in rows:
        try:
            via_device_id = getattr(row, "via_device_id", None)
            if not via_device_id:
                # Nothing to clear means no call, which is what makes a
                # repeat sweep a genuine no-op rather than a no-op-shaped
                # rewrite.
                continue

            candidate_key = _domain_sensor_key(row)
            if candidate_key is None:
                continue

            if candidate_key not in sensors:
                # Not in this poll: deliberately leave it alone, so a device
                # absent for a single poll is never treated as parentless.
                continue
            record = sensors[candidate_key]

            # The record shape is only assumed, not guaranteed: it is built
            # from a cloud payload. A non-dict is a payload problem, and
            # skipping it here says so, rather than letting an AttributeError
            # reach the guard below and be logged as a reconcile failure. Same
            # defensive filter sensor.py and valve.py already apply.
            if not isinstance(record, dict) or record.get("hub_paired", True):
                continue

            registry.async_update_device(row.id, via_device_id=None)
            _LOGGER.debug("Cleared stale via_device_id on device %s (sensor key %s)", row.id, candidate_key)
        except Exception as exc:
            _LOGGER.debug("Could not reconcile device registry row %s: %s", getattr(row, "id", None), exc)
            continue


def _register_hub_devices(hass: HomeAssistant, entry: ConfigEntry, coordinator) -> None:
    """Register every real hub's device row ahead of the platforms. Never raises."""
    for hub in _read_current_hubs(coordinator) or []:
        try:
            if is_hub_record(hub):
                info = build_hub_device_info(hub)
                # DeviceInfo became a dataclass whose dict-style unpacking is deprecated; older releases return a dict.
                fields = info.as_dict() if hasattr(info, "as_dict") else info
                dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, **fields)
        except Exception as exc:
            # Type only: the hub's device info carries its MAC, which an error message could echo.
            _LOGGER.warning(
                "Could not register a hub device row, so its sub-devices stay unlinked until the next setup: %s",
                type(exc).__name__,
            )


def _reconcile_sub_device_parents_on_updates(hass: HomeAssistant, entry: ConfigEntry, coordinator) -> None:
    """Run the parenting reconcile now, then again on every coordinator update.

    A setup-time sweep alone cannot reach the device this whole path exists
    for. The Bluetooth-only sub-device reports no status at all, so it is a
    silent device: _build_silent_subdevice returns None until the addr has
    been omitted for SILENT_DEBOUNCE_POLLS consecutive polls, which means its
    sensor key is not in coordinator.data["sensors"] on the first refresh.
    The sweep's scope guard reads that as "not in this poll, leave it alone",
    and nothing sweeps again, so the stale via_device_id survives forever.
    The DeviceInfo half cannot rescue it either: the entity the late-add
    listener creates several polls later omits via_device, and an omitted
    via_device is UNDEFINED, which Home Assistant's device-update path skips.

    Re-running on coordinator updates is the same mechanism, and the same
    reason, as the late entity adders in sensor.py, valve.py and number.py:
    anything that depends on a device appearing after the first poll needs a
    listener, because setup runs exactly once.

    The listener sweeps only when a sensor key has appeared that was not
    there at the previous sweep, and this narrowing is deliberate. The sweep's
    only mutation is destructive and irreversible within the session: Home
    Assistant writes a DeviceInfo's via_device only while adding an entity, so
    a link cleared for a device whose entities already exist stays cleared
    until a reload, no matter what later polls report. The verdict driving the
    clear, is_hub_record, reads identity fields straight off the cloud
    response, so a single degraded response that blanks did, mac, productKey
    and model on a real hub is indistinguishable from the Bluetooth wrapper
    record. Sweeping on every update would let any one such response
    permanently unparent a genuine sub-device. A newly surfaced key is the
    only case this listener exists to serve, and restricting to it keeps the
    exposure close to the setup-only sweep's while still reaching the silent
    device. It also keeps the sweep off the hub-connectivity push path
    entirely, which never changes sensors at all.

    What this deliberately does not do is correct a device whose parenting
    changes while it is already present and unchanged in the poll. That is the
    same case the setup-only design left to the next reload, and settling it
    is the removal counterpart tracked separately, not this listener's job.

    Within a sweep there is no throttling and no memo: a row with no
    via_device_id short-circuits before any registry write, so a repeat sweep
    over settled devices makes no calls at all, and the clearing write cannot
    re-arm itself, because the row it clears reads back cleared.
    """
    _reconcile_sub_device_parents(hass, entry, coordinator)
    # Seeded from the same snapshot the sweep above just acted on, so the
    # first update cannot re-present an already-swept key as new.
    swept_keys = set(_read_current_sensors(coordinator, "seeding an empty swept-key set").keys())

    @callback
    def _on_coordinator_update() -> None:
        """Re-sweep only when this update surfaced a sensor key the last one did not."""
        nonlocal swept_keys
        current_keys = set(_read_current_sensors(coordinator, "treating this update as surfacing nothing").keys())
        if current_keys - swept_keys:
            _reconcile_sub_device_parents(hass, entry, coordinator)
        # Assigned on every update, not only on a sweep, so a key that
        # disappears and returns counts as newly surfaced again.
        swept_keys = current_keys

    entry.async_on_unload(coordinator.async_add_listener(_on_coordinator_update))


def _reported_device_fields(key: str, sensors: Mapping, hub_records: Mapping) -> dict[str, Any]:
    """Return the registry fields the current poll reports for one device row's key.

    One resolver for both row shapes, because the identifier is what says
    which shape a row is: a hub row's key carries the hub prefix and resolves
    against the hub records, and anything else is a sub-device key and
    resolves against the poll's sensor records.

    An empty mapping covers every way the poll can fail to describe a row, and
    the caller treats them alike: an old-shape hub row, whose (hid, None) pair
    matches no hub; a key the current poll does not mention; and a record that
    is not a dict, which is a payload problem rather than a row of Nones. A
    field the record simply does not carry arrives as None and is dropped by
    the caller's own truthiness test, in the same place a stale value is.

    The names are composed by device.py's own composers rather than read off a
    field, because neither shape's name is a cloud field on its own: a hub
    falls back to a fixed string and a sub-device to its model and address,
    and the cloud names a sub-device only when its owner did. Composing them
    here a second time would drift from what the DeviceInfo wrote, and this
    sweep compares against exactly that.

    A sub-device record with no address contributes its version and no name.
    That record cannot have built an entity in the first place, so the case is
    unreachable rather than merely rare, but resolving the name is the only
    read here that can raise on a partial record and the version has no reason
    to be lost with it.
    """
    hub_identity = _hub_identity(key)
    if hub_identity is not None:
        hub = hub_records.get((hub_identity[0], str(hub_identity[1])))
        if hub is None:
            return {}
        return {"sw_version": hub.get("softVer"), "name": hub_display_name(hub)}
    record = sensors.get(key)
    if not isinstance(record, dict):
        return {}
    model, model_id = shown_model(record)
    fields: dict[str, Any] = {"sw_version": record.get("firmware_version"), "model": model, "model_id": model_id}
    if record.get("addr") is not None:
        fields["name"] = sub_device_display_name(record)
    return fields


def _carries_stale_serial(key: str, row) -> bool:
    """True when the row's serial is one an older release wrote and none is written now.

    The cloud has no manufacturer serial. Hubs used to get their MAC there and
    sub-devices their {mid}_{addr} key; only those exact values are cleared,
    so a serial another integration put on a shared row is left alone.
    """
    serial = getattr(row, "serial_number", None)
    if not serial:
        return False
    if key.startswith(HUB_IDENTIFIER_PREFIX):
        return any(
            kind == dr.CONNECTION_NETWORK_MAC and value == str(serial).lower() for kind, value in getattr(row, "connections", ())
        )
    return key.split("_", 1)[-1] == serial


def _refresh_device_registry_fields(hass: HomeAssistant, entry: ConfigEntry, coordinator) -> None:
    """Write the firmware version, name and model the cloud now reports onto the device row.

    A DeviceInfo is read once, while an entity is being added, and never
    again: nothing in Home Assistant re-reads the property, so making it
    return a live value (which is what fixed the Firmware Version sensor and
    the RF channel select) does not reach the device page at all. Only
    DeviceRegistry.async_update_device writes these fields after registration.
    Without this, a hub that upgrades its firmware keeps the pre-upgrade
    version on its device page until the config entry is reloaded, while the
    update entity and the Firmware Version sensor beside it both move, so the
    same install shows two versions at once and the stale one is the headline.

    sw_version and name are swept, plus a sub-device's model and model_id, which
    follow the cloud's retail name. hw_version is not swept. A serial number an
    older release wrote is cleared.

    Writing name does not overwrite an owner who renamed the device in Home
    Assistant, and that is Home Assistant's arbitration rather than a check
    here: a rename in the UI sets name_by_user, which is a separate field on
    the row, and every surface that displays a device reads name_by_user or
    name in that order. So the integration owns name, the owner owns
    name_by_user, and refreshing the first leaves the second exactly where its
    owner put it. That is what the entry tracking this had left open as a
    decision about whose name wins; Home Assistant had already made it.

    Writes only a truthy version that differs from the row's. A poll that omits
    the field and a payload the coordinator could not read both yield nothing
    here, so the sweep never blanks a version it cannot currently see: the last
    known version on the page is better than an empty field, and the update
    entity is the surface that speaks to availability. That also makes a repeat
    sweep over settled devices a genuine no-op, with no registry call at all.

    A silent sub-device is refreshed like any other, and that is deliberate
    rather than incidental. _build_silent_subdevice builds its placeholder
    through the same _build_sensor_entry a live decode uses, so the record
    carries the firmware_version the cloud listed even though the device has
    reported no status; the version comes from the device list, which is a
    different fact from whether the device is talking.

    Synchronous and never raises, like the sweeps beside it, and guarded the
    same way: the registry fetch, each coordinator read, and each row's
    decision are independent, so one bad row cannot abort config-entry setup
    or leave the rest unswept.
    """
    registry, rows = _fetch_registry_rows(
        dr.async_get, dr.async_entries_for_config_entry, hass, entry, "the device firmware refresh"
    )
    if registry is None:
        return

    sensors = _read_current_sensors(coordinator, "refreshing no sub-device firmware this pass")
    # Keyed by (hid, mid) and filtered through is_hub_record, which is the same
    # pair and the same filter the residual re-key resolves hub identity with.
    # mid alone is not an identity here: a config entry can carry several hids,
    # and the top-level list also holds records that are not hubs at all, so a
    # single-key map can hand one row the version that belongs to another.
    #
    # None means the read raised, and an unreadable hub list must refresh
    # nothing rather than blank anything; the empty list it degrades to says
    # "no hub versions to compare against", which is the same outcome.
    hubs = _read_current_hubs(coordinator) or []
    hub_records = {(str(hub.get("hid")), str(hub.get("mid"))): hub for hub in hubs if is_hub_record(hub)}

    for row in rows:
        try:
            key = _domain_sensor_key(row)
            if key is None:
                continue

            # Truthiness rather than "is not None" on purpose, and it is the
            # same gate both fields already needed: a poll that omits a field
            # and a payload the coordinator could not read both arrive here as
            # a false value, and neither may blank a row. model_id is the exception:
            # it comes only from a readable record, and None there clears a retail name the cloud dropped.
            changed = {
                field: value
                for field, value in _reported_device_fields(key, sensors, hub_records).items()
                if (value or field == "model_id") and value != getattr(row, field, None)
            }
            if _carries_stale_serial(key, row):
                changed["serial_number"] = None
            if not changed:
                continue

            registry.async_update_device(row.id, **changed)
            # The field names are this integration's own and the row id is
            # Home Assistant's; neither is a cloud-supplied value, and the
            # values themselves stay out of the line for that reason.
            _LOGGER.debug("Refreshed %s on device row %s", ", ".join(sorted(changed)), row.id)
        except Exception as exc:
            _LOGGER.debug("Could not refresh device registry row %s: %s", getattr(row, "id", None), exc)
            continue


def _refresh_device_registry_fields_on_updates(hass: HomeAssistant, entry: ConfigEntry, coordinator) -> None:
    """Run the registry refresh now, then again on every coordinator update.

    Every update rather than a narrowed subset, unlike the parenting sweep
    next door: that one narrows because its only write is destructive and
    irreversible within the session, while this one writes each field straight
    off the record it just read and rewrites it the moment the record says
    something else. An upgrade also lands mid-session by definition, since it
    is the running install that installs it, and so does a rename in the
    RainPoint app, so a sweep that waited for a new sensor key would never see
    either case it exists for.
    """
    _refresh_device_registry_fields(hass, entry, coordinator)

    @callback
    def _on_coordinator_update() -> None:
        """Re-sweep on every update; a settled device makes no registry call."""
        _refresh_device_registry_fields(hass, entry, coordinator)

    entry.async_on_unload(coordinator.async_add_listener(_on_coordinator_update))


def _read_aged_out_keys(coordinator) -> frozenset[str]:
    """Return the sensor keys the coordinator says have aged out, or an empty set.

    Sibling of _read_current_sensors and degrades the same way: an unreadable
    coordinator means this update offers nothing for removal, which is the
    safe direction for a surface whose only outcome is a deletion offer.

    The guard is not decorative. Coordinator stand-ins are common on this
    path, and one that predates the accessor or answers with something that
    is not iterable raises here rather than at some later, less obvious point.
    """
    try:
        return frozenset(coordinator.aged_out_sensor_keys()) if coordinator is not None else frozenset()
    except Exception as exc:
        _LOGGER.debug("Aged-out sensor keys unreadable; offering nothing for removal this update: %s", exc)
        return frozenset()


def _row_is_unbacked(hass: HomeAssistant, entity_id: str) -> bool:
    """Return True only when nothing alive is behind this registry row.

    Home Assistant writes ATTR_RESTORED onto the state of a registry row that
    no live entity object holds, in two places: once at start, from the entity
    registry's own restore pass, and again whenever an entity leaves the state
    machine while its registry row survives, through that row's
    write_unavailable_state. So the marker is correct after a config entry
    reload and not only after a restart, which is what makes it usable inside a
    running session rather than only on the poll after a start.

    Read fail-safe, deliberately. An absent state, an unreadable state machine,
    an attributes value that is not a mapping and a truthy value that is not
    the boolean True all answer False, which is "not a candidate". The only
    thing downstream of a True here is an offer to delete a row and the
    recorder history behind it, so every uncertainty has to resolve towards
    leaving the row alone.

    The identity comparison rather than a truthiness test is the other half of
    that: an attributes mapping standing in for a real state can answer a
    MagicMock for any key, and a truthiness test would read every row in such
    a harness as dead.
    """
    try:
        state = hass.states.get(entity_id)
    except Exception as exc:
        _LOGGER.debug("State machine unreadable for %s; treating that row as backed: %s", entity_id, exc)
        return False
    if state is None:
        return False
    attributes = getattr(state, "attributes", None)
    if not isinstance(attributes, Mapping):
        return False
    return attributes.get(ATTR_RESTORED) is True


def _ledger_pairs_by_key(adders) -> dict[str, set[tuple[str, str]]]:
    """Return the (domain, unique_id) pairs this session's adders recorded, by key.

    The same pair vocabulary _resolve_doomed_rows builds, indexed by sensor key
    rather than resolved for one, because the leftover derivation has to answer
    "is this row one an adder emitted" for every row it walks.

    Each adder is read behind its own guard, exactly as _resolve_doomed_rows
    does, so one malformed adder cannot abort the scan for the others. An adder
    that could not be read contributes no pairs, which errs towards a row
    looking unrecorded; the liveness gate is what keeps that from mattering,
    since a row an adder really did emit is held by a live entity object.
    """
    pairs: dict[str, set[tuple[str, str]]] = {}
    for adder in adders:
        try:
            domain = adder.domain
            ledger = adder.ledger
            # The ledger is a class, not a mapping: keys() is its own named
            # accessor and there is nothing to iterate directly.
            for key in ledger.keys():  # noqa: SIM118
                pairs.setdefault(key, set()).update((domain, unique_id) for unique_id in ledger.unique_ids_for(key))
        except Exception as exc:
            _LOGGER.debug("Skipping an unreadable late adder while indexing the emitted pairs: %s", exc)
    return pairs


def _resolve_device_names(device_rows) -> dict[str, str]:
    """Return each device row's Home Assistant name, by its DOMAIN identifier.

    These are the names a leftover-entities card's Device and Hub bullets
    render, and they are resolved here, from the same device rows the leftover
    derivation already walks, rather than inside repairs.py. That module holds
    no knowledge of Home Assistant's registries and is testable as plain data
    only because nothing here ever gives it any.

    Keyed by whatever DOMAIN identifier a row carries, which is a sensor key
    for a sub-device row and a hub identifier for a hub row. Both are wanted:
    a hub has its own row on the same config entry, so this one pass names the
    device and its hub together, and the record builder looks each up by the
    key shape it needs.

    The fallback order is two deep and stops here: name_by_user is set only
    once the owner renames the device, and name is always present -- stamped
    by build_sub_device_info for every sub-device row this integration writes
    and by the hub entity's own device_info for every hub row, both of which
    fall back to a literal rather than leaving it unset. A key this function
    has nothing for is simply absent
    from the returned mapping, and the caller falls further, to the record's
    own cloud name, which this function never reads.

    A key resolved through _domain_sensor_key rather than through the row's
    own identifiers tuple directly, so a device name can never attach to the
    wrong sensor key: this is the same round trip every other sweep on this
    surface performs, and a second spelling of it here would only be
    somewhere for the two to drift apart. A row whose DOMAIN identifier
    cannot be read at all -- the one shape that raises rather than answering
    None -- is skipped rather than aborting the resolution for the rest.
    """
    names: dict[str, str] = {}
    for row in device_rows:
        try:
            key = _domain_sensor_key(row)
            if not key:
                continue
            name = getattr(row, "name_by_user", None) or getattr(row, "name", None)
            if name:
                names[key] = name
        except Exception as exc:
            _LOGGER.debug("Could not resolve a device name for row %s: %s", getattr(row, "id", None), exc)
    return names


def _hub_name_for_sensor_key(sensor_key: str, device_names: Mapping) -> str | None:
    """Return the Home Assistant name of the hub a sensor key hangs off, or None.

    A sensor key is {hid}_{mid}_{addr} and its hub's device row carries
    HUB_IDENTIFIER_PREFIX + "{hid}_{mid}", so the hub is reachable from the key
    alone. That is what lets a card's Hub bullet render the name its owner gave
    the hub without a second registry walk: the hub has its own row on the same
    config entry, so _resolve_device_names has already named it from the rows
    the sweep fetched once.

    A key that is not three non-empty segments yields None rather than a
    part-built identifier, and so does a key whose hub has no row of that
    shape, which is what a hub row still carrying the pre-migration hub_{hid}
    identifier looks like. Either way the caller falls back to the cloud's own
    hub name, so a hub that cannot be resolved is named rather than blank.
    """
    parts = sensor_key.split("_")
    if len(parts) != 3 or not all(parts):
        return None
    return device_names.get(f"{_HUB_IDENTIFIER_PREFIX}{parts[0]}_{parts[1]}")


def _build_leftover_row_pairs(
    hass: HomeAssistant,
    entry: ConfigEntry,
    entry_store: dict,
    candidate_keys,
    device_rows,
    entity_ids: dict | None = None,
) -> dict[str, frozenset[tuple[str, str]]] | None:
    """Return the dead rows sitting on the named keys' devices, or None if unread.

    The registry-derived half of this surface, and the only derivation that can
    see a row no ledger holds. _build_orphaned_entity_records reaches a row
    through the ledgers of a key that has left the enumeration; this reaches a
    row through the device registry, which is what makes it the only one that
    can name a row left behind by an entity class since deleted from the code.

    ``candidate_keys`` is the caller's, and it is what decides which shape's
    question this is answering. The still-present shape passes the keys in the
    current poll and gets the dead rows on a device the account still lists.
    The departed-key shape passes the aged-out keys and gets the rows its own
    ledgers cannot name, which it then offers alongside them. The scan is one
    scan either way: only the key set differs, and the per-row gates are the
    same gates.

    Scope rule, stated as a prohibition rather than a description: a registry
    row reaches a sensor key only through its device row's DOMAIN identifier,
    never through its own unique_id, and only for a key some adder recorded
    this session. A row on a device row whose identifier resolves to something
    no ledger holds -- an old-shape device row, a foreign row -- fails the
    candidate-key test and stays unreachable from the card and from the fix
    flow, on both shapes.

    The gates that decide a single row live in _leftover_pair_for_row, which
    this calls once per row that resolved to a candidate key. What stays here
    is the registry-wide part: resolving rows to keys and collecting what
    survives.

    Every read is guarded per row, so one malformed row cannot abort the scan,
    and an unreadable registry returns None rather than raising: this runs
    inside a coordinator listener, and offering nothing is the safe degradation
    for a surface whose only outcome is a deletion offer.

    None and an empty mapping are two different answers and the caller acts on
    the difference. An empty mapping is a verdict: every row was looked at and
    none of them qualifies, which retires the windows of any pair that used to.
    None is the absence of a verdict, and retiring a window on it would let one
    unreadable poll cost every pending row the whole time it had served.

    ``device_rows`` is supplied by the caller rather than fetched here, so a
    caller resolving device names for the same pass (_sync_orphaned_entity_issues)
    reads the device registry once rather than once per consumer. An
    unreadable device registry degrades to an empty ``device_rows`` list,
    which yields no candidate device row and therefore no leftover pair --
    the same degradation this function produced when it fetched its own copy.
    The entity-registry fetch stays here: nothing else on this pass needs it.

    ``entity_ids`` is an optional dict the caller owns and this fills in place,
    mapping each offered pair to the entity id its registry row currently
    carries, so the card can name the rows it is offering. It is display only
    and it is deliberately optional: the update path, which raises the card,
    passes one, and the confirm path, which does the removing, passes nothing
    and never sees an entity id at all. The pair set is the removal scope on
    both paths, and it is unchanged by whether a caller asked for the names.
    """
    named_entity_ids = entity_ids if entity_ids is not None else {}
    entity_registry, entity_rows = _fetch_registry_rows(
        er.async_get, er.async_entries_for_config_entry, hass, entry, "the leftover entity scan's registry read"
    )
    if entity_registry is None:
        # None rather than {}, and the distinction is the caller's whole
        # decision: {} is "every row was looked at and none qualifies", which
        # retires a pair's window, while None is "no row was looked at", which
        # must leave every window standing.
        return None

    ledger_pairs = _ledger_pairs_by_key(late_adders(entry_store))
    declared_domains = _declared_adder_domains(entry_store)
    # A key has to be in this session's ledgers as well as in the set the
    # caller named. That intersection is what keeps an old-shape or foreign
    # device row out, and it is the half that does not vary by shape: the
    # caller's set decides which devices are being asked about, and the
    # ledgers decide which of them this integration owns entities for.
    candidate_keys = set(ledger_pairs) & set(candidate_keys)
    if not candidate_keys:
        return {}

    key_by_device_id: dict[Any, str] = {}
    for row in device_rows:
        try:
            candidate_key = _domain_sensor_key(row)
            if candidate_key in candidate_keys:
                key_by_device_id[row.id] = cast(str, candidate_key)
        except Exception as exc:
            _LOGGER.debug("Could not read identifiers on device row %s: %s", getattr(row, "id", None), exc)

    leftovers: dict[str, set[tuple[str, str]]] = {}
    for row in entity_rows:
        try:
            sensor_key = key_by_device_id.get(getattr(row, "device_id", None))
            if sensor_key is None:
                continue
            offered = _leftover_pair_for_row(hass, row, ledger_pairs.get(sensor_key, frozenset()), declared_domains)
            if offered is None:
                continue
            pair, entity_id = offered
            leftovers.setdefault(sensor_key, set()).add(pair)
            # Recorded only for a pair that passed every gate, so the names the
            # card renders and the pairs Submit acts on come from one and the
            # same decision. A pair is unique across the entity registry, so
            # this needs no per-key nesting.
            named_entity_ids[pair] = entity_id
        except Exception as exc:
            _LOGGER.debug("Could not decide on entity registry row %s: %s", getattr(row, "entity_id", None), exc)

    return {sensor_key: frozenset(pairs) for sensor_key, pairs in leftovers.items()}


def _declared_adder_domains(entry_store: dict) -> frozenset[str]:
    """Return the entity domains this session's platforms actually set up.

    Every platform registers its late adder from inside its own
    async_setup_entry, so an adder for a domain exists if and only if that
    platform started. A platform that raised during setup, or that Home
    Assistant has not forwarded yet, leaves no adder and therefore no domain
    here.

    That distinction is the whole point. Its registry rows survive the failure,
    nothing alive holds them, so Home Assistant marks their states restored and
    they read exactly like rows whose reading has gone away for good. They are
    not: reloading brings them back, while the recorder history behind them
    does not come back from a confirmed removal.
    """
    domains = set()
    for adder in late_adders(entry_store):
        try:
            domain = getattr(adder, "domain", None)
            if isinstance(domain, str) and domain:
                domains.add(domain)
        except Exception as exc:
            _LOGGER.debug("Skipping an unreadable late adder while reading the declared domains: %s", exc)
    return frozenset(domains)


def _leftover_pair_for_row(hass: HomeAssistant, row, key_ledger_pairs, declared_domains) -> tuple[tuple[str, str], str] | None:
    """Return one row's ``(pair, entity_id)`` if it may be offered, else None.

    Every gate that decides a single registry row, in one place, so the scan
    around it is left with the part that is about the registry as a whole:
    resolving a row to a sensor key and collecting what survives. The caller
    has already established that this row sits on a device row whose identifier
    resolves to a candidate key, and passes that key's ledger pairs in; nothing
    here reaches back for anything else.

    Six prohibitions, in the order they are cheapest to answer. A row whose
    domain no adder declared is never offered, because the platform that would
    hold it alive never started this session and its rows are restored-marked
    for that reason rather than because anything is gone. A row the user
    has disabled is never offered. A row in the generic unique_id namespace is
    never offered, because _remove_stale_generic_entities owns that namespace
    and governs it by its own toggles. A row whose pair the session's adders
    already recorded is never offered, because that row belongs to the
    departed-key shape. A zone or station row is never offered, for the reason
    _OUTLET_UNIQUE_ID_RE carries. And a row a live entity object still holds is
    never offered, which is the marker that makes a row a candidate at all and
    is answered last because it is the one read that goes to the state machine.

    Raising is the caller's to catch: it runs this per row inside a guard that
    keeps one malformed row from aborting the scan, and a decision made here
    has no state of its own to leave half-written.
    """
    if getattr(row, "disabled_by", None) is not None:
        return None
    unique_id = getattr(row, "unique_id", None)
    if not isinstance(unique_id, str) or GENERIC_UNIQUE_ID_MARKER in unique_id:
        return None
    entity_id = getattr(row, "entity_id", "") or ""
    if "." not in entity_id:
        return None
    # Derived from the entity_id rather than read off a domain attribute,
    # because that is how Home Assistant itself derives it and it holds for any
    # row shape the registry hands back.
    pair = (entity_id.split(".", 1)[0], unique_id)
    if pair[0] not in declared_domains:
        return None
    if pair in key_ledger_pairs:
        return None
    # The one narrowing this path applies to a unique_id, and it can only ever
    # remove a candidate. A zone or station control, and a per-outlet reading,
    # exists only once that outlet has reported, so one nobody has watered since
    # the last restart reads exactly like one that is gone for good, and this
    # card's Submit deletes recorder history permanently. See
    # _OUTLET_UNIQUE_ID_RE.
    if _OUTLET_UNIQUE_ID_RE.search(unique_id):
        return None
    if not _row_is_unbacked(hass, entity_id):
        return None
    return pair, entity_id


def _debounced_leftover_pairs(counts: dict, pairs_by_key: dict) -> dict[str, frozenset[tuple[str, str]]]:
    """Advance the per-pair window and return the pairs that have served it.

    Counted per (sensor key, pair) rather than per key, and that is the whole
    point of the structure: a pair that first qualifies today has to serve its
    own window rather than inherit the count a sibling pair on the same device
    accumulated over the previous hour. A key gaining a second dead row would
    otherwise have it offered on the very next update.

    A pair that has stopped qualifying loses its entry outright rather than
    being decremented, so a row that came back to life and died again serves a
    fresh full window. `counts` is the caller's own dict and is mutated in
    place, because the window has to survive across updates and the only
    sensible owner of it is the listener that runs them.

    Advancing is the update path's business alone. A caller that only needs to
    know which pairs have already served their window reads
    _settled_leftover_pairs instead, and the split between the two is what
    keeps the card's promise and the confirm's scope from diverging.
    """
    qualifying = {(sensor_key, pair) for sensor_key, pairs in pairs_by_key.items() for pair in pairs}
    for stale in set(counts) - qualifying:
        del counts[stale]

    debounced: dict[str, set[tuple[str, str]]] = {}
    for entry_key in qualifying:
        counts[entry_key] = counts.get(entry_key, 0) + 1
        if counts[entry_key] >= LEFTOVER_ROW_DEBOUNCE_UPDATES:
            debounced.setdefault(entry_key[0], set()).add(entry_key[1])
    return {sensor_key: frozenset(pairs) for sensor_key, pairs in debounced.items()}


def _settled_leftover_pairs(counts: Mapping, pairs_by_key: dict) -> dict[str, frozenset[tuple[str, str]]]:
    """Return the pairs that had already served the window, advancing nothing.

    The read-only counterpart of _debounced_leftover_pairs, and the only one
    the confirm path may use. An observation is what advances a window, and a
    confirm is not an observation: it is a human answering a question the
    update path already asked. Advancing there would let a pair sitting one
    update short of the threshold cross it on the confirm call itself and enter
    the removal scope without ever having been named on the card the user read,
    on the one surface in this integration whose Submit deletes recorder
    history permanently.

    Selecting on the count as it already stands is strictly narrower than
    advancing it first, at every count and for every pair, so nothing this
    answers was outside what the last update offered. A pair that recovered and
    died again keeps whatever count it had rather than gaining one, so it waits
    for a sweep to re-establish it, which is the same direction.

    ``counts`` is typed as a Mapping to say the thing this function exists for:
    it is never written. Skipping the stale-entry prune is part of that, and
    costs nothing, because an entry the current derivation no longer qualifies
    is never looked up here and the next update path sweep drops it.
    """
    settled: dict[str, set[tuple[str, str]]] = {}
    for sensor_key, pairs in pairs_by_key.items():
        for pair in pairs:
            if counts.get((sensor_key, pair), 0) >= LEFTOVER_ROW_DEBOUNCE_UPDATES:
                settled.setdefault(sensor_key, set()).add(pair)
    return {sensor_key: frozenset(pairs) for sensor_key, pairs in settled.items()}


def _name_leftover_pairs(leftover_pairs: dict, entity_ids: Mapping) -> dict[str, tuple[str, ...]]:
    """Return the entity id behind each offered pair, by sensor key, for display.

    The card's list and the removal's scope come from one derivation and are
    kept in different shapes on purpose. What Submit takes is the pair set this
    reads; what the user reads is the names, and nothing ever travels back the
    other way. A row this cannot name is still in the pair set and is still
    removed.

    Every pair here was offered by the same _build_leftover_row_pairs call that
    filled ``entity_ids``, because the debounce only ever narrows that
    derivation, so the lookup is direct rather than defended. If that ever
    stops holding, the caller's own guard leaves every card exactly as it is,
    which is the safe direction for a surface whose only outcome is an offer to
    delete.

    Sorted so a card's list is stable between updates, which keeps the raise
    dedup from republishing a card whose rows have not changed.
    """
    return {sensor_key: tuple(sorted(entity_ids[pair] for pair in pairs)) for sensor_key, pairs in leftover_pairs.items()}


def _build_orphaned_entity_records(
    entry_store: dict,
    entry_id: str,
    aged_out: frozenset[str],
    leftover_pairs: dict | None = None,
    device_names: dict | None = None,
    leftover_entity_ids: dict | None = None,
    departed_extra_pairs: dict | None = None,
) -> list:
    """Translate this session's adder ledgers into plain records for the card.

    Scope rule for the departed-key shape, stated as a prohibition rather than
    a description: a key with no recorded unique_id yields no record at all, so
    a device row whose identifier resolves to a key no adder recorded this
    session can never be named by that shape's card, never reach the fix flow
    through it, and never be removed by it. That is what keeps an old-shape
    device row and a foreign row out, and it is unchanged.

    What a record may offer within such a key is wider than its ledger, and
    that is ``departed_extra_pairs``. An entity class deleted from the code
    emits nothing into any ledger, so its rows were invisible to this shape
    forever: on a key the account still lists they are the still-present
    shape's business, but once the device leaves, that shape stops applying and
    the rows strand with nothing able to name them. The caller derives them
    from the entity registry, through the same per-row gates the still-present
    shape uses, and hands them in; this function still reads no registry of its
    own.

    The population that widens is a row on a departed key that this session's
    adders did not emit, which is the same population the still-present shape
    already offers on a key that is present. What does not widen is the set of
    keys, and that is the anchor: a device row nothing in this session claims
    is still unreachable from both shapes.

    ``leftover_pairs`` carries the second shape: rows on a key that is still in
    the current poll, derived from the registry rather than from any ledger and
    already past their own debounce. A key named there yields a card whose
    count is its leftover pairs rather than its whole ledger entry. It stays a
    key with a ledger entry either way, because that entry is where the card's
    descriptor comes from.

    A record is built for every session key, not only the aged-out ones, with
    `orphaned` carrying the verdict. That is what lets the manager clear a
    card for a key that came back, and the clear has to be unconditional on
    the manager's side because a fresh manager after a reload has no memory of
    what a prior session raised; deleting an id it never raised is already a
    no-op, while skipping the delete would strand that card forever.

    Each adder is read behind its own guard, so one malformed adder cannot
    abort the sweep for the others.

    ``device_names`` carries the Home Assistant name resolved by
    _resolve_device_names for every device row on this config entry, keyed by
    that row's DOMAIN identifier. A key absent from it -- a departed key whose
    device row has already gone, or an unreadable device registry -- yields a
    record whose device_name is None, and the card falls back to that record's
    own cloud sub_name at render time.

    The same mapping names the hub, because a hub has its own device row on
    this config entry and was named in the same pass. It is read through
    _hub_name_for_sensor_key, which derives the hub's identifier from the
    sensor key, and it falls back the same way: to the record's own cloud
    hub_name when no hub row could be resolved.

    ``leftover_entity_ids`` carries the entity ids the still-present shape's
    card names, keyed the same way. It reaches the record for display and for
    nothing else; the offered pairs remain the only thing the removal is ever
    keyed on. The departed-key shape carries no entity ids at all, because the
    adder ledgers record unique ids rather than entity ids, and resolving those
    would mean walking the entity registry from a function that deliberately
    reads no registry.

    Both shapes now publish their offer, and the departed-key half of that is
    what lets its card survive a restart: the ledgers this reads are gone by the
    next session, so an offer that was never written down could never be honoured
    afterwards. See RainPointOrphanedEntityIssues._raise_issue for what each
    shape's offer then authorizes.
    """
    ledger_pairs, descriptors = _ledger_pairs_and_descriptors(entry_store)
    leftover_pairs = leftover_pairs or {}
    departed_extra_pairs = departed_extra_pairs or {}
    device_names = device_names or {}
    leftover_entity_ids = leftover_entity_ids or {}
    records = []
    for key, key_ledger_pairs in ledger_pairs.items():
        # An aged-out key wins where both would apply. The two cannot in fact
        # coincide: the leftover derivation requires the key to be in the
        # current poll's sensors, while an aged-out key is by definition absent
        # from it. Written as an order rather than assumed, so that if either
        # derivation is ever widened, the result degrades to today's card
        # rather than to a card that changes its body underneath the user.
        leftover = key not in aged_out and key in leftover_pairs
        records.append(
            _orphaned_entity_record(
                entry_id,
                key,
                descriptors[key],
                leftover=leftover,
                orphaned=key in aged_out or leftover,
                # One field, filled from whichever derivation the verdict above
                # named. The still-present shape offers the registry-derived
                # dead rows; the departed-key shape offers everything this
                # session's adders recorded for a key the hub has stopped
                # listing. Passing one or the other here is what keeps the count
                # the card renders and the pairs its Submit is held to from ever
                # coming from two different places.
                offered_pairs=(
                    leftover_pairs.get(key, frozenset())
                    if leftover
                    # A union rather than a replacement: the ledger names the
                    # rows this session emitted for the key, and the extras name
                    # the ones nothing alive holds. Neither is a subset of the
                    # other, and dropping either would strand exactly the rows
                    # the other cannot see.
                    else frozenset(key_ledger_pairs) | departed_extra_pairs.get(key, frozenset())
                ),
                device_names=device_names,
                entity_ids=leftover_entity_ids.get(key, ()),
            )
        )
    return records


def _ledger_pairs_and_descriptors(entry_store: dict) -> tuple[dict[str, set[tuple[str, str]]], dict[str, dict]]:
    """Return every (domain, unique_id) pair and descriptor this session's adders recorded, by key.

    The whole of what the departed-key shape may ever act on, gathered in one
    pass over the adders so the record builder above is left with the part that
    is about deciding a card. Guarded per adder rather than around the loop: one
    unreadable adder costs its own keys and no others, which is the same
    degradation the builder had when this ran inline.

    Pairs rather than the bare unique ids this used to return, and the reason is
    that the card now publishes its offer. Entity registry uniqueness is per
    domain, so a unique id alone is a partial identifier; the departed-key
    card's offer is what its confirm is held to, including after a restart that
    left no ledger behind, so it has to be keyed the same way the removal is.
    _resolve_doomed_rows builds the same pair for one key at removal time and
    the two spellings have to keep agreeing, which is why both take the domain
    from the adder that recorded the id and from nowhere else.

    An adder whose domain is not a usable string contributes nothing rather than
    a half-formed pair. That narrows the offer instead of widening it: its rows
    go unoffered until a session that can read it, which is the direction every
    uncertainty on this path resolves in.
    """
    pairs: dict[str, set[tuple[str, str]]] = {}
    descriptors: dict[str, dict] = {}
    for adder in late_adders(entry_store):
        try:
            ledger = adder.ledger
            domain = adder.domain
            if not isinstance(domain, str) or not domain:
                _LOGGER.debug("Skipping a late adder with no usable domain while building orphaned entity records")
                continue
            # The ledger is a class, not a mapping: keys() is its own named
            # accessor and there is nothing to iterate directly, so SIM118's
            # "drop the .keys()" advice does not apply here.
            for key in ledger.keys():  # noqa: SIM118
                # Both halves are read before either is stored, so an accessor
                # that raises on one key leaves neither half holding it. The
                # record builder indexes descriptors by the keys it finds in
                # pairs, without a guard of its own, so a key present in one and
                # missing from the other is a KeyError that costs the whole
                # sweep rather than this adder's keys. That is the degradation
                # the per-adder guard below exists to prevent, and filling the
                # two dicts in sequence quietly reintroduced it.
                key_pairs = {(domain, unique_id) for unique_id in ledger.unique_ids_for(key)}
                descriptor = ledger.descriptor_for(key)
                pairs.setdefault(key, set()).update(key_pairs)
                descriptors.setdefault(key, descriptor)
        except Exception as exc:
            _LOGGER.debug("Skipping an unreadable late adder while building orphaned entity records: %s", exc)
    return pairs, descriptors


def _orphaned_entity_record(
    entry_id: str,
    key: str,
    descriptor: dict,
    *,
    leftover: bool,
    orphaned: bool,
    offered_pairs,
    device_names: Mapping,
    entity_ids,
) -> OrphanedEntitiesRecord:
    """Build one key's record, in the shape the caller's verdict names.

    Every field that reads differently between the two shapes is decided here,
    against the one ``leftover`` verdict the caller passed, so the two cannot
    disagree about which card this is. The caller owns that verdict precisely
    because it is an ordering between two derivations rather than a fact about
    this key alone.
    """
    return OrphanedEntitiesRecord(
        entry_id=entry_id,
        sensor_key=key,
        addr=descriptor.get("addr"),
        model=descriptor.get("model"),
        sub_name=descriptor.get("sub_name"),
        hub_name=descriptor.get("hub_name"),
        # One expression for both shapes, and it is the same set the confirm is
        # held to. The departed-key shape used to count the ledger's bare unique
        # ids instead, which is the same number only while no two domains
        # record one id for a key; the count the user approves and the pairs
        # Submit acts on may not disagree even in the case nobody has built yet.
        entity_count=len(offered_pairs),
        missed_polls=LEFTOVER_ROW_DEBOUNCE_UPDATES if leftover else ORPHANED_KEY_DEBOUNCE_POLLS,
        orphaned=orphaned,
        # Absent from a descriptor written before this key was stamped, or None
        # from an entry collected without it; neither is evidence of a Bluetooth
        # pairing, so only an explicit False reads as unpaired.
        hub_paired=descriptor.get("hub_paired") is not False,
        leftover=leftover,
        device_name=device_names.get(key),
        hub_device_name=_hub_name_for_sensor_key(key, device_names),
        # Read on the still-present shape alone, which is the only one whose ids
        # were ever resolved, and gated on the same verdict that chooses the
        # card body so the two cannot disagree.
        entity_ids=tuple(entity_ids) if leftover else (),
        # The offer itself, keyed the way the removal is keyed, for the confirm
        # dialog to be held to. Sorted rather than taken in set order so that an
        # offer which has not changed publishes an identical value, and the
        # card's dedup keeps holding.
        offered_pairs=tuple(sorted(offered_pairs)),
    )


def _leftover_pairs_now(
    hass: HomeAssistant,
    entry: ConfigEntry,
    coordinator,
    counts: dict,
    device_rows,
    *,
    advance: bool = True,
    entity_ids: dict | None = None,
    blind: bool = False,
) -> dict[str, frozenset[tuple[str, str]]] | None:
    """Re-derive the debounced leftover pairs for this config entry, right now.

    Shared by the update path and the confirm path so the card and the removal
    can never disagree about scope. The confirm calls this again rather than
    replaying what the card was raised with, which is what makes a row that
    came back to life between the raise and the Submit survive the Submit.

    ``advance`` says whether this call is an observation. The update path is
    one, and passes the default, so every pair it derives serves another update
    of its window. The confirm path is not: it passes False and gets the same
    fresh derivation narrowed to the pairs whose window was already served, and
    ``counts`` is left exactly as it was. Both paths share the derivation
    precisely so the confirm cannot take a row the card never named, and
    letting the confirm advance the shared window would have handed it a row
    one update short of the threshold for that reason alone.

    ``device_rows`` is supplied by the caller, which is the same signature
    change _build_leftover_row_pairs took and for the same reason: the update
    path's caller (_sync_orphaned_entity_issues) fetches the device registry
    once and reuses it here rather than this function fetching its own copy.

    ``entity_ids`` is passed straight through to the derivation, which fills it
    with the entity id behind each offered pair. Only the update path asks for
    it, because only the update path renders a card; the confirm path leaves it
    at None and removes by pair alone.

    Returns None when this update could not look at all, which is a different
    answer from an empty mapping and both callers act on the difference. An
    empty mapping is a verdict that no row qualifies, and a card standing on a
    row that no longer qualifies is withdrawn on it. None is the absence of a
    verdict: the windows stand, and so does every card already up, because
    withdrawing one here would tell the user their rows are backed again on the
    strength of a registry read that failed.
    """
    entry_store = (hass.data.get(DOMAIN) or {}).get(entry.entry_id) or {}
    live_keys = _reporting_sensor_keys(coordinator)
    # Nothing to see rather than nothing there. An update with no sensor keys at
    # all, or one whose device rows could not be fetched, says nothing about any
    # individual row, and answering it as "no pair qualifies" would prune every
    # window this listener has been counting. A blind update leaves them exactly
    # as they are and the next readable one carries on.
    if not live_keys or blind:
        return None
    pairs_by_key = _build_leftover_row_pairs(hass, entry, entry_store, live_keys, device_rows, entity_ids)
    if pairs_by_key is None:
        return None
    if advance:
        return _debounced_leftover_pairs(counts, pairs_by_key)
    return _settled_leftover_pairs(counts, pairs_by_key)


def _reporting_sensor_keys(coordinator) -> frozenset[str]:
    """Return the keys whose current record is a real reading, silence excluded.

    A device that has stopped reporting does not leave ``sensors``: after
    SILENT_DEBOUNCE_POLLS the coordinator publishes a silent entry for it, which
    is what drives the not-reporting sensor and its own Repairs card. Reading
    that entry as evidence the device is live is what let this card be raised
    against a device the integration was simultaneously telling the user had
    stopped reporting, offering to delete the entity rows and the recorder
    history of every reading it used to send.

    A silent device's rows read unbacked for exactly the reason its own reading
    is missing, so they are not unused rows, and the card's own words ("still
    lists this device on your account and it is reporting normally") are false
    of it. The same SILENT_DATA_TYPE discriminator gates the valve, number,
    select and sensor platforms; this is that gate, applied to the one path
    whose Submit deletes.

    A record this cannot read is left out rather than admitted: a malformed
    entry is not evidence of a reporting device, and every uncertainty on this
    path resolves towards leaving rows alone.
    """
    keys = set()
    for key, record in _read_current_sensors(coordinator, "offering no leftover rows this update").items():
        try:
            if ((record or {}).get("data") or {}).get("type") == SILENT_DATA_TYPE:
                continue
        except Exception as exc:
            _LOGGER.debug("Could not read the current record for a sensor key; leaving its rows alone: %s", exc)
            continue
        keys.add(key)
    return frozenset(keys)


def _sync_orphaned_entity_issues(hass: HomeAssistant, entry: ConfigEntry, coordinator, manager, counts=None) -> None:
    """Reconcile the leftover-entity cards against this update's verdict.

    Two candidate derivations feed one card per sensor key. The coordinator's
    aged-out set names keys RainPoint has stopped listing; the registry scan
    names dead rows. They are mutually exclusive for one key by construction,
    because the scan is asked about the current poll's keys for the card that
    speaks of a present device, so the record builder only has to order them.

    The scan runs a second time over the aged-out keys, and what it finds there
    is not a card of its own: it widens the offer of the departed-key card that
    key already gets. A row from an entity class since deleted from the code is
    in no ledger, so that card could not name it, and once the device has left
    the account nothing else can either. Both passes share the device rows
    fetched here.

    ``counts`` is the caller's per-entry debounce state, mutated in place. A
    caller that passes None gets a throwaway window, which can never reach the
    threshold, so a leftover row is never offered on the strength of a single
    observation by a caller that keeps no window of its own.

    The device registry is fetched exactly once here, for this whole pass, and
    handed to both consumers that need it: the leftover derivation, which
    resolves a dead row to a sensor key through it, and _resolve_device_names,
    which resolves the same rows to the Home Assistant name their owner gave
    them. That one name pass covers the hub as well as the sub-device, because
    a hub has its own row on this same config entry. Fetching the registry
    twice for one pass would double this listener's per-update registry-walk
    cost for no second answer.

    Never raises. Every read below is guarded, and this runs inside a
    coordinator listener where an exception would break the update for every
    other consumer of that notification.
    """
    try:
        entry_store = (hass.data.get(DOMAIN) or {}).get(entry.entry_id) or {}
        device_registry, device_rows = _fetch_registry_rows(
            dr.async_get, dr.async_entries_for_config_entry, hass, entry, "the leftover entity scan's device lookup"
        )
        device_names = _resolve_device_names(device_rows)
        # Filled by the derivation below with the entity id behind each offered
        # pair, for the card to name. Nothing downstream of the card reads it.
        entity_ids: dict[tuple[str, str], str] = {}
        leftover = _leftover_pairs_now(
            hass,
            entry,
            coordinator,
            counts if counts is not None else {},
            device_rows,
            entity_ids=entity_ids,
            # An unreadable device registry resolves no row to a key, so every
            # pair would read as no longer qualifying. That is a failure to look
            # rather than a verdict, and it may not retire a single window.
            blind=device_registry is None,
        )
        # None means the leftover half of this pass could not look. Its cards
        # are held rather than reconciled: the departed-key half is derived
        # from coordinator data alone and is unaffected, so it goes on raising
        # and clearing normally in the same pass.
        blind_leftover = leftover is None
        leftover = leftover or {}
        aged_out = _read_aged_out_keys(coordinator)
        # The same scan, asked about the keys the hub has stopped listing. It
        # is the only way a row from an entity class since deleted from the
        # code can be named at all: nothing emitted it this session, so no
        # ledger holds it, and once its device has left the account the
        # still-present shape no longer applies to it either.
        #
        # No entity ids are collected for these. The departed card names counts
        # rather than rows, and half a list, ledger pairs unnamed beside named
        # extras, would read worse than none.
        #
        # None is a failed registry read and degrades to no extras, which is
        # the card this shape already raised before it could see them.
        departed_extra = (_build_leftover_row_pairs(hass, entry, entry_store, aged_out, device_rows) if aged_out else {}) or {}
        records = _build_orphaned_entity_records(
            entry_store,
            entry.entry_id,
            aged_out,
            leftover,
            device_names,
            _name_leftover_pairs(leftover, entity_ids),
            departed_extra,
        )
        manager.async_sync(records, hold_leftover=blind_leftover)
    except Exception as exc:
        _LOGGER.debug("Leftover entity sweep failed; leaving every card exactly as it is: %s", exc)


def _log_empty_scope_counts(coordinator, sensor_key: str, derived, offered_pairs) -> None:
    """Say why a confirmed removal resolved to no rows at all.

    The breadcrumb for a Submit that took nothing, and the only place the
    reason for that is knowable. _log_empty_removal_scope, further down the
    same confirm, sees one empty set and cannot tell which of these produced
    it, so it says only what the confirm did; the counts here say why. All
    three are integers and a sensor key, which is this integration's own.
    """
    _LOGGER.debug(
        "Nothing is in scope for sensor key %s: %s row(s) are dead right now, "
        "%s were on the card, and the key is %sin this update's sensors",
        sensor_key,
        len(derived),
        len(frozenset(offered_pairs)),
        "" if sensor_key in _read_current_sensors(coordinator, "confirming a removal") else "not ",
    )


def _sync_orphaned_entity_issues_on_updates(hass: HomeAssistant, entry: ConfigEntry, coordinator) -> None:
    """Publish the removal executor, sweep once, then sweep on every update.

    This listener is its own rather than a share of the parenting reconcile's.
    That one arms on sensor keys *appearing*; this one on keys
    *disappearing*, so sharing would mean widening that gate and changing its
    exposure profile, on the one surface in this integration that can delete.

    Registered before the platform forward, alongside the two existing
    wrappers, so it holds a defined position relative to the late adders that
    register from inside that forward: coordinator listeners fire in
    registration order, so this always runs ahead of every adder on an update.

    It walks both registries on the update path, and the measured shape of
    that is two config-entry scoped list builds over a few tens of rows, plus
    one state-machine lookup per candidate row, plus the keyed issue-registry
    lookup per active card that the fixable card's dedup reconcile costs. That
    is the whole per-update cost, and it is accepted rather than gated: every
    registry mutation still lives in the fix flow, behind a human's
    confirmation, so nothing this listener does on its own can change any
    registry. It also still needs no arming gate, because both the raise and
    the clear are idempotent, so running on every update, including every
    pushed frame, is safe.
    """
    manager = RainPointOrphanedEntityIssues(hass)
    # Per config entry and closure-local, so a second RainPoint entry cannot
    # advance or clear this one's windows, and so a reload starts every window
    # from zero rather than inheriting a count taken against registry rows the
    # previous session was looking at.
    leftover_counts: dict[tuple[str, tuple[str, str]], int] = {}

    def _remove(sensor_key: str, *, leftover_shape: bool = True, offered_pairs=frozenset()) -> int:
        """Remove this config entry's rows for one sensor key, in one named shape.

        ``leftover_shape`` is the card's own shape, carried here from the
        issue's data dict rather than inferred from anything this function
        derives. The two scopes are not variations of one another: the
        departed-key shape takes the rows its card offered and releases the
        device row behind it, while the still-present shape may only ever take
        the exact rows that are still dead at this moment. Inferring the shape
        from an empty derived set would collapse the second into the first
        precisely when every offered row had recovered, which is the one case
        where nothing at all should be taken.

        The departed-key shape gets one live guard of its own, and it is the
        counterpart of the other shape's re-derivation. The card can now outlive
        the session that raised it, so a device that came back while the card
        sat in the issue registry has to be checked for here rather than assumed
        away. The sweep does clear such a card, on the update that first sees
        the key in a fresh ledger, but a Submit can arrive before that update
        does. A key that is in the current poll's sensors at all -- reporting or
        silent, since a silent device is paired rather than departed -- takes
        nothing, because "RainPoint no longer lists this device" is the whole
        premise of the card the user just approved.

        On the still-present shape the scope is re-derived here, at the moment
        of deletion, rather than replayed from whatever the card was raised
        with. A row whose entity came back between the raise and the Submit is
        backed again by then and drops out of the pair set, so it survives, and
        if every one of them came back the scope is empty and this removes
        nothing.

        The re-derivation reads the debounce window without advancing it. The
        window belongs to the update path, which is where the observations are
        made, and a confirm makes none: it is a human answering a question that
        path already asked. Advancing here would let a row sitting one update
        short of the threshold cross it on this call and be deleted without
        ever having appeared on the card the user read, which is the one thing
        this whole surface promises cannot happen.

        ``offered_pairs`` is what the card was offering when the dialog opened,
        and both shapes are held to it. On the still-present shape the scope is
        the intersection of it and the re-derivation, and each half answers a
        failure the other cannot. The re-derivation drops a row that recovered
        while the dialog sat open, which the snapshot alone would still take.
        The snapshot drops a row that went dead while it sat open, which the
        re-derivation alone would take: the sweep goes on running under an open
        dialog, so a second row can finish its window and republish the card
        while the text in front of the user still describes one row. An empty
        offer is therefore an empty scope rather than a fallback to the bare
        re-derivation: that fallback existed while a caller could leave the
        snapshot out, and it went when both shapes started carrying one. The
        comment at the intersection itself says why.

        On the departed-key shape the snapshot is the scope, with no
        re-derivation to intersect against, because a card restored from the
        issue registry has no ledger behind it to re-derive from. That is what
        the persisted card trades: the original guarantee was "no row this
        session's adders did not emit", and it is now "no row this card did not
        name". Both are exact-pair lists and neither reasons about what a
        unique_id looks like; the second is simply anchored to what the user was
        shown rather than to the session that showed it.

        It fetches its own device rows rather than sharing the periodic sweep's:
        this runs once, on a human's confirm, at a moment displaced from
        whatever update last ran the sweep, so reusing a stale fetch here
        would re-derive the removal scope against device rows that may no
        longer be current. The departed-key shape needs no such fetch, because
        its scope is the offer it was handed.

        The default is the still-present shape, which is the narrower of the
        two and the only safe answer for a caller that did not say: it takes
        only rows it has just re-derived as dead and never releases a device
        row. Defaulting to the departed-key shape instead would let an
        unstated shape take a whole card's offer and release the device row of a
        device that never left the account.
        """
        if not leftover_shape:
            enumerated = _enumerated_keys_or_none(coordinator)
            if enumerated is None:
                # A failure to look rather than a verdict, and the two may not
                # collapse on the shape whose default answer deletes. The
                # still-present shape already spells this distinction out
                # through ``blind``; this is the same one.
                _LOGGER.warning(
                    "Could not read the enumeration while confirming the removal for sensor key %s, so this "
                    "confirm removes nothing. Its card is offered again while the rows are still there",
                    sensor_key,
                )
                return 0
            if sensor_key in enumerated:
                _LOGGER.info(
                    "Sensor key %s is listed by its hub again; its removal card is stale and this confirm removes nothing",
                    sensor_key,
                )
                return 0
            return _remove_orphaned_key_rows(hass, entry, sensor_key, offered_pairs=offered_pairs)
        device_registry, device_rows = _fetch_registry_rows(
            dr.async_get, dr.async_entries_for_config_entry, hass, entry, "the confirmed removal's device lookup"
        )
        # A blind confirm resolves to no scope at all, so it removes nothing:
        # the same direction every other uncertainty on this path takes.
        derived = (
            _leftover_pairs_now(
                hass, entry, coordinator, leftover_counts, device_rows, advance=False, blind=device_registry is None
            )
            or {}
        ).get(sensor_key, frozenset())
        # Always intersected, never replaced. This used to fall back to the bare
        # re-derivation when no offer was supplied, which was the one removal on
        # this surface held to nothing a user had been shown. Both shapes now
        # always carry an offer, so the fallback had no caller left and was
        # simply a widening default waiting for one.
        scope = derived & frozenset(offered_pairs)
        if not scope:
            _log_empty_scope_counts(coordinator, sensor_key, derived, offered_pairs)
        return _remove_orphaned_key_rows(
            hass,
            entry,
            sensor_key,
            offered_pairs=scope,
            leftover_shape=True,
        )

    try:
        hass.data[DOMAIN][entry.entry_id]["orphan_entity_remover"] = _remove
    except Exception as exc:
        _LOGGER.debug("Could not publish the orphaned entity remover; its cards will remove nothing: %s", exc)

    _sync_orphaned_entity_issues(hass, entry, coordinator, manager, leftover_counts)

    @callback
    def _on_coordinator_update() -> None:
        """Re-reconcile every card against this update's verdict."""
        _sync_orphaned_entity_issues(hass, entry, coordinator, manager, leftover_counts)

    entry.async_on_unload(coordinator.async_add_listener(_on_coordinator_update))

    @callback
    def _withdraw_rebuildable_cards() -> None:
        """Withdraw this entry's still-present cards as it unloads.

        Shape-scoped, and the departed-key half is what changed. That card used
        to be withdrawn here too, because its record source was the session's
        adder ledgers and a departed key is absent from every fresh one, so a
        card that outlived the reload could be neither cleared nor acted on. It
        now carries its own offer in the issue registry, so a restored one has a
        scope and a Submit that mean something, and withdrawing it would throw
        away the only surface its rows have.

        The still-present card is withdrawn exactly as before, and skipping it
        would be a regression rather than a simplification. is_persistent
        governs survival across a restart; the issue registry is in-memory and
        not per entry, so a non-persistent card survives a reload untouched
        while the debounce window its confirm re-derives against is rebuilt
        empty. Left up, it offers a Submit that resolves to nothing while Home
        Assistant deletes the card anyway. It loses nothing by going: its rows
        come from the registries, so the fresh session raises it again once they
        have re-served their window.

        Never raises: this runs on the unload path, where an exception would
        block the teardown of everything registered after it.
        """
        try:
            manager.async_withdraw_rebuildable_cards()
        except Exception as exc:
            _LOGGER.debug("Could not withdraw the unused entity cards on unload: %s", exc)

    entry.async_on_unload(_withdraw_rebuildable_cards)


def _device_row_for_sensor_key(rows, sensor_key: str):
    """Return the device row whose DOMAIN identifier is this sensor key, or None.

    Resolved through _domain_sensor_key rather than by building an identifier
    tuple and testing membership. That function already owns the malformed
    identifiers case and already proves the device-row-to-sensor-key round
    trip both existing sweeps rely on, so a second spelling of the same match
    would only be somewhere for the two to drift apart.

    Each row is guarded on its own, matching the per-row discipline of the
    sweeps beside this one: a row whose identifiers cannot be read at all is
    skipped rather than aborting the search for the rest.
    """
    for row in rows:
        try:
            if _domain_sensor_key(row) == sensor_key:
                return row
        except Exception as exc:
            _LOGGER.debug("Could not read identifiers on device row %s: %s", getattr(row, "id", None), exc)
    return None


def _device_row_is_empty(entity_rows, device_id) -> bool:
    """Return True when no row in entity_rows sits on this device row.

    Scope is exactly what the caller hands in: entity_rows is the
    config-entry-scoped set, so this answers "empty for this config entry" and
    deliberately not "empty". Both halves of that are consequences worth
    naming. A row also carrying an entity from another config entry reads as
    empty here, which is why the caller releases the row with a config-entry
    scoped update rather than an unscoped removal: this predicate establishes
    nothing about a foreign entry's entities and must never be relied on to.
    A row carrying any entity from this entry does not read as empty,
    including one this session never emitted and including one that is
    disabled.

    device_id is read with getattr so a row shape that carries no device_id at
    all reads as "not on this device" rather than raising.
    """
    return not any(getattr(row, "device_id", None) == device_id for row in entity_rows)


def _resolve_doomed_rows(adders, sensor_key: str) -> tuple[set[tuple[str, str]], list]:
    """Return the rows in scope for one sensor key, and the adders that named them.

    Split out of _remove_orphaned_key_rows so that function reads as its four
    steps; the pair returned here is what makes its first and last steps agree.

    (domain, unique_id) rather than unique_id alone. Entity registry
    uniqueness is per domain, so two rows in different domains may
    legitimately carry the same id and matching on the id alone would take
    both. No such collision exists across the four id shapes this integration
    builds today, so this closes a latent hole rather than a live one, but an
    exact-pair list is the whole reason this path does not reason about
    unique_id prefixes. The domain comes from the adder that recorded the id,
    which is fixed per platform.

    The second half of the pair is the adders whose ids really did enter scope,
    which is the only population the caller's forget may touch. An adder
    skipped here contributed nothing, so no row of its was ever a candidate and
    every one of them certainly still exists; releasing its ids anyway would
    let a returning device offer a live unique_id a second time, which is
    exactly what the caller's removal guard exists to prevent. The resolve and
    the forget have to agree about which adders they skipped, whatever the read
    that failed -- an unreadable ledger and an unreadable domain are the same
    fact here.
    """
    doomed: set[tuple[str, str]] = set()
    resolved: list = []
    for adder in adders:
        try:
            domain = adder.domain
            # The same gate _ledger_pairs_and_descriptors applies when it builds
            # the offer, applied here so the two spellings of "this adder's pairs
            # for this key" genuinely agree rather than only being asserted to.
            # An unusable domain yields no pair either side: there, the rows go
            # unoffered; here, the adder stays out of `resolved` and keeps its
            # bookkeeping. Both hold rather than release, which is the direction
            # a half-formed pair has to resolve in on a path that deletes.
            if not isinstance(domain, str) or not domain:
                _LOGGER.debug("Skipping a late adder with no usable domain while resolving sensor key %s", sensor_key)
                continue
            doomed.update((domain, unique_id) for unique_id in adder.ledger.unique_ids_for(sensor_key))
        except Exception as exc:
            _LOGGER.debug("Skipping an unreadable late adder while resolving sensor key %s: %s", sensor_key, exc)
            continue
        resolved.append(adder)
    return doomed, resolved


def _release_emptied_device_row(hass: HomeAssistant, entry: ConfigEntry, sensor_key: str) -> None:
    """Release this sub-device's device row, but only once it carries nothing.

    Split out of _remove_orphaned_key_rows, and it runs only after that
    function's entity removals: both registry reads here are deliberately
    fresh, because the emptiness test has to see the registry as it stands
    after those removals. Reusing the list the removal loop iterated would
    conclude the row always still carries entities, a silent no-op that a test
    asserting only the end state would not catch.

    Never raises, for the same reason its caller does not: this runs inside a
    Repairs flow step.
    """
    surviving_registry, surviving_rows = _fetch_registry_rows(
        er.async_get, er.async_entries_for_config_entry, hass, entry, "the orphaned device row check"
    )
    # An unreadable device registry yields no rows, so this answers None and
    # the device half is skipped behind the debug line _fetch_registry_rows has
    # already written.
    _device_registry, device_rows = _fetch_registry_rows(
        dr.async_get, dr.async_entries_for_config_entry, hass, entry, "the orphaned device row sweep"
    )
    candidate = _device_row_for_sensor_key(device_rows, sensor_key)
    candidate_id = getattr(candidate, "id", None) if candidate is not None else None

    # A surviving_registry of None means the re-read could not be made at all.
    # Emptiness is a claim that has to be positively established, and a failed
    # lookup establishes nothing, so the row stays exactly where it is.
    # _device_registry is tested directly rather than relied on transitively.
    # A failed device-registry fetch already yields no rows, so no candidate can
    # resolve and this branch is unreachable with a None registry, but that is
    # three inferences away from the call below. Stating it here keeps the guard
    # local to the thing it guards.
    if surviving_registry is None or _device_registry is None or not candidate_id:
        return

    if not _device_row_is_empty(surviving_rows, candidate_id):
        # Info rather than debug: this is the one outcome a user sees as a
        # device page that survived a confirmed removal, carrying whatever
        # rows no adder ledger named -- the generic control switches, which
        # have no late adder, are the known case. Making that visible
        # without turning debug logging on is the difference between an
        # explicable leftover and an apparent failure.
        _LOGGER.info(
            "Device row %s still carries entities for this config entry; leaving it in place",
            candidate_id,
        )
        return

    # Scoped to this config entry, deliberately, because the emptiness test
    # above cannot make the unscoped call safe: it answers "empty for this
    # config entry", while async_remove_device's cascade deletes every entity
    # on the row whose own config entry is in the row's config_entries set. A
    # row shared with a second RainPoint entry -- two accounts resolving the
    # same home -- reads as empty here while still carrying that entry's
    # entities, and the cascade would take them and their recorder history
    # without them ever having been named on the card the user confirmed.
    #
    # async_update_device drops only this entry's link. The device registry
    # removes the row itself when this entry was its last one, so the
    # single-entry case is unchanged, and merely unlinks when another entry
    # still owns it, which takes only the entities of entries that were
    # dropped -- none, since this entry has none left.
    try:
        _device_registry.async_update_device(candidate_id, remove_config_entry_id=entry.entry_id)
        _LOGGER.info("Released the emptied device row %s for sensor key %s", candidate_id, sensor_key)
    except Exception as exc:
        _LOGGER.debug("Failed to release the emptied device row %s: %s", candidate_id, exc)


def _log_empty_removal_scope(sensor_key: str, *, leftover_shape: bool) -> None:
    """Say that a confirm took nothing, in the terms its own shape allows.

    Two shapes, two different statements, and the difference is what the user
    is left holding rather than the wording. The still-present shape strands
    nothing: the device is on the account and reporting, so a row that really is
    dead is offered again on the next card. The departed-key shape strands its
    rows for as long as the card stays gone, which is now until the next
    session raises one rather than for good.

    That is why the departed line no longer names a manual entity-registry
    step. It used to, and correctly: the card was withdrawn on unload and could
    never be raised again, so an empty confirm was the user's last chance at
    those rows. The card is persistent now and carries its own offer, so an
    empty scope here means this confirm found nothing, not that nothing will
    ever be offered again. Telling the user to go to the registry by hand would
    be sending them to do work the next card will do for them.

    Either way this runs where Home Assistant has already deleted the fixable
    issue on flow completion: the user pressed a button that said it would
    remove entities, the card vanished, and nothing happened. The log line is
    the only trace left, which is why there is one on both shapes.

    Neither line names a cause. Several routes reach an empty scope and this
    cannot tell them apart, so the counts that separate them are logged by the
    caller that derived it.
    """
    if leftover_shape:
        _LOGGER.info(
            "No leftover rows were in scope for sensor key %s by the time its removal was confirmed, "
            "so no entity was removed and its device row was left alone",
            sensor_key,
        )
        return
    _LOGGER.warning(
        "Nothing was in scope for sensor key %s by the time its removal was confirmed, so no entity was "
        "removed and its device row was left alone. Its card is offered again while the rows are still there",
        sensor_key,
    )


def _take_doomed_rows(registry, rows, doomed) -> tuple[int, set[tuple[str, str]]]:
    """Remove exactly the rows whose pair is in ``doomed``, and report the misses.

    The one entity-removal call site on this path, and the reason it is one: a
    second would be a second place to acquire, or lose, the exact-pair match
    that keeps this from reasoning about what a unique_id looks like. Both
    scopes the caller can build are answered by this same loop.

    Returns the number removed and the pairs whose removal raised. A miss is
    debug rather than an abort, because one row the registry refuses does not
    make the rest of the confirm wrong, and the caller decides what a miss
    costs the bookkeeping.
    """
    removed = 0
    failed: set[tuple[str, str]] = set()
    for row in rows:
        entity_id = getattr(row, "entity_id", "") or ""
        # Derived from the entity_id rather than read off a domain attribute,
        # because that is how Home Assistant itself derives it and it holds for
        # any row shape the registry hands back. A row with no dot yields the
        # whole string, which matches no adder domain and is therefore skipped.
        row_key = (entity_id.split(".", 1)[0], getattr(row, "unique_id", None))
        if row_key not in doomed:
            continue
        try:
            registry.async_remove(row.entity_id)
            removed += 1
        except Exception as exc:
            failed.add(cast(tuple[str, str], row_key))
            _LOGGER.debug("Failed to remove orphaned entity %s: %s", getattr(row, "entity_id", None), exc)
    return removed, failed


def _drop_removed_bookkeeping(
    sensor_key: str,
    resolved: list,
    ledger_pairs: Collection[tuple[str, str]],
    doomed: frozenset[tuple[str, str]],
    failed: set[tuple[str, str]],
) -> None:
    """Drop the late adders' bookkeeping for a departed key, holding what survived.

    Split out of _remove_orphaned_key_rows' departed-key half so the sweep
    reads as its two steps, the device row and then the ledgers, rather than
    as one nested block. Reached only from there, and only on the
    departed-key shape: on the still-present shape every line here would be
    wrong rather than merely unnecessary, which is why the shape test stays
    with the caller and this is never called speculatively.

    Forgotten at the same moment the rows go, and only then. It still runs
    when the sweep removed nothing, because a row that was already absent
    from the fetch leaves the bookkeeping as the only thing left to correct.
    An id whose removal was attempted and raised is held rather than
    released: that row is still registered and still holds its unique_id, and
    releasing it would let a returning device offer a live unique_id a second
    time, which Home Assistant rejects outright.

    Held per id rather than per key wherever the adder's own bookkeeping can
    express it, which is not uniform across the three. LateEntityAdder, used
    by the binary_sensor, number, select, update and valve platforms and the
    sensor Battery State entity, is id-indexed on both halves, so a partial
    failure costs it only the ids it names and a returning key gets every
    other entity back without a reload.
    _LateSensorEntityAdder's two add-once marks are the sensor key itself, so
    it holds a key with any failed row whole; that is the coarser cost and
    the recoverable one, since a returning key gains nothing there until a
    reload while releasing a live id is a collision Home Assistant answers by
    dropping the entity.

    kept_ids is scoped by the adder's declared domain, so the two sensor
    adders both see a failed sensor id. That is safe, because each adder's
    forget intersects it with the ids that adder holds.
    """
    if failed:
        _LOGGER.warning(
            "Kept the bookkeeping for %d leftover row(s) under sensor key %s: they could not be removed and still "
            "hold their unique ids, so the card is offered again and a retry can take them. If the device returns "
            "first, reload the integration or it will come back with an incomplete entity set",
            len(failed),
            sensor_key,
        )
    # A ledger id this sweep never attempted is held exactly like one it
    # attempted and failed, and for the identical reason: its row is still
    # registered and still holds its unique_id. The two arrive here by
    # different routes, which is why neither can replace the other. A
    # failure is a row this sweep reached for and could not take; an
    # untouched pair is a row the card never named, because the ledger
    # gained it after the card was raised or because the adder's domain was
    # unreadable at the moment the offer was published. Forgetting either
    # one would release a live unique_id, which Home Assistant answers by
    # dropping the returning entity.
    #
    # Empty in the ordinary case, on both shapes: the still-present shape
    # resolves no ledger pairs at all, and the departed-key shape's offer
    # contains the whole of the ledger it reads back. That offer is wider than
    # the ledger now, since it also carries rows nothing in this session
    # emitted, but a wider offer can only shrink this set and never grow it:
    # a pair with no adder behind it has no bookkeeping to hold or drop.
    untouched = frozenset(ledger_pairs) - doomed
    if untouched:
        _LOGGER.debug(
            "Holding the bookkeeping for %d ledger row(s) under sensor key %s that this card never offered",
            len(untouched),
            sensor_key,
        )
    held = failed | untouched
    # resolved rather than adders: see the note at its construction. An adder
    # the resolve loop skipped kept every row it holds, so it keeps its
    # bookkeeping too.
    for adder in resolved:
        try:
            kept_ids = frozenset(unique_id for domain, unique_id in held if domain == adder.domain)
            adder.forget(sensor_key, kept_ids)
        except Exception as exc:
            _LOGGER.debug("Could not forget sensor key %s on a late adder: %s", sensor_key, exc)


def _remove_orphaned_key_rows(
    hass: HomeAssistant,
    entry: ConfigEntry,
    sensor_key: str,
    offered_pairs=frozenset(),
    *,
    leftover_shape: bool = False,
) -> int:
    """Remove one sensor key's leftover rows, in the shape the caller names.

    The only removal executor on this path, reached only from the fix flow's
    confirm step, which is reached only after a human submits the form.

    ``offered_pairs`` is the scope on both shapes, and the caller has already
    narrowed it to what its own shape allows: the still-present shape hands in
    the intersection of the card's offer with a fresh re-derivation, and the
    departed-key shape hands in the card's offer after checking the key has not
    returned. Nothing here widens either of them.

    That is a change on the departed-key shape, which used to resolve the whole
    of this session's ledger for the key. The ledgers are still read, but only
    to decide whose bookkeeping may be dropped below, because a card can now
    outlive the session that raised it and a restored one has no ledger at all.
    The guarantee moves with it, from "no row this session's adders emitted" to
    "no row this card named"; both are exact-pair lists and neither reasons
    about the shape of a unique_id.

    ``leftover_shape`` still has to be a parameter rather than a reading of the
    pairs, because the two shapes are not interchangeable at the points below
    where they diverge. An empty scope is a real and expected outcome on either
    of them -- every offered row recovered, or the key came back -- and the
    device-row release and the ledger bookkeeping belong to the departed shape
    alone. Inferring the shape from emptiness would release the device row of a
    device that is on the account and reporting.

    Scoped by two independent guards either way: the registry lookup is
    config-entry scoped, so there is no whole-registry scan, and every removal
    is an exact (domain, unique_id) pair match rather than any reasoning about
    what a unique_id looks like.

    On the departed-key shape the sub-device's own device registry row goes
    too, but only once it carries no entity for this config entry. Removing the
    entity rows alone would leave an empty device card on the user's device
    page, which is a different cosmetic defect rather than a fix.

    Never raises: the entry store read, both registry lookups, each row
    removal and each adder's bookkeeping drop are guarded independently,
    because this runs inside a Repairs flow step.
    """
    try:
        entry_store = hass.data[DOMAIN][entry.entry_id]
    except Exception as exc:
        _LOGGER.debug("Entry store unreadable; removing nothing for sensor key %s: %s", sensor_key, exc)
        return 0

    doomed = frozenset(offered_pairs or ())
    ledger_pairs: AbstractSet[tuple[str, str]]
    resolved: list
    if leftover_shape:
        # `resolved` is empty on purpose and is what leaves the forget loop
        # below a no-op: not one of these pairs is in any adder's bookkeeping,
        # so there is nothing to drop, and dropping anything would release
        # unique ids that live entities on this present device still hold.
        ledger_pairs, resolved = frozenset(), []
    else:
        # Read for the bookkeeping rather than for the scope. `resolved` is the
        # only population the forget below may touch, and `ledger_pairs` is what
        # tells that forget which of an adder's ids this sweep never attempted.
        # A restored card has no ledger for its key, so both come back empty and
        # the forget is correctly a no-op: there is no bookkeeping left to drop.
        ledger_pairs, resolved = _resolve_doomed_rows(late_adders(entry_store), sensor_key)

    if not doomed:
        _log_empty_removal_scope(sensor_key, leftover_shape=leftover_shape)
        return 0

    registry, rows = _fetch_registry_rows(
        er.async_get, er.async_entries_for_config_entry, hass, entry, "the orphaned entity sweep"
    )
    if registry is None:
        return 0

    # `failed` holds the ids whose registry row this sweep tried and could not
    # take. They are what decides whether the bookkeeping may be dropped below:
    # a row that raised is still registered, still holds its unique_id, and
    # releasing that id would let a returning key offer it a second time.
    removed, failed = _take_doomed_rows(registry, rows, doomed)

    # Everything from here to the final count belongs to the departed-key shape
    # alone, and on the still-present shape each of these would be wrong rather
    # than merely unnecessary. The device row still represents a device the
    # current poll lists, so releasing it would take a live device's page. The
    # ledgers hold none of these pairs, so the held-bookkeeping warning would
    # describe bookkeeping that does not exist, and a forget would release
    # unique ids that live entities still hold. A row this sweep failed to
    # remove is already logged at debug inside the loop above, and it still
    # reads unbacked, so its card is offered again on a later update.
    if not leftover_shape:
        _release_emptied_device_row(hass, entry, sensor_key)

        # The ordering above matters in both directions. Moving this forget
        # ahead of the device half would drop the ledger while the emptiness test
        # still needs the entity ids it resolved from; moving the device removal
        # ahead of the entity removals would make the emptiness test trivially
        # false and take nothing at all.
        _drop_removed_bookkeeping(sensor_key, resolved, ledger_pairs, doomed, failed)

    # Carries the key and an integer count only, never a cloud-supplied
    # string, matching the log discipline the coordinator's counting side uses.
    _LOGGER.info("Removed %d leftover entity row(s) for sensor key %s", removed, sensor_key)
    return removed


def _hub_identity(identifier: str) -> tuple[str, str | None] | None:
    """Split a hub device identifier into (hid, mid), or None if it is not one.

    Accepts both shapes on purpose. The old shape hub_{hid} yields a mid of
    None; the migrated shape hub_{hid}_{mid} yields both. Anything else,
    including every sub-device identifier (which carries no hub_ prefix) and a
    hub_-prefixed value that is neither shape, returns None.

    Recognising the migrated shape is what makes an interrupted run
    recoverable. The two registries save on independent debounced timers, so a
    crash can flush the device half without the entity half; a helper that only
    knew the old shape would skip that hub on the retry and strand its entity
    rows in the old shape permanently, with the version boundary already burned.

    Takes a str. Both call sites pass `_domain_sensor_key(row) or ""`, which is
    a str on every path, so no isinstance test is needed or wanted here.
    """
    if not identifier.startswith(_HUB_IDENTIFIER_PREFIX):
        return None
    remainder = identifier[len(_HUB_IDENTIFIER_PREFIX) :]
    if remainder and "_" not in remainder:
        return remainder, None
    parts = remainder.split("_")
    if len(parts) == 2 and all(parts):
        return parts[0], parts[1]
    return None


def _hub_row_identity(row) -> tuple[str, str | None] | None:
    """Return the (hid, mid) a device row's DOMAIN identifier carries, or None."""
    return _hub_identity(_domain_sensor_key(row) or "")


def _resolve_hub_mid(hub_row, hid: str, entity_rows: list, device_rows: list) -> str | None:
    """Recover a hub's mid from registry state alone, or None.

    The config entry does not store the mid and no cloud call is available
    here, because the migration runs before any coordinator or platform exists.
    Two ordered sources, both already on disk:

      1. A sub-device parented to this exact device row. Its identifier is
         {hid}_{mid}_{addr}, and the mid in it is this hub's. Scoped to this
         row, so it stays unambiguous in a home holding several hubs, and it
         names the hub the sub-devices actually hang off.
      2. The connectivity entity's unique id, which has carried both segments
         since it shipped. This source is second because it is ambiguous where
         the first is not: both hubs in a two-hub home wrote one shared
         hub_{hid} device row but two connectivity rows, so this source alone
         would assign the surviving row to whichever hub registry iteration
         reached first.

    Every candidate must be a decimal integer before it is used at all, and the
    tie-break is numeric. Both rules matter. The candidates from source 2 are
    substrings sliced out of persisted unique ids, so a numeric sort key over
    an unfiltered candidate raises, and this function is called outside the
    per-row guards, which would turn the whole entry into a migration error. A
    lexical sort would meanwhile order "10" before "9" and disagree with the
    residual sweep's tie-break over the same home. A dropped candidate simply
    does not exist as far as the caller is concerned.

    What the losing hub in a two-hub home loses, and what it does not:

      - The device row. It loses nothing it had, because it never had a row of
        its own; both hubs shared this one. On the next setup it registers a
        fresh row under its own identifier with a default name and no area, and
        its sub-devices re-parent through the ordinary DeviceInfo path. Two
        device pages either way.
      - The entity rows. These were not shared. rainpoint_hub_{hid}_mac and its
        siblings were registered by whichever hub Home Assistant accepted
        first, and that is the hub whose readings sit in the recorder history
        behind them. Neither source knows which hub wrote them, so when this
        picks the other one, all eight rows are silently re-attributed: each row
        keeps its identity and its history, but the hub it represents changes,
        and the hub that produced that history gets fresh empty rows on the next
        start. Nothing detects this and nothing repairs it. It is accepted
        because the registry carries no record of which hub wrote a row, which
        is the defect this migration exists to stop creating.
    """
    for row in device_rows:
        parts = (_domain_sensor_key(row) or "").split("_")
        if getattr(row, "via_device_id", None) == hub_row.id and len(parts) == 3 and parts[0] == hid and parts[1].isdigit():
            return parts[1]

    prefix = f"{_HUB_UNIQUE_ID_PREFIX}{hid}_"
    suffix = "_connectivity"
    candidates = []
    for row in entity_rows:
        unique_id = getattr(row, "unique_id", "") or ""
        middle = unique_id[len(prefix) : -len(suffix)]
        if unique_id.startswith(prefix) and unique_id.endswith(suffix) and middle.isdigit():
            candidates.append(middle)
    return min(candidates, key=int) if candidates else None


def _migrate_hub_entity_unique_ids(registry, entity_rows: list, hid: str, mid: str) -> None:
    """Move this hub's old-shape entity rows onto the {hid}_{mid} spelling.

    Rows are selected by exact membership in _HUB_MIGRATABLE_SUFFIXES. That
    closed set covers a repeat run (whose remainder is already {mid}_{suffix}),
    a partially completed run, the sibling hub's connectivity row, and any
    future id shape added to this namespace, all by construction rather than by
    a rule about what a remainder looks like.

    A collision skips the row and continues. The registry raises ValueError
    when the target unique id is already taken; the losing row is left intact
    rather than removed, because removing it would destroy the recorder history
    and customizations this migration exists to preserve. The exception is
    caught narrowly rather than as a bare Exception: this is a known outcome
    with a known meaning, not a degraded sweep.
    """
    prefix = f"{_HUB_UNIQUE_ID_PREFIX}{hid}_"
    for row in entity_rows:
        unique_id = getattr(row, "unique_id", "") or ""
        if not unique_id.startswith(prefix):
            continue
        remainder = unique_id[len(prefix) :]
        if remainder not in _HUB_MIGRATABLE_SUFFIXES:
            continue
        target = f"{prefix}{mid}_{remainder}"
        try:
            registry.async_update_entity(row.entity_id, new_unique_id=target)
            _LOGGER.debug("Re-keyed hub entity %s to %s", row.entity_id, target)
        except ValueError as exc:
            _LOGGER.warning(
                "Could not re-key hub entity %s to %s; leaving it on its old id: %s",
                row.entity_id,
                target,
                exc,
            )


def _move_hub_device_row(registry, row, hid: str, mid: str) -> bool:
    """Re-key one hub device row in place; return whether it now carries the pair.

    Re-keying identifiers leaves device.id unchanged, so every already
    registered sub-device's via_device_id keeps resolving and no via_device
    sweep is needed anywhere.

    The failure log is at warning, not debug, and names the row it left behind.
    The realistic cause is another row already holding the target identifier,
    which leaves the user with two device pages for one hub: the original
    keeping its area, its user-set name and every parented sub-device while
    carrying an identifier nothing writes any more, and the new one carrying
    the live entities. The device registry offers no in-place merge, so nothing
    repairs that automatically, and a debug line would make it invisible on a
    default install.
    """
    target = f"{_HUB_IDENTIFIER_PREFIX}{hid}_{mid}"
    try:
        registry.async_update_device(row.id, new_identifiers={(DOMAIN, target)})
        return True
    except Exception as exc:
        _LOGGER.warning(
            "Could not re-key hub device row %s (device id %s) to %s; it stays on its old identifier: %s",
            _domain_sensor_key(row),
            getattr(row, "id", None),
            target,
            exc,
        )
        return False


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Move hub identity from the home id to the {hid}_{mid} pair, in place.

    Three hub-level platforms build one entity per real hub while the id inside
    carries only the home id, so a second hub in one home produces duplicate
    unique ids and Home Assistant drops the second hub's entities silently.
    This runs once, at the config-entry version boundary, before any platform
    sets up.

    Ordering matters: the device row moves before that hub's entity
    rows. Reversing it creates a second hub device row and abandons the
    original along with its area, its user-set name and every sub-device
    parented to it.

    The entity pass is reachable from either identifier shape, and is a sibling
    of the device pass rather than nested inside it. The two registries save on
    independent debounced timers, so a crash can flush the device half without
    the entity half; a retry that required the row to still be old-shape would
    strand those entity rows forever, with the version already burned.

    A unique-id collision skips that row and logs; it never deletes the losing
    row and never aborts the loop. The mid is recovered from registry state
    because the config entry does not carry it and no cloud call is available
    this early.

    A False return is expensive and is reserved for the one case where nothing
    at all was read. Home Assistant sets the entry to MIGRATION_ERROR and does
    not call async_setup_entry, so the integration does not load for that
    session at all, every entity goes unavailable, and the integrations page
    shows a migration failure. It is a retry, but not a quiet one, which is
    exactly why a hub whose mid cannot be resolved does not use it: that hub is
    left untouched and finished later by _complete_hub_identity_rekey, from the
    coordinator's own hub record.
    """
    entity_registry, entity_rows = _fetch_registry_rows(
        er.async_get, er.async_entries_for_config_entry, hass, entry, "the hub identity migration"
    )
    device_registry, device_rows = _fetch_registry_rows(
        dr.async_get, dr.async_entries_for_config_entry, hass, entry, "the hub identity migration"
    )
    # One combined test rather than two sequential ones: either registry being
    # unreadable means the same thing and takes the same exit.
    if entity_registry is None or device_registry is None:
        return False

    working_set = []
    for row in device_rows:
        identity = _hub_row_identity(row)
        if identity is not None:
            working_set.append((row, identity[0], identity[1]))

    for row, hid, mid in working_set:
        if mid is None:
            mid = _resolve_hub_mid(row, hid, entity_rows, device_rows)
            if mid is None:
                _LOGGER.warning(
                    "Could not resolve the mid for hub device %s; leaving it on its old identity until a poll supplies one",
                    _domain_sensor_key(row),
                )
                continue
            if not _move_hub_device_row(device_registry, row, hid, mid):
                # Leave this hub's entity rows alone so the row set stays
                # internally consistent.
                continue
        _migrate_hub_entity_unique_ids(entity_registry, entity_rows, hid, mid)

    # Home Assistant does not write the version itself; an integration that
    # omits this re-runs its migration on every restart.
    hass.config_entries.async_update_entry(entry, version=2)
    return True


def _resolve_residual_hub_mid(row, hid: str, real_hubs: list, entity_rows, device_rows) -> str | None:
    """Resolve one old-shape hub row's mid, preferring the registry-backed sources.

    The coordinator's own record is the authoritative source and the one the
    migration could not reach, because it ran before any coordinator existed. It
    is consulted only as a fallback so the registry-backed answer wins where
    both exist, which keeps this path and _resolve_hub_mid from ever picking
    different hubs for the same home.

    Same isdigit filter and same numeric tie-break as _resolve_hub_mid. The
    filter earns its place twice over: it stops a non-numeric segment reaching
    key=int, and it stops a negative mid winning a minimum tie-break outright.
    hid is an int on a coordinator record and a str off an identifier, so both
    sides are normalized before they meet.
    """
    candidates = [str(hub.get("mid")) for hub in real_hubs if str(hub.get("hid")) == hid and str(hub.get("mid")).isdigit()]
    return _resolve_hub_mid(row, hid, entity_rows, device_rows) or (min(candidates, key=int) if candidates else None)


def _residual_mid_decline_reason(hid: str, real_hubs: list) -> str:
    """Say why no candidate mid qualified for this hid, in one fixed phrase.

    The decline below is the only durable signal a hub that never resolves
    ever produces, and until now it named the hid and stopped, so the two
    conditions behind it were indistinguishable in a log. They call for
    opposite responses: waiting is right for one and useless for the other.

    Absent from this poll is transient by construction. A getDeviceByHid
    response can omit a hub the previous poll listed, which is the whole reason
    this sweep re-runs on updates rather than once at setup, so the deferral
    the message promises is real and the next poll may well supply the mid.

    A record that is present but carries a mid this sweep cannot read is
    permanent until the cloud changes it. `device.py` writes that mid into the
    hub identifier and every unique id with no guard, while this sweep filters
    candidates through `str(mid).isdigit()`, so the hub is used and declined at
    once and no later poll will resolve it on its own.

    Two outcomes rather than three: a hid with any readable mid resolves, so
    the caller never reaches here for it. Both phrases are fixed strings, so no
    cloud value rides into the log on this path.
    """
    for_hid = [hub for hub in real_hubs if str(hub.get("hid")) == hid]
    if not for_hid:
        return "no record for it in this poll"
    return "its record carries a mid that is not a decimal integer"


def _log_residual_mid_decline(hid: str, warned_hids: set[str] | None, reason: str) -> None:
    """Log a hub whose mid no source could supply, loudly once and quietly after.

    warned_hids is the caller's closure-local record of which hids have already
    been announced. The first decline for a hid is a WARNING, because a hub that
    never resolves stays split across two device rows permanently and the
    version boundary is already burned; every later decline is DEBUG, because
    there can be one per coordinator update, forever.

    A caller passing None owns no closure to dedupe against (a direct test call,
    say), so it gets the WARNING every time rather than silent DEBUG. Announcing
    twice is a much cheaper failure than announcing never.

    reason comes from _residual_mid_decline_reason and rides both levels, not
    only the loud one: a hub can be absent on one pass and unreadable on the
    next, and the repeat line is the only place that change is visible once the
    hid has already been announced.
    """
    if warned_hids is not None and hid in warned_hids:
        _LOGGER.debug("No mid available for hub %s this pass (%s); leaving it for a later poll", hid, reason)
        return
    if warned_hids is not None:
        warned_hids.add(hid)
    _LOGGER.warning(
        "No mid available yet for hub %s (%s); its identity re-key is deferred until a later poll supplies one",
        hid,
        reason,
    )


def _residual_old_shape_hids(device_registry, examined: list) -> frozenset[str]:
    """Re-read the rows this pass touched and report which are still old-shape.

    Derived by re-reading what the registry actually holds, never from a tally
    of attempted moves. A hub whose device move raised was attempted and did not
    move; a set built from intent would omit it, report nothing outstanding, and
    let the caller latch shut with that hub's identity permanently split across
    two device rows.
    """
    residual = set()
    for row in examined:
        identity = _hub_row_identity(device_registry.async_get(row.id) or row)
        if identity is not None and identity[1] is None:
            residual.add(identity[0])
    return frozenset(residual)


def _complete_hub_identity_rekey(
    hass: HomeAssistant,
    entry: ConfigEntry,
    coordinator,
    warned_hids: set[str] | None = None,
) -> frozenset[str] | None:
    """Finish the hub identity re-key for any hub the migration could not resolve.

    This is the residual half of the version-boundary migration, not a
    replacement for it: async_migrate_entry still owns the mechanism and does
    the work on every install whose mid it can read off the registries. This
    exists because ConfigEntry.async_migrate returns early once the version
    matches, so a hub left unresolved there would keep its old ids permanently,
    behind one warning line nobody reads.

    warned_hids tracks, per config entry, which hids have already had their
    decline logged at WARNING. The caller (_complete_hub_identity_rekey_on_updates)
    owns this set as closure-local state and passes it in on every call, so the
    first decline for a given hid is loud and every later one -- of which there
    can be one per coordinator update, forever, until a poll supplies a mid --
    stays at DEBUG. A caller that passes None (e.g. a direct test call) gets a
    WARNING on every decline instead of silent DEBUG; there is no closure to
    dedupe against.

    The first pass must stay ahead of the platform forward. Placed after it, the
    platforms would already have created a second hub device row under the new
    identifier and fresh entity rows under the new unique ids, losing exactly
    the history the migration exists to preserve.

    Candidate mids come only from hub records that pass is_hub_record. The
    coordinator injects hid into every top-level record the cloud returns and
    filters nothing, and the Bluetooth wrapper record is kept in that list on
    purpose so its sub-devices stay discoverable. Wrapper records carry a mid,
    so an unfiltered candidate list would re-key the hub device row to the
    wrapper's mid on a single-hub home with a paired Bluetooth valve, and the
    lowest-mid tie-break would make it deterministic rather than rare.

    Returns three states, and the two falsy ones must never be collapsed:

      - None: could not look. A registry was unreadable, or the read of the
        coordinator's hub records raised. Nothing was decided, so nothing may
        be concluded.
      - A non-empty frozenset: looked, and these hids are still old-shape.
      - An empty frozenset: looked, and there is nothing outstanding. This is
        the only state that may close the caller's latch.

    An empty frozenset is a positive claim that this pass found nothing left to
    do; None asserts only that it could not look. Treating the second as the
    first would close the latch on an observation that was never made, with the
    version boundary already burned.

    Never raises, like the two sweeps beside it.
    """
    device_registry, device_rows = _fetch_registry_rows(
        dr.async_get, dr.async_entries_for_config_entry, hass, entry, "the residual hub identity re-key"
    )
    entity_registry, entity_rows = _fetch_registry_rows(
        er.async_get, er.async_entries_for_config_entry, hass, entry, "the residual hub identity re-key"
    )
    if device_registry is None or entity_registry is None:
        return None

    hub_records = _read_current_hubs(coordinator)
    if hub_records is None:
        return None
    real_hubs = [hub for hub in hub_records if is_hub_record(hub)]

    examined = []
    for row in device_rows:
        identity = _hub_row_identity(row)
        if identity is None or identity[1] is not None:
            continue
        hid = identity[0]
        examined.append(row)

        mid = _resolve_residual_hub_mid(row, hid, real_hubs, entity_rows, device_rows)
        if mid is None:
            _log_residual_mid_decline(hid, warned_hids, _residual_mid_decline_reason(hid, real_hubs))
            continue
        if _move_hub_device_row(device_registry, row, hid, mid):
            _migrate_hub_entity_unique_ids(entity_registry, entity_rows, hid, mid)

    return _residual_old_shape_hids(device_registry, examined)


def _complete_hub_identity_rekey_on_updates(hass: HomeAssistant, entry: ConfigEntry, coordinator) -> None:
    """Run the residual re-key now, then again on updates until it is settled.

    A setup-time pass alone is one-shot per setup, and this one's input can be
    absent at first-refresh time: a getDeviceByHid response can omit a hub the
    previous poll listed, and the coordinator builds its hub list purely from
    that response. A first refresh landing inside such an outage would strand
    the residual hub until the next restart, which on a Home Assistant install
    can be months.

    Diverges from the parenting reconcile's listener in one direction and
    converges on it in another. It arms less often: that one arms
    unconditionally, this one arms nothing at all on an install whose setup pass
    positively found no residual, which is essentially every install. Once
    armed it gates the same way, on the input having actually changed, rather
    than re-reading both registries on every notification. Both matter because
    listeners fire on every pushed frame as well as every poll.

    Gating on the hub mapping loses nothing; it is not a cost-for-correctness
    trade. Neither registry-backed source can newly resolve while the hub row is
    still old-shape. A sub-device cannot acquire a link to it, because the
    via_device tuple it emits names the migrated identifier and Home Assistant
    writes UNDEFINED for a via device that does not exist. The connectivity
    entity cannot appear either, because it is built only by one-shot platform
    setup from a record that would already have resolved the hid on the setup
    pass. So the coordinator's hub list gaining a real record for that hid is
    the only event that can change the answer, and that is what the gate
    watches.

    The listener's later runs may land after the platform forward even though
    the first pass must not, and that is safe by registration order rather than
    by any blanket claim that entity creation is one-shot: it is one-shot for
    the hub platforms, but sensor.py, valve.py and number.py all carry late
    adders that create sub-device entities on later polls. This wrapper
    registers before the forward and those adders register from inside it, and
    coordinator listeners fire in registration order, so the re-key runs ahead
    of every adder on every update. If one ever did run first anyway, an
    unresolvable via_device is UNDEFINED, which the device-update path skips, so
    an existing parent link is preserved rather than cleared; and a competing
    new-shape row would make async_update_device raise into the per-row guard,
    leaving both rows intact rather than merging or dropping either.

    All per-setup state is closure-local. This integration permits more than one
    config entry, and a module-level latch would let one entry's clean pass
    permanently silence another's residual sweep, invisibly on every
    single-account install. warned_hids joins pending and last_hub_mids as a
    third piece of that closure-local state: it is what turns the very first
    decline for a given hid, on this entry, into a WARNING instead of a DEBUG
    line silent from its first run, without making every later update log one
    too.
    """
    warned_hids: set[str] = set()
    pending = _complete_hub_identity_rekey(hass, entry, coordinator, warned_hids)
    # Seeded from the same snapshot the pass above acted on, so the first update
    # cannot re-present an unchanged mapping as changed.
    last_hub_mids = frozenset(
        (str(hub.get("hid")), str(hub.get("mid"))) for hub in (_read_current_hubs(coordinator) or []) if is_hub_record(hub)
    )

    @callback
    def _on_coordinator_update() -> None:
        """Re-run the residual re-key only when its one possible input changed."""
        nonlocal pending, last_hub_mids
        if pending == frozenset():
            return
        current_hub_mids = frozenset(
            (str(hub.get("hid")), str(hub.get("mid"))) for hub in (_read_current_hubs(coordinator) or []) if is_hub_record(hub)
        )
        # `pending is None` means the previous pass could not look, so no change
        # to the hub list would signal that a retry is worthwhile.
        if pending is None or current_hub_mids != last_hub_mids:
            pending = _complete_hub_identity_rekey(hass, entry, coordinator, warned_hids)
        # Assigned on every update, not only on the ones that swept, so a hub
        # that vanishes and returns counts as changed again.
        last_hub_mids = current_hub_mids

    # Armed unless this pass positively observed that nothing is left to do. A
    # bare truthiness test here would leave a pass that could not read a
    # registry unarmed, concluding from an observation it never made.
    if pending != frozenset():
        entry.async_on_unload(coordinator.async_add_listener(_on_coordinator_update))


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up RainPoint from a config entry."""
    session = async_get_clientsession(hass)

    area_code = entry.data["area_code"]
    email = entry.data["email"]
    password = entry.data["password"]

    domain_data = hass.data.setdefault(DOMAIN, {})
    entry_store = domain_data.setdefault(entry.entry_id, {})
    # Snapshot options so the update listener can distinguish an options change
    # (which needs a reload) from a data-only change like token persistence.
    entry_store["options_snapshot"] = dict(entry.options)

    # Reuse the client across ConfigEntryNotReady retries. Home Assistant does
    # not unload the entry between retries, so keeping one client preserves its
    # login cooldown: a throttle armed on one attempt makes the next attempts
    # fast-fail without a network call, instead of a fresh client hammering the
    # rate-limited login endpoint every few seconds.
    client = entry_store.get("client")
    if client is None:
        client = RainPointClient(area_code, email, password, session)
        client.restore_tokens(entry.data)
        # Persist rotated tokens so a later restart/reload/retry reuses a valid
        # token rather than logging in again. Registered once on the client we
        # keep; retries reuse it without re-registering.
        client.register_relogin_listener(lambda: _persist_tokens(hass, entry, client))
        # A reload builds a new client from the entry data, so an expiry the
        # running client knows is dead has to reach that data, or the reload
        # replays the dead token and the user is told setup failed.
        client.register_token_invalidated_listener(lambda: _persist_tokens(hass, entry, client))
        entry_store["client"] = client

    # Simple: one coordinator per config entry
    from .coordinator import RainPointCoordinator

    coordinator = RainPointCoordinator(hass, client, entry)

    await coordinator.async_config_entry_first_refresh()

    # A brand-new client that had to log in here holds a fresh token the relogin
    # listener did not persist (it only fires when a prior token was already
    # held), so persist whatever we now hold.
    _persist_tokens(hass, entry, client)

    entry_store["coordinator"] = coordinator

    # Both passes below run after the coordinator's first refresh, so the
    # sensor records they read are already populated, and before any platform
    # is forwarded, so this first pass of each cannot race a platform adding
    # entities. That is all there is to the generic sweep, which runs
    # once. The parenting pass also arms a listener, and its later runs do
    # share updates with the late entity adders in sensor.py, valve.py and
    # number.py. They are ordered by listener registration, not by platform
    # forwarding: this listener is registered first, so it runs first, and the
    # adders' DeviceInfo omits via_device for an unparented record anyway.
    # Ahead of the platform forward for the same reason, and more sharply: this
    # is the window in which no DeviceInfo has been written yet this session, so
    # a hub the version-boundary migration could not resolve is re-keyed before
    # any platform can create a second device row under the new identifier.
    # The third wrapper belongs here rather than after the forward for the
    # ordering reason above: the late adders register their listeners from
    # inside that forward, so registering this one first is what puts the
    # orphaned-entity sweep ahead of every adder on every later update, and it
    # is also where each adder publishes itself for the sweep to read.
    _complete_hub_identity_rekey_on_updates(hass, entry, coordinator)
    _remove_stale_generic_entities(hass, entry, coordinator)
    _remove_withdrawn_probe_entities(hass, entry)
    await _async_remove_withdrawn_probe_store(hass)
    _reconcile_sub_device_parents_on_updates(hass, entry, coordinator)
    _refresh_device_registry_fields_on_updates(hass, entry, coordinator)
    _sync_orphaned_entity_issues_on_updates(hass, entry, coordinator)

    # An options change (e.g. toggling push) reloads through the existing
    # unload->setup path, no bespoke start/stop code path needed.
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    push_hub_identity_unresolved = False
    # An entry that has stored a value keeps it: dict.get returns the stored
    # value, so a deliberate opt-out survives with no migration. An entry that
    # has never submitted the options form -- every entry that has never opened
    # Configure, upgrading installs included -- now gets push.
    if entry.options.get(CONF_PUSH_ENABLED, True):
        hub_device_name, hub_product_key, hub_mid, hub_hid = _resolve_hub_identity(coordinator)
        if hub_device_name and hub_product_key:
            mqtt_client = RainPointMqttClient(
                hass.loop,
                client,
                hub_device_name,
                hub_product_key,
                coordinator=coordinator,
                hub_mid=hub_mid,
                hub_hid=hub_hid,
                executor_job=hass.async_add_executor_job,
            )
            hass.data[DOMAIN][entry.entry_id]["mqtt_client"] = mqtt_client
            coordinator.push_active = True
            # Registered immediately after construction so it fires even if a
            # later setup step raises.
            entry.async_on_unload(mqtt_client.async_disconnect)
            # An HTTP re-login must trigger an immediate MQTT credential
            # re-fetch + reconnect -- the supervisor never keeps running on
            # credentials the HTTP layer has superseded.
            client.register_relogin_listener(mqtt_client.on_http_relogin)
            # Liveness watchdog: surfaces a silently dead push channel as a
            # repair issue. Detection-only -- it never reconnects and never
            # changes the poll cadence. Torn down alongside the client on unload.
            from .repairs import RainPointPushWatchdog

            # The coordinator is handed over so the watchdog can tell a dead push
            # channel apart from an unreachable cloud, and is read for nothing
            # else.
            watchdog = RainPointPushWatchdog(hass, entry, mqtt_client, coordinator=coordinator)
            hass.data[DOMAIN][entry.entry_id]["watchdog"] = watchdog
            entry.async_on_unload(watchdog.async_stop)
            watchdog.start()
            # Backgrounded and never awaited: a broker-unreachable failure must
            # never block or fail config-entry setup. Polling
            # already has entities covered via async_config_entry_first_refresh.
            hass.async_create_background_task(mqtt_client.async_start(), name="rainpoint_mqtt_start")
        else:
            _LOGGER.warning("Push enabled but no hub was found; skipping MQTT connect")
            push_hub_identity_unresolved = True

    # Additive to the WARNING above, not a replacement: raises a Repairs card
    # when this setup pass could not resolve a usable hub identity, and clears
    # it on a resolving pass or when push is off. One evaluation site, so it
    # is called exactly once per async_setup_entry call regardless of which
    # branch above ran. Scoped to this entry's id so a second RainPoint entry
    # can never raise, clear or clobber this entry's card.
    async_sync_push_hub_identity_issue(hass, entry.entry_id, unresolved=push_hub_identity_unresolved)
    # Withdraw this entry's card on unload -- the issue registry is not per
    # config entry, so a card raised before removal would otherwise survive
    # it with no code path left to clear it. Never raises: this runs on the
    # unload path, and async_sync_push_hub_identity_issue already wraps its
    # own registry call in a try/except that logs at DEBUG on failure.
    entry.async_on_unload(lambda: async_sync_push_hub_identity_issue(hass, entry.entry_id, unresolved=False))

    # Set up services
    await async_setup_services(hass)

    # Sub-devices link to their hub by registry id, so the hub rows must exist first.
    _register_hub_devices(hass, entry, coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok


async def async_remove_config_entry_device(hass: HomeAssistant, entry: ConfigEntry, device_entry: dr.DeviceEntry) -> bool:
    """Allow the device page's Remove device only for a device RainPoint no longer lists.

    A live device would be recreated on the next reload, so a refusal raises
    with the reason the user sees: still listed, gone too recently (a hub in
    its absence window, or a key short of the Repairs card's orphan window),
    or unconfirmed because a lookup could not answer.
    """
    key = _domain_sensor_key(device_entry) or ""
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id, {}).get("coordinator")
    enumerated = _enumerated_keys_or_none(coordinator)
    try:
        hubs = coordinator.data["hubs"]
        provisional = coordinator.provisionally_absent_hub_keys()
        pending = coordinator.keys_short_of_orphan_window()
    except Exception:
        _refuse_removal("remove_device_unconfirmed")
    hub = _hub_identity(key)
    if not key or enumerated is None or not isinstance(hubs, list) or (hub is None and key.startswith(HUB_IDENTIFIER_PREFIX)):
        _refuse_removal("remove_device_unconfirmed")
    if hub is None:
        if key in enumerated:
            _refuse_removal("remove_device_still_listed")
        if key in pending or key.rsplit("_", 1)[0] in provisional:
            _refuse_removal("remove_device_recently_gone")
        return True
    hid, mid = hub

    def _covers(keys: AbstractSet[str]) -> bool:
        # A legacy hub_{hid} row (mid None) matches any key under that hid.
        return any(k.split("_")[0] == hid and (mid is None or k.split("_")[1:2] == [mid]) for k in keys)

    if _covers(enumerated | {f"{h.get('hid')}_{h.get('mid')}" for h in hubs if isinstance(h, dict)}):
        _refuse_removal("remove_device_still_listed")
    if _covers(provisional | pending):
        _refuse_removal("remove_device_recently_gone")
    return True


def _refuse_removal(translation_key: str) -> NoReturn:
    """Refuse a Remove device with a message the device page shows."""
    raise HomeAssistantError(translation_domain=DOMAIN, translation_key=translation_key)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Withdraw this entry's leftover-entity cards as the entry is removed.

    Home Assistant's removal hook, and the only withdrawal path left. These
    cards are persistent, so nothing else deletes them: a reload leaves them
    standing on purpose, and a restart restores them along with the offer their
    Submit is held to. Removal is the one event that makes an offer meaningless,
    because the rows it names go with the config entry.

    Reached through repairs' registry scan rather than through the issue
    manager, because Home Assistant unloads before it removes: by now the
    manager and the entry store have both gone, and the issue registry is the
    only place these cards still exist.

    The two poll-driven non-fixable card families need nothing here. They are
    rebuilt from every poll, are not persistent, and a removed entry simply
    stops polling. The new-generic-controls notice is the third non-fixable
    family and is not one of them: it is raised once and is persistent, so
    the registry scan takes its prefix too.
    """
    async_withdraw_entry_cards(hass, entry.entry_id)


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the entry when its options change.

    Registered as the update listener. Token persistence and the debug
    last-submission timestamp write to entry.data without touching options; a
    reload rebuilds the client and forces a fresh login against the
    rate-limited endpoint, so reload only when the options actually change.

    Reload through async_reload rather than calling unload/setup directly.
    Calling them in sequence bypasses Home Assistant's entry state machine, so
    the entry never reaches LOADED, every platform forwarded afterwards raises
    "Config entry was never loaded!" on the next unload, and setup runs outside
    the config-entry context.
    """
    store = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if store is not None and store.get("options_snapshot") == dict(entry.options):
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_supports_reconfigure(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Return True if the integration supports reconfiguration."""
    return True


def _notify(hass: HomeAssistant, notif: tuple[str, str], message: str) -> None:
    """Emit a persistent notification using a (title, notification_id) pair."""
    from homeassistant.components import persistent_notification

    title, notification_id = notif
    persistent_notification.async_create(hass, message, title=title, notification_id=notification_id)


async def _reload_one_entry(hass: HomeAssistant, entry_id: str) -> tuple[bool, str]:
    """Reload a single config entry; return (success, user-facing message)."""
    if await async_reload_integration(hass, entry_id):
        _LOGGER.info("RainPoint integration reloaded successfully via service")
        return True, "RainPoint integration reloaded successfully"
    _LOGGER.error("Failed to reload RainPoint integration via service")
    return False, _RELOAD_FAILED_MSG


async def _reload_all_entries(hass: HomeAssistant, entries) -> tuple[_ReloadStatus, str]:
    """Reload every config entry; return (status, user-facing message).

    Status is "success" when all reloaded, "partial" when some failed, "failed"
    when none reloaded.
    """
    success_count = 0
    for entry in entries:
        if await async_reload_integration(hass, entry.entry_id):
            _LOGGER.info("RainPoint integration '%s' reloaded successfully", entry.title)
            success_count += 1
        else:
            _LOGGER.error("Failed to reload RainPoint integration '%s'", entry.title)

    total = len(entries)
    if success_count == total:
        return "success", f"Successfully reloaded {success_count} RainPoint integration(s)"
    if success_count == 0:
        return "failed", f"Failed to reload all {total} RainPoint integration(s)"
    return "partial", f"Only {success_count} of {total} integrations reloaded successfully"


async def async_setup_services(hass: HomeAssistant) -> None:
    """Set up the RainPoint services."""

    async def reload_service(call) -> dict:
        """Service to reload the RainPoint integration."""
        entry_id = call.data.get("entry_id")

        if entry_id is not None:
            success, message = await _reload_one_entry(hass, entry_id)
            _notify(hass, _NOTIF_SUCCESS if success else _NOTIF_FAILED, message)
            return {"success": success, "message": message}

        entries = hass.config_entries.async_entries(DOMAIN)
        if not entries:
            message = "No RainPoint integrations found to reload"
            _LOGGER.error("No RainPoint entries found to reload")
            _notify(hass, _NOTIF_FAILED, message)
            return {"success": False, "message": message}

        status, message = await _reload_all_entries(hass, entries)
        _notify(hass, _RELOAD_STATUS_NOTIFS[status], message)
        return {"success": status == "success", "message": message}

    hass.services.async_register(
        DOMAIN,
        "reload",
        reload_service,
        # HA 2026.10 types schemas as probatio; voluptuous stays for the HA 2026.2 floor.
        schema=vol.Schema({vol.Optional("entry_id"): vol.All(cv.string, vol.Length(min=1))}),  # type: ignore[arg-type]
        supports_response=SupportsResponse.OPTIONAL,
    )


async def async_get_diagnostic_info(hass: HomeAssistant, entry: ConfigEntry) -> dict:
    """Return diagnostic information for this integration."""
    return {
        "entry_id": entry.entry_id,
        "title": entry.title,
        "domain": DOMAIN,
        "supports_reload": True,
    }


async def async_reload_integration(hass: HomeAssistant, entry_id: str) -> bool:
    """Reload the RainPoint integration."""
    _LOGGER.info("Reloading RainPoint integration: %s", entry_id)

    try:
        # Get the config entry
        entry = hass.config_entries.async_get_entry(entry_id)
        if not entry or entry.domain != DOMAIN:
            _LOGGER.error("Invalid entry for reload: %s", entry_id)
            return False

        # Reload the entry
        await hass.config_entries.async_reload(entry_id)
        _LOGGER.info("Successfully reloaded RainPoint integration")
        return True
    except Exception:
        _LOGGER.exception(_RELOAD_FAILED_MSG)
        return False
