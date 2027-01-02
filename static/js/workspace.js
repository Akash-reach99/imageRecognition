(() => {
    function finderSetup(dialog) {
        const input = dialog.querySelector('input');
        const links = [...dialog.querySelectorAll('[data-keywords]')];
        const empty = dialog.querySelector('[role=status]');
        const filter = () => {
            const words = input.value.toLowerCase().split(/\s+/).filter(word => !['ka','ki','ke','ko','se','me','mein'].includes(word));
            for (const link of links) {
                const text = (link.textContent + ' ' + link.dataset.keywords).toLowerCase();
                link.hidden = !words.every(word => text.includes(word));
            }
            empty.hidden = links.some(link => !link.hidden);
            dialog.querySelector('.finder-list').scrollTop = 0;
        };
        function show() {
            if (document.querySelector('dialog[open], #global-loader-container:not(.hidden)')) return;
            input.value = '';
            filter();
            dialog.showModal();
            if (matchMedia('(pointer:fine)').matches) input.focus();
        }
        input.addEventListener('input', filter);
        dialog.addEventListener('keydown', event => {
            const choices = links.filter(link => !link.hidden);
            if (event.key === 'Enter' && event.target === input) {
                event.preventDefault();
                choices[0]?.click();
            }
            if (['ArrowDown','ArrowUp'].includes(event.key)) {
                event.preventDefault();
                const index = choices.indexOf(event.target);
                const next = event.key === 'ArrowDown' ? index + 1 : index - 1;
                (choices[next] || input).focus();
            }
        });
        dialog.addEventListener('click', event => {
            const link = event.target.closest('a');
            if (event.target === dialog) {
                const box = dialog.getBoundingClientRect();
                if (event.clientX < box.left || event.clientX > box.right ||
                    event.clientY < box.top || event.clientY > box.bottom) dialog.close();
            } else if (link || event.target.closest('.finder-close')) dialog.close();
            if (link && link.href === location.href && link.hash) {
                event.preventDefault();
                window.dispatchEvent(new Event('reselect-tool'));
            }
        });
        document.querySelectorAll('[data-find-tools]').forEach(button => button.addEventListener('click', show));
        document.addEventListener('keydown', event => {
            if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
                event.preventDefault();
                show();
            }
        });
    }
    document.addEventListener('DOMContentLoaded', () => {
        const dialog = document.querySelector('.tool-finder');
        if (dialog) finderSetup(dialog);
    });

    // A selected file stays in this page's memory. Each tool owns the submit action.
    window.attachPhotoPicker = function (onSelect, root = document) {
        const picker = root.querySelector('.studio-picker');
        const input = picker.querySelector('input[id]');
        const camera = picker.querySelector('.camera-input');
        const message = picker.querySelector('.pick-message');
        const library = picker.querySelector('.pick-library');
        const recent = picker.querySelector('.pick-recent');
        const sample = picker.querySelector('[data-sample]');
        const preview = picker.querySelector('.image-preview-container');
        const img = preview.querySelector('img');
        const formats = {'image/jpeg':'jpg','image/png':'png','image/gif':'gif','image/webp':'webp'};
        let previewUrl, sequence = 0;
        function tell(text) {
            message.textContent = text;
            message.hidden = !text;
        }
        function closeLibrary() {
            library.hidden = true;
            recent.setAttribute('aria-expanded','false');
        }
        function clear() {
            sequence++;
            closeLibrary();
            tell('');
            input.value = camera.value = '';
            preview.classList.add('hidden');
            picker.classList.remove('has-photo');
            img.removeAttribute('src');
            if (previewUrl) URL.revokeObjectURL(previewUrl);
            previewUrl = null;
        }
        function select(file) {
            if (!file || picker.closest('[inert]')) return;
            closeLibrary();
            sequence++;
            if (!Object.hasOwn(formats, file.type) || !file.size) {
                tell('Choose a JPEG, PNG, WebP or GIF. For HEIC, export a JPEG first.');
                return;
            }
            if (file.size >= Number(picker.dataset.max)) {
                tell('Choose an image under ' + Math.round(picker.dataset.max / 1048576) + ' MB.');
                return;
            }
            if (!/\.(png|jpe?g|webp|gif)$/i.test(file.name)) {
                file = new File([file], 'image.' + formats[file.type], {type:file.type});
            }
            tell('');
            if (previewUrl) URL.revokeObjectURL(previewUrl);
            previewUrl = URL.createObjectURL(file);
            img.src = previewUrl;
            picker.classList.add('has-photo');
            preview.classList.remove('hidden');
            onSelect(file,previewUrl);
        }
        async function loadPhoto(url, name) {
            const n = ++sequence;
            tell('Loading photo…');
            try {
                const response = await fetch(url,{mode:'same-origin',redirect:'error'});
                if (!response.ok) throw Error();
                const blob = await response.blob();
                if (n !== sequence) return;
                select(new File([blob],name + '.' + formats[blob.type],{type:blob.type}));
            } catch {
                if (n === sequence) tell('Could not open this photo. Try another image or sign in again.');
            }
        }
        sample.addEventListener('click', () => {
            const url = sample.dataset.sample;
            loadPhoto(url, url.split('/').pop().split('.')[0]);
        });
        recent.addEventListener('click', async () => {
            if (!library.hidden) { closeLibrary(); return; }
            const n = ++sequence;
            library.hidden = false;
            recent.setAttribute('aria-expanded','true');
            library.textContent = 'Loading recent images…';
            tell('');
            try {
                const response = await fetch(picker.dataset.recent,{redirect:'error'});
                if (!response.ok) throw Error();
                const items = await response.json();
                if (n !== sequence || library.hidden) return;
                library.textContent = items.length ? '' : 'Your analyzed and generated photos will appear here.';
                for (const item of items) {
                    const button = document.createElement('button');
                    button.type = 'button';
                    button.title = item.label;
                    const thumb = new Image();
                    thumb.alt = item.label;
                    thumb.onerror = () => { button.textContent = 'Unavailable'; button.disabled = true; };
                    thumb.src = item.url;
                    button.append(thumb);
                    button.onclick = () => loadPhoto(item.url,'recent');
                    library.append(button);
                }
            } catch {
                if (n === sequence) library.textContent = 'Recent images unavailable. Try signing in again.';
            }
        });
        picker.querySelectorAll('[data-browse]').forEach(button => button.onclick = () => input.click());
        picker.querySelector('.camera-action').onclick = () => camera.click();
        for (const source of [input,camera]) source.onchange = () => {
            const file = source.files[0];
            source.value = '';
            select(file);
        };
        picker.ondragover = e => { e.preventDefault(); picker.classList.add('is-over'); };
        picker.ondragleave = () => picker.classList.remove('is-over');
        picker.ondrop = e => {
            e.preventDefault();
            picker.classList.remove('is-over');
            if (!picker.inert) select(e.dataTransfer.files[0]);
        };
        document.addEventListener('paste', e => {
            if (!picker.getClientRects().length || picker.closest('[inert]') || e.defaultPrevented ||
                e.target.closest('input,textarea,[contenteditable],dialog') ||
                document.querySelector('dialog[open], #global-loader-container:not(.hidden)')) return;
            const file = e.clipboardData?.files[0];
            if (file) { e.preventDefault(); select(file); }
        });
        return {clear, select};
    };
})();
