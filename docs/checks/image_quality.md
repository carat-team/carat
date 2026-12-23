# Photo quality preprocessing

`ImageQualityCheck` version 3 applies EXIF orientation, composites transparency on
white, and bounds the working image to 1024 pixels before creating composite and BGR
copies. JPEG draft decoding reduces the source buffer where supported; PNG still
needs its source pixels decoded; palette/binary/16-bit modes and color-key alpha are normalized before filtered resizing. Resolution uses the original oriented dimensions,
not the working copy. Existing metric thresholds are retained. Findings include
the photo number, original dimensions, measured value and configured reference
values. Known malformed-image decoder and OpenCV errors return REVIEW per photo;
unexpected runtime/resource failures remain ERROR from the backend runner.

Контракт с бэкендом: [image-quality-contract.md](../image-quality-contract.md).
