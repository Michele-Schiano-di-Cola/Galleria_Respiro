import { add, get, locale, t } from "./common.js"

const blue = "#1034a6"
const muted = "#505d74"
const money = new Intl.NumberFormat(locale, { style: "currency", currency: "EUR", useGrouping: "always" })
const count = new Intl.NumberFormat(locale, { useGrouping: "always" })
const day = (value, year) => new Date(value + "T12:00:00").toLocaleDateString(locale, {
    day: "numeric", month: "short", year: year ? "numeric" : undefined
})

const guide = {
    id: "peakLine",
    beforeDatasetsDraw(chart, args, { index }) {
        const { ctx, chartArea } = chart
        const point = chart.getDatasetMeta(0).data[index]
        ctx.save()
        ctx.strokeStyle = "#90a3ce"
        ctx.setLineDash([3, 3])
        ctx.beginPath()
        ctx.moveTo(point.x, chartArea.top)
        ctx.lineTo(point.x, chartArea.bottom)
        ctx.stroke()
        ctx.restore()
    }
}

export function plot(series, group, financial) {
    const canvas = get("trend")
    Chart.getChart(canvas)?.destroy()
    const hourly = group === "hourly"
    const keys = Object.keys(series)
    const values = Object.values(series).map(value => financial ? value / 100 : value)
    const format = value => (financial ? money : count).format(value)
    const peak = values.reduce((best, value, i) => value > values[best] ? i : best, 0)
    const label = (index, full = false) => hourly ? keys[index] : day(keys[index], full)
    canvas.parentElement.hidden = !keys.length
    get("values").hidden = !keys.length
    get("peak").textContent = ""
    get("values").querySelector("table").replaceChildren()
    if (!keys.length) {
        get("axis").textContent = financial ? t("Nessun incasso nel periodo.", "No revenue in this period.")
            : t("Nessun turno iniziato nel periodo.", "No time slots have started in this period.")
        return
    }
    get("peak").textContent = t("Picco", "Peak") + " / " + label(peak) + " — " + format(values[peak])
    const years = [...new Set(keys.map(key => key.slice(0, 4)))]
    const range = years.length === 1 ? years[0] : years[0] + " – " + years.at(-1)
    get("axis").textContent = hourly ? t("Inizio del turno", "Slot start time")
        : (financial ? t("Data di pagamento", "Payment date") : t("Giorni di apertura", "Opening days")) + ", " + range
    const table = get("values").querySelector("table")
    values.forEach((value, i) => {
        const row = table.insertRow()
        add(row, "th", label(i, true)).scope = "row"
        add(row, "td", format(value))
    })
    const gradient = canvas.getContext("2d").createLinearGradient(0, 0, 0, canvas.clientHeight)
    gradient.addColorStop(0, "#1034a61f")
    gradient.addColorStop(1, "#1034a600")
    new Chart(canvas, {
        type: hourly ? "bar" : "line",
        plugins: [guide],
        data: {
            labels: keys.map((key, index) => label(index, years.length > 1)),
            datasets: [{
                data: values,
                fill: true,
                borderColor: blue,
                borderWidth: hourly ? 0 : 2,
                backgroundColor: hourly ? values.map((value, i) => i === peak ? blue : "#506bc0") : gradient,
                maxBarThickness: 42,
                pointRadius: values.map((value, i) => i === peak ? 5 : values.length > 40 ? 1 : 4),
                pointBackgroundColor: values.map((value, i) => i === peak ? blue : "#fff"),
                pointHoverRadius: 6
            }]
        },
        options: {
            locale, responsive: true, maintainAspectRatio: false, animation: false,
            font: { family: "DM Sans, sans-serif" },
            interaction: { intersect: false, mode: "index" },
            plugins: {
                peakLine: { index: peak }, legend: { display: false },
                tooltip: { callbacks: {
                    title: items => label(items[0].dataIndex, true),
                    label: item => format(item.parsed.y)
                } }
            },
            scales: {
                x: {
                    offset: true,
                    grid: { drawOnChartArea: false },
                    ticks: { color: muted, maxRotation: 0, autoSkipPadding: 14 }
                },
                y: {
                    beginAtZero: true, suggestedMax: values[peak] || 1,
                    border: { dash: [3, 3] },
                    grid: { color: "#c5cfe3" },
                    ticks: { color: muted, maxTicksLimit: 6, precision: financial ? 2 : 0, callback: value => count.format(value) }
                }
            }
        }
    })
}
