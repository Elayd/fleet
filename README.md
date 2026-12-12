# Fleet

Fleet coordinates Codex agents on a Mac. One ticket targets one repository
and produces one local `fleet/KEY` branch. Multiple tickets can run together.
The orchestrator uses the existing Mac session. Each project worker gets its
own Git worktree mounted at /workspace in Docker.

## Set up

See [Mac installation](INSTALL.md). Build from this checkout.

```sh
python3 install.py --update-fleet
docker build -t fleet-base:local - < Dockerfile
docker build -t fleet-evidence:local - < Dockerfile.evidence
```

Open Codex, invoke `$fleet` and paste a ticket. Include the repository,
target branch and any Figma frame links. Use `fleet-view --open` in Herdr.
The [skill](skills/fleet/SKILL.md) describes the picker and delegation rules.

## Ticket example

The coordinator stores ticket metadata outside the repository. Use a unique
key even for pasted tasks. Replace the sample repository, commit and commands.
Read-only discovery can start before drafting. Each command that starts a
lane returns a JSON ID. Wait for running status before using that ID.

```sh
fleet-ticket draft WEB-42 ~/src/shop --base "$BASE_SHA" < spec.md
fleet-ticket review WEB-42 < review.md
fleet-ticket show WEB-42
# Only after approval of the reviewed spec in the picker
fleet-ticket approve WEB-42 "$DIGEST"
fleet-ticket start WEB-42 checkout
fleet-lane status "$ID"
fleet-lane exec "$ID" -- python3 -B -m unittest
fleet-lane integrate "$ID"
fleet-ticket start WEB-42 final --read-only
fleet-lane verify "$FINAL_ID" -- python3 -B -m unittest
# Only after approval to publish this exact verified commit
fleet-ticket publication WEB-42 "$HEAD_SHA" --confirmed
```

The last command records consent locally. It never pushes or opens a PR.
A separate authorized worker handles publishing. Approval records are local
workflow checks, not cryptographic proof of user identity. The launcher
isolates project commands. Host-side Codex agents must follow the Fleet skill
and still have their normal host permissions. No host sandbox is implied.

Pass `--profile ~/.config/fleet/shop.json` on draft to snapshot a repository
profile. For example, use `{"image":"shop-tools:local","cpus":2,"memory":"2g","network":"bridge"}`.
Build trusted project images with the required toolchain. Configure
private service access separately. Keep secrets out of specs and command logs.
Tickets live in `~/.local/state/fleet/tickets`. Use [lane operations](LANES.md)
for failures and recovery, [browser evidence](EVIDENCE.md) for UI flows
and the [specification](specs/fleet/spec.md) for acceptance checks.

Run the Python tests from this checkout with Docker.

```sh
docker run --rm --network none -v "$PWD:/app:ro" -w /app fleet-base:local python3 -B -m unittest
```
