(() => {
    // Clear image data left in shared browser storage by older releases.
    try {
        for (const key of ['analyzerLastAnalysis', 'generatePage_prompt', 'generatePage_imageUrl']) {
            localStorage.removeItem(key);
        }
    } catch { /* Browser storage disabled. */ }
    window.addEventListener('pageshow', event => {
        if (event.persisted) location.reload();
    });
    const root = document.documentElement;
    const fetchRequest = window.fetch.bind(window);
    window.fetch = (resource, options = {}) => {
        const method = (options.method || resource.method || 'GET').toUpperCase();
        const url = new URL(resource.url || resource, location.href);
        if (url.origin === location.origin && !['GET', 'HEAD', 'OPTIONS'].includes(method)) {
            const headers = new Headers(options.headers || resource.headers);
            headers.set('X-CSRF-Token', document.querySelector('meta[name="csrf-token"]').content);
            return fetchRequest(resource, {...options, headers});
        }
        return fetchRequest(resource, options);
    };
    try {
        root.dataset.theme = localStorage.getItem('theme') === 'dark' ? 'dark' : 'light';
    } catch { root.dataset.theme = 'light'; }

    document.addEventListener('DOMContentLoaded', () => {
        const theme = document.querySelector('#theme-switcher');
        theme.checked = root.dataset.theme === 'dark';
        theme.addEventListener('change', () => {
            root.dataset.theme = theme.checked ? 'dark' : 'light';
            try { localStorage.setItem('theme', root.dataset.theme); } catch { /* Session only */ }
        });

        const menu = document.querySelector('#suite-menu');
        const links = document.querySelector('#suite-links');
        function toggleMenu(open) {
            menu.setAttribute('aria-expanded', String(open));
            links.classList.toggle('open', open);
            menu.firstElementChild.className = open ? 'fa-solid fa-xmark' : 'fa-solid fa-bars';
        }
        menu.addEventListener('click', () => {
            const open = menu.getAttribute('aria-expanded') !== 'true';
            toggleMenu(open);
            if (open) links.querySelector('a').focus();
        });
        document.addEventListener('keydown', event => {
            if (event.key === 'Escape' && links.classList.contains('open')) {
                toggleMenu(false);
                menu.focus();
            }
        });
        document.addEventListener('click', event => {
            if (!event.target.closest('.suite-nav')) toggleMenu(false);
        });

        document.querySelectorAll('.auth-form, .auth-card form').forEach(form => {
            form.addEventListener('submit', () => {
                const button = form.querySelector('[type=submit]');
                if (button) {
                    button.disabled = true;
                    button.setAttribute('aria-busy', 'true');
                }
            });
        });
        window.addEventListener('pageshow', () => {
            document.querySelectorAll('.auth-card [aria-busy=true]').forEach(button => {
                button.disabled = false;
                button.removeAttribute('aria-busy');
            });
        });
        document.querySelectorAll('#global-loader-container, .loader-text').forEach(el => el.setAttribute('role', 'status'));
        document.querySelectorAll('.error-message-global').forEach(el => el.setAttribute('role', 'alert'));

        document.querySelectorAll('.recent-images img').forEach(image => {
            const showFallback = () => {
                image.hidden = true;
                image.nextElementSibling.hidden = false;
            };
            image.addEventListener('error', showFallback, {once: true});
            if (image.complete && !image.naturalWidth) showFallback();
        });

        const demo = document.querySelector('.demo');
        if (!demo) return;
        const stage = demo.parentElement;
        const dialog = stage.querySelector('.demo-dialog');
        const expand = demo.querySelector('.demo-expand');
        function setExpanded(enlarged) {
            expand.setAttribute('aria-label', enlarged ? 'Close enlarged image' : 'Enlarge sample image');
            expand.firstElementChild.className = enlarged ? 'fa-solid fa-xmark' : 'fa-solid fa-expand';
        }
        expand.addEventListener('click', () => {
            if (dialog.open) {
                dialog.close();
                return;
            }
            stage.style.minHeight = stage.offsetHeight + 'px';
            dialog.append(demo);
            setExpanded(true);
            dialog.showModal();
            expand.focus();
        });
        dialog.addEventListener('click', event => {
            if (event.target === dialog) dialog.close();
        });
        dialog.addEventListener('close', () => {
            stage.prepend(demo);
            stage.style.removeProperty('min-height');
            setExpanded(false);
            expand.focus({preventScroll: true});
        });
        const buttons = demo.querySelectorAll('button[data-view]');
        buttons.forEach(button => button.addEventListener('click', () => {
            demo.dataset.view = button.dataset.view;
            demo.querySelector('output').textContent = 'Choose a color to copy';
            buttons.forEach(item => item.setAttribute('aria-pressed', String(item === button)));
            demo.querySelector('.demo-colors').hidden = button.dataset.view !== 'palette';
        }));
        demo.querySelectorAll('[data-color]').forEach(button => button.addEventListener('click', async () => {
            const color = button.dataset.color;
            const label = demo.querySelector('output');
            try {
                await navigator.clipboard.writeText(color);
                label.textContent = color + ' copied';
            } catch { label.textContent = color; }
        }));
    });
})();
