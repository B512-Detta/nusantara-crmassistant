// Maintenance user (CRUD). Semua request lewat Flask (hanya admin).
(() => {
    const rowsEl = document.getElementById("user-rows");
    const search = document.getElementById("user-search");
    const modal = document.getElementById("user-modal");
    const form = document.getElementById("user-form");
    const errEl = document.getElementById("form-error");
    const f = id => document.getElementById(id);
    let users = [];
    let editing = null; // username yang sedang diubah, null = tambah

    async function api(method, path, body) {
        const resp = await fetch(PREFIX + "/api" + path, {
            method, headers: { "Content-Type": "application/json" },
            body: body ? JSON.stringify(body) : undefined,
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) throw new Error(data.error || resp.statusText);
        return data;
    }

    const td = (text, cls) => { const c = document.createElement("td"); c.textContent = text; if (cls) c.className = cls; return c; };
    const fmtDate = s => s ? new Date(s).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" }) : "-";

    function render() {
        const q = search.value.trim().toLowerCase();
        const list = users.filter(u => !q || u.username.toLowerCase().includes(q) || u.nama.toLowerCase().includes(q));
        rowsEl.innerHTML = "";
        if (!list.length) {
            const tr = rowsEl.insertRow();
            tr.appendChild(td("Tidak ada user", "muted")).colSpan = 6;
            return;
        }
        list.forEach(u => {
            const tr = rowsEl.insertRow();
            tr.appendChild(td(u.username + (u.username === CURRENT_USERNAME ? " (kamu)" : "")));
            tr.appendChild(td(u.nama));
            const role = td(""); role.innerHTML = `<span class="role-badge role-${u.role}">${u.role}</span>`; tr.appendChild(role);
            const st = td(""); st.innerHTML = u.is_active ? '<span class="status on">Aktif</span>' : '<span class="status off">Nonaktif</span>'; tr.appendChild(st);
            tr.appendChild(td(fmtDate(u.created_at)));
            const act = td("");
            const edit = Object.assign(document.createElement("button"), { className: "icon-btn", title: "Ubah", innerHTML: '<i class="bi bi-pencil-square"></i>' });
            edit.onclick = () => openModal(u);
            act.appendChild(edit);
            if (u.username !== CURRENT_USERNAME) {
                const del = Object.assign(document.createElement("button"), { className: "icon-btn danger", title: "Hapus", innerHTML: '<i class="bi bi-trash"></i>' });
                del.onclick = () => removeUser(u);
                act.appendChild(del);
            }
            tr.appendChild(act);
        });
    }

    async function load() {
        try {
            users = (await api("GET", "/users")).users;
            render();
        } catch (e) {
            rowsEl.innerHTML = "";
            rowsEl.insertRow().appendChild(td("Gagal memuat: " + e.message, "error-text")).colSpan = 6;
        }
    }

    function openModal(u) {
        editing = u ? u.username : null;
        f("modal-title").textContent = u ? `Ubah User: ${u.username}` : "Tambah User";
        f("f-username").value = u ? u.username : "";
        f("f-username").disabled = !!u;
        f("f-nama").value = u ? u.nama : "";
        f("f-role").value = u ? u.role : "sales";
        f("f-password").value = "";
        f("f-password").required = !u;
        f("pw-hint").textContent = u ? "(kosongkan jika tidak diganti)" : "(minimal 6 karakter)";
        f("f-active").checked = u ? u.is_active : true;
        f("active-wrap").hidden = !u;
        errEl.hidden = true;
        modal.hidden = false;
        (u ? f("f-nama") : f("f-username")).focus();
    }

    const closeModal = () => { modal.hidden = true; };
    modal.querySelectorAll("[data-close]").forEach(b => b.onclick = closeModal);
    modal.addEventListener("click", e => { if (e.target === modal) closeModal(); });
    document.addEventListener("keydown", e => { if (e.key === "Escape") closeModal(); });

    form.addEventListener("submit", async e => {
        e.preventDefault();
        errEl.hidden = true;
        f("btn-save").disabled = true;
        try {
            const body = { nama: f("f-nama").value.trim(), role: f("f-role").value };
            const pw = f("f-password").value;
            if (editing) {
                if (pw) body.password = pw;
                body.is_active = f("f-active").checked;
                await api("PUT", `/users/${encodeURIComponent(editing)}`, body);
            } else {
                await api("POST", "/users", { ...body, username: f("f-username").value.trim(), password: pw });
            }
            closeModal();
            await load();
        } catch (err) {
            errEl.textContent = err.message;
            errEl.hidden = false;
        } finally {
            f("btn-save").disabled = false;
        }
    });

    async function removeUser(u) {
        if (!confirm(`Hapus user "${u.username}"? Riwayat chat user ini tetap disimpan.`)) return;
        try {
            await api("DELETE", `/users/${encodeURIComponent(u.username)}`);
            await load();
        } catch (e) {
            alert("Gagal menghapus: " + e.message);
        }
    }

    document.getElementById("btn-add").onclick = () => openModal(null);
    search.addEventListener("input", render);
    load();
})();
