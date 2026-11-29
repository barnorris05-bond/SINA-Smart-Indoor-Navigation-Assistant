# models/

Optional home for detector weights.

`YOLODetector` resolves weights in this order: absolute path, then
`<project root>/<name>`, then `models/<name>`, then a path relative to the
current directory. The default `yolo11n.pt` currently lives in the project
root. Use `python main.py --weights PATH` to point at another file.

Weights are not required for offline runs: synthetic scenarios use the
`truth` detector (`--detector truth`) and never load YOLO.
