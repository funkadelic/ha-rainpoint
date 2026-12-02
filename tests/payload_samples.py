"""Shared test payload constants for RainPoint device tests."""

# Real ASCII payload from maintainer's HTV245FRF device.
# Format: [flags],[rssi],[flags];[zone1_data]|[zone2_data]
SAMPLE_HTV245_ASCII_PAYLOAD = "1,-84,1;0,149,0,0,0,0|0,6,0,0,0,0"

# Synthetic TLV payload for HTV245FRF device (11# prefix).
# Constructed from TLV spec to exercise all code paths:
#   DP 0x18 type 0xDC value 0x01 (hub online)
#   DP 0x19 type 0xD8 value 0x01 (zone 1 open)
#   DP 0x1A type 0xD8 value 0x00 (zone 2 closed)
#   DP 0x25 type 0xAD value 0x3C00 (zone 1 duration = 60s, little-endian)
#   DP 0x26 type 0xAD value 0x0000 (zone 2 duration = 0s)
SAMPLE_HTV245_TLV_PAYLOAD = "11#18dc0119d8011ad80025ad3c0026ad0000"

# Real hex (11#) payload from a reporter's HTV345FRF (3-zone valve), all zones idle.
# Records are reordered: the two leading 0x9F usage records precede the 0x17/0xE1
# header. Unlike the HTV405FRF frame below it does carry usage records, at dp
# 0x29/0x2A/0x2B for zones 1/2/3.
SAMPLE_HTV345_TLV_PAYLOAD = (
    "11#"
    "2A9F00000000299F0000000017E1CA0019D8001AD8001BD8001D201E201F2018DC01"
    "21B70000000022B70000000023B70000000025AD000026AD000027AD00002B9F00000000"
    "FEFF0FEC4BCB19"
)

# Real hex (11#) payload from a reporter's HTV405FRF (4-zone valve), all zones idle.
# This frame carries no 0x9F usage records at all, so its zones decode with usage
# absent rather than zero.
#   DP 0x18 type 0xDC value 0x01 (hub online)
#   DP 0x19-0x1C type 0xD8 value 0x00 (zones 1-4 closed)
#   DP 0x25-0x28 type 0xAD value 0x0000 (zone 1-4 durations = 0s)
SAMPLE_HTV405_TLV_PAYLOAD = (
    "11#17E1CD0019D8001AD8001BD8001CD8001D201E201F20202018DC01"
    "21B70000000022B70000000023B70000000024B70000000025AD000026AD000027AD000028AD0000FEFF0F5B55D219"
)

# Real hex (11#) payload from a reporter's HTV445FRF (4-zone valve), all zones idle.
# Same record set as the HTV405FRF frame above, but the four 0x9F usage records
# lead the frame ahead of the 0x17/0xE1 header, and zone 4 carries a non-zero
# count (0x74 = 116) while zones 1-3 sit at zero.
SAMPLE_HTV445_TLV_PAYLOAD = (
    "11#299F000000002A9F000000002B9F000000002C9F7400000017E1D500"
    "19D8001AD8001BD8001CD8001D201E201F20202018DC01"
    "21B70000000022B70000000023B70000000024B70000000025AD000026AD000027AD000028AD0000FEFF0FF6202B1A"
)

SAMPLE_HTV213_01_PREFIX_PAYLOAD = (
    "01#17E1D30019D8001AD8001D201E2021B70000000022B70000000018DC0325AD000026AD0000299F000000002A9F00000000FEFF0FE86E0C19"
)

# Real full hex (11#) status frames from the maintainer's HTV245FRF (2-zone valve).
# Both end with a [dp_id 0xFE][STA_REPTIME header 0xFF 0x0F][4-byte packed wall
# clock] record; the 0xFF 0x0F pair is that
# record's extended-type header, not a battery word. Battery is the 0x18 0xDC
# record near the front. The second capture (July 4) has zone 2 mid-run: nonzero
# last-event time (dp 0x22) and duration (dp 0x26), and its report time unpacks
# to July 4.
SAMPLE_HTV245_FULL_IDLE_PAYLOAD = (
    "11#17E1DB0018DC0119D8001AD8001D201E2021B70000000022B70000000025AD000026AD0000299FA50100002A9F30000000FEFF0F0270F219"
)
SAMPLE_HTV245_FULL_ZONE2_ACTIVE_PAYLOAD = (
    "11#17E1D90018DC0119D8001AD8211D201E2021B70000000022B77327C91925AD000026AD7C0B299F140100002A9F00000000FEFF0F331AC919"
)

# Real hex (10#) payloads from the single-outlet water timers, all decoded by
# decode_htv145frf. The framing is the same self-describing record stream the
# generic decoder walks, so each header byte carries its own field index and
# value width: 0xE1 STA_RSSI (first value byte is the signed dBm), 0xDC
# STA_BAT, 0xD8 STA_WKSTATE (bit 0 open, so 0x21 open / 0x00 closed), 0xAD or
# 0xAF STA_DURATION seconds at 2 or 4 bytes, 0xB7 STA_EVTIME, 0x9F
# STA_LASTUSAGE, 0xFF0F STA_REPTIME.
#
# HTV145FRF closed sample: zone 1 closed, duration 0s, RSSI -68 dBm, STA_BAT 1.
SAMPLE_HTV145_CLOSED_PAYLOAD = "10#E1BC00DC01D80020B700000000AD00009F95110000FF0F5D81D019"
# HTV145FRF open sample: zone 1 open (0x21), duration 1200s (20 min), RSSI -62 dBm.
# Report time 19:58:46 plus that duration lands on the 20:18:46 event time,
# which is what pins the event-time semantics on this family.
SAMPLE_HTV145_OPEN_PAYLOAD = "10#E1C200DC01D82120B7AE44E319ADB0049FA8020000FF0FAE3EE319"
# HTV145FRF after a completed run, paired with the RainPoint app: zone 1 closed,
# RSSI -82 dBm, STA_BAT 1, STA_LASTUSAGE 0x000000DB = 219 counts. The app showed
# 5.8 gal for that 10-minute run, which pins the count at tenths of a litre
# (21.9 L = 5.79 gal).
SAMPLE_HTV145_AFTER_RUN_PAYLOAD = "10#E1AE00DC01D80020B700000000AD00009FDB000000FF0F7212A71A"

# HTV113FRF idle sample (issue #64): zone 1 closed, duration 0s, RSSI -63 dBm,
# STA_BAT 3 -- a flag no capture pairs with a charge level, so it yields no
# battery percentage.
SAMPLE_HTV113_IDLE_PAYLOAD = "10#E1C100DC03D80020B700000000AD00009F00000000FF0F9B40D319"

# HTV157B idle samples from two reporters (issues #238 and #239). Same field
# set as the two above plus a leading STA_EVTIME2 record, and a 4-byte
# STA_DURATION (0xAF) where they write 2 (0xAD) -- the width that makes a
# fixed-width marker table mis-frame this model. Every record's width matches
# the catalog's dpLen for variant 343, and the walk consumes the frame with
# nothing left over.
#   #239: RSSI -66 dBm, STA_BAT 1, report time 2026-09-07T20:55:03.
SAMPLE_HTV157B_IDLE_PAYLOAD = "10#FF0D00000000DC01E1BE01D80020B700000000AF000000009F00000000FF0FC34D4F1A"
#   #238: RSSI -90 dBm, STA_BAT 2, an unmapped flag, so no battery percentage.
SAMPLE_HTV157B_IDLE_PAYLOAD_LOW_BATTERY_FLAG = "10#FF0D00000000DC02E1A601D80020B700000000AF000000009F00000000FF0FB980461A"

# HTP160FRF idle sample from a reporter (issue #237). The same field set again,
# minus STA_LASTUSAGE, which this model's catalog variant 361 does not declare,
# and led by a compact-form STA_CHG record the other three frames do not carry.
# Every record's width matches that variant's dpLen and the walk consumes the
# frame with nothing left over.
#   RSSI -69 dBm, STA_BAT 1, report time 2026-07-14T08:21:12.
SAMPLE_HTP160_IDLE_PAYLOAD = "10#00E1BB00DC01D800B700000000AD000020FF0F4C85DC19"

# HTP115FRF idle sample from a reporter (issue #327): the HTP160FRF frame plus STA_LASTUSAGE.
SAMPLE_HTP115_IDLE_PAYLOAD = "10#00E1CC00DC01D800B700000000AD00009F3200000020FF0F4DDAD01A"

# --- Additional decoder payload constants ---

# HCS021FRF (moisture_full) hex payload from docstring.
# E1 A2 00 DC 01 85 AB 02 88 1F C6 60 06 00 FF 0F FA 28 F7 18
# b[1]=0xA2=162-256=-94 RSSI; b[6:7]=0x02AB=683 F*10 -> 68.3F -> 20.2C
# b[9]=0x1F=31%; b[11:12]=0x0660=1632 lux*10 -> 163.2 lux
MOISTURE_FULL_HEX_PAYLOAD = "10#E1A200DC0185AB02881FC6600600FF0FFA28F718"

# HCS021FRF (moisture_full) ASCII payload.
# Format: [flags],[rssi],[flags];[temp_raw_F10],[moisture],[lux_data]
# temp_raw=694 -> 69.4F -> (69.4-32)*5/9 = 20.78C; moisture=70%; lux from G=292478
MOISTURE_FULL_ASCII_PAYLOAD = "1,-73,1;694,70,G=292478"

# HCS012ARF (rain gauge) hex payload from docstring.
# E1 00 00 FD 04 00 00 FD 05 4E 07 FD 06 4E 07 DC 01 97 4E 07 00 00 FF 0F 04 10 F7 18
# b[5:6]=0x0000=0.0mm last hour; b[9:10]=0x074E=1870/10=187.0mm last 24h
# b[13:14]=0x074E=187.0mm last 7d; b[18:19]=0x074E=187.0mm total
RAIN_HEX_PAYLOAD = "10#E10000FD040000FD054E07FD064E07DC01974E070000FF0F0410F718"

# HCS044FRF rain detector. Records in wire order: STA_BAT, STA_RSSI, STA_RAIN,
# STA_EVTIME, STA_ALARM, STA_REPTIME. STA_RAIN is compact form, so its byte is
# both the field index and the value: 0x10 dry, 0x11 wet.
#
# The first is a reporter's capture (issue #230), taken while the RainPoint app
# showed no rain. The remaining three are committed in
# brettmeyerowitz/homeassistant-homgar at tests/fixtures/payloads/HCS044FRF.json,
# captured live by an owner and checked against their app's event history; they
# are the only wet captures either project holds. Their decoded signal strengths
# (-60, -58, -59) match the values recorded alongside those fixtures.
RAIN_DETECTOR_DRY_PAYLOAD = "10#DC01E1CB0010B7DC73021A20FF0F46013C1A"
RAIN_DETECTOR_WET_PAYLOAD = "10#DC01E1C40011B737B51A1920FF0FDA251C19"
RAIN_DETECTOR_DRY_SECOND_PAYLOAD = "10#DC01E1C60010B7E932051920FF0FA8B31A19"
RAIN_DETECTOR_WET_SECOND_PAYLOAD = "10#DC01E1C50011B79F0C231920FF0FC4422319"

# HCS026FRF (moisture_simple) hex payload from docstring.
# E1 C6 00 DC 01 88 1A FF 0F 5E 21 F7 18
# b[1]=0xC6=198-256=-58 RSSI; b[4]=0x01 STA_BAT; b[6]=0x1A=26% moisture
MOISTURE_SIMPLE_HEX_PAYLOAD = "10#E1C600DC01881AFF0F5E21F718"

# Second HCS026FRF capture, from a device added on 2026-07-29. Its STA_REPTIME
# record unpacks to the moment it was pulled, which is what pins the packed
# format's year base at 2020.
# E1 C4 00 DC 01 88 25 FF 0F E1 C4 FA 19
# b[1]=0xC4=196-256=-60 RSSI; b[4]=0x01 STA_BAT; b[6]=0x25=37% moisture
MOISTURE_SIMPLE_SECOND_CAPTURE_PAYLOAD = "10#E1C400DC018825FF0FE1C4FA19"

# Real hex (10#) payload from a reporter's HCS0528ARF pool sensor (issue #201).
# E7 4C02 6E02 DC 01 B8 05 85 6E02 FF0F EBB9281A
# The leading bytes are not a datapoint record, which is why the frame is walked
# structurally by dpCode rather than read at fixed offsets. Records found:
#   STA_TEM (9)      = 622  -> 62.2 F -> 16.8 C, matching the reporter's app
#   STA_TREND (22)   = 5    (left undecoded, no capture pins its meaning)
#   STA_BAT (31)     = 1    -> 100%
#   STA_REPTIME (54) unpacks to 2026-08-20T11:39:43, the device's own wall clock,
#     which is 09:39:44Z in the cloud record's timestamp at UTC+2.
POOL_HCS0528ARF_HEX_PAYLOAD = "10#E74C026E02DC01B805856E02FF0FEBB9281A"

# Minimal hex payload for basic decoder smoke tests (2+ bytes: RSSI extractable).
# E1=preamble, B0=rssi raw (176-256=-80), DC=tag, 01=value
BASIC_HEX_PAYLOAD = "10#E1B000DC01"

# Synthetic TLV payload for decode_valve_hub (HTV0540FRF).
# DP 0x18 type 0xDC value 0x01 (hub online)
# DP 0x19 type 0xD8 value 0x01 (zone 1 open)
# DP 0x25 type 0xAD value 0x2C01 (LE 300 seconds = zone 1 duration)
VALVE_HUB_TLV_PAYLOAD = (
    "11#"
    + bytes(
        [
            0x18,
            0xDC,
            0x01,  # hub online
            0x19,
            0xD8,
            0x01,  # zone 1 open
            0x25,
            0xAD,
            0x2C,
            0x01,  # zone 1 duration = 300s (LE: 0x012C = 300)
        ]
    ).hex()
)

# HWS019WRF-V2 CSV/semicolon payload from docstring.
HWS019WRF_V2_PAYLOAD = "1,0,1;707(707/694/1),42(42/39/1),P=9709(9709/9701/1),"

# --- Additional synthetic payloads for coverage push ---

# Synthetic TLV payload for decode_valve_hub (HTV0540FRF).
# DP 0x18 type 0xDC value 0x01 (hub online)
# DP 0x19 type 0xD8 value 0x01 (zone 1 open)
# DP 0x25 type 0xAD value 0xAC01 -> LE 0x01AC = 428 seconds (zone 1 duration)
VALVE_HUB_APPLY_TLV_PAYLOAD = (
    "11#"
    + bytes(
        [
            0x18,
            0xDC,
            0x01,
            0x19,
            0xD8,
            0x01,
            0x25,
            0xAD,
            0xAC,
            0x01,
        ]
    ).hex()
)

# Minimal synthetic MOISTURE_FULL data dict for parametrized sensor tests.
# Not a raw payload: this is the already-decoded dict, stored as the "data"
# side of a coordinator entry.
SYNTHETIC_MOISTURE_FULL_DATA = {
    "type": "moisture_full",
    "moisture_percent": 42,
    "temperature_c": 20.5,
    "illuminance_lux": 1000.0,
    "rssi_dbm": -75,
    "battery_percent": 80,
}

# Minimal synthetic TEMPHUM data dict. Keys match the field names read by the
# six RainPointTempHum* classes in sensor.py.
SYNTHETIC_TEMPHUM_DATA = {
    "type": "temphum",
    "tempcurrent": 21.5,
    "temphigh": 25.0,
    "templow": 18.0,
    "humiditycurrent": 55,
    "humidityhigh": 70,
    "humiditylow": 40,
    "rssi_dbm": -72,
    "battery_percent": 88,
}

# Minimal synthetic FLOWMETER data dict. Keys match the eight RainPointFlow*
# classes in sensor.py. Flow battery is `flowbatt`, not `battery_percent`.
SYNTHETIC_FLOWMETER_DATA = {
    "type": "flowmeter",
    "flowrate": 6.4,
    "flowcurrentused": 12.3,
    "flowcurrenduration": 60,
    "flowlastused": 45.6,
    "flowlastusedduration": 300,
    "flowtotaltoday": 78.9,
    "flowtotal": 1234.5,
    "flowbatt": 77,
    "rssi_dbm": -68,
}

# Captured HCS008FRF flow-meter frames, contributed on the model's support
# request. The 14 Aug frame is the one with an app screenshot taken in the same
# minute, and it is what every scale factor in decode_flow_meter is calibrated
# against: total 2869.3 L, today 0.5 L, last run 0.2 L over 17 s, rate 0.0
# L/min, signal -79 dBm.
FLOWMETER_IDLE_HEX = (
    "10#E1B100FF0B10700000DC01990000B70CB01C1AFF0700000000AF000000009F02000000FF0A11000000CB05000000B315700000FF0F0CB01C1A"
)

# The only frame captured while water was running. Its four run-related
# datapoints agree with each other: 0.1 L over 2 s at 4.9 L/min.
FLOWMETER_FLOWING_HEX = (
    "10#E1B200FF0BF36B0000DC01993100B7498E1A1AFF0701000000AF020000009F08000000FF0A0E000000CB23000000B3156C0000FF0F498E1A1A"
)

# An idle frame from the day before, carrying a long completed run (102.8 L
# over 962 s) where the newer captures carry only short test runs.
FLOWMETER_IDLE_LONG_RUN_HEX = (
    "10#E1B900FF0BF36B0000DC01990000B714821A1AFF0700000000AF000000009F04040000FF0AC2030000CB00000000B3F36B0000FF0F14821A1A"
)

# Minimal synthetic CO2 data dict for the six RainPointCO2* sensor classes.
# Keys are `co2`, `co2low`, `co2high`, `co2temp`, `co2humidity`, `co2batt`
# (all prefixed "co2", not "co2_current" etc.).
SYNTHETIC_CO2_DATA = {
    "type": "co2",
    "co2": 450,
    "co2low": 300,
    "co2high": 600,
    "co2temp": 22.0,
    "co2humidity": 48,
    "co2batt": 82,
    "rssi_dbm": -70,
}

# Minimal synthetic POOL data dict for the four RainPointPool* sensor classes.
# Keys are the unprefixed `tempcurrent` / `temphigh` / `templow` / `tempbatt`
# (shared with TempHum classes; disambiguation is per-model).
SYNTHETIC_POOL_DATA = {
    "type": "pool",
    "tempcurrent": 26.5,
    "temphigh": 28.0,
    "templow": 24.0,
    "tempbatt": 90,
    "rssi_dbm": -65,
}

# Minimal synthetic POOL_PLUS data dict for the nine RainPointPoolPlus* classes.
# Pool temps use `pool_*`, ambient temps use `ambient_*`, humidity uses
# `humidity_current` / `humidity_high` / `humidity_low` (underscored, unlike
# TempHum's `humiditycurrent`).
SYNTHETIC_POOL_PLUS_DATA = {
    "type": "pool_plus",
    "pool_tempcurrent": 27.0,
    "pool_temphigh": 29.0,
    "pool_templow": 23.0,
    "ambient_tempcurrent": 20.5,
    "ambient_temphigh": 25.0,
    "ambient_templow": 15.0,
    "humidity_current": 52,
    "humidity_high": 70,
    "humidity_low": 40,
    "battery_percent": 76,
    "rssi_dbm": -69,
}

# A synthetic 10# (flat) payload built for the generic-decoder and catalog
# tests: a compact-form STA_ALARM entry the anchor model does not declare,
# followed by four wide-form entries (STA_TEM, STA_RH, STA_BAT, STA_RSSI)
# whose structural indices match the anchor model's dpCodes.
SAMPLE_UNSUPPORTED_MULTI_SENSOR_PAYLOAD = "10#208500968832DC64E0C5"

# The real catalog model the enrichment tests anchor on. Chosen because it is
# a genuine entry in the committed snapshot that is NOT in models.HAND_WRITTEN_MODELS
# (so the generic path actually runs for it), has exactly one modelCode
# variant (so lookups need no model_code), declares dpCodes 9/10/31/32 to match
# the payload above, and does NOT declare dpCode 2 - which keeps the
# "decoded field the catalog knows nothing about" case alive for STA_ALARM.
# Its STA_TEM is S16, so it also exercises the signed/multi-byte annotation.
CATALOG_ANCHOR_MODEL = "HCS702B"


# Real hex (11#) payload from the maintainer's HTV210B, captured after moving it
# off Bluetooth onto the hub, both zones idle and no usage history yet. Kept for
# the RSSI record it carries: 17e1b401, where 0xb4 is -76 dBm (the value the
# RainPoint app showed at the time) and the trailing 0x01 is the PHY. Every other
# frame we hold carries 0x00 there, so this is the only capture proving that
# byte varies. Decoded by decode_htv210b; also exercises the shared byte
# scanning, since the HTV213 family's RSSI extractor must read this frame too.
SAMPLE_HTV210B_TLV_PAYLOAD = (
    "11#37FF0D0000000018DC0117E1B40119D8001AD8001D201E2021B70000000022B7000000002"
    "5AF0000000026AF00000000299F000000002A9F0000000038FF0D00000000FEFF0F1527FB19"
)

# Captured controlWorkModeDP response "state" blobs, 2026-08-05 session. Each
# is the comma form decode_htv210b_dp_state reads: a leading mode digit, then the
# same self-describing record stream the poll-path TLV frame carries, but with
# no dp_id prefix and describing exactly one zone.
SAMPLE_HTV210B_DP_OPEN_60S_STATE = "1,D821AF3C000000B7D1230B1A"
SAMPLE_HTV210B_DP_OPEN_120S_STATE = "1,D821AF78000000B7D1230B1A"
SAMPLE_HTV210B_DP_CLOSE_STATE = "0,D800AF00000000B700000000"

# Verbatim pipe-delimited hub-level connectivity frames from the 2026-07-31 UAT
# on v1.12.0b1, both delivered on thing/service/property/set. Section 1
# decomposes as the "#P" prefix, a 12-digit YYMMDDHHMMSS stamp in UTC, "0000",
# the 8-digit account id 10000002, and the 6-digit mid 300011; section 2 is the
# connected flag; section 3 is the change timestamp; section 4 is a propVer
# matching the next poll's.
#
# Section 3 is close to, but NOT the same value as, the poll's `connected`
# entry `time`. A second live capture (2026-08-01) measured the poll trailing
# the frame by a few ms on both edges: disconnect 1785562863072 vs
# 1785562863078, reconnect 1785523062039 vs 1785523062046. They are two cloud
# timestamps for one edge, not one shared field. This does not weaken the
# ordering guard -- real connect/disconnect edges are seconds to minutes
# apart, so a few ms of skew cannot invert them -- but do not write a test
# that asserts the two are equal.
SAMPLE_HUB_DISCONNECT_FRAME = "#P260731181730000010000002300011|0|1785521850011|112882164350#"
# Reconstructed from the disconnect frame's shape: the capture recorded the
# reconnect frame elided as "...|1|1785523062039|112882164351#". The
# reconstruction is arithmetically consistent: 1785523062039 ms is
# 2026-07-31T18:37:42.039+00:00, matching the measured 11:37:42 local
# reconnect edge, and the delta from the disconnect frame's 1785521850011 ms
# is exactly 20m12s -- the measured 11:17:30 -> 11:37:42 gap. The 2026-08-01
# UAT captured a real reconnect frame
# ("#P260801054717000010000002300011|1|1785563237200|113059798638#") that
# parses to the same shape, confirming the reconstruction.
SAMPLE_HUB_RECONNECT_FRAME = "#P260731183742000010000002300011|1|1785523062039|112882164351#"
# The mid and expected ISO changed_at strings both frames above decode to, so
# tests assert against one shared definition rather than repeating literals.
SAMPLE_HUB_FRAME_MID = 300011
SAMPLE_HUB_DISCONNECT_CHANGED_AT_ISO = "2026-07-31T18:17:30.011000+00:00"
SAMPLE_HUB_RECONNECT_CHANGED_AT_ISO = "2026-07-31T18:37:42.039000+00:00"

# A third "#P" frame family, captured verbatim on the same downlink topic
# during the 2026-08-01 UAT, moments after a hub reconnect. It must be
# rejected, and it is the only observed (rather than hand-mutated) payload
# that has to be. Three properties make it the adversarial case the strict
# recognition rule exists for, and none of the synthetic mutations cover them:
# it fails two clauses at once (three sections, and an empty section 2 rather
# than a literal 0/1); its section-1 tail is 100001, the *hid*, not a mid; and
# its account slot is 10000001, proving that field is not fixed across frames.
# No single relaxed clause misreads it: the section-count check and the
# 0/1 check each reject it on their own, so both would have to go, and the
# mid cross-check is a third independent gate behind them (the tail is
# 100001, so a client whose mid is 300011 drops it regardless). It would take
# all three giving way to read this as "hub 100001 disconnected" against a
# real record, which is the point -- the layers are why that misread is hard.
SAMPLE_NON_HUB_PIPE_FRAME = "#P260801054717000010000001100001||113060569563#"

# HIC801W 8-station irrigation controller, 10# flat-hex frames. These are
# committed captures from two independent units, contributed by owners. They
# are the settled ground truth for this model: do not re-derive or edit them.
#
# Keyed by capture label, never by frame text: the reporter's
# "2026-08-08 all off" and "2026-08-10 idle" captures are byte-identical
# strings (both idle, taken two days apart), so a frame-keyed structure
# would silently collapse the corpus to 21 entries and destroy the evidence
# that idle reads the same on two different days. The second unit's keys
# are prefixed "unit2" so the merge below cannot collide with the
# reporter's.
SAMPLE_HIC801W_REPORTER_FRAMES = {
    "2026-07-17 mid-run st1": "10#108800AF08070000B7F43DDB19D821F701030000F90000",
    "2026-08-08 all off": "10#108800AF00000000B700204200D800F700000000F90000",
    "2026-08-08 st1 master on": "10#108800AF2C010000B7B739111AD821F701030000F90000",
    "2026-08-08 st2 master on": "10#108800AF2C010000B7F83A111AD821F702030100F90000",
    "2026-08-10 st1": "10#108800AF3C000000B78246151AD821F701FF0000F90000",
    "2026-08-10 st2": "10#108800AF3C000000B7C346151AD821F702FF0100F90000",
    "2026-08-10 st3": "10#108800AF3C000000B70447151AD821F703FF0300F90000",
    "2026-08-10 st4": "10#108800AF3C000000B74547151AD821F704FF0700F90000",
    "2026-08-10 st5": "10#108800AF3C000000B78647151AD821F705FF0F00F90000",
    "2026-08-10 st6": "10#108800AF3C000000B7C747151AD821F706FF1F00F90000",
    "2026-08-10 st7": "10#108800AF3C000000B70848151AD821F707FF3F00F90000",
    "2026-08-10 st8": "10#108800AF3C000000B74948151AD821F708FF7F00F90000",
    "2026-08-10 idle": "10#108800AF00000000B700204200D800F700000000F90000",
}

# The independent second unit's captures, committed in
# brettmeyerowitz/homeassistant-homgar at tests/fixtures/payloads/HIC801W.json.
# This is what kills the master-valve confound the reporter's own captures
# cannot rule out on their own: b1 takes five distinct values here, including
# single-station masks (zone 2, 3, 4) no master-valve flag could produce.
SAMPLE_HIC801W_SECOND_UNIT_FRAMES = {
    "unit2 idle": "10#108800AF00000000B700204200D800F700000000F9FF00",
    "unit2 zone 1": "10#108800AF3C000000B7F4231919D821F7010F0000F9FF00",
    "unit2 zone 2": "10#108800AF68010000B7E0371919D821F702020000F9FF00",
    "unit2 zone 3": "10#108800AFA08C0000B72F571A19D821F703040000F9FF00",
    "unit2 zone 4": "10#108800AF58020000B7913A1919D821F704080000F9FF00",
    "unit2 zone 5": "10#108800AFB4000000B7353C1919D821F705FF0F00F9FF00",
    "unit2 zone 6": "10#108800AFB4000000B7833C1919D821F706FF1F00F9FF00",
    "unit2 zone 7": "10#108800AFB4000000B7D53C1919D821F707FF3F00F9FF00",
    "unit2 zone 8": "10#108800AF453D0000B7453D1919D821F708FF7F00F9FF00",
}

# 13 reporter frames + 9 second-unit frames = 22. A test asserts this count
# directly, so a future accidental key collision on
# either side of the merge fails loudly instead of silently dropping a frame.
SAMPLE_HIC801W_ALL_FRAMES = {**SAMPLE_HIC801W_REPORTER_FRAMES, **SAMPLE_HIC801W_SECOND_UNIT_FRAMES}

# The frames returned by a control call rather than by a poll. They are
# deliberately NOT in the corpus above and not in SAMPLE_HIC801W_ALL_FRAMES:
# that table is the poll-path ground truth and its 22-frame count is asserted
# directly, while these are command responses and belong to the control tests.
#
# The first was captured on 2026-08-18, when a run against the reporter's unit
# started station 3. b1 reads 04 where every plan-driven capture above reads FF
# or a multi-station mask, which is what a single commanded station looks like
# against a programmed run.
SAMPLE_HIC801W_COMMAND_RESPONSE_STATION3 = "10#108800AF100E0000B7E649251AD821F703040000F90300"

# The pair that settled station control, captured on 2026-08-19 against the
# reporter's wired station 1 and thirteen seconds apart. The start asked for a
# duration of 2 and the controller answered with STA_DURATION 120, which is
# what fixes the field's unit as minutes rather than the seconds every other
# family in this integration sends. Its STA_EVTIME decodes to 13:20:50 local
# against a press at 11:18:49 UTC on a UTC+2 unit, exactly two minutes later,
# which is the same fact read a second independent way.
SAMPLE_HIC801W_COMMAND_RESPONSE_START_STATION1 = "10#108800AF78000000B732D5261AD821F701010000F90300"

# The stop that followed it. Every station reads off and the run collapses to
# zero, and the run it interrupted was still supposed to have most of its two
# minutes left, which is what makes this the stop working rather than a run
# that had already ended on its own.
SAMPLE_HIC801W_COMMAND_RESPONSE_STOP = "10#108800AF00000000B700204200D800F700000000F90300"

# Named single-frame constants for tests that need one frame rather than the
# whole table.
SAMPLE_HIC801W_IDLE_PAYLOAD = SAMPLE_HIC801W_REPORTER_FRAMES["2026-08-10 idle"]
# Station 3 is the capture that most clearly falsifies the literal-bitmask
# misreading: b0 reads 03, not the 04 a bitmask read of "station 3 running"
# would produce.
SAMPLE_HIC801W_STATION3_PAYLOAD = SAMPLE_HIC801W_REPORTER_FRAMES["2026-08-10 st3"]

# HIC1208W 8-station controller, 11# frames from one owner, 2026-11-30.
SAMPLE_HIC1208W_IDLE_PAYLOAD = "11#85E5000065108AFBFFFF000082D80077AF0000000079B7002042006E880086E9000087ED000088F10000"
SAMPLE_HIC1208W_ZONE1_PAYLOAD = "11#85E5010065108AFBFFFF000082D82177AF5802000079B70BC1FC1A6E880086E9010087ED000088F10000"
SAMPLE_HIC1208W_ZONE5_PAYLOAD = "11#85E5050065108AFBFFFF000082D82177AF5802000079B710C4FC1A6E880086E9100087ED000088F10000"
