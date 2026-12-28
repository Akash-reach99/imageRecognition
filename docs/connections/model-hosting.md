# Local models and future AI hosting

[All connections](README.md) · **Local processing implemented. Hosted model service pending.**

Opening the app on a phone moves the browser work to the phone. Python still runs on the computer serving Flask.

| Feature | Execution location | Requirement |
| --- | --- | --- |
| Read text | Browser, followed by Flask validation and storage | Bundled Tesseract.js assets, no OCR API key |
| Object boxes | Flask host | `weights/yolov8l.pt` |
| Segmentation | Flask host | `weights/yolov8l-seg.pt` |
| Background removal | Flask host | Python dependencies and the removal model, which may download on first use |

## Verify on the laptop

1. Complete [local setup](local.md), then place trusted [weight files](../../weights/README.md) in the project. Git ignores these binaries.
2. Open **Analyze → Read text → Try sample**. Check the text and line boxes. The app submits the scan and results to Flask for history. AI OCR remains disabled.
3. Try detection and segmentation separately on a non-sensitive test photo. Check for object boxes and mask output. The first use loads each model. Missing files or memory pressure can prevent one task from loading independently of the other.
4. In **Edit**, remove a background from a sample and check the downloaded result. Review [Cloudinary behavior](cloudinary.md) before testing uploads.

## What remains before publishing

Choose a backend that can run these dependencies within budget, or design a separate model service. Measure package size, RAM, startup time and inference time on the candidate host. Supply private model files and writable paths. Test access controls and cleanup using synthetic images. A remote model endpoint has not been configured.

[Model loader](../../app/services/vision.py) · [Browser OCR](../../static/js/local-ocr.js) · [Analyzer](../../app/routes/analysis.py)
