# Running image models on a server

[All connections](README.md) · **Local benchmark complete. No server provisioned.**

Opening the app on a phone moves the browser work to the phone. Python still runs on the computer serving Flask.

| Feature | Execution location | Requirement |
| --- | --- | --- |
| Read text | Browser, followed by Flask validation and storage | Bundled Tesseract.js assets, no OCR API key |
| Object boxes | Flask host | `weights/yolov8l.pt` |
| Segmentation | Flask host | `weights/yolov8l-seg.pt` |
| Background removal | Flask host | `rembg` and its default `u2net.onnx` file, which may download on first use |

## Recommended setup for a small demo

Check the existing server first. If it can run Python with native libraries and keep a private disk mounted, try **one Flask worker, two CPU cores and at least 4 GiB of RAM**. This is a starting estimate for one request at a time. Test the largest allowed images and simultaneous requests before increasing concurrency. Each worker loads its own models.

If another host is needed, try **Oracle Cloud Always Free A1** in the home region. Run Flask, detection, segmentation and background removal together. This keeps inference on the app server and avoids another image transfer. Use [Supabase](supabase.md) for accounts and history, [Cloudinary](cloudinary.md) for supported non-OCR photos and a separate [private disk](ocr-storage.md) for scans. No separate inference API key is needed for these three models.

## What the local test measured

On 29 December 2026, one Windows process used two logical CPUs, CPU-only PyTorch and the bundled 1536 × 1024 [car photo](../../static/showcase/alpine-drive.jpg). The test called the app's model helpers in table order with cached weights. It made four calls per tool. Repeat time is the median of calls 2–4.

| Tool | First call | Repeat | Process peak so far |
| --- | ---: | ---: | ---: |
| Object detection | 8.18 s | 1.15 s | 638 MiB |
| Segmentation | 2.06 s | 1.69 s | 904 MiB |
| Background removal | 12.17 s | 2.46 s | 1,530 MiB |

Flask imports took another 2.65 s. Segmentation benefited from the detection libraries already being loaded. Both YOLO tasks found one box, segmentation returned a mask and background removal returned an RGBA image at the original size. These measurements exclude uploads, model downloads, history writes and network delays. Server hardware, input sizes and workload will change the results.

Only the two active YOLO weights and U²-Net are needed for this test, about 340 MiB combined. Installed files for the 23 direct dependencies occupied about 1,351 MiB on Windows, excluding bytecode and indirect dependencies. Measure the Linux deployment separately.

## Free hosting comparison

Checked 29 December 2026. Recheck the selected region, remaining quota and estimated price in the provider console before creating resources.

| Host | Fit for this version |
| --- | --- |
| [Oracle Cloud A1](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) | The published allowance covers one Arm VM with 2 OCPUs and 12 GB RAM. Boot and block volumes share 200 GB. Home-region capacity may be unavailable and idle instances can be reclaimed. [Registration](https://www.oracle.com/cloud/free/faq/) requires a supported card. Keep independent backups. |
| [Google Cloud Run](https://cloud.google.com/run/pricing) | Useful for occasional requests. Request-based pricing includes monthly allowances equivalent to 180,000 vCPU-seconds and 360,000 GiB-seconds at the reference rates. Usage beyond the allowance can cost money. A [mounted bucket](https://cloud.google.com/run/docs/configuring/services/cloud-storage-volume-mounts) needs separate pricing and file-operation tests. |
| [Vercel Hobby](https://vercel.com/docs/functions/limitations) | 2 GB memory and a 4.5 MB request limit leave little room for this workload. The app accepts up to 32 MiB by default. Larger function bundles alone do not solve upload size or durable scan storage. |
| [Render Free](https://render.com/docs/free) | No persistent disk for scans. The free service also blocks the SMTP ports used for sign-in codes. |
| [Hugging Face Spaces](https://huggingface.co/docs/hub/spaces-overview) | Creating a new Docker Space requires a paid plan. Eligible free accounts can use [ZeroGPU](https://huggingface.co/docs/hub/spaces-zerogpu) with Gradio. That would require a separate integration for this Flask app. |

## Checks before choosing A1

1. Confirm the VM and disk are covered by the account's Always Free allowance. A 50 GB boot volume plus a 50 GB private data volume would use 100 GB if no other disks are allocated. Skip paid upgrades and trial-only resources for a zero-cost demo.
2. Test a clean Linux Arm64 environment with Python 3.12. A [PyPI metadata](https://docs.pypi.org/api/json/) check found matching wheel tags for all 23 direct pins in [requirements.txt](../../requirements.txt). This does not prove that the full dependency tree installs or native libraries load. Test those on the host.
3. Prepare the two trusted [YOLO weights](../../weights/README.md) and the background model before accepting requests. Git excludes the model binaries. Keep private settings outside the repository. Check database TLS, email delivery and the private scan mount from the host.
4. Use a production web server with HTTPS. On a private preview repeat the three sample actions below, measure memory and latency, and test overlapping requests. Verify two-account access and deletion after a restart. Keep the laptop databases and media separate.

## Verify on the laptop

1. Complete [local setup](local.md), then place trusted [weight files](../../weights/README.md) in the project. Git ignores these binaries.
2. Open **Analyze → Read text → Try sample**. Check the text and line boxes. The app submits the scan and results to Flask for history. AI OCR remains disabled.
3. Try detection and segmentation separately on a non-sensitive test photo. Check for object boxes and mask output. The first use loads each model. Missing files or memory pressure can prevent one task from loading independently of the other.
4. In **Edit**, remove a background from a sample and check the downloaded result. Review [Cloudinary behavior](cloudinary.md) before testing uploads.

[Model loader](../../app/services/vision.py) · [Browser OCR](../../static/js/local-ocr.js) · [Analyzer](../../app/routes/analysis.py)
