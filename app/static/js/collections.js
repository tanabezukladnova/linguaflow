(() => {
    const form = document.getElementById("collection-form");
    const name = document.getElementById("collection-name");
    const language = document.getElementById("collection-language");
    const description = document.getElementById("collection-description");
    const filter = document.getElementById("language-filter");
    const list = document.getElementById("collections-list");
    const status = document.getElementById("collections-status");
    const message = document.getElementById("collections-message");
    const save = document.getElementById("save-collection");
    const cancel = document.getElementById("cancel-edit");
    const title = document.getElementById("form-title");
    let editingId = null;
    let requestId = 0;
    const errors = {
        "Нельзя изменить язык непустой коллекции": "Язык можно изменить только у пустой коллекции.",
        "Collection with this name already exists for this language": "Коллекция с таким названием для этого языка уже существует.",
        "Collection not found": "Коллекция не найдена. Возможно, она уже удалена.",
        "Language not found": "Выбранный язык не найден.",
        "Database unavailable": "База данных недоступна. Попробуй позже."
    };

    async function api(url, method = "GET", data) {
        const response = await fetch(url, {
            method, credentials: "same-origin",
            headers: method === "GET" ? {} : {
                "Content-Type": "application/json", "X-CSRF-Protection": "1"
            },
            body: data === undefined ? undefined : JSON.stringify(data)
        });
        if (response.status === 401) {
            window.location.assign("/login");
            throw new Error("Войди в аккаунт, чтобы продолжить.");
        }
        if (!response.ok) {
            const result = await response.json();
            throw new Error(errors[result.detail] || "Не удалось выполнить запрос. Проверь введённые данные.");
        }
        return response.status === 204 ? null : response.json();
    }

    function resetForm() {
        editingId = null;
        form.reset();
        language.disabled = false;
        name.setCustomValidity("");
        title.textContent = "Новая коллекция";
        save.textContent = "Создать коллекцию";
        cancel.hidden = true;
    }

    function edit(collection) {
        editingId = collection.id;
        name.setCustomValidity("");
        name.value = collection.name;
        language.value = collection.language_id;
        language.disabled = collection.word_count > 0;
        description.value = collection.description || "";
        title.textContent = "Редактирование коллекции";
        save.textContent = "Сохранить";
        cancel.hidden = false;
        message.textContent = "";
        name.focus();
        form.scrollIntoView({behavior: "smooth", block: "center"});
    }

    function card(collection) {
        const article = document.createElement("article");
        article.className = "collection-card";
        const heading = document.createElement("h3");
        heading.textContent = collection.name;
        const badge = document.createElement("span");
        badge.className = "collection-language";
        badge.textContent = collection.language.name;
        const text = document.createElement("p");
        text.textContent = collection.description || "Без описания";
        const actions = document.createElement("div");
        actions.className = "collection-actions";
        const editButton = document.createElement("button");
        editButton.type = "button";
        editButton.className = "secondary-button";
        editButton.textContent = "Изменить";
        editButton.addEventListener("click", () => edit(collection));
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "danger-button";
        remove.textContent = "Удалить";
        remove.addEventListener("click", async () => {
            if (!window.confirm(`Удалить коллекцию «${collection.name}»? Все её слова и прогресс будут удалены.`)) return;
            remove.disabled = true;
            message.textContent = "";
            try {
                await api(`/api/collections/${collection.id}`, "DELETE");
                if (editingId === collection.id) resetForm();
                message.textContent = "Коллекция удалена.";
                await loadCollections();
            } catch (error) {
                message.textContent = error.message;
            } finally {
                remove.disabled = false;
            }
        });
        const open = document.createElement("a");
        open.className = "button open-collection";
        open.href = `/collections/${collection.id}`;
        open.textContent = "Открыть словарь";
        const count = document.createElement("p");
        count.textContent = `Слов: ${collection.word_count}`;
        actions.append(open, editButton, remove);
        article.append(badge, heading, text, count, actions);
        return article;
    }

    async function loadCollections() {
        const currentRequest = ++requestId;
        status.textContent = "Загрузка коллекций…";
        list.replaceChildren();
        try {
            const query = filter.value ? `?language_id=${encodeURIComponent(filter.value)}` : "";
            const collections = await api(`/api/collections${query}`);
            if (currentRequest !== requestId) return;
            list.replaceChildren(...collections.map(card));
            status.textContent = collections.length
                ? `Коллекций: ${collections.length}`
                : filter.value ? "Для этого языка пока нет коллекций." : "Пока нет коллекций. Создай первую!";
        } catch (error) {
            if (currentRequest === requestId) status.textContent = error.message;
        }
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!name.value.trim()) {
            name.setCustomValidity("Введи название коллекции.");
            name.reportValidity();
            return;
        }
        save.disabled = true;
        cancel.disabled = true;
        message.textContent = "";
        try {
            const updating = editingId !== null;
            await api(updating ? `/api/collections/${editingId}` : "/api/collections", updating ? "PUT" : "POST", {
                name: name.value.trim(), language_id: Number(language.value),
                description: description.value.trim() || null
            });
            resetForm();
            filter.value = "";
            message.textContent = updating ? "Коллекция сохранена." : "Коллекция создана.";
            await loadCollections();
        } catch (error) {
            message.textContent = error.message;
        } finally {
            save.disabled = false;
            cancel.disabled = false;
        }
    });
    name.addEventListener("input", () => name.setCustomValidity(""));
    cancel.addEventListener("click", resetForm);
    filter.addEventListener("change", loadCollections);

    async function initialize() {
        try {
            const languages = await api("/api/languages");
            for (const item of languages) {
                language.add(new Option(item.name, item.id));
                filter.add(new Option(item.name, item.id));
            }
            save.disabled = languages.length === 0;
            if (!languages.length) message.textContent = "Нет доступных языков. Обратись к администратору.";
        } catch (error) {
            message.textContent = `Не удалось загрузить языки. ${error.message}`;
        }
        await loadCollections();
    }
    initialize();
})();
