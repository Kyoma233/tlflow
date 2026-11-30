# tlflow

Timelapse pipeline for Windows that **drives Photoshop's Camera Raw headlessly**.

No Lightroom, no LRTimelapse. You grade one frame in Camera Raw, tlflow applies it
to the whole sequence with per-frame sidecars, then deflickers, converts colour space
and encodes.

```
273 RAW ──► ACR (via Photoshop COM) ──► per-frame sidecars ──► deflicker ──► 4K H.264
```

## Why Photoshop

Camera Raw has no CLI. Photoshop is the only host that can render it.
tlflow suppresses the ACR dialog (`app.displayDialogs = DialogModes.NO`) and lets PS
read the `.xmp` sitting next to each RAW. Verified against a manual ACR export:
**0.16/255 mean difference**, 273 frames, 0 failures.

## Install

```bash
pip install -e .
# ffmpeg: put it on PATH, or set FFMPEG=..., or have LRTimelapse installed
```

## Use

```bash
tlflow prepare --src "E:\raf" --look "E:\raf\DSCF5069.xmp"
tlflow tune    --work "E:\_tlflow_work"        # 3×3 grid choices, 3 rounds
tlflow all     --src "E:\raf" --look "E:\raf\DSCF5069.xmp" --grade "E:\_tlflow_work\grade.json"
```

## Notes

- Windows only (COM automation of Photoshop)
- Fixed camera only; no motion control
- Global adjustments only — local masks are averaged out
- Requires numpy + Pillow; ffmpeg for encoding

MIT licensed.