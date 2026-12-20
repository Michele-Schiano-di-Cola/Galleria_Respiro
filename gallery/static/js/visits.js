const element = id => document.getElementById(id)
const english = document.documentElement.lang === "en"
const tr = (it, en) => english ? en : it
const staff = element("visits").dataset.staff === "1"
const authenticated = element("visits").dataset.auth === "1"
const endpoint = staff ? "/api/staff/bookings/" : "/api/bookings/"
const money = cents => (cents / 100).toLocaleString(english ? "en-IE" : "it-IT", {style: "currency", currency: "EUR"})
const dayOf = value => value.slice(0, 10)
const hour = value => value.slice(11, 16)
const dateLabel = value => dayOf(value).split("-").reverse().join("/")
const fields = ["full_count", "reduced_count", "free_count"]
const names = [tr("Intero", "Full"), tr("Ridotto", "Reduced"), tr("Gratuito", "Free")]
const show = element("show")
const day = element("day")
const slot = element("slot")
const labels = {
    confirmed: tr("Confermata", "Confirmed"), completed: tr("Conclusa", "Completed"),
    in_progress: tr("In corso", "In progress"), checked_in: tr("Ingresso registrato", "Checked in"),
    no_show: tr("Mancata presentazione", "No-show"), overdue: tr("Oltre l'orario", "Overdue"),
    cancelled_by_gallery: tr("Annullata dalla galleria", "Cancelled by gallery"),
    cancelled_by_visitor: tr("Annullata dal visitatore", "Cancelled by visitor")
}
const errors = {
    insufficient_capacity: tr("Posti insufficienti. Scegli un altro turno.", "Not enough seats. Select another slot."),
    already_booked: tr("Hai già una prenotazione attiva per questa mostra.", "You already have an active booking for this exhibition."),
    invalid_credentials: tr("Credenziali non valide.", "Invalid credentials."),
    invalid_party_size: tr("Seleziona da 1 a 5 biglietti.", "Select 1 to 5 tickets."),
    booking_closed: tr("Prenotazioni chiuse per questa fascia.", "Bookings closed for this slot."),
    gallery_full: tr("Raggiunto il limite di 60 persone.", "The gallery has reached 60 people."),
    cancellation_closed: tr("Annullamento chiuso per questa fascia.", "Cancellation closed for this slot."),
    editing_closed: tr("Modifiche chiuse per questa fascia.", "Changes closed for this slot."),
    too_many_entries: tr("Ingressi superiori ai posti prenotati.", "Too many entries."),
    too_many_exits: tr("Uscite superiori alle presenze.", "Too many exits.")
}
let current = null
let editing = null
let catalogue = []
let rows = []

function message(text, failed = false) {
    element("message").textContent = text
    element("message").className = failed ? "error" : ""
    element("message").hidden = !text
    if (text) element("message").scrollIntoView({block: "nearest"})
}

function run(action) {
    return async event => {
        event?.preventDefault()
        const button = event?.submitter || (event?.target?.tagName === "BUTTON" ? event.target : null)
        if (button) button.disabled = true
        try {
            await action()
        } catch (error) {
            message(error.message, true)
        } finally {
            if (button) button.disabled = false
        }
    }
}

async function request(path, method = "GET", data = {}) {
    const options = {method}
    if (method !== "GET") {
        const token = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1]
        options.headers = {"Content-Type": "application/json", "X-CSRFToken": token}
        options.body = JSON.stringify(data)
    }
    const response = await fetch(path, options)
    const result = await response.json()
    if (!response.ok) {
        const detail = Object.values(result.errors || {}).flat().map(x => x.message || x).join(" ")
        throw new Error(errors[result.error] || detail || tr("Operazione non riuscita. Ricarica la pagina.", "Request failed. Reload the page."))
    }
    return result
}

function add(parent, tag, value) {
    const node = document.createElement(tag)
    node.textContent = value
    parent.append(node)
    return node
}

function button(parent, label, action) {
    const node = add(parent, "button", label)
    node.type = "button"
    node.onclick = run(action)
}

function counts() {
    return Object.fromEntries(fields.map(key => [key, Number(element(key).value)]))
}

function updateSummary() {
    const selected = current?.slots.find(item => item.id === Number(slot.value))
    const prices = editing || current
    const tickets = counts()
    const total = tickets.full_count * prices.price_cents + tickets.reduced_count * prices.reduced_price_cents
    element("summary").textContent = selected ? [
        current.title + " · " + dateLabel(selected.starts_at),
        names.map((name, i) => name + " × " + tickets[fields[i]]).join(" · "),
        hour(selected.starts_at) + " – " + hour(selected.ends_at) + tr(" · Uscita entro le ", " · Leave by ") + hour(selected.exit_by),
        tr("Totale in galleria ", "Pay at the gallery ") + money(total)
    ].join("\n") : ""
}

function updateSlots(preferred = Number(slot.value)) {
    const size = Object.values(counts()).reduce((a, b) => a + b, 0)
    const choices = current.slots.filter(item => dayOf(item.starts_at) === day.value).map(item => {
        const own = editing?.slot_id === item.id ? editing.party_size : 0
        const available = item.available + own
        const open = staff && !editing ? Date.parse(item.ends_at) > Date.now() : item.online_open
        const eligible = open && size >= 1 && size <= 5 && available >= size
        return {item, open, available, eligible, load: item.potential_visitors - own}
    })
    if (editing) {
        const after = choices.find(c => Date.parse(c.item.starts_at) === Date.parse(editing.ends_at))
        if (after && Date.parse(editing.exit_by) > Date.parse(editing.ends_at)) after.load -= editing.party_size
    }
    const best = Math.min(...choices.filter(c => c.eligible).map(c => c.load))
    slot.replaceChildren()
    for (const {item, open, available, eligible, load} of choices) {
        let label = hour(item.starts_at) + " – " + hour(item.ends_at) + " · " + item.letter
        if (staff) label += " · ID " + item.id
        label += " · " + available + tr(" posti", " seats")
        if (!open) label += tr(" · Chiuso", " · Closed")
        else if (!eligible) label += tr(" · Insufficienti", " · Insufficient")
        else if (load === best) label += tr(" · Consigliato", " · Suggested")
        const option = new Option(label, item.id)
        option.disabled = !eligible
        slot.add(option)
    }
    const chosen = choices.find(c => c.eligible && c.item.id === preferred) || choices.find(c => c.eligible)
    if (chosen) slot.value = String(chosen.item.id)
    else slot.replaceChildren(new Option(tr("Nessuna fascia disponibile", "No slots available"), ""))
    updateSummary()
}

async function editor(record = null) {
    editing = record?.booking_code ? record : null
    element("editor-title").textContent = editing ? tr("Modifica prenotazione", "Edit booking") :
        staff ? tr("Crea prenotazione visitatore", "Create visitor booking") : tr("Nuova prenotazione", "New booking")
    element("save").textContent = !authenticated ? tr("Continua con l'accesso", "Continue to sign in") :
        editing ? tr("Salva modifiche", "Save changes") : tr("Conferma prenotazione", "Confirm booking")
    element("reset").hidden = !editing
    show.disabled = Boolean(editing)
    element("terms").checked = false
    if (staff) {
        element("guest-label").hidden = Boolean(editing)
        element("guest").disabled = Boolean(editing)
        element("guest").value = ""
    }
    if (record) show.value = String(record.exhibition_id)
    if (!show.value) {
        element("create").hidden = true
        element("editor-title").textContent = tr("Nessuna mostra prenotabile", "No exhibitions available")
        return
    }
    const data = await request("/api/exhibitions/" + show.value + "/")
    if (data.id !== Number(show.value)) return
    current = data
    const prices = editing || current
    const rates = [prices.price_cents, prices.reduced_price_cents, 0]
    day.replaceChildren()
    const dates = new Set(current.slots.filter(s => Date.parse(s.ends_at) > Date.now()).map(s => dayOf(s.starts_at)))
    for (const date of dates) day.add(new Option(dateLabel(date), date))
    const selected = current.slots.find(s => s.id === record?.slot_id)
    if (selected) day.value = dayOf(selected.starts_at)
    element("prices").replaceChildren()
    fields.forEach((key, index) => {
        const line = add(element("prices"), "label", names[index] + " · " + money(rates[index]))
        line.className = "line"
        const input = add(line, "input", "")
        Object.assign(input, {id: key, type: "number", min: 0, max: 5, required: true, value: record?.[key] ?? (index === 0 ? 1 : 0)})
        input.oninput = () => updateSlots()
    })
    element("policy").textContent = tr(
        "Da 1 a 5 persone. Ridotto da 18 a 25 anni. Gratuito per minori e persone con disabilità con un accompagnatore. Prenotazioni online, modifiche e annullamenti fino a un’ora prima del turno.",
        "1 to 5 visitors. Reduced rates for ages 18–25. Free for under 18s and visitors with disabilities and one companion. Book online, change or cancel at least one hour before the slot."
    )
    if (editing && (editing.price_cents !== current.price_cents || editing.reduced_price_cents !== current.reduced_price_cents)) {
        editing.price_notice = tr("Il listino è cambiato. Questa prenotazione conserva le tariffe originali anche per i biglietti aggiunti.", "Prices have changed. Your original rates still apply, including for added tickets.")
    }
    element("notice").textContent = editing?.price_notice || ""
    element("notice").hidden = !editing?.price_notice
    updateSlots(record?.slot_id)
}

function renderRows() {
    const list = element("items")
    list.replaceChildren()
    for (const row of rows) {
        if (!staff && row.history !== element("history").checked) continue
        const card = add(list, "article", "")
        add(card, "h3", row.title)
        add(card, "strong", labels[row.state])
        if (staff) add(card, "div", row.name + " · ID " + row.exhibition_id + " / " + row.slot_id)
        add(card, "div", dateLabel(row.starts_at) + " · " + hour(row.starts_at) + " – " + hour(row.ends_at))
        add(card, "div", row.wristband + tr(" · Uscita entro le ", " · Leave by ") + hour(row.exit_by))
        add(card, "div", fields.map((key, i) => row[key] + " " + names[i]).join(" · ") + " · " + money(row.total_cents))
        add(card, "small", row.booking_code)
        if (row.cancellation_reason) add(card, "div", row.cancellation_reason)
        if (!row.history && row.price_notice) add(card, "output", row.price_notice)
        if (row.qr) {
            const documentBox = add(card, "details", "")
            add(documentBox, "summary", tr("Codice QR e PDF", "QR code and PDF"))
            Object.assign(add(documentBox, "img", ""), {src: row.qr, alt: "QR", loading: "lazy"})
            add(documentBox, "a", tr("Scarica prenotazione", "Download booking")).href = row.pdf
        }
        if (row.can_edit) button(card, tr("Modifica", "Edit"), async () => {
            if (!staff) return location.assign("/book/?edit=" + row.booking_code)
            await editor(row)
            element("editor-title").scrollIntoView()
        })
        if (row.can_cancel) button(card, tr("Annulla", "Cancel"), async () => {
            if (!confirm(tr("Annullare l'intera prenotazione?", "Cancel the entire booking?"))) return
            const reason = staff ? prompt(tr("Motivazione", "Reason")) : ""
            if (staff && !reason) return
            await request(endpoint + row.booking_code + "/", "DELETE", staff ? {reason} : {})
            await refresh()
            message(tr("Prenotazione annullata.", "Booking cancelled."))
        })
        if (staff) {
            add(card, "div", tr("Entrati ", "Admitted ") + row.entered + tr(" · Presenti ", " · Inside ") + row.present)
            if (row.overdue_minutes) add(card, "strong", tr("Ritardo di ", "Overdue by ") + row.overdue_minutes + " min")
            if (row.can_enter) {
                let method
                if (!row.payment_verified && row.total_cents > 0) {
                    const label = add(card, "label", tr("Modalità di pagamento", "Payment method"))
                    method = add(label, "select", "")
                    method.required = true
                    method.add(new Option(tr("Seleziona", "Select"), ""))
                    method.add(new Option(tr("Contanti", "Cash"), "cash"))
                    method.add(new Option(tr("Carta", "Card"), "card"))
                    method.add(new Option(tr("Altro", "Other"), "other"))
                }
                button(card, tr("Registra ingresso", "Check in"), () => {
                    if (method && !method.reportValidity()) return
                    return movement(row, "entry", method?.value)
                })
            }
            if (row.present) button(card, tr("Registra uscita", "Check out"), () => movement(row, "exit"))
        }
    }
    if (!list.children.length) add(list, "div", tr("Nessuna prenotazione.", "No bookings."))
}

async function movement(row, direction, method) {
    const amount = direction === "entry" ? row.party_size - row.entered : row.present
    const people = Number(prompt(tr("Quante persone?", "How many people?"), amount))
    if (!people) return
    if (direction === "entry" && !row.payment_verified && !confirm(tr("Pagamento e agevolazioni verificati?", "Payment and eligibility checked?"))) return
    await request(endpoint + row.booking_code + "/movements/", "POST", {direction, people, payment_verified: true, payment_method: method})
    await loadRows()
}

async function loadRows() {
    if (!authenticated) return
    const query = staff ? "?" + new URLSearchParams(new FormData(element("filters"))) : ""
    rows = (await request(endpoint + query)).bookings
    renderRows()
    if (staff) {
        const stats = await request("/api/staff/attendance/")
        const bar = element("attendance")
        bar.hidden = false
        bar.replaceChildren()
        add(bar, "strong", tr("Presenti ", "Inside ") + stats.present + " / 60")
        add(bar, "span", tr("Ingressi oggi ", "Admitted today ") + stats.admissions_today)
        add(bar, "span", tr("In estensione ", "Extended ") + stats.extended)
        add(bar, "span", tr("Oltre il limite ", "Overdue ") + stats.overdue)
        button(bar, tr("Aggiorna", "Refresh"), loadRows)
    } else {
        const notices = (await request("/api/accounts/notifications/")).notifications
        const box = element("notifications")
        box.replaceChildren()
        if (notices.length) add(box, "h2", tr("Notifiche", "Notifications"))
        for (const notice of notices) {
            const entry = add(box, "article", "")
            add(entry, "strong", notice.exhibition + " · " + dateLabel(notice.starts_at))
            add(entry, "div", notice.message + " " + notice.reason)
            if (!notice.read_at) button(entry, tr("Segna come letta", "Mark as read"), async () => {
                await request("/api/accounts/notifications/" + notice.id + "/read/", "POST")
                await loadRows()
            })
        }
    }
}

async function refresh() {
    await editor()
    await loadRows()
}

element("create").onsubmit = run(async () => {
    const data = {...counts(), slot_id: Number(slot.value)}
    if (!authenticated) {
        sessionStorage.setItem("visit", JSON.stringify({...data, exhibition_id: current.id}))
        element("login").elements.email.focus()
        return
    }
    if (editing) {
        if (staff) {
            data.reason = prompt(tr("Motivazione", "Reason"))
            if (!data.reason) return
        }
        await request(endpoint + editing.booking_code + "/", "PATCH", data)
    } else {
        data.terms_accepted = element("terms").checked
        if (staff) data.guest_name = element("guest").value
        await request(endpoint, "POST", data)
    }
    if (staff) element("filters").reset()
    else element("history").checked = false
    await refresh()
    message(tr("Prenotazione salvata.", "Booking saved."))
})

if (!authenticated) {
    const signup = element("signup")
    function toggle(register) {
        signup.hidden = signup.disabled = !register
        element("access").textContent = register ? tr("Registrati", "Register") : tr("Accedi", "Sign in")
        element("toggle").textContent = register ? tr("Ho già un account", "I have an account") : tr("Crea account", "Create account")
    }
    toggle(false)
    element("toggle").onclick = () => toggle(signup.hidden)
    element("login").onsubmit = run(async () => {
        const {email, password, ...rest} = Object.fromEntries(new FormData(element("login")))
        if (current && slot.value) sessionStorage.setItem("visit", JSON.stringify({...counts(), exhibition_id: current.id, slot_id: Number(slot.value)}))
        if (!signup.hidden) await request("/api/accounts/register/", "POST", {...rest, email, password1: password})
        const result = await request("/api/accounts/login/", "POST", {email, password})
        if (result.user.role !== "visitor") location.assign("/dashboard/")
        else location.reload()
    })
} else {
    element("logout").onclick = run(async () => {
        await request("/api/accounts/logout/", "POST")
        location.reload()
    })
    if (staff) {
        element("filters").elements.slot.value = new URLSearchParams(location.search).get("slot") || ""
        element("filters").onsubmit = run(loadRows)
    }
    else element("history").onchange = renderRows
}

document.querySelector("header form").addEventListener("submit", () => {
    if (current && slot.value && !editing) {
        sessionStorage.setItem("visit", JSON.stringify({...counts(), exhibition_id: current.id, slot_id: Number(slot.value)}))
    }
})

show.onchange = run(() => editor())
day.onchange = () => updateSlots()
slot.onchange = updateSummary
element("reset").onclick = run(() => editor())
run(async () => {
    catalogue = (await request("/api/exhibitions/")).exhibitions.filter(s => s.state !== "cancelled")
    for (const item of catalogue) show.add(new Option(item.title, item.id))
    const query = new URLSearchParams(location.search)
    const requested = catalogue.find(item => String(item.id) === query.get("show"))
    if (requested) show.value = String(requested.id)
    const pending = requested ? null : JSON.parse(sessionStorage.getItem("visit") || "null")
    sessionStorage.removeItem("visit")
    await editor(!staff && catalogue.some(s => s.id === pending?.exhibition_id) ? pending : null)
    if (requested && Array.from(day.options).some(option => option.value === query.get("day"))) {
        day.value = query.get("day")
        updateSlots()
    }
    await loadRows()
})()
