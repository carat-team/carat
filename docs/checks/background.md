# Background segmentation

`get_checks(weights_dir)` registers `background` and reads
`<weights_dir>/isnet/isnet-general-use.onnx` lazily. The backend passes
`settings.weights.dir` (configured by `WEIGHTS_DIR`). With no model installed,
the check returns `NOT_CHECKED` / `BACKGROUND_WEIGHTS_MISSING`; it never downloads weights.

- Source: [rembg ISNet general-use release](https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx).
- Filename: `isnet-general-use.onnx`; target: `weights/isnet/isnet-general-use.onnx`.
- MD5 published by rembg: `fc16ebd8b0c10d971d3513d564d01e29`.
- SHA256 verified during migration: `60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a`.

Version 2 uses CPU ISNet with RGB Lanczos 1024x1024 preprocessing from rembg's
`DisSession`: divide by the image maximum and subtract 0.5, normalize the output
mask to 0..255, then resize to the working image. Analysis uses an RGB copy with
long side at most 512, EXIF orientation applied and transparency on white.
Masks use threshold 127. Components at least 10% of the largest are parts of the
product (for example bottle and box); smaller objects covering at least 0.5%
of the frame are foreign. A quadratic Lab background model permits soft gradients;
the original delta-E thresholds (10 and 25), 95% uniformity and 2% maximum edge
density are retained. Clean, noisy/foreign, and undecidable photos map to
`PASS`, `WARNING`, and `REVIEW`; a warning takes precedence across photos.

`vision.background.cutout.cutout_product(image, mask)` preserves the original
pure product crop helper with soft alpha. Publishing edited photos through an
API is a separate task; this PR uses the existing card-check endpoint.
The old Java/gRPC implementation is replaced, not run alongside the Python backend.

Version 2 bounds the image before white compositing and subsequent RGB copies,
using JPEG draft decoding where supported. Palette/binary/16-bit sources and color-key alpha are converted
before filtered resizing, preserving the same model input for identical pixels.
PNG still needs its source pixels decoded. Known malformed EXIF/image errors
return REVIEW for the affected photo; the final finding names its photo position.
An installed but broken model remains an operational ERROR from the runner,
rather than being reported as an absent model. Geometry/color diagnostics and the
cutout helper are retained for research and the follow-up photo-editing task.

Контракт с бэкендом: [background-contract.md](../background-contract.md).
