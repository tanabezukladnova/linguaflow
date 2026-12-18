(() => {
    const days = document.getElementById("period");
    const message = document.getElementById("statistics-message");
    const summary = document.getElementById("statistics-summary");
    const activity = document.getElementById("activity-chart");
    const activityTotal = document.getElementById("activity-total");
    const collections = document.getElementById("collection-statistics");
    const empty = document.getElementById("empty-statistics");
    let revision = 0;

    function element(tag, text = "", className = "") {
        const node = document.createElement(tag);
        node.textContent = text;
        if (className) node.className = className;
        return node;
    }

    function renderSummary(data) {
        const cards = [
            ["Коллекций", data.collection_count],
            ["Всего слов", data.total_words],
            ["Новых слов", data.new_words],
            ["В изучении", data.learning_words],
            ["Освоено", data.mastered_words],
            ["К повторению", data.due_words],
            ["Всего повторений", data.total_reviews],
            ["Точность", data.accuracy_percent === null ? "—" : `${data.accuracy_percent}%`],
        ];
        summary.replaceChildren(...cards.map(([label, value]) => {
            const card = element("div", "", "statistics-card");
            card.append(element("p", label), element("strong", value));
            return card;
        }));
    }

    function renderActivity(rows) {
        const max = Math.max(1, ...rows.map(row => row.total));
        activityTotal.textContent = `Повторений за период: ${rows.reduce((total, row) => total + row.total, 0)}`;
        activity.replaceChildren(...rows.map(row => {
            const column = element("div", "", "activity-column");
            const track = element("div", "", "chart-track");
            const bar = element("div", "", "chart-bar");
            const correct = element("div", "", "chart-correct");
            const incorrect = element("div", "", "chart-incorrect");
            bar.style.height = `${row.total / max * 100}%`;
            correct.style.flexGrow = row.correct;
            incorrect.style.flexGrow = row.incorrect;
            column.title = `${row.day}: помню — ${row.correct}, не помню — ${row.incorrect}`;
            column.setAttribute("role", "img");
            column.setAttribute("aria-label", column.title);
            bar.append(incorrect, correct);
            track.append(bar);
            column.append(track, element("span", row.total, "activity-count"),
                element("span", row.day.slice(5).split("-").reverse().join("."), "activity-date"));
            return column;
        }));
    }

    function renderCollections(rows) {
        empty.hidden = rows.length > 0;
        collections.replaceChildren(...rows.map(row => {
            const item = element("tr");
            const link = element("a", row.name);
            link.href = `/collections/${row.collection_id}`;
            const title = element("td");
            title.append(link);
            const progress = element("progress", "", "collection-progress");
            progress.max = 100;
            progress.value = row.mastered_percent;
            progress.setAttribute("aria-label", `Освоено слов в коллекции «${row.name}»`);
            const progressCell = element("td");
            progressCell.append(progress, `${row.mastered_percent}%`);
            item.append(title, element("td", row.language_name), element("td", row.total_words),
                element("td", row.new_words), element("td", row.learning_words),
                element("td", row.mastered_words), element("td", row.due_words), progressCell);
            return item;
        }));
    }

    async function loadStatistics() {
        const current = ++revision;
        message.textContent = "Загружаем статистику…";
        try {
            const response = await fetch("/api/statistics?" + new URLSearchParams({days: days.value}));
            if (response.status === 401) {
                location.assign("/login");
                return;
            }
            if (!response.ok) throw new Error("Не удалось загрузить статистику.");
            const data = await response.json();
            if (current !== revision) return;
            renderSummary(data.summary);
            renderActivity(data.activity);
            renderCollections(data.collections);
            message.textContent = "";
        } catch {
            if (current === revision) message.textContent = "Не удалось загрузить статистику. Попробуй обновить страницу.";
        }
    }

    days.addEventListener("change", loadStatistics);
    loadStatistics();
})();
