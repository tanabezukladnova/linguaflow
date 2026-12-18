const statisticsContainer = document.getElementById(
    "admin-statistics"
);

const userList = document.getElementById("user-list");

const languageList = document.getElementById("language-list");

const message = document.getElementById("admin-message");

const searchForm = document.getElementById("user-search-form");

const searchInput = document.getElementById("user-search");

const previousPage = document.getElementById("previous-page");

const nextPage = document.getElementById("next-page");

const pageInfo = document.getElementById("page-info");

const languageForm = document.getElementById("language-form");

const languageName = document.getElementById("language-name");

const languageCode = document.getElementById("language-code");

const languageSubmit = document.getElementById("language-submit");

const languageCancel = document.getElementById("language-cancel");


const limit = 20;

let offset = 0;

let editingId = null;


// HTTP-запросы
async function request(url, options = {}) {

    const response = await fetch(url, {
        credentials: "same-origin",
        ...options
    });

    if (response.status === 401) {

        window.location.href = "/login";

        throw new Error("Необходимо войти");
    }

    if (response.status === 204) {

        return null;
    }

    const data = await response.json();

    if (!response.ok) {

        throw new Error(
            typeof data.detail === "string"
                ? data.detail
                : "Ошибка запроса"
        );
    }

    return data;
}


// создание ячейки таблицы
function createCell(value) {

    const cell = document.createElement("td");

    cell.textContent = value;

    return cell;
}


// создание кнопки
function createButton(text, className, handler) {

    const button = document.createElement("button");

    button.textContent = text;

    button.className = className;

    button.addEventListener("click", handler);

    return button;
}


// общая статистика
async function loadStatistics() {

    const data = await request(
        "/api/admin/statistics"
    );

    statisticsContainer.replaceChildren();

    const metrics = [

        ["Пользователи", data.users],

        ["Администраторы", data.admins],

        ["Языки", data.languages],

        ["Коллекции", data.collections],

        ["Слова", data.words],

        ["Повторения", data.reviews]
    ];

    for (const [label, value] of metrics) {

        const card = document.createElement("article");

        card.className = "statistics-card";

        const title = document.createElement("p");

        title.textContent = label;

        const number = document.createElement("strong");

        number.textContent = value;

        card.append(title, number);

        statisticsContainer.appendChild(card);
    }
}


// получение пользователей
async function loadUsers() {

    const params = new URLSearchParams({

        q: searchInput.value.trim(),

        limit: String(limit),

        offset: String(offset)
    });

    const data = await request(
        `/api/admin/users?${params}`
    );

    if (data.items.length === 0 && offset > 0) {

        offset = Math.max(0, offset - limit);

        return loadUsers();
    }

    userList.replaceChildren();

    for (const user of data.items) {

        const row = document.createElement("tr");

        row.append(

            createCell(user.id),

            createCell(user.username),

            createCell(user.email),

            createCell(user.role),

            createCell(
                new Date(user.created_at)
                    .toLocaleString("ru-RU")
            )
        );

        const actions = document.createElement("td");

        if (user.role === "user") {

            actions.appendChild(
                createButton(
                    "Удалить",

                    "danger-button",

                    () => deleteUser(user)
                )
            );

        } else {

            actions.textContent = "Защищён";
        }

        row.appendChild(actions);

        userList.appendChild(row);
    }

    if (data.total === 0) {

        pageInfo.textContent = "Пользователи не найдены";

    } else {

        pageInfo.textContent =
            `${offset + 1}–` +
            `${Math.min(offset + limit, data.total)} ` +
            `из ${data.total}`;
    }

    previousPage.disabled = offset === 0;

    nextPage.disabled =
        offset + limit >= data.total;
}


// удаление пользователя
async function deleteUser(user) {

    const confirmed = confirm(
        `Удалить пользователя ${user.username} ` +
        "и все его коллекции, слова и историю?"
    );

    if (!confirmed) {

        return;
    }

    try {

        message.textContent = "";

        await request(

            `/api/admin/users/${user.id}`,

            {
                method: "DELETE",

                headers: {
                    "X-CSRF-Protection": "1"
                }
            }
        );

        await loadUsers();

        await loadStatistics();

    } catch (error) {

        message.textContent = error.message;
    }
}


// получение языков
async function loadLanguages() {

    const languages = await request(
        "/api/admin/languages"
    );

    languageList.replaceChildren();

    for (const language of languages) {

        const row = document.createElement("tr");

        row.append(

            createCell(language.id),

            createCell(language.name),

            createCell(language.code)
        );

        const actions = document.createElement("td");

        actions.append(

            createButton(
                "Изменить",
                "secondary-button",
                () => startEditing(language)
            ),

            createButton(
                "Удалить",
                "danger-button",
                () => deleteLanguage(language)
            )
        );

        row.appendChild(actions);

        languageList.appendChild(row);
    }
}


// редактирование языка
function startEditing(language) {

    editingId = language.id;

    languageName.value = language.name;

    languageCode.value = language.code;

    languageSubmit.textContent = "Сохранить";

    languageCancel.hidden = false;

    languageForm.scrollIntoView({
        behavior: "smooth"
    });
}


// сброс формы
function resetLanguageForm() {

    editingId = null;

    languageForm.reset();

    languageSubmit.textContent = "Добавить язык";

    languageCancel.hidden = true;
}


// создание и редактирование языка
languageForm.addEventListener(
    "submit",
    async (event) => {

        event.preventDefault();

        message.textContent = "";

        languageSubmit.disabled = true;

        const data = {

            name: languageName.value.trim(),

            code: languageCode.value.trim().toLowerCase()
        };

        const url = editingId === null
            ? "/api/admin/languages"
            : `/api/admin/languages/${editingId}`;

        const method = editingId === null
            ? "POST"
            : "PUT";

        try {

            await request(url, {

                method,

                headers: {
                    "Content-Type": "application/json",

                    "X-CSRF-Protection": "1"
                },

                body: JSON.stringify(data)
            });

            resetLanguageForm();

            await loadLanguages();

            await loadStatistics();

        } catch (error) {

            message.textContent = error.message;

        } finally {

            languageSubmit.disabled = false;
        }
    }
);


// удаление языка
async function deleteLanguage(language) {

    if (!confirm(`Удалить язык «${language.name}»?`)) {

        return;
    }

    try {

        message.textContent = "";

        await request(

            `/api/admin/languages/${language.id}`,

            {
                method: "DELETE",

                headers: {
                    "X-CSRF-Protection": "1"
                }
            }
        );

        if (editingId === language.id) {

            resetLanguageForm();
        }

        await loadLanguages();

        await loadStatistics();

    } catch (error) {

        message.textContent = error.message;
    }
}


// поиск пользователей
searchForm.addEventListener("submit", (event) => {

    event.preventDefault();

    offset = 0;

    loadUsers().catch(error => {

        message.textContent = error.message;
    });
});


// предыдущая страница
previousPage.addEventListener("click", () => {

    offset = Math.max(0, offset - limit);

    loadUsers().catch(error => {

        message.textContent = error.message;
    });
});


// следующая страница
nextPage.addEventListener("click", () => {

    offset += limit;

    loadUsers().catch(error => {

        message.textContent = error.message;
    });
});


languageCancel.addEventListener(
    "click",
    resetLanguageForm
);


// начальная загрузка
async function init() {

    try {

        await Promise.all([

            loadStatistics(),

            loadUsers(),

            loadLanguages()
        ]);

    } catch (error) {

        message.textContent = error.message;
    }
}


init();