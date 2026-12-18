(() => {
    const button = document.getElementById("theme");
    const root = document.documentElement;
    function apply(dark) {
        root.dataset.theme = dark ? "dark" : "light";
        button.textContent = dark ? "Light mode" : "Dark mode";
    }
    let dark = matchMedia("(prefers-color-scheme: dark)").matches;
    try {
        const saved = localStorage.getItem("suite-learning-theme");
        if (saved) dark = saved === "dark";
    } catch { /* File storage can be disabled. */ }
    apply(dark);
    button.onclick = () => {
        apply(root.dataset.theme !== "dark");
        try { localStorage.setItem("suite-learning-theme", root.dataset.theme); } catch {}
    };
})();
