(() => {
    const find = selector => document.querySelector(selector);
    const engine = window.PaletteEngine;
    const preview = find('#image-preview');
    const submit = find('#palette-submit-btn');
    const refineNote = find('#refine-note');
    const refineHint = refineNote.textContent;
    const status = find('.palette-status');
    const lookup = find('#color-name-input');
    const nameButton = find('#color-name-btn');
    const nameResult = find('#color-name-result');
    const swatches = find('#palette-container');
    const accents = find('#theme-colors');
    const example = find('.site-mock');
    const frame = document.createElement('div');
    frame.className = 'map-frame';
    preview.before(frame);
    const mask = document.createElement('canvas');
    mask.hidden = true;
    mask.setAttribute('aria-hidden','true');
    frame.append(preview, mask);
    const context = mask.getContext('2d', {willReadFrequently:true});
    const eyedropper = document.createElement('canvas').getContext('2d', {willReadFrequently:true});
    eyedropper.canvas.width = eyedropper.canvas.height = 1;
    const change = find('.image-preview-container [data-browse]');
    find('.pick-sources').prepend(change);
    const shortcuts = document.createElement('div');
    shortcuts.id = 'map-shortcuts';
    shortcuts.setAttribute('role', 'group');
    shortcuts.setAttribute('aria-label', 'Change highlighted color');
    find('.pick-sources').before(shortcuts);

    let currentFile, sample, pixels, result, theme;
    let selected = 0, format = 'HEX', dark = false, mapped = false, version = 0;
    const share = color => color.units ? (color.units / 10) + '%' : '<0.1%';
    const press = (button, active) => button.setAttribute('aria-pressed', String(active));

    function formatted(code) {
        if (format === 'HEX') return code;
        const rgb = engine.rgb(code);
        if (format === 'RGB') return 'rgb(' + rgb.join(', ') + ')';
        const [r,g,b] = rgb.map(value => value / 255);
        const max = Math.max(r,g,b), min = Math.min(r,g,b), delta = max-min;
        const light = (max+min)/2;
        const saturation = delta ? delta/(1-Math.abs(2*light-1)) : 0;
        const hue = !delta ? 0 : max === r ? (g-b)/delta : max === g ? 2+(b-r)/delta : 4+(r-g)/delta;
        return 'hsl(' + Math.round(60*hue+360)%360 + ', ' + Math.round(saturation*100) + '%, ' + Math.round(light*100) + '%)';
    }

    function resetCopy(area) {
        area.querySelector('textarea').hidden = true;
        area.querySelector('.copy-status').textContent = '';
    }
    async function copy(value, label, area = find('#results-container')) {
        const manual = area.querySelector('textarea');
        const feedback = area.querySelector('.copy-status');
        resetCopy(area);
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

    function displayMap(show) {
        mapped = show;
        mask.hidden = !show;
        shortcuts.hidden = !show;
        press(find('#original'), !show);
        press(find('#isolate'), show);
        if (!show) {
            status.textContent = 'Tap the photo to copy an exact color.';
            return;
        }
        const {colors, labels} = result;
        const layer = context.createImageData(mask.width, mask.height);
        const data = layer.data;
        const target = selected + 1;
        const paleBackground = colors[selected].lab[0] < .45;
        // Matched pixels show through to the original. Mute everything else,
        // with a light edge to keep even very dark selections recognizable.
        for (let i = 0; i < labels.length; i++) {
            const j = i * 4;
            if (!labels[i]) continue;
            if (labels[i] === target) {
                if ((i % mask.width && labels[i-1] !== target) ||
                    (i >= mask.width && labels[i-mask.width] !== target)) {
                    data[j] = data[j+1] = data[j+2] = paleBackground ? 0 : 255;
                    data[j+3] = 74;
                }
                continue;
            }
            const shade = (paleBackground ? 172 : 12) + (pixels[j] + 2*pixels[j+1] + pixels[j+2]) * .055;
            data[j] = shade;
            data[j+1] = shade+2;
            data[j+2] = shade+9;
            data[j+3] = 255;
        }
        context.putImageData(layer, 0, 0);
        status.textContent = colors[selected].code + ' · ' + share(colors[selected]) +
            ' of the photo. Other shades are muted.';
    }

    function showTheme() {
        theme = engine.theme(result.colors[selected].code, dark);
        press(find('#theme-dark'), dark);
        press(find('#theme-light'), !dark);
        resetCopy(find('#website-theme'));
        const list = find('#theme-roles');
        list.replaceChildren();
        for (const [key, value] of Object.entries(theme)) {
            example.style.setProperty('--site-' + key, value);
            const term = document.createElement('dt');
            term.textContent = {background:'Background', text:'Text', accent:'Accent', 'on-accent':'Button text'}[key];
            const code = document.createElement('dd');
            code.style.setProperty('--chip', value);
            code.textContent = value;
            list.append(term, code);
        }
    }

    function select(index, showMap) {
        selected = index;
        for (const group of [swatches, accents, shortcuts]) {
            [...group.children].forEach((el, i) => press(el, i === index));
        }
        const color = result.colors[index];
        lookup.value = color.code;
        nameResult.textContent = 'Only the hex code is sent to AI for naming.';
        find('#copy-shade').title = 'Copy ' + formatted(color.code);
        resetCopy(find('#results-container'));
        displayMap(showMap);
        showTheme();
    }

    function render() {
        const coverage = find('#coverage');
        swatches.replaceChildren();
        accents.replaceChildren();
        shortcuts.replaceChildren();
        coverage.replaceChildren();
        resetCopy(find('#export-tools'));
        result.colors.forEach((color, index) => {
            const bar = document.createElement('div');
            bar.style.backgroundColor = color.code;
            bar.style.flex = String(color.count);
            coverage.append(bar);

            const button = document.createElement('button');
            const chip = document.createElement('span');
            chip.style.backgroundColor = color.code;
            chip.style.color = engine.theme(color.code, false)['on-accent'];
            const label = document.createElement('b');
            label.textContent = formatted(color.code);
            const amount = document.createElement('small');
            amount.textContent = share(color);
            button.append(chip, label, amount);
            button.title = 'Highlight ' + color.code + ' and use as accent';
            button.onclick = () => {
                select(index, true);
                if (frame.getBoundingClientRect().top < 80) {
                    find('#map-tools').scrollIntoView({block:'start'});
                }
            };
            swatches.append(button);

            const dot = document.createElement('button');
            dot.style.setProperty('--chip', color.code);
            dot.title = 'Use ' + color.code + ' as accent';
            dot.setAttribute('aria-label', dot.title);
            dot.onclick = () => select(index, mapped);
            accents.append(dot);

            const shortcut = dot.cloneNode();
            shortcut.title = 'Highlight ' + color.code + ' · ' + share(color);
            shortcut.setAttribute('aria-label', shortcut.title);
            shortcut.onclick = () => select(index, true);
            shortcuts.append(shortcut);
        });
        select(selected, mapped);
    }

    function applyPalette(refined) {
        const next = engine.analyze(sample, refined);
        if (!next) throw Error();
        result = next;
        // Start with the strongest accent among colors covering at least 3%.
        const score = c => c.units >= 30 ? Math.hypot(c.lab[1], c.lab[2]) : 0;
        selected = result.colors.reduce((a,b) => score(b) > score(a) ? b : a).index;
        mapped = false;
        find('#palette-heading').textContent = refined ? 'Refined palette' : 'Instant palette';
        find('.palette-intro').hidden = true;
        for (const el of document.querySelectorAll('#results-container,#map-tools,#refine-tools,#export-tools,#website-theme')) el.hidden = false;
        render();
    }

    attachPhotoPicker(async (file, url) => {
        const request = ++version;
        currentFile = file;
        result = sample = pixels = null;
        mask.hidden = true;
        shortcuts.hidden = true;
        submit.disabled = true;
        find('.palette-intro').hidden = false;
        for (const el of document.querySelectorAll('#results-container,#map-tools,#refine-tools,#export-tools,#website-theme')) el.hidden = true;
        status.textContent = 'Finding colors…';
        refineNote.textContent = refineHint;
        try {
            await preview.decode();
            if (request !== version) return;
            const scale = Math.min(1, 512 / Math.max(preview.naturalWidth, preview.naturalHeight));
            mask.width = Math.max(1, Math.round(preview.naturalWidth * scale));
            mask.height = Math.max(1, Math.round(preview.naturalHeight * scale));
            context.imageSmoothingEnabled = false;
            context.drawImage(preview, 0, 0, mask.width, mask.height);
            pixels = context.getImageData(0, 0, mask.width, mask.height).data;
            context.clearRect(0, 0, mask.width, mask.height);
            sample = engine.sample(pixels);
            if (!sample.total) {
                status.textContent = 'No opaque colors found. Try another photo.';
                return;
            }
            find('#photo-title').textContent = file.name === 'alpine-drive.jpg' ? 'Sample photo' : 'Your photo';
            find('#theme-photo').src = url;
            applyPalette();
            submit.disabled = false;
        } catch {
            if (request === version) status.textContent = 'Cannot read this image. Try a different photo.';
        }
    });

    find('#sample-palette').onclick = () => find('[data-sample]').click();
    find('#original').onclick = () => displayMap(false);
    find('#isolate').onclick = () => displayMap(true);
    find('#theme-light').onclick = () => { dark = false; showTheme(); };
    find('#theme-dark').onclick = () => { dark = true; showTheme(); };
    find('#copy-theme').onclick = () => {
        const css = Object.entries(theme).map(([key,value]) => '  --site-' + key + ': ' + value + ';');
        copy(':root {\n' + css.join('\n') + '\n}', 'Theme CSS', find('#website-theme'));
    };
    find('#copy-shade').onclick = () => {
        const value = formatted(result.colors[selected].code);
        copy(value, value);
    };
    preview.onclick = event => {
        if (!result || !preview.naturalWidth) return;
        const rect = preview.getBoundingClientRect();
        const x = Math.floor((event.clientX-rect.left)*preview.naturalWidth/rect.width);
        const y = Math.floor((event.clientY-rect.top)*preview.naturalHeight/rect.height);
        eyedropper.clearRect(0,0,1,1);
        eyedropper.drawImage(preview,x,y,1,1,0,0,1,1);
        const [r,g,b,a] = eyedropper.getImageData(0,0,1,1).data;
        if (!a) { status.textContent = 'Transparent pixel. Tap a solid color.'; return; }
        const code = engine.hex([r,g,b]);
        lookup.value = code;
        nameResult.textContent = 'Only the hex code is sent to AI for naming.';
        copy(formatted(code), formatted(code));
        status.textContent = 'Picked ' + formatted(code) + ' from the original photo.';
    };

    for (const button of document.querySelectorAll('[data-format]')) {
        button.onclick = () => {
            format = button.dataset.format;
            document.querySelectorAll('[data-format]').forEach(item => press(item,item === button));
            render();
        };
    }
    for (const button of document.querySelectorAll('[data-export]')) {
        button.onclick = () => {
            const values = result.colors.map(color => formatted(color.code));
            const type = button.dataset.export;
            let text = JSON.stringify(values,null,2);
            if (type === 'css') text = ':root {\n' + values.map((v,i) => '  --color-' + (i+1) + ': ' + v + ';').join('\n') + '\n}';
            if (type === 'tailwind') text = JSON.stringify({colors:Object.fromEntries(values.map((v,i) => ['photo-'+(i+1),v]))},null,2);
            copy(text,button.textContent.trim(), find('#export-tools'));
        };
    }

    submit.onclick = async () => {
        const request = version;
        const form = new FormData();
        form.append('file',currentFile);
        submit.disabled = true;
        refineNote.textContent = 'Refining colors…';
        try {
            const response = await fetch('/palette',{method:'POST',body:form});
            const data = await response.json();
            if (request !== version) return;
            if (!response.ok || !data.palette?.length) throw Error();
            applyPalette(data.palette.map(code => code.toUpperCase()));
            refineNote.textContent = 'Server colors applied. Select a shade above to explore.';
        } catch {
            if (request === version) refineNote.textContent = 'Could not refine colors. Your current palette is still here.';
        } finally {
            if (request === version) submit.disabled = false;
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
            if (lookup.value.trim() === code) nameResult.textContent = response.ok ? code + ' · ' + data.color_name : 'Could not name this color.';
        } catch {
            if (lookup.value.trim() === code) nameResult.textContent = 'Color naming unavailable.';
        } finally {
            nameButton.disabled = false;
        }
    };

    // Start with an interactive bundled example. The picker cancels it if the user selects a file.
    find('[data-sample]').click();
})();
