async function checkHealth() {
    try {
        const res = await fetch('/api/health');
        const data = await res.json();
        const badge = document.getElementById('health-badge');
        if (data.status === 'ok') {
            badge.textContent = `${data.app} | ${data.db_mode.toUpperCase()}`;
            badge.classList.add('ok');
        }
    } catch (e) {
        console.error("Health check failed", e);
    }
}

async function loadDatasets() {
    try {
        const res = await fetch('/api/datasets');
        const datasets = await res.json();
        const select = document.getElementById('dataset-select');
        select.innerHTML = '';
        datasets.forEach(ds => {
            const opt = document.createElement('option');
            opt.value = ds.id;
            opt.textContent = ds.name;
            select.appendChild(opt);
        });
        if (datasets.length > 0) {
            loadDatasetDetails(datasets[0].id);
        }
    } catch (e) {
        console.error("Failed to load datasets", e);
    }
}

async function loadDatasetDetails(did) {
    try {
        const res = await fetch(`/api/datasets/${did}`);
        const ds = await res.json();
        document.getElementById('dataset-title').textContent = ds.name;
        document.getElementById('dataset-stats').textContent = `Total rows: ${ds.summary_stats.total_rows}`;
    } catch (e) {
        console.error("Failed to load dataset details", e);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    checkHealth();
    loadDatasets();

    const modal = document.getElementById('modal-new-dataset');
    document.getElementById('btn-new-dataset').addEventListener('click', () => {
        modal.classList.remove('hidden');
    });

    document.getElementById('btn-close-modal').addEventListener('click', () => {
        modal.classList.add('hidden');
    });

    document.getElementById('btn-create-dataset-confirm').addEventListener('click', async () => {
        const nameInput = document.getElementById('input-dataset-name');
        if (!nameInput.value) return;

        await fetch('/api/datasets', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: nameInput.value, schema_json: [], rows_json: [] })
        });

        nameInput.value = '';
        modal.classList.add('hidden');
        loadDatasets();
    });
});