# MediaFlow public-IP routing correction — deployed and verified

The preparation itself was local only. Parent subsequently approved and deployed
the reviewed module as a root-owned read-only override, then recreated only
MediaFlow. The exact pinned base and candidate hashes were verified again from
the running container. See `manifest.json` for the completed acceptance state.

Place this directory under `apps/mediaflow/homelab-fix/` in the maintained
homelab-services workspace. `upstream-proxy.py` is the exact public application source
used to reproduce and test the patch, not a service-data backup.

## Evidence

The running amd64 base digest and both module hashes are in `manifest.json`.
GitHub's official releases API returned **2.4.9** as the latest stable release
on 2026-09-08; no later official patch release was available in that response.
[Release](https://github.com/mhdzumair/mediaflow-proxy/releases/tag/2.4.9).

Installed `routes/proxy.py` registers `/ip` twice, at lines 648 and 894. The
first handler calls `_resolve_public_ip` (line 466), which uses a bare
`aiohttp.ClientSession` and an indefinite IP cache. The later handler uses
the proxy-aware helper but is shadowed by the first registration. The same
duplicate/direct-lookup pattern is present in the official tagged source,
though line numbers differ from the container build.
[Tagged source](https://github.com/mhdzumair/mediaflow-proxy/blob/2.4.9/mediaflow_proxy/routes/proxy.py).

On Main, parsed policy is `ALL_PROXY=true`, proxy `gluetun:8888`, and zero
explicit transport routes. The existing proxy-aware helper returned a VPN
egress address for a harmless IP lookup, while the live `/proxy/ip` returned
the home WAN address. This can give AIOStreams a different IP from the one
used by actual proxied requests. No media or paid-provider API was queried.

## Minimal patch

- `_resolve_public_ip` now uses the existing proxy-aware `get_public_ip`
  helper, retaining an explicit `PUBLIC_IP` override.
- It does not keep an indefinite process-local IP cache across VPN changes.
- Failure returns `None` for the existing caller's 503 handling; it never
  falls back to an unproxied request.
- The later duplicate route and its obsolete cache globals are removed.
- API authentication, query parameters, JSON schema and other routes remain
  unchanged. The transform verifies AST equality for every unaffected node.

The common resolver is also used for `{mediaflow_ip}` substitution by the
forward endpoint, so both paths get the same correction.

## Reproduction and tests

```bash
python3 -m unittest discover -s apps/mediaflow/homelab-fix -p test_patch.py
# Use a NEW output path; source hash and output are checked.
python3 apps/mediaflow/homelab-fix/patch_module.py \
  apps/mediaflow/homelab-fix/upstream-proxy.py /tmp/reviewed-proxy.py
```

Tests are isolated AST/function tests and make no network requests. They cover
source drift, unrelated-code preservation, unique route registration, explicit
IP preservation, IPv6, VPN-IP change, invalid response, and fail-closed lookup.

## Deployment contract, owned by parent

Keep the exact pinned image in `manifest.json`. Copy reviewed `proxy.py` to a
**root-owned publication directory**, not a mutable editor bind mount. Verify
both the current base module hash and copied candidate hash before publication.
Append only a read-only bind mount at the exact module target, with
`create_host_path: false`. Recreate **only MediaFlow**; leave other apps,
transport environment, VPN and DNS untouched.

Afterwards verify `/health`, missing-key 403, authenticated `/proxy/ip`, and
compare its result with the harmless proxy-aware public-IP check. Recheck the
same endpoint from the AIOStreams network namespace. Do not call media/debrid
APIs as part of acceptance. Existing AIOStreams cached IP values may require
their normal cache expiry or a separately coordinated AIOStreams restart.

Rollback is removal of that one mount and recreation from the unchanged pinned
base. Future image updates must refuse this old override until the source hash
and upstream fix are reviewed; never silently carry it to a different image.

## Post-deployment acceptance

- Exact base digest and patched module hash match `manifest.json`; the runtime
  override is a root-owned `0644` file mounted read-only, with one `/ip` route.
- From the actual AIOStreams network namespace using Docker's embedded DNS:
  `/health` returned 200, missing-key `/proxy/ip` returned 403, and the existing
  valid key returned 200 with the VPN egress IP, matching both GOST and
  MediaFlow's configured proxy-aware helper.
- Comet still reached Bitmagnet status (200/up) and authenticated Jackett
  Torznab capabilities (200/valid XML). HTTPS example.com through GOST succeeded.
- All 17 application health checks remained healthy, all four app alert rules
  were inactive/healthy, and all ten host log canaries remained present.
- No media, torrent search, paid-provider API, DNS change or new public ingress
  was used in these acceptance checks. Existing user-specific AIOStreams cache
  entries were not inspected or mutated.
