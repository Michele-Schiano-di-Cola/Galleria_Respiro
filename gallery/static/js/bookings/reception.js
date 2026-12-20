import { request } from "../api.js"
import { add, get, t, fields, types, prices, name, money, time, line, explain, api } from "./shared.js"

const methods = {
    card: t("Carta", "Card"), cash: t("Contanti", "Cash"), other: t("Altro", "Other"), free: types[2]
}
const errors = {
    gallery_full: t("Capienza raggiunta. Verifica le presenze.", "Capacity reached. Check attendance."),
    outside_entry_window: t("Il turno non è più aperto.", "The entry window has closed."),
    booking_changed: t("Un altro addetto ha aggiornato la prenotazione.", "Another staff member updated this booking.")
}
const dialog = get("dialog")
const form = get("operation")
const review = get("review")
const confirm = get("confirm")
const problem = get("problem")

get("cancel").onclick = () => dialog.close()
dialog.oncancel = event => {
    if (form.inert) event.preventDefault()
}

function prepare(title, submit, refresh) {
    get("dialog-title").textContent = title
    review.replaceChildren()
    problem.hidden = true
    confirm.disabled = false
    form.onsubmit = async event => {
        event.preventDefault()
        if (form.inert) return
        form.inert = true
        try {
            const result = await submit()
            dialog.close()
            await refresh(result)
        } catch (error) {
            problem.textContent = errors[error.message] || explain(error)
            problem.hidden = false
            confirm.disabled = true
            await refresh()
        } finally {
            form.inert = false
        }
    }
}

function checkbox(parent, label) {
    const field = add(parent, "label", "", "checkbox")
    const input = add(field, "input")
    input.type = "checkbox"
    input.required = true
    add(field, "span", label)
    return input
}

export function walkIn(slot, refresh) {
    const counts = [1, 0, 0]
    const total = () => counts.reduce((sum, count, i) => sum + count * prices(slot)[i], 0)
    const limit = Math.min(5, slot.available)
    prepare(t("Prenotazione in sede", "On-site booking"), () => request(api, {
        method: "POST",
        data: {
            slot_id: slot.slot_id, guest_name: holder.value.trim(), expected_total: total(),
            terms_accepted: terms.checked, ...Object.fromEntries(fields.map((key, i) => [key, counts[i]]))
        }
    }), refresh)
    add(review, "p", time(slot) + " / " + slot.available + t(" posti disponibili", " places available"))
    const holder = add(add(review, "label", t("Intestatario", "Booking name"), "field"), "input")
    holder.id = "holder"
    holder.maxLength = 150
    holder.required = true
    holder.pattern = ".*\\S.*"
    const group = add(review, "div", "", "quantities")
    const inputs = types.map((type, i) => {
        const input = add(add(group, "label", type, "field"), "select")
        for (let n = 0; n <= limit; n++) input.add(new Option(n, n))
        input.value = counts[i]
        input.onchange = () => {
            counts[i] = Number(input.value)
            update()
        }
        return input
    })
    const summary = add(review, "p")
    const terms = checkbox(review, t("Il visitatore accetta le condizioni di prenotazione.", "The visitor accepts the booking terms."))
    add(review, "p", t("La prenotazione non registra l’ingresso.", "Booking does not check visitors in."))
    function update() {
        const size = counts.reduce((sum, count) => sum + count, 0)
        inputs.forEach((input, i) => {
            for (const option of input.options) option.disabled = size - counts[i] + Number(option.value) > limit
        })
        summary.textContent = t("Persone", "People") + " " + size + " / " + money(total())
        confirm.disabled = !size || !problem.hidden
    }
    update()
    dialog.showModal()
    holder.focus()
}

function choices(parent, title, labels, selected, pick) {
    const group = add(parent, "div", "", "choices")
    group.setAttribute("role", "group")
    group.setAttribute("aria-label", title)
    labels.forEach((label, index) => {
        const button = add(group, "button", label)
        button.type = "button"
        button.setAttribute("aria-pressed", index === selected)
        button.onclick = () => {
            for (const item of group.children) item.setAttribute("aria-pressed", item === button)
            pick(index)
        }
    })
}

export function controls(parent, row, summary, refresh) {
    const { remaining, capacity } = summary()
    if (row.payment_verified) {
        add(parent, "p", t("Verifica completata", "Verified") + " / " + methods[row.payment_method] + " / " + money(row.total_cents), "inside")
    }
    if (!row.can_enter && !row.present) return
    const modes = [t("Ingresso", "Entry"), t("Uscita", "Exit")]
    if (row.can_enter && row.present) {
        choices(parent, t("Movimento", "Movement"), modes, 0, index => render(index === 0))
    }
    const panel = add(parent, "div")
    render(row.can_enter)

    function render(entry) {
        panel.replaceChildren()
        const maximum = entry ? Math.min(remaining, row.party_size - row.entered) : row.present
        if (maximum < 1) {
            add(panel, "div", errors.gallery_full, "alert warning")
            return
        }
        const check = entry && !row.payment_verified
        let people = maximum
        let method = row.payment_method
        let verified
        if (check) {
            add(panel, "h3", t("Verifica del gruppo", "Group verification"))
            fields.forEach((field, i) => {
                if (row[field]) line(panel, row[field] + " × " + types[i], money(row[field] * prices(row)[i]))
            })
            line(panel, t("Totale del gruppo", "Group total"), money(row.total_cents), true)
            if (row.total_cents) {
                const keys = ["card", "cash", "other"]
                choices(panel, t("Pagamento", "Payment"), keys.map(key => methods[key]), -1, index => {
                    method = keys[index]
                    validate()
                })
            } else method = "free"
            verified = checkbox(panel, row.total_cents
                ? t("Ho verificato il pagamento e le eventuali agevolazioni per tutto il gruppo.", "I checked payment and concessions for the whole group.")
                : t("Ho verificato il diritto all’ingresso gratuito per tutto il gruppo.", "I checked free admission eligibility for the whole group."))
            verified.onchange = validate
        }
        const label = entry ? t("Persone in ingresso", "People entering") : t("Persone in uscita", "People leaving")
        add(panel, "h3", label)
        choices(panel, label, Array.from({ length: maximum }, (_, i) => i + 1), maximum - 1, index => people = index + 1)
        const button = add(panel, "button", entry ? t("Registra ingresso", "Record entry") : t("Registra uscita", "Record exit"), "btn")
        button.id = "register"
        function validate() {
            button.disabled = check && (!verified.checked || !method)
        }
        validate()
        button.onclick = () => {
            const expected = Object.fromEntries(["entered", "exited", "slot_id", ...fields].map(key => [key, row[key]]))
            const data = { direction: entry ? "entry" : "exit", people, expected }
            if (check) Object.assign(data, { payment_verified: verified.checked, payment_method: method })
            prepare(button.textContent, () => request(api + row.booking_code + "/movements/", { method: "POST", data }), refresh)
            add(review, "p", name(row) + " / " + time(row))
            line(review, label, people)
            line(review, t("Braccialetto", "Wristband"), row.wristband)
            if (check) line(review, methods[method], money(row.total_cents))
            line(review, t("Presenze previste", "Expected occupancy"), (summary().present + (entry ? people : -people)) + " / " + capacity)
            dialog.showModal()
        }
    }
}
