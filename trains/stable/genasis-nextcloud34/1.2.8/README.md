# geNASis Nextcloud 34

[Nextcloud](https://nextcloud.com/) is a file sharing server that puts the control and security of your own data back into your hands.

This geNASis stable-train package pins Nextcloud 34.0.7 and uses immutable
container digests. Optional HaRP, notify-push, Talk, recording, Imaginary,
PostgreSQL, Valkey and Nginx services are managed as one application while
retaining separate persistent storage and secret inputs. Nextcloud core Task
Processing workers are optional, with explicit replica and per-replica limits.

Select the genasis-nextcloud34 package explicitly in the stable train. It is
a separate package from Nextcloud; no installation or upgrade may silently
switch to the Nextcloud 35 package or migrate an older custom-train installation.

This catalog install sets up the container stack. The six PHP apps and Context
Agent require separate qualified provisioning. Migrating an existing custom
Nextcloud app requires a reviewed backup and conversion procedure that
preserves its worker capacity, storage, database and running sidecars.
