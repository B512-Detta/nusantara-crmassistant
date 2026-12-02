// Fitur 2 (Approach Prospect Drop): tampilan jawaban lead drop + tombol kirim promo via WA (simulasi).
// Dimuat sebelum chat.js; memakai helper dari window.ChatKit (diisi chat.js). Dipanggil chat.js lewat window.DropUI.
(() => {
    const LABELS = {
        lead_id: "ID Lead", nama: "Nama", umur: "Umur", pekerjaan: "Pekerjaan", kota: "Kota",
        model_diminati: "Model Diminati", sumber_lead: "Sumber Lead", rencana_bayar: "Rencana Bayar",
        tahap_terakhir: "Tahap Terakhir", alasan_drop: "Alasan Drop", tanggal_lead: "Tgl Lead",
        tanggal_update: "Tgl Drop", no_hp: "No HP", dealer_code: "Dealer", promo_id: "ID Promo", nama_promo: "Promo",
        skor_kemiripan: "Skor Kemiripan (%)", atribut_cocok: "Atribut Cocok",
    };
    const HIDDEN = ["pesan_wa", "catatan_sales"];  // tidak ditampilkan di tabel

    const kit = () => window.ChatKit;

    function filterText(f) {
        if (!f) return "";
        const parts = [`Periode: ${f.periode}${f.periode_default ? " (default 3 bulan terakhir)" : ""}`];
        Object.entries(f).forEach(([k, v]) => {
            if (k === "periode" || k === "periode_default") return;
            parts.push(`${LABELS[k] || k}: ${Array.isArray(v) ? v.join(", ") : v}`);
        });
        return parts.join(" · ");
    }

    // urutan kolom tabel (Flask mengurutkan kunci JSON secara abjad, jadi urutan ditetapkan di sini)
    const COLUMN_ORDER = ["lead_id", "nama", "skor_kemiripan", "atribut_cocok", "umur", "pekerjaan", "kota", "model_diminati",
        "sumber_lead", "rencana_bayar", "tahap_terakhir", "alasan_drop", "nama_promo", "promo_id",
        "tanggal_lead", "tanggal_update", "dealer_code", "no_hp"];

    function tableRows(rows) {
        const rank = k => { const i = COLUMN_ORDER.indexOf(k); return i < 0 ? COLUMN_ORDER.length : i; };
        return rows.map(r => Object.fromEntries(
            Object.keys(r).filter(k => !HIDDEN.includes(k)).sort((a, b) => rank(a) - rank(b)).map(k => [LABELS[k] || k, r[k]])));
    }

    // label sumbu pendek supaya tidak terpotong; label lengkap muncul saat kursor di atas batang
    const juta = n => String(Math.round(Number(n.replace(/\./g, "")) / 1e5) / 10).replace(".", ",");
    function shortLabel(v) {
        const t = String(v);
        if (t.includes("Rp")) {
            const nums = t.match(/[\d.]+/g) || [];
            if (t.startsWith("<")) return `< ${juta(nums[0])} jt`;
            if (t.startsWith(">")) return `> ${juta(nums[0])} jt`;
            if (nums.length === 2) return `${juta(nums[0])}-${juta(nums[1])} jt`;
        }
        return t.length > 16 ? t.slice(0, 15) + "…" : t;
    }

    const COLORS = { drop: "#f4a261", deal: "#4361ee" };

    function barChart(title, counts, color = COLORS.drop, top = 8) {
        const entries = Object.entries(counts || {}).slice(0, top);
        return {
            title, yTitle: "Jumlah lead", barmode: "group",
            traces: [{ type: "bar", name: "Lead drop", x: entries.map(e => shortLabel(e[0])), hovertext: entries.map(e => e[0]),
                hoverinfo: "text+y", y: entries.map(e => e[1]), marker: { color } }],
        };
    }

    function trendChart(counts) {
        const entries = Object.entries(counts || {});
        return {
            title: "Tren lead drop per bulan", yTitle: "Jumlah lead",
            traces: [{ type: "scatter", mode: "lines+markers", name: "Lead drop", x: entries.map(e => e[0]), y: entries.map(e => e[1]), line: { color: COLORS.drop } }],
        };
    }

    // grid chart: 2 kolom di layar lebar (min 480px per chart); di-resize setelah terpasang agar lebarnya pas
    function chartGrid(bubble, charts) {
        const grid = kit().el("div");
        grid.style.cssText = "display:grid;grid-template-columns:repeat(auto-fit,minmax(480px,1fr));gap:.8rem;";
        bubble.appendChild(grid);
        charts.forEach(c => kit().addChart(grid, c));
        setTimeout(() => grid.querySelectorAll(".chat-chart").forEach(d => window.Plotly && Plotly.Plots.resize(d)), 60);
    }

    function summaryCharts(summary) {
        return [
            barChart("Lead drop per alasan drop", summary.per_alasan_drop),
            barChart("Lead drop per kota", summary.per_kota),
            barChart("Lead drop per sumber lead", summary.per_sumber_lead),
            trendChart(summary.tren_bulanan),
        ];
    }

    // perbandingan Deal vs Drop (% dari masing-masing kelompok) untuk 3 atribut dengan selisih terbesar
    function comparisonCharts(comparison) {
        return Object.values(comparison).sort((a, b) => b.gap - a.gap).slice(0, 3).map(c => ({
            title: `${c.label}: Deal vs Drop`, yTitle: "% dari kelompok", barmode: "group",
            traces: [
                { type: "bar", name: "Deal (pembeli)", x: c.nilai.map(v => shortLabel(v.nilai)), hovertext: c.nilai.map(v => v.nilai),
                  hoverinfo: "text+y", y: c.nilai.map(v => v.pct_deal), marker: { color: COLORS.deal } },
                { type: "bar", name: "Drop", x: c.nilai.map(v => shortLabel(v.nilai)), hovertext: c.nilai.map(v => v.nilai),
                  hoverinfo: "text+y", y: c.nilai.map(v => v.pct_drop), marker: { color: COLORS.drop } },
            ],
        }));
    }

    function baselineText(a) {
        const b = a.baseline;
        const prof = Object.entries(a.profil_dominan).map(([k, v]) => `${k}: ${v.nilai} (${v.pct}%)`).join(" · ");
        return `Baseline Deal: ${b.periode}${b.sama_dengan_periode_drop ? " (sama dengan periode drop)" : ""}, ` +
            `${b.total_deal} Deal vs ${b.total_drop} Drop. Profil dominan pembeli — ${prof}`;
    }

    function addDrafts(bubble, rows) {
        const { el } = kit();
        const items = rows.filter(r => r.pesan_wa);
        const det = el("details", "chat-drafts");
        det.appendChild(el("summary", null, `Lihat draf pesan WA (${items.length} lead)`));
        items.forEach(r => {
            const p = el("p");
            p.appendChild(el("strong", null, `${r.nama} — ${r.nama_promo}: `));
            p.appendChild(document.createTextNode(r.pesan_wa));
            det.appendChild(p);
        });
        bubble.appendChild(det);
    }

    function addSendWaButton(bubble, rows) {
        const { el } = kit();
        const items = rows.filter(r => r.pesan_wa && r.promo_id)
            .map(r => ({ lead_id: r.lead_id, promo_id: r.promo_id, pesan: r.pesan_wa }));
        if (!items.length) return;
        const btn = el("button", "btn btn-small btn-excel");
        btn.innerHTML = `<i class="bi bi-whatsapp"></i> Kirim promo via WA (simulasi) ke ${items.length} lead`;
        const status = el("div", "chat-meta");
        btn.onclick = async () => {
            if (!confirm(`Kirim ${items.length} pesan promo? (Simulasi: tidak ada WhatsApp sungguhan yang terkirim)`)) return;
            btn.disabled = true;
            try {
                const resp = await fetch(PREFIX + "/api/drop/send-wa", {
                    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ items }),
                });
                const data = await resp.json();
                if (!resp.ok) throw new Error(data.error || resp.statusText);
                const first = data.results[0] || {};
                status.textContent = `✅ ${data.sent} pesan tercatat "${first.status}" pada ${first.waktu}. Riwayat: data/output/wa_log.jsonl`;
            } catch (e) {
                btn.disabled = false;
                status.textContent = "⚠️ Gagal mengirim: " + e.message;
            }
        };
        bubble.appendChild(btn);
        bubble.appendChild(status);
    }

    function render(bubble, data) {
        const { el, renderText, addTable, addExcelButton, scrollDown } = kit();
        bubble.textContent = "";
        renderText(bubble, data.answer);
        const rows = data.rows || [];
        if (rows.length) {
            bubble.appendChild(el("div", "chat-meta",
                `Menampilkan ${rows.length} dari ${data.total} lead drop. ${filterText(data.filter)}`));
            if (data.analysis) {
                bubble.appendChild(el("div", "chat-meta", baselineText(data.analysis)));
                chartGrid(bubble, comparisonCharts(data.analysis.perbandingan));
            } else if (data.summary && data.summary.per_alasan_drop && !data.has_promo) {
                chartGrid(bubble, summaryCharts(data.summary));
            }
            const table = tableRows(rows);
            addTable(bubble, table);
            if (data.has_promo) { addDrafts(bubble, rows); addSendWaButton(bubble, rows); }
            else addExcelButton(bubble, table);
        }
        scrollDown();
    }

    async function send(text, bubble) {
        const resp = await fetch(PREFIX + "/api/drop/chat", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ message: text }),
        });
        if (resp.status === 401) { window.location.href = PREFIX + "/login"; return; }
        const data = await resp.json();
        if (!resp.ok) kit().addError(bubble, data.error || "Terjadi kesalahan");
        else render(bubble, data);
    }

    // Riwayat dari Postgres hanya menyimpan teks + filter (sama seperti fitur 1). Tabel & grafik dimuat ulang
    // dengan menjalankan filternya lagi. Draf pesan WA tidak disimpan: minta lagi di chat bila perlu.
    function addRerunButton(bubble, answer, filter) {
        const btn = kit().el("button", "btn btn-small btn-rerun");
        btn.innerHTML = '<i class="bi bi-table"></i> Tampilkan tabel & grafik';
        btn.onclick = async () => {
            btn.disabled = true;
            btn.textContent = "Memuat...";
            try {
                const resp = await fetch(PREFIX + "/api/drop/rerun", {
                    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ filter }),
                });
                const data = await resp.json();
                if (!resp.ok) throw new Error(data.error || resp.statusText);
                render(bubble, { ...data, answer });
            } catch (e) {
                btn.disabled = false;
                btn.textContent = "Gagal memuat, coba lagi";
            }
        };
        bubble.appendChild(btn);
    }

    async function loadHistory() {
        try {
            const resp = await fetch(PREFIX + "/api/drop/history");
            if (!resp.ok) return;
            const { history } = await resp.json();
            history.forEach(it => {
                kit().addUser(it.question);
                const bubble = kit().addRow("bot");
                kit().renderText(bubble, it.answer);
                if (it.filter && it.shown) addRerunButton(bubble, it.answer, it.filter);
            });
            kit().scrollDown();
        } catch (e) {
            console.warn("Gagal memuat riwayat:", e);
        }
    }

    window.DropUI = { send, loadHistory };
})();
