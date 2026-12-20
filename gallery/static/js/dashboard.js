const get = id => document.getElementById(id)
const english = document.documentElement.lang === "en"
const tr = (it, en) => english ? en : it
const locale = english ? "en-GB" : "it-IT"
const finance = get("dashboard").dataset.section === "finance"
const endpoint = "/api/dashboard/" + get("dashboard").dataset.section + "/"
const charts = []
let timer
let page
let controller
const headings = {
    overview: tr("Panoramica", "Overview"), monitor: tr("Monitoraggio", "Live attendance"),
    statistics: tr("Statistiche mostre", "Exhibition statistics"), finance: tr("Analisi economica", "Finances")
}
const labels = {
    days: tr("Giorni di apertura", "Opening days"), visitors: tr("Ingressi registrati", "Admissions"),
    daily_average: tr("Media giornaliera", "Daily average"), booking_rate: tr("Tasso di prenotazione", "Booking rate"),
    occupancy_rate: tr("Occupazione effettiva", "Actual occupancy"), absence_rate: tr("Mancate presentazioni", "No-show rate"),
    digital_rate: tr("Prenotazioni online", "Online booking share"), revenue: tr("Incassi registrati", "Recorded revenue"),
    potential: tr("Incassi potenziali", "Potential revenue"), average_revenue: tr("Incasso per visitatore", "Revenue per visitor"),
    full: tr("Biglietti interi", "Full tickets"), reduced: tr("Biglietti ridotti", "Reduced tickets"),
    free: tr("Biglietti gratuiti", "Free tickets"), online: "Online", onsite: tr("In sede", "On site"),
    card: tr("Carta", "Card"), cash: tr("Contanti", "Cash"), other: tr("Altro", "Other"),
    unknown: tr("Non specificato", "Unspecified")
}
const formatMoney = cents => (cents / 100).toLocaleString(locale, {style: "currency", currency: "EUR"})
const clock = value => value.slice(11, 16)
const date = value => value.slice(0, 10).split("-").reverse().join("/")
const hours = row => clock(row.starts_at) + " – " + clock(row.ends_at)

function add(parent, tag, text = "", style = "") {
    const node = document.createElement(tag)
    node.textContent = text
    node.className = style
    parent.append(node)
    return node
}

function format(key, value) {
    if (value === null) return "—"
    if (["revenue", "potential", "average_revenue"].includes(key)) return formatMoney(value)
    return value.toLocaleString(locale, {maximumFractionDigits: 2}) + (key.endsWith("_rate") ? "%" : "")
}

function card(parent, label, value) {
    const section = add(parent, "div", "", "card")
    add(section, "span", label)
    add(section, "strong", value)
}

function panel(parent, title, wide = false) {
    const section = add(parent, "section", "", "panel" + (wide ? " wide" : ""))
    add(section, "h2", title)
    return section
}

function pair(parent, name, value) {
    const row = add(parent, "div", "", "row")
    add(row, "span", name)
    add(row, "strong", value ?? "—")
}

function table(parent, headers) {
    const grid = add(add(parent, "div", "", "scroll"), "table")
    const row = add(add(grid, "thead"), "tr")
    for (const header of headers) add(row, "th", header)
    return add(grid, "tbody")
}

function renderLive(data) {
    const next = data.bands.find(b => b.state === "next")
    const current = data.bands.find(b => b.state === "regular")
    get("stamp").textContent = tr("Aggiornato alle ", "Updated at ") + data.timestamp.slice(11, 19)
    const summary = get("summary")
    summary.replaceChildren()
    summary.hidden = page !== "overview"
    card(summary, tr("Presenti", "Inside"), data.present + " / " + data.capacity)
    card(summary, tr("Ingressi oggi", "Admitted today"), data.admissions)
    card(summary, tr("Attesi al prossimo turno", "Next slot arrivals"), next ? data.expected : "—")
    card(summary, tr("Oltre l’orario", "Overdue"), data.overdue)
    const alerts = get("alerts")
    alerts.replaceChildren()
    const messages = {
        late: tr("Uscita da verificare. Persone oltre l’orario previsto", "Check departures. Visitors past their exit time") + " · " + data.overdue,
        capacity: tr("Raggiunto almeno il 90% della capienza", "At least 90% of capacity reached"),
        soon: tr("Il prossimo turno inizia entro 10 minuti", "Next slot starts within 10 minutes") + " · " + (next ? hours(next) : "")
    }
    for (const type of data.alerts) add(alerts, "div", messages[type], "alert " + type)
    const content = get("live-content")
    content.replaceChildren()
    if (page === "overview") {
        const programme = panel(content, tr("Programma", "Programme"))
        pair(programme, tr("Mostra in corso", "Current exhibition"), data.current)
        pair(programme, tr("Turno attuale", "Current slot"), current ? current.letter + " · " + hours(current) : null)
        pair(programme, tr("Prossimo turno", "Next slot"), next ? date(next.starts_at) + " · " + hours(next) : null)
        pair(programme, tr("Prossima mostra", "Next exhibition"), data.following)
        const reception = panel(content, tr("Accoglienza", "Reception"))
        pair(reception, tr("Nel proprio turno", "In their slot"), data.regular)
        pair(reception, tr("In estensione", "Extended visit"), data.extended)
        pair(reception, tr("Posti fisici liberi", "Remaining capacity"), data.remaining)
        add(reception, "a", tr("Controlla i braccialetti →", "Check wristbands →")).href = "#monitor"
        return
    }
    const occupancy = panel(content, tr("Capienza", "Capacity"))
    const rate = data.present * 100 / data.capacity
    const color = rate >= 100 ? "#b83226" : rate >= 80 ? "#d45d23" : rate >= 60 ? "#d8aa26" : "#177660"
    const meter = add(occupancy, "div", "", "gauge")
    meter.style.background = "conic-gradient(" + color + " " + rate + "%, #e9eee8 0)"
    add(meter, "strong", Math.round(rate) + "%")
    const groups = panel(content, tr("Persone in sala", "Visitors inside"))
    pair(groups, tr("Totale", "Total"), data.present + " / 60")
    pair(groups, tr("Nel proprio turno", "In their slot"), data.regular)
    pair(groups, tr("Permanenza aggiuntiva", "Extended visit"), data.extended)
    pair(groups, tr("Oltre l’orario", "Overdue"), data.overdue)
    pair(groups, tr("Posti fisici liberi", "Remaining capacity"), data.remaining)
    const bands = panel(content, tr("Braccialetti", "Wristbands"), true)
    if (!data.bands.length) {
        add(bands, "p", tr("Nessun turno in programma.", "No slots scheduled."))
        return
    }
    const body = table(bands, [tr("Turno", "Slot"), tr("Ingresso", "Entry"), tr("Uscita entro", "Leave by"), tr("Presenti", "Inside"), tr("Stato", "Status")])
    for (const band of data.bands) {
        const row = add(body, "tr")
        const id = add(row, "th")
        add(id, "span", "", "dot").style.background = band.color
        id.append(band.letter)
        add(row, "td", date(band.starts_at) + " · " + hours(band))
        add(row, "td", clock(band.exit_by))
        add(row, "td", band.inside)
        const statuses = {
            next: tr("Attesi ", "Expected ") + band.reserved,
            extended: tr("Estensione", "Extended"),
            regular: tr("Regolare", "On time"),
            overdue: tr("Ritardo ", "Overdue ") + band.late_minutes + " min"
        }
        const link = add(add(row, "td"), "a", statuses[band.state])
        link.href = "/visits/?slot=" + band.id
    }
}

function plot(title, type, results, field, amounts = false) {
    const section = panel(get("charts"), title)
    const ring = type === "doughnut"
    const keys = [...new Set(results.flatMap(result => Object.keys(result[field])))].sort()
    if (type === "line" && keys.length === 1) type = "bar"
    if (!keys.some(k => results.some(r => r[field][k]))) {
        add(section, "p", tr("Nessun dato nel periodo selezionato.", "No data for this period."))
        return
    }
    const palette = ["#167260", "#c37143", "#5a729e", "#c8ac52", "#947ab3"]
    const datasets = results.map((r, i) => ({
        label: r.name,
        data: keys.map(k => field === "daily" && !(k in r[field]) ? null : (r[field][k] || 0) / (amounts ? 100 : 1)),
        backgroundColor: ring ? palette : palette[i], borderColor: ring ? "#fff" : palette[i],
        borderWidth: 2, pointRadius: 3, tension: 0.1
    }))
    const canvas = add(add(section, "div", "", "plot"), "canvas")
    canvas.setAttribute("aria-label", title)
    canvas.setAttribute("role", "img")
    const names = keys.map(k => field === "daily" ? date(k) : labels[k] || k)
    charts.push(new Chart(canvas, {
        type, data: {labels: names, datasets},
        options: {
            locale, responsive: true, maintainAspectRatio: false, animation: false,
            plugins: {legend: {display: ring || results.length > 1, position: "bottom"}},
            scales: ring ? {} : {y: {beginAtZero: true, ticks: {precision: amounts ? 2 : 0}}}
        }
    }))
    const detail = add(section, "details")
    add(detail, "summary", tr("Valori del grafico", "Chart values"))
    const body = table(detail, [title, ...results.map(r => r.name)])
    keys.forEach((key, index) => {
        const row = add(body, "tr")
        add(row, "th", names[index])
        results.forEach(r => add(row, "td", field === "daily" && !(key in r[field]) ? "—" : format(amounts ? "revenue" : "count", r[field][key] || 0)))
    })
}

function renderReport(data, query) {
    const metrics = get("metrics")
    metrics.replaceChildren()
    get("charts").replaceChildren()
    charts.splice(0).forEach(chart => chart.destroy())
    get("results").hidden = false
    const results = data.results
    get("selection").textContent = results.map(item => item.name).join(" / ") + " · " +
        (data.start ? date(data.start) + " – " + date(data.end) : tr("Tutto il periodo", "All dates"))
    for (const file of ["csv", "pdf"]) get(file).href = endpoint + file + "/?" + query
    if (finance) {
        const grid = add(metrics, "div", "", "cards finance")
        for (const [k,v] of Object.entries(results[0].metrics)) card(grid, labels[k], format(k,v))
        plot(tr("Incassi giornalieri (€)", "Daily revenue (€)"), "line", results, "daily", true)
        plot(tr("Incassi per modalità (€)", "Revenue by method (€)"), "doughnut", results, "methods", true)
    } else {
        const box = add(metrics, "div", "", "panel")
        const body = table(box, [tr("Indicatore", "Metric"), ...results.map(item => item.name)])
        for (const key of Object.keys(results[0].metrics)) {
            const row = add(body, "tr")
            add(row, "th", labels[key])
            for (const result of results) add(row, "td", format(key, result.metrics[key]))
        }
        add(box, "small", tr("Le mancate presentazioni si riferiscono ai soli turni conclusi.", "No-shows are calculated for completed slots only."))
        plot(tr("Visitatori per giorno", "Daily visitors"), "line", results, "daily")
        plot(tr("Ingressi per turno", "Admissions by slot"), "bar", results, "hourly")
        plot(tr("Canale di prenotazione", "Booking channel"), "doughnut", results, "channels")
    }
}

async function refresh() {
    controller?.abort()
    controller = new AbortController()
    const live = ["overview", "monitor"].includes(page)
    const query = new URLSearchParams(new FormData(get("filters")))
    try {
        const response = await fetch(live ? "/api/dashboard/live/" : endpoint + "?" + query, {signal: controller.signal})
        if (!response.ok) throw new Error()
        const data = await response.json()
        get("error").hidden = true
        if (live) renderLive(data)
        else renderReport(data, query)
    } catch (error) {
        if (error.name === "AbortError") return
        get("error").textContent = tr("Dati non disponibili. Verifica la sessione e i filtri.", "Data unavailable. Check your session and filters.")
        get("error").hidden = false
        if (!live) get("results").hidden = true
    }
}

function navigate() {
    clearInterval(timer)
    page = finance ? "finance" : ["monitor", "statistics"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "overview"
    const live = page === "overview" || page === "monitor"
    get("title").textContent = headings[page]
    document.querySelectorAll("nav a").forEach(a => a.classList.toggle("active", a.dataset.page === page))
    get("reports").hidden = live
    if (!finance) {
        get("live").hidden = get("refresh-box").hidden = !live
        get("refresh").onclick = refresh
        if (live) timer = setInterval(refresh, 10000)
    }
    refresh()
}

get("filters").onchange = () => {
    controller?.abort()
    get("results").hidden = true
    document.querySelectorAll("input[type=date]").forEach(input => {
        input.disabled = input.parentElement.hidden = get("period").value !== "custom"
    })
    if (!finance) {
        const compare = get("compare")
        compare.disabled = !get("show").value
        if (compare.disabled || compare.value === get("show").value) compare.value = ""
        for (const option of compare.options) option.disabled = Boolean(option.value && option.value === get("show").value)
    }
}
get("filters").onsubmit = event => {
    event.preventDefault()
    refresh()
}
get("languages").onsubmit = event => {
    event.target.elements.next.value = location.pathname + location.hash
}
window.addEventListener("hashchange", navigate)
navigate()
