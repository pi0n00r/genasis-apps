# Nextcloud

[Nextcloud](https://nextcloud.com/) is a file sharing server that puts the control and security of your own data back into your hands.

This geNASis Nextcloud 34 train package pins Nextcloud 34.0.7 and uses immutable
container digests. Optional HaRP, notify-push, Talk, recording, Imaginary,
PostgreSQL, Valkey and Nginx services are managed as one application while
retaining separate persistent storage and secret inputs.

The `genasis-nextcloud34` train requires explicit selection. It must not
silently upgrade an installation to Nextcloud 35 or cross into another train.

<!-- x-readme:warnings:start -->

**!!! WARNING !!!**

This application can be granted additional elevated permissions beyond standard containerization protections, depending on the configuration. Use at your own risk.

The following additional privileges may be enabled from installing this application:

• Docker Socket Access

<!-- x-readme:warnings:end -->
