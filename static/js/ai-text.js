// Use Marked only to tokenize. Never insert model-provided HTML, attributes or URLs.
(() => {
    const tags = new Map(Object.entries({
        paragraph: 'p', strong: 'strong', em: 'em', del: 'del', blockquote: 'blockquote',
        br: 'br', hr: 'hr', list_item: 'li'
    }));

    function append(parent, tag) {
        const child = document.createElement(tag);
        parent.append(child);
        return child;
    }

    function render(parent, tokens) {
        for (const token of tokens) {
            const {type, text, raw} = token;
            if (tags.has(type)) {
                render(append(parent, tags.get(type)), token.tokens || []);
            } else if (type === 'heading') {
                render(append(parent, ['h1','h2','h3','h4','h5','h6'][token.depth - 1] || 'p'), token.tokens);
            } else if (type === 'list') {
                const list = append(parent, token.ordered ? 'ol' : 'ul');
                if (token.ordered && Number.isInteger(token.start)) list.start = token.start;
                render(list, token.items);
            } else if (type === 'table') {
                const table = append(parent, 'table');
                const header = append(append(table, 'thead'), 'tr');
                for (const cell of token.header) render(append(header, 'th'), cell.tokens);
                const body = append(table, 'tbody');
                for (const row of token.rows) {
                    const tr = append(body, 'tr');
                    for (const cell of row) render(append(tr, 'td'), cell.tokens);
                }
            } else if (type === 'code') {
                append(append(parent, 'pre'), 'code').textContent = text;
            } else if (type === 'codespan') {
                // Marked escapes inline code for HTML. Decode only its five substitutions.
                const entities = {'&lt;':'<', '&gt;':'>', '&amp;':'&', '&quot;':'"', '&#39;':"'"};
                append(parent, 'code').textContent = text.replace(/&(?:lt|gt|amp|quot|#39);/g, m => entities[m]);
            } else if ((type === 'text' || type === 'link') && token.tokens) {
                render(parent, token.tokens);
            } else if (type === 'image' || type === 'escape') {
                parent.append(text);
            } else if (type !== 'space') {
                parent.append(raw);
            }
        }
    }

    window.renderAIText = (target, value) => {
        const source = String(value ?? '');
        try {
            const fragment = document.createDocumentFragment();
            render(fragment, window.marked.lexer(source));
            target.replaceChildren(fragment);
        } catch {
            // Missing parser or malformed response. Keep the original readable.
            target.textContent = source;
        }
    };
})();
