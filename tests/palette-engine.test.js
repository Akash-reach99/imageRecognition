// Run with node --test tests/palette-engine.test.js (no dependencies).
const test = require('node:test');
const assert = require('node:assert/strict');
require('../static/js/palette-engine.js');
const {sample, analyze, theme, rgb} = globalThis.PaletteEngine;
const red = [255,0,0,255], blue = [0,0,255,255], green = [0,255,0,255];

test('coverage and map labels count the same pixels and skip transparent samples', () => {
    const photo = sample([...red, ...blue, ...red, ...red, 0,255,0,0]);
    const {colors, labels} = analyze(photo);
    assert.deepEqual(colors.map(c => [c.code, c.units]), [['#FF0000',750],['#0000FF',250]]);
    assert.deepEqual([...labels], [1,2,1,1,0]);
    assert.equal(analyze(sample([0,0,0,0])), null);
});

test('refined palettes reassign pixels, drop unused colors and preserve exact totals', () => {
    const photo = sample([...red, ...blue, ...green]);
    const original = analyze(photo);
    assert.deepEqual(original.colors.map(c => c.units), [334,333,333]);
    // The third swatch is an exact duplicate and white has no matching pixels.
    const refined = analyze(sample([...red, ...green, 250,10,5,255]),
        ['#00FF00','#FF0000','#FF0000','#FFFFFF']);
    assert.equal(refined.colors.length, 2);
    assert.deepEqual(refined.colors.map(c => c.code), ['#FF0000','#00FF00']);
    assert.deepEqual([...refined.labels], [1,2,1]);
    assert.equal(refined.colors.reduce((n, c) => n + c.units, 0), 1000);
    for (const c of refined.colors) {
        assert.equal(refined.labels.filter(n => n === c.index + 1).length, c.count);
    }
    assert.deepEqual(analyze(photo), original);
});

test('a distinct accent survives a textured neutral background', () => {
    const data = [];
    for (let i = 0; i < 2000; i++) {
        const n = i % 180;
        data.push(n, n, n, 255);
    }
    for (let i = 0; i < 50; i++) data.push(0, 190, 192, 255);
    const {colors} = analyze(sample(data));
    assert.ok(colors.length <= 10);
    assert.equal(colors.find(c => c.code === '#00BEC0').count, 50);
});

test('solid images and light or dark preview accents retain legible text', () => {
    assert.equal(analyze(sample([0,0,0,255])).colors[0].units, 1000);
    function luminance(code) {
        const [r,g,b] = rgb(code).map(n => n/255).map(x => x <= .04045 ? x/12.92 : ((x+.055)/1.055)**2.4);
        return .2126*r + .7152*g + .0722*b;
    }
    function contrast(a,b) {
        const x = luminance(a), y = luminance(b);
        return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);
    }
    for (const code of ['#000000','#FFFFFF','#757575','#767676','#FF0000','#FFFF00','#0055FF']) {
        for (const dark of [true,false]) {
            const site = theme(code, dark);
            assert.equal(site.accent, code);
            assert.ok(contrast(site.accent, site['on-accent']) >= 4.5);
            assert.ok(contrast(site.background, site.text) >= 4.5);
        }
    }
});
