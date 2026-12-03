// UI chat (JS biasa). Semua request lewat Flask (PREFIX + "/api/..."), Flask yang meneruskan ke backend.
(() => {
    const KIND = document.querySelector(".chat-wrap").dataset.kind;
    const box = document.getElementById("messages");
    const hero = document.getElementById("hero");
    const form = document.getElementById("chat-form");
    const input = document.getElementById("chat-text");
    const sendBtn = document.getElementById("send-btn");

    const TABLE_LABELS = {
        customer_id: "ID", nama: "Nama", gender: "Gender", umur: "Umur", pekerjaan: "Pekerjaan",
        kota: "Kota", last_series: "Series Terakhir", last_purchase_date: "Tgl Beli Terakhir",
        next_purchase_date: "Perkiraan Beli Lagi", buying_cycle_status: "Buying Cycle",
        propensity: "Propensity", urgency_score: "Skor Urgensi", no_hp: "No HP", dealer_name: "Dealer",
        ranking: "Ranking", kategori_prioritas: "Prioritas", tujuan_approach: "Tujuan Approach", last_payment_method: "Metode Bayar",
        umur_motor_tahun: "Umur Motor (th)", sisa_tenor_bulan: "Sisa Tenor (bln)", last_installment: "Cicilan Lama",
        promo_sebelumnya: "Promo Sebelumnya", estimasi_gaji: "Estimasi Gaji", cicilan_maks: "Cicilan Maks",
        offering: "Offering", promo_disarankan: "Promo Disarankan",
    };
    const CYCLE_COLORS = { Hot: "#e63946", Medium: "#f4a261", Low: "#4361ee" };

    // ── helper DOM ─────────────────────────────────────────
    const el = (tag, cls, text) => {
        const e = document.createElement(tag);
        if (cls) e.className = cls;
        if (text !== undefined) e.textContent = text;
        return e;
    };
    const scrollDown = () => { box.scrollTop = box.scrollHeight; };

    // teks aman (textContent) + dukungan **tebal** sederhana
    function renderText(target, text) {
        String(text).split(/(\*\*[^*]+\*\*)/g).forEach(part => {
            if (part.startsWith("**") && part.endsWith("**")) target.appendChild(el("strong", null, part.slice(2, -2)));
            else target.appendChild(document.createTextNode(part));
        });
    }

    function addRow(role) {
        hero.style.display = "none";
        const row = el("div", "msg " + role);
        const bubble = el("div", "bubble");
        row.appendChild(bubble);
        box.appendChild(row);
        return bubble;
    }

    function addUser(text) {
        renderText(addRow("user"), text);
        scrollDown();
    }

    // ── komponen jawaban ────────────────────────────────────
    function chartCustomers(rows) {
        const cities = [...new Set(rows.map(r => r.kota))];
        const count = c => cities.map(k => rows.filter(r => r.kota === k && r.buying_cycle_status === c).length);
        cities.sort((a, b) => rows.filter(r => r.kota === b).length - rows.filter(r => r.kota === a).length);
        const traces = ["Hot", "Medium", "Low"].map(c => ({
            type: "bar", name: c, x: cities, y: count(c), marker: { color: CYCLE_COLORS[c] },
        }));
        return { traces, title: "Sebaran customer per kota & status buying cycle", yTitle: "Jumlah customer" };
    }

    function addChart(bubble, { traces, title, yTitle, barmode = "stack" }) {
        const div = el("div", "chat-chart");
        bubble.appendChild(div);
        Plotly.newPlot(div, traces, {
            title: { text: title, font: { size: 14 } }, barmode,
            margin: { l: 50, r: 20, t: 50, b: 90 }, font: { family: "Inter, sans-serif" },
            yaxis: { title: yTitle }, legend: { orientation: "h", y: 1.12 },
        }, { displaylogo: false, responsive: true });
    }

    function labeledRows(rows) {
        return rows.map(r => Object.fromEntries(Object.entries(r).map(([k, v]) => [TABLE_LABELS[k] || k, v])));
    }

    function addTable(bubble, rows) {
        const wrap = el("div", "chat-table");
        const table = el("table");
        const cols = Object.keys(rows[0]);
        const head = table.createTHead().insertRow();
        cols.forEach(c => head.appendChild(el("th", null, c)));
        const body = table.createTBody();
        rows.forEach(r => {
            const tr = body.insertRow();
            cols.forEach(c => { tr.insertCell().textContent = r[c] ?? ""; });
        });
        wrap.appendChild(table);
        bubble.appendChild(wrap);
    }

    function addExcelButton(bubble, rows) {
        const btn = el("button", "btn btn-small btn-excel");
        btn.innerHTML = '<i class="bi bi-file-earmark-excel-fill"></i> Download Excel';
        btn.onclick = async () => {
            btn.disabled = true;
            try {
                const resp = await fetch(PREFIX + "/api/export/excel", {
                    method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ rows }),
                });
                if (!resp.ok) throw new Error((await resp.json()).error || resp.statusText);
                const name = (resp.headers.get("content-disposition") || "").split('filename="')[1]?.replace('"', "")
                    || "retargeting.xlsx";
                const url = URL.createObjectURL(await resp.blob());
                const a = Object.assign(document.createElement("a"), { href: url, download: name });
                a.click();
                URL.revokeObjectURL(url);
            } catch (e) {
                alert("Gagal membuat Excel: " + e.message);
            } finally {
                btn.disabled = false;
            }
        };
        bubble.appendChild(btn);
    }

    function addEmailButton(bubble, rows) {
        const btn = el("button", "btn btn-small btn-email");
        btn.innerHTML = '<i class="bi bi-envelope-fill"></i> Kirim Email';
        btn.style.marginLeft = "8px";
        btn.onclick = async () => {
            const to = prompt("Kirim data (lampiran Excel) ke email (pisahkan dengan koma):");
            if (!to || !to.trim()) return;
            btn.disabled = true;
            try {
                const resp = await fetch(PREFIX + "/api/export/email", {
                    method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ to, rows }),
                });
                const data = await resp.json().catch(() => ({}));
                if (!resp.ok) throw new Error(data.error || data.detail || resp.statusText);
                alert(data.info || "Email terkirim.");
            } catch (e) {
                alert("Gagal kirim email: " + e.message);
            } finally {
                btn.disabled = false;
            }
        };
        bubble.appendChild(btn);
    }

    function appendResults(bubble, rows) {
        if (!rows || !rows.length) return;
        const labeled = labeledRows(rows);
        bubble.appendChild(el("div", "chat-meta", `Menampilkan ${rows.length} customer, diurutkan skor urgensi.`));
        addChart(bubble, chartCustomers(rows));
        addTable(bubble, labeled);
        addExcelButton(bubble, labeled);
        addEmailButton(bubble, labeled);
    }

    function addRetargetingAnswer(bubble, answer, rows) {
        bubble.textContent = "";
        renderText(bubble, answer);
        appendResults(bubble, rows);
        scrollDown();
    }

    function addError(bubble, msg) {
        bubble.textContent = "⚠️ " + msg;
        bubble.classList.add("error");
        scrollDown();
    }

    // ── approach: masih data statis (fitur 2 belum ada di backend) ──
    function addApproachStatic(bubble) {
        bubble.textContent = "";
        renderText(bubble, "Prospect yang drop paling banyak ada di segmen **30-39 tahun**, dan segmen ini juga yang " +
            "paling banyak membeli secara historis (data statis).");
        const ages = ["20-29", "30-39", "40-49"];
        addChart(bubble, {
            title: "Prospect drop vs buyer historis per segmen umur", yTitle: "Jumlah", barmode: "group",
            traces: [
                { type: "bar", name: "Buyer historis", x: ages, y: [120, 210, 95], marker: { color: "#4361ee" } },
                { type: "bar", name: "Prospect drop", x: ages, y: [45, 80, 30], marker: { color: "#f4a261" } },
            ],
        });
        scrollDown();
    }

    // helper dibagikan ke modul fitur 2 (drop.js)
    window.ChatKit = { el, renderText, addRow, addUser, addChart, addTable, addExcelButton, addError, scrollDown };

    // ── kirim pesan ─────────────────────────────────────────
    let busy = false;

    async function send() {
        const text = input.value.trim();
        if (!text || busy) return;
        busy = true;
        sendBtn.disabled = true;
        input.value = "";
        autoGrow();
        addUser(text);
        const bubble = addRow("bot");
        bubble.innerHTML = '<span class="typing"><span></span><span></span><span></span></span> Sedang memproses...';
        scrollDown();

        try {
            if (KIND === "approach" && window.DropUI) {
                await window.DropUI.send(text, bubble);  // fitur 2: lihat drop.js
            } else if (KIND === "retargeting") {
                const resp = await fetch(PREFIX + "/api/retargeting/chat", {
                    method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ message: text }),
                });
                if (resp.status === 401) { window.location.href = PREFIX + "/login"; return; }
                const data = await resp.json();
                if (!resp.ok) addError(bubble, data.error || "Terjadi kesalahan");
                else addRetargetingAnswer(bubble, data.answer, data.rows);
            } else {
                await new Promise(r => setTimeout(r, 400));
                addApproachStatic(bubble);
            }
        } catch (e) {
            addError(bubble, "Network error: " + e.message);
        } finally {
            busy = false;
            sendBtn.disabled = false;
            input.focus();
        }
    }

    // Riwayat dari Postgres hanya menyimpan teks + filter. Tabel/grafik ditampilkan ulang dengan
    // menjalankan filternya lagi saat tombol diklik (data bisa sedikit berbeda bila data customer berubah).
    function addRerunButton(bubble, filter) {
        const btn = el("button", "btn btn-small btn-rerun");
        btn.innerHTML = '<i class="bi bi-table"></i> Tampilkan tabel & grafik';
        btn.onclick = async () => {
            btn.disabled = true;
            btn.textContent = "Memuat...";
            try {
                const resp = await fetch(PREFIX + "/api/retargeting/rerun", {
                    method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ filter }),
                });
                const data = await resp.json();
                if (!resp.ok) throw new Error(data.error || resp.statusText);
                btn.remove();
                appendResults(bubble, data.rows);
            } catch (e) {
                btn.disabled = false;
                btn.textContent = "Gagal memuat, coba lagi";
            }
        };
        bubble.appendChild(btn);
    }

    async function loadHistory() {
        if (KIND === "approach" && window.DropUI) return window.DropUI.loadHistory();
        if (KIND !== "retargeting") return;
        try {
            const resp = await fetch(PREFIX + "/api/retargeting/history");
            if (!resp.ok) return;
            const { history } = await resp.json();
            history.forEach(it => {
                addUser(it.question);
                const bubble = addRow("bot");
                renderText(bubble, it.answer);
                if (it.filter && it.shown) addRerunButton(bubble, it.filter);
            });
            scrollDown();
        } catch (e) {
            console.warn("Gagal memuat riwayat:", e);
        }
    }

    function autoGrow() {
        input.style.height = "auto";
        input.style.height = Math.min(input.scrollHeight, 140) + "px";
    }

    form.addEventListener("submit", e => { e.preventDefault(); send(); });
    input.addEventListener("keydown", e => {
        if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
    });
    input.addEventListener("input", autoGrow);
    loadHistory();
})();
