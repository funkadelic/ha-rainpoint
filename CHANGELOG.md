# Changelog

All notable changes to the RainPoint Cloud integration will be documented in this file.

## [1.30.2](https://github.com/funkadelic/ha-rainpoint/compare/v1.30.1...v1.30.2) (2026-12-29)


### Changed

* build hub sensors with a single extend ([#391](https://github.com/funkadelic/ha-rainpoint/issues/391)) ([2abe0b2](https://github.com/funkadelic/ha-rainpoint/commit/2abe0b2f424b9bcf64c941a82d03b4e3b3ccc71b))


### Other Changes

* bump actions/create-github-app-token from 3.4.0 to 3.5.0 ([#400](https://github.com/funkadelic/ha-rainpoint/issues/400)) ([c24bd8f](https://github.com/funkadelic/ha-rainpoint/commit/c24bd8fe02da6ea722d4bbe4818558b5682e2147))
* bump codecov/codecov-action from 7.1.1 to 7.2.0 ([#399](https://github.com/funkadelic/ha-rainpoint/issues/399)) ([a8a97b7](https://github.com/funkadelic/ha-rainpoint/commit/a8a97b74830e5dc19e7418dd8b0e4cdd3dcde1a2))
* bump googleapis/release-please-action ([#393](https://github.com/funkadelic/ha-rainpoint/issues/393)) ([b04b049](https://github.com/funkadelic/ha-rainpoint/commit/b04b0495959ff07fdb90aa619d5a8407cdf475b0))
* bump googleapis/release-please-action ([#398](https://github.com/funkadelic/ha-rainpoint/issues/398)) ([fed79e0](https://github.com/funkadelic/ha-rainpoint/commit/fed79e019966af0067d7cd8b2c6db309edc6a7d0))
* bump mypy from 2.4.1 to 2.5.0 in the pip group across 1 directory ([#394](https://github.com/funkadelic/ha-rainpoint/issues/394)) ([ad53dec](https://github.com/funkadelic/ha-rainpoint/commit/ad53decb1c1fa29e39f0dbc03864abc536ff7f35))
* bump pytest-homeassistant ([#392](https://github.com/funkadelic/ha-rainpoint/issues/392)) ([4fe0468](https://github.com/funkadelic/ha-rainpoint/commit/4fe046856af0c5aae817f9a090066eabf43550d5))
* bump pytest-homeassistant ([#397](https://github.com/funkadelic/ha-rainpoint/issues/397)) ([143ee35](https://github.com/funkadelic/ha-rainpoint/commit/143ee35ee4463496f1b0c412bad7347f40e434d8))
* bump SonarSource/sonarqube-scan-action from 8.5.1 to 9.0.0 ([#395](https://github.com/funkadelic/ha-rainpoint/issues/395)) ([05a8515](https://github.com/funkadelic/ha-rainpoint/commit/05a851513dbb124e8dc175e1631b73cd6c74feff))
* run the Sonar scan in its own job without a stored token ([#389](https://github.com/funkadelic/ha-rainpoint/issues/389)) ([9f32b79](https://github.com/funkadelic/ha-rainpoint/commit/9f32b7940dcdec14aa3ecf775f311288632e5b1b))
* turn off respx so plain pytest runs ([#396](https://github.com/funkadelic/ha-rainpoint/issues/396)) ([19f7277](https://github.com/funkadelic/ha-rainpoint/commit/19f7277728f9a1eb74498555fc7ce89167dc27fe))

## [1.30.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.30.0...v1.30.1) (2026-12-21)

### What's new

**Readings keep updating without push**

If you do not use the real-time push updates (on by default, also known as MQTT), sensor readings could freeze for hours while the RainPoint app's charts kept recording them. The RainPoint cloud can stop refreshing a hub's readings when no app or integration is listening for them. The integration now sends the cloud a keep-alive request for each hub about every 8 minutes, so the regular 2-minute polling keeps getting current readings. There is nothing to set up.

**Hub setup warning fixed**

Setting up a hub no longer logs a deprecation warning on recent Home Assistant versions. The code behind that warning would have stopped working in Home Assistant 2027.12.

### Thanks

Thanks to **@scampos1968** for tracking down the frozen readings and measuring how long each request keeps them current.

As always, if your device is missing support, please [submit a ticket](https://github.com/funkadelic/ha-rainpoint/issues/new?template=new_device.yml) so that it can be added.


### Fixed

* **deps:** bump aiorainpoint to 1.1.1 ([#387](https://github.com/funkadelic/ha-rainpoint/issues/387)) ([fc8cdc6](https://github.com/funkadelic/ha-rainpoint/commit/fc8cdc625c4d1cbe6ecb8b7eb7318dad55a69e77))
* keep sensor readings updating when push is off ([#384](https://github.com/funkadelic/ha-rainpoint/issues/384)) ([a9edb49](https://github.com/funkadelic/ha-rainpoint/commit/a9edb49e947b440eac36d58cfe50ab283850d245))
* register hub devices without unpacking DeviceInfo ([#386](https://github.com/funkadelic/ha-rainpoint/issues/386)) ([01f2fc9](https://github.com/funkadelic/ha-rainpoint/commit/01f2fc9d8cbe6155bba5a15450d370684ed08d85))


### Other Changes

* add a security policy ([#383](https://github.com/funkadelic/ha-rainpoint/issues/383)) ([56bb5a7](https://github.com/funkadelic/ha-rainpoint/commit/56bb5a70a590cca23200acf7709f1cfff94bc912))
* auto-merge Dependabot patch updates ([#379](https://github.com/funkadelic/ha-rainpoint/issues/379)) ([3539a21](https://github.com/funkadelic/ha-rainpoint/commit/3539a21f407af3eeae259e206fc16c5f4a4d91e1))
* bump googleapis/release-please-action ([#381](https://github.com/funkadelic/ha-rainpoint/issues/381)) ([20d63f2](https://github.com/funkadelic/ha-rainpoint/commit/20d63f2bed977399e17a891a5fe3e06517ad66b4))
* bump pytest-homeassistant ([#382](https://github.com/funkadelic/ha-rainpoint/issues/382)) ([e2be108](https://github.com/funkadelic/ha-rainpoint/commit/e2be108669585e52e64d71836807a30c73457f25))
* clarify the keep-alive used when push is off ([#388](https://github.com/funkadelic/ha-rainpoint/issues/388)) ([164fc34](https://github.com/funkadelic/ha-rainpoint/commit/164fc34146cb1156d9abc062ed2d2ad1ee55aebf))
* pin the bluetooth test packages to Home Assistant's versions ([#385](https://github.com/funkadelic/ha-rainpoint/issues/385)) ([db3c78e](https://github.com/funkadelic/ha-rainpoint/commit/db3c78ee003a4462f8a9c8c46cca33f7ca61712c))

## [1.30.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.29.0...v1.30.0) (2026-12-10)

### What's new

**Water used on the HTV113FRF**

The HTV113FRF now has a Water Used sensor, like the HTV145FRF. Its readings match the RainPoint app.

**Battery State sensor**

Every device with a Battery Low sensor now also has a Battery State diagnostic sensor. It reads OK, Low, or Too low to operate. Too low to operate is the reading the RainPoint app shows as "Battery too low to operate".

### What's new in aiorainpoint 1.1.0

**Lowest battery reading recognized**

aiorainpoint now recognizes the lowest battery reading instead of treating it as unknown. Battery Low turns on at that reading, where it used to show unknown, and Battery State shows it as Too low to operate.

### Thanks

Thanks to **@riaandutoit00-blip** for checking the HTV113FRF water readings against the app and reporting what the app shows for a low battery.

As always, if your device is missing support, please [submit a ticket](https://github.com/funkadelic/ha-rainpoint/issues/new?template=new_device.yml) so that it can be added.


### Added

* add battery state sensor ([#378](https://github.com/funkadelic/ha-rainpoint/issues/378)) ([7f6bf47](https://github.com/funkadelic/ha-rainpoint/commit/7f6bf4703e7d73e26070a26f385cf22f2e4d7a10))
* add water used sensor to HTV113FRF ([#375](https://github.com/funkadelic/ha-rainpoint/issues/375)) ([1dbb34e](https://github.com/funkadelic/ha-rainpoint/commit/1dbb34e9d1dc650ad00573b1803c1c828d38f0dd))


### Fixed

* **deps:** bump aiorainpoint to 1.1.0 ([#377](https://github.com/funkadelic/ha-rainpoint/issues/377)) ([bae5cf4](https://github.com/funkadelic/ha-rainpoint/commit/bae5cf4748c0f3c6ce044ae0144987bdb73585dd))

## [1.29.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.28.0...v1.29.0) (2026-12-08)

### What's new

**Start and stop HIC1208W stations**

You can now start and stop the HIC1208W's eight stations from Home Assistant. Each station has a valve, and a duration number sets how long a run lasts, in whole minutes. Only one station runs at a time, so starting another is up to the controller. This is new and not yet confirmed on real HIC1208W hardware. If a station doesn't start or stop when you ask, please [open an issue](https://github.com/funkadelic/ha-rainpoint/issues/new) and say what happened.

### Thanks

Thanks to **@Mdb-92** for the HIC1208W captures this is built on.

As always, if your device is missing support, please [submit a ticket](https://github.com/funkadelic/ha-rainpoint/issues/new?template=new_device.yml) so that it can be added.


### Added

* start and stop HIC1208W stations ([#365](https://github.com/funkadelic/ha-rainpoint/issues/365)) ([50a965b](https://github.com/funkadelic/ha-rainpoint/commit/50a965bb9d5b916b23914f08b59d0516923f1fc0))


### Other Changes

* bump astral-sh/setup-uv from 10.4.0 to 10.4.2 in the actions group ([#370](https://github.com/funkadelic/ha-rainpoint/issues/370)) ([945f460](https://github.com/funkadelic/ha-rainpoint/commit/945f460113a7c61edac7af83485ba7f217123a1c))
* bump pytest-homeassistant ([#371](https://github.com/funkadelic/ha-rainpoint/issues/371)) ([ac206c8](https://github.com/funkadelic/ha-rainpoint/commit/ac206c85a1551cfb853c4f340505f2fb29fde82c))
* load pytest-homeassistant before entry-point autoload ([#374](https://github.com/funkadelic/ha-rainpoint/issues/374)) ([d9d1033](https://github.com/funkadelic/ha-rainpoint/commit/d9d103389cadb87e4142f9bd0c2b02c03a2c0665))
* note the HACS sidebar rename to Marketplace ([#362](https://github.com/funkadelic/ha-rainpoint/issues/362)) ([8242f9e](https://github.com/funkadelic/ha-rainpoint/commit/8242f9e0b08eda0843a794fa7262b4bb85c08485))
* pre-commit autoupdate ([#369](https://github.com/funkadelic/ha-rainpoint/issues/369)) ([ca711cc](https://github.com/funkadelic/ha-rainpoint/commit/ca711ccd42560c25e5ad5325d8b2682dc068d2d0))
* run the labeler on pull_request ([#366](https://github.com/funkadelic/ha-rainpoint/issues/366)) ([66e0830](https://github.com/funkadelic/ha-rainpoint/commit/66e083081581c4f92dc8284a75b043ccd57e40c0))
* switch to Home Assistant's pytest-homeassistant ([#367](https://github.com/funkadelic/ha-rainpoint/issues/367)) ([a438f88](https://github.com/funkadelic/ha-rainpoint/commit/a438f88c7d9cb5cf37bb4ff4cae48f1bf0a994ce))
* update mutmut requirement from &lt;4,&gt;=3.8.1 to &gt;=3.9.0,&lt;4 ([#368](https://github.com/funkadelic/ha-rainpoint/issues/368)) ([1c83cf8](https://github.com/funkadelic/ha-rainpoint/commit/1c83cf8bac2b89553508b03f92e59890aa26cbb4))
* update mutmut requirement from &lt;4,&gt;=3.9.0 to &gt;=3.10.0,&lt;4 ([#372](https://github.com/funkadelic/ha-rainpoint/issues/372)) ([d654e9f](https://github.com/funkadelic/ha-rainpoint/commit/d654e9f94a10793a1f522562ca1c63dab06a8fa4))

## [1.28.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.27.3...v1.28.0) (2026-12-01)

### What's new

**HIC1208W station controller support (read-only)**

The HIC1208W 8-station irrigation controller now shows up in Home Assistant. It shows the station that is watering, how long the run is set for, when it ends, and which stations a program includes and has finished. Each station also gets its own watering sensor. You can't start or stop stations from Home Assistant yet.

### Thanks

Thanks to **@Mdb-92** for capturing the HIC1208W's reports for every zone and for a two-zone program. This support was built from those captures.

As always, if your device is missing support, please [submit a ticket](https://github.com/funkadelic/ha-rainpoint/issues/new?template=new_device.yml) so that it can be added.


### Added

* show which HIC1208W station is watering ([#361](https://github.com/funkadelic/ha-rainpoint/issues/361)) ([065ca12](https://github.com/funkadelic/ha-rainpoint/commit/065ca1232d305f3e494fae5b7387af66de647273))


### Fixed

* **deps:** bump aiorainpoint to 1.0.0 ([#358](https://github.com/funkadelic/ha-rainpoint/issues/358)) ([70f9be3](https://github.com/funkadelic/ha-rainpoint/commit/70f9be3a41c8b20c0299a0a5d155a73444afc7fe))


### Other Changes

* bump the actions group with 3 updates ([#359](https://github.com/funkadelic/ha-rainpoint/issues/359)) ([c2ba99a](https://github.com/funkadelic/ha-rainpoint/commit/c2ba99a2c6fb06d5b084662018fa371b679d5758))

## [1.27.3](https://github.com/funkadelic/ha-rainpoint/compare/v1.27.2...v1.27.3) (2026-11-30)

### What's new

**HTP115FRF validated on hardware**

An owner confirmed that opening the HTP115FRF indoor plant watering timer from Home Assistant starts a watering run, so the model is now marked as validated.

**Sensors stay available when an update can't be read**

If a device sends an update the integration can't read, its sensors now stay available and show unknown until the next good update. The integration logs a warning naming the model.

### What's new in aiorainpoint 0.3.5 and 0.4.0

**Fewer repeated logins**

When the RainPoint cloud keeps rejecting the integration's session, the integration now uses exponential backoff between logins instead of logging in again on every update.

### Thanks

Thanks to **@Bigamusj** for testing the HTP115FRF and confirming that it opens from Home Assistant.

As always, if your device is missing support, please [submit a ticket](https://github.com/funkadelic/ha-rainpoint/issues/new?template=new_device.yml) so that it can be added.


### Fixed

* **deps:** bump aiorainpoint to 0.4.0 ([#354](https://github.com/funkadelic/ha-rainpoint/issues/354)) ([dc87749](https://github.com/funkadelic/ha-rainpoint/commit/dc877494b6559d2a57fdbd1ef1f72ad6db5e122f))


### Changed

* treat a missing hub pairing as hub-paired ([#357](https://github.com/funkadelic/ha-rainpoint/issues/357)) ([141b567](https://github.com/funkadelic/ha-rainpoint/commit/141b567bbdbd06a880c22bd99d4c933b49e46f1a))


### Other Changes

* bump the actions group with 3 updates ([#353](https://github.com/funkadelic/ha-rainpoint/issues/353)) ([98e41ea](https://github.com/funkadelic/ha-rainpoint/commit/98e41ea8163e8efd9d90ba8069607aedc4fe97d8))
* close issues left waiting on more information ([#355](https://github.com/funkadelic/ha-rainpoint/issues/355)) ([44d7b13](https://github.com/funkadelic/ha-rainpoint/commit/44d7b13048335355919698a0b941f8b375d8a07f))
* lint prose with vale in pre-commit ([#356](https://github.com/funkadelic/ha-rainpoint/issues/356)) ([94c385d](https://github.com/funkadelic/ha-rainpoint/commit/94c385db2db8644aff62a0a305ed84f68dc011df))
* mark the HTP115FRF as validated on hardware ([#350](https://github.com/funkadelic/ha-rainpoint/issues/350)) ([75e734c](https://github.com/funkadelic/ha-rainpoint/commit/75e734c8cdb35af1ec97c397a0fabc034db68403))

## [1.27.2](https://github.com/funkadelic/ha-rainpoint/compare/v1.27.1...v1.27.2) (2026-11-16)

### What's new

**HCS015ARF+ readings now show up**

This release updates aiorainpoint to 0.3.3, which fixes the HCS015ARF+ pool sensor. Your devices and entities stay as they are, and there is nothing to set up.

### What's new in aiorainpoint 0.3.3

**HCS015ARF+ pool, air and humidity readings**

The HCS015ARF+ now reports pool temperature, air temperature and humidity, each with its high and low, instead of showing unknown. The readings appear on the next update after you upgrade.

### Thanks

Thanks to **@WilkoHeuten** for the HCS015ARF+ captures and matching app readings, which made this fix possible.

As always, if your device is missing support, please [submit a ticket](https://github.com/funkadelic/ha-rainpoint/issues/new?template=new_device.yml) so that it can be added.


### Fixed

* **deps:** bump aiorainpoint to 0.3.3 ([#349](https://github.com/funkadelic/ha-rainpoint/issues/349)) ([2cf561f](https://github.com/funkadelic/ha-rainpoint/commit/2cf561f2050f240f537fff8a1ef08184bfeb440c))


### Changed

* drop the sensor model alias map ([#346](https://github.com/funkadelic/ha-rainpoint/issues/346)) ([c6da3e4](https://github.com/funkadelic/ha-rainpoint/commit/c6da3e4848059e10f70c7f20c31abd6dc40fd663))

## [1.27.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.27.0...v1.27.1) (2026-11-14)

### What's new

**Remove devices that have left your account**

A hub or device that is gone from your RainPoint account can now be removed from Home Assistant: open its device page, open the three-dot menu and choose **Remove device**. If the device is still on your account, Home Assistant tells you why it can't be removed. A device that left while Home Assistant was running can be removed after about an hour, the same wait the Repairs card uses.

**Device pages no longer show a wrong serial number**

RainPoint doesn't report serial numbers, so the Serial number field on RainPoint device pages is now empty. Hubs used to show their MAC address there and other devices an internal ID, and both are cleared on the first update after you upgrade.

### What's new in aiorainpoint 0.3.2

**Fixes for devices that report in the older text format**

Valves that use this format no longer show idle zones as open, and a running zone shows its real run time. Those valves and soil sensors now show their battery state, a rain gauge using the format reads its rainfall, and a flow meter using it no longer fails.

As always, if your device is missing support, please [submit a ticket](https://github.com/funkadelic/ha-rainpoint/issues/new?template=new_device.yml) so that it can be added.


### Fixed

* allow deleting a device RainPoint no longer lists ([#342](https://github.com/funkadelic/ha-rainpoint/issues/342)) ([4e54e92](https://github.com/funkadelic/ha-rainpoint/commit/4e54e92833b985f0bb621d6d32f57a2459c16257))
* **deps:** bump aiorainpoint to 0.3.2 ([#344](https://github.com/funkadelic/ha-rainpoint/issues/344)) ([8f14449](https://github.com/funkadelic/ha-rainpoint/commit/8f14449290c70dd82c29a3dfeb713111a6f6a5b6))
* stop reporting a MAC or internal key as a device's serial number ([#345](https://github.com/funkadelic/ha-rainpoint/issues/345)) ([0b64bb5](https://github.com/funkadelic/ha-rainpoint/commit/0b64bb5df5741b2edc0257d4021d7b163daaf1a4))

## [1.27.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.26.1...v1.27.0) (2026-11-13)

### What's new

**Nothing changes for you**

This release updates aiorainpoint to 0.3.0. The integration now gets how to read and control each device model from the model list in aiorainpoint, instead of keeping its own copy. Your devices and entities stay as they are, and there is nothing to set up.

### What's new in aiorainpoint 0.3.0

**One list of supported models**

Each model the library supports now has a single entry that says how to read its data, what kind of device it is and, for valves and controllers, which unit its run time uses and how to open and close it. Adding a new model starts with one new entry there. Every supported model's readings are also tested against saved samples, so an update that changes what your device reports gets caught before it ships.

As always, if your device is missing support, please [submit a ticket](https://github.com/funkadelic/ha-rainpoint/issues/new?template=new_device.yml) so that it can be added.


### Fixed

* **deps:** bump aiorainpoint to 0.3.0 ([#339](https://github.com/funkadelic/ha-rainpoint/issues/339)) ([29b531c](https://github.com/funkadelic/ha-rainpoint/commit/29b531ced61fa1e303ababa6ee984164ae4e106b))

## [1.26.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.26.0...v1.26.1) (2026-11-11)

### What's new

**Nothing changes for you**

This release updates aiorainpoint to 0.2.1. Your devices and entities stay as they are, and there is nothing to set up.

### What's new in aiorainpoint 0.2.1

**More RainPoint models are recognized**

The product list that ships with the library now includes every model RainPoint publishes, among them the new HTV269FRF and the BZ, HIS and HPS families. If one of these devices has no dedicated support, you can turn on the opt-in generic entities to see its readings. Some of these models still won't get generic entities, because their readings can't be told apart.

As always, if your device is missing support, please [submit a ticket](https://github.com/funkadelic/ha-rainpoint/issues/new?template=new_device.yml) so that it can be added.


### Fixed

* **deps:** bump aiorainpoint to 0.2.1 ([#337](https://github.com/funkadelic/ha-rainpoint/issues/337)) ([7af61d6](https://github.com/funkadelic/ha-rainpoint/commit/7af61d60b06cb9316f71aa43a295bd56980be400))


### Changed

* import the catalog helpers from the aiorainpoint top level ([#336](https://github.com/funkadelic/ha-rainpoint/issues/336)) ([6c86d32](https://github.com/funkadelic/ha-rainpoint/commit/6c86d32570a2ea9367b2b3d85697289f18313ec1))


### Other Changes

* add what's new for 1.26.0 ([#330](https://github.com/funkadelic/ha-rainpoint/issues/330)) ([7455201](https://github.com/funkadelic/ha-rainpoint/commit/7455201457995562c4f4030bc1b8d8d2bcecd587))
* bump the actions group with 2 updates ([#333](https://github.com/funkadelic/ha-rainpoint/issues/333)) ([c91cf4c](https://github.com/funkadelic/ha-rainpoint/commit/c91cf4c2096e632513b2686d6de021d84827f24a))
* drop the redundant pytest-asyncio floor ([#335](https://github.com/funkadelic/ha-rainpoint/issues/335)) ([9ef8179](https://github.com/funkadelic/ha-rainpoint/commit/9ef8179b82d81d3f6c1167c9a63c2991e00131be))
* require a what's new section on release PRs ([#331](https://github.com/funkadelic/ha-rainpoint/issues/331)) ([27c7582](https://github.com/funkadelic/ha-rainpoint/commit/27c75821e3ff2220e51181c6cc20a80e3f592a6d))

## [1.26.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.25.3...v1.26.0) (2026-11-09)

### What's new

**The HTP115FRF watering timer is supported**

You get a valve you can open and close, a run length setting, run duration and signal sensors, and a low battery alert. It was built from a capture of an idle timer, so behavior during a watering hasn't been confirmed yet.

**CO2, temperature and humidity readings now work**

The HCS0530THO and HCS014ARF now report their readings, including high and low values.

### Thanks

Thanks to **@Bigamusj** for the HTP115FRF capture, which made this release's new device support possible.


### Added

* support the HTP115FRF watering timer ([#329](https://github.com/funkadelic/ha-rainpoint/issues/329)) ([31b93f9](https://github.com/funkadelic/ha-rainpoint/commit/31b93f943d3ca39c46b9b29a0a86a92003a91250))


### Other Changes

* bring the contributing guide and README up to date ([#325](https://github.com/funkadelic/ha-rainpoint/issues/325)) ([3709491](https://github.com/funkadelic/ha-rainpoint/commit/370949162bc1b42099d7688d0c426a11695ffb66))

## [1.25.3](https://github.com/funkadelic/ha-rainpoint/compare/v1.25.2...v1.25.3) (2026-11-05)

### What's new

**RainPoint connection code now comes from its own package**

The code that talks to the RainPoint cloud now lives in a separate package, aiorainpoint. Home Assistant installs it from PyPI the first time the updated integration loads, so it needs internet access to PyPI on that restart. Your devices and entities stay as they are.

If you added `custom_components.rainpoint.api: debug` under `logger:` in `configuration.yaml`, change it to `aiorainpoint: debug`. The "Enable debug logging" button on the integration page already covers both.


### Fixed

* **deps:** bump aiorainpoint to 0.1.2 ([#324](https://github.com/funkadelic/ha-rainpoint/issues/324)) ([ce29a79](https://github.com/funkadelic/ha-rainpoint/commit/ce29a796d3431f3984469cca00e785976277ad6f))


### Changed

* add a common error type and a typed push target to the cloud client ([#311](https://github.com/funkadelic/ha-rainpoint/issues/311)) ([81d4c71](https://github.com/funkadelic/ha-rainpoint/commit/81d4c71ffd31cf81a89810615bb96b644044f7d8))
* keep the device model list inside the cloud client ([#310](https://github.com/funkadelic/ha-rainpoint/issues/310)) ([362ce39](https://github.com/funkadelic/ha-rainpoint/commit/362ce392fbf4d900ed69a65f26f33fe03d630818))
* make the client's integration-facing helpers public ([#309](https://github.com/funkadelic/ha-rainpoint/issues/309)) ([12a7a60](https://github.com/funkadelic/ha-rainpoint/commit/12a7a600cf754241987a61c1064463618a398510))
* use the aiorainpoint package for the RainPoint connection ([#320](https://github.com/funkadelic/ha-rainpoint/issues/320)) ([b2939a8](https://github.com/funkadelic/ha-rainpoint/commit/b2939a8bd603fbda5ee7b4bcf20935b6185f18bf))


### Other Changes

* add what's new for 1.25.2 and tidy the README ([#307](https://github.com/funkadelic/ha-rainpoint/issues/307)) ([8443bc9](https://github.com/funkadelic/ha-rainpoint/commit/8443bc93a1f131500162350f0344a63cb3fea830))
* bump the actions group with 2 updates ([#319](https://github.com/funkadelic/ha-rainpoint/issues/319)) ([1542e83](https://github.com/funkadelic/ha-rainpoint/commit/1542e835fd4cceb9885df286d685e991185754a3))
* bump the pip group with 2 updates ([#316](https://github.com/funkadelic/ha-rainpoint/issues/316)) ([d24a124](https://github.com/funkadelic/ha-rainpoint/commit/d24a1241d39f5b16d197c3903d59ceb9daa18f8b))
* **catalog:** refresh the product catalog snapshot ([#314](https://github.com/funkadelic/ha-rainpoint/issues/314)) ([1ca8ee8](https://github.com/funkadelic/ha-rainpoint/commit/1ca8ee8817395bd43173e61287692c9dd1e0d840))
* include the client library logger in the YAML debug setup ([#321](https://github.com/funkadelic/ha-rainpoint/issues/321)) ([e5e5ff8](https://github.com/funkadelic/ha-rainpoint/commit/e5e5ff830442544a8dcb2a630d43ab34540273cc))
* pin the client's control failure text ([#322](https://github.com/funkadelic/ha-rainpoint/issues/322)) ([78d1177](https://github.com/funkadelic/ha-rainpoint/commit/78d1177fc73a5e8f19ece984d3cf91003f853f6f))
* pre-commit autoupdate ([#315](https://github.com/funkadelic/ha-rainpoint/issues/315)) ([b114c6e](https://github.com/funkadelic/ha-rainpoint/commit/b114c6e4ad35a0d1566e42e013378578f32492a5))
* refuse a stable release that pins a pre-release client ([#323](https://github.com/funkadelic/ha-rainpoint/issues/323)) ([0f50dce](https://github.com/funkadelic/ha-rainpoint/commit/0f50dce562f1ef018f589d8057a10fb21ee6f0cd))
* update mutmut requirement from &lt;4,&gt;=3.8.0 to &gt;=3.8.1,&lt;4 ([#317](https://github.com/funkadelic/ha-rainpoint/issues/317)) ([c6f9b52](https://github.com/funkadelic/ha-rainpoint/commit/c6f9b52e1a9f1a8d484698fe72b63ee9afc0cb32))
* use made-up device identifiers in test fixtures ([#312](https://github.com/funkadelic/ha-rainpoint/issues/312)) ([af01eb5](https://github.com/funkadelic/ha-rainpoint/commit/af01eb5b551872fe6fec709c55d1150dbf2cd826))
* use made-up identifiers in the captured push topic fixture ([#313](https://github.com/funkadelic/ha-rainpoint/issues/313)) ([61866ed](https://github.com/funkadelic/ha-rainpoint/commit/61866edd1f782adcbb940a37c756c778ff5cf975))

## [1.25.2](https://github.com/funkadelic/ha-rainpoint/compare/v1.25.1...v1.25.2) (2026-10-27)

### What's new

**Retail model names on device pages**

A sensor that RainPoint sells under a different name from the one it reports now shows the name on the box on its device page. For example, the HCS0565ARF pool sensor reports itself as an HCS0528ARF, and its page now says HCS0565ARF. The reported model is still listed as the model ID, and entity IDs don't change.

### Thanks

Thanks to **@jpjupiter** for reporting the HCS0565ARF and sending diagnostics.


### Fixed

* show the retail model name on sub-device pages ([#306](https://github.com/funkadelic/ha-rainpoint/issues/306)) ([2c11044](https://github.com/funkadelic/ha-rainpoint/commit/2c110446d03228eb7010d69286b0484878cfd58d))


### Other Changes

* bump pytest-homeassistant-custom-component ([#304](https://github.com/funkadelic/ha-rainpoint/issues/304)) ([1fa18ab](https://github.com/funkadelic/ha-rainpoint/commit/1fa18ab40f37e4640257bfa85396acc9f5e8c741))
* bump the actions group across 1 directory with 3 updates ([#305](https://github.com/funkadelic/ha-rainpoint/issues/305)) ([82d7e5b](https://github.com/funkadelic/ha-rainpoint/commit/82d7e5b32155e43b5547018fa750c19ef1253b67))
* **catalog:** refresh the product catalog snapshot ([#301](https://github.com/funkadelic/ha-rainpoint/issues/301)) ([b384dc6](https://github.com/funkadelic/ha-rainpoint/commit/b384dc68f333863de9c1334bd9177d019e5776f7))
* check catalog shape instead of fixed counts ([#302](https://github.com/funkadelic/ha-rainpoint/issues/302)) ([b849eb2](https://github.com/funkadelic/ha-rainpoint/commit/b849eb26599cf29a8cec3e2025b6602c076c82c0))

## [1.25.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.25.0...v1.25.1) (2026-10-21)

### What's new

**Hubs and their devices stay grouped**

Each valve, sensor and timer stays listed under its hub on the device page after Home Assistant 2027.8, which drops the older linking method this integration used. Nothing changes on your side, and no device is re-created.

**Other fixes**

The automation editor now shows the RainPoint reload action's response as optional rather than required.

The HTV145FRF water usage conversion now matches a second, two-hour run (82.2 gal in the RainPoint app) to the app's rounding.

### Thanks

Thanks to **@AutomagicWorks** for the second HTV145FRF calibration run.


### Fixed

* correct the reload action's response flag and add mypy to CI ([#295](https://github.com/funkadelic/ha-rainpoint/issues/295)) ([3b97cee](https://github.com/funkadelic/ha-rainpoint/commit/3b97cee7cac6be5e9087df8dc0ac4332d4ab15c1))
* keep sub-devices linked to their hub after Home Assistant 2027.8 ([#297](https://github.com/funkadelic/ha-rainpoint/issues/297)) ([83faab1](https://github.com/funkadelic/ha-rainpoint/commit/83faab17e5398f6b7503d4fc7d8d7efaf8d3d1a2))


### Changed

* guard valve reads and document the sensor platform ([#296](https://github.com/funkadelic/ha-rainpoint/issues/296)) ([0394c85](https://github.com/funkadelic/ha-rainpoint/commit/0394c85ef187d0dd2cfeb8d0823b833b62d8c4ef))


### Other Changes

* lint PR titles on pull_request instead of pull_request_target ([#299](https://github.com/funkadelic/ha-rainpoint/issues/299)) ([6dad743](https://github.com/funkadelic/ha-rainpoint/commit/6dad7435993706da1b40cb1e468c2a2d7780f90d))
* note the second HTV145FRF water usage calibration point ([#294](https://github.com/funkadelic/ha-rainpoint/issues/294)) ([01a30bd](https://github.com/funkadelic/ha-rainpoint/commit/01a30bdba32fd4d9d20bce5cb29420d575c47798))

## [1.25.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.24.2...v1.25.0) (2026-10-20)

### What's new

**Water usage on the HTV145FRF**

The HTV145FRF timer now has a Zone 1 Water Used sensor that shows how many gallons its last run used. The conversion was checked against one run's reading in the RainPoint app.

**Other fixes**

A diagnostics download for a multi-zone valve now keeps its last 10 distinct states instead of its last 10 reports, so repeated identical reports no longer fill the history.

### Thanks

Thanks to **@AutomagicWorks** for the HTV145FRF capture, the matching RainPoint app reading, and the patch, which made this release's water usage sensor possible.


### Added

* show last-run water usage on the HTV145FRF ([#293](https://github.com/funkadelic/ha-rainpoint/issues/293)) ([d28f271](https://github.com/funkadelic/ha-rainpoint/commit/d28f27153ec1da6523f75eed6b327e1b81eeafba))


### Fixed

* accept newer paho-mqtt versions ([#279](https://github.com/funkadelic/ha-rainpoint/issues/279)) ([5b9d22a](https://github.com/funkadelic/ha-rainpoint/commit/5b9d22a72fa0fe4c43e69b57bf4f25c77f66b076))
* keep only distinct device states in payload history for more valve models ([#284](https://github.com/funkadelic/ha-rainpoint/issues/284)) ([ebda9c9](https://github.com/funkadelic/ha-rainpoint/commit/ebda9c9c72326a2e7e361913532ddc82735e0400))


### Changed

* decouple the api package from Home Assistant ([#280](https://github.com/funkadelic/ha-rainpoint/issues/280)) ([5e8608f](https://github.com/funkadelic/ha-rainpoint/commit/5e8608f553f89ebe892b534f4e9bb050c3169a57))


### Other Changes

* bump pytest-homeassistant-custom-component ([#277](https://github.com/funkadelic/ha-rainpoint/issues/277)) ([5c2f66a](https://github.com/funkadelic/ha-rainpoint/commit/5c2f66a0d118218070e378019f1b169170c67e8b))
* bump pytest-homeassistant-custom-component ([#282](https://github.com/funkadelic/ha-rainpoint/issues/282)) ([5123538](https://github.com/funkadelic/ha-rainpoint/commit/5123538b266bef35691d8091d24f38d81133a7a6))
* bump pytest-homeassistant-custom-component ([#288](https://github.com/funkadelic/ha-rainpoint/issues/288)) ([9cf650c](https://github.com/funkadelic/ha-rainpoint/commit/9cf650c15703f23413f0628075c6344b9cdf2bfd))
* bump pytest-homeassistant-custom-component ([#290](https://github.com/funkadelic/ha-rainpoint/issues/290)) ([f2d379e](https://github.com/funkadelic/ha-rainpoint/commit/f2d379ed5b6164590cb51e79db39d93ed61973b8))
* bump SonarSource/sonarqube-scan-action ([#283](https://github.com/funkadelic/ha-rainpoint/issues/283)) ([303e829](https://github.com/funkadelic/ha-rainpoint/commit/303e829c20cc3a3f2f0cb895a2feede2e7006ec4))
* bump the actions group across 1 directory with 2 updates ([#289](https://github.com/funkadelic/ha-rainpoint/issues/289)) ([b089b35](https://github.com/funkadelic/ha-rainpoint/commit/b089b35e963d067434a2dd5b3ae7f75a2107a25f))
* bump the actions group across 1 directory with 2 updates ([#291](https://github.com/funkadelic/ha-rainpoint/issues/291)) ([be05558](https://github.com/funkadelic/ha-rainpoint/commit/be05558795e7a47f729fbe40ddb8d9c232ef9d5a))
* bump the actions group with 2 updates ([#278](https://github.com/funkadelic/ha-rainpoint/issues/278)) ([5dcc040](https://github.com/funkadelic/ha-rainpoint/commit/5dcc04097e6818c973d89d90014b674017a4d468))
* **catalog:** refresh the product catalog snapshot ([#287](https://github.com/funkadelic/ha-rainpoint/issues/287)) ([a6a5433](https://github.com/funkadelic/ha-rainpoint/commit/a6a543347d4d2ee34b260d4501b3c54c4b8969f8))
* pass next_name_part to the HA 2026.10 naming helper ([#286](https://github.com/funkadelic/ha-rainpoint/issues/286)) ([73ac13b](https://github.com/funkadelic/ha-rainpoint/commit/73ac13b1520bd30da9a72e6e4411cb661957db7f))
* pass the app token's client-id instead of the deprecated app-id ([#275](https://github.com/funkadelic/ha-rainpoint/issues/275)) ([78af289](https://github.com/funkadelic/ha-rainpoint/commit/78af2891403d50e49b378d5f9e0208b0b3fc1402))
* pre-commit autoupdate ([#281](https://github.com/funkadelic/ha-rainpoint/issues/281)) ([9fb3e5a](https://github.com/funkadelic/ha-rainpoint/commit/9fb3e5a15c4116ee2ba10c8ca15302b206a6b501))
* skip duplicate and superseded workflow runs ([#285](https://github.com/funkadelic/ha-rainpoint/issues/285)) ([7a4dba7](https://github.com/funkadelic/ha-rainpoint/commit/7a4dba77a825bacfcf424ed2adb16616cd4bc9f1))

## [1.24.2](https://github.com/funkadelic/ha-rainpoint/compare/v1.24.1...v1.24.2) (2026-09-23)

### What's new

**Valve fixes**

- Some valve controllers send reports in a format the integration didn't recognize, so their zones never appeared. Those zones now show up.
- A multi-zone valve no longer shows a running zone as closed, loses a zone, or reports the wrong run time when its report arrives at certain seconds of the day.
- In rare cases a multi-zone valve's signal strength sensor showed its water usage count. It now shows the real signal.


### Fixed

* decode valve reports that start with 01# ([#264](https://github.com/funkadelic/ha-rainpoint/issues/264)) ([51d0951](https://github.com/funkadelic/ha-rainpoint/commit/51d0951ac1f5f768de517a9fde95a9fb011dc28a))
* read valve signal strength from the right record ([#268](https://github.com/funkadelic/ha-rainpoint/issues/268)) ([3a6fb68](https://github.com/funkadelic/ha-rainpoint/commit/3a6fb6803cb1e4ef1a2d8943fdcac4928ae481a8))
* stop valves occasionally showing the wrong zone state ([#267](https://github.com/funkadelic/ha-rainpoint/issues/267)) ([e307398](https://github.com/funkadelic/ha-rainpoint/commit/e3073981a04f60c6b6294f83fb4019123a3dbc05))


### Other Changes

* bump the actions group with 2 updates ([#274](https://github.com/funkadelic/ha-rainpoint/issues/274)) ([f49df21](https://github.com/funkadelic/ha-rainpoint/commit/f49df21d67dd28f6a192899e2d1eb245e8339f6e))
* group dependabot updates and add a release cooldown ([#273](https://github.com/funkadelic/ha-rainpoint/issues/273)) ([5327d3f](https://github.com/funkadelic/ha-rainpoint/commit/5327d3f8a75ff587217af644e30a6aee3fcb559a))
* keep the annotation out of the sonar project version ([#269](https://github.com/funkadelic/ha-rainpoint/issues/269)) ([5aad49a](https://github.com/funkadelic/ha-rainpoint/commit/5aad49abf4e1865f76699481d319efb733234b3a))
* update mutmut requirement from &lt;4,&gt;=3.7 to &gt;=3.8.0,&lt;4 ([#271](https://github.com/funkadelic/ha-rainpoint/issues/271)) ([3b1492c](https://github.com/funkadelic/ha-rainpoint/commit/3b1492c62b70e6c194348bbfe68f58cc5920b568))

## [1.24.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.24.0...v1.24.1) (2026-09-16)

### What's new

**Catalog Readings shows what your device actually sends**

The Catalog Readings sensor (disabled by default) lists every reading RainPoint's product data says a model can send. It now also shows which of those your device sent in its latest report, so you can tell a reading the hardware never sends from one that arrives but this integration does not read yet.

**Behind the scenes**

Mutation testing found behavior the existing tests never checked, and new tests now cover it. A future change is now less likely to break something unnoticed.


### Fixed

* show which catalog readings a device actually sends ([#256](https://github.com/funkadelic/ha-rainpoint/issues/256)) ([57884ed](https://github.com/funkadelic/ha-rainpoint/commit/57884eded1f7b12d8a28f976c8281cc22713d250))


### Other Changes

* bump astral-sh/setup-uv from 10.0.1 to 10.1.0 ([#261](https://github.com/funkadelic/ha-rainpoint/issues/261)) ([861e630](https://github.com/funkadelic/ha-rainpoint/commit/861e630471c804b3480a0f621124fbf6a94ab50d))
* bump home-assistant/actions/hassfest ([#263](https://github.com/funkadelic/ha-rainpoint/issues/263)) ([3e35b8e](https://github.com/funkadelic/ha-rainpoint/commit/3e35b8e9a42202fa7ba377873315e60d534b9952))
* bump pytest-homeassistant-custom-component ([#262](https://github.com/funkadelic/ha-rainpoint/issues/262)) ([13b74e9](https://github.com/funkadelic/ha-rainpoint/commit/13b74e92a3b71b8cfc5a1081e54aa7a95b4c9a59))
* cover behaviour that mutation testing showed was unchecked ([#260](https://github.com/funkadelic/ha-rainpoint/issues/260)) ([3618697](https://github.com/funkadelic/ha-rainpoint/commit/361869780578c7e2904f422eb73da40bfb550a2c))
* tune mutmut config and document a memory cap for full runs ([#259](https://github.com/funkadelic/ha-rainpoint/issues/259)) ([ada4d95](https://github.com/funkadelic/ha-rainpoint/commit/ada4d95e8ed6bcc256d32305fbb97df83c5adfba))

## [1.24.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.23.0...v1.24.0) (2026-09-11)

### What's new

**The battery percentage is gone, replaced by Battery Low**

- RainPoint's cloud never sent a charge level, only a low or normal condition, so the old percentage read 100% while the cells were healthy and went blank once they were not. Every device that reports the condition now gets a **Battery Low** sensor, on while RainPoint says its cells are low.
- It is a new entity with its own ID, so an automation, script or dashboard pointing at a battery percentage needs pointing at Battery Low. One watching the old percentage for a low reading could never have fired anyway.
- The old entities stay in your registry until you remove them. A repair card offers to clear them, one device at a time, and removing them also deletes their recorded history.
- The temperature and humidity sensor and the CO2 sensor report no battery condition, so they get no battery entity at all. The opt-in entities for unsupported devices keep their percentage for now.

**Valves no longer drop out when their batteries run low**

Zones on the HTV213FRF, HTV245FRF, HTV345FRF, HTV405FRF and HTV0540FRF went unavailable once the batteries went low, and could not be opened or closed, with the valve still connected and reporting normally. They stay available now until the connection drops. The HTV0540FRF also reports its battery condition for the first time.

**The HTP160FRF water timer is supported**

It gets a valve you can open and close and a run duration to set beside it, plus battery, signal strength and run duration readings, the same set the HTV113FRF, HTV145FRF and HTV157B have. The payload came from an idle timer, so a running one still needs checking on hardware.

**Signal strength**

- A signal strength of 0 dBm now reads unknown, since the device sent nothing at all. On a hub those zeroes went into your long-term statistics and stayed there.
- The HTV0540FRF valve hub sends no signal and no longer reports one. The rain gauge does send one, and it is now read.

**Working out what a device reports**

- A diagnostics download now carries the last few different readings from each device, not only the current one, so one file usually covers what used to take several. The readings go back as far as the last Home Assistant restart.
- Supported devices gain a **Catalog Readings** sensor, disabled by default, listing every reading RainPoint's own product data says that model can send beside the ones this integration actually read from yours.

### Thanks

Thanks to **@Patrice91150** for the HTP160FRF payload behind this release's new device support.



### Added

* carry earlier device readings in the diagnostics download ([#254](https://github.com/funkadelic/ha-rainpoint/issues/254)) ([f72dc3f](https://github.com/funkadelic/ha-rainpoint/commit/f72dc3fb148a1251306a32762db1a1204cc3d03b))
* replace the battery percentage with a low battery reading ([#252](https://github.com/funkadelic/ha-rainpoint/issues/252)) ([70d7d99](https://github.com/funkadelic/ha-rainpoint/commit/70d7d99e635da1fed024ff9e4b3e1327ba25c0bd))
* show when a device's batteries are running low ([#249](https://github.com/funkadelic/ha-rainpoint/issues/249)) ([5ce5fa3](https://github.com/funkadelic/ha-rainpoint/commit/5ce5fa3f7445a5c798728152e33a80e027101a01))
* show which readings a device sends that this integration does not read ([#255](https://github.com/funkadelic/ha-rainpoint/issues/255)) ([ed83717](https://github.com/funkadelic/ha-rainpoint/commit/ed83717c5045688af29a568028f6942430bab107))
* support the HTP160FRF single-outlet water timer ([#246](https://github.com/funkadelic/ha-rainpoint/issues/246)) ([181e296](https://github.com/funkadelic/ha-rainpoint/commit/181e296332aed8f61c418030754dafa832335175))


### Fixed

* keep HTV0540FRF zones available when the battery runs low ([#251](https://github.com/funkadelic/ha-rainpoint/issues/251)) ([a26774f](https://github.com/funkadelic/ha-rainpoint/commit/a26774f1c58c3cc7d86b029a90f410b3c2bc9177))
* keep the battery percentage out of long-term statistics ([#250](https://github.com/funkadelic/ha-rainpoint/issues/250)) ([6eb6383](https://github.com/funkadelic/ha-rainpoint/commit/6eb6383a62e525511d57698b252628cb9e7ee692))
* keep valve zones available when the battery runs low ([#248](https://github.com/funkadelic/ha-rainpoint/issues/248)) ([be1a7bc](https://github.com/funkadelic/ha-rainpoint/commit/be1a7bc6fee8da4412df97387378062032750cb2))
* stop showing a signal strength the device never sent ([#253](https://github.com/funkadelic/ha-rainpoint/issues/253)) ([dafd1e8](https://github.com/funkadelic/ha-rainpoint/commit/dafd1e896cdda43b86629bdf6673a4184e1e9ee8))


### Other Changes

* **catalog:** refresh the product catalog snapshot ([#244](https://github.com/funkadelic/ha-rainpoint/issues/244)) ([fbbc7e3](https://github.com/funkadelic/ha-rainpoint/commit/fbbc7e3a7be7e72cb25714997d16113605b2acbf))
* explain how to install a beta build from HACS ([#247](https://github.com/funkadelic/ha-rainpoint/issues/247)) ([b666fe7](https://github.com/funkadelic/ha-rainpoint/commit/b666fe70e69e4851e2f1aba96ecbfc63064f1872))

## [1.23.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.22.0...v1.23.0) (2026-09-09)

### What's new

**The HCS044FRF rain detector is supported**

- It gets a Rain Detected sensor, plus battery, signal strength, firmware and last updated. It reports only wet or dry, so there are no rainfall totals for it.

**The HTV157B water timer is supported**

- It gets a valve you can open and close and a run duration to set beside it, the same as the HTV113FRF and HTV145FRF.

The HTV113FRF and HTV145FRF also gained battery, signal strength and run duration readings. Their valve could show as unavailable in Home Assistant while the timer was working normally, depending on what battery status it reported. It stays available now.

### Thanks

Thanks to **@gkelldealerdash** for the HCS044FRF payload and for describing what the RainPoint app showed, and to **@marea52** and **@bergamo84** for the HTV157B payloads, which made this release's new device support possible.


### Added

* support HCS044FRF rain detector ([#234](https://github.com/funkadelic/ha-rainpoint/issues/234)) ([93ddbf0](https://github.com/funkadelic/ha-rainpoint/commit/93ddbf0970b390cbfda4961fe2d79b4a99428e4c))
* support the HTV157B single-outlet water timer ([#243](https://github.com/funkadelic/ha-rainpoint/issues/243)) ([ed413c7](https://github.com/funkadelic/ha-rainpoint/commit/ed413c7074222c32c737254458e7c546f8e10494))


### Other Changes

* bump pytest-homeassistant-custom-component ([#241](https://github.com/funkadelic/ha-rainpoint/issues/241)) ([46e2e21](https://github.com/funkadelic/ha-rainpoint/commit/46e2e211c9740a95dd1402e07ed26e9002a243f1))
* bump pytest-homeassistant-custom-component from 0.13.357 to 0.13.359 ([#233](https://github.com/funkadelic/ha-rainpoint/issues/233)) ([4104f9a](https://github.com/funkadelic/ha-rainpoint/commit/4104f9a9efd827a5b4fc38886bbac4a3e6714dd4))
* pre-commit autoupdate ([#240](https://github.com/funkadelic/ha-rainpoint/issues/240)) ([fc769ae](https://github.com/funkadelic/ha-rainpoint/commit/fc769ae6149c247b5331d341ba37069e75a2d43d))
* raise the coverage gates to 100% ([#236](https://github.com/funkadelic/ha-rainpoint/issues/236)) ([0239ea1](https://github.com/funkadelic/ha-rainpoint/commit/0239ea15fc62d7fe45b1adb7694d7ad33bd04914))
* replace vague comments and docstrings with the actual behaviour ([#242](https://github.com/funkadelic/ha-rainpoint/issues/242)) ([5d4e89c](https://github.com/funkadelic/ha-rainpoint/commit/5d4e89c7929660a7ce915b3c9769972f26824257))

## [1.22.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.21.2...v1.22.0) (2026-08-31)

### What's new

**If you use unverified generic device control**

- When a device gains controls for the first time, **Settings → Repairs** now raises a notice naming the device and how many controls it gained. Turning the option on covers the devices on your account at that moment, so one that shows up later, or that only becomes controllable later, gets a notice instead of picking up controls quietly. They work straight away; dismiss the notice once you have had a look.
- Every unverified sensor and control now carries its own origin in its attributes: the catalog entry it was built from, and the catalog snapshot that supplied it. Including those in a report saves a round trip.

Renaming a hub or a sensor in the RainPoint app now reaches its Home Assistant device page on the next update, rather than after a restart. The card that clears out rows an older version left behind now also covers a device you have already taken off your RainPoint account.


### Added

* show where an unverified reading came from, and say when a device gains controls ([#232](https://github.com/funkadelic/ha-rainpoint/issues/232)) ([bbe3380](https://github.com/funkadelic/ha-rainpoint/commit/bbe33804717e6177dab945954937c1a64d191864))


### Fixed

* keep a Bluetooth valve on its own endpoint when the catalog cannot place its variant ([#231](https://github.com/funkadelic/ha-rainpoint/issues/231)) ([827b33c](https://github.com/funkadelic/ha-rainpoint/commit/827b33c80bed1064d5ecbd409e20d2b5291795d4))
* offer the rows a retired entity class left behind when its device leaves ([#227](https://github.com/funkadelic/ha-rainpoint/issues/227)) ([4067c1e](https://github.com/funkadelic/ha-rainpoint/commit/4067c1e97f19d5deaf7c2440c95bb5c649044608))
* show a device's current name on its device page after a rename ([#226](https://github.com/funkadelic/ha-rainpoint/issues/226)) ([0f92438](https://github.com/funkadelic/ha-rainpoint/commit/0f9243802d1adecc850edd3b1a492e2b2d141350))


### Other Changes

* attribute Codecov test analytics results to their source files ([#229](https://github.com/funkadelic/ha-rainpoint/issues/229)) ([af4068f](https://github.com/funkadelic/ha-rainpoint/commit/af4068fde8c026d0b6c141aee3f39fc665934b1a))

## [1.21.2](https://github.com/funkadelic/ha-rainpoint/compare/v1.21.1...v1.21.2) (2026-08-28)

### What's new

- The Firmware field at the top of a device page now updates after an upgrade, on hubs and sensors alike. 1.21.1 fixed the Firmware Version reading, but the header above it kept the old value until a restart or reload, so one page could show two different versions at once.
- If something keeps signing this integration out of your RainPoint account, the log now warns you after the third time in an hour and says how many, which is the line to quote if you report it. A single sign-out, which is what you get when you log in on the RainPoint phone app, still logs quietly.


### Fixed

* show the current firmware version on the device page after an upgrade ([#225](https://github.com/funkadelic/ha-rainpoint/issues/225)) ([f4f3c3a](https://github.com/funkadelic/ha-rainpoint/commit/f4f3c3aeb83b9c4710694571e9d6e9a451592162))
* warn in the log when the account keeps getting signed out ([#224](https://github.com/funkadelic/ha-rainpoint/issues/224)) ([bcfb480](https://github.com/funkadelic/ha-rainpoint/commit/bcfb4806665480efee1549bb0f7e40452bede48e))


### Other Changes

* bump pytest-homeassistant-custom-component from 0.13.356 to 0.13.357 ([#222](https://github.com/funkadelic/ha-rainpoint/issues/222)) ([ab5c23e](https://github.com/funkadelic/ha-rainpoint/commit/ab5c23e728575ed38e49e3e79a807869656ad99d))
* keep Dependabot off the minimum-version test pins ([#220](https://github.com/funkadelic/ha-rainpoint/issues/220)) ([b9e74d9](https://github.com/funkadelic/ha-rainpoint/commit/b9e74d9d74f6dd5fbf976c4831ed971bf420409f))
* remove a duplicate pool sensor entry from the model list ([#223](https://github.com/funkadelic/ha-rainpoint/issues/223)) ([b128901](https://github.com/funkadelic/ha-rainpoint/commit/b128901b37bb581db9cf8c48b798d98dac9f36c8))

## [1.21.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.21.0...v1.21.1) (2026-08-26)

### What's new

**Hub readings that used to need a restart**

- After your hub installs a firmware upgrade, the Firmware Version reading now updates on its own. It used to show the old version until you restarted Home Assistant or reloaded the integration, so the same hub reported two different versions at once.
- The RF Communication Channel now follows the hub. A channel changed in the RainPoint app used to stay at its old value in Home Assistant until a reload.

The Firmware Update entity also shows a firmware icon now, rather than the RainPoint logo.


### Fixed

* keep the hub firmware version and RF channel up to date ([#219](https://github.com/funkadelic/ha-rainpoint/issues/219)) ([fec1ea6](https://github.com/funkadelic/ha-rainpoint/commit/fec1ea6ce4c2328a960fd5ad52268404e816324b))
* show a firmware icon on the update entity instead of the RainPoint logo ([#218](https://github.com/funkadelic/ha-rainpoint/issues/218)) ([c8b3b11](https://github.com/funkadelic/ha-rainpoint/commit/c8b3b1104d33baeca21d37c06e7dc4de1d86f420))


### Other Changes

* allow the release workflow to be dispatched by hand ([#216](https://github.com/funkadelic/ha-rainpoint/issues/216)) ([414889e](https://github.com/funkadelic/ha-rainpoint/commit/414889ee1822f9e510a9af77dd7d0d8980e02a4b))

## [1.21.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.20.0...v1.21.0) (2026-08-26)

### What's new

**Firmware updates show up in Home Assistant**

- Every hub and every sub-device now has a Firmware Update entity. It shows the version the device is running and whether RainPoint is offering a newer one, and it checks when Home Assistant starts and every six hours after that.
- You still install the update from the RainPoint app. RainPoint's changelog is not shown, because RainPoint sends it in Chinese whatever language the app asks for.

**Live updates now reach every hub on your account**

- If you have more than one hub, only one of them was getting live updates and the rest waited for the two-minute poll. All of them are live now.

**"Last Updated" is now called "Last Data Change"**

- The old name read as "last heard from". It moves only when a device's readings change or the device restarts, so a steady sensor can leave it unchanged for hours while the device is fine. This is a display change only. No entity ID changed and no history was lost.


### Added

* bring live updates to every hub on the account ([#211](https://github.com/funkadelic/ha-rainpoint/issues/211)) ([1a6e472](https://github.com/funkadelic/ha-rainpoint/commit/1a6e472bb035458e22e1c924179e625e2dac50a7))
* show firmware updates for sub-devices too ([#215](https://github.com/funkadelic/ha-rainpoint/issues/215)) ([e77d4a0](https://github.com/funkadelic/ha-rainpoint/commit/e77d4a06340e369547db4b0e4a9b09b0185ba652))
* show hub firmware updates in Home Assistant ([#212](https://github.com/funkadelic/ha-rainpoint/issues/212)) ([f173af1](https://github.com/funkadelic/ha-rainpoint/commit/f173af13b013f2b3bc32d0a3608e47f57154cfa8))


### Fixed

* handle multiple hubs paired to the same account ([220cbe0](https://github.com/funkadelic/ha-rainpoint/commit/220cbe011fadbf080ddf2c1c49e7984046846d00))
* keep device identifiers out of the push channel's log lines ([#214](https://github.com/funkadelic/ha-rainpoint/issues/214)) ([65b9eaf](https://github.com/funkadelic/ha-rainpoint/commit/65b9eafd727143a3a10f8ea92d36876fce800152))
* name the last-data-change sensor for what it reports ([#213](https://github.com/funkadelic/ha-rainpoint/issues/213)) ([8bc490c](https://github.com/funkadelic/ha-rainpoint/commit/8bc490c888f29ae26c2fa2d1e24443f2ec6373cc))


### Other Changes

* bump astral-sh/setup-uv from 9.0.0 to 10.0.1 ([#209](https://github.com/funkadelic/ha-rainpoint/issues/209)) ([7a5dd6c](https://github.com/funkadelic/ha-rainpoint/commit/7a5dd6c2e77db894d7f6320fde758b9c5a86ce39))
* **scripts:** triage a diagnostics file for new-model support ([#206](https://github.com/funkadelic/ha-rainpoint/issues/206)) ([312fe34](https://github.com/funkadelic/ha-rainpoint/commit/312fe341b5258bcb692d6d9d230693bb59d754a5))

## [1.20.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.19.1...v1.20.0) (2026-08-24)

### What's new

**The HTV445FRF 4-zone valve hub is supported**

- Each of the four zones gets a valve you can open and close, a run duration to set beside it, and run duration and water used sensors, the same as the other valve hubs.

### Thanks

Thanks to **@rohanpillai20** for the diagnostics file, and for running the beta build against their HTV445FRF to confirm the valves move and the water used readings match the RainPoint app.


### Added

* add HTV445FRF 4-zone valve support ([#204](https://github.com/funkadelic/ha-rainpoint/issues/204)) ([35f4410](https://github.com/funkadelic/ha-rainpoint/commit/35f44100522c38862b11a3f342c04960d1d53596))

## [1.19.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.19.0...v1.19.1) (2026-08-21)

### What's new

**Pool sensors now show their readings**

- Your HCS0528ARF or HCS015ARF was showing Unknown for temperature and battery. It now shows what the sensor sends.
- The Pool High Temperature and Pool Low Temperature entities are removed. The sensor sends one reading, and the daily high and low the RainPoint app shows are worked out by the app itself. Home Assistant may offer a Repairs card to clear the two leftover rows, which also deletes their recorded history.

**A Bluetooth-paired valve keeps its not-reporting notice**

- A valve paired over Bluetooth rather than to a hub could lose that notice for a few minutes at a time and then start its wait over. It now stays put.

### Thanks

Thanks to **@jdnworx** for the diagnostics file and for checking the pool temperature against the RainPoint app, which pinned the conversion.


### Fixed

* protect the devices behind a Bluetooth wrapper record during a shrink ([#199](https://github.com/funkadelic/ha-rainpoint/issues/199)) ([f986dac](https://github.com/funkadelic/ha-rainpoint/commit/f986dac1b120c54180068cda7d33dde5d5b5fda3))
* say why a hub's identity re-key was declined ([#198](https://github.com/funkadelic/ha-rainpoint/issues/198)) ([4a66828](https://github.com/funkadelic/ha-rainpoint/commit/4a6682838d76d1ba8869636e3e899c16aee1c8bb))
* show the pool sensor's temperature instead of Unknown ([#202](https://github.com/funkadelic/ha-rainpoint/issues/202)) ([6980136](https://github.com/funkadelic/ha-rainpoint/commit/6980136f324eb4658d0c7bbec174fa22530aa042))


### Other Changes

* pin that a restored leftover entities card clears when the device returns ([#197](https://github.com/funkadelic/ha-rainpoint/issues/197)) ([6e4f79d](https://github.com/funkadelic/ha-rainpoint/commit/6e4f79d0a4c11e2272c444081bdac04190ae0a3a))
* pin the poll tail that keeps a mid-poll hub push ([#196](https://github.com/funkadelic/ha-rainpoint/issues/196)) ([b4d3598](https://github.com/funkadelic/ha-rainpoint/commit/b4d3598c5e72006d5500c80a971aa1cb61f81ee2))

## [1.19.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.18.1...v1.19.0) (2026-08-19)


### What's new

**The HIC801W irrigation controller can now start and stop its stations**

- Each of the eight stations gets a valve you can open and close from Home Assistant, and a run duration to set beside it, the same as the valve hubs already have.
- Run lengths on this model are whole minutes, from 1 to 60, which is what the controller accepts. Changing a station's duration while that station is watering is refused with an explanation, as it is on the other models.
- While a station is running, its valve carries that run's length and the time the controller expects it to finish. The other seven stay bare, because the controller reports one run at a time rather than one per station.

### Thanks

Thanks to **@fredclappen** for running the beta builds against their HIC801W which generated the diagnostics which made HIC801W station control possible.


### Added

* start and stop stations on the HIC801W irrigation controller ([#184](https://github.com/funkadelic/ha-rainpoint/issues/184)) ([3e27405](https://github.com/funkadelic/ha-rainpoint/commit/3e2740589d80f7efc53c6c55c6f73bd401eeba8b))

## [1.18.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.18.0...v1.18.1) (2026-08-18)


### What's new

**An unreachable cloud no longer fills your log**

- When RainPoint's cloud or your own internet link goes down, every failed check used to write a full crash report into the Home Assistant log, and now writes a single line saying the cloud could not be reached.

**The push updates notice no longer appears when the cloud is unreachable**

- The **Settings → Repairs** notice saying real-time push updates are not arriving is meant for when push is down while the regular two-minute polling still works, and it tells you so. It is now held back while polling is failing too, since in that case the problem is the connection to RainPoint as a whole.
- The outage is still being timed while it is held back, so a push connection that really has stopped is reported on the first check after polling recovers rather than starting its wait over.

**Irrigation controller stations are protected from the unused entities card**

- The **Settings → Repairs** card that offers to remove a device's unused entity rows has always skipped watering zones, because a zone you have not run since the last restart looks exactly like one that is gone for good, and confirming the card deletes its history permanently. Irrigation controller stations are the same idea under a different word, and they are now skipped for the same reason.

**Also in this release**

- **README:** the steps for downloading a diagnostics file now match what you actually see on screen, and they say how to tell the account-wide file apart from a single device's file once both are in your downloads folder. The previous steps sent you to a menu that is not where that option lives.
- **README:** a table of contents, and the sections grouped so the setup, device and troubleshooting material each sit together.


### Fixed

* keep a cloud outage from filling the log and raising a repair ([a234656](https://github.com/funkadelic/ha-rainpoint/commit/a2346561d44751f76419f5a9dd5e32a5c8536270))


### Other Changes

* add a README table of contents and group the sections ([9b4493a](https://github.com/funkadelic/ha-rainpoint/commit/9b4493aac1d4523a32aaba514b4c02b2b294eb79))
* add a test count badge to the README ([#182](https://github.com/funkadelic/ha-rainpoint/issues/182)) ([3d3f3cc](https://github.com/funkadelic/ha-rainpoint/commit/3d3f3cc408c6401ffa6b1a5d9b1c836464200d7d))
* bound the release commit walk at the v1.18.0 release ([#188](https://github.com/funkadelic/ha-rainpoint/issues/188)) ([a0fb855](https://github.com/funkadelic/ha-rainpoint/commit/a0fb85517b3bcdda0394e7161d3068e0e45f87ff))
* bump astral-sh/setup-uv from 9.0.0 to 10.0.1 ([#192](https://github.com/funkadelic/ha-rainpoint/issues/192)) ([341ee20](https://github.com/funkadelic/ha-rainpoint/commit/341ee20946e655403915179e0dce2994a3d66bf9))
* bump schneegans/dynamic-badges-action from 1.7.0 to 1.9.0 ([#193](https://github.com/funkadelic/ha-rainpoint/issues/193)) ([34d7e29](https://github.com/funkadelic/ha-rainpoint/commit/34d7e29e8480bd90c275e68f6f1708ba1ac471e2))
* **catalog:** refresh the product catalog snapshot ([#190](https://github.com/funkadelic/ha-rainpoint/issues/190)) ([f26dbbe](https://github.com/funkadelic/ha-rainpoint/commit/f26dbbebb42d0c4d611a0dd1d12ee994e4ca72fd))
* fail a release PR that moves the version backwards ([4b126dd](https://github.com/funkadelic/ha-rainpoint/commit/4b126ddb3d587b3c572cb347412528ba09b0e56a))
* move the release walk bound to where it is read ([#189](https://github.com/funkadelic/ha-rainpoint/issues/189)) ([92dc1fa](https://github.com/funkadelic/ha-rainpoint/commit/92dc1fa53057ba915c9899ed41299ee077f5cf87))
* open a PR when the product catalog drifts ([#191](https://github.com/funkadelic/ha-rainpoint/issues/191)) ([44af567](https://github.com/funkadelic/ha-rainpoint/commit/44af5673b82aba2f421bca4b08f9a74b34420a5e))
* set up mutation testing with mutmut ([#185](https://github.com/funkadelic/ha-rainpoint/issues/185)) ([c1b0435](https://github.com/funkadelic/ha-rainpoint/commit/c1b04359f7aaedcfa88b90cce8abd240e7a533fe))
* test against current Home Assistant and the supported floor ([#194](https://github.com/funkadelic/ha-rainpoint/issues/194)) ([be17e76](https://github.com/funkadelic/ha-rainpoint/commit/be17e76a5e825e6b3f97539aad3ecf26ac54eae9))

## [1.18.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.17.0...v1.18.0) (2026-08-16)


### What's new

**The HCS008FRF water flow meter now reports real readings**

- If you have one of these meters, every reading on it showed as Unknown. The model was listed as supported, but nothing behind it ever read what the meter sends. It now reports real values, and they match what the RainPoint app shows.
- New: a live **Flow Rate**, in liters per minute.
- Water used and how long the run lasted, for both the run in progress and the last completed one. The two "current" readings sit at zero between runs, matching the "--" the app shows while the meter is idle.
- Water used today and over the meter's lifetime, in liters. The lifetime total can feed Home Assistant's water dashboard.
- Battery, signal strength, firmware version and last updated, as the other devices already have.
- The readings that already existed keep their names and history, so nothing needs re-adding to dashboards or automations.

**The leftover entities card now stays until you answer it**

- The **Settings → Repairs** card that offers to remove a device's leftover entities used to disappear whenever the integration reloaded or Home Assistant restarted, and it never came back. It now stays until you answer it, still scoped to exactly the entities it was raised for.
- Pressing **Submit** while the integration is not running leaves the card in place and tells you to reload first, instead of making it vanish without removing anything.
- Nothing is removed if RainPoint has started listing the device again, including in the first few minutes before it sends a reading.

**A hub that goes offline is reported sooner, and the notice says for how long**

- The notice used to wait for three checks in a row, so an outage shorter than about six minutes was over before it could appear. It now appears once RainPoint has reported the hub offline for three minutes.
- The notice says how long the hub has been offline instead of how many times the integration checked.
- If Home Assistant restarts while a hub is already offline, the notice comes back on the first update rather than starting its wait over.
- The wait is measured against the time RainPoint reports for the outage, so changing the polling interval no longer changes how long the notice takes.

**Debug logs no longer carry identifiers or your email address**

- With debug logging turned on, the log used to contain your account email address, hardware addresses, cloud device identifiers and the names you gave your devices. None of that is written now. Debug logging is not on by default.
- Complete cloud records are replaced by the field names they contained, with no values.
- The device model is still shown, so reporting an unsupported device works exactly as before.

**Also in this release**

- Hubs that fail to answer a poll no longer share one internal marker between them, so a later change cannot make them appear to hold each other's sensors. Nothing about how the integration behaves changes.


### Thanks

Thanks to **@nderooij** for the flow meter payloads, the app screenshots that pinned down the units, and for checking the beta build reading by reading against the app, which is what made this release's flow meter support possible.


### Added

* **repairs:** keep the leftover entities card until you answer it ([#180](https://github.com/funkadelic/ha-rainpoint/issues/180)) ([82c3838](https://github.com/funkadelic/ha-rainpoint/commit/82c3838403d24eeee32c2d2db959f17acd3c4909))
* show real readings for the HCS008FRF flow meter ([#175](https://github.com/funkadelic/ha-rainpoint/issues/175)) ([1d1c377](https://github.com/funkadelic/ha-rainpoint/commit/1d1c377217a4b61c424420dd1f8fba1475779cda))
* show the hub offline notice sooner, and say how long it has been offline ([#178](https://github.com/funkadelic/ha-rainpoint/issues/178)) ([b179c71](https://github.com/funkadelic/ha-rainpoint/commit/b179c71918cc9348bb8d1282db05682c9825324d))


### Fixed

* **logging:** keep device identifiers and email out of debug logs ([#176](https://github.com/funkadelic/ha-rainpoint/issues/176)) ([94cef93](https://github.com/funkadelic/ha-rainpoint/commit/94cef9324fc33bcd52d52bc448ab7dbe6ea92b1a))


### Changed

* guard the absent-hub marker and the generic control card copy ([#177](https://github.com/funkadelic/ha-rainpoint/issues/177)) ([852e56c](https://github.com/funkadelic/ha-rainpoint/commit/852e56ca4a25af54c6737a436cd11404a6523af2))

## [1.17.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.16.0...v1.17.0) (2026-08-14)


### What's new

**Unused entity rows can now be cleaned up**

- When a device stays on your account and reports normally but some of its entity rows sit permanently unavailable, Home Assistant now raises a **Settings → Repairs** card offering to remove them.
- The card lists what it would remove, up to ten entities plus a count of any beyond that, so you can check the list against the device page first. **Cancel** leaves everything alone.
- Watering zones are never offered, so a zone you have not run yet is safe either way. Removing entities also removes the history recorded against them, which cannot be undone.
- Both this card and the existing left-over-device card now name the device and its hub by the names you gave them in Home Assistant, so two cards at once can be told apart without matching an address against a device page.

**Changing a zone's run duration while it is already running now shows an error message**

- Setting a new run duration on a zone that is currently watering is refused with an explanation, instead of appearing to work while the hardware runs to the old value.
- The change is not saved, so set it again once the run ends.
- One quirk worth knowing: the number box may keep showing what you typed until you reload the page. The saved duration and the run in progress are both unaffected.

**Downloaded diagnostics now include your device names**

- A diagnostics file downloaded from the RainPoint entry now opens with a list of your devices, each carrying the name you gave it in Home Assistant.
- Previously the readings in that file were labeled only by the account's internal numbers, so working out which section described which device meant matching those numbers against your device pages by hand.
- Nothing extra is exposed. Your password, tokens, email address and hardware addresses are removed exactly as before.

**Also in this release**

- **Integrations page:** RainPoint now appears under "Services" instead of "Hubs", and the button that adds another account reads "Add service". This is a wording change only, and nothing about your devices or automations changes.
- **README:** the valve hub row now names the per-zone run duration and water used sensors it was missing.


### Added

* include your device names in downloaded diagnostics ([#174](https://github.com/funkadelic/ha-rainpoint/issues/174)) ([ab01a62](https://github.com/funkadelic/ha-rainpoint/commit/ab01a6284264536916324ec7df7da576fb664402))
* **number:** refuse a zone duration change while that zone is watering ([#173](https://github.com/funkadelic/ha-rainpoint/issues/173)) ([1716f1a](https://github.com/funkadelic/ha-rainpoint/commit/1716f1a360116db1decdaccc8c722ee1697a9444))
* **repairs:** prompt to remove unused entities on a working device ([#170](https://github.com/funkadelic/ha-rainpoint/issues/170)) ([6d1930e](https://github.com/funkadelic/ha-rainpoint/commit/6d1930e4b8d32469521252fec2b24d0ac83256f5))

## [1.16.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.15.0...v1.16.0) (2026-08-12)


### What's new

**Every zone now tells you how long it is set to run**

- Each zone on a RainPoint valve hub has a new **Run Duration** reading. While the zone is watering it shows the length of the run, and it drops to zero once the zone closes.
- It is recorded in history like any other sensor, so you can chart how long each zone ran, or use the value in an automation.
- Works on the HTV213, HTV245, HTV345 and HTV405 valve hubs. Nothing about your existing zone entities changes, so no history is lost.

**Support for the HIC801W irrigation controller**

- An HIC801W on your account now appears in Home Assistant and reports what it is doing: which station is watering, how long the run is set for, when it ends, and how many stations the program has finished out of the total.
- Each station also gets its own watering indicator, so you can see at a glance which one is on.
- This release reads the controller only. Starting and stopping it from Home Assistant is not supported yet.

**Also in this release**

- **Sharing one login with the RainPoint app no longer leaves the integration signed out.** RainPoint allows only one active session per account, so if Home Assistant and your phone are using the same credentials, opening the app signs the integration out. Previously it stayed signed out until you stepped in. It now notices and signs itself back in within a few minutes. Setting up a dedicated Home Assistant account, as the README recommends, avoids the situation in the first place and is still the better arrangement.
- **Hub details are filed correctly.** A hub's MAC address now appears as its network connection rather than as a serial number, which is where Home Assistant expects to find it.

### Thanks

Thanks to **@fredclappen** for the HIC801W payload captures and for confirming how the controller behaved during each run, which made this release's support for it possible.



### Added

* add read-only support for the HIC801W irrigation controller ([#163](https://github.com/funkadelic/ha-rainpoint/issues/163)) ([4cd6d68](https://github.com/funkadelic/ha-rainpoint/commit/4cd6d68386dc4c32d0db8e735e7fe13462559cd8))
* **sensor:** surface per-zone run duration on the valve family ([#169](https://github.com/funkadelic/ha-rainpoint/issues/169)) ([c470b3d](https://github.com/funkadelic/ha-rainpoint/commit/c470b3da6478c2534fc2d531c6d568631baac4f5))


### Fixed

* **device:** report the hub MAC as a connection, not a serial number ([#165](https://github.com/funkadelic/ha-rainpoint/issues/165)) ([80e0bd0](https://github.com/funkadelic/ha-rainpoint/commit/80e0bd0ff792773ca1e58e850d557b79331cc2bd))
* recover automatically when another login displaces the session ([b28f4b9](https://github.com/funkadelic/ha-rainpoint/commit/b28f4b991389b784846d9a1c27b5543a92ce2c3c))


### Other Changes

* **catalog:** refresh the product catalog snapshot ([#168](https://github.com/funkadelic/ha-rainpoint/issues/168)) ([6c94dd0](https://github.com/funkadelic/ha-rainpoint/commit/6c94dd07a4a50931d0cd9e794802bc7b640b671d))
* record what the run-state reading is evidenced against ([#167](https://github.com/funkadelic/ha-rainpoint/issues/167)) ([2aae0ba](https://github.com/funkadelic/ha-rainpoint/commit/2aae0ba5d0bc02c53ebbc6a1a1aa7701dd325daa))

## [1.15.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.14.0...v1.15.0) (2026-08-10)


### What's new

**Entity names no longer repeat the device name**

- On a device page, entities now read **Zone 1**, **Battery** and **Moisture Percent** rather than **HTV245FRF Valve Zone 1**, **HTV245FRF Valve Battery** and **HCS026FRF Moisture Percent**. The device name was already at the top of the page, so it was being shown twice and the longer names were getting cut off. Home Assistant still puts the device name in front wherever the device is not obvious, such as the entity list, automations and voice assistants, so nothing is lost anywhere else.
- This is a display change only. No entity ID changes, so automations, scripts and dashboards that refer to an entity by its ID keep working. If you renamed an entity yourself, your name is kept.
- Two smaller effects worth knowing about on upgrade. A device the RainPoint cloud never gave a name to is now shown as `{model} {address}` on its device page, replacing whichever older spelling it happened to register under; if you renamed it yourself, your name is kept. And the **Transmission Power** entity now shows with its device in front of it in the entity list, so two of the same model are no longer both called just "Transmission Power".

**A diagnostics file you can attach to a bug report**

- **Settings → Devices & Services → RainPoint** has a new **Download diagnostics** option in its three-dot menu, and so does every device page. The file describes what the integration last received from RainPoint and what it made of it, including the raw readings and how they were decoded.
- Removed before the file is written: your password, your login tokens, your email address, your hardware's MAC addresses, and the cloud's own device credentials and product keys.
- Kept on purpose: the names of your devices, your hub and your home, the name you gave a device in Home Assistant, and the account-internal numbers that say which device is which. Without those the file cannot tell you which device a section describes. Read it before attaching it to a public issue if any of that is something you would rather not post.
- Only Home Assistant administrators can download it.

**Also in this release**

- **Reporting a problem takes less setup.** There is now a bug report form alongside the existing new-device request, and both lead with the diagnostics file. Filing a useful report no longer means enabling a hidden sensor or turning on debug logging first, and the new-device form no longer insists on a hand-copied payload when you attach a file instead.


### Added

* add a diagnostics download for the config entry and each device ([#158](https://github.com/funkadelic/ha-rainpoint/issues/158)) ([618cf5f](https://github.com/funkadelic/ha-rainpoint/commit/618cf5f8ed1214c3d207e82995af0d1ca929c2e9))
* **diagnostics:** name each device in the diagnostics download ([#162](https://github.com/funkadelic/ha-rainpoint/issues/162)) ([72a63f1](https://github.com/funkadelic/ha-rainpoint/commit/72a63f159a478e1f81951b18eefcd3fcfe5a3945))
* name entities without repeating their device name ([#160](https://github.com/funkadelic/ha-rainpoint/issues/160)) ([a78570c](https://github.com/funkadelic/ha-rainpoint/commit/a78570c38b51801d6be727ce99cd55fa43fb4321))

## [1.14.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.13.1...v1.14.0) (2026-08-07)


### What's new

**Expanded HTV210B support**

- The HTV210B can now be opened and closed from Home Assistant when it is paired through a RainPoint hub. A HTV210B paired over Bluetooth alone cannot be controlled.
- Your existing zone sensors for that valve stay exactly where they are, and you gain per-zone on/off and run duration control. You can now set the transmission power as well: Power Saving, Standard, or Enhance.

**Also in this release**

- **The hub's Automatic Broadcast Time switch actually works now.** It has been on the hub's device page for a while, but it showed a fixed state and flipping it did nothing. It now reads the real setting from RainPoint and changes it there, matching the switch in the app. Next to it is a new **Broadcast Time Now** button that sends the same one-off time broadcast the app's button sends.
- **Push updates are now on for everyone.** Readings arrive as RainPoint sends them rather than waiting for the next scheduled check, which could be a couple of minutes away. Regular checking carries on underneath as a fallback, so nothing breaks if push drops. If you had already turned it on, nothing changes. If you deliberately turned it off, that choice is kept. And if push cannot start, a notice now appears under **Settings → Repairs** instead of the failure only going to the log, so an install can no longer sit quietly without it.
- **A few devices should stop looking wired up but blank.** Some models describe their readings in a format the general-purpose reader did not recognise, and rather than saying so it simply returned nothing, which looked identical to a device with nothing to report. It now reads that format. This only affects the opt-in unverified entities, so it changes nothing unless you have turned those on.


### Added

* add hub broadcast toggle and one-shot button entities ([#156](https://github.com/funkadelic/ha-rainpoint/issues/156)) ([8bd67ec](https://github.com/funkadelic/ha-rainpoint/commit/8bd67ec4aab435f2827d32f1e83d1bc54e3fd13c))
* add transmission power control for sub-device settings ([#157](https://github.com/funkadelic/ha-rainpoint/issues/157)) ([feaf61b](https://github.com/funkadelic/ha-rainpoint/commit/feaf61b09a47cf5f6e8d8ad7b9e6aec7425bb75c))
* add zone valve control for the hub-paired HTV210B ([#150](https://github.com/funkadelic/ha-rainpoint/issues/150)) ([6819474](https://github.com/funkadelic/ha-rainpoint/commit/68194743d0c60f4ad528b48f4f0817c08aae8be2))
* default the push channel on for all installs ([#154](https://github.com/funkadelic/ha-rainpoint/issues/154)) ([a38e938](https://github.com/funkadelic/ha-rainpoint/commit/a38e9381f35746524d10b69257cce7a47c1e3cc0))
* read ASCII-framed headers in the generic decoder ([#155](https://github.com/funkadelic/ha-rainpoint/issues/155)) ([70df62b](https://github.com/funkadelic/ha-rainpoint/commit/70df62b3f1e11e9579c867ff210536ab03d1be78))
* surface push-enable failure as a Repairs card ([#153](https://github.com/funkadelic/ha-rainpoint/issues/153)) ([7d8837a](https://github.com/funkadelic/ha-rainpoint/commit/7d8837a950a7ea680ac0335867810b4af19ce371))


### Fixed

* force both jitter signs in renewal delay test ([#152](https://github.com/funkadelic/ha-rainpoint/issues/152)) ([c022f5b](https://github.com/funkadelic/ha-rainpoint/commit/c022f5b62a9731692deb6e9d9689249c2d2efcd7))

## [1.13.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.13.0...v1.13.1) (2026-08-05)


### What's new

- **A bad reading from RainPoint no longer holds up everything else.** Every couple of minutes the integration asks RainPoint for the latest from your devices. If anything in that answer came back garbled, it used to throw the whole answer away, so every device sat on its old reading until the next check. Now only the garbled part is skipped and the rest arrives as normal. This has not been seen happening to anyone, so treat it as insurance rather than a fix for something you have run into. If it ever does happen, it is noted in the log.


### Fixed

* skip malformed cloud records instead of failing the whole poll ([#147](https://github.com/funkadelic/ha-rainpoint/issues/147)) ([d828093](https://github.com/funkadelic/ha-rainpoint/commit/d8280933e7eed29c0e80d285c2970d21de2b198e))


### Other Changes

* publish the changelog's own section as the release body ([#149](https://github.com/funkadelic/ha-rainpoint/issues/149)) ([4566b68](https://github.com/funkadelic/ha-rainpoint/commit/4566b68a218e5f77e606936f8f508cee0f64a083))

## [1.13.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.12.1...v1.13.0) (2026-08-05)


### What's new

- **Two hubs in one home no longer collide.** Each hub is now identified by your home together with the hub itself, rather than by the home alone. If you have more than one hub, the second hub's sensors, controls and device page now appear properly instead of being dropped. Existing installations are updated automatically the first time this version starts, and each hub keeps its name, its area and its recorded history.
- **Heads up if you ever roll back.** That update to how hubs are stored happens once, on first start, and it is one way. If you later go back to 1.12.x or earlier, the integration will not load at all: Home Assistant reports a migration error and the RainPoint entry stays unavailable until you return to this version or later. Nothing is lost by coming back, but it is worth knowing before you downgrade to chase an unrelated problem.
- **Entities left behind after RainPoint re-lists a device can now be removed.** RainPoint occasionally moves a device to a different parent record on its side, which changes the identity this integration builds its entity IDs from. A fresh set of entities then appears for the same physical device while the old set stays behind, permanently unavailable, so every reading looks like it exists twice. Once a device has been missing from about an hour of checks, a notice appears under **Settings → Repairs** offering to remove the leftover entities. Nothing is removed unless you confirm it, and confirming also deletes the history recorded against those entities, which cannot be undone. If you would rather keep the history, leave the notice alone and the entities stay where they are.


### Added

* key hub identity on the home id and the hub mid ([#143](https://github.com/funkadelic/ha-rainpoint/issues/143)) ([2072505](https://github.com/funkadelic/ha-rainpoint/commit/20725052fc542287a65fcc93114b9e27599ef78a))
* offer leftover entities for removal when a device leaves its hub ([#146](https://github.com/funkadelic/ha-rainpoint/issues/146)) ([5ee1ef9](https://github.com/funkadelic/ha-rainpoint/commit/5ee1ef99b34af11bbfc0ed232cb55b4adfb4d137))


### Other Changes

* bump home-assistant/actions/hassfest ([#145](https://github.com/funkadelic/ha-rainpoint/issues/145)) ([b690a56](https://github.com/funkadelic/ha-rainpoint/commit/b690a563a4d2aaf8c9d0c07f52738980e992489d))
* characterize registry behaviour behind the hub identity re-key ([#141](https://github.com/funkadelic/ha-rainpoint/issues/141)) ([3b87b6f](https://github.com/funkadelic/ha-rainpoint/commit/3b87b6fccdf7b88a87dba65c6c9f6cabe8b48532))
* pre-commit autoupdate ([#144](https://github.com/funkadelic/ha-rainpoint/issues/144)) ([e27d7d0](https://github.com/funkadelic/ha-rainpoint/commit/e27d7d02b0903e6cb8cda9711076983612b6b99c))

## [1.12.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.12.0...v1.12.1) (2026-08-02)


### What's new

- **A "Not Reporting" notice no longer vanishes and comes back for no reason.** When RainPoint returned a device list that was missing a hub it had listed moments earlier, the integration took that at face value: the notices under **Settings → Repairs** for that hub's quiet devices were cleared, then raised again a few minutes later, on a poll where nothing had actually changed. A hub briefly missing from the list is now read as a gap in RainPoint's reporting rather than as news about your devices, so those notices stay put and the hub holds its last known **Cloud Connection** state until the list recovers. A hub that genuinely has been removed still clears its notices as before.


### Fixed

* keep a not-reporting card through a partial device-list outage ([#139](https://github.com/funkadelic/ha-rainpoint/issues/139)) ([163c525](https://github.com/funkadelic/ha-rainpoint/commit/163c525e42ae4ce55f72e7b54a76b8cdabab9d92))

## [1.12.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.11.0...v1.12.0) (2026-08-02)


### What's new

- **You can now see whether your hub is actually reachable.** Each hub gains a **Cloud Connection** entity showing whether RainPoint can currently reach it. When a hub goes offline, its valve controls become unavailable instead of accepting commands that quietly go nowhere, and a notice appears under **Settings → Repairs** naming the hub. This matters because RainPoint keeps serving the last reading it received from an offline hub, so device readings can look current when they are not. The notice and the controls recover on their own once the hub reconnects.
- **Hub connection changes now show up as soon as RainPoint reports them.** Previously the integration only noticed on its next scheduled check, up to a couple of minutes later, in both directions. On installs with push updates enabled, a hub going offline or coming back is reflected immediately. The delay before that point is not something this integration controls: RainPoint itself can take several minutes to notice a hub has gone offline, though it spots a reconnection almost at once.
- **A Bluetooth-only valve is no longer filed under the wrong hub.** If you have a valve paired over Bluetooth rather than to a hub, it was being listed under that hub's **Connected Devices** as though the hub owned it. It now appears as its own device. Existing installs are corrected automatically, though for a device that reports no readings the correction lands a few minutes after the restart rather than immediately.


### Added

* parent a sub-device to the record that carries it ([#138](https://github.com/funkadelic/ha-rainpoint/issues/138)) ([d3d7a93](https://github.com/funkadelic/ha-rainpoint/commit/d3d7a936fe76db8db77dc58d881affa6bf132048))
* surface hub cloud connectivity and gate valve availability on it ([3b50777](https://github.com/funkadelic/ha-rainpoint/commit/3b5077745206453bff08c1d9a29c59ee22d8f497))
* surface hub connectivity at push latency instead of poll latency ([af54c9c](https://github.com/funkadelic/ha-rainpoint/commit/af54c9cc4c1ea8c8014938c3a19dfae16b50877d))


### Other Changes

* retire internal tracker ids, em-dashes, and vendor wording ([#137](https://github.com/funkadelic/ha-rainpoint/issues/137)) ([e87a43a](https://github.com/funkadelic/ha-rainpoint/commit/e87a43a81f389559f1f3dbc32aa1b696f29918bf))

## [1.11.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.10.1...v1.11.0) (2026-07-31)


### What's new

- **A device that reports nothing no longer disappears.** If RainPoint lists a device on your account but never sends readings for it, the integration now says so instead of quietly skipping it. You get a notice under **Settings → Repairs** naming the device, plus a **Not Reporting** entity on the device's own page whose attributes carry a pre-filled report link. Both appear together, about four to six minutes after the device goes quiet, without restarting Home Assistant. This most often means the device is paired over Bluetooth only, is out of range, or is switched off. The notice clears on its own once readings resume, and a hub going offline will not make its healthy devices look silent.
- **More from your valves.** **HTV210B** valves paired to a hub now report battery, signal strength and per-zone state. Valves in the HTV family gained a per-zone water usage reading, and sub-device pages now show firmware version and device ID.
- **Better readings on existing hardware.** Battery levels are now read from the device's own battery datapoint, report times reflect when the device actually measured rather than when it was polled, and signal strength has been restored on valves that had stopped showing it.
- **Unverified generic sensors now cover five curated readings** for devices without tested support here. This is off by default and stays opt-in: turn it on under **Settings → Devices & Services → RainPoint Cloud → Configure**, then **Enable unverified generic sensors**. These readings come from RainPoint's product catalog rather than a tested per-model decoder, so they are labeled unverified and are deliberately kept out of long-term statistics.


### Added

* add HTV210B valve support with per-zone state sensors ([#130](https://github.com/funkadelic/ha-rainpoint/issues/130)) ([161af01](https://github.com/funkadelic/ha-rainpoint/commit/161af01601d342dd1053488c1767f1f1f17790a8))
* add per-zone water usage sensors for the HTV valve family ([#119](https://github.com/funkadelic/ha-rainpoint/issues/119)) ([0128c8d](https://github.com/funkadelic/ha-rainpoint/commit/0128c8da552df54844c95e8e824436bd2bce7099))
* curate five readings for generic sensors, with a record width gate ([#132](https://github.com/funkadelic/ha-rainpoint/issues/132)) ([c014d97](https://github.com/funkadelic/ha-rainpoint/commit/c014d9780308bb07c97e845734f426cb08a4d7b0))
* show firmware version and device id on sub-device pages ([#124](https://github.com/funkadelic/ha-rainpoint/issues/124)) ([e7fe968](https://github.com/funkadelic/ha-rainpoint/commit/e7fe968c067ec5eb8f28ebaedda03cab4f8c28c1))
* surface sub-devices the cloud reports no status for ([#133](https://github.com/funkadelic/ha-rainpoint/issues/133)) ([6e4c522](https://github.com/funkadelic/ha-rainpoint/commit/6e4c522e7ad41519b777b00d920a2cf8471c53c2))


### Fixed

* log the raw value when a push is dropped ([#127](https://github.com/funkadelic/ha-rainpoint/issues/127)) ([8692a80](https://github.com/funkadelic/ha-rainpoint/commit/8692a803163591a3cd8480e47cc6fa7341547c9d))
* narrow the trusted model set to decoders backed by real payloads ([#118](https://github.com/funkadelic/ha-rainpoint/issues/118)) ([515b14a](https://github.com/funkadelic/ha-rainpoint/commit/515b14ab29f41611168b742079d76b3aa235f00b))
* read battery from the STA_BAT datapoint and decode device report time ([#123](https://github.com/funkadelic/ha-rainpoint/issues/123)) ([59be0a2](https://github.com/funkadelic/ha-rainpoint/commit/59be0a23337f5fbfff3ffcf8703b8fe5a3e8ab7e))
* restore missing signal strength readings on some valves ([#129](https://github.com/funkadelic/ha-rainpoint/issues/129)) ([6ead038](https://github.com/funkadelic/ha-rainpoint/commit/6ead0387018e4665a8a51c368af7743f0cf9dc3a))
* stop a Bluetooth parent record from displacing the real hub ([#125](https://github.com/funkadelic/ha-rainpoint/issues/125)) ([9d8dae4](https://github.com/funkadelic/ha-rainpoint/commit/9d8dae4c8e276ad32f93360883e516849f61b1e9))


### Other Changes

* add a hardware trial tool for cloud valve commands and record the Bluetooth valve result ([#131](https://github.com/funkadelic/ha-rainpoint/issues/131)) ([b840654](https://github.com/funkadelic/ha-rainpoint/commit/b8406549aed01fef0d27cce2e1556b8b065a74d1))
* bump actions/labeler from 6.2.0 to 7.0.0 ([#121](https://github.com/funkadelic/ha-rainpoint/issues/121)) ([9e18eb2](https://github.com/funkadelic/ha-rainpoint/commit/9e18eb2705d461580c491e023da291456089909a))
* bump astral-sh/setup-uv from 8.3.2 to 9.0.0 ([#122](https://github.com/funkadelic/ha-rainpoint/issues/122)) ([d8fa7a8](https://github.com/funkadelic/ha-rainpoint/commit/d8fa7a8c028018bedc8cdd4c53cc5b50e27cc8fb))
* record tested device coverage including the HTV210B ([#126](https://github.com/funkadelic/ha-rainpoint/issues/126)) ([791266d](https://github.com/funkadelic/ha-rainpoint/commit/791266dc84216916f55258b9ef6f59603ed3d19a))

## [1.10.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.10.0...v1.10.1) (2026-07-26)


### What's new

- **Changing an option no longer fills the log with errors.** Saving a change under **Settings → Devices & Services → RainPoint Cloud → Configure** reloaded the integration in a way Home Assistant did not recognize, which logged a batch of errors and, in some cases, left the integration failing to come back up until Home Assistant was restarted. Reloading now goes through Home Assistant properly. If you have been seeing "Config entry was never loaded!" in your log, this is the fix.


### Fixed

* reload the entry through Home Assistant instead of unload plus setup ([#116](https://github.com/funkadelic/ha-rainpoint/issues/116)) ([5ca8cb1](https://github.com/funkadelic/ha-rainpoint/commit/5ca8cb1a673b7e3220070aee50d3ffbead41d6a1))

## [1.10.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.9.0...v1.10.0) (2026-07-26)


### What's new

- **Devices this integration doesn't support yet can now show up anyway.** Two new opt-in switches use RainPoint's own product catalog to create provisional sensors, and provisional open/close controls, for hardware that has no tested support here. Both are off by default and everything they create is labeled unverified: readings can be wrong, and a control moves real hardware including water valves, so treat them as a preview rather than something to build automations on. Turn either one on under **Settings → Devices & Services → RainPoint Cloud → Configure**, where the screen also tells you how many of your own devices each switch would actually affect (often zero, which is the honest answer).
- **Battery and signal strength for HTV213 and HTV245 valves.** Each valve now reports its battery level and radio signal, so you can spot one going flat or dropping out of range before it misses a watering.
- **More useful hub information.** The hub now shows its RF channel along with the correct list of channels it actually supports, its WiFi signal strength, and the same Device ID the RainPoint app displays, which makes it far easier to identify the right device when something goes wrong.
- **Own a device this integration doesn't recognize? Two clicks gets it onboarded.** Home Assistant raises a notification naming the unsupported model, with a link that opens a pre-filled GitHub report: the model and its data are already in the form, so you only add what the RainPoint app shows and submit. This release makes that data far more useful, sending named, decoded fields and the product name from RainPoint's catalog instead of a raw hex string. Reports like these are how new hardware gets supported, so please send one if you see the notification.
- **Reminder: real-time updates are available.** Since [1.8.0](https://github.com/funkadelic/ha-rainpoint/releases/tag/v1.8.0) you can optionally get near-instant device updates instead of waiting for the usual two-minute refresh. It's off by default; turn it on under **Settings → Devices & Services → RainPoint Cloud → Configure**. Worth a try if you haven't already.


### Added

* add battery and signal-strength sensors for HTV213/245 valves ([#110](https://github.com/funkadelic/ha-rainpoint/issues/110)) ([d306e6b](https://github.com/funkadelic/ha-rainpoint/commit/d306e6b9d73a22b16ab884b3d1cf38f8b379430c))
* decode unsupported-device payloads for diagnostics ([#102](https://github.com/funkadelic/ha-rainpoint/issues/102)) ([ccea0e1](https://github.com/funkadelic/ha-rainpoint/commit/ccea0e110b726209455d0ffa6866f11e21348cf7))
* enrich unsupported-device diagnostics with a bundled product catalog ([#105](https://github.com/funkadelic/ha-rainpoint/issues/105)) ([4b25518](https://github.com/funkadelic/ha-rainpoint/commit/4b255183a17c812adfa44a87f774888ad64f436c))
* hub diagnostics for RF channel, WiFi RSSI, and device ID ([#111](https://github.com/funkadelic/ha-rainpoint/issues/111)) ([18eb221](https://github.com/funkadelic/ha-rainpoint/commit/18eb221c83c82090754cb4fcfda08ddafcecc99f))
* opt-in generic control entities for catalog-recognized devices ([#109](https://github.com/funkadelic/ha-rainpoint/issues/109)) ([514fa30](https://github.com/funkadelic/ha-rainpoint/commit/514fa30262dbc3839a7b45a908f86ea4d2224001))
* opt-in generic sensor entities for catalog-recognized devices ([#107](https://github.com/funkadelic/ha-rainpoint/issues/107)) ([b25cab3](https://github.com/funkadelic/ha-rainpoint/commit/b25cab3ae5ca171f8f772d960cac872c32982b41))


### Fixed

* name RainPoint instead of "the vendor" in user-facing copy ([#115](https://github.com/funkadelic/ha-rainpoint/issues/115)) ([ad028a4](https://github.com/funkadelic/ha-rainpoint/commit/ad028a4a7632b42ea76195279295e9bc5ef324a6))
* parse the real vendor product-catalog response shape ([#106](https://github.com/funkadelic/ha-rainpoint/issues/106)) ([59b4d53](https://github.com/funkadelic/ha-rainpoint/commit/59b4d53c543f759f111ac495b071aea1ee3d3ccc))
* simplify push toggle description text ([#101](https://github.com/funkadelic/ha-rainpoint/issues/101)) ([5dc64a2](https://github.com/funkadelic/ha-rainpoint/commit/5dc64a2d195be7d31eb8bfeda494a0db8ab848f3))
* split options-flow copy into per-field helper text ([#114](https://github.com/funkadelic/ha-rainpoint/issues/114)) ([ae6c774](https://github.com/funkadelic/ha-rainpoint/commit/ae6c774fabfd0f8a670f1a435ff1358159046e04))


### Performance

* speed up the CI test job ([#112](https://github.com/funkadelic/ha-rainpoint/issues/112)) ([33a51da](https://github.com/funkadelic/ha-rainpoint/commit/33a51dacd530daa2a7ca210c9e8625d0d0c2988d))


### Other Changes

* pin third-party actions to commit SHAs and use uv for local setup ([#113](https://github.com/funkadelic/ha-rainpoint/issues/113)) ([fd59393](https://github.com/funkadelic/ha-rainpoint/commit/fd5939362c594a93a94994cb4ed81c8b92431143))
* repo maintenance ([#108](https://github.com/funkadelic/ha-rainpoint/issues/108)) ([c23f78b](https://github.com/funkadelic/ha-rainpoint/commit/c23f78bc4b95754c9e0b068687002f25bce6ed0a))

## [1.9.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.8.0...v1.9.0) (2026-07-24)


### What's new

- **Two more water timers supported.** The **HTV113FRF** and **HTV145FRF** single-outlet water timers now work in Home Assistant, with open/close control and per-zone run duration, the same as the other RainPoint valves. Both were added from payloads shared by owners of the hardware.
- **Every country in the setup dropdown.** The country picker during setup now lists every country instead of a subset, so more people can sign in without a workaround.
- **One-click reporting for unsupported devices.** When the integration sees a device it doesn't recognize yet, the notification now includes a link that opens a report with the model and raw data already filled in, so helping add support for new hardware takes far less effort.
- **Reminder: real-time updates are available.** Since [1.8.0](https://github.com/funkadelic/ha-rainpoint/releases/tag/v1.8.0) you can optionally get near-instant device updates instead of waiting for the usual two-minute refresh. It's off by default; turn it on under **Settings → Devices & Services → RainPoint Cloud → Configure**. Worth a try if you haven't already.


### Thanks

Thanks to **@blauwaerts** and **@torbertkf** for the HTV145FRF sample payloads, and **@vincentbellizzi-coder** for the HTV113FRF payload, which made this release's new device support possible.


### Added

* add a pre-filled report link to the unsupported-device notification ([#99](https://github.com/funkadelic/ha-rainpoint/issues/99)) ([bb9b8b8](https://github.com/funkadelic/ha-rainpoint/commit/bb9b8b885fa1edd7f153813ea1b82bdebf396522))
* add HTV113FRF single-outlet water timer support ([#98](https://github.com/funkadelic/ha-rainpoint/issues/98)) ([9a724c9](https://github.com/funkadelic/ha-rainpoint/commit/9a724c944beca58d91f6efa54b56adddc8b92805))
* add HTV145FRF single-outlet water timer support ([#74](https://github.com/funkadelic/ha-rainpoint/issues/74)) ([567ee91](https://github.com/funkadelic/ha-rainpoint/commit/567ee91a20801081d4ea66f658c578947b45ab40))
* **config-flow:** cover all countries in the login country picker ([#94](https://github.com/funkadelic/ha-rainpoint/issues/94)) ([682e95c](https://github.com/funkadelic/ha-rainpoint/commit/682e95c3dfe028f3d2f15c7153da94fd8ddad29e))


### Fixed

* use logging.exception on decoder and debug error paths ([#96](https://github.com/funkadelic/ha-rainpoint/issues/96)) ([e2f1573](https://github.com/funkadelic/ha-rainpoint/commit/e2f1573c39a3207137de000fd182bfb0e1295f7c))


### Other Changes

* exclude binary brand assets from Sonar analysis ([#97](https://github.com/funkadelic/ha-rainpoint/issues/97)) ([34d2828](https://github.com/funkadelic/ha-rainpoint/commit/34d2828b5aba3fdafc5a5e16f557e11ba91946c8))
* update README setup steps and contributor guide ([#100](https://github.com/funkadelic/ha-rainpoint/issues/100)) ([121d4d9](https://github.com/funkadelic/ha-rainpoint/commit/121d4d94582e03d11a618bdb38d72c6847023494))

## [1.8.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.7.1...v1.8.0) (2026-07-23)


### What's new

- **Real-time updates (optional, off by default).** Your RainPoint valves, sensors, and other devices can now show changes in Home Assistant almost instantly, instead of waiting for the usual two-minute refresh. It stays optional and is turned off by default. To turn it on: open **Settings → Devices & Services → RainPoint Cloud → Configure**, tick **Enable push updates**, and save. The regular two-minute polling keeps running as a fallback, so nothing breaks if you leave it off or the connection briefly drops.
- **More reliable sign-in.** Resolved a run of recent login and connection failures that could leave the integration stuck as "not ready" or repeatedly retrying. Getting set up and staying connected is now much steadier.


### Added

* add Hungary (+36) to the country code list ([#87](https://github.com/funkadelic/ha-rainpoint/issues/87)) ([aa3a47d](https://github.com/funkadelic/ha-rainpoint/commit/aa3a47de1340cf314775b03419dcfd8ea27d5a85))
* add opt-in MQTT push channel to the RainPoint cloud broker ([#80](https://github.com/funkadelic/ha-rainpoint/issues/80)) ([fed0675](https://github.com/funkadelic/ha-rainpoint/commit/fed0675ee532d117f545ecd1cd5a3f242d59d382))
* deliver device state over the MQTT push channel in near real time ([#83](https://github.com/funkadelic/ha-rainpoint/issues/83)) ([92c3cdf](https://github.com/funkadelic/ha-rainpoint/commit/92c3cdf7e5f05a6367a7925dca82251021101690))
* encrypt the MQTT push channel with TLS ([#85](https://github.com/funkadelic/ha-rainpoint/issues/85)) ([e656068](https://github.com/funkadelic/ha-rainpoint/commit/e656068998b968922af36f3be43d532618bb498d))
* preserve HWS019 daily max/min readings from status payload ([#76](https://github.com/funkadelic/ha-rainpoint/issues/76)) ([736cfff](https://github.com/funkadelic/ha-rainpoint/commit/736cfff001a5a4e6b7e504139b2c2df7ea504f3b))
* report modelCode with unsupported device warnings ([#77](https://github.com/funkadelic/ha-rainpoint/issues/77)) ([f3087c4](https://github.com/funkadelic/ha-rainpoint/commit/f3087c44b0751736a2a37196dca43dfef2b09f00))


### Fixed

* cap login retries with a cooldown after server throttling ([#81](https://github.com/funkadelic/ha-rainpoint/issues/81)) ([31dca9b](https://github.com/funkadelic/ha-rainpoint/commit/31dca9be5db7bc1cbb3bd3dd6e61aa86fc563306))
* keep the MQTT push channel connected by not subscribing ([#92](https://github.com/funkadelic/ha-rainpoint/issues/92)) ([71e3d5c](https://github.com/funkadelic/ha-rainpoint/commit/71e3d5c09700435279a791f9e02de73fc8c50f80))
* re-authenticate when the cloud rejects a stored token as NOT_TOKEN ([#91](https://github.com/funkadelic/ha-rainpoint/issues/91)) ([3f6d635](https://github.com/funkadelic/ha-rainpoint/commit/3f6d6356cdacd720317968c57cc66067e821d22c))
* send an app-like User-Agent so the cloud edge stops returning 403 ([#89](https://github.com/funkadelic/ha-rainpoint/issues/89)) ([e7be9b2](https://github.com/funkadelic/ha-rainpoint/commit/e7be9b2518d9cdf26f5ff6a02a8c538a52247fd6))
* send the full subscribeStatus envelope so the push channel can connect ([#90](https://github.com/funkadelic/ha-rainpoint/issues/90)) ([df4208c](https://github.com/funkadelic/ha-rainpoint/commit/df4208c9c90afad82a913c10dc8be37de22dd821))
* stop hammering the rate-limited login endpoint on setup retries ([#88](https://github.com/funkadelic/ha-rainpoint/issues/88)) ([9e7fb9d](https://github.com/funkadelic/ha-rainpoint/commit/9e7fb9d4c71def98bb33c8934033a9a594cb4b30))


### Other Changes

* bump actions/setup-python from 6 to 7 ([#79](https://github.com/funkadelic/ha-rainpoint/issues/79)) ([2318f7b](https://github.com/funkadelic/ha-rainpoint/commit/2318f7bfe09506dd87c48eb5923bf908b71c863a))
* document the opt-in real-time push channel ([#84](https://github.com/funkadelic/ha-rainpoint/issues/84)) ([cf4fb44](https://github.com/funkadelic/ha-rainpoint/commit/cf4fb44b5042a4794f1e0f81ebe8f92626f47a5e))

## [1.7.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.7.0...v1.7.1) (2026-07-18)


### Other Changes

* add manual pre-release (beta) workflow ([#72](https://github.com/funkadelic/ha-rainpoint/issues/72)) ([33eb9d0](https://github.com/funkadelic/ha-rainpoint/commit/33eb9d0cf3862f823cef5f8d145e2d164a66a633))
* fix homgar domain references and drop unused scripts dir ([#75](https://github.com/funkadelic/ha-rainpoint/issues/75)) ([9c30839](https://github.com/funkadelic/ha-rainpoint/commit/9c30839a66778cf0427199c0419f69f54c51432c))

## [1.7.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.6.0...v1.7.0) (2026-07-18)


### Added

* add HTV405FRF 4-zone valve support ([#70](https://github.com/funkadelic/ha-rainpoint/issues/70)) ([04dd701](https://github.com/funkadelic/ha-rainpoint/commit/04dd701ad877cb3351ed8580df36486c530c47e4))


### Other Changes

* add new device support issue form ([#68](https://github.com/funkadelic/ha-rainpoint/issues/68)) ([e3848a4](https://github.com/funkadelic/ha-rainpoint/commit/e3848a4c53cff556b0cb69c145a47e190a9aa42a))

## [1.6.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.5.3...v1.6.0) (2026-07-17)


### Added

* adding 3 valve HTV345FRF integration; polling fix ([#60](https://github.com/funkadelic/ha-rainpoint/issues/60)) ([3a90bcb](https://github.com/funkadelic/ha-rainpoint/commit/3a90bcb5f06c7f7a27abf3232d925d54e36241fa)) - thanks to first-time contributor @spenceh14 🎉


### Other Changes

* bump actions/checkout from 6 to 7 ([#56](https://github.com/funkadelic/ha-rainpoint/issues/56)) ([9114780](https://github.com/funkadelic/ha-rainpoint/commit/91147804d10eea6140dc196799e49b9c0b9b1592))
* enable pre-commit.ci for automated hook enforcement ([#66](https://github.com/funkadelic/ha-rainpoint/issues/66)) ([6f848e0](https://github.com/funkadelic/ha-rainpoint/commit/6f848e002a1024e777a3255c1d9ce1b971ab3b7e))
* enforce pyproject coverage gate in CI instead of hardcoded 90 ([#62](https://github.com/funkadelic/ha-rainpoint/issues/62)) ([b864c12](https://github.com/funkadelic/ha-rainpoint/commit/b864c12eb014c0a8057c42a927cf11c5f3db902a))
* list HTV345FRF as a supported valve and document VALVE_MODELS registration ([#67](https://github.com/funkadelic/ha-rainpoint/issues/67)) ([4825943](https://github.com/funkadelic/ha-rainpoint/commit/4825943b09c08dd29e9a757b5001b3df519ae596))
* skip SonarQube scan on fork pull requests ([#61](https://github.com/funkadelic/ha-rainpoint/issues/61)) ([9d3d872](https://github.com/funkadelic/ha-rainpoint/commit/9d3d8720c3155cd3756dd88acf07edf601cb1471))

## [1.5.3](https://github.com/funkadelic/ha-rainpoint/compare/v1.5.2...v1.5.3) (2026-06-23)


### Other Changes

* reflect HACS default repository inclusion ([#54](https://github.com/funkadelic/ha-rainpoint/issues/54)) ([22fa0bd](https://github.com/funkadelic/ha-rainpoint/commit/22fa0bdfe1284efb415aaa0518e05626ea4781d4))

## [1.5.2](https://github.com/funkadelic/ha-rainpoint/compare/v1.5.1...v1.5.2) (2026-06-09)


### Other Changes

* bump codecov/codecov-action from 6 to 7 ([#52](https://github.com/funkadelic/ha-rainpoint/issues/52)) ([ab378f4](https://github.com/funkadelic/ha-rainpoint/commit/ab378f4716748cca51e52305737a7a5c32f726de))

## [1.5.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.5.0...v1.5.1) (2026-05-08)


### Other Changes

* cover defensive handlers and raise coverage gate to 99 ([#49](https://github.com/funkadelic/ha-rainpoint/issues/49)) ([c037b96](https://github.com/funkadelic/ha-rainpoint/commit/c037b9660cc613242509dea33875f3af50d46a1f))

## [1.5.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.4.2...v1.5.0) (2026-05-08)


### Changed

* **coordinator:** drop _async_update_data cognitive complexity ([#45](https://github.com/funkadelic/ha-rainpoint/issues/45)) ([aaa984c](https://github.com/funkadelic/ha-rainpoint/commit/aaa984c5a760192564fa58c47f8c34112a9dff46))


### Other Changes

* bump SonarSource/sonarqube-scan-action from 6 to 8 ([#46](https://github.com/funkadelic/ha-rainpoint/issues/46)) ([b2de2a0](https://github.com/funkadelic/ha-rainpoint/commit/b2de2a0c2fa58d8603a084e4116b8e886900fe0e))
* document PR-title gate, Codecov, and SonarQube in CONTRIBUTING ([#43](https://github.com/funkadelic/ha-rainpoint/issues/43)) ([313f277](https://github.com/funkadelic/ha-rainpoint/commit/313f277548db96cd02560aceff963eb1fd66eb16))
* release 1.5.0 ([#48](https://github.com/funkadelic/ha-rainpoint/issues/48)) ([2aa04ab](https://github.com/funkadelic/ha-rainpoint/commit/2aa04abdd428474fbf98af6c74c62ef65d19d54d))

## [1.4.2](https://github.com/funkadelic/ha-rainpoint/compare/v1.4.1...v1.4.2) (2026-04-30)


### Fixed

* **decoders:** route HWS019 payloads missing ';' to error path ([#42](https://github.com/funkadelic/ha-rainpoint/issues/42)) ([5a25231](https://github.com/funkadelic/ha-rainpoint/commit/5a25231b655ab2eb6fd27022c3a912ca1a8f2893))


### Changed

* extract device-id lookup helpers from native_value ([#39](https://github.com/funkadelic/ha-rainpoint/issues/39)) ([426b713](https://github.com/funkadelic/ha-rainpoint/commit/426b7133d01ffa4b695ef0cbd693aa2ec59615b9))
* extract reload-service helpers and normalize response shape ([#34](https://github.com/funkadelic/ha-rainpoint/issues/34)) ([9dbdb49](https://github.com/funkadelic/ha-rainpoint/commit/9dbdb498f17a221e61373b599b84eb4976ef2a82))
* replace sensor setup elif chain with model factory map ([#36](https://github.com/funkadelic/ha-rainpoint/issues/36)) ([0b117fb](https://github.com/funkadelic/ha-rainpoint/commit/0b117fb3150bc2c39bf6a4cbc060f72ecb58d9ec))
* split decode_hws019wrf_v2 into flag/reading helpers ([#40](https://github.com/funkadelic/ha-rainpoint/issues/40)) ([8a15203](https://github.com/funkadelic/ha-rainpoint/commit/8a1520354b0858591920e474b5640f2b818ef0ab))
* split decode_valve_hub into helpers to drop CC under 15 ([#38](https://github.com/funkadelic/ha-rainpoint/issues/38)) ([e02d9db](https://github.com/funkadelic/ha-rainpoint/commit/e02d9db131281bf6fd7ff50f468b8c46b1de67d3))
* split HTV213FRF hex decoder into scan/hub/zone helpers ([#35](https://github.com/funkadelic/ha-rainpoint/issues/35)) ([9b753c5](https://github.com/funkadelic/ha-rainpoint/commit/9b753c5e09b728c40f555cad5a8acac810abb1d4))


### Other Changes

* surface docs, test, ci, build, and chore commits in changelog ([#41](https://github.com/funkadelic/ha-rainpoint/issues/41)) ([833bc11](https://github.com/funkadelic/ha-rainpoint/commit/833bc11fab7e3d944df72303cb047332e0ee1ed0))
* update pytest-cov requirement from &gt;=4.0.0 to &gt;=7.1.0 ([#22](https://github.com/funkadelic/ha-rainpoint/issues/22)) ([a163f01](https://github.com/funkadelic/ha-rainpoint/commit/a163f01e8cf3263fb70aa424064d6bedb43817e9))

## [1.4.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.4.0...v1.4.1) (2026-04-29)


### Fixed

* drop dead conditional in decode_moisture_full status code path ([#29](https://github.com/funkadelic/ha-rainpoint/issues/29)) ([8fb5f66](https://github.com/funkadelic/ha-rainpoint/commit/8fb5f662528118ad56efa89aafe5110abfc351f4))


### Changed

* align return-type hints with actual return values ([#32](https://github.com/funkadelic/ha-rainpoint/issues/32)) ([90d7da1](https://github.com/funkadelic/ha-rainpoint/commit/90d7da1a2bf61cd2c29521310409f9c7fed420e0))
* collapse duplicate HCS sensor-model dispatch branches ([#33](https://github.com/funkadelic/ha-rainpoint/issues/33)) ([b0ec247](https://github.com/funkadelic/ha-rainpoint/commit/b0ec24712c27382619125b242cf5c6d88d38f5c6))
* tighten exception classes and dedupe reload-failure literal ([#31](https://github.com/funkadelic/ha-rainpoint/issues/31)) ([2c1b0fb](https://github.com/funkadelic/ha-rainpoint/commit/2c1b0fbf9e83c4841bd025e7d26f3e1def88184d))

## [1.4.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.3.1...v1.4.0) (2026-04-18)


### Added

* replace country code text input with named dropdown ([#17](https://github.com/funkadelic/ha-rainpoint/issues/17)) ([c4f8dee](https://github.com/funkadelic/ha-rainpoint/commit/c4f8dee35284d1c2ead31d24bb19c47ddaee2b14))

## [1.3.1](https://github.com/funkadelic/ha-rainpoint/compare/v1.3.0...v1.3.1) (2026-04-16)


### Fixed

* package integration contents at zip root for HACS install ([#15](https://github.com/funkadelic/ha-rainpoint/issues/15)) ([f2d62ff](https://github.com/funkadelic/ha-rainpoint/commit/f2d62ff202f35937b4d32951458d3b3457c9ff43))

## [1.3.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.2.0...v1.3.0) (2026-04-16)


### Added

* refresh RainPoint brand assets ([#13](https://github.com/funkadelic/ha-rainpoint/issues/13)) ([47f7959](https://github.com/funkadelic/ha-rainpoint/commit/47f7959a20111e3e8ae1e05fec35c1c36c077131))

## [1.2.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.1.0...v1.2.0) (2026-04-16)


### Added

* publish test coverage improvements from [#7](https://github.com/funkadelic/ha-rainpoint/issues/7) and [#8](https://github.com/funkadelic/ha-rainpoint/issues/8) ([4025735](https://github.com/funkadelic/ha-rainpoint/commit/4025735425fd800c5a4d78df8208baf134cef791))

## [1.1.0](https://github.com/funkadelic/ha-rainpoint/compare/v1.0.0...v1.1.0) (2026-04-14)


### Added

* add test directory structure and seed decoder tests ([8c35ac8](https://github.com/funkadelic/ha-rainpoint/commit/8c35ac83b5a75c095d17326e01425aef53080178))
* bootstrap pytest harness with ruff baseline ([5005498](https://github.com/funkadelic/ha-rainpoint/commit/5005498e3d025cd0bf900c7f2316452ab5d07a66))


### Fixed

* address PR review findings across 5 files ([b6ab91d](https://github.com/funkadelic/ha-rainpoint/commit/b6ab91df855f002800718244c5555fe86c1b324b))
* fix CI failures and address code review finding [#2](https://github.com/funkadelic/ha-rainpoint/issues/2) ([8b317bd](https://github.com/funkadelic/ha-rainpoint/commit/8b317bd0f1bdaa5931d4e01ba60886307f889ed2))
* use %s format for rssi_dbm log statements that may be None ([503a95b](https://github.com/funkadelic/ha-rainpoint/commit/503a95b01571a7af957c91f70c939d73765a6208))
* add pytest-asyncio to requirements-test.txt ([6e82a67](https://github.com/funkadelic/ha-rainpoint/commit/6e82a676cd585000d585aa433a316da79181b6bc))
* add missing HA module stubs to conftest ([76714ee](https://github.com/funkadelic/ha-rainpoint/commit/76714ee7371cb09c1d78fc0551c1170a358551a8))
* warn and return None for non-negative ASCII RSSI values ([7366c33](https://github.com/funkadelic/ha-rainpoint/commit/7366c330207632dad705f56f845f246edbb430cf))
* read tlv directly in zone dict to eliminate stale variable references ([7d2ddac](https://github.com/funkadelic/ha-rainpoint/commit/7d2ddac380b9969f550eabcd20f75ffaac7d90b4))
* return structured dict instead of raising ValueError in reload_service error paths ([84eeaf1](https://github.com/funkadelic/ha-rainpoint/commit/84eeaf13369d91f0fb64ee4bdbfd2a57649a00f3))
* use RELEASE_PLEASE_TOKEN for release asset upload ([be725c0](https://github.com/funkadelic/ha-rainpoint/commit/be725c0b4e4cae2bd6b00a16397a0217b098e296))
* use RELEASE_PLEASE_TOKEN for release asset upload ([dbd6442](https://github.com/funkadelic/ha-rainpoint/commit/dbd6442bae5001919a6520d5a1b23b856d865cbe))

## [Unreleased]

## [1.0.1] - 2026-04-14

### Added

- add test directory structure and seed decoder tests

### Fixed

- fix CI failures and address code review finding #2
- address PR review findings across 5 files
- use %s format for rssi_dbm log statements that may be None
- return structured dict instead of raising ValueError in reload_service error paths
- read tlv directly in zone dict to eliminate stale variable references
- warn and return None for non-negative ASCII RSSI values
- add missing HA module stubs to conftest
- add pytest-asyncio to requirements-test.txt

### Changed

- Merge pull request #2 (test harness)
- clean up upstream leftovers and fix review findings
- add hassfest, HACS, tests, and release workflows from ha-acwd
- run ruff --fix and ruff format to establish clean baseline
- add pyproject.toml, requirements-test.txt, .python-version

## [1.0.0] - 2026-04-12

### Added
- Forked from [homeassistant-homgar](https://github.com/brettmeyerowitz/homeassistant-homgar)
- RainPoint-only integration under the `rainpoint` domain

### Changed
- Renamed integration domain from `homgar` to `rainpoint`
- Removed HomGar/RainPoint dual-brand app-type selection — RainPoint is now the only supported brand
- Hardcoded RainPoint appCode; no user-facing app-type configuration step
- All entity unique IDs use `rainpoint_` prefix
- All class names use `RainPoint` prefix
- Version reset to 1.0.0 for the fork

### Removed
- HomGar app support and dual-brand configuration
- `homgar_api.py` backward-compatibility shim (all imports use `.api` directly)
- `CONF_APP_TYPE`, `APP_CODE_MAPPING`, `BRAND_MAPPING` constants
- Debug worker URL (set to empty string to prevent upstream submission)

### Migration
- This is a fresh-install-only fork. Users migrating from upstream `homeassistant-homgar` must remove the old integration and re-add it as RainPoint Cloud.
