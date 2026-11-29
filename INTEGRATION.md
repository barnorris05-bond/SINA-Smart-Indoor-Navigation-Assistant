# Notch HUD telemetry — how it is wired into SINA

Two files, both already in place:

| File | Role |
|---|---|
| `app/telemetry_bridge.py` | loopback HTTP server (stdlib only): `GET /telemetry` (SSE), `GET /health`, `POST /control` |
| `app/telemetry.py` | adapter: one `FrameResult` -> one validated telemetry frame, plus queued control handling |

Nothing is imported by the pipeline, nothing is opened unless the flag is
passed, and the listener binds `127.0.0.1` only.

## Turning it on

```bash
python main.py --scenario mixed --headless --no-audio --telemetry-port 8765
cd frontend && npm run electron:dev          # or: npm run dev  (browser :5173)
```

The flag requires a **built-in** scenario (`--scenario NAME`), not `--replay`,
`--video`, `--image-dir` or `--camera`: the frame contract names the five
built-in scenarios, and reporting a camera run under a scenario name would be
fiction.

## Frame contract

`build_frame()` in `app/telemetry_bridge.py` validates every value and raises
`ValueError` on anything outside the contract, so a mapping mistake fails the
run instead of reaching the UI as plausible garbage.

```json
{"seq": 61, "ts": 1004.06, "scenario": "approaching_person",
 "depth_provider": "mock", "provenance": "SIMULATED", "decision": "STOP",
 "reason": "person 0.9 m ahead", "coverage": 0.98, "audio_muted": false,
 "obstacles": [{"id": 3, "label": "person", "region": "CENTER",
                "distance_m": 0.9, "closing_mps": 0.4}],
 "alert": "Stop. Person very close."}
```

- `seq` is a monotonic publish counter, so it keeps increasing when a UI
  scenario switch restarts the source's own frame index.
- `provenance` is run-level: `MEASURED` for `--provider oak`, `SIMULATED` for
  the mock stack. `STALE` is derived by the UI, never sent by SINA.
- `coverage` is the valid-pixel ratio of the provider's latest depth frame
  (1.0 when there is no frame to judge).
- `alert` is the text of the announcement that passed the audio gate on that
  frame, or `null`.

## Controls

`TelemetryPublisher.on_control()` runs on the HTTP thread and only **queues**
the patch; `apply_pending()` applies it on the pipeline thread at the start of
the next frame. A second thread must never mutate the tracker, navigator or
audio state under the frame loop.

| Patch | Applied as |
|---|---|
| `{"scenario": "child"}` | `SyntheticSource.switch_to(get_scenario(name))` — folds the consumed frame index into the start timestamp so timestamps stay monotonic |
| `{"audio_muted": true}` | `AudioManager.enabled = False` (gates future announcements; the current utterance finishes) |
| `{"depth_provider": "oak"}` | logged and ignored — the provider is constructed once per process; restart with `--provider oak` |

## Frontend expectations

`frontend/src/hooks/useBackendTelemetry.ts` connects to
`http://127.0.0.1:8765/telemetry`, switches from its demo simulator to live on
the first frame, and retries every 4 s if the bridge goes away. Override the
base URL with
`localStorage.setItem('SINA_TELEMETRY_BASE', 'http://127.0.0.1:9000')`.

## Tests

`tests/test_telemetry_bridge.py` covers the wire contract (16 tests);
`tests/test_telemetry_wiring.py` covers the adapter, the controls, the CLI flag
and one end-to-end CLI run (19 tests). Both are offline and bind only loopback
ephemeral ports.
