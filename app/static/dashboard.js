const REFRESH_MS = 30000;

async function fetchJSON(url, opts) {
    const res = await fetch(url, opts);
    if (!res.ok) throw new Error(`${url}: ${res.status}`);
    return res.json();
}

async function refreshStatus() {
    const banner = document.getElementById("status-banner");
    try {
        const status = await fetchJSON("/api/status");
        const reachable = status.device_status && status.device_status.reachable;
        banner.textContent = reachable
            ? `Online — last update ${new Date(status.device_status.ts * 1000).toLocaleTimeString()}`
            : `Unreachable (${status.consecutive_failures} consecutive failures)`;
        banner.className = "banner " + (reachable ? "ok" : "error");
    } catch (e) {
        banner.textContent = "Could not reach monitor backend";
        banner.className = "banner error";
    }
}

async function refreshNotifications() {
    const list = document.getElementById("notifications-list");
    try {
        const data = await fetchJSON("/api/notifications");
        list.innerHTML = "";
        if (!data.active.length) {
            list.innerHTML = "<li>None</li>";
            return;
        }
        for (const key of data.active) {
            const li = document.createElement("li");
            li.textContent = key;
            list.appendChild(li);
        }
    } catch (e) {
        list.innerHTML = "<li>Error loading notifications</li>";
    }
}

let allPoints = [];

async function refreshPoints() {
    try {
        const data = await fetchJSON("/api/points");
        allPoints = Object.entries(data).map(([id, p]) => ({ id, ...p }));
        renderPoints();
    } catch (e) {
        // keep last known points on a transient error
    }
}

function renderPoints() {
    const filter = document.getElementById("points-filter").value.toLowerCase();
    const tbody = document.querySelector("#points-table tbody");
    tbody.innerHTML = "";
    for (const p of allPoints) {
        if (filter && !(p.title || "").toLowerCase().includes(filter)) continue;
        const tr = document.createElement("tr");
        tr.innerHTML = `<td>${p.title ?? p.id}</td><td>${p.value ?? ""}</td><td>${p.unit ?? ""}</td><td>${p.is_ok ? "OK" : "⚠"}</td>`;
        tr.addEventListener("click", () => showHistory(p.id, p.title ?? p.id));
        tbody.appendChild(tr);
    }
}

function drawSparkline(canvas, points) {
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const numeric = points.filter((p) => typeof p.value === "number");
    if (numeric.length < 2) {
        ctx.fillText("Not enough numeric history to chart yet", 10, 20);
        return;
    }
    const values = numeric.map((p) => p.value);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const range = max - min || 1;
    ctx.beginPath();
    numeric.forEach((p, i) => {
        const x = (i / (numeric.length - 1)) * (canvas.width - 20) + 10;
        const y = canvas.height - 10 - ((p.value - min) / range) * (canvas.height - 20);
        i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    });
    ctx.strokeStyle = "#1a7f37";
    ctx.lineWidth = 2;
    ctx.stroke();
}

async function showHistory(variableId, title) {
    const section = document.getElementById("chart-section");
    document.getElementById("chart-title").textContent = `History: ${title}`;
    section.style.display = "block";
    try {
        const points = await fetchJSON(`/api/history/${variableId}?hours=24`);
        drawSparkline(document.getElementById("chart-canvas"), points);
    } catch (e) {
        // ignore
    }
}

document.getElementById("points-filter").addEventListener("input", renderPoints);

document.querySelectorAll("button[data-mode-group]").forEach((btn) => {
    btn.addEventListener("click", async () => {
        const group = btn.dataset.modeGroup;
        const value = btn.dataset.value;
        if (!confirm(`Set ${group} mode to "${value}" on the heat pump?`)) return;
        const endpoint = group === "aid" ? "/api/mode/aid" : "/api/mode/smart";
        const body = group === "aid" ? { aidMode: value } : { smartMode: value };
        try {
            await fetchJSON(endpoint, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body),
            });
            alert("Mode updated.");
        } catch (e) {
            alert("Failed to update mode: " + e.message);
        }
    });
});

function tick() {
    refreshStatus();
    refreshNotifications();
    refreshPoints();
}

tick();
setInterval(tick, REFRESH_MS);
