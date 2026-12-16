(() => {
    const form = document.getElementById("auth-form");
    const message = document.getElementById("auth-message");
    const errors = {
        "Invalid email or password": "Неверный email или пароль.",
        "Email or username already exists": "Такой email или имя пользователя уже используется.",
        "Database unavailable": "База данных недоступна. Попробуй позже."
    };

    async function send(url, data) {
        const response = await fetch(url, {
            method: "POST",
            credentials: "same-origin",
            headers: {"Content-Type": "application/json", "X-CSRF-Protection": "1"},
            body: data ? JSON.stringify(data) : undefined
        });
        if (!response.ok) {
            const result = await response.json();
            throw new Error(errors[result.detail] || "Не удалось выполнить запрос. Проверь введённые данные.");
        }
    }

    if (form) form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const button = form.querySelector("button[type=submit]");
        button.disabled = true;
        message.textContent = "";
        try {
            await send(form.dataset.endpoint, Object.fromEntries(new FormData(form)));
            window.location.assign(form.dataset.redirect);
        } catch (error) {
            message.textContent = error.message || "Не удалось подключиться к серверу.";
            button.disabled = false;
        }
    });

    const logout = document.getElementById("logout-button");
    if (logout) logout.addEventListener("click", async () => {
        logout.disabled = true;
        try {
            await send("/api/logout");
            window.location.assign("/login");
        } catch (error) {
            message.textContent = error.message;
            logout.disabled = false;
        }
    });
})();
