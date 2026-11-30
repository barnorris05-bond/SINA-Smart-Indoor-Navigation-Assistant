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

## Default and custom weights

```bash
python main.py --weights yolo11n.pt                  # the bundled default
python main.py --weights models/yolo11s-custom.pt    # e.g. a fine-tuned model
```

`yolo11n.pt` (5.6 MB) is committed at the repository root. A custom model
trained on corridor furniture should be dropped into this folder:

```text
models/
  README.md
  yolo11s-custom.pt     # gitignored if large - see .gitignore
```

## ONNX detector (`--detector onnx`, 0.3.0)

`vision/onnx_detector.py` runs YOLOv8/YOLO11 exports through OpenCV DNN only.
It resolves the same way as YOLO weights, looking for:

1. an absolute `--weights` path ending in `.onnx`;
2. `<project root>/<name>`;
3. `models/<name>`.

Recommended placement:

```text
models/
  yolov8n.onnx     # ~12.8 MB, gitignored (see .gitignore)
```

Export an Ultralytics checkpoint with imgsz 640:

```bash
python -c "from ultralytics import YOLO; YOLO('yolo11n.pt').export(format='onnx', imgsz=640)"
```

A missing file is a hard CLI error (`error: --detector onnx needs an ONNX model
file ...`, exit 2). `--detector auto` silently prefers ONNX when the file is
present, otherwise YOLO (if `ultralytics` imports), otherwise motion detection.

`MOTION` fallback needs no weights at all but only reports *moving regions*; it
is not object recognition. The packaged desktop app bundles `models/` when the
file exists at build time.

## Weights are not required offline

Synthetic scenarios use the ground-truth stand-in detector:

```bash
python main.py --scenario approaching_person --detector truth   # no YOLO, no torch
```

`--detector none` is also available for pure frame-source/pipeline smoke runs.
Neither path imports `ultralytics`, which is why the offline suite runs in a
venv without PyTorch.

Missing weights are a clean error: `python main.py --detector yolo` without
`ultralytics` installed exits `2` with a one-line message instead of a
traceback.
