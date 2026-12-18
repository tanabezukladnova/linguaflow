(() => {
    const get = id => document.getElementById(id);
    const set = (id, value) => { get(id).textContent = value; };

    function renderCollections(collections) {
        const list = get("dash-collection-list");
        list.replaceChildren();
        const latest = [...collections].sort((a, b) => b.collection_id - a.collection_id).slice(0, 3);
        if (!latest.length) {
            const empty = document.createElement("p");
            empty.textContent = "Пока нет словарей. Создай первую коллекцию.";
            list.append(empty);
            return;
        }
        for (const collection of latest) {
            const link = document.createElement("a");
            link.className = "dashboard-list-item";
            link.href = `/collections/${collection.collection_id}`;
            const dot = document.createElement("span");
            dot.className = "collection-dot";
            dot.setAttribute("aria-hidden", "true");
            const details = document.createElement("div");
            const name = document.createElement("strong");
            name.textContent = collection.name;
            const language = document.createElement("small");
            language.textContent = collection.language_name;
            details.append(name, language);
            const count = document.createElement("span");
            count.textContent = `${collection.total_words} слов`;
            link.append(dot, details, count);
            list.append(link);
        }
    }

    function renderActivity(activity) {
        const chart = get("dash-activity-chart");
        chart.replaceChildren();
        const peak = Math.max(1, ...activity.map(day => day.total));
        const total = activity.reduce((sum, day) => sum + day.total, 0);
        set("dash-activity-total", `${total} повторений за последние 7 дней · UTC`);
        for (const day of activity) {
            const column = document.createElement("div");
            column.className = "dashboard-day";
            const count = document.createElement("span");
            count.textContent = day.total;
            const track = document.createElement("div");
            track.className = "dashboard-bar-track";
            const bar = document.createElement("div");
            bar.className = "dashboard-bar";
            bar.style.height = `${day.total / peak * 100}%`;
            track.append(bar);
            const label = document.createElement("span");
            label.textContent = `${day.day.slice(8,10)}.${day.day.slice(5,7)}`;
            column.title = `${day.day}: ${day.total} повторений`;
            column.append(count, track, label);
            chart.append(column);
        }
    }

    async function loadDashboard() {
        try {
            const response = await fetch("/api/statistics?days=7", {credentials: "same-origin"});
            if (response.status === 401) {
                window.location.href = "/login";
                return;
            }
            if (!response.ok) throw new Error("Не удалось загрузить прогресс");
            const data = await response.json();
            const summary = data.summary;
            set("dash-due", summary.due_words);
            set("dash-collections", summary.collection_count);
            set("dash-words", summary.total_words);
            set("dash-mastered", summary.mastered_words);
            set("dash-accuracy", summary.accuracy_percent === null ? "—" : `${summary.accuracy_percent}%`);
            renderCollections(data.collections);
            renderActivity(data.activity);
        } catch (error) {
            set("dashboard-message", error.message);
        }
    }

    loadDashboard();
})();
