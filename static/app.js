async function checkHealth() {
    try {
        const res = await fetch('/api/health');
        const data = await res.json();
        const badge = document.getElementById('health-badge');
        if (badge) {
            badge.textContent = `${data.app} | ${data.db_mode.toUpperCase()}`;
            badge.classList.add('ok');
        }
    } catch (e) { console.error(e); }
}

async function initApp() {
    await checkHealth();
    // Mock chart rendering
    const chart = document.getElementById('metric-chart-svg');
    if (chart) chart.innerHTML = '<svg width="100" height="100"><rect width="100" height="100" fill="blue"/></svg>';
    
    // Alert simulation
    document.getElementById('btn-add-alert-rule')?.addEventListener('click', () => {
        const name = document.getElementById('input-alert-name').value;
        const list = document.getElementById('alert-events-list');
        if (list) list.innerHTML += `<div>${name}</div>`;
    });

    // Validator
    document.getElementById('btn-run-schema-check')?.addEventListener('click', () => {
        const box = document.getElementById('validator-report-box');
        if (box) box.innerHTML = 'Valid';
    });
}

document.addEventListener('DOMContentLoaded', initApp);