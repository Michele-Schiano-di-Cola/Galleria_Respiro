import { request } from "../api.js"
import {
    add, api, channel, date, explain, fields, get, line, link, message, money, name, params,
    prices, shows, states, status, t, time, types
} from "./shared.js"
import { editor, review } from "./editor.js"

const form = get("filters")
const filters = form.elements
const schedule = JSON.parse(get("schedule").textContent)
let controller, timer

function options(select, choices, current = select.value) {
    select.replaceChildren(new Option(select === filters.date ? t("Tutte", "All") : t("Tutti", "All"), ""))
    for (const [value, label] of choices) select.add(new Option(label, value))
    select.value = current
    if (select.selectedIndex < 0) select.selectedIndex = 0
}

function cascade(initial = false) {
    const exhibition = filters.exhibition.value
    const slots = schedule.filter(slot => !exhibition || slot.show === Number(exhibition))
    const days = [...new Set(slots.map(slot => slot.date))]
    options(filters.date, days.map(day => [day, date(day)]), initial ? params.get("date") : filters.date.value)
    const day = filters.date.value
    const choices = slots.filter(slot => !day || slot.date === day).map(slot => [
        slot.id, (day ? "" : date(slot.date) + " / ") + slot.time + (slot.active ? "" : t(" (rimosso)", " (removed)"))
    ])
    options(filters.slot, choices, initial ? params.get("slot") : filters.slot.value)
}

function render({ bookings, count, page, pages }) {
    const list = get("rows")
    list.replaceChildren()
    get("headings").hidden = !count
    get("count").textContent = count + (count === 1 ? t(" prenotazione", " booking") : t(" prenotazioni", " bookings"))
    for (const item of bookings) {
        const row = add(list, "a", "", "booking-row")
        row.href = link(item.booking_code)
        const visitor = add(row, "span", name(item))
        add(visitor, "small", item.booking_code.slice(0, 8).toUpperCase())
        add(row, "span", item.title)
        const when = add(row, "span", date(item.starts_at))
        add(when, "small", time(item))
        const size = add(row, "span", item.party_size)
        size.dataset.label = item.party_size === 1 ? t("persona", "person") : t("persone", "people")
        add(row, "span", channel(item))
        status(add(row, "span"), item)
        add(row, "span", t("Dettagli", "Details") + "  ›", "open")
    }
    get("page").textContent = t("Pagina ", "Page ") + page + t(" di ", " of ") + pages
    get("page").parentElement.hidden = pages <= 1
    get("previous").disabled = page === 1
    get("next").disabled = page === pages
    get("previous").onclick = () => load(page - 1, true)
    get("next").onclick = () => load(page + 1, true)
}

async function load(page = 1, scroll = false) {
    clearTimeout(timer)
    controller?.abort()
    controller = new AbortController()
    const { signal } = controller
    for (const [key, value] of new FormData(form)) params.set(key, value.trim())
    params.set("page", page)
    history.replaceState(null, "", link())
    document.querySelector(".languages [name=next]").value = link()
    get("create").href = link() + "&new=1"
    get("listing").setAttribute("aria-busy", "true")
    try {
        const data = await request(api + "?" + params, { signal })
        if (signal.aborted) return
        render(data)
        message("")
        if (scroll) get("count").scrollIntoView()
    } catch (error) {
        if (!signal.aborted) message(explain(error))
    } finally {
        if (!signal.aborted) get("listing").removeAttribute("aria-busy")
    }
}

function listing() {
    get("listing").hidden = false
    filters.q.value = params.get("q") || ""
    filters.exhibition.value = params.get("exhibition") || ""
    if (filters.exhibition.selectedIndex < 0) filters.exhibition.selectedIndex = 0
    options(filters.state, Object.entries(states), params.get("state") ?? (params.has("slot") ? "" : "confirmed"))
    cascade(true)
    form.onsubmit = event => { event.preventDefault(); load() }
    filters.q.oninput = () => {
        controller?.abort()
        clearTimeout(timer)
        timer = setTimeout(() => load(), 250)
    }
    form.onchange = event => {
        if (event.target === filters.q) return
        if (event.target === filters.exhibition) filters.date.value = ""
        if ([filters.exhibition, filters.date].includes(event.target)) {
            filters.slot.value = ""
            cascade()
        }
        load()
    }
    get("reset").onclick = () => {
        for (const field of form.elements) field.value = ""
        cascade()
        load()
    }
    load(params.get("page") || 1)
}

function detail(row, show) {
    get("detail").hidden = false
    get("status").hidden = false
    status(get("status"), row)
    document.querySelector("h1").textContent = name(row)
    const cover = show.images.find(photo => photo.position === 0)
    if (cover) {
        const image = get("cover")
        image.src = cover.url
        image.alt = cover.alt
        image.style.objectPosition = cover.focus_x + "% " + cover.focus_y + "%"
        image.hidden = false
    }
    get("title").textContent = row.title
    get("when").textContent = date(row.starts_at) + " / " + time(row)
    for (const [key, value] of [
        [t("Visitatori", "Visitors"), row.party_size], [t("Canale", "Channel"), channel(row)],
        [t("Braccialetto", "Wristband"), row.wristband], [t("Uscita entro le", "Leave by"), row.exit_by.slice(11, 16)]
    ]) {
        const group = add(get("facts"), "div")
        add(group, "dt", key)
        add(group, "dd", value)
    }
    get("facts").style.setProperty("--color", row.color)
    get("code").textContent = row.booking_code
    if (row.qr) {
        get("qr").hidden = get("pdf").hidden = false
        get("qr").src = row.qr
        get("pdf").href = row.pdf
    }
    if (row.cancellation_reason) {
        get("reason").hidden = false
        get("reason").textContent = t("Motivo dell’annullamento", "Cancellation reason") + " — " + row.cancellation_reason
    }
    fields.forEach((key, i) => line(get("bill"), row[key] + " × " + types[i], money(row[key] * prices(row)[i])))
    const label = row.payment_verified ? t("Pagamento verificato", "Payment verified") :
        row.history ? t("Totale prenotazione", "Booking total") : t("Da pagare in galleria", "Due at the gallery")
    line(get("bill"), label, money(row.total_cents), true)
    get("note").textContent = row.history || row.payment_verified ? "" :
        t("Verifica le agevolazioni all’ingresso. Il pagamento avviene in sede. ", "Check eligibility upon arrival. Payment is on site. ") + row.price_notice
    get("cancel").hidden = !row.can_cancel
    get("cancel").onclick = () => review(row, null)
    get("edit").hidden = !row.can_edit
    get("edit").href = link(row.booking_code, true)
    get("edit").parentElement.hidden = !row.can_cancel && !row.can_edit
    const saved = sessionStorage.getItem("booking-result")
    if (saved) {
        sessionStorage.removeItem("booking-result")
        message(saved, "success")
    }
}

async function start() {
    const code = params.get("code")
    if (!code && !params.has("new")) return listing()
    get("create").hidden = true
    get("back").href = link()
    get("back").textContent = t("← Prenotazioni", "← Bookings")
    if (!code) return editor(null)
    if (!/^[a-f0-9-]{36}$/i.test(code)) throw new Error("not_found")
    const row = await request(api + code + "/")
    if (params.has("edit") && row.can_edit) return editor(row)
    const show = await request(shows + row.exhibition_id + "/")
    detail(row, show)
}

window.addEventListener("pageshow", event => { if (event.persisted) location.reload() })
start().catch(error => message(explain(error)))
