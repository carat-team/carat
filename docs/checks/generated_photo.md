# Generated photo check

Ported from Cogniflex (Taiga #108). Reads the photos.

`generated_photo` picks the faces model when YuNet finds a face (Cogniflex used an OpenCV Haar cascade, which OpenCV 5 no longer
has). Its models were measured in Cogniflex, not on Carat cards, so a signal is a reason for manual review.

| Status | Reason code | When |
|---|---|---|
| WARNING | `GENERATED_PHOTO_SIGNAL` | The first photo a Cogniflex ResNet18 classifies as generated |
| REVIEW | `GENERATED_PHOTO_INCONCLUSIVE` / `_UNSUPPORTED_PHOTO` | No signal; or a photo that cannot be decoded or is above 12 MP |
