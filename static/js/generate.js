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
    const tabs = [...byId('studio-tabs').querySelectorAll('[role=tab]')];
    const ideas = [...byId('inspiration').querySelectorAll('[data-idea]')];
    const status = byId('generate-status');
    const modelNotes = {
        cloudflare_flux: 'Cloudflare FLUX.1 Schnell only. Uses your Workers AI allowance.',
        pollinations_flux: 'Pollinations FLUX.1 Schnell only. Uses Pollinations credits.',
        pollinations_turbo: 'Pollinations Z-Image Turbo only. Uses Pollinations credits.',
        huggingface: 'Uses your Hugging Face token and available credits.',
        auto: 'Cloudflare FLUX first. If unavailable, Pollinations FLUX receives the prompt and may use credits.'
    };
    const style = byId('image-style');
    const instruction = byId('edit-instruction');
    const styleHints = {
        cinematic: 'Film lighting, deep shadows and a little grain',
        anime: 'Crisp ink outlines and cel shading',
        photorealistic: 'Natural light and lifelike textures',
        'digital-art': 'Painted shapes and clean contours',
        'oil-painting': 'Textured canvas and layered brush strokes',
        cyberpunk: 'Cyan and magenta neon with violet shadows',
        'low-poly': 'Faceted 3D shapes and flat shading',
        'pixel-art': 'Stepped edges and a limited 16-bit palette'
    };
    let photo = false, direct = false, resultMode, file, busy = false, previousText = '', previousFile, idea = 0;

    const gallery = byId('variation-gallery');
    const stopBatch = byId('stop-batch');
    const countPicker = byId('variation-count');
    const count = () => photo && !direct ? Math.min(3, Number(form.elements.variations.value) || 1) : 1;
    countPicker.onchange = form.elements.ai_tags.onchange = update;
    function requestPlan(total) {
        if (direct) return '1 AI edit · No backup provider';
        const plan = [total + (total === 1 ? ' image' : ' images')];
        if (photo) plan.push('Photo description if needed');
        if (form.elements.ai_tags.checked) plan.push(total + (total === 1 ? ' AI tag request' : ' AI tag requests'));
        if (provider.value === 'auto') plan.push('Backup on');
        return plan.join(' · ');
    }

    function update() {
        const total = count();
        const plan = requestPlan(total);
        if (byId('request-plan').textContent !== plan) byId('request-plan').textContent = plan;
        countPicker.hidden = countPicker.disabled = byId('variation-cost').hidden = !photo || direct;
        byId('edit-source').hidden = !file;
        byId('studio-tabs').inert = busy;
        submit.disabled = busy || (photo ? !file : !prompt.value.trim()) ||
            (direct && !instruction.value.trim() && style.value === 'none');
        submit.querySelector('span').textContent = busy ? 'Working…' :
            total > 1 ? 'Create ' + total + ' variations' : direct ? 'Apply edit' : photo ? 'Create variation' : 'Generate image';
        enhance.disabled = busy || !prompt.value.trim();
        byId('char-count').textContent = prompt.value.length + ' / 1200';
        const crop = ['auto', 'cloudflare_flux'].includes(provider.value) && form.elements.aspect.value !== 'square';
        byId('provider-hint').textContent = direct
            ? 'Cloudflare receives a resized copy and your instructions. Download to keep the edit. It won’t appear in History.'
            : modelNotes[provider.value] + (crop ? ' Cloudflare images are cropped from the center.' : '') +
              (photo ? ' A vision provider receives the reference photo.' : '');
        byId('style-note').hidden = !styleHints[style.value];
        byId('style-note').textContent = styleHints[style.value] || '';
        instruction.required = style.value === 'none';
        byId('another').hidden = resultMode !== (direct ? 'edit' : photo ? 'variation' : 'text');
        byId('another').disabled = submit.disabled;
        byId('another').lastChild.textContent = total > 1 ? ' Create ' + total + ' more' : direct ? ' Edit again' : photo ? ' Another variation' : ' Generate again';
    }
    function showError(message = '') {
        error.hidden = !message;
        error.textContent = message;
        if (message) error.scrollIntoView({block:'nearest'});
    }
    function mode() {
        direct = location.hash === '#edit-photo';
        photo = direct || location.hash === '#photo';
        const editing = location.hash === '#editor';
        byId('editor-panel').hidden = !editing;
        byId('generator-panel').hidden = editing;
        const current = editing ? 'editor-tab' : direct ? 'direct-tab' : photo ? 'photo-tab' : 'text-tab';
        for (const tab of tabs) {
            const selected = tab.id === current;
            tab.setAttribute('aria-selected', selected);
            tab.tabIndex = selected ? 0 : -1;
        }
        byId('use-idea').firstChild.textContent = photo ? 'Use in From text ' : 'Use prompt ';
        byId('text-panel').hidden = prompt.disabled = photo;
        byId('photo-panel').hidden = !photo;
        byId('photo-panel').setAttribute('aria-labelledby', direct ? 'direct-tab' : 'photo-tab');
        byId('direct-controls').hidden = byId('direct-model').hidden = instruction.disabled = !direct;
        byId('variation-note').hidden = byId('model-label').hidden = direct;
        form.querySelector('.size-options').hidden = form.querySelector('.extra-options').hidden = direct;
        showError();
        update();
    }
    function switchMode(hash) {
        history.replaceState(null, '', location.pathname + location.search + hash);
        mode();
    }
    tabs.forEach((tab, i) => {
        tab.onclick = () => switchMode(['#write','#photo','#edit-photo','#editor'][i]);
        tab.onkeydown = event => {
            if (['ArrowRight','ArrowLeft','Home','End'].includes(event.key)) {
                event.preventDefault();
                const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 :
                    (i + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
                tabs[next].click();
                tabs[next].focus();
            }
        };
    });
    style.onchange = instruction.oninput = update;
    form.querySelectorAll('[data-change]').forEach(button => {
        button.onclick = () => {
            instruction.value = button.dataset.change;
            instruction.focus();
            update();
        };
    });
    function goToControls() {
        const current = byId('studio-tabs').querySelector('[aria-selected=true]');
        current.focus({preventScroll:true});
        byId('studio-tabs').scrollIntoView({block:'start'});
    }
    byId('jump-controls').onclick = goToControls;
    byId('jump-result').onclick = () => {
        stage.focus({preventScroll:true});
        stage.scrollIntoView({block:'start'});
    };
    document.querySelector('[data-open-studio]').onclick = event => {
        if (event.ctrlKey || event.shiftKey || event.altKey || event.metaKey) return;
        event.preventDefault();
        if (busy) stage.scrollIntoView({block:'center'});
        else goToControls();
    };
    function openTool() {
        mode();
        goToControls();
    }
    window.addEventListener('hashchange', openTool);
    window.addEventListener('reselect-tool', openTool);
    attachPhotoPicker(selected => {
        file = selected;
        showError();
        update();
    }, form);
    function openEditor(photoFile) {
        byId('editor-panel').dispatchEvent(new CustomEvent('open-photo', {detail:photoFile}));
    }
    byId('edit-source').onclick = () => openEditor(file);
    byId('open-editor').onclick = async () => {
        try {
            const output = canvas.hidden ? document.createElement('canvas') : canvas;
            if (canvas.hidden) {
                output.width = image.naturalWidth;
                output.height = image.naturalHeight;
                output.getContext('2d').drawImage(image,0,0);
            }
            const png = await new Promise(resolve => output.toBlob(resolve,'image/png'));
            if (!png) throw Error();
            openEditor(new File([png], 'result.png', {type:'image/png'}));
        } catch {
            showError('Could not open this result in the editor. Download it first.');
        }
    };
    prompt.oninput = update;
    provider.onchange = update;
    form.querySelectorAll('[name="aspect"]').forEach(option => option.addEventListener('change', update));
    if (document.body.dataset.startEditor === '1') {
        history.replaceState(null, '', document.body.dataset.studioUrl + location.search + '#editor');
    }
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
        switchMode('#write');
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
    // Keep just the last rewrite in this page. Undo and reapply without another AI call.
    let lastRewrite;
    enhance.onclick = async () => {
        if (busy || !prompt.value.trim()) return;
        const original = prompt.value;
        const body = JSON.stringify({idea:original.trim(), style:style.value, aspect:form.elements.aspect.value});
        if (lastRewrite?.body === body) {
            replacePrompt(lastRewrite.prompt);
            status.textContent = 'Restored the previous suggestion.';
            return;
        }
        busy = true;
        showError();
        update();
        form.inert = true;
        enhance.setAttribute('aria-busy','true');
        status.textContent = 'Improving prompt…';
        try {
            const data = await request('/generate-prompt-idea', {
                headers:{'Content-Type':'application/json'}, body
            });
            if (!data.prompt?.trim()) throw Error('No suggestion returned. Your original prompt is unchanged.');
            lastRewrite = {body, prompt:data.prompt};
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

    async function editPhoto(source, change, preset) {
        const preview = byId('image-upload-preview');
        await preview.decode();
        const w = preview.naturalWidth, h = preview.naturalHeight;
        if (Math.max(w,h) > Math.min(w,h)*4) throw Error('Choose a photo between 1:4 and 4:1.');
        const scale = Math.min(1,496 / Math.max(w,h));
        const input = document.createElement('canvas');
        input.width = Math.round(w * scale);
        input.height = Math.round(h * scale);
        const context = input.getContext('2d');
        context.fillStyle = 'white';
        context.fillRect(0,0,input.width,input.height);
        context.drawImage(preview,0,0,input.width,input.height);
        byId('job-phase').textContent = 'Applying your edit…';
        const blob = await requestPhotoEdit(input, change, preset);
        return {
            image_url:URL.createObjectURL(blob),
            original_image_url:URL.createObjectURL(source)
        };
    }

    function startJob(isEdit,isReference,change,styleName) {
        const job = byId('generation-busy');
        const model = isEdit ? 'Cloudflare FLUX.2 Klein' : provider.selectedOptions[0].text;
        const shape = isEdit ? 'Original ratio' :
            form.querySelector('[name=aspect]:checked').closest('label').textContent.trim();
        const settings = [model,styleName,shape];
        if (count() > 1) settings.push(count() + ' images');
        if (!isEdit && form.elements.custom_name.value.trim()) settings.push(form.elements.custom_name.value.trim());
        if (!isEdit && form.elements.ai_tags.checked) settings.push('AI tags');
        byId('job-summary').replaceChildren(...settings.map(text => {
            const chip = document.createElement('span');
            chip.textContent = text;
            return chip;
        }));
        byId('job-mode').textContent = isEdit ? 'Edit photo' : isReference ? 'Create variation' : 'From text';
        byId('job-phase').textContent = isEdit ? 'Preparing photo…' :
            isReference ? 'Creating your variation…' : 'Generating your image…';
        byId('job-details').open = false;
        byId('job-copy').textContent = change;
        const start = performance.now();
        byId('job-time').textContent = '0s';
        job.hidden = false;
        return setInterval(() => {
            byId('job-time').textContent = Math.floor((performance.now()-start)/1000) + 's';
        },1000);
    }

    function releasePreview(url) {
        if (url?.startsWith('blob:')) URL.revokeObjectURL(url);
    }

    async function generate() {
        if (busy || submit.disabled) return;
        const isReference = photo, isEdit = direct, source = file;
        const preset = style.value;
        const styleName = style.selectedOptions[0].text;
        const change = isEdit ? instruction.value.trim() || 'Keep the subject and framing.' :
            isReference ? 'Describe the photo and generate a new interpretation.' : prompt.value.trim();
        const payload = isEdit ? null : new FormData(form);
        if (payload) {
            payload.delete('init_image');
            payload.delete('variations');
            if (isReference) {
                payload.set('init_image',source);
                if (previousFile === source) payload.set('regenerate','true');
            }
        }
        showError();
        form.inert = busy = true;
        update();
        status.textContent = '';
        const timer = startJob(isEdit,isReference,change,styleName);
        byId('generation-result').inert = byId('inspiration').inert = true;
        if (matchMedia('(max-width: 860px)').matches) stage.scrollIntoView({block:'center'});
        const total = count();
        const results = [];
        let data, failure;
        stopBatch.disabled = false;
        stopBatch.textContent = 'Stop after this image';
        stopBatch.onclick = () => {
            stopBatch.disabled = true;
            stopBatch.textContent = 'Finishing this image…';
        };
        try {
            for (let index = 1; index <= total; index++) {
                stopBatch.hidden = index === total;
                if (total > 1) byId('job-phase').textContent = 'Creating variation ' + index + ' of ' + total + '…';
                data = isEdit ? await editPhoto(source,change,preset) :
                    await request(isReference ? form.dataset.reference : form.action, {body:payload});
                byId('job-phase').textContent = 'Loading the result…';
                const url = data.generated_image_url || data.image_url;
                const next = new Image();
                next.src = url;
                await next.decode().catch(() => { throw Error(isEdit ? 'Could not display the edit.' : 'Image saved. Open History to reload the preview.'); });
                results.push({data,url,next,isEdit,isReference,preset,styleName});
                if (stopBatch.disabled) break;
                if (isReference && !isEdit) payload.set('regenerate','true');
            }
        } catch (e) {
            failure = e.message;
        } finally {
            clearInterval(timer);
            if (isEdit && data && !results.length) {
                releasePreview(data.image_url);
                releasePreview(data.original_image_url);
            }
            byId('generation-busy').hidden = true;
            byId('generation-result').inert = false;
            byId('inspiration').inert = false;
            form.inert = busy = false;
            if (results.length) {
                if (isReference && !isEdit) previousFile = source;
                showResults(results);
                status.textContent = total > 1 ? results.length + ' of ' + total + ' variations ready.' : 'Your image is ready.';
                stage.focus({preventScroll:true});
                stage.scrollIntoView({block:matchMedia('(max-width:860px)').matches ? 'start' : 'nearest'});
            }
            update();
            if (failure) showError((results.length ? results.length + ' of ' + total + ' ready. ' : '') + failure);
        }
    }
    function showResults(results) {
        gallery.hidden = results.length < 2;
        gallery.replaceChildren();
        if (!gallery.hidden) results.forEach((result, index) => {
            const button = document.createElement('button');
            button.type = 'button';
            button.setAttribute('aria-label', 'Variation ' + (index + 1));
            result.next.alt = '';
            button.append(result.next, String(index + 1));
            button.onclick = () => {
                if (button.getAttribute('aria-pressed') !== 'true') selectResult(result);
            };
            gallery.append(button);
        });
        selectResult(results[0]);
    }
    function selectResult({data,url,next,isEdit,isReference,preset,styleName}) {
        for (const button of gallery.children) button.setAttribute('aria-pressed', button.firstChild === next);
        releasePreview(image.src);
        releasePreview(byId('view-reference').href);
        resultMode = isEdit ? 'edit' : isReference ? 'variation' : 'text';
        image.src = url;
        byId('view-reference').hidden = !data.original_image_url;
        if (data.original_image_url) byId('view-reference').href = data.original_image_url;
        byId('view-history').hidden = !data.history_id;
        if (data.history_id) byId('view-history').href = '/history/' + data.history_id;
        byId('open-image').href = url;
        const model = [...provider.options].find(option => option.value === data.model_provider);
        const label = isEdit ? 'Cloudflare FLUX.2 Klein' : model?.text || provider.selectedOptions[0].text;
        byId('result-meta').textContent = label + (data.fallback_used ? ' (backup)' : '') +
            (preset === 'none' ? '' : ' · ' + styleName) + ' · ' + next.naturalWidth + ' × ' + next.naturalHeight + ' px';
        byId('inspiration').hidden = true;
        byId('generation-result').hidden = false;
        byId('jump-result').hidden = false;
        resetEdits(next.naturalWidth);
        toggleEdits(false);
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
    function resetEdits(width = image.naturalWidth) {
        overlay.value = '';
        filter.value = 'none';
        size.value = Math.max(12,Math.round(width / 21));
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
            link.download = image.src.startsWith('blob:') ? 'edited-photo.png' : image.src.split('/').pop();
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
