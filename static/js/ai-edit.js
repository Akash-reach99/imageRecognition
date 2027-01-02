// Both editors share one request slot and the server's retry window.
const requestPhotoEdit = (() => {
    let active = false, retryAt = 0;
    return async (input, prompt, style = 'none') => {
        if (active) throw Error('An edit is already running. Wait for it to finish.');
        const seconds = Math.ceil((retryAt - Date.now()) / 1000);
        if (seconds > 0) throw Error('Please wait ' + seconds + ' seconds before editing again.');
        if (!navigator.onLine) throw Error('You are offline. Reconnect and submit your edit again.');
        if (Math.max(input.width,input.height) > 4 * Math.min(input.width,input.height))
            throw Error('Choose a crop between 1:4 and 4:1 before editing.');
        active = true;
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 110000);
        try {
            const png = await new Promise(resolve => input.toBlob(resolve,'image/png'));
            if (!png) throw Error('Could not prepare this photo. Try another image.');
            const body = new FormData();
            body.set('file',png,'reference.png');
            body.set('prompt',prompt);
            body.set('style',style);
            const response = await fetch(document.getElementById('generate-form').dataset.edit,
                {method:'POST', body, signal:controller.signal, redirect:'manual'});
            if (response.type === 'opaqueredirect' || response.status === 401)
                throw Error('Sign in again to continue.');
            if (response.status === 429) {
                const wait = Number(response.headers.get('Retry-After'));
                if (wait > 0 && wait <= 300) retryAt = Date.now() + wait * 1000;
            }
            if (!response.ok || !response.headers.get('Content-Type')?.startsWith('image/png')) {
                const data = await response.json().catch(() => null);
                throw Error(data?.error || 'No valid preview returned. Your photo is unchanged.');
            }
            const blob = await response.blob();
            if (!blob.size) throw Error('The preview was empty. Your photo is unchanged.');
            return blob;
        } catch (error) {
            if (controller.signal.aborted || error instanceof TypeError)
                throw Error('Connection lost or timed out. Your draft is here. Another attempt may use quota.');
            throw error;
        } finally {
            clearTimeout(timer);
            active = false;
        }
    };
})();
