# Project Python Libraries

Wohoo, importing a lot of stuff. 

```powershell
testing.venv\Scripts\python.exe -m pip install opencv-python mediapipe pyautogui pillow numpy imageio-ffmpeg onnxruntime torch transformers ultralytics onnx onnxscript onnxslim safetensors
```

## Application Libraries

| Package | Import | Purpose |
|---|---|---|
| `opencv-python` | `import cv2` | Camera capture, image processing, DNN inference, and video metadata |
| `numpy` | `import numpy as np` | Image arrays, depth maps, masks, and numerical processing |
| `pillow` | `from PIL import Image, ImageTk` | Tkinter image display and PNG/RGBA export |
| `imageio-ffmpeg` | `import imageio_ffmpeg` | Bundled FFmpeg executable for configurable video encoding |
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

## Video export

Choose **Export Video...** from the Project menu to open export settings for
frame rate, resolution, codec, encoder, profile, and constant-quality or
constant-bitrate rate control. Video renders run in the background and can be
canceled; they end at the last timeline clip and do not include audio. The same
dialog can export the composited frame at the playhead as a PNG or JPEG.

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
transforms, opacity, and HSV values. The Hue/Saturation/Value controls can
edit HSV keys; a general timeline keyframe lane and interpolation editor are
not available.

## Viewport transforms

Use **Select** to choose a visible layer in the viewport, **Move** to drag it,
and **Resize** to drag a corner handle for uniform scaling. If a transform
property already has keyframes, the edit updates that property at the playhead;
completed drags are recorded in timeline undo history. With hand control
enabled, pinch and drag over a viewport transform target to move or resize it.

## Particle emitters

Choose **Particles** in the Inspector to add an emitter to the selected layer
at the playhead. Choose a reference image and edit opacity, speed, gravity, size
variation, scattering angle, speed variance, and direction in the emitter
window; diamond buttons add or remove keys at the playhead for speed, size
variation, scattering, speed variance, and other settings. Scattering spreads
particles within a cone around the emitter direction; speed variance randomly
changes each particle's speed by up to the chosen percentage. The **Position**
and **Size** buttons set transform keys for viewport movement and resizing.
Layer hue, saturation, value, and opacity effects also apply to its particles.
Double-click the timeline clip to reopen its settings.
When selected, the source is highlighted in pink; use **Move** or **Resize** to
adjust it and drag the direction ray to aim it. Particles are evaluated
deterministically at each frame and are included in viewport playback and
video/still exports.
