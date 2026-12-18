(() => {
    const byId = id => document.getElementById(id);
    const collection = "/api/collections/" + byId("words-page").dataset.collectionId;
    const form = byId("word-form");
    const search = byId("search");
    const message = byId("words-message");
    const status = byId("words-status");
    const save = byId("submit-button");
    const cancel = byId("cancel-button");
    let editing = null;
    let revision = 0;
    let timer;

    async function request(url, method = "GET", data) {
        const headers = {};
        if (method !== "GET") headers["X-CSRF-Protection"] = "1";
        const multipart = data instanceof FormData;
        if (data && !multipart) headers["Content-Type"] = "application/json";
        const response = await fetch(url, {
            method,
            headers,
            body: multipart ? data : data && JSON.stringify(data)
        });
        if (response.status === 401) location.assign("/login");
        if (!response.ok) {
            const {detail} = await response.json();
            throw new Error(typeof detail === "string" ? detail : "Проверь заполнение полей.");
        }
        if (response.status !== 204) return response.json();
    }

    function setEditor(word) {
        editing = word?.id ?? null;
        for (const field of ["original", "translation", "example"]) {
            form.elements[field].value = word?.[field] ?? "";
        }
        byId("form-title").textContent = word ? "Редактирование слова" : "Добавить слово";
        save.textContent = word ? "Сохранить" : "Добавить слово";
        cancel.hidden = !word;
        form.elements.original.focus();
    }

    function renderWord(word) {
        const row = byId("word-row").content.firstElementChild.cloneNode(true);
        row.querySelector(".original").textContent = word.original;
        row.querySelector(".translation").textContent = word.translation;
        row.querySelector(".example").textContent = word.example ?? "";
        row.querySelector(".edit").onclick = () => setEditor(word);
        const remove = row.querySelector(".danger-button");
        remove.onclick = async () => {
            if (!confirm(`Удалить слово «${word.original}» и его прогресс?`)) return;
            remove.disabled = true;
            try {
                await request("/api/words/" + word.id, "DELETE");
                if (editing === word.id) setEditor(null);
                message.textContent = "Слово удалено.";
                await refresh();
            } catch (error) {
                message.textContent = error.message;
                remove.disabled = false;
            }
        };
        return row;
    }

    async function refresh() {
        clearTimeout(timer);
        const version = ++revision;
        const query = search.value.trim();
        try {
            const [words, info] = await Promise.all([
                request(collection + "/words?" + new URLSearchParams({q: query})),
                request(collection)
            ]);
            if (version !== revision) return;
            byId("word-count").textContent = info.word_count;
            byId("word-list").replaceChildren(...words.map(renderWord));
            status.textContent = query ? `Найдено: ${words.length}` :
                words.length ? "" : "В словаре пока нет слов.";
        } catch (error) {
            if (version === revision) status.textContent = error.message;
        }
    }

    form.onsubmit = async event => {
        event.preventDefault();
        const data = Object.fromEntries(new FormData(form));
        if (!data.original.trim() || !data.translation.trim()) {
            message.textContent = "Введи слово и перевод.";
            return;
        }
        data.example = data.example.trim() || null;
        save.disabled = true;
        try {
            if (editing === null) await request(collection + "/words", "POST", data);
            else await request("/api/words/" + editing, "PUT", data);
            message.textContent = "Слово сохранено.";
            setEditor(null);
            search.value = "";
            await refresh();
        } catch (error) {
            message.textContent = error.message;
        } finally {
            save.disabled = false;
        }
    };
    const importForm = byId("import-form");
    const importButton = byId("import-button");
    const importResult = byId("import-message");

    importForm.addEventListener("submit", async event => {
        event.preventDefault();
        if (importButton.disabled) return;
        importButton.disabled = true;
        importResult.textContent = "Импортируем слова…";
        try {
            const {total, added, skipped} = await request(
                importForm.action, "POST", new FormData(importForm)
            );
            importResult.textContent = `Обработано: ${total}. Добавлено: ${added}. Пропущено дубликатов: ${skipped}.`;
            importForm.reset();
            search.value = "";
            await refresh();
        } catch (error) {
            importResult.textContent = error.message;
        } finally {
            importButton.disabled = false;
        }
    });
    cancel.onclick = () => setEditor(null);
    byId("search-form").addEventListener("submit", event => {
        event.preventDefault();
        refresh();
    });
    search.oninput = () => {
        revision++;
        clearTimeout(timer);
        timer = setTimeout(refresh, 200);
    };
    refresh();
})();
