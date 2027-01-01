// Before the page is drawn, so that it does not flash in the other look first.
try { if (["light", "dark"].includes(localStorage.theme)) document.documentElement.dataset.theme = localStorage.theme; } catch { /* without storage it follows the system */ }
