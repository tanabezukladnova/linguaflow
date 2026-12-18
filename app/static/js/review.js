(() => {
    const byId = id => document.getElementById(id);
    const page = byId("review-page");
    const panel = byId("review-panel");
    const finish = byId("finish-panel");
    const status = byId("review-message");
    const original = byId("original-word");
    const front = byId("card-front");
    const back = byId("card-back");
    const answers = byId("answer-buttons");
    const reveal = byId("flip-button");
    const remember = byId("correct-button");
    const forget = byId("wrong-button");
    const reload = byId("load-button");
    const progress = byId("progress-bar");
    const dueUrl = new URL("/api/review", location.origin);
    if (page.dataset.collectionId) {
        dueUrl.searchParams.set("collection_id", page.dataset.collectionId);
    }

    let remaining = [];
    let batchSize = 0;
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
        const completed = batchSize - remaining.length;
        byId("review-counter").textContent = `Карточка ${completed + 1} из ${batchSize}`;
        progress.max = batchSize;
        progress.value = completed;
        byId("card-language").textContent = `${collection_name} · ${language_name}`;
        original.textContent = word.original;
        byId("back-original").textContent = word.original;
        byId("translation-word").textContent = word.translation;
        byId("example-word").textContent = word.example ?? "";
        status.textContent = "";
        front.hidden = false;
        back.hidden = true;
        reveal.hidden = false;
        answers.hidden = true;
        panel.hidden = false;
        original.focus();
    }

    function showFinish(title, message) {
        byId("finish-title").textContent = title;
        byId("finish-message").textContent = message;
        finish.hidden = false;
    }

    async function loadCards() {
        panel.hidden = true;
        finish.hidden = true;
        status.textContent = "Загружаем слова…";
        try {
            remaining = await request(dueUrl);
            batchSize = remaining.length;
            if (remaining.length) {
                showCard();
            } else {
                status.textContent = "";
                showFinish(
                    answered ? "Повторение завершено" : "Пока нет слов к повторению",
                    answered ? `Повторено слов: ${answered}` : ""
                );
            }
        } catch (error) {
            status.textContent = "";
            showFinish("Не удалось загрузить карточки", error.message);
        }
    }

    async function submitAnswer(isCorrect) {
        if (busy || !remaining.length || answers.hidden || panel.hidden) return;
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
        front.hidden = true;
        back.hidden = false;
        reveal.hidden = true;
        answers.hidden = false;
        remember.focus();
    });
    remember.addEventListener("click", () => submitAnswer(true));
    forget.addEventListener("click", () => submitAnswer(false));
    reload.addEventListener("click", loadCards);
    loadCards();
})();
