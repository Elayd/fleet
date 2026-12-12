# Fleet browser evidence

Build the image on the Mac from the Fleet checkout.

```sh
docker build -t fleet-evidence:local - < Dockerfile.evidence
```

The launcher reserves one of the shared worker slots during verification. Serve the clean base and ticket head on the same isolated Docker test network using repository-specific commands. The two URLs must be reachable **from the browser container**. Use test accounts and avoid embedding credentials in URLs or recordings. Export the approved frame through Figma MCP at 1×. The frame dimensions set the Chromium viewport in CSS pixels. Repeat for each viewport or state.

```sh
fleet-evidence --repo shop --ticket WEB-42 --network shop-tests \
  --before http://base:3000/cart --after http://ticket:3000/cart \
  --figma cart.png --actions cart.json \
  --step 'Open the cart in the ticket build with one test item.' \
  --step 'Select Checkout and verify the shipping form matches the frame.'
```

The optional actions file contains two sequences of Playwright locator actions. Use visible selectors to wait for async content. Without actions the browser records page load only.

```json
{
  "before": [["click", "#checkout"], ["wait", "#shipping"]],
  "after": [["click", "#checkout"], ["wait", "#shipping"]]
}
```

Other supported actions include `["fill", "#search", "text"]` and `["press", "#search", "Enter"]`. No project scripts or credentials are mounted into the browser container.

Finder opens a timestamped folder under `~/Documents/Fleet/<repo>/<ticket>/` unless you pass `--no-open`. Keep the before and after PNGs, reference and diff PNGs, comparison JSON, H.264 MP4 and manual guide there. Obtain permission before publishing.

Exit 0 means matching pixels or explicit acceptance. Still review the flow and screenshots. Exit 2 with a saved diff requires correction or explicit user approval of the remaining differences. Record that approval with the exact captured run. Use `--accept-diff` only for confirmed exceptions and inspect the new run again. Other failures, including missing images, failed navigation or invalid actions, block verification.

## Offline smoke test

```sh
docker run --pull=never --rm --init --read-only --tmpfs /tmp:rw,exec,nosuid,size=768m --shm-size=256m --cap-drop=ALL --security-opt=no-new-privileges --cpus=2 --memory=2g --network none --user "$(id -u):$(id -g)" -v "$PWD:/app:ro" fleet-evidence:local python /app/smoke_evidence.py
```
