// Status page: refresh the health data from /status.json every 60s.
const overall = document.getElementById("status-overall");
const list = document.getElementById("status-checks");
const meta = document.getElementById("status-meta");
const style = document.createElement("style");
style.textContent =
  "li.bad { color: var(--danger); } li.good { color: var(--accent); }";
document.head.append(style);

async function refresh() {
  try {
    const r = await fetch("/status.json", { cache: "no-store" });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const d = await r.json();
    overall.textContent = d.all_ok ? "🟢 Все системы работают" : "🔴 Есть сбои";
    overall.style.color = d.all_ok ? "var(--accent)" : "var(--danger)";
    list.innerHTML = "";
    for (const c of d.checks) {
      const li = document.createElement("li");
      li.className = c.ok ? "good" : "bad";
      li.textContent =
        (c.ok ? "🟢" : "🔴") + " " + c.name + " — " + c.latency_ms + " мс";
      list.append(li);
    }
    meta.textContent =
      "Доступность за 30 дней: " + d.uptime_30d + "%. Обновлено: " +
      new Date(d.updated_at * 1000).toLocaleString("ru-RU") + ".";
  } catch (e) {
    overall.textContent = "Не удалось получить статус";
  }
}
refresh();
setInterval(refresh, 60000);
