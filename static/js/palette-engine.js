// One assignment per sampled pixel drives both the map and its coverage.
globalThis.PaletteEngine = (() => {
    const hex = rgb => '#' + rgb.map(n => Math.round(n).toString(16).padStart(2, '0')).join('').toUpperCase();
    const rgb = code => code.slice(1).match(/../g).map(n => parseInt(n, 16));
    const linear = value => {
        const x = value / 255;
        return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
    };

    // Compare shades in OKLab so that small differences in bright and dark colors
    // have more consistent visual weight than raw RGB distances.
    function lab(color) {
        const [r, g, b] = color.map(linear);
        const l = Math.cbrt(.4122214708*r + .5363325363*g + .0514459929*b);
        const m = Math.cbrt(.2119034982*r + .6806995451*g + .1073969566*b);
        const s = Math.cbrt(.0883024619*r + .2817188376*g + .6299787005*b);
        return [
            .2104542553*l + .793617785*m - .0040720468*s,
            1.9779984951*l - 2.428592205*m + .4505937099*s,
            .0259040371*l + .7827717662*m - .808675766*s
        ];
    }
    // Favor hue differences over extra variations of the same shadow or highlight.
    const distance = (a, b) => (a[0]-b[0])**2 + 4*((a[1]-b[1])**2 + (a[2]-b[2])**2);

    function sample(data) {
        const bins = new Map();
        const keys = new Uint16Array(data.length / 4);
        let total = 0;
        for (let i = 0; i < data.length; i += 4) {
            if (data[i+3] < 128) continue;
            const key = 1 + ((data[i] >> 3) << 10 | (data[i+1] >> 3) << 5 | data[i+2] >> 3);
            keys[i/4] = key;
            total++;
            if (!bins.has(key)) bins.set(key, {key, count:0, sum:[0,0,0]});
            const bin = bins.get(key);
            bin.count++;
            for (let c = 0; c < 3; c++) bin.sum[c] += data[i+c];
        }
        const groups = [...bins.values()].sort((a,b) => b.count - a.count);
        for (const group of groups) {
            const color = group.sum.map(n => n / group.count);
            group.code = hex(color);
            group.lab = lab(color);
        }
        return {groups, keys, total};
    }

    function representatives(groups) {
        // Balance coverage with visual distance so a small accent survives a large,
        // textured background. Keep the centers anchored to colors in the image.
        const centers = [groups[0]];
        const nearest = new Float64Array(groups.length).fill(Infinity);
        while (centers.length < 10) {
            let best, high = 0;
            const last = centers[centers.length - 1];
            for (let i = 0; i < groups.length; i++) {
                const bin = groups[i];
                nearest[i] = Math.min(nearest[i], distance(bin.lab, last.lab));
                if (nearest[i] < .065 ** 2) continue;
                const score = nearest[i] * Math.sqrt(bin.count);
                if (score > high) { high = score; best = bin; }
            }
            if (!best) break;
            centers.push(best);
        }
        // Refine the seeds by moving each one toward its weighted cluster mean.
        for (let pass = 0; pass < 3; pass++) {
            const clusters = centers.map(() => ({bins:[], sum:[0,0,0], count:0}));
            for (const bin of groups) {
                const cluster = clusters[closest(bin, centers)];
                cluster.bins.push(bin);
                cluster.count += bin.count;
                for (let i = 0; i < 3; i++) cluster.sum[i] += bin.lab[i] * bin.count;
            }
            clusters.forEach(({bins, sum, count}, index) => {
                const mean = sum.map(n => n / count);
                centers[index] = bins.reduce((a,b) => distance(a.lab,mean) <= distance(b.lab,mean) ? a : b);
            });
        }
        return centers.map(c => c.code);
    }

    function closest(group, centers) {
        let best = 0, minimum = Infinity;
        for (let i = 0; i < centers.length; i++) {
            const d = distance(group.lab, centers[i].lab);
            if (d < minimum) { best = i; minimum = d; }
        }
        return best;
    }

    function analyze(sample, refined) {
        const {groups, keys, total} = sample;
        if (!total) return null;
        const codes = refined || representatives(groups);
        const centers = [...new Set(codes)].map(code => ({code, lab:lab(rgb(code)), count:0}));
        if (!centers.length) return null;
        // Match each 5-bit bin just once, even when a photo contains 250k samples.
        const matches = new Map();
        for (const group of groups) {
            const best = centers[closest(group, centers)];
            best.count += group.count;
            matches.set(group.key, best);
        }
        const colors = centers.filter(c => c.count).sort((a,b) => b.count - a.count);
        // Largest remainders keep the displayed tenths of a percent at exactly 100%.
        let remaining = 1000;
        colors.forEach((color, index) => {
            color.index = index;
            const units = color.count * 1000 / total;
            color.units = Math.floor(units);
            color.remainder = units - color.units;
            remaining -= color.units;
        });
        for (const color of [...colors].sort((a,b) => b.remainder - a.remainder).slice(0, remaining)) {
            color.units++;
        }
        const ids = new Uint8Array(32769);
        for (const [key, center] of matches) ids[key] = center.index + 1;
        const labels = new Uint8Array(keys.length);
        for (let i = 0; i < keys.length; i++) labels[i] = ids[keys[i]];
        return {colors, labels};
    }

    function theme(accent, dark) {
        const color = rgb(accent);
        const mix = (base, weight) => hex(color.map(v => weight*v + (1-weight)*base));
        const [r,g,b] = color.map(linear);
        const light = .2126*r + .7152*g + .0722*b;
        return {
            background: mix(dark ? 10 : 255, dark ? .12 : .09),
            text: mix(dark ? 255 : 10, .14),
            accent,
            'on-accent': light > .17912878 ? '#000000' : '#FFFFFF'
        };
    }
    return {hex, rgb, sample, analyze, theme};
})();
