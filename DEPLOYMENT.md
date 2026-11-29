# Nextcloud 34.0.6 Community deployment handoff

## Status

Source, image and catalog packaging are complete. No TrueNAS, Deepkeyp,
RAIDio, Seedpod or other production deployment was performed.

## Install source

Add `https://github.com/pi0n00r/apps.git` as a custom TrueNAS catalog using
branch `fleet-nextcloud-34.0.6`, then select Nextcloud from the Community train.
The catalog contains the current `1.2.2` package and retained earlier rollback
packages. Package `1.2.2` routes internal notify-push authentication over the
application's private HTTP listener so Docker service-name TLS cannot block it.

## Required preflight

1. Record the current application version, image digests, settings and storage
   mappings.
2. Verify database, Nextcloud data, configuration and app-state backups.
3. Preserve existing host paths or datasets; do not overlap a second instance.
4. Confirm the published image resolves to the digest pinned in
   `trains/community/nextcloud/1.2.2/ix_values.yaml`.
5. Keep HaRP enabled in this application only after retiring any separate HaRP
   deployment that would conflict with its ports, keys or certificates.

## Acceptance

After installation, require healthy Nextcloud, Nginx, PostgreSQL, Valkey and
enabled companion services. Verify login, file read/write/delete, background
jobs, notify-push, and HaRP app deployment/readiness before promotion. Talk,
recording and Imaginary are accepted only when enabled and exercised.

## Rebuild

The image was built from `pi0n00r/containers` revision
`c0d17892ddadf0f47f1775e353f545d9370f3a9a` by successful workflow run
`44269874124`. Source validation passed in `pi0n00r/apps` workflow run
`46317808940`. The generated `1.2.2` basic and HTTPS profiles both passed the
native TrueNAS renderer and Docker Compose validation; each rendered
`notify-push` with `NEXTCLOUD_URL=http://nginx:8779`.

