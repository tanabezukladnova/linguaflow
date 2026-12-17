(() => {
    const byId = id => document.getElementById(id);
    const collection = "/api/collections/" + document.querySelector("main").dataset.collectionId;
    const form = byId("word-form");
    const search = byId("search");
    const message = byId("message");
    let editing = null;
    let revision = 0;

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
        byId("form-title").textContent = word ? "Редактирование слова" : "Новое слово";
        byId("save").textContent = word ? "Сохранить" : "Добавить";
        byId("cancel").hidden = !word;
        form.elements.original.focus();
    }

    function card(word) {
        const article = byId("word-card").content.firstElementChild.cloneNode(true);
        article.querySelector("h2").textContent = word.original;
        article.querySelector(".translation").textContent = word.translation;
        article.querySelector(".example").textContent = word.example;
        article.querySelector(".edit").onclick = () => setEditor(word);
        const remove = article.querySelector(".danger-button");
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
        return article;
    }

    async function refresh() {
        const version = ++revision;
        const query = search.value.trim();
        try {
            const [words, info] = await Promise.all([
                request(collection + "/words?" + new URLSearchParams({q: query})),
                request(collection)
            ]);
            if (version !== revision) return;
            byId("word-count").textContent = info.word_count;
            byId("words").replaceChildren(...words.map(card));
            byId("status-words").textContent = query ? `Найдено: ${words.length}` :
                words.length ? "" : "В словаре пока нет слов.";
        } catch (error) {
            if (version === revision) byId("status-words").textContent = error.message;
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
        byId("save").disabled = true;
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
            byId("save").disabled = false;
        }
    };
    const importForm = byId("csv-import-form");
    const importButton = byId("csv-submit");
    const importResult = byId("csv-result");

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
    byId("cancel").onclick = () => setEditor(null);
    let timer;
    search.oninput = () => {
        revision++;
        clearTimeout(timer);
        timer = setTimeout(refresh, 200);
    };
    refresh();
})();
