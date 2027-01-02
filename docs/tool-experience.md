# Using the image tools

## Try it in a minute

1. Sign in. On a phone, tap **Tools**. On a computer, click the search icon or press **Ctrl+K**. **Cmd+K** also opens search when the browser forwards the shortcut.
2. Search for **rang** and open **Pick colors**. The palette starts with a bundled mountain photo.
3. Tap the orange swatch to locate the car in the photo. Choose **See theme** and switch between light and dark previews.
4. Open **Tools** again and search for **text nikalo** or **bg hatao**. On desktop, use the arrow keys and Enter to select a matching tool.

## From photo to website colors

1. Start with the sample or **Change photo**. You can also drop or paste an image. The striped bar shows the approximate share of each color, largest first.
2. Select a swatch to open **Color map**. The matching parts stay in color while other shades fade. On small screens, use the shortcuts below the map to compare shades. **Original** hides the overlay.
3. Choose **HEX**, **RGB** or **HSL**, then **Copy color** for the selected shade. Tapping the photo copies the exact pixel from the original, even with the map active. **Export palette** copies all shades as CSS, Tailwind or JSON.
4. Choose **See theme**. Try another accent or switch between **Light** and **Dark**. **Copy theme CSS** copies four custom properties for the background, text, accent and button text. The sample layout illustrates these colors. No website is published.

**How to read the percentages.** The browser samples a copy up to 512 pixels on its longest edge and skips pixels below half opacity. It groups similar colors in OKLab, with extra weight on hue and saturation differences. Each included sample belongs to one swatch. A red area covering three quarters of the visible pixels will show about 75% even if the image also contains transparent padding. Small details may be missed. **Refine on server** uploads the image for a second palette and recalculates coverage locally.

## Read text

1. Choose **Analyze → Read text → Try sample** to scan a sample assignment. The first scan loads the local English model. When a scan contains many uncertain fragments on a colorful image, the browser scans separate light and color layers. These extra passes take longer.
2. Select **Lines** or **Words** to see text boxes. **Labels** toggles the text at the top left of each box. Labels move or hide when space is tight. Select a line to highlight it and reveal its label. **Original** hides the overlay. **Save boxes** downloads a JPEG with line boxes and labels where space permits. Object detection uses YOLO and produces a separate image.
3. Use **Review uncertain text** to check omitted fragments, including short numbers and initials. Select a fragment to append it to your draft. **Edit text** lets you correct the text before copying or downloading a text file. These edits stay in the current view. History and PDF use the scan result.
4. If a logo or a heading is missing, **Crop & rescan** reads the selected area and saves it as a new history entry. For a fresh scan of a previous image, open **Recent** and choose the image again.

Recognition runs in the browser. The app saves the photo, text and box coordinates on its own server. A scan that includes OCR skips the automatic Cloudinary upload. OCR failures never trigger an external AI request. Other tasks selected alongside OCR, including **AI description** and **Auto tags**, still use their configured providers.

The previous AI OCR route is archived in `docs/archive/ai-ocr.py.txt` for reference. The application does not import it. The local model is English only. For dense documents, crop the image into smaller sections.

## Generate and edit

- On a phone, tap **Create**. Tap it again to return to the controls without reloading your draft. After generating, use **View last result** and **Back to settings** to move between the two sections.
- Open **Generate & Edit → From text**. Choose a sample and **Use prompt**, or write a description. **Try an idea** fills in an example locally. **Improve prompt** calls the configured text provider. Select a style and shape before improving your prompt. **Undo** restores your draft. Reapplying the same improvement reuses the last suggestion on this page.
- **Create variation** uses an AI description of your reference to generate a variation. Details can change. A style preset affects both the description and the new image.
- Pick **1**, **2** or **3** variations (default 1). Each runs separately and uses its own quota and History storage, including a copy of the reference. The app reuses the description when cached. **Stop after this image** skips remaining requests. Completed results stay available if a later request fails. Select a thumbnail to download, edit or open that result in History. Save any Quick edit changes before switching thumbnails.
- **AI edit** sends a resized copy and your instruction or style directly to Cloudflare Klein. Download the result to keep it. This mode skips History.
- **Open in photo editor** carries your result, including visible Quick edit changes, into the editor. **Crop or resize this photo** opens the original upload instead. Both transfers stay in your browser. Switch modes to return to a draft before refreshing or leaving the page.
- Read the summary above the submit button for the requested image count, optional AI tag requests and backup setting. It does not show a provider balance. To prevent a backup request, choose a specific provider.
- Auto tries Cloudflare FLUX.1 Schnell first. If it is unconfigured, times out, hits its quota or has a service outage, Auto can send the same prompt to Pollinations FLUX once. This may use Pollinations credits. A prompt rejection stops generation. The result and history record which provider generated the image and whether the backup was used.
- To keep generation on one provider, choose Cloudflare FLUX, Pollinations FLUX, Pollinations Z-Image Turbo or Hugging Face under Model. This works for both text and photo variations. Cloudflare returns a square, so portrait and landscape outputs are center-cropped. Pollinations receives the requested dimensions directly.
- Set `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` for Workers AI and `POLLINATIONS_API_KEY` for Pollinations in the server's local `.env`. Restart the server after changing credentials.
- Choose square (1024 x 1024), portrait (768 x 1024) or landscape (1024 x 768). The result shows the actual pixel dimensions returned. **Generate again** starts another request with the current controls.
- Under **More options**, give the result a name or enable AI tags. The default tags use local prompt keywords. The original generation is saved to History. **Quick edit** previews filters and a caption on your device. Tap the preview to move the caption and choose **Save PNG** to keep the changes.
- Open **Photo editor** and choose a photo or **Try sample**. Pick a crop shape, zoom in and drag the photo to reframe it. Arrow keys move the crop and Shift with an arrow key moves it one source pixel. Choosing another shape resets zoom, framing and export size.
- Set either width or height in pixels. The other dimension follows the crop ratio. The editor limits PNGs to 16 megapixels and 8,192 pixels per side to keep browser memory use manageable. Check the output dimensions before downloading. Animated images export as a still.
- **Remove background** sends the current source to the app server. Choose transparent, a preset or a custom color. **Restore original background** keeps the crop. **Reset edits** restores the initial photo, framing and background. **Download PNG** saves the current edit to your device.
- **AI Edit** uses the visible crop. Describe a change, then choose **Preview AI edit**. Compare **Before** and **After**. **Discard** keeps your earlier work and prompt. **Use edit** starts a new crop at the result's resolution. Return to **Adjust** to resize and download the PNG.

## Where the photo goes

| Action | What happens |
| --- | --- |
| Browse, drop or paste | The photo editor holds the selected file in memory. Cropping, resizing, background colors and downloading happen on the device. |
| Camera | A touch device can offer its camera through the browser's image picker. Available options depend on the device and browser. |
| Recent | Loads up to four analyzed or generated photos from the signed-in account through protected image routes. A missing file can appear as unavailable. |
| Instant palette | The browser samples a smaller copy, groups similar colors and shows up to ten distinct shades. Tap the picture to sample the original image. No upload is needed for a local photo. |
| Refine on server | Uploads the file to the app for a separate clustering pass. The app keeps no copy. |
| Preview AI edit | Sends the prompt and a reduced preview to [Cloudflare](connections/cloudflare.md). No automatic backup provider or history entry. |
| Get name | Sends the chosen hex code for AI naming. |
| Analyze photo | Uploads to the app and saves analysis history. Cloud storage may be enabled for tasks without OCR. Descriptions, automatic tags and follow-up questions can also send the image to an external provider. **File info** and **Objects** run on the app server without an external AI request. |
| Change tasks | Keeps the current photo selected. Submitting again starts a new analysis and can create another history entry. |
| Remove background | The server uses its local model and saves the transparent cutout in private processed storage. Reusing that cutout in the open editor avoids another upload. |
| Generate | Prompt starters fill in editable text. Creating an image or requesting an AI prompt calls a provider. Creating a variation shares the reference photo with a provider. |

If clipboard access is blocked, the palette shows a text box for manual copying. Browser downloads, camera capture and clipboard permissions should be checked on the target phone.

## Design references and validation

[Adobe Express](https://www.adobe.com/learn/express/web/remove-background) demonstrates a direct background removal action. [Canva Colors](https://www.canva.com/colors/color-palette-generator/) starts a palette from a single photo. These examples informed the task shortcuts and instant preview. [Android accessibility guidance](https://support.google.com/accessibility/android/answer/7101858?hl=en) informed the size and spacing of the touch controls.

The references suggest design patterns. To check user preference, ask a first-time reviewer to extract text, copy a color and download a cutout without coaching. Record which labels they misunderstand, whether they know when an upload happens and where they need help.

Run `python -m scripts.preview_ui --screens --layout-only` in the project environment for local Edge checks with temporary data. The script simulates image generation and the touch cutout response. Omit `--layout-only` to also test the local background model. Screenshots stay under `instance/`.

For palette checks alone, run `python -m scripts.preview_ui --palette-only --screens`. It exercises desktop and emulated touch controls, transparent inputs, coverage, theme CSS, local privacy and optional server refinement. Run `node --test tests/palette-engine.test.js` to check color assignment and contrast without a browser.
