# Homelab services on Main

Media, search, tracking and their supporting services.
For daily operation and troubleshooting, open
[Services in Knowledge](https://dashboard.home.rajohan.no/knowledge?manual=services).
The [shared Compose guide](https://github.com/rajohan/homelab/blob/main/docs/stack-publication.md)
covers project conventions, updates and publication.

## Install or recover without Dashboard

1. Restore the reviewed project at `/srv/workspaces/homelab-services` on Main.
   This is the live Compose directory. Keep the project name and pinned
   images. Install the host tool and files from
   the same release using the shared guide above. Include `homelab-services-backends.service` and `homelab-services.service`.
2. Restore the scoped Doppler input for `rajohan/apps_homelab_services`.
   [doppler-keys.txt](doppler-keys.txt) lists the required names. Keep the
   read token at `/etc/doppler/rajohan-apps_homelab_services.token` and the
   encrypted fallback under
   `/var/lib/homelab-app-secrets/apps_homelab_services/`. Preserve ownership
   and permissions. Seed the fallback after a token change. Never commit
   credentials, resolved environments, data or unfiltered logs.
3. Restore `data/` from Main with its original ownership, including
   Submaker's append-only store. Restore the matching PostgreSQL data on DB
   and check PgBouncer. Verify the [Comet disk mapping](apps/comet/compose.yaml)
   against the parent disk of Docker's data directory before starting.
4. With deployment approval, start `homelab-services.service` on Main.
   It runs `homelab-host stack services up` as the deployment user. Check
   service health, the VPN and dependent containers, the effective Comet
   write limit and one authorized playback request through Edge.

Review [Edge routing](https://github.com/rajohan/homelab/blob/main/backend/host/files/edge/etc/homelab-edge/dynamic/private-apps.yml)
and the [Homelab Auth policy](https://github.com/rajohan/homelab/blob/main/apps/auth/config/access-policy.homelab.yml)
when restoring access. Treat stream links as credentials.
