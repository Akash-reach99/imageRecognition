# Browser dependencies

Selected distribution files from npm, with the license for each package in its directory.
No build step is required.

| Package | Version |
| --- | --- |
| @picocss/pico | 1.5.13 |
| @fortawesome/fontawesome-free | 6.7.2 |
| marked | 12.0.2 |
| clipboard | 2.0.11 |
| chart.js | 4.4.9 |
| cropperjs | 1.5.13 |
| tesseract.js | 6.0.1 |
| tesseract.js-core | 6.1.2 |
| @tesseract.js-data/eng | 1.0.0 |

The local OCR worker, English language data, and SIMD and non-SIMD LSTM builds were copied from SnapTask. They load on first use from `static/vendor/tesseract/`. The application has no runtime dependency on the SnapTask checkout or a CDN.
