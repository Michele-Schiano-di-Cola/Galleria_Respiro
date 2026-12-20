import { request } from "../api.js"
import { add, api, date, explain, fields, get, line, link, message, money, name, prices, shows, t, time, types } from "./shared.js"

const dialog = get("confirm-dialog")
const display = get("show")
const day = get("day")
const guest = get("guest")
const reason = get("change-reason")
let record, exhibition, slots, selected, counts, pending, controller
const size = () => counts.reduce((sum, value) => sum + value, 0)
const rates = () => prices(record || exhibition)
const amount = () => counts.reduce((sum, value, i) => sum + value * rates()[i], 0)
const places = slot => slot.available + (slot.id === record?.slot_id ? record.party_size : 0)

function choices() {
    const group = get("slots")
    group.replaceChildren()
    if (selected && (places(selected) < size() || !selected.starts_at.startsWith(day.value))) selected = null
    for (const slot of slots.filter(item => item.starts_at.startsWith(day.value))) {
        const n = places(slot)
        const button = add(group, "button", time(slot))
        button.type = "button"
        button.disabled = n < size()
        button.setAttribute("aria-pressed", selected === slot)
        add(button, "small", !n ? t("Completo", "Full") : slot.id === record?.slot_id ?
            t("Attuale, max ", "Current, max ") + n : n + (n === 1 ? t(" posto libero", " place left") : t(" posti liberi", " places left")))
        button.onclick = () => {
            selected = slot
            for (const other of group.children) other.setAttribute("aria-pressed", button === other)
            get("review").disabled = false
        }
    }
    get("review").disabled = !selected
}

function update() {
    const total = get("total")
    total.replaceChildren()
    add(total, "span", size() + (size() === 1 ? t(" visitatore", " visitor") : t(" visitatori", " visitors")))
    add(total, "span", money(amount()))
    Array.from(get("tickets").children).forEach((row, i) => {
        row.querySelector("b").textContent = counts[i]
        row.querySelectorAll("button")[0].disabled = !counts[i] || size() === 1
        row.querySelectorAll("button")[1].disabled = size() >= 5
    })
    choices()
}

async function refresh() {
    controller?.abort()
    controller = new AbortController()
    const { signal } = controller
    selected = null
    get("review").disabled = true
    const preferred = day.value || record?.starts_at.slice(0, 10)
    for (const id of ["slots", "day", "tickets", "total"]) get(id).replaceChildren()
    if (!display.value) {
        get("hint").textContent = t("Nessuna mostra disponibile.", "No exhibitions available.")
        return
    }
    try {
        const data = await request(shows + display.value + "/", { signal })
        if (signal.aborted) return
        exhibition = data
        slots = data.slots.filter(slot => record ? slot.online_open : !slot.ended)
        const days = [...new Set(slots.map(slot => slot.starts_at.slice(0, 10)))]
        for (const key of days) day.add(new Option(date(key), key))
        if (days.includes(preferred)) day.value = preferred
        selected = slots.find(slot => slot.id === record?.slot_id)
        get("hint").textContent = !slots.length ? t("Nessun turno disponibile.", "No available slots.") : record ?
            t("Per il turno attuale il massimo include i posti già prenotati dal gruppo.", "The current slot includes places already booked by this group.") :
            t("Seleziona un turno di ingresso.", "Select an entry slot.")
        types.forEach((type, i) => {
            const row = add(get("tickets"), "div", "", "split")
            add(add(row, "span", type), "small", money(rates()[i]))
            const buttons = add(row, "div", "", "actions")
            for (const delta of [-1, 1]) {
                const button = add(buttons, "button", delta > 0 ? "+" : "−", "step")
                button.type = "button"
                button.setAttribute("aria-label", (delta > 0 ? t("Aumenta ", "Increase ") : t("Riduci ", "Decrease ")) + type)
                button.onclick = () => { counts[i] += delta; update() }
                if (delta < 0) add(buttons, "b")
            }
        })
        update()
    } catch (error) {
        if (!signal.aborted) message(explain(error))
    }
}

export async function editor(row) {
    record = row
    counts = row ? fields.map(key => row[key]) : [1, 0, 0]
    get("editor").hidden = false
    document.querySelector("h1").textContent = row ? t("Modifica prenotazione", "Edit booking") :
        t("Crea prenotazione visitatore", "Create visitor booking")
    get("return").href = link(row?.booking_code)
    get("review").disabled = true
    if (row) {
        get("back").textContent = t("← Dettagli", "← Details")
        get("back").href = get("return").href
        display.add(new Option(row.title, row.exhibition_id))
        display.disabled = true
        guest.value = name(row)
        guest.readOnly = true
        get("onsite").hidden = true
        reason.parentElement.hidden = reason.disabled = false
        get("notice").hidden = row.walk_in
        get("terms").parentElement.hidden = get("terms").disabled = true
        get("prices").textContent = row.price_notice
    } else {
        const data = await request(shows)
        for (const show of data.exhibitions.filter(item => ["ongoing", "scheduled"].includes(item.state))) {
            display.add(new Option(show.translations[document.documentElement.lang].title, show.id))
        }
    }
    display.onchange = refresh
    day.onchange = choices
    get("editor").onsubmit = event => {
        event.preventDefault()
        guest.value = guest.value.trim()
        reason.value = reason.value.trim()
        if (!selected || !event.target.reportValidity()) return
        const data = Object.fromEntries(fields.map((key, i) => [key, counts[i]]))
        data.slot_id = selected.id
        if (row) data.reason = reason.value
        else Object.assign(data, { guest_name: guest.value, terms_accepted: true, expected_total: amount() })
        review(row, data)
    }
    await refresh()
}

export function review(row, data) {
    const cancel = !data
    const slot = cancel ? row : selected
    pending = { row, data }
    get("problem").hidden = true
    get("modal-heading").textContent = cancel ? t("Annullare la prenotazione?", "Cancel booking?") : t("Verifica prenotazione", "Review booking")
    get("summary").textContent = cancel ? name(row) + "\n" + row.title : guest.value + "\n" + display.selectedOptions[0].text
    const body = get("review-data")
    body.replaceChildren()
    line(body, t("Data", "Date"), date(slot.starts_at))
    line(body, t("Turno", "Slot"), time(slot))
    line(body, t("Visitatori", "Visitors"), cancel ? row.party_size : size())
    if (!cancel) {
        counts.forEach((count, i) => { if (count) line(body, types[i], count) })
        line(body, t("Totale", "Total"), money(amount()), true)
    }
    const field = get("cancel-reason")
    field.value = ""
    field.parentElement.hidden = field.disabled = !cancel
    get("explanation").textContent = cancel ?
        t("L’annullamento libera i posti dell’intero gruppo.", "Cancelling releases all places for the group.") +
        (row.walk_in ? "" : t(" Il visitatore riceverà un avviso nel profilo.", " The visitor will receive a profile notification.")) :
        t("Pagamento in galleria.", "Payment at the gallery.")
    get("confirm").classList.toggle("danger", cancel)
    get("confirm").textContent = cancel ? t("Conferma annullamento", "Confirm cancellation") : t("Conferma", "Confirm")
    dialog.showModal()
}

get("close").onclick = () => dialog.close()
dialog.oncancel = event => { if (get("confirm").disabled) event.preventDefault() }
get("confirmation").onsubmit = async event => {
    event.preventDefault()
    const { row, data } = pending
    const field = get("cancel-reason")
    field.value = field.value.trim()
    if (!field.reportValidity() || get("confirm").disabled) return
    get("confirm").disabled = get("close").disabled = true
    try {
        const result = await request(row ? api + row.booking_code + "/" : api, {
            method: !data ? "DELETE" : row ? "PATCH" : "POST", data: data || { reason: field.value }
        })
        const text = !data ? t("Prenotazione annullata. I posti sono di nuovo disponibili.", "Booking cancelled. Places released.") :
            row ? t("Prenotazione aggiornata.", "Booking updated.") : t("Prenotazione in sede creata.", "On-site booking created.")
        sessionStorage.setItem("booking-result", text)
        location.replace(link(result.booking_code))
    } catch (error) {
        if (data && ["insufficient_capacity", "price_changed", "booking_closed", "not_found"].includes(error.message)) {
            dialog.close()
            message(explain(error))
            await refresh()
        } else {
            get("problem").hidden = false
            get("problem").textContent = explain(error)
        }
    } finally {
        get("confirm").disabled = get("close").disabled = false
    }
}
