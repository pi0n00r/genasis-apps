# Nextcloud 34.0.7 — geNASis catalog chart 1.2.7

This package provides Nextcloud 34.0.7 in the opt-in `genasis-nextcloud34` train. It is a geNASis package, **not** the Nextcloud package in the official TrueNAS `stable` train. Selecting this train does not silently replace an installation with Nextcloud 35.

The chart pins its container images by digest and provides PostgreSQL, Valkey, Nginx and cron alongside optional HaRP/AppAPI, Client Push, Talk, recording and Imaginary services. HaRP requires access to the host Docker socket; enable it only when that access is appropriate for the host. Client Push requires the configured HTTPS/WebSocket route for remote clients.

**Changed in chart 1.2.7:** Nginx now opens its internal listener when either HaRP **or** Client Push is enabled. This corrects the Client Push-only configuration without publishing an additional external port. Chart 1.2.6 added render-time rejection of leading-hyphen database passwords, administrator passwords and administrator usernames, which can be misread as command options during initial setup.

The common image carries the pinned Nextcloud PHP-app packages. Site-specific configuration, enabling the required apps and registering external apps such as Context Agent are separate provisioning steps; merely installing this chart does not complete them. Before an in-place upgrade, retain a verified recovery point for Nextcloud data, database, configuration and app code. The separately managed Context Agent may require its reviewed HaRP-network repair after an app stop/start. Do not treat a catalog update alone as proof of a recoverable upgrade.

Source: https://github.com/pi0n00r/genasis-apps/tree/master/trains/genasis-nextcloud34/nextcloud/1.2.7
