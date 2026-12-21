# Homelab services on Main

There is one project: `/srv/workspaces/homelab-services`. This is the running production
checkout, not a dev copy. Application state is in its ignored `data/` directory.
PostgreSQL/PgBouncer remain on the DB VM. Edge handles HTTPS and Authelia.

## Daily use

In a terminal as `rajohan` on Main:

```sh
cd /srv/workspaces/homelab-services
# Wait for direnv at the prompt; use direnv allow after reviewing .envrc edits.
docker compose ps
docker compose up -d --wait
docker compose logs -f comet
```

For a one-line/noninteractive command:

```sh
direnv exec /srv/workspaces/homelab-services docker compose ps
```

These are ordinary Docker Compose commands. Editing source does not restart
containers automatically. Use `up -d` to apply changed settings; `restart` does
not load changed environment variables. Changes now affect production directly.

## Files and secrets

- `compose.yaml`: modular app includes and networks.
- `apps/<app>/compose.yaml`: service definitions and pinned images.
- `apps/<app>/.env` and `.env`: nonsecret settings and variable references.
- `settings.env`: production paths, ports, database endpoints and switches.
- `doppler-keys.txt`: names of required inputs, never their values.
- `.envrc` and `homelab-host stack services environment`: load `rajohan/apps_homelab_services` from Doppler into
  memory. URI-encoded passwords are derived here, not stored separately.
- `homelab-host stack services up` and `homelab-services.service`: startup using the same
  loader as the normal shell, as `rajohan`, not root.
- `data/`: persistent application data. Preserve its service ownership.
- [Edge routes](https://github.com/rajohan/homelab/tree/main/backend/host/files/edge/etc/homelab-edge/dynamic) ship with the Homelab host tool.

The stack-scoped Main read token is `/etc/doppler/rajohan-apps_homelab_services.token`, outside the
project. There is no project-local `.secrets`, exported secret `.env`, dev
configuration selector or duplicate dev database. Never commit app data or
tokens. Normal PBS VM backups cover both Main disks, including this checkout
and data; PostgreSQL also has the existing database backup jobs.

Do not share raw `env`, resolved `docker compose config`, container inspection
or unfiltered logs: runtime credentials can appear there. Validate safely with
`docker compose config --quiet`.

## Compose style

Use four spaces and LF in both Homelab stacks. Start each service with the pinned
image, runtime and dependencies. Follow with environment, command, networking,
storage, permissions and resource limits. Put health checks and logging last.
Use long port mappings with explicit host addresses and quote published ports.
Keep commands and order-sensitive lists intact.

Check whitespace with `bun --no-env-file fmt --no-script --check compose.yaml "apps/*/compose.yaml"`.
For formatting changes, compare `docker compose config --hash '*'` before and
after in the same directory with the same environment.

## Git and patches

The complete nonsecret project is published at
[rajohan/homelab-services](https://github.com/rajohan/homelab-services). This directory is
not a Git checkout and nothing is pulled into it. Edit here, apply with the host tool, then
commit the same change to the repository as Mira. The dashboard's pin publisher commits
verified image pins to the same `apps/<app>/compose.yaml` files, so each of them keeps
exactly one service with a literal image pin. `data/`, tokens and keys are never published.

Crosswatch runs the unmodified official image.

Prowlarr, Trakt integration, Kopia and WAL-G are not part of this stack. Jackett
remains the indexer. Existing normal backup history is not deleted by cleanup.

## Comet import writes

Comet downloads and unpacks a complete DMM archive even when only a few entries
have changed. Its temporary files are on Main's Docker data disk. The service
limits writes on that disk to 24 MiB/s so other guests can share the pool
during imports. Reads and the database on DB have separate paths.

On a replacement Main, compare the parent disk of the filesystem holding
`docker info --format '{{.DockerRootDir}}'` with the persistent by-id path in
`apps/comet/compose.yaml` before creating Comet. The current VM uses SCSI
slot 1 for that disk. Update the path if the layout changes. Docker needs the
block device to exist. The container has no device mount.

After recreation, check `docker compose exec -T comet cat /sys/fs/cgroup/io.max`
for `wbps=25165824` on that device and confirm the import completes. Review
the changed update policy before enabling automatic updates again.

## Stream proxies

AIOStreams requests StremThru links from `http://stremthru:8080`. Players fetch
`https://proxy.rajohan.no/v0/proxy/...` with the token in the link. Edge routes
GET and HEAD requests for these links through Auth without interactive sign-in.
Administrative paths stay private and require sign-in. Keep `FORCE_PROXY_*`
enabled so saved user preferences cannot select an obsolete proxy.

Comet uses the same instance for the debrid store API through `STREMTHRU_URL`.
The debrid key stays on Main for availability checks and link generation.
`STREMTHRU_PEER_URI=-` disables the public upstream peer. Outbound traffic goes
through Gluetun. StremThru keeps its SQLite database in `data/stremthru`.
Only the store API and content proxy are enabled to avoid syncing large public datasets.

The dashboard updater gives Compose only the variables named in its own configuration
(`apps/dashboard/config/update-targets.json` in the homelab repository). A new variable name
in any Compose or `.env` file here, or the removal of a listed one, breaks container updates
for the whole project until a dashboard release with a matching list is deployed. StremThru's
port (18006) and addresses are therefore literals.

## Valkey

The cache services use the official Valkey 8.1.10 image, pinned by digest.
`valkey-cache` serves AIOMetadata (DB 0), AIOStreams
(DB 3) and StremThru (DB 4) on the private `cache` network. Its shared budget is 768 MiB with a
1 GiB container limit. Numbered DBs share memory and are not security boundaries.
`valkey-submaker` serves Submaker (DB 2) on `submaker-data`, with AOF persistence
under `data/valkey-submaker`, a 320 MiB budget and 512 MiB container limit.
Neither cache publishes a host port. Submaker state must remain persistent.

Application names such as `REDIS_URL`, `REDIS_URI`, `STORAGE_TYPE=redis` are Redis-protocol/client
settings, not Redis server installations. The Doppler keys use
`HOMELAB_SERVICES_VALKEY_*_PASSWORD`. URI-encoded values are
still derived in memory by `homelab-host stack services environment`. `valkey-cli` uses the
compatible `REDISCLI_AUTH` variable for authentication.

AIOStreams now uses its native Redis-protocol cache integration. Explicit SQL,
memory and disk cache choices inside the app are not forcibly changed.
Compose health checks, existing app alerts and sanitized journal collection
include both Valkey services. Ordinary PBS backups include code and persistent
state. The old Redis 8 AOF files were not imported into Valkey.

## Scoped secrets and offline recovery

`doppler-keys.txt` lists only the required input names. The app config contains
direct references to canonical `rajohan/prd` values; its read-only token cannot
read `prd` or another app config. Native application variable names are mapped
in `.env` files and do not need to match the Doppler names.

The project-local loader uses the official Doppler CLI encrypted fallback at
`/var/lib/homelab-app-secrets/apps_homelab_services/doppler.encrypted.json`. The deployment
user alone can read this cache. The token remains outside the project; neither
plaintext exports nor a project-local `.secrets` folder are created. After a
token rotation, seed the new cache before retiring the old token. PBS covers
the token and encrypted cache. Existing containers are not restarted by a
credential read or a source-file edit.

## Playback and tracking

AIOStreams clients use `https://aiostreams.rajohan.no/jellyfin`. AIOMetadata
bridges watch state in both directions with SIMKL. Crosswatch exports SIMKL to
MDBList and PublicMetaDB every 12 hours; mass deletion is disabled. Stremio and
AIOManager have been retired. The current directory and Compose project are both named `homelab-services`.

## AIOStreams template maintenance (2026-10-18)

The saved Tamtaro Complete SEL Setup is 3.2.12 (upstream commit
`5ded248bd6c6f1de0e9736d9a737859a7a829b21`). This update was applied through
the supported user configuration API after comparing the exact upstream delta
against 3.2.11. The upstream functional change fixes 16 template-time device
exclusion conditions. The current effective setup has no such device exclusions,
so no new restrictions were introduced. Only the template version, template
description and two informational SEL version labels changed. All other saved
configuration fields were verified identical through database and API readback.
No application source was patched and no restart was required.

Preserve these choices on future full template imports:

- The existing custom formatter, including its corrected rseMatched medals.
- Without-anime customizations: SeaDex disabled, no SeaDex sort criteria, and no
  optional for-nour regex/RSE sources or anime subtitle-level rules. The wizard's
  No Anime switch alone does not preserve all these choices.
- Failover remains enabled intentionally. It can recover from an individual
  failed TorBox stream; it is not protection against a complete TorBox outage.
  Keep the existing detailed failover settings unless explicitly changed.
- Automatic download removal enabled; errors visible for every resource;
  statistics enabled at the bottom for addon and filter statistics.
- Existing add-ons, metadata, watch-state tracking, catalogs and variants.

A full Apply Update can overwrite those choices. Take an encrypted backup,
inspect the real configuration difference, preserve the choices above and verify
the saved result. Prefer applying the reviewed upstream delta where sufficient.
A template version must not be marked applied without checking its functional
changes. Synced rule feeds continue refreshing independently of template imports.

The encrypted pre-update backup and sanitized audit record are in the existing
AIOStreams data/backups directory, timestamped `2026-10-18T05-29-33-463Z`.
Post-update validation: 180 regexes and 291 SEL expressions passed; formatter
validation passed; AIOStreams, AIOMetadata and Crosswatch were healthy.

`doppler-keys.txt` contains the exact required names in the scoped Doppler configuration. Compose uses the same names and maps credentials to each application’s native environment.
