import { request } from "../api.js"
import { add, date, explain, get, locked, pair, t, urls } from "./shared.js"

let readOnly, excluded, disabled, previous, rows, pending
const day = get("day")
const exclude = get("exclude")
const extension = get("allow_extension")
const capacity = get("slot_capacity")
const duration = get("slot_minutes")
const dates = ["start_date", "end_date", "first_opening", "last_closing"]
const dayOf = slot => slot.start.slice(0, 10)
const enabled = slot => slot.started || (!excluded.has(dayOf(slot)) && !disabled.has(slot.start))

export function settings() {
    return {
        ...Object.fromEntries(dates.map(key => [key, get(key).value || null])),
        slot_minutes: Number(duration.value), slot_capacity: Number(capacity.value),
        allow_extension: extension.checked,
        excluded_dates: [...excluded].sort(), disabled_slots: [...disabled].sort()
    }
}

export function summary(parent) {
    const active = rows.filter(enabled)
    const total = active.reduce((sum, slot) => sum + slot.capacity, 0)
    pair(parent, t("Turni attivi", "Active slots"), active.length)
    pair(parent, t("Posti per turno", "Places per slot"), capacity.value)
    pair(parent, t("Posti complessivi", "Total places"), total)
    pair(parent, t("Durata", "Duration"), duration.value + " min")
}

function counts() {
    const count = rows.filter(enabled).length
    get("slot-count").textContent = count + t(" turni attivi per la mostra", " active slots for this exhibition")
    get("summary").replaceChildren()
    summary(get("summary"))
}

function renderDay() {
    const list = get("slots")
    list.replaceChildren()
    const today = rows.filter(slot => dayOf(slot) === day.value)
    exclude.checked = excluded.has(day.value)
    exclude.disabled = readOnly || today.every(slot => slot.started)
    get("exclude-label").hidden = readOnly
    for (const slot of today) {
        const label = add(list, "label")
        const input = add(label, "input")
        input.type = "checkbox"
        input.checked = enabled(slot)
        input.disabled = readOnly || slot.started || exclude.checked
        input.addEventListener("change", () => {
            if (input.checked) disabled.delete(slot.start)
            else disabled.add(slot.start)
            counts()
        })
        add(label, "span", slot.start.slice(11) + " – " + slot.end)
        add(label, "span", slot.letter, "band").style.setProperty("--color", slot.color)
        add(label, "span", slot.reserved + " / " + slot.capacity, slot.reserved > slot.capacity ? "warning" : "")
    }
    counts()
}

function render() {
    const selection = day.value
    const days = new Set(rows.map(dayOf))
    day.replaceChildren()
    for (const key of days) day.add(new Option(date(key), key))
    if (days.has(selection)) day.value = selection
    get("daily").hidden = !days.size
    renderDay()
}

function rules() {
    if (capacity.value !== "30") extension.checked = false
    extension.disabled = readOnly || capacity.value !== "30"
}

async function refresh() {
    pending?.abort()
    const controller = new AbortController()
    pending = controller
    const fields = settings()
    for (const [key, value] of [["first_opening", fields.start_date], ["last_closing", fields.end_date]]) {
        const weekday = value ? new Date(value + "T12:00:00").getDay() : null
        const closing = [5, 6].includes(weekday) ? 20 : 18
        for (const option of get(key).options) {
            if (option.value) option.disabled = !option.selected && weekday !== null && Number(option.value.slice(0, 2)) >= closing
        }
    }
    rows = []
    counts()
    get("daily").hidden = true
    const note = get("slot-count")
    note.textContent = t("Calcolo dei turni…", "Calculating slots…")
    try {
        if (!fields.start_date || !fields.end_date) throw new Error("missing_dates")
        if (fields.start_date > fields.end_date) throw new Error("invalid_period")
        const data = await request(urls.calendar, { method: "POST", data: fields, signal: controller.signal })
        if (controller.signal.aborted) return
        const fixed = Array.from(previous.values()).filter(slot => slot.started)
        const future = data.slots.filter(slot => !slot.started).map(slot => ({
            ...slot, capacity: Number(capacity.value), reserved: previous.get(slot.start)?.reserved || 0
        }))
        rows = [...fixed, ...future]
        render()
    } catch (error) {
        if (!controller.signal.aborted) note.textContent = explain(error)
    }
}

export function calendar(show) {
    readOnly = locked(show)
    excluded = new Set(show.excluded_dates)
    disabled = new Set(show.disabled_slots)
    previous = new Map((show.slots || []).map(slot => {
        const start = slot.starts_at.slice(0, 16)
        return [start, { ...slot, start, end: slot.ends_at.slice(11, 16) }]
    }))
    for (const key of ["first_opening", "last_closing"]) {
        const select = get(key)
        for (let hour = 11; hour <= 19; hour++) {
            const value = hour + ":00"
            select.add(new Option(value, value))
        }
        if (show[key] && !Array.from(select.options).some(option => option.value === show[key])) {
            select.add(new Option(show[key], show[key]))
        }
    }
    for (const key of dates) get(key).value = show[key] || ""
    duration.value = show.slot_minutes
    capacity.value = show.slot_capacity
    extension.checked = show.allow_extension
    rules()
    const slots = Array.from(previous.values())
    if (readOnly) {
        rows = slots
        render()
        day.disabled = false
        day.addEventListener("change", renderDay)
        return
    }
    duration.disabled = slots.some(slot => !slot.started && slot.reserved)
    get("duration-note").hidden = !duration.disabled
    if (slots.some(slot => slot.started)) {
        get("start_date").disabled = true
        get("first_opening").disabled = true
    }
    day.addEventListener("change", renderDay)
    exclude.addEventListener("change", () => {
        if (exclude.checked) excluded.add(day.value)
        else excluded.delete(day.value)
        renderDay()
    })
    for (const input of [...dates.map(get), duration]) input.addEventListener("change", refresh)
    capacity.addEventListener("change", () => {
        rules()
        for (const slot of rows) if (!slot.started) slot.capacity = Number(capacity.value)
        if (rows.length) renderDay()
    })
    refresh()
}

export async function validateCalendar() {
    await refresh()
    return rows.some(slot => !slot.started && enabled(slot)) ? "" :
        rows.length ? explain(new Error("no_future_slots")) : get("slot-count").textContent
}
