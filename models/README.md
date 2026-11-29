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
