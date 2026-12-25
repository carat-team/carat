# Generated photo check

Ported from Cogniflex (Taiga #108). Reads the photos.

`generated_photo` runs the Cogniflex [Sepia Image Lite](https://huggingface.co/cogniflex/sepia-image-lite) classifier
(PE-Core ViT-S/16, timm, `ml` extra). Each photo is squashed to 224x224 without a crop and normalized as in the model's
timm transform; `config.json` of the model turns the logit into a probability.

That probability is calibrated for an even mix of real and AI images. Card photos are almost all real, so the check uses
0.88 instead of 0.5. On the per-image scores of the [benchmark](https://huggingface.co/datasets/cogniflex/sepia-image-bench)
(`norm` view) it flags 2.5% of real images and 4.8% of Unsplash stock photos and catches 70% of AI images; 0.5 would flag
16% of real ones. The model was not measured on Carat cards, and stock and studio photos are its most common false
positives, so a signal is a reason for manual review.

| Status | Reason code | When |
|---|---|---|
| WARNING | `GENERATED_PHOTO_SIGNAL` | The first photo with a probability of at least 0.88 |
| REVIEW | `GENERATED_PHOTO_INCONCLUSIVE` / `_UNSUPPORTED_PHOTO` | No signal; or a photo that cannot be decoded or is above 12 MP |
| NOT_CHECKED | `GENERATED_PHOTO_NO_PHOTOS` / `_WEIGHTS_MISSING` | No photos, or `weights/sepia-image-lite/` is not downloaded |
