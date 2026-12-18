const byId = id => document.getElementById(id);
const scenarios = [...document.querySelectorAll('[data-case]')];
const explanations = [
    'Line 10 ends the function. Gemini receives no request.',
    'Line 8 moves to Gemini. Its answer passes line 9, so line 10 returns it.',
    'After two timeouts there is no next provider. Line 11 returns the error.'
];
let selected = 1;
let pending;

function run(index) {
    clearTimeout(pending);
    selected = index;
    scenarios.forEach((button, i) => button.setAttribute('aria-pressed', String(i === index)));
    const events = [];
    function step(lines, node, state, label, message = '') {
        events.push({lines, node, state, label, message});
    }
    function attempt(id, name, fails) {
        step([2,3,4,5], id, 'trying', 'Trying…', 'Trying ' + name);
        if (fails) step([6,7,8], id, 'failed', 'Timed out', name + ' timed out');
        else step([9,10], id, 'ok', 'Answered');
    }
    attempt('groq', 'Groq', index !== 0);
    if (index === 0) step([10], 'gemini', 'skip', 'Skipped');
    else attempt('gemini', 'Gemini', index === 2);
    const failed = index === 2;
    const provider = ['Groq','Gemini','None'][index];
    step([failed ? 11 : 10], 'result', failed ? 'failed' : 'ok', failed ? 'Unavailable' : 'Caption ready',
        'Provider: ' + provider + '\nResult: ' + (failed ? 'AI service unavailable. Try again later.' : 'A red circle and a blue square.'));

    byId('log').textContent = '';
    byId('why').textContent = 'Following the request…';
    byId('branch').textContent = index ? '→' : '⇢';
    for (const id of ['groq','gemini','result']) {
        byId(id).className = 'node';
        byId(id).querySelector('small').textContent = 'Waiting';
    }
    const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
    function next() {
        const event = events.shift();
        const node = byId(event.node);
        node.className = 'node ' + event.state;
        node.querySelector('small').textContent = event.label;
        document.querySelectorAll('[data-line]').forEach(line => {
            line.classList.toggle('active', event.lines.includes(Number(line.dataset.line)));
        });
        if (event.message) byId('log').textContent += event.message + '\n';
        if (!events.length) byId('why').textContent = explanations[index];
        else if (reduced) next();
        else pending = setTimeout(next, 820);
    }
    next();
}

scenarios.forEach((button, index) => button.onclick = () => run(index));
byId('again').onclick = () => run(selected);
const answers = document.querySelectorAll('[data-answer]');
answers.forEach((button, index) => button.onclick = () => {
    answers.forEach(item => item.setAttribute('aria-pressed', String(item === button)));
    byId('feedback').textContent = [
        'Try again. strip() removes the spaces and leaves an empty string.',
        'Correct. The empty string fails line 9, so the loop moves to Gemini.',
        'Look at the indentation. Line 11 runs only after the loop finishes.'
    ][index];
});
run(1);
