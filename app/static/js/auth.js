// Локальная область видимости: общий скрипт не конфликтует с JS отдельных страниц.
(() => {
    const form = document.getElementById("auth-form");
    const message = document.getElementById("auth-message");
    const logoutButton = document.getElementById("logout-button");

    async function send(url, data) {
        const headers = {"X-CSRF-Protection": "1"};
        const options = {method: "POST", credentials: "same-origin", headers};
        if (data !== undefined) {
            headers["Content-Type"] = "application/json";
            options.body = JSON.stringify(data);
        }
        const response = await fetch(url, options);
        const result = await response.json().catch(() => ({}));
        if (!response.ok) {
            let error = typeof result.detail === "string" ? result.detail : "Проверь введённые данные";
            if (response.status === 401) error = "Неверный email или пароль";
            if (response.status === 409) error = "Такое имя пользователя или email уже существует";
            throw new Error(error);
        }
    }

    if (form) {
        form.addEventListener("submit", async event => {
            event.preventDefault();
            const button = form.querySelector('button[type="submit"]');
            button.disabled = true;
            message.textContent = "";
            try {
                await send(form.dataset.endpoint, Object.fromEntries(new FormData(form)));
                window.location.href = form.dataset.redirect;
            } catch (error) {
                message.textContent = error.message;
            } finally {
                button.disabled = false;
            }
        });
    }

    if (logoutButton) {
        logoutButton.addEventListener("click", async () => {
            logoutButton.disabled = true;
            message.textContent = "";
            try {
                await send("/api/logout");
                window.location.href = "/login";
            } catch (error) {
                message.textContent = error.message;
            } finally {
                logoutButton.disabled = false;
            }
        });
    }
})();
