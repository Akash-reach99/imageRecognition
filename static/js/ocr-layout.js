// Keep coordinates in original pixels, even on a downscaled retry.
export function assess(page, canvas, original) {
    const sx = original.width / canvas.width, sy = original.height / canvas.height;
    const rows = [];
    let reliable = 0, uncertain = 0, total = 0;
    const raw = page.blocks?.flatMap(b => b.paragraphs.flatMap(p => p.lines)) ?? [];
    for (const line of raw) {
        const words = [];
        for (const word of line.words) {
            const text = word.text.replace(/\s+/g, ' ').trim();
            if (!text) continue;
            const {x0,y0,x1,y1} = word.bbox;
            const box = [Math.max(0, Math.round(x0*sx)), Math.max(0, Math.round(y0*sy)),
                Math.min(original.width, Math.round(x1*sx)), Math.min(original.height, Math.round(y1*sy))];
            if (box[0] >= box[2] || box[1] >= box[3]) continue;
            const score = word.confidence;
            total++;
            if (score < 55 || !/[\p{L}\d]/u.test(text)) uncertain++;
            else if (score >= 75) reliable++;
            words.push({text, box, score});
        }
        if (words.length) rows.push(words);
    }
    return {rows, reliable, noisy:page.confidence < 80 || uncertain > 2,
        cluttered:total >= 8 && total <= 160 && uncertain >= 4 && uncertain / total >= .3};
}

const height = b => b[3] - b[1];
const area = b => (b[2] - b[0]) * height(b);
const overlap = (a,b) => Math.max(0, Math.min(a[2],b[2])-Math.max(a[0],b[0])) *
    Math.max(0, Math.min(a[3],b[3])-Math.max(a[1],b[1])) / Math.min(area(a),area(b));

function lineOf(words) {
    const boxes = words.map(w => w.box);
    return {
        text:words.map(w => w.text).join(' '),
        box:[Math.min(...boxes.map(b => b[0])), Math.min(...boxes.map(b => b[1])),
             Math.max(...boxes.map(b => b[2])), Math.max(...boxes.map(b => b[3]))],
        words:words.map(({text,box}) => ({text,box}))
    };
}

// A poster can contain light letters, dark letters and saturated lettering in one title.
// Match by location so repeated words in separate parts of the photo survive.
function combine(words) {
    const kept = [];
    for (const word of words.sort((a,b) => b.score - a.score)) {
        const previous = kept.find(w => overlap(w.box,word.box) > .55);
        if (!previous) {
            if (word.score >= 78) kept.push({...word});
            continue;
        }
        const a = previous.box, b = word.box;
        // A second pass sometimes reads the last glyph clipped from a heading.
        if (previous.text.length >= 3 && word.text.startsWith(previous.text) &&
            word.text.length === previous.text.length + 1 && /^[A-Za-z]+$/.test(word.text) &&
            word.score >= 65 && b[2] > a[2] && Math.abs(b[0]-a[0]) < height(a)*.5) {
            previous.text = word.text;
            previous.box = [a[0],a[1],b[2],a[3]];
        } else if (word.text === previous.text && word.score >= 83 && area(b) < area(a)) {
            previous.box = b;
        }
    }
    const groups = [];
    for (const word of kept.sort((a,b) => a.box[0]-b.box[0])) {
        const b = word.box;
        const row = groups.find(group => {
            const a = group.at(-1).box;
            const h = Math.max(height(a),height(b));
            return Math.min(height(a),height(b)) > h*.48 &&
                Math.abs(a[1]+a[3]-b[1]-b[3]) < h*.8 &&
                b[0]-a[2] < h*2.1 && b[0] >= a[2] - h*.25;
        });
        if (row) row.push(word);
        else groups.push([word]);
    }
    return groups.sort((a,b) => a[0].box[1]-b[0].box[1]);
}

export function cleanScan(passes, poster) {
    const best = passes.reduce((a,b) => b.rows.length && b.reliable >= a.reliable ? b : a);
    const candidates = poster ? passes.flatMap(p => p.rows).flat() : best.rows.flat();
    const readable = w => /[\p{L}\d]/u.test(w.text) && !/\.{5,}/.test(w.text);
    const rows = poster
        ? combine(candidates.filter(w => readable(w) && w.score >= 65 &&
            (w.text.length > 1 || w.score >= 90)))
        : best.rows.map(row => {
            // One low score in a well-read sentence is often a long name or heading.
            const sentence = !best.noisy && row.filter(w => w.score >= 75 && readable(w)).length >= 2;
            return row.filter(w => (readable(w) && (w.score >= 55 || sentence)) ||
                (row.length > 1 && w.score >= 80 && /^[.,%?!$€£:+-]$/.test(w.text)));
        });
    const lines = [];
    for (const words of rows) {
        if (!words.length) continue;
        // Keep short labels on documents. Isolated fragments in textured artwork
        // are often logos or outlines, even when the engine reports a high score.
        if (poster && words.length === 1 && words[0].text.replace(/[^\p{L}\d]/gu,'').length < 3) continue;
        if (!poster && words.length === 1 && words[0].text.length === 1 && words[0].score < 75) continue;
        lines.push(lineOf(words));
    }
    const accepted = lines.flatMap(line => line.words);
    const used = new Set(accepted.map(w => w.box));
    const review = new Set();
    for (const w of candidates) {
        if (w.score < 45 || !readable(w) || w.text.length < 2 || w.text.length > 80) continue;
        if (!used.has(w.box) && !(poster && accepted.some(item => overlap(item.box,w.box) > .5)))
            review.add(w.text);
        if (review.size === 30) break;
    }
    return {lines, review:[...review], noisy:poster || best.noisy};
}
