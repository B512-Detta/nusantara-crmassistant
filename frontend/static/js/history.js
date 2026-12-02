// Halaman History (admin): riwayat chat dikelompokkan per user.
(() => {
    const page = document.getElementById("history-page");
    const KIND = page.dataset.kind;
    const groupsEl = document.getElementById("history-groups");
    const summaryEl = document.getElementById("history-summary");
    const form = document.getElementById("history-filter");

    const FILTER_LABELS = {
        gender: "Gender", age_min: "Umur min", age_max: "Umur maks", pekerjaan: "Pekerjaan",
        pengeluaran_min: "Pengeluaran >", last_segment: "Segmen", last_series: "Series", kota: "Kota",
        region: "Region", payment_method: "Pembayaran", lunas_only: "Lunas saja",
        buying_cycle_status: "Buying cycle", propensity_min: "Propensity min", limit: "Limit",
        last_n_months: "N bulan terakhir", date_from: "Dari", date_to: "Sampai", alasan_drop: "Alasan drop",
        model_diminati: "Model diminati", sumber_lead: "Sumber lead", rencana_bayar: "Rencana bayar", dealer_code: "Dealer",
    };

    const el = (tag, cls, text) => {
        const e = document.createElement(tag);
        if (cls) e.className = cls;
        if (text !== undefined) e.textContent = text;
        return e;
    };
    const fmtDate = s => new Date(s).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" });

    function filterChips(filter) {
        const wrap = el("div", "chips");
        Object.entries(filter || {}).forEach(([k, v]) => {
            const val = Array.isArray(v) ? v.join(", ") : (k === "pengeluaran_min" ? "Rp" + Number(v).toLocaleString("id-ID") : String(v));
            wrap.appendChild(el("span", "chip", `${FILTER_LABELS[k] || k}: ${val}`));
        });
        return wrap;
    }

    function renderItem(it) {
        const item = el("div", "h-item");
        const head = el("div", "h-item-head");
        head.appendChild(el("span", "h-time", fmtDate(it.created_at)));
        if (it.total !== null && it.total !== undefined) {
            head.appendChild(el("span", "chip chip-blue", `${it.total} cocok · ${it.shown} ditampilkan`));
        }
        item.appendChild(head);
        item.appendChild(el("div", "h-q", "❓ " + it.question));
        item.appendChild(el("div", "h-a", it.answer));
        if (it.filter && Object.keys(it.filter).length) item.appendChild(filterChips(it.filter));
        return item;
    }

    function renderGroup(g, open) {
        const det = el("details", "h-group");
        det.open = open;
        const sum = el("summary");
        const avatar = el("span", "h-avatar", (g.nama || g.username).charAt(0).toUpperCase());
        const who = el("span", "h-who");
        who.appendChild(el("strong", null, g.nama));
        who.appendChild(el("span", "muted", ` @${g.username}`));
        if (g.role) {
            const badge = el("span", `role-badge role-${g.role}`, g.role);
            who.appendChild(badge);
        } else {
            who.appendChild(el("span", "role-badge", "user dihapus"));
        }
        const meta = el("span", "h-meta", `${g.count} chat · terakhir ${fmtDate(g.last_at)}`);
        sum.append(avatar, who, meta);
        det.appendChild(sum);
        const list = el("div", "h-list");
        g.items.forEach(it => list.appendChild(renderItem(it)));
        det.appendChild(list);
        return det;
    }

    async function load() {
        const params = new URLSearchParams();
        const q = document.getElementById("h-q").value.trim();
        const from = document.getElementById("h-from").value;
        const to = document.getElementById("h-to").value;
        if (q) params.set("q", q);
        if (from) params.set("date_from", from);
        if (to) params.set("date_to", to);
        groupsEl.innerHTML = '<p class="muted">Memuat...</p>';
        try {
            const resp = await fetch(`${PREFIX}/api/history/${KIND}?${params}`);
            const data = await resp.json();
            if (!resp.ok) throw new Error(data.error || resp.statusText);
            groupsEl.innerHTML = "";
            const total = data.groups.reduce((n, g) => n + g.count, 0);
            summaryEl.textContent = data.groups.length ? `${data.groups.length} user · ${total} chat` : "";
            if (!data.groups.length) {
                groupsEl.innerHTML = '<div class="empty-state"><i class="bi bi-inbox"></i>Belum ada riwayat chat.</div>';
                return;
            }
            data.groups.forEach((g, i) => groupsEl.appendChild(renderGroup(g, i === 0)));
        } catch (e) {
            groupsEl.innerHTML = "";
            groupsEl.appendChild(el("p", "error-text", "Gagal memuat: " + e.message));
        }
    }

    form.addEventListener("submit", e => { e.preventDefault(); load(); });
    load();
})();
