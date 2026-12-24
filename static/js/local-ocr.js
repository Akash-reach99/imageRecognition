// Local English OCR. Clean documents use one pass.
import Tesseract from '../vendor/tesseract/tesseract.esm.min.js';

import {assess, cleanScan} from './ocr-layout.js';

const assets = new URL('../vendor/tesseract/', import.meta.url).href;
const {createWorker, OEM, PSM} = Tesseract;

function prepare(bitmap, mode) {
    const enhance = mode !== "original";
    const canvas = document.createElement('canvas');
    const limit = enhance ? 2100 : 3200;
    const scale = Math.min(1, limit / Math.max(bitmap.width, bitmap.height));
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const ctx = canvas.getContext('2d', {willReadFrequently:enhance});
    ctx.fillStyle = 'white';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    if (enhance) {
        const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height);
        const data = pixels.data;
        for (let i = 0; i < data.length; i += 4) {
            const gray = data[i] * .3 + data[i + 1] * .6 + data[i + 2] * .1;
            const r = data[i], g = data[i+1], b = data[i+2];
            let value = (gray - 136) * 2.3 + 140;
            if (mode === 'light') value = Math.min(r,g,b) > 120 ? 0 : 255;
            if (mode === 'bright') value = Math.max(r,g,b) > 150 ? 0 : 255;
            if (mode === 'color') {
                const peak = Math.max(r,g,b);
                const middle = r+g+b - peak - Math.min(r,g,b);
                value = peak - middle > 100 ? 0 : 255;
            }
            data[i] = data[i + 1] = data[i + 2] = value;
        }
        ctx.putImageData(pixels, 0, 0);
    }
    return canvas;
}

function colorful(bitmap) {
    const small = document.createElement('canvas');
    small.width = small.height = 48;
    const ctx = small.getContext('2d');
    ctx.drawImage(bitmap, 0, 0, 48, 48);
    const pixels = ctx.getImageData(0, 0, 48, 48).data;
    let colored = 0;
    for (let i=0; i<pixels.length; i+=4) {
        const r=pixels[i], g=pixels[i+1], b=pixels[i+2];
        if (Math.max(r,g,b) - Math.min(r,g,b) > 60) colored++;
    }
    return colored > 48 * 48 * .06;
}

export async function readText(file, progress) {
    const started = performance.now();
    const bitmap = await createImageBitmap(file);
    const size = [bitmap.width, bitmap.height];
    let worker, timer, stage = 'Reading text';
    async function scan(mode) {
        const canvas = prepare(bitmap, mode);
        try {
            await worker.setParameters({tessedit_pageseg_mode:mode === 'contrast' ? PSM.AUTO : PSM.SPARSE_TEXT});
            const {data} = await worker.recognize(canvas, {}, {text:true, blocks:true});
            return assess(data, canvas, bitmap);
        } finally {
            canvas.width = canvas.height = 1;
        }
    }
    try {
        // The library reports language initialization failures through errorHandler.
        worker = await new Promise((resolve, reject) => {
            let expired = false;
            timer = setTimeout(() => {
                expired = true;
                reject(Error('Local worker timed out'));
            }, 60000);
            createWorker('eng', OEM.LSTM_ONLY, {
                workerPath:assets + 'worker.min.js', workerBlobURL:false,
                corePath:assets, langPath:assets,
                logger: ({status, progress:value}) => {
                    if (status === 'recognizing text') progress(Math.round(value * 100), stage);
                },
                errorHandler: reject
            }).then(instance => expired ? instance.terminate() : resolve(instance), reject);
        });
        clearTimeout(timer);
        const first = await scan('original');
        const passes = [first];
        const poster = first.cluttered && colorful(bitmap);
        const modes = poster ? ['light','bright','color'] : first.noisy || !first.rows.length ? ['contrast'] : [];
        for (const mode of modes) {
            stage = poster ? 'Separating text from artwork (' + passes.length + '/3)' : 'Checking contrast';
            progress(0, stage);
            try {
                passes.push(await scan(mode));
            } catch {
                if (!first.rows.length) throw Error('Local retry failed');
                break;
            }
        }
        return {size, ...cleanScan(passes, poster), retried:passes.length > 1,
            elapsed_ms:Math.round(performance.now() - started)};
    } finally {
        clearTimeout(timer);
        bitmap.close();
        await worker?.terminate();
    }
}

let labelObserver;
export function renderTextResults(ocr, url) {
    const get = id => document.getElementById(id);
    const overlay = get('ocr-overlay');
    const list = get('ocr-detections-list');
    const controls = [...document.querySelectorAll('[data-ocr-mode]')];
    const svg = 'http://www.w3.org/2000/svg';
    const lines = ocr.lines;
    const words = lines.reduce((n, line) => n + line.words.length, 0);
    const rows = [];
    const groups = [];
    const labels = get('ocr-labels');
    const captions = get('ocr-captions');
    const regions = [];
    labels.setAttribute('aria-pressed', 'true');
    labels.onclick = () => {
        labels.setAttribute('aria-pressed', labels.getAttribute('aria-pressed') !== 'true');
        placeLabels();
    };
    // Labels use screen pixels so their type stays legible on a small phone.
    function placeLabels() {
        captions.replaceChildren();
        const width = overlay.clientWidth, height = overlay.clientHeight;
        if (!width || !height || labels.getAttribute('aria-pressed') !== 'true') return;
        const bounds = regions.map(({box}) => box.map((v,i) => v * (i%2 ? height : width) / ocr.size[i%2]));
        const used = [];
        const fragment = document.createDocumentFragment();
        const ctx = document.createElement('canvas').getContext('2d');
        ctx.font = '600 11px Arial';
        for (const [i, {text,index}] of regions.entries()) {
            if (regions.length > 80 && index !== active) continue;
            const [left,top,right,bottom] = bounds[i];
            const w = Math.min(Math.ceil(ctx.measureText(text.slice(0,60)).width)+11, width*.6, 220);
            const x = Math.min(left, width-w);
            const slots = [[x,top-18],[right+3,top],[x,bottom+2],[left-w-3,top]];
            const clear = ([a,b]) => a>=0 && a+w<=width+1 && b>=-18 && b+17<=height+1 &&
                !bounds.some(([l,t,r,d]) => a<r && a+w>l && b<d && b+16>t) &&
                !used.some(([l,t,r,d]) => a<r && a+w>l && b<d && b+16>t);
            const slot = slots.find(clear) || (index === active ? slots[0] : null);
            if (!slot) continue;
            const [a,b] = slot;
            const tag = document.createElement('span');
            tag.textContent = text;
            tag.classList.toggle('selected',index===active);
            tag.style.cssText = 'left:'+a+'px;top:'+b+'px;width:'+w+'px';
            fragment.append(tag);
            used.push([a,b,a+w,b+17]);
        }
        captions.append(fragment);
    }
    labelObserver?.disconnect();
    labelObserver = new ResizeObserver(placeLabels);
    labelObserver.observe(overlay);
    let active = -1;
    get('ocr-photo').src = url;
    get('ocr-stats').textContent = [
        lines.length + (lines.length === 1 ? ' line' : ' lines'),
        words + (words === 1 ? ' word' : ' words'), ocr.time_taken + ' s', 'On device'
    ].join(' · ');
    const card = get('ocr-results');
    const expand = get('ocr-expand');
    function resize(large) {
        card.classList.toggle('large-photo',large);
        const label = large ? 'Fit photo' : 'Enlarge photo';
        expand.title = label;
        expand.setAttribute('aria-label', label);
        expand.querySelector('i').className = large ? 'fa-solid fa-compress' : 'fa-solid fa-expand';
    }
    resize(false);
    expand.onclick = () => resize(!card.classList.contains('large-photo'));
    const draft = get('ocr-draft');
    const edit = get('ocr-edit');
    const copy = get('ocr-copy-all');
    const save = get('ocr-save');
    const review = get('ocr-review');
    const fragments = get('ocr-fragments');
    draft.value = ocr.extracted_text;
    function updateDraft() {
        copy.disabled = save.disabled = !draft.value.trim();
        copy.dataset.clipboardText = draft.value;
        copy.lastChild.textContent = draft.value === ocr.extracted_text ? ' Copy text' : ' Copy edits';
    }
    function editing(enabled) {
        get('ocr-edit-panel').hidden = !enabled;
        list.hidden = enabled;
        get('ocr-help').hidden = enabled;
        edit.textContent = enabled ? 'Back to lines' : 'Edit text';
        if (enabled) draft.focus({preventScroll:true});
    }
    draft.oninput = updateDraft;
    edit.onclick = () => editing(get('ocr-edit-panel').hidden);
    save.onclick = () => {
        const link = document.createElement('a');
        link.download = 'extracted-text.txt';
        link.href = URL.createObjectURL(new Blob([draft.value],{type:'text/plain;charset=utf-8'}));
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href),30000);
    };
    review.open = false;
    review.hidden = !ocr.review?.length;
    fragments.replaceChildren();
    for (const text of ocr.review || []) {
        const add = document.createElement('button');
        add.type = 'button';
        add.textContent = text;
        add.onclick = () => {
            draft.value += (draft.value ? '\n' : '') + text;
            add.disabled = true;
            updateDraft();
            editing(true);
            draft.setSelectionRange(draft.value.length, draft.value.length);
        };
        fragments.append(add);
    }
    updateDraft();
    editing(false);
    get('ocr-help').textContent = !lines.length
        ? 'No clear English text found. Crop around the words and rescan.'
        : 'Select a line to find it in the photo.';
    get('ocr-download').hidden = !ocr.annotated_image_url;
    get('ocr-download').href = ocr.annotated_image_url || '';
    overlay.setAttribute('viewBox', '0 0 ' + ocr.size.join(' '));
    list.replaceChildren();

    function highlight(index) {
        if (active !== -1) {
            rows[active].setAttribute('aria-pressed', 'false');
            groups[active]?.classList.remove('selected');
        }
        active = index;
        if (active !== -1) {
            rows[active].setAttribute('aria-pressed', 'true');
            groups[active].classList.add('selected');
        }
        placeLabels();
    }

    function draw(mode) {
        highlight(-1);
        overlay.replaceChildren();
        groups.length = 0;
        regions.length = 0;
        captions.replaceChildren();
        labels.disabled = mode === 'off';
        controls.forEach(btn => btn.setAttribute('aria-pressed', btn.dataset.ocrMode === mode));
        if (mode === 'off') return;
        lines.forEach((line, index) => {
            const group = document.createElementNS(svg, 'g');
            const items = mode === 'words' ? line.words : [line];
            for (const {box:[left,top,right,bottom],text} of items) {
                regions.push({box:[left,top,right,bottom],text,index});
                const rect = document.createElementNS(svg, 'rect');
                rect.setAttribute('x', left);
                rect.setAttribute('y', top);
                rect.setAttribute('width', right - left);
                rect.setAttribute('height', bottom - top);
                const title = document.createElementNS(svg, 'title');
                title.textContent = text;
                rect.append(title);
                group.append(rect);
            }
            group.onclick = () => {
                editing(false);
                highlight(index);
                rows[index].scrollIntoView({block:'nearest'});
            };
            overlay.append(group);
            groups.push(group);
        });
        placeLabels();
    }
    for (const button of controls) {
        button.disabled = button.dataset.ocrMode === 'words' ? !words : !lines.length;
        button.onclick = () => draw(button.dataset.ocrMode);
    }
    lines.forEach(({text}, index) => {
        const row = document.createElement('div');
        const line = document.createElement('button');
        line.type = 'button';
        line.textContent = text;
        line.setAttribute('aria-pressed', 'false');
        line.onclick = () => {
            if (!groups.length) draw('lines');
            highlight(index === active ? -1 : index);
            if (active !== -1 && matchMedia('(max-width:800px)').matches) overlay.scrollIntoView({block:'nearest'});
        };
        const copy = document.createElement('button');
        copy.type = 'button';
        copy.className = 'ocr-copy';
        copy.dataset.clipboardText = text;
        copy.setAttribute('aria-label', 'Copy line ' + (index + 1));
        copy.innerHTML = '<i class="fa-regular fa-copy"></i>';
        rows.push(line);
        row.append(line, copy);
        list.append(row);
    });
    draw(lines.length ? 'lines' : 'off');
}
