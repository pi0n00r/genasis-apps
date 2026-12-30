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

The opt-in HaRP provisioning setting starts a chart-owned, digest-pinned
provisioner for six locked PHP apps and Context Agent 2.13.0.1. It writes a
persistent private receipt with pending, qualified or failed state. Check the
qualified receipt and exact versions after installation; a running container
stack alone does not establish completion. The setting requires the application
instance name nextcloud and remains off by default for existing installations.
Migrating an existing custom Nextcloud app requires a reviewed backup and
conversion procedure that preserves its worker capacity, storage, database
and running sidecars.
