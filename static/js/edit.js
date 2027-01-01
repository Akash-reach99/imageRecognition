(() => {
    const get = id => document.getElementById(id);
    const start = get('editor-start');
    const editor = get('editor-workbench');
    const canvas = get('photo-canvas');
    const zoom = get('edit-zoom');
    const width = get('output-width');
    const height = get('output-height');
    const shapes = [...editor.querySelectorAll('[data-ratio]')];
    const swatches = [...editor.querySelectorAll('[data-fill]')];
    const custom = get('custom-fill');
    const remove = get('remove-bg');
    const download = get('download-edited-btn');
    const error = get('error-message');
    const split = get('split');
    const prompt = get('ai-prompt');
    const submit = get('ai-submit');
    const preview = get('ai-preview');
    const status = get('ai-status');
    const form = get('ai-form');
    const clamp = (value, max) => Math.max(0, Math.min(max, value));
    let file, source, cutout, fill, shape, frame, drag;
    let original, proposal;
    const maxPixels = 16_000_000;
    const maxEdge = 8192;

    split.oninput = () => {
        split.parentElement.style.setProperty('--split', split.value + '%');
        split.parentElement.toggleAttribute('data-endpoint', ['0','100'].includes(split.value));
        split.setAttribute('aria-valuetext', split.value + '% original');
    };
    split.oninput();

    function message(text = '') {
        error.hidden = !text;
        error.textContent = text;
    }

    // Preview and PNG use the same source rectangle, expressed in original pixels.
    function paint(target) {
        const ctx = target.getContext('2d');
        const image = fill === null ? source : cutout;
        const sx = image.naturalWidth / source.naturalWidth;
        const sy = image.naturalHeight / source.naturalHeight;
        ctx.clearRect(0, 0, target.width, target.height);
        if (fill) {
            ctx.fillStyle = fill;
            ctx.fillRect(0, 0, target.width, target.height);
        }
        ctx.imageSmoothingQuality = 'high';
        ctx.drawImage(image, frame.x * sx, frame.y * sy, frame.w * sx, frame.h * sy,
            0, 0, target.width, target.height);
    }

    function move(x, y) {
        frame.x = clamp(x, source.naturalWidth - frame.w);
        frame.y = clamp(y, source.naturalHeight - frame.h);
        paint(canvas);
    }

    function reframe() {
        const cx = frame ? frame.x + frame.w / 2 : source.naturalWidth / 2;
        const cy = frame ? frame.y + frame.h / 2 : source.naturalHeight / 2;
        const w = Math.min(source.naturalWidth, source.naturalHeight * shape) * 100 / zoom.value;
        frame = {w, h: w / shape};
        const scale = Math.min(1, 1440 / Math.max(frame.w, frame.h));
        canvas.width = Math.max(1, Math.round(frame.w * scale));
        canvas.height = Math.max(1, Math.round(frame.h * scale));
        const canMove = frame.w < source.naturalWidth - .01 || frame.h < source.naturalHeight - .01;
        canvas.classList.toggle('movable', canMove);
        get('move-hint').textContent = canMove ? 'Drag or use arrow keys to reframe.' : 'Pick a crop or zoom in to reframe.';
        zoom.nextElementSibling.value = zoom.value + '%';
        move(cx - frame.w / 2, cy - frame.h / 2);
    }

    function updateSize(changed) {
        if (changed.valueAsNumber > 0) {
            const other = changed === width ? height : width;
            other.value = Math.max(1, Math.round(changed.valueAsNumber * (changed === width ? 1 / shape : shape)));
        }
        const w = width.valueAsNumber, h = height.valueAsNumber;
        const valid = width.validity.valid && height.validity.valid && w * h <= maxPixels;
        get('output-info').textContent = valid ? w + ' × ' + h + ' px' : 'Check dimensions';
        download.disabled = !valid;
        message(valid ? '' : 'Use whole pixels, up to 8,192 per side and 16 megapixels total.');
    }

    function crop(button) {
        shapes.forEach(item => item.setAttribute('aria-pressed', item === button));
        const [x, y] = button.dataset.ratio.split(':').map(Number);
        shape = y ? x / y : source.naturalWidth / source.naturalHeight;
        zoom.value = 100;
        frame = null;
        reframe();
        const scale = Math.min(1, maxEdge / Math.max(frame.w, frame.h),
            Math.sqrt(maxPixels / (frame.w * frame.h)));
        const longer = frame.w >= frame.h ? width : height;
        longer.value = Math.max(1, Math.floor(Math.max(frame.w, frame.h) * scale + 1e-6));
        updateSize(longer);
        if (download.disabled && longer.valueAsNumber > 1) {
            longer.stepDown();
            updateSize(longer);
        }
    }
    for (const input of [width, height]) {
        input.max = maxEdge;
        input.oninput = () => updateSize(input);
    }
    for (const button of shapes) button.onclick = () => crop(button);
    zoom.oninput = reframe;
    canvas.onpointerdown = event => {
        if (!event.isPrimary || !canvas.classList.contains('movable')) return;
        canvas.setPointerCapture(event.pointerId);
        drag = {x:event.clientX, y:event.clientY, left:frame.x, top:frame.y};
    };
    canvas.onpointermove = event => {
        if (!drag || !canvas.hasPointerCapture(event.pointerId)) return;
        move(drag.left - (event.clientX - drag.x) * frame.w / canvas.clientWidth,
             drag.top - (event.clientY - drag.y) * frame.h / canvas.clientHeight);
    };
    canvas.onlostpointercapture = () => { drag = null; };
    canvas.onkeydown = event => {
        const steps = {ArrowLeft:[-1,0], ArrowRight:[1,0], ArrowUp:[0,-1], ArrowDown:[0,1]};
        if (!Object.hasOwn(steps, event.key)) return;
        event.preventDefault();
        const [dx,dy] = steps[event.key];
        const step = event.shiftKey ? 1 : Math.max(1, Math.round(frame.w / 50));
        move(frame.x + dx * step, frame.y + dy * step);
    };

    // null keeps the original background, an empty string keeps cutout transparency.
    function background(color) {
        fill = color;
        remove.hidden = color !== null;
        get('background-options').hidden = color === null;
        get('bg-status').textContent = color === null
            ? (cutout ? 'Reuse your cutout without another upload.' : 'Sends the current source photo to the app server for a cutout.')
            : (color ? 'PNG background · ' + color.toUpperCase() : 'Transparent PNG · Choose a color to fill it.');
        swatches.forEach(button => button.setAttribute('aria-pressed', button.dataset.fill === color));
        custom.parentElement.classList.toggle('selected', !!color && !swatches.some(b => b.dataset.fill === color));
        paint(canvas);
    }
    for (const button of swatches) button.onclick = () => background(button.dataset.fill);
    custom.oninput = () => background(custom.value);
    get('restore-bg').onclick = () => background(null);

    remove.onclick = async () => {
        if (cutout) return background('');
        editor.inert = true;
        get('bg-status').textContent = 'Removing background…';
        try {
            const body = new FormData();
            body.append('file', file);
            const response = await fetch('/edit/remove-bg', {method:'POST', body, redirect:'error'});
            const data = await response.json();
            if (!response.ok || !data.processed_image_url) throw Error();
            const image = new Image();
            image.src = data.processed_image_url;
            await image.decode();
            cutout = image;
            background('');
        } catch {
            get('bg-status').textContent = 'Background removal failed. Try again or keep the original.';
        } finally {
            editor.inert = false;
        }
    };

    function chooseMode(ai) {
        get('ai-mode').setAttribute('aria-pressed', ai);
        get('adjust-mode').setAttribute('aria-pressed', !ai);
        get('adjust-tools').hidden = ai;
        get('ai-tools').hidden = !ai;
        message(!ai && download.disabled ? 'Check your export dimensions.' : '');
        status.textContent = '';
    }
    get('adjust-mode').onclick = () => chooseMode(false);
    get('ai-mode').onclick = () => chooseMode(true);
    prompt.oninput = () => { submit.disabled = !prompt.value.trim(); };
    for (const idea of form.querySelectorAll('[data-idea]')) {
        idea.onclick = () => {
            prompt.value = idea.dataset.idea;
            prompt.oninput();
            prompt.focus();
        };
    }

    function compare(after) {
        canvas.hidden = after;
        preview.hidden = !after;
        get('ai-before').setAttribute('aria-pressed', !after);
        get('ai-after').setAttribute('aria-pressed', after);
        get('preview-heading').textContent = after ? 'AI preview' : (proposal ? 'Before' : 'Preview');
    }
    function review(active) {
        form.hidden = active;
        get('editing-modes').hidden = active;
        get('ai-review').hidden = !active;
        get('ai-comparison').hidden = !active;
        get('move-hint').parentElement.hidden = active;
        canvas.inert = active;
        compare(active);
    }
    function clearProposal() {
        if (proposal) URL.revokeObjectURL(proposal.url);
        proposal = null;
        preview.removeAttribute('src');
        status.textContent = '';
        review(false);
    }
    get('ai-before').onclick = () => compare(false);
    get('ai-after').onclick = () => compare(true);
    get('ai-discard').onclick = () => {
        clearProposal();
        prompt.focus();
    };
    get('ai-apply').onclick = () => {
        source = proposal.image;
        file = new File([proposal.blob], 'ai-edit.png', {type:'image/png'});
        cutout = null;
        reset();
        get('preview-heading').focus({preventScroll:true});
    };
    form.onsubmit = async event => {
        event.preventDefault();
        if (submit.disabled || proposal) return;
        message();
        editor.inert = true;
        submit.disabled = true;
        status.textContent = 'Editing with Cloudflare… This may take a minute.';
        const input = document.createElement('canvas');
        try {
            // Render only the visible crop, without the original filename or photo metadata.
            const scale = Math.min(1, 496 / Math.max(frame.w, frame.h));
            input.width = Math.max(1, Math.round(frame.w * scale));
            input.height = Math.max(1, Math.round(frame.h * scale));
            paint(input);
            const ctx = input.getContext('2d');
            ctx.globalCompositeOperation = 'destination-over';
            ctx.fillStyle = 'white';
            ctx.fillRect(0, 0, input.width, input.height);
            const image = await new Promise(resolve => input.toBlob(resolve, 'image/png'));
            if (!image) throw Error();
            const body = new FormData();
            body.append('file', image, 'preview.png');
            body.append('prompt', prompt.value.trim());
            const response = await fetch('/edit/ai', {method:'POST', body, redirect:'error'});
            if (!response.ok) {
                const data = await response.json();
                status.textContent = '';
                message(data.error || 'Could not edit the photo. Try again.');
                return;
            }
            const blob = await response.blob();
            const url = URL.createObjectURL(blob);
            proposal = {blob, url, image:new Image()};
            proposal.image.src = preview.src = url;
            await Promise.all([proposal.image.decode(), preview.decode()]);
            review(true);
            status.textContent = preview.naturalWidth + ' × ' + preview.naturalHeight + ' px · Download after applying to save a copy.';
        } catch {
            clearProposal();
            message('Could not preview the edit. Your photo is unchanged. Check your connection and try again.');
        } finally {
            editor.inert = false;
            prompt.oninput();
            if (proposal) {
                get('ai-after').focus({preventScroll:true});
                editor.scrollIntoView({block:'start'});
            }
        }
    };

    function reset() {
        clearProposal();
        prompt.value = '';
        prompt.oninput();
        chooseMode(false);
        fill = null;
        crop(shapes[0]);
        background(null);
    }
    get('reset-photo').onclick = () => {
        if (source !== original.image) {
            source = original.image;
            file = original.file;
            cutout = null;
        }
        reset();
    };
    const picker = attachPhotoPicker(async (selected, url) => {
        start.inert = true;
        get('open-error').hidden = true;
        try {
            const image = new Image();
            image.src = url;
            await image.decode();
            source = image;
            file = selected;
            original = {image, file};
            cutout = null;
            reset();
            editor.hidden = false;
            start.hidden = true;
            get('preview-heading').focus({preventScroll:true});
            editor.scrollIntoView({block:'start'});
        } catch {
            picker.clear();
            get('open-error').hidden = false;
            get('open-error').textContent = 'Could not open this image. Try another photo.';
        } finally {
            start.inert = false;
        }
    }, start);
    get('editor-panel').addEventListener('open-photo', event => {
        if (editor.inert || start.inert) return;
        if (!editor.hidden && !confirm('Replace your current editor work? Download it first if you want to keep it.')) return;
        if (!editor.hidden) get('start-over-edit-btn').click();
        get('editor-tab').click();
        picker.select(event.detail);
    });
    get('start-over-edit-btn').onclick = () => {
        picker.clear();
        clearProposal();
        original = file = source = cutout = frame = null;
        canvas.width = canvas.height = 1;
        editor.hidden = true;
        start.hidden = false;
        start.querySelector('.photo-target').focus();
    };

    download.onclick = async () => {
        const output = document.createElement('canvas');
        editor.inert = true;
        message();
        try {
            output.width = width.valueAsNumber;
            output.height = height.valueAsNumber;
            paint(output);
            const png = await new Promise(resolve => output.toBlob(resolve, 'image/png'));
            if (!png) throw Error();
            const link = document.createElement('a');
            link.href = URL.createObjectURL(png);
            link.download = file.name.replace(/\.[^.]+$/, '') + '-edited.png';
            link.click();
            setTimeout(() => URL.revokeObjectURL(link.href), 30000);
        } catch {
            message('Could not export the PNG. Try a smaller size.');
        } finally {
            output.width = output.height = 1;
            editor.inert = false;
        }
    };
})();
