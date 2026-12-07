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