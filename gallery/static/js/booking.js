import { request } from "./api.js"
import { setupAccess } from "./access.js"

const $ = selector => document.querySelector(selector)
const english = document.documentElement.lang === "en"
const t = (it, en) => english ? en : it
const locale = english ? "en-GB" : "it-IT"
const currency = new Intl.NumberFormat(locale, {maximumFractionDigits: 2})
const dateFormat = new Intl.DateTimeFormat(locale, {weekday: "long", day: "numeric", month: "long", year: "numeric"})
const dateLabel = value => dateFormat.format(new Date(value + "T12:00:00"))
const money = cents => currency.format(cents / 100) + " €"
const hour = date => date.slice(11, 16)
const dateOf = slot => slot.starts_at.slice(0, 10)
const range = slot => hour(slot.starts_at) + " – " + hour(slot.ends_at)
const names = [t("Intero", "Full"), t("Ridotto", "Reduced"), t("Gratuito", "Free")]
const fields = ["full_count", "reduced_count", "free_count"]
const {visitor, original, ticket, active} = JSON.parse($("#booking-data").textContent)
const query = new URLSearchParams(location.search)
const showId = original?.exhibition_id || Number(query.get("show"))
const choice = Array.from($(".choices").children).find(link => Number(link.dataset.show) === showId)
const heading = $("#booking h1")
const day = $("#day")
const next = $("#continue")
const feedback = $("#feedback")
const draftKey = "booking-selection"
const pageUrl = location.pathname + location.search
let step = 0
let show
let slots = []
let selected
let fares = original ? fields.flatMap((field, index) => Array(original[field]).fill(index)) : [0]
let saving = false

function add(parent, tag, text = "", className = "") {
    const node = document.createElement(tag)
    node.textContent = text
    node.className = className
    parent.append(node)
    return node
}

function line(parent, label, value, style = "line") {
    const row = add(parent, "div", "", style)
    add(row, "span", label)
    add(row, "b", value)
}

function report(message, type = "error") {
    feedback.hidden = !message
    feedback.textContent = message
    feedback.className = "alert " + type
    if (message && type === "error") feedback.focus()
}

function saveDraft(target = step) {
    if (!show || saving || ticket) return
    const draft = {mode: $("#access")?.dataset.mode, url: pageUrl, day: day.value, id: selected?.id, fares, target, time: Date.now()}
    sessionStorage.setItem(draftKey, JSON.stringify(draft))
}

function readDraft() {
    try {
        const draft = JSON.parse(sessionStorage.getItem(draftKey))
        sessionStorage.removeItem(draftKey)
        if (draft?.url === pageUrl && Date.now() - draft.time < 120000 && Array.isArray(draft.fares)
            && draft.fares.length >= 1 && draft.fares.length <= 5 && draft.fares.every(k => [0, 1, 2].includes(k))) {
            return draft
        }
    } catch {
        return null
    }
}

function facts(parent, date, slot, count) {
    if (date) line(parent, t("Data", "Date"), dateLabel(date))
    if (slot) {
        line(parent, t("Turno", "Time slot"), range(slot))
        line(parent, t("Uscita entro le", "Leave by"), hour(slot.exit_by))
    }
    line(parent, t("Visitatori", "Visitors"), count)
}

function counts() {
    return Object.fromEntries(fields.map((field, i) => [field, fares.filter(k => k === i).length]))
}

function prices(record) {
    return [record.price_cents, record.reduced_price_cents, 0]
}

function total() {
    const rates = prices(original || show)
    return fares.reduce((amount, fare) => amount + rates[fare], 0)
}

function breakdown(parent, rates, quantities, amount) {
    fields.forEach((field, i) => {
        const count = quantities[field]
        if (count) line(parent, count + " × " + names[i], money(count * rates[i]))
    })
    line(parent, t("Totale in galleria", "Total on arrival"), money(amount), "total")
}

function summary() {
    const box = $("#summary")
    box.replaceChildren(choice.querySelector(".cover").cloneNode(true))
    add(box, "h3", show.title)
    add(box, "p", choice.querySelector(".artist").textContent)
    facts(box, day.value, selected, fares.length)
    const items = $("#lineitems")
    items.replaceChildren()
    items.hidden = step === 1
    if (step > 1) breakdown(items, prices(original || show), counts(), total())
}

function receipt() {
    heading.textContent = t("Il tuo biglietto", "Your ticket")
    $(".steps").hidden = $(".choices").hidden = true
    $("#receipt").hidden = false
    $(".receipt h2").textContent = ticket.title
    const details = $("#details")
    line(details, t("Intestatario", "Booking holder"), visitor)
    facts(details, dateOf(ticket), ticket, ticket.party_size)
    line(details, t("Braccialetto", "Wristband"), ticket.wristband)
    breakdown(details, prices(ticket), ticket, ticket.total_cents)
    $(".stub img").src = ticket.qr
    $(".stub code").textContent = ticket.booking_code
    $("#pdf").href = ticket.pdf
    report(ticket.price_notice, "warning")
}

function schedule() {
    const group = fares.length
    for (const button of document.querySelectorAll("[data-size]")) {
        button.setAttribute("aria-pressed", String(Number(button.dataset.size) === group))
    }
    const rows = slots.filter(slot => dateOf(slot) === day.value)
    const possible = rows.filter(slot => slot.online_open && slot.available >= group)
    const best = Math.min(...possible.map(slot => slot.potential_visitors))
    if (!possible.includes(selected)) selected = null
    const list = $(".slots")
    list.replaceChildren()
    for (const slot of rows) {
        const button = add(list, "button", "", "slot")
        button.disabled = !possible.includes(slot)
        button.dataset.slot = slot.id
        button.setAttribute("aria-pressed", String(selected === slot))
        add(button, "span", range(slot))
        const available = slot.available
        let text = t("Completo", "Full")
        if (available) text = available + (available === 1 ? t(" posto libero", " place left") : t(" posti liberi", " places left"))
        add(button, "small", slot.online_open ? text : t("Chiuso", "Closed"))
        add(button, "b", !button.disabled && slot.potential_visitors === best ? t("Consigliato", "Suggested") : "")
        add(button, "i").setAttribute("aria-hidden", "true")
    }
    let hint = t("Consigliamo i turni con meno persone previste tra quelli adatti al tuo gruppo.", "We suggest the quietest slots that fit your group.")
    if (show.allow_extension) hint += t(" La stima include chi può restare dal turno precedente.", " The estimate includes visitors who may stay from the preceding slot.")
    if (!possible.length) hint = t("Nessun turno può accogliere il gruppo. Scegli un’altra data.", "No time slot fits your group. Please choose another date.")
    if (!day.value) hint = t("Nessun turno disponibile online.", "No time slots available online.")
    $("#suggestion").textContent = hint
    next.disabled = !selected
    summary()
}

function tickets() {
    const rates = prices(original || show)
    const list = $("#fares")
    list.replaceChildren()
    fares.forEach((fare, index) => {
        const row = add(list, "div", "", "fare")
        const id = "fare" + index
        add(row, "label", t("Visitatore ", "Visitor ") + (index + 1)).htmlFor = id
        const select = add(row, "select")
        select.id = id
        names.forEach((name, k) => select.add(new Option(name + (rates[k] ? " — " + money(rates[k]) : ""), k)))
        select.value = fare
        select.onchange = () => {
            fares[index] = Number(select.value)
            summary()
        }
    })
}

function go(target, focus = true) {
    if (saving) return
    if (target === 0) {
        location.assign(original ? "/visits/#items" : location.pathname)
        return
    }
    step = target
    report(original?.price_notice || "", "warning")
    heading.textContent = original ? t("Modifica prenotazione", "Edit booking") : t("Prenota la visita", "Book a visit")
    $(".choices").hidden = true
    $(".layout").hidden = false
    for (const button of document.querySelectorAll("[data-step]")) {
        const index = Number(button.dataset.step)
        button.disabled = index >= step || index === 3 && Boolean(visitor)
        button.classList.toggle("passed", index < step)
        if (index === step) button.setAttribute("aria-current", "step")
        else button.removeAttribute("aria-current")
    }
    for (const [index, selector] of ["#schedule", "#tickets", "#access", "#review"].entries()) {
        if ($(selector)) $(selector).hidden = index + 1 !== step
    }
    next.hidden = step === 3
    next.disabled = step === 4
    $("#accept").checked = false
    const confirm = original ? t("Salva modifiche", "Save changes") : t("Conferma prenotazione", "Confirm booking")
    next.textContent = (step === 1 ? t("Scegli i biglietti", "Choose tickets") : step === 4 ? confirm : t("Continua", "Continue"))
    add(next, "span", "→").setAttribute("aria-hidden", "true")
    if (step === 1) schedule()
    if (step === 2) tickets()
    if (step === 4) {
        const deadline = new Date(Date.parse(selected.starts_at) - 3600000)
        $("#deadline").textContent = deadline.toLocaleString(locale, {timeZone: "Europe/Rome", dateStyle: "short", timeStyle: "short"})
    }
    if (step !== 1) summary()
    if (focus) {
        window.scrollTo({top: 0, behavior: "instant"})
        heading.focus({preventScroll: true})
    }
}

async function loadSlots(preferred, slotId) {
    show = await request("/api/exhibitions/" + showId + "/")
    if (!["ongoing", "scheduled"].includes(show.state)) throw new Error("unavailable")
    slots = show.slots
    if (original) {
        const previous = slots.find(slot => slot.id === original.slot_id)
        if (!previous?.online_open) throw new Error("editing_closed")
        previous.available += original.party_size
        previous.potential_visitors -= original.party_size
        const after = slots.find(slot => slot.starts_at === previous.ends_at)
        if (after && previous.exit_by > previous.ends_at) after.potential_visitors -= original.party_size
    }
    const dates = new Set(slots.filter(slot => slot.online_open).map(dateOf))
    day.replaceChildren()
    for (const date of dates) day.add(new Option(dateLabel(date), date))
    day.disabled = !dates.size
    if (dates.has(preferred)) day.value = preferred
    selected = slots.find(slot => slot.id === slotId && slot.online_open && slot.available >= fares.length && dateOf(slot) === day.value)
}

function existing() {
    $(".choices").hidden = $(".layout").hidden = $(".steps").hidden = true
    $("#existing").hidden = false
    heading.textContent = t("Prenota la visita", "Book a visit")
    heading.focus()
}

async function confirmBooking() {
    if (saving || !selected || !$("#accept").checked) return
    saving = true
    next.disabled = $("#back").disabled = $("#accept").disabled = true
    const data = {...counts(), slot_id: selected.id}
    const endpoint = "/api/bookings/" + (original ? original.booking_code + "/" : "")
    if (!original) Object.assign(data, {terms_accepted: true, expected_total: total()})
    try {
        const result = await request(endpoint, {method: original ? "PATCH" : "POST", data})
        location.replace(location.pathname + "?ticket=" + result.booking_code)
    } catch (error) {
        saving = false
        next.disabled = $("#back").disabled = $("#accept").disabled = false
        if (error.message === "already_booked") return existing()
        if (["insufficient_capacity", "booking_closed", "price_changed", "not_found"].includes(error.message)) {
            try {
                await loadSlots(day.value)
                go(1)
                report(error.message === "price_changed"
                    ? t("Il listino è cambiato. Ricontrolla le tariffe prima di confermare.", "Prices changed. Review the fares before confirming.")
                    : t("La disponibilità è cambiata. Scegli un altro turno.", "Availability changed. Choose another slot."))
                return
            } catch {
                location.reload()
                return
            }
        }
        if (["editing_closed", "booking_locked"].includes(error.message)) {
            location.assign("/visits/#items")
            return
        }
        if ([401, 403].includes(error.status)) {
            saveDraft(3)
            location.reload()
            return
        }
        report(t("Conferma non riuscita. Controlla le tue prenotazioni prima di riprovare.", "Confirmation failed. Check your bookings before retrying."))
    }
}

async function start() {
    if (ticket) return receipt()
    if (!showId) {
        $(".steps button").setAttribute("aria-current", "step")
        return
    }
    if (!choice) {
        report(t("Mostra non disponibile.", "Exhibition unavailable."))
        return
    }
    if (!original && active.includes(showId)) return existing()
    heading.textContent = original ? t("Modifica prenotazione", "Edit booking") : t("Prenota la visita", "Book a visit")
    $(".choices").hidden = true
    report(t("Caricamento dei turni…", "Loading time slots…"), "info")
    const draft = readDraft()
    if (draft) fares = draft.fares
    if ($("#access")) setupAccess($("#access"), resumeBooking, draft?.mode)
    try {
        await loadSlots(draft?.day || original?.starts_at.slice(0, 10) || query.get("day"), draft?.id || original?.slot_id)
    } catch {
        $(".choices").hidden = false
        report(t("Impossibile caricare i turni. Aggiorna la pagina o scegli un’altra mostra.", "Cannot load time slots. Refresh or choose another exhibition."))
        return
    }
    let target = draft?.target || 1
    if (target >= 3) target = visitor ? 4 : 3
    go(selected ? target : 1, false)
    if (draft?.id && !selected) report(t("Il turno non è più disponibile.", "This time slot is no longer available."))
}

function resumeBooking() {
    saveDraft(4)
    location.reload()
}
for (const form of document.querySelectorAll(".languages")) form.addEventListener("submit", () => saveDraft())
for (const button of document.querySelectorAll("[data-step]")) button.onclick = () => go(Number(button.dataset.step))
for (const button of document.querySelectorAll("[data-size]")) button.onclick = () => {
    fares = Array.from({length: Number(button.dataset.size)}, (_, index) => fares[index] ?? 0)
    schedule()
}
day.onchange = () => schedule()
$(".slots").onclick = event => {
    const button = event.target.closest("[data-slot]")
    if (!button || button.disabled) return
    selected = slots.find(slot => slot.id === Number(button.dataset.slot))
    schedule()
    $(".slot[aria-pressed=true]").focus({preventScroll: true})
}
$("#accept").onchange = event => next.disabled = !event.target.checked
$("#back").onclick = () => go(step === 4 && visitor ? 2 : step - 1)
next.onclick = () => {
    if (!selected) return
    if (step === 4) confirmBooking()
    else go(step === 2 && visitor ? 4 : step + 1)
}
window.addEventListener("pageshow", event => {
    if (event.persisted) location.reload()
})
start()
