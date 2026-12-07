const button = document.getElementById("check-button");
const statusText = document.getElementById("status");

button.addEventListener("click", async () => {
    try {
        const response = await fetch("/api/health");

        if (!response.ok) {
            throw new Error("Ошибка запроса");
        }

        const data = await response.json();

        statusText.textContent =
            data.app + ": сервер работает!";
    } catch (error) {
        statusText.textContent =
            "Не удалось подключиться к серверу";
    }
});

async function loadLanguages() {
    const select = document.getElementById("language");
    const status = document.getElementById("languages-status");

    try {
        const response = await fetch("/api/languages");

        if (!response.ok) {
            throw new Error("Ошибка загрузки");
        }

        const languages = await response.json();

        for (const language of languages) {
            const option = document.createElement("option");

            option.value = language.id;
            option.textContent = language.name;

            select.appendChild(option);
        }
    } catch (error) {
        status.textContent = "Не удалось загрузить языки";
    }
}

loadLanguages();