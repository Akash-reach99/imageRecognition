(() => {
    const find = selector => document.querySelector(selector);
    const preview = find('#image-preview');
    const submit = find('#palette-submit-btn');
    const status = find('.palette-status');
    const feedback = find('.copy-status');
    const manual = find('#manual-copy');
    const lookup = find('#color-name-input');
    const nameButton = find('#color-name-btn');
    const nameResult = find('#color-name-result');
    const swatches = find('#palette-container');
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d', {willReadFrequently:true});
    let currentFile, colors = [], format = 'HEX';

    function hex(rgb) {
        return '#' + rgb.map(value => Math.round(value).toString(16).padStart(2,'0')).join('').toUpperCase();
    }

    // Downsample once, then group similar pixels into 4-bit buckets per channel.
    function extract(image) {
        const scale = Math.min(1, 120 / Math.max(image.naturalWidth, image.naturalHeight));
        canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
        canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
        context.drawImage(image,0,0,canvas.width,canvas.height);
        const pixels = context.getImageData(0,0,canvas.width,canvas.height).data;
        const groups = new Map();
        for (let i=0; i<pixels.length; i+=4) {
            if (pixels[i+3] < 128) continue;
            const key = ((pixels[i] >> 4) << 8) | ((pixels[i+1] >> 4) << 4) | (pixels[i+2] >> 4);
            if (!groups.has(key)) groups.set(key, {count:0, sum:[0,0,0]});
            const group = groups.get(key);
            group.count++;
            for (let channel=0; channel<3; channel++) group.sum[channel] += pixels[i+channel];
        }
        const selected = [];
        for (const group of [...groups.values()].sort((a,b) => b.count - a.count)) {
            const rgb = group.sum.map(total => total / group.count);
            if (selected.every(other => Math.hypot(...rgb.map((value,i) => value-other[i])) > 36)) {
                selected.push(rgb);
            }
            if (selected.length === 10) break;
        }
        return selected.map(hex);
    }

    function formatted(code) {
        if (format === 'HEX') return code;
        const rgb = code.slice(1).match(/../g).map(value => parseInt(value,16));
        if (format === 'RGB') return 'rgb(' + rgb.join(', ') + ')';
        const [r,g,b] = rgb.map(value => value / 255);
        const max = Math.max(r,g,b), min = Math.min(r,g,b), delta = max-min;
        const light = (max+min)/2;
        const saturation = delta ? delta/(1-Math.abs(2*light-1)) : 0;
        const hue = !delta ? 0 : max === r ? (g-b)/delta : max === g ? 2+(b-r)/delta : 4+(r-g)/delta;
        return 'hsl(' + Math.round(60*hue+360)%360 + ', ' + Math.round(saturation*100) + '%, ' + Math.round(light*100) + '%)';
    }

    async function copy(value, label) {
        manual.hidden = true;
        try {
            await navigator.clipboard.writeText(value);
            feedback.textContent = label + ' copied.';
        } catch {
            feedback.textContent = 'Copy the selected text below.';
            manual.hidden = false;
            manual.value = value;
            manual.focus();
            manual.select();
        }
    }

    function pick(code) {
        lookup.value = code;
        nameResult.textContent = 'Only the hex code is sent to AI for naming.';
        copy(formatted(code), formatted(code));
    }
    function render() {
        swatches.replaceChildren();
        manual.hidden = true;
        feedback.textContent = '';
        for (const code of colors) {
            const button = document.createElement('button');
            const color = document.createElement('span');
            color.style.backgroundColor = code;
            button.append(color,formatted(code));
            button.title = 'Copy ' + formatted(code);
            button.onclick = () => pick(code);
            swatches.append(button);
        }
    }

    attachPhotoPicker(async file => {
        currentFile = file;
        submit.disabled = true;
        find('#results-container').hidden = true;
        find('.palette-intro').hidden = false;
        find('#refine-tools').hidden = true;
        status.textContent = 'Finding colors…';
        try {
            await preview.decode();
            if (currentFile !== file) return;
            colors = extract(preview);
            find("#refine-tools").hidden = false;
            submit.disabled = false;
            if (!colors.length) {
                status.textContent = 'No opaque colors found. Try another photo.';
                return;
            }
            find('#palette-heading').textContent = 'Instant palette';
            find('#results-container').hidden = false;
            find('.palette-intro').hidden = true;
            status.textContent = 'Ready on this device. Tap the photo to copy a color.';
            render();
        } catch {
            if (currentFile === file) status.textContent = 'Cannot read this image. Try a different photo.';
        }
    });
    find('#sample-palette').onclick = () => find('[data-sample]').click();
    preview.onclick = event => {
        if (submit.disabled || !preview.naturalWidth) return;
        const rect = preview.getBoundingClientRect();
        const x = Math.floor((event.clientX-rect.left)*preview.naturalWidth/rect.width);
        const y = Math.floor((event.clientY-rect.top)*preview.naturalHeight/rect.height);
        canvas.width = canvas.height = 1;
        context.drawImage(preview,x,y,1,1,0,0,1,1);
        const [r,g,b,a] = context.getImageData(0,0,1,1).data;
        if (!a) { status.textContent = 'Transparent pixel. Tap a solid color.'; return; }
        if (find('#results-container').hidden) return;
        pick(hex([r,g,b]));
        status.textContent = 'Picked ' + formatted(lookup.value);
    };
    for (const button of document.querySelectorAll('[data-format]')) {
        button.onclick = () => {
            format = button.dataset.format;
            document.querySelectorAll('[data-format]').forEach(item => item.setAttribute('aria-pressed',item === button));
            render();
        };
    }
    for (const button of document.querySelectorAll('[data-export]')) {
        button.onclick = () => {
            const values = colors.map(formatted);
            const type = button.dataset.export;
            let text = JSON.stringify(values,null,2);
            if (type === 'css') text = ':root {\n' + values.map((v,i) => '  --color-' + (i+1) + ': ' + v + ';').join('\n') + '\n}';
            if (type === 'tailwind') text = JSON.stringify({colors:Object.fromEntries(values.map((v,i) => ['photo-'+(i+1),v]))},null,2);
            copy(text,button.textContent.trim());
        };
    }

    submit.onclick = async () => {
        const file = currentFile;
        const form = new FormData();
        form.append('file',file);
        submit.disabled = true;
        status.textContent = 'Refining colors…';
        try {
            const response = await fetch('/palette',{method:'POST',body:form});
            const data = await response.json();
            if (currentFile !== file) return;
            if (!response.ok || !data.palette?.length) throw Error();
            colors = [...new Set(data.palette.map(code => code.toUpperCase()))];
            find('#palette-heading').textContent = 'Refined palette';
            find('#results-container').hidden = false;
            find('.palette-intro').hidden = true;
            render();
            status.textContent = 'Server palette ready. Tap the photo to copy a color.';
        } catch {
            if (currentFile === file) status.textContent = 'Server unavailable. You can still use the on-device preview.';
        } finally {
            if (currentFile === file) submit.disabled = false;
        }
    };
    nameButton.onclick = async () => {
        const code = lookup.value.trim();
        if (!/^#(?:[a-f\d]{3}){1,2}$/i.test(code)) {
            nameResult.textContent = 'Enter a hex code such as #5246E5.';
            return;
        }
        nameButton.disabled = true;
        nameResult.textContent = 'Finding a name…';
        try {
            const response = await fetch('/get-color-name',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({hex_code:code})});
            const data = await response.json();
            nameResult.textContent = response.ok ? code + ' · ' + data.color_name : 'Could not name this color.';
        } catch {
            nameResult.textContent = 'Color naming unavailable.';
        } finally {
            nameButton.disabled = false;
        }
    };
})();
