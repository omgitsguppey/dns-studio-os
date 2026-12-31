# DNS Studio OS

A self-hosted, single-owner creative studio for local CPU rendering and private dataset preparation. This preview pairs a React and TypeScript PWA with FastAPI, SQLite, Blender Cycles and FFmpeg.

**Cinematic Studio** renders a title in three lighting setups. Review a still before launching a one-second motion proof. **Influencer Studio** checks authorized reference images, builds contact sheets and exports dataset packages. Both studios use the same scheduler and local asset store.

The public edition starts with empty, generic workspaces. All spending limits are zero. There is no paid provisioning, identity training, automatic publication or hosted account bundled with this release. Use only assets and likenesses you have permission to process.

## Try the studios

1. From DNS, select **Create → Single frame**. Enter a short original title or select an imported DNS timing sheet and cue. Pick a light treatment. Start at 640 × 360. Approve this local workflow version, then run now or choose a Chicago start. An empty date means now. Large frames can time out.
2. Review the result from **Schedule** or **Library**. Approve the image only after inspecting it. Under **Create → Motion proof**, select that frame, approve the separate workflow and render one silent second. This is a Blender Cycles test. The timing CSV requires word, voice_design, word_start_seconds and word_end_seconds. No audio or lyrics are supplied with the source.
3. Under **Talent**, choose a profile. Only add an identity declaration against actual evidence. Use **Library** to import authorized JPEG, PNG or WebP references, wardrobe, pose or environment images. **Create** offers a contact sheet or dataset ZIP for up to 32 inputs. Select the images, approve the specific workflow and run. Download the result from Review. ZIP includes JPEGs, framing and tone labels, quality and duplicate flags, manifest and sheet. Review flags manually. No identity generation or training.
4. **Settings** switches modes, revokes approvals and stops local execution across all workspaces. Resume does not restore cancelled jobs. Costs shown are incremental provider charges for the local CPU workflow. They exclude the owner's electricity and equipment. No route to launch paid compute exists.

## Restore on a trusted Linux host

Use an encrypted volume and a nonpublic host. Docker Compose binds only to loopback. Use an owner-only HTTPS reverse proxy preserving Host and Origin for another device.

The production image targets Debian trixie x86-64, Python 3.12.16, Blender 5.3.1, FFmpeg 9.1, DejaVu and Node 26 LTS for the build. It can run on an Ubuntu Docker host. Dependencies live in requirements.txt and package-lock.json. OS packages and base tags may advance. For exact reuse preserve the verified image in a private registry or use docker save and docker load on matching architecture. Do not publish an image with private files or proprietary tools.

For Compose, provision a random 32-byte or stronger owner key as a read-only secret at /run/secrets/owner, accessible only to container UID 10101. The following commands create it without printing it and keep it in a private volume. Use an approved password manager to retain the value. On a rootless host prefer the named volume below so UID mapping is handled inside Docker.

    docker compose build
    docker volume create dns-owner
    docker run --rm --network none -u 0 -v dns-owner:/vault dns-studio-os:0.2.0 python -c 'import secrets,os; p="/vault/owner"; f=open(p,"x"); f.write(secrets.token_urlsafe(40)); f.close(); os.chmod(p,0o600); os.chown(p,10101,10101)'
    docker compose up -d

The owner key must be retrieved directly into the owner's protected password manager from the volume. Do not paste it into a chat. The server issues Secure, HttpOnly, SameSite=Strict session cookies, expires them after 12 hours and invalidates them on restart. Use a TLS proxy, isolate the host and apply rate limiting before exposing any origin. For optional read-only adapters mount their separate owner-managed secret files on the controller only.

For a native Debian 13 x86-64 installation use Python 3.12.16, curl, tar, xz-utils, unzip, dpkg-deb, DejaVu, coreutils and the runtime libraries listed in Dockerfile. Configure DNS_DATA as an encrypted persistent directory. DNS_SECRETS must point to a separate restricted directory with the owner's mode 0600 key. Keep the host and any remote proxy private.

    python3.12 -m venv .venv
    . .venv/bin/activate
    python -m pip install --require-hashes -r requirements-native.txt
    python native.py --full
    ./native-env npm ci
    ./native-env npm run build
    ./native-env python serve.py

The full option includes desktop tools. The default native.py invocation installs the render and inspection tools only. For a smaller installation use requirements-dev.txt in place of requirements-native.txt and supply Node 26 LTS separately. The Node archive bundles npm 11.21.3. For exact CLI parity install npm 12.2.3 in that dedicated prefix. Use an isolated prefix for each rollout. The installer caches archives under ~/.cache/dns-tools and skips installed versions by their digest stamp. To rebuild a damaged installation use a fresh prefix. Source ZIPs omit the binary cache. Locally cached verified render archives in native-cache can be reused by Docker. Docker validates their hashes and otherwise downloads from the pinned URLs.

The supervisor starts a single API process and a separate locked scheduler. Run both under a persistent process manager. A sleeping Cloud preview cannot guarantee overnight scheduling. Do not run multiple workers sharing a network filesystem. Underlying SQLite files are local to one host. No push notifications while the browser is closed.

## Checks and recovery

    ./native-env npm test
    ./native-env python tests/native_stack.py
    ./native-env bash tests/mobile.sh
    DNS_DATA="$PWD/.runtime/smoke-private" PYTHONPATH=. ./native-env python tests/render.py
    cd edge && npm ci && npm test && npm run build

The mobile suite expects Chromium and a free port 3041. The optional render suite uses a fresh smoke-private directory and a sibling deliverables directory. It renders three real preset thumbnails into public and the isolated motion proof. Rebuild the web bundle after thumbnail changes. Tests use separate data stores. Never point them at owner assets.

With the correct DNS_DATA configured, take a private backup to a new directory. Quiesce jobs first, as the backup contains the SQLite snapshot and referenced immutable asset blobs, not in-flight work or credentials.

    python -m production.cli backup /secure/archive/dns-01
    (cd /secure/archive/dns-01 && sha256sum -c SHA256SUMS)

Restore by verifying the checksums, copying studio.db and assets into an **empty** DNS_DATA on a stopped host, setting owner-only permissions and starting the same code version. For Compose, the named data volume is mounted at /data. Never replace a live database, delete a volume, overwrite an existing installation or merge workspace IDs during recovery. Back up tools, models, versions, rights and external projects separately. For an exact in-place restart of the local host, frame PNGs under work survive interrupts until the original runtime deadline. Dataset preparation restarts from immutable inputs. Failed runs retain private logs. Do not treat an interrupted job as a billable retry.

## Optional integrations

The edge directory contains a read-only inventory monitor. After installing its dependencies, run `python edge/check-local.py` from the repository root to test a scheduled event, Queue delivery and D1 persistence locally. The database ID is for local tests only. There is no public HTTP endpoint. Missing credentials produce a disconnected result. The monitor cannot stop compute. Review permissions, alerts, account limits and billing before any deployment.

The command `python -m edge.inventory` reads Worker, D1 and Queue metadata using the files cloudflare_account_id and cloudflare_metadata_read in DNS_SECRETS. Use a restricted metadata-only token. The command reports matches without printing resource IDs. It does not verify billing.

The optional CLI includes read-only RunPod inventory, billing receipt checks and checksum-verified Drive downloads with explicit file grants. Protect credentials in the controller secret directory. Keep all credential files, private data, backups and logs outside this source tree.
