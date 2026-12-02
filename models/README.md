# models/

Optional home for detector weights.

## Where SINA looks

`YOLODetector` resolves a weights name in this order:

1. an absolute path, used as-is;
2. `<project root>/<name>` — where `yolo11n.pt` actually lives;
3. `models/<name>`;
4. a path relative to the current working directory.

Resolution is anchored to the **project root**, never the cwd, so running
SINA from another directory does not silently load a different model.

## Explicit local model weights

```bash
python main.py --detector yolo --weights models/authorized-model.pt
```

The existing 5.6 MB `yolo11n.pt` file at the repository root is tracked in
historical Git state, but its provenance/license is not verified. Do not use,
redistribute, or claim authorization for it without independent verification.
It is not selected by `--detector auto`, and the Electron packaging filter
excludes all model weight files. The file remains in source history pending an
owner licensing decision.

To use an authorized custom model, install it locally (do not commit it unless
its license permits that) and pass its path explicitly:

```text
models/
  README.md
  authorized-model.pt  # keep local/ignored unless redistribution is permitted
```

```bash
python main.py --detector yolo --weights models/authorized-model.pt
```

Missing or failed model initialization and inference are reported as
`MISSING` / `INITIALIZATION_FAILED`, with detection marked unavailable and
conservative `SLOW_DOWN` guidance. SINA does not silently download weights or
convert a failed model into an empty, successful detection result.

## ONNX detector (`--detector onnx`, 0.3.0)

`vision/onnx_detector.py` runs YOLOv8/YOLO11 exports through OpenCV DNN only.
It resolves the same way as YOLO weights, looking for:

1. an absolute `--weights` path ending in `.onnx`;
2. `<project root>/<name>`;
3. `models/<name>`.

No ONNX model is present in the current worktree. To use an authorized
compatible ONNX export, install it locally and select it explicitly:

```text
models/
  yolov8n.onnx     # ~12.8 MB, gitignored (see .gitignore)
```

The decoder expects a YOLO-style output shaped `(1, 4+classes, anchors)` or
`(1, anchors, 4+classes)`. Validate the exact export, class order, and license
before enabling it. An ONNX Runtime package is not required: this detector
uses OpenCV DNN on CPU.

Export only from a checkpoint whose license permits this use:

```bash
python -c "from ultralytics import YOLO; YOLO('models/authorized-model.pt').export(format='onnx', imgsz=640)"
```

A missing or invalid model is not reported as successful inference. Runtime
telemetry carries the model-unavailable state; the engine does not download
weights automatically.

`MOTION` fallback needs no weights at all but only reports *moving regions*; it
is not object recognition. The packaged desktop app includes this README but
excludes model weights. An authorized model must be installed locally and
selected explicitly.

## Weights are not required offline

Synthetic scenarios use the ground-truth stand-in detector:

```bash
python main.py --scenario approaching_person --detector truth   # no YOLO, no torch
```

`--detector none` is also available for pure frame-source/pipeline smoke runs.
Neither path imports `ultralytics`, which is why the offline suite runs in a
venv without PyTorch.

Monocular depth estimation also uses local cached files only. Missing
Transformers checkpoints, malformed outputs, and invalid scale configuration
produce an explicit unavailable estimate; no model is downloaded implicitly.
The default model ID and optional calibration scale are in
`config/depth_fusion.py` and `calibration/monocular_scale.json`.
