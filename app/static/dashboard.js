(() => {
    const node = document.getElementById("dashboard-data");
    if (!node || !globalThis.Chart) return;

    const data = JSON.parse(node.textContent);
    const mint = "#8de4c7";
    const red = "#ff9f9f";
    const grid = "#303d3d";
    const muted = "#a8b9b4";
    const money = new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 2,
    });
    const date = new Intl.DateTimeFormat("en-IN", {
        month: "short",
        day: "numeric",
        timeZone: "Asia/Kolkata",
    });

    function draw(id, type, labels, values, { currency = true, horizontal = false } = {}) {
        const formattedValue = (number) => currency ? money.format(number) : number;
        const valueAxis = horizontal ? "x" : "y";
        const categoryAxis = horizontal ? "y" : "x";
        new Chart(document.getElementById(id), {
            type,
            data: {
                labels,
                datasets: [{
                    data: values,
                    borderWidth: type === "line" ? 2 : 0,
                    borderColor: mint,
                    backgroundColor: type === "line" ? "#8de4c728" :
                        values.map((value) => value < 0 ? red : mint),
                    pointRadius: 0,
                    pointHitRadius: 8,
                    borderRadius: 4,
                    fill: type === "line",
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: false,
                indexAxis: horizontal ? "y" : "x",
                plugins: {
                    legend: { display: false },
                    tooltip: { callbacks: {
                        label: (context) => formattedValue(context.parsed[valueAxis]),
                    } },
                },
                scales: {
                    [valueAxis]: {
                        beginAtZero: true,
                        grid: { color: grid },
                        ticks: { color: muted, callback: formattedValue, precision: currency ? undefined : 0 },
                    },
                    [categoryAxis]: {
                        grid: { display: false },
                        ticks: { color: muted, maxRotation: 0, autoSkip: !horizontal },
                    },
                },
            },
        });
    }

    const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
    const symbols = Object.entries(data.symbol)
        .sort((left, right) => Math.abs(right[1]) - Math.abs(left[1]))
        .slice(0, 12);
    const patterns = Object.entries(data.patterns);

    draw("equity-chart", "line",
        data.close_dates.map((closed) => closed ? date.format(new Date(closed)) : "Start"),
        data.equity.map((paise) => paise / 100));
    draw("weekday-chart", "bar", weekdays.map((day) => day.slice(0, 3)),
        weekdays.map((day) => (data.weekday[day] ?? 0) / 100));
    draw("symbol-chart", "bar", symbols.map(([name]) => name),
        symbols.map(([, pnl]) => pnl / 100), { horizontal: true });
    draw("pattern-chart", "bar", patterns.map(([label]) => label),
        patterns.map(([, count]) => count), { horizontal: true, currency: false });
})();
