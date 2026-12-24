(() => {
    const byId = id => document.getElementById(id);
    const form = byId('generate-form');
    const prompt = byId('prompt');
    const submit = byId('generate-submit-btn');
    const enhance = byId('enhance');
    const error = byId('generate-error');
    const stage = byId('image-stage');
    const image = byId('generated-image');
    const canvas = byId('image-editor-canvas');
    const edit = byId('edit-generated-image-btn');
    const provider = byId('model-provider');
    const tabs = [...form.querySelectorAll('[role=tab]')];
    const ideas = [...document.querySelectorAll('[data-idea]')];
    const status = byId('generate-status');
    const modelNotes = {
        cloudflare_flux: 'Cloudflare FLUX.1 Schnell only. Uses your Workers AI allowance.',
        pollinations_flux: 'Pollinations FLUX.1 Schnell only. Uses Pollinations credits.',
        pollinations_turbo: 'Pollinations Z-Image Turbo only. Uses Pollinations credits.',
        huggingface: 'Uses your Hugging Face token and available credits.',
        auto: 'Cloudflare FLUX first. If unavailable, Pollinations FLUX receives the prompt and may use credits.'
    };
    let photo = false, file, busy = false, previousText = '', previousFile, idea = 0;

    function update() {
        submit.disabled = busy || (photo ? !file : !prompt.value.trim());
        submit.querySelector('span').textContent = busy ? 'Working…' : photo ? 'Create variation' : 'Generate image';
        enhance.disabled = busy || !prompt.value.trim();
        byId('char-count').textContent = prompt.value.length + ' / 1200';
        const crop = ['auto', 'cloudflare_flux'].includes(provider.value) && form.elements.aspect.value !== 'square';
        byId('provider-hint').textContent = modelNotes[provider.value] +
            (crop ? ' Cloudflare images are cropped from the center.' : '') +
            (photo ? ' A vision provider receives the reference photo.' : '');
        byId('another').disabled = submit.disabled;
    }
    function showError(message = '') {
        error.hidden = !message;
        error.textContent = message;
        if (message) error.scrollIntoView({block:'nearest'});
    }
    function mode() {
        photo = location.hash === '#photo';
        for (const tab of tabs) {
            const selected = tab.id === (photo ? 'photo-tab' : 'text-tab');
            tab.setAttribute('aria-selected', selected);
            tab.tabIndex = selected ? 0 : -1;
            byId(tab.getAttribute('aria-controls')).hidden = !selected;
        }
        prompt.disabled = photo;
        showError();
        update();
    }
    function switchMode(usePhoto) {
        history.replaceState(null, '', location.pathname + location.search + (usePhoto ? '#photo' : '#write'));
        mode();
    }
    tabs.forEach((tab, i) => {
        tab.onclick = () => switchMode(i === 1);
        tab.onkeydown = event => {
            if (['ArrowRight','ArrowLeft','Home','End'].includes(event.key)) {
                event.preventDefault();
                const next = event.key === 'Home' ? 0 : event.key === 'End' ? 1 : 1-i;
                tabs[next].click();
                tabs[next].focus();
            }
        };
    });
    window.addEventListener('hashchange', mode);
    window.addEventListener('reselect-tool', mode);
    attachPhotoPicker(selected => {
        file = selected;
        showError();
        update();
    });
    prompt.oninput = update;
    provider.onchange = update;
    form.querySelectorAll('[name="aspect"]').forEach(option => option.addEventListener('change', update));
    mode();

    function selectIdea(index) {
        idea = index;
        const choice = ideas[index];
        ideas.forEach(button => button.setAttribute('aria-pressed', button === choice));
        const artwork = stage.querySelector('.sample-art');
        artwork.dataset.scene = choice.firstElementChild.dataset.scene;
        artwork.setAttribute('aria-label', choice.dataset.idea);
        byId('idea-copy').textContent = choice.dataset.idea;
        byId('idea-title').textContent = choice.dataset.label;
    }
    function replacePrompt(value) {
        previousText = prompt.value;
        switchMode(false);
        prompt.value = value;
        byId('undo').hidden = false;
        update();
        prompt.focus();
    }
    byId('undo').onclick = () => {
        prompt.value = previousText;
        byId('undo').hidden = true;
        update();
        prompt.focus();
    };
    ideas.forEach((button, i) => button.onclick = () => selectIdea(i));
    selectIdea(0);
    byId('use-idea').onclick = () => replacePrompt(ideas[idea].dataset.idea);
    byId('suggest').onclick = () => {
        selectIdea((idea + (prompt.value ? 1 : 0)) % ideas.length);
        replacePrompt(ideas[idea].dataset.idea);
    };

    async function request(url, payload) {
        const response = await fetch(url, {method:'POST', ...payload});
        if (response.redirected) throw Error('Sign in again to continue.');
        if (response.status === 413) throw Error('Choose a smaller photo.');
        const data = await response.json().catch(() => null);
        if (!response.ok || !data || data.error) throw Error(data?.error || 'The server did not return a result. Check history before trying again.');
        return data;
    }
    enhance.onclick = async () => {
        if (busy || !prompt.value.trim()) return;
        const original = prompt.value;
        busy = true;
        showError();
        update();
        form.inert = true;
        enhance.setAttribute('aria-busy','true');
        status.textContent = 'Improving prompt…';
        try {
            const data = await request('/generate-prompt-idea', {
                headers:{'Content-Type':'application/json'}, body:JSON.stringify({idea:original})
            });
            replacePrompt(data.prompt);
            status.textContent = 'Prompt updated. Use Undo to restore the original.';
        } catch (e) {
            status.textContent = '';
            showError(e.message);
        } finally {
            enhance.removeAttribute('aria-busy');
            form.inert = busy = false;
            update();
            prompt.focus();
        }
    };

    async function generate() {
        if (busy || submit.disabled) return;
        const isReference = photo;
        const payload = new FormData(form);
        payload.delete('init_image');
        if (isReference) {
            payload.set('init_image',file);
            if (previousFile === file) payload.set('regenerate','true');
        }
        showError();
        form.inert = busy = true;
        update();
        byId('generation-busy').hidden = false;
        byId('generation-result').inert = true;
        byId('inspiration').inert = true;
        if (matchMedia('(max-width: 860px)').matches) stage.scrollIntoView({block:'center'});
        try {
            const data = await request(isReference ? form.dataset.reference : form.action, {body:payload});
            const url = data.generated_image_url || data.image_url;
            const next = new Image();
            next.src = url;
            await next.decode().catch(() => { throw Error('Image saved. Open History to reload the preview.'); });
            image.src = url;
            if (isReference) previousFile = file;
            byId('view-reference').hidden = !data.original_image_url;
            if (data.original_image_url) byId('view-reference').href = data.original_image_url;
            byId('view-history').hidden = !data.history_id;
            if (data.history_id) byId('view-history').href = '/history/' + data.history_id;
            byId('open-image').href = url;
            const model = [...provider.options].find(option => option.value === data.model_provider);
            const label = model?.text || provider.selectedOptions[0].text;
            byId('result-meta').textContent = label + (data.fallback_used ? ' (backup)' : '') +
                ' · ' + next.naturalWidth + ' × ' + next.naturalHeight + ' px';
            byId('inspiration').hidden = true;
            byId('generation-result').hidden = false;
            await image.decode();
            resetEdits();
            toggleEdits(false);
            status.textContent = 'Your image is ready.';
            stage.focus({preventScroll:true});
            stage.scrollIntoView({block:'nearest'});
        } catch (e) {
            showError(e.message);
        } finally {
            byId('generation-busy').hidden = true;
            byId('generation-result').inert = false;
            byId('inspiration').inert = false;
            form.inert = busy = false;
            update();
        }
    }
    form.onsubmit = event => { event.preventDefault(); generate(); };
    byId('another').onclick = () => form.requestSubmit();

    // Keep the original intact. Each preview starts from the same image so filters
    // and text can be adjusted independently without accumulating changes.
    const ctx = canvas.getContext('2d');
    const overlay = byId('overlay');
    const size = byId('font-size');
    const ink = byId('ink');
    const filter = byId('filter');
    let anchor;
    function resetEdits() {
        overlay.value = '';
        filter.value = 'none';
        size.value = Math.max(12,Math.round(image.naturalWidth / 21));
        ink.value = '#ffffff';
        anchor = {x:0.5,y:0.82};
    }
    function paint() {
        const {width,height} = canvas;
        ctx.clearRect(0,0,width,height);
        ctx.save();
        ctx.filter = filter.value;
        ctx.drawImage(image,0,0,width,height);
        ctx.restore();
        const px = Math.min(height,240,Math.max(10,Number(size.value)));
        ctx.font = '600 ' + px + 'px sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillStyle = ink.value;
        const half = Math.min(width * 0.47,ctx.measureText(overlay.value).width / 2);
        const x = Math.min(width-half, Math.max(half,width*anchor.x));
        const y = Math.min(height-px/2, Math.max(px/2,height*anchor.y));
        ctx.fillText(overlay.value,x,y,width*0.94);
    }
    function toggleEdits(open) {
        canvas.hidden = byId('quick-edit').hidden = !open;
        image.hidden = open;
        edit.setAttribute('aria-expanded',open);
        byId('open-image').textContent = open ? 'Original' : 'Full size';
        byId('download-generated-image-btn').lastChild.textContent = open ? ' Save PNG' : ' Download';
        if (open) {
            canvas.width = image.naturalWidth;
            canvas.height = image.naturalHeight;
            paint();
        }
    }
    edit.onclick = () => toggleEdits(canvas.hidden);
    byId('reset-edits').onclick = () => {resetEdits();paint();};
    [overlay,size,ink,filter].forEach(control => control.oninput = paint);
    canvas.onclick = event => {
        const box = canvas.getBoundingClientRect();
        anchor = {x:(event.clientX-box.left)/box.width, y:(event.clientY-box.top)/box.height};
        paint();
    };
    byId('download-generated-image-btn').onclick = () => {
        const link = document.createElement('a');
        if (canvas.hidden) {
            link.href = image.src;
            link.download = image.src.split('/').pop();
            link.click();
        } else {
            canvas.toBlob(blob => {
                if (!blob) return showError('Could not export the preview.');
                link.href = URL.createObjectURL(blob);
                link.download = 'edited.png';
                link.click();
                setTimeout(() => URL.revokeObjectURL(link.href),30000);
            },'image/png');
        }
    };
})();
