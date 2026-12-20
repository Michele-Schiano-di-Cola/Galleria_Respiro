import { add, get, load, locale, t } from "./common.js"
import { plot } from "./trend.js"

const filters = get("filters")
const financial = filters.dataset.section === "finance"
const labels = financial ? {
    revenue: t("Incassi registrati", "Recorded revenue"),
    potential: t("Incassi potenziali", "Potential revenue"),
    average_revenue: t("Media per visitatore", "Average per visitor"),
    full: t("Biglietti interi", "Full-price tickets"),
    reduced: t("Biglietti ridotti", "Reduced tickets"),
    free: t("Biglietti gratuiti", "Free tickets")
} : {
    visitors: t("Ingressi registrati", "Recorded entries"),
    booking_rate: t("Tasso di prenotazione", "Booking rate"),
    daily_average: t("Media giornaliera", "Daily average"),
    days: t("Giorni di apertura", "Opening days"),
    occupancy_rate: t("Occupazione effettiva", "Actual occupancy"),
    absence_rate: t("Mancate presentazioni", "No-show rate"),
    digital_rate: t("Prenotazioni online", "Online bookings")
}
const groups = financial ? {
    card: t("Carta", "Card"), cash: t("Contanti", "Cash"),
    other: t("Altro", "Other"), unknown: t("Non specificato", "Unspecified")
} : { online: "Online", onsite: t("In galleria", "At the gallery") }
const currency = new Intl.NumberFormat(locale, { style: "currency", currency: "EUR", useGrouping: "always" })
const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 2, useGrouping: "always" })
const amount = value => financial ? currency.format(value / 100) : number.format(value)
const date = value => new Date(value + "T12:00:00").toLocaleDateString(locale, { dateStyle: "long" })
let current
let group = "daily"

function metric(key, value) {
    if (value == null) return "—"
    if (["revenue", "potential", "average_revenue"].includes(key)) return amount(value)
    return number.format(value) + (key.endsWith("_rate") ? "%" : "")
}

function distribution(result) {
    const values = financial ? result.methods : result.channels
    const total = Object.values(values).reduce((sum, n) => sum + n, 0)
    const legend = get("legend")
    legend.replaceChildren()
    const colors = ["#1034a6", "#00866b", "#e88a09", "#7352a3"]
    let offset = 0
    const stops = []
    Object.entries(groups).forEach(([key, label], index) => {
        if (key === "unknown" && !values[key]) return
        const value = values[key] || 0
        const percent = total ? value * 100 / total : 0
        stops.push(colors[index] + " " + offset + "% " + (offset + percent) + "%")
        offset += percent
        const item = add(legend, "div")
        add(item, "span", label).style.setProperty("--color", colors[index])
        add(item, "strong", amount(value))
        add(item, "span", total ? percent.toLocaleString(locale, { maximumFractionDigits: 1 }) + "%" : "—")
    })
    document.querySelector(".donut").style.background = total ? "conic-gradient(" + stops.join(",") + ")" : "#e2e7f2"
    get("total").textContent = amount(total)
}

function indicators(results) {
    const table = get("indicators")
    table.replaceChildren()
    const header = table.createTHead().insertRow()
    const body = table.createTBody()
    for (const name of [t("Indicatore", "Metric"), ...results.map(item => item.name)]) {
        add(header, "th", name).scope = "col"
    }
    function append(label, values) {
        const row = body.insertRow()
        add(row, "th", label).scope = "row"
        for (const value of values) add(row, "td", value)
    }
    for (const [key, label] of Object.entries(labels)) {
        append(label, results.map(item => metric(key, item.metrics[key])))
    }
    if (financial) {
        for (const [key, label] of Object.entries(groups)) {
            if (key in current.methods) append(label, [amount(current.methods[key])])
        }
    }
}

function render({ start, end, results }, query) {
    current = results[0]
    const comparison = results.length === 2
    get("selection").textContent = comparison ? t("Confronto mostre", "Exhibition comparison") : current.name
    get("range").textContent = start ? date(start) + " – " + date(end) : t("Tutte le date", "All dates")
    for (const format of ["csv", "pdf"]) get(format).href = filters.dataset[format] + "?" + query
    get("results").hidden = false
    get("summary").hidden = comparison
    indicators(results)
    if (comparison) return
    const metrics = get("metrics")
    metrics.replaceChildren()
    for (const [key, label] of Object.entries(labels).slice(0, 3)) {
        const tile = add(metrics, "div")
        add(tile, "dt", label)
        add(tile, "dd", metric(key, current.metrics[key]))
    }
    distribution(current)
    plot(current[group], group, financial)
}

function update() {
    const compare = get("compare")
    if (compare) {
        const selected = get("show").value
        if (!selected || compare.value === selected) compare.value = ""
        compare.disabled = !selected
        for (const option of compare.options) option.disabled = Boolean(selected && option.value === selected)
    }
    const custom = get("period").value === "custom"
    get("dates").hidden = !custom
    for (const field of get("dates").querySelectorAll("input")) field.disabled = !custom
    const query = new URLSearchParams(new FormData(filters))
    for (const key of ["show", "compare"]) {
        if (!query.get(key)) query.delete(key)
    }
    const search = query.toString() === "period=all" ? "" : "?" + query
    history.replaceState(null, "", location.pathname + search)
    document.querySelectorAll(".languages input[name=next]").forEach(input => input.value = location.pathname + location.search)
    get("results").hidden = true
    const alert = get("dashboard-error")
    alert.hidden = true
    if (custom && (!filters.checkValidity() || query.get("start") > query.get("end"))) {
        alert.textContent = t("Scegli un intervallo di date valido.", "Select a valid date range.")
        alert.hidden = false
        return
    }
    load(filters.dataset.url + "?" + query, data => {
        if (location.search === search) render(data, query)
    })
}

for (const button of document.querySelectorAll("[data-group]")) {
    button.addEventListener("click", () => {
        group = button.dataset.group
        for (const option of document.querySelectorAll("[data-group]")) option.setAttribute("aria-pressed", option === button)
        plot(current[group], group, financial)
    })
}
const params = new URLSearchParams(location.search)
for (const field of filters.elements) {
    if (params.has(field.name)) field.value = params.get(field.name)
}
if (!get("period").value) get("period").value = "all"
filters.addEventListener("change", update)
filters.addEventListener("submit", event => event.preventDefault())
update()
