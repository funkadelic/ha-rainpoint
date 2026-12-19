# Security policy

## Supported versions

Only the latest release gets security fixes. To stay current, update RainPoint Cloud in the Marketplace, or in HACS before Home Assistant 2026.11.

## Reporting a vulnerability

Report it privately through GitHub: <https://github.com/funkadelic/ha-rainpoint/security/advisories/new>. Please don't open a public issue for a suspected vulnerability.

Include your RainPoint Cloud and Home Assistant versions, the device model if one is involved, the steps to reproduce it, and what happened. Remove your RainPoint login, tokens and hardware addresses from any logs or captures first.

One person maintains this integration in their spare time, so there is no guaranteed response or fix time.

## Known limits

These are already known, so they don't need a report:

- **Your RainPoint login is stored in Home Assistant.** The integration saves your email, password and login tokens in Home Assistant's own storage, which is not encrypted. Anyone who can read your Home Assistant configuration folder or an unencrypted backup can read them. Using a [dedicated account](README.md#use-a-dedicated-home-assistant-account-recommended) keeps your main login out of Home Assistant.
- **The RainPoint cloud and app are outside this project.** Report a problem with either one to RainPoint.
- **Diagnostics keep some names.** Device, hub and home names stay in the file on purpose. [Downloading diagnostics](README.md#downloading-diagnostics) lists what is removed and what is kept.

Do report a password, token, email address or MAC address that shows up in logs, error messages or a diagnostics download, or a way to open a valve or change a device without going through Home Assistant's own permissions.
