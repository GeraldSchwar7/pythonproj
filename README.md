# Project Python Libraries

Wohoo, importing a lot of stuff. 

```powershell
testing.venv\Scripts\python.exe -m pip install opencv-python mediapipe pyautogui pillow numpy onnxruntime torch transformers ultralytics onnx onnxscript onnxslim safetensors
```

## Application Libraries

| Package | Import | Purpose |
|---|---|---|
| `opencv-python` | `import cv2` | Camera capture, image processing, DNN inference, and video metadata |
| `numpy` | `import numpy as np` | Image arrays, depth maps, masks, and numerical processing |
| `pillow` | `from PIL import Image, ImageTk` | Tkinter image display and PNG/RGBA export |
| `mediapipe` | `import mediapipe as mp` | Hand tracking and MediaPipe Tasks |
| `pyautogui` | `import pyautogui` | Gesture-controller mouse and keyboard automation |

## Scene Separation Libraries (the new stuff)

| Package | Import | Purpose |
|---|---|---|
| `onnxruntime` | `import onnxruntime as ort` | Local DPT-Hybrid depth-model inference |
| `torch` | `import torch` | Loading/exporting PyTorch scene-separation models |
| `transformers` | `from transformers import DPTForDepthEstimation` | DPT-Hybrid-MiDaS depth model |
| `ultralytics` | `from ultralytics import YOLO` | YOLO11n-seg instance-segmentation model |
| `onnx` | `import onnx` | ONNX model representation and validation |
| `onnxscript` | `import onnxscript` | ONNX model export support |
| `onnxslim` | `from onnxslim import slim` | ONNX model optimization |
| `safetensors` | `import safetensors` | Safe model-weight support |

## Project files

Use the **Project** menu or Ctrl+N, Ctrl+O, Ctrl+S, and Ctrl+Shift+S to create,
open, save, and save a copy of a project. Project files use the `.monday`
extension and preserve the media library, timeline clips, layer settings,
playhead, and viewport resolution. Original imported media remains linked by a
path relative to the project file when possible; keep those source files
available when moving a project. Generated scene-separation images are bundled
inside the project file.

## Startup checks

The application shows a loading screen while it checks required Python imports,
bundled model files, camera availability, and cache-directory access. It clears
`scene_separation_cache` on every launch. Scene-separation images needed by a
saved project are restored from that project when it is opened. Startup enables
OpenCV optimizations without changing camera or gesture frame rates.

## Layer color adjustment

Select a layer and choose **Hue/Saturation** in the Inspector to adjust hue
(-180 to +180 degrees), saturation (0-200%), and value/brightness (0-200%).
Changes apply live to that layer in the viewport, can be reset, and are saved
with the project.

## Keyframe foundation

Layers expose `set_keyframe(property_name, time, value)` and
`evaluate_property(property_name, time)` for future animated properties. Times
are project seconds; tracks support linear interpolation for numeric values and
step interpolation for discrete values. Keyframes are included in project files
and timeline undo snapshots. The viewport evaluates tracks for layer visibility,
transforms, opacity, and HSV values. There is not yet a keyframe-editing UI.
