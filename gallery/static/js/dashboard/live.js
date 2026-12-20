import { add, get, load, locale, t } from "./common.js"

const live = get("live")
const dialog = get("slot-details")
const clock = value => value.slice(11, 16)
const date = value => new Date(value.slice(0, 10) + "T12:00:00").toLocaleDateString(locale, { dateStyle: "long" })
const turn = slot => clock(slot.starts_at) + " – " + clock(slot.ends_at)
const headers = [
    t("Braccialetto", "Wristband"), t("Turno", "Time slot"), t("Uscita entro", "Leave by"),
    t("Prenotati", "Booked"), t("In sala", "Inside"), t("Stato", "Status")
]
const states = {
    regular: t("In corso", "In progress"), extended: t("Permanenza estesa", "Extended stay"),
    next: t("Prossimo", "Next"), overdue: t("Oltre l’orario", "Overdue")
}

function state(slot) {
    return slot.late_minutes ? slot.late_minutes + t(" min di ritardo", " min overdue") : states[slot.state]
}

function wristband(parent, slot) {
    const band = add(parent, "span", slot.label, "band")
    band.style.setProperty("--color", slot.color)
}

function details(slot) {
    const body = get("slot-data")
    body.replaceChildren()
    wristband(body, slot)
    add(body, "h2", headers[1] + " " + turn(slot)).id = "slot-title"
    add(body, "p", slot.title + ", " + date(slot.starts_at))
    const table = add(body, "table", "", "data-table")
    const pairs = [
        [headers[2], clock(slot.exit_by)], [headers[3], slot.reserved + " / " + slot.capacity],
        [t("Ingressi registrati", "Recorded entries"), slot.entries],
        [t("Uscite registrate", "Recorded exits"), slot.exits], [headers[4], slot.inside]
    ]
    for (const [label, value] of pairs) {
        const row = table.insertRow()
        add(row, "th", label).scope = "row"
        add(row, "td", value)
    }
    add(body, "p", state(slot), slot.state)
    dialog.querySelector("a").href = live.dataset.visits + "?slot=" + slot.id
    dialog.dataset.slot = slot.id
    if (!dialog.open) dialog.showModal()
}

function renderBands(data) {
    const list = get("bands")
    const focus = document.activeElement?.dataset.slot
    if (dialog.open && !data.bands.some(slot => String(slot.id) === dialog.dataset.slot)) dialog.close()
    list.replaceChildren()
    if (!data.bands.length) {
        add(list, "p", t("Nessun turno in programma.", "No time slots scheduled."))
        return
    }
    const header = add(list, "div", "", "band-header")
    header.setAttribute("aria-hidden", "true")
    headers.forEach(label => add(header, "span", label))
    for (const slot of data.bands) {
        const button = add(list, "button", "", "band-row")
        button.dataset.slot = slot.id
        button.setAttribute("aria-haspopup", "dialog")
        button.onclick = () => details(slot)
        wristband(button, slot)
        const times = add(button, "span", turn(slot))
        if (slot.starts_at.slice(0, 10) !== data.timestamp.slice(0, 10)) {
            add(times, "small", date(slot.starts_at))
        }
        add(button, "span", clock(slot.exit_by))
        add(button, "span", slot.reserved)
        add(button, "span", slot.inside)
        add(button, "span", state(slot), slot.state)
        Array.from(button.children).forEach((cell, index) => {
            if (index > 0) cell.dataset.label = headers[index]
        })
        button.setAttribute("aria-label", Array.from(button.children, (cell, i) => headers[i] + " " + cell.innerText).join(", "))
        if (focus === button.dataset.slot) button.focus({ preventScroll: true })
        if (dialog.open && dialog.dataset.slot === button.dataset.slot) details(slot)
    }
}

function warnings(data, next) {
    const box = get("warnings")
    const late = data.bands.find(slot => slot.state === "overdue")
    const notes = []
    if (late) notes.push(t("Visitatori oltre l’orario di uscita", "Visitors past their exit time") + ": " + data.overdue + ".")
    if (data.alerts.includes("capacity")) {
        notes.push(data.remaining > 0 ? t("La sala è quasi piena.", "The gallery is nearly full.") : t("Sala al completo.", "Gallery full."))
    }
    if (next && data.alerts.includes("soon")) {
        notes.push(t("Il prossimo turno inizia alle ", "The next slot starts at ") + clock(next.starts_at) + ".")
    }
    box.hidden = !notes.length
    const text = notes.join(" ")
    if (box.querySelector("span").textContent !== text) box.querySelector("span").textContent = text
    const action = box.querySelector("button")
    const target = late || (data.alerts.includes("soon") && next)
    action.hidden = !target
    if (target) {
        action.textContent = t("Controlla turno ", "Check slot ") + target.letter + "  →"
        action.onclick = () => details(target)
    }
}

function render(data) {
    live.hidden = false
    const next = data.bands.find(slot => slot.state === "next")
    const cover = get("cover")
    cover.style.objectPosition = data.focus_x + "% " + data.focus_y + "%"
    const source = data.cover || live.dataset.default
    if (cover.getAttribute("src") !== source) cover.src = source
    get("stamp").textContent = t("Aggiornato alle ", "Updated at ") + data.timestamp.slice(11, 19)
    get("show-state").textContent = data.current ? t("Mostra in corso", "Current exhibition")
        : data.following ? t("Prossima mostra", "Next exhibition") : "Galleria Respiro"
    get("exhibition-name").textContent = data.current || data.following || t("Nessuna mostra in programma", "No exhibitions scheduled")
    get("show-date").textContent = !data.current && data.opening
        ? t("Dal ", "From ") + date(data.opening)
        : date(data.timestamp) + t(", ore ", ", ") + clock(data.timestamp)
    const percent = data.present / data.capacity * 100
    const gauge = document.querySelector(".gauge")
    gauge.style.setProperty("--fill", Math.min(100, percent) + "%")
    gauge.style.setProperty("--tone", percent >= 100 ? "var(--red)" : percent >= 80 ? "#e67900" : percent >= 60 ? "var(--yellow)" : "var(--green)")
    get("percent").textContent = Math.round(percent) + "%"
    for (const key of ["present", "capacity", "remaining", "admissions", "extended", "overdue"]) {
        get(key).textContent = data[key]
    }
    get("expected-label").textContent = next && next.starts_at.slice(0, 10) === data.timestamp.slice(0, 10)
        ? t("Attesi alle ", "Expected at ") + clock(next.starts_at) : t("Prossimo turno", "Next slot")
    get("expected").textContent = next ? data.expected : "—"
    get("overdue").classList.toggle("overdue", data.overdue > 0)
    warnings(data, next)
    renderBands(data)
}

dialog.addEventListener("close", () => {
    const trigger = document.querySelector('.band-row[data-slot="' + dialog.dataset.slot + '"]')
    if (trigger && document.activeElement === document.body) trigger.focus({ preventScroll: true })
})

const button = get("refresh")
async function refresh() {
    if (button.disabled || document.hidden) return
    button.disabled = true
    await load(live.dataset.url, render)
    button.disabled = false
}
button.addEventListener("click", refresh)
document.addEventListener("visibilitychange", refresh)
setInterval(refresh, 10000)
refresh()
