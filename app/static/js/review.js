(() => {
    const page = document.getElementById("review");
    const card = document.getElementById("review-card");
    const status = document.getElementById("review-status");
    const original = document.getElementById("review-original");
    const answer = document.getElementById("review-answer");
    const reveal = document.getElementById("review-reveal");
    const remember = document.getElementById("review-remember");
    const forget = document.getElementById("review-forget");
    const reload = document.getElementById("review-reload");
    const dueUrl = new URL("/api/review", location.origin);
    if (page.dataset.collectionId) {
        dueUrl.searchParams.set("collection_id", page.dataset.collectionId);
    }

    let remaining = [];
    let answered = 0;
    let busy = false;

    async function request(url, options) {
        let response;
        try {
            response = await fetch(url, options);
        } catch {
            throw new Error("Не удалось связаться с сервером. Попробуй ещё раз.");
        }
        if (response.status === 401) location.assign("/login");
        if (!response.ok) {
            const body = await response.json().catch(() => null);
            const error = new Error(typeof body?.detail === "string" ? body.detail : "Не удалось выполнить запрос.");
            error.status = response.status;
            throw error;
        }
        return response.json();
    }

    function showCard() {
        const {word, collection_name, language_name} = remaining[0];
        document.getElementById("review-context").textContent = `${collection_name} · ${language_name}`;
        original.textContent = word.original;
        document.getElementById("review-translation").textContent = word.translation;
        document.getElementById("review-example").textContent = word.example ?? "";
        status.textContent = answered ? `Повторено слов: ${answered}` : "";
        reveal.hidden = false;
        answer.hidden = true;
        card.hidden = false;
        original.focus();
    }

    async function loadCards() {
        card.hidden = true;
        reload.hidden = true;
        status.textContent = "Загружаем слова…";
        try {
            remaining = await request(dueUrl);
            if (remaining.length) {
                showCard();
            } else {
                status.textContent = answered
                    ? `Повторено слов: ${answered}. Пока больше нет слов к повторению.`
                    : "Пока нет слов к повторению.";
                reload.hidden = false;
            }
        } catch (error) {
            status.textContent = error.message;
            reload.hidden = false;
        }
    }

    async function submitAnswer(isCorrect) {
        if (busy || !remaining.length || answer.hidden || card.hidden) return;
        busy = true;
        remember.disabled = true;
        forget.disabled = true;
        try {
            await request(`/api/review/${remaining[0].word.id}`, {
                method: "POST",
                headers: {"Content-Type": "application/json", "X-CSRF-Protection": "1"},
                body: JSON.stringify({is_correct: isCorrect})
            });
            answered++;
            remaining.shift();
            if (remaining.length) showCard();
            else await loadCards();
        } catch (error) {
            if (error.status === 404 || error.status === 409) {
                await loadCards();
            } else {
                status.textContent = error.message;
            }
        } finally {
            busy = false;
            remember.disabled = false;
            forget.disabled = false;
        }
    }

    reveal.addEventListener("click", () => {
        reveal.hidden = true;
        answer.hidden = false;
        remember.focus();
    });
    remember.addEventListener("click", () => submitAnswer(true));
    forget.addEventListener("click", () => submitAnswer(false));
    reload.addEventListener("click", loadCards);
    loadCards();
})();
