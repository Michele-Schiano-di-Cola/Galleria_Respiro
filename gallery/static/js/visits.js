import { request } from "./api.js"
import { add, get, t, date, time, params, api, channel, name, line, message, explain, states } from "./bookings/shared.js"
import { controls, walkIn } from "./bookings/reception.js"

const directory = get("rows")
const desk = get("desk")
const detail = get("detail")
const slot = get("slot")
const state = get("state")
const query = get("query")
const endpoint = get("manager").dataset.reception
const initialSlot = params.get("slot")
const compact = matchMedia("(max-width: 960px)")
const size = 6
let data
let selected
let page = 1
let revision = 0
let previousDetail
let searchResult
const priority = row => row.can_enter ? 0 : row.state === "overdue" ? 1 : row.present ? 2 : row.state === "confirmed" ? 3 : 4
const comparison = row => row && JSON.stringify([row, row.ends_at <= data.summary.timestamp, Math.min(row.party_size - row.entered, data.summary.remaining)])
const clock = value => value.slice(11, 16)
const localDay = value => value.slice(0, 10)
const today = value => localDay(value) === localDay(data.summary.timestamp)

function phase(parent, row) {
    const node = add(parent, "span", states[row.state], "phase")
    if (row.state === "overdue") {
        node.classList.add("late")
        node.textContent = row.overdue_minutes ? row.overdue_minutes + t(" min di ritardo", " min overdue") : states.overdue
    } else if (row.can_enter) {
        node.textContent = row.entered ? t("Ingresso parziale", "Partial entry") : t("In attesa", "Waiting")
    } else if (row.present) {
        const extended = row.ends_at <= data.summary.timestamp
        node.classList.add(extended ? "extended" : "inside")
        node.textContent = extended ? t("Permanenza estesa", "Extended stay") : t("In sala", "Inside")
    } else if (row.state === "confirmed") node.textContent = t("In programma", "Upcoming")
    else if (row.state === "completed") node.textContent = t("Uscita registrata", "Checked out")
}

function wristband(parent, row) {
    const band = add(parent, "span", "", "band")
    add(band, "i").style.backgroundColor = row.color
    add(band, "span", row.wristband)
}

function summary() {
    const stats = data.summary
    const box = get("summary")
    box.replaceChildren()
    const info = add(box, "div", "", "feature")
    if (stats.cover) {
        const image = add(info, "img")
        image.src = stats.cover
        image.alt = ""
        image.style.objectPosition = stats.focus_x + "% " + stats.focus_y + "%"
    }
    const show = add(info, "div")
    add(show, "h2", stats.current || t("Nessuna mostra in corso", "No current exhibition"))
    const stamp = new Date(stats.timestamp).toLocaleString(document.documentElement.lang, {
        dateStyle: "full", timeStyle: "short", timeZone: "Europe/Rome"
    })
    add(show, "small", stamp[0].toUpperCase() + stamp.slice(1))
    if (!stats.current && stats.following) add(show, "small", t("Prossima mostra / ", "Next exhibition / ") + stats.following + " / " + date(stats.opening))
    function metric(label, number, kind = "") {
        const group = add(box, "div", "", "metric")
        add(group, "small", label)
        return add(group, "div", number, kind)
    }
    const waiting = data.bookings.reduce((sum, row) => sum + (row.can_enter ? row.party_size - row.entered : 0), 0)
    add(metric(t("In sala", "Inside"), stats.present), "span", " / " + stats.capacity)
    metric(t("Ingressi di oggi", "Entries today"), stats.admissions)
    metric(t("Da far entrare", "Awaiting entry"), waiting)
    metric(t("Oltre l’orario", "Overdue"), stats.overdue, stats.overdue ? "late" : "")
}

function showRecord(row) {
    const key = comparison(row) || Boolean(data.current)
    if (previousDetail === key) return
    previousDetail = key
    detail.replaceChildren()
    if (!row) {
        desk.classList.remove("opened")
        add(detail, "h2", data.current ? t("Scheda visitatore", "Visitor details") : t("Nessun turno in corso", "No active slot"))
        add(detail, "p", t("Cerca un nominativo o usa il codice del QR per consultare la prenotazione.", "Find a visitor by name or enter the QR code to view the booking."))
        return
    }
    const meta = add(detail, "div", "", "split meta")
    phase(meta, row)
    add(meta, "small", channel(row))
    add(detail, "h2", name(row))
    add(detail, "code", row.booking_code)
    if (!today(row.starts_at)) add(detail, "p", row.title + " / " + date(row.starts_at))
    const timing = add(detail, "div", "", "timing split")
    wristband(timing, row)
    add(timing, "span", time(row))
    add(timing, "span", t("Uscita entro le ", "Leave by ") + clock(row.exit_by))
    line(detail, t("Entrati / prenotati", "Entered / booked"), row.entered + " / " + row.party_size)
    line(detail, t("Usciti / in sala", "Exited / inside"), row.exited + " / " + row.present)
    if (row.state === "overdue") add(detail, "div", t("Tempo di visita terminato. Verifica le persone ancora in sala.", "Visit time has ended. Check who is still inside."), "alert warning")
    controls(detail, row, () => data.summary, result => reload(result, false))
}

function matches() {
    const terms = query.value.toLowerCase().trim().split(/\s+/)
    const rows = [...data.bookings]
    if (searchResult && !rows.some(row => row.booking_code === searchResult.booking_code)) rows.push(searchResult)
    return rows.filter(row => {
        if (slot.value && row.slot_id !== Number(slot.value)) return false
        if (state.value === "active" && !row.can_enter && !row.present) return false
        if (state.value === "waiting" && !row.can_enter) return false
        if (state.value === "inside" && !row.present) return false
        if (state.value === "overdue" && row.state !== "overdue") return false
        return terms.every(term => name(row).toLowerCase().includes(term) || row.booking_code.replaceAll("-", "").startsWith(term.replaceAll("-", "")))
    })
}

function open(row) {
    selected = row.booking_code
    for (const button of directory.children) button.setAttribute("aria-pressed", button.dataset.code === selected)
    showRecord(row)
    if (compact.matches) {
        desk.classList.add("opened")
        get("return").focus()
        desk.scrollIntoView()
    }
}

function render() {
    const rows = matches()
    const pages = Math.ceil(rows.length / size)
    page = Math.max(1, Math.min(page, pages))
    const visible = rows.slice((page - 1) * size, page * size)
    const current = visible.find(row => row.booking_code === selected)
    if (!current) desk.classList.remove("opened")
    selected = (current || visible[0])?.booking_code
    get("matches").textContent = rows.length + (rows.length === 1 ? t(" risultato", " result") : t(" risultati", " results"))
    const focused = directory.contains(document.activeElement) ? document.activeElement.dataset.code : null
    directory.replaceChildren()
    if (!visible.length) add(directory, "p", data.bookings.length || query.value || slot.value
        ? t("Nessuna prenotazione corrisponde ai filtri.", "No bookings match these filters.")
        : t("Nessuna prenotazione per oggi.", "No bookings for today."))
    for (const row of visible) {
        const button = add(directory, "button", "", "person")
        button.dataset.code = row.booking_code
        button.setAttribute("aria-pressed", selected === row.booking_code)
        const label = add(button, "span", name(row))
        const when = (today(row.starts_at) ? "" : date(row.starts_at) + " ") + clock(row.starts_at)
        add(label, "small", row.booking_code.slice(0, 8).toUpperCase() + " / " + when + " / " + row.party_size +
            (row.party_size === 1 ? t(" persona", " person") : t(" persone", " people")))
        wristband(button, row)
        phase(button, row)
        button.onclick = () => open(row)
        if (row.booking_code === focused) button.focus({ preventScroll: true })
    }
    document.querySelector(".reception .pagination").hidden = pages <= 1
    get("page").textContent = t("Pagina ", "Page ") + page + " / " + pages
    get("prev").disabled = page === 1
    get("next").disabled = page >= pages
    showRecord(current || visible[0])
}

function filter() {
    page = 1
    selected = null
    searchResult = null
    render()
}

function searchedCode() {
    const code = query.value.trim().replaceAll("-", "").toLowerCase()
    if (/^[a-f0-9]{32}$/.test(code)) return code.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5")
}

async function outsideSchedule(code, rows) {
    if (!code || rows.some(row => row.booking_code === code)) return null
    try {
        return await request(api + code + "/")
    } catch (error) {
        if (error.status !== 404) throw error
        return null
    }
}

get("lookup").onsubmit = async event => {
    event.preventDefault()
    const term = query.value
    slot.value = ""
    state.value = "all"
    page = 1
    selected = null
    directory.replaceChildren()
    detail.replaceChildren()
    previousDetail = undefined
    document.querySelector(".reception .pagination").hidden = true
    get("matches").textContent = t("Ricerca in corso…", "Searching…")
    message("")
    if (!await reload() || term !== query.value) return
    const rows = matches()
    if (rows.length === 1) open(rows[0])
}
query.oninput = () => {
    if (!query.value) filter()
}
slot.onchange = state.onchange = filter
get("reset").onclick = () => {
    slot.value = query.value = ""
    state.value = "active"
    filter()
}
get("prev").onclick = () => { page--; render() }
get("next").onclick = () => { page++; render() }
get("return").onclick = () => {
    desk.classList.remove("opened")
    directory.querySelector('[aria-pressed="true"]')?.focus()
}
get("create").onclick = event => {
    if (!data?.current?.available) return
    event.preventDefault()
    walkIn(data.current, result => reload(result, true))
}

async function reload(result, created = false) {
    const version = ++revision
    const url = new URL(endpoint, location.origin)
    if (initialSlot && /^\d{1,18}$/.test(initialSlot)) url.searchParams.set("slot", initialSlot)
    try {
        const code = created ? null : searchedCode()
        const response = await request(url)
        const extra = await outsideSchedule(code, response.bookings)
        if (version !== revision || (get("dialog").open && !get("operation").inert)) return
        const preferred = data ? slot.value : initialSlot
        if (!data && initialSlot) state.value = "all"
        searchResult = code === searchedCode() ? extra : null
        data = response
        data.bookings.sort((a, b) => priority(a) - priority(b))
        summary()
        slot.length = 1
        data.slots.sort((a, b) => a.starts_at.localeCompare(b.starts_at))
        for (const turn of data.slots) {
            const day = today(turn.starts_at) ? "" : date(turn.starts_at) + " / "
            slot.add(new Option(day + clock(turn.starts_at) + " / " + turn.wristband, turn.id))
        }
        if (preferred) slot.value = preferred
        if (slot.selectedIndex < 0) slot.selectedIndex = 0
        desk.hidden = false
        if (result) {
            selected = result.booking_code
            if (created) {
                slot.value = query.value = ""
                state.value = "active"
            }
            message(created ? t("Prenotazione creata. Registra l’ingresso dopo la verifica.", "Booking created. Check in after verification.")
                : t("Movimento registrato per ", "Movement recorded for ") + name(result) + ".", "success")
        }
        const index = matches().findIndex(row => row.booking_code === selected)
        if (index >= 0) page = Math.floor(index / size) + 1
        render()
        if (created && result && index >= 0) open(matches()[index])
        return true
    } catch (error) {
        if (version !== revision) return
        get("matches").textContent = ""
        message(result ? t("Operazione registrata. Aggiorna i dati prima di continuare.", "Saved. Refresh before continuing.") : explain(error))
        if (result) desk.hidden = true
    }
}
get("refresh").onclick = () => {
    message("")
    reload()
}
reload()
setInterval(() => {
    if (!document.hidden && !get("dialog").open && !document.activeElement.matches("#query, #slot, #state")) reload()
}, 30000)
