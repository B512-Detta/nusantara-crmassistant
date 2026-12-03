// Dashboard Drop Leads: Bulan A vs Bulan B (+ filter dealer & kota).
(() => {
    const $ = id => document.getElementById(id);
    const COLOR_A = "#64b5f6", COLOR_B = "#7b7bff";
    const BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus",
        "September", "Oktober", "November", "Desember"];
    const label = m => { const [y, mo] = m.split("-"); return `${BULAN[+mo - 1]} ${y}`; };
    const short = m => { const [y, mo] = m.split("-"); return `${BULAN[+mo - 1].slice(0, 3)} ${y}`; };
    const fmt = n => Number(n).toLocaleString("id-ID");

    function opt(sel, value, text) {
        const o = document.createElement("option");
        o.value = value; o.textContent = text;
        sel.appendChild(o);
    }

    const CARDS = [
        { key: "total", title: "Total Leads", icon: "bi-person-lines-fill" },
        { key: "drop", title: "Total Drop", icon: "bi-x-octagon", sub: c => `Drop rate ${c.drop_rate}%` },
        { key: "conversion", title: "Conversion Rate", icon: "bi-graph-up-arrow", pct: true,
          sub: c => `${fmt(c.deal)} deal` },
        { key: "follow_up", title: "Masih Follow Up", icon: "bi-telephone-forward", sub: () => "Masih bisa diselamatkan" },
    ];

    function renderCards(d) {
        const wrap = $("dash-cards");
        wrap.innerHTML = "";
        CARDS.forEach(c => {
            const card = document.createElement("div");
            card.className = "dash-card";
            const val = x => c.pct ? `${x[c.key]}%` : fmt(x[c.key]);
            card.innerHTML = `<h3><span class="dash-icon"><i class="bi ${c.icon}"></i></span></h3>
                <div class="dash-cols">
                    <div><small></small><strong></strong><em></em></div>
                    <div><small></small><strong></strong><em></em></div>
                </div>`;
            card.querySelector("h3").append(c.title);
            [["a", d.month_a], ["b", d.month_b]].forEach(([k, m], i) => {
                const col = card.querySelectorAll(".dash-cols > div")[i];
                col.querySelector("small").textContent = label(m);
                col.querySelector("strong").textContent = val(d.cards[k]);
                col.querySelector("em").textContent = c.sub ? c.sub(d.cards[k]) : "";
            });
            wrap.appendChild(card);
        });
    }

    function bars(div, rows, d, { horizontal = false, height } = {}) {
        if (!rows.length) { $(div).innerHTML = '<p class="muted">Tidak ada data.</p>'; return; }
        const labels = rows.map(r => r.label);
        const mk = (k, m, color) => horizontal
            ? { type: "bar", orientation: "h", name: label(m), y: labels, x: rows.map(r => r[k]), marker: { color },
                text: rows.map(r => r[k]), textposition: "outside", cliponaxis: false }
            : { type: "bar", name: label(m), x: labels, y: rows.map(r => r[k]), marker: { color },
                text: rows.map(r => r[k]), textposition: "outside", cliponaxis: false };
        Plotly.newPlot($(div), [mk("a", d.month_a, COLOR_A), mk("b", d.month_b, COLOR_B)], {
            barmode: "group", height,
            margin: horizontal ? { l: 200, r: 20, t: 10, b: 40 } : { l: 40, r: 10, t: 10, b: 90 },
            font: { family: "Inter, sans-serif", size: 11 },
            legend: { orientation: "h", y: horizontal ? -0.08 : -0.35 },
            yaxis: horizontal ? { autorange: "reversed" } : {},
        }, { displaylogo: false, responsive: true });
    }

    const LAYOUT = { font: { family: "Inter, sans-serif", size: 11 } };
    const CONFIG = { displaylogo: false, responsive: true };

    // Funnel: lebar batang = jumlah drop di tiap tahap
    function funnel(div, rows, d) {
        if (!rows.length) { $(div).innerHTML = '<p class="muted">Tidak ada data.</p>'; return; }
        const mk = (k, m, color) => ({ type: "funnel", name: label(m), y: rows.map(r => r.label),
            x: rows.map(r => r[k]), marker: { color }, textinfo: "value" });
        Plotly.newPlot($(div), [mk("a", d.month_a, COLOR_A), mk("b", d.month_b, COLOR_B)], {
            ...LAYOUT, margin: { l: 120, r: 10, t: 10, b: 30 }, legend: { orientation: "h", y: -0.1 },
        }, CONFIG);
    }

    // Dua donut berdampingan: porsi drop per segmen umur bulan A dan B
    const PIE_COLORS = ["#4361ee", "#64b5f6", "#7b7bff", "#f4a261", "#2a9d8f", "#e76f51", "#8d99ae", "#e9c46a"];
    function donuts(div, rows, d) {
        if (!rows.length) { $(div).innerHTML = '<p class="muted">Tidak ada data.</p>'; return; }
        const mk = (k, m, x0, x1) => ({ type: "pie", hole: .55, name: label(m), labels: rows.map(r => r.label),
            values: rows.map(r => r[k]), domain: { x: [x0, x1] }, sort: false, textinfo: "percent",
            marker: { colors: PIE_COLORS }, title: { text: short(m), font: { size: 12 } } });
        Plotly.newPlot($(div), [mk("a", d.month_a, 0, .48), mk("b", d.month_b, .52, 1)], {
            ...LAYOUT, margin: { l: 10, r: 10, t: 10, b: 10 }, legend: { orientation: "h", y: -0.05 },
        }, CONFIG);
    }

    function renderPromos(d) {
        const box = $("promo-list");
        box.innerHTML = "";
        d.reasons.filter(r => r.promo).slice(0, 3).forEach(r => {
            const chip = document.createElement("span");
            chip.className = "dash-promo";
            chip.textContent = `${r.label} → ${r.promo}`;
            box.appendChild(chip);
        });
        if (box.children.length) box.prepend(Object.assign(document.createElement("small"),
            { className: "muted", textContent: `Promo yang disarankan untuk 3 alasan teratas ${label(d.month_b)}:` }));
    }

    async function load() {
        $("dash-error").textContent = "";
        const dash = document.querySelector(".dash");
        dash.classList.add("dash-loading");
        if (!$("dash-cards").children.length)
            $("dash-cards").innerHTML = '<div class="dash-card dash-placeholder"></div>'.repeat(4);
        const p =new URLSearchParams({ month_a: $("f-a").value, month_b: $("f-b").value });
        if ($("f-dealer").value) p.set("dealer", $("f-dealer").value);
        if ($("f-kota").value) p.set("kota", $("f-kota").value);
        try {
            const resp = await fetch(`${PREFIX}/api/dashboard/drop-leads?${p}`);
            const d = await resp.json();
            if (!resp.ok) throw new Error(d.error || resp.statusText);
            // urutkan berdasarkan bulan terbaru (B) — itu yang ditindaklanjuti
            d.reasons.sort((x, y) => y.b - x.b || y.a - x.a);
            d.dealers.sort((x, y) => y.b - x.b || y.a - x.a);
            renderCards(d);
            bars("ch-reasons", d.reasons, d, { horizontal: true, height: Math.max(320, d.reasons.length * 40) });
            renderPromos(d);
            bars("ch-funnel", d.funnel, d, { height: 340 });
            donuts("ch-ages", d.ages, d);
            bars("ch-dealers", d.dealers, d, { horizontal: true, height: Math.max(320, d.dealers.length * 34) });
        } catch (e) {
            $("dash-error").textContent = "Gagal memuat dashboard: " + e.message;
        } finally {
            dash.classList.remove("dash-loading");
        }
    }

    async function init() {
        document.querySelector(".dash").classList.add("dash-loading");
        $("dash-cards").innerHTML = '<div class="dash-card dash-placeholder"></div>'.repeat(4);
        try {
            const resp = await fetch(`${PREFIX}/api/dashboard/drop-leads/options`);
            const o = await resp.json();
            if (!resp.ok) throw new Error(o.error || resp.statusText);
            o.months.forEach(m => { opt($("f-a"), m, short(m)); opt($("f-b"), m, short(m)); });
            o.dealers.forEach(x => opt($("f-dealer"), x.dealer_code, x.dealer_name));
            o.kota.forEach(k => opt($("f-kota"), k, k));
            const n = o.months.length;
            $("f-b").value = o.months[n - 1];          // default: 2 bulan terakhir
            $("f-a").value = o.months[Math.max(0, n - 2)];
            ["f-a", "f-b", "f-dealer", "f-kota"].forEach(id => $(id).addEventListener("change", load));
            load();
        } catch (e) {
            $("dash-error").textContent = "Gagal memuat filter: " + e.message;
            document.querySelector(".dash").classList.remove("dash-loading");
        }
    }
    init();
})();
