import { add, get, locale, t } from "../dashboard/common.js"

export { add, get, t }
export const { api, shows } = get("manager").dataset
export const params = new URLSearchParams(location.search)
export const date = value => new Date(value.slice(0, 10) + "T12:00:00").toLocaleDateString(locale, {
    day: "numeric", month: "short", year: "numeric"
})
export const time = slot => slot.starts_at.slice(11, 16) + " – " + slot.ends_at.slice(11, 16)
export const money = cents => (cents / 100).toLocaleString(locale, { style: "currency", currency: "EUR" })
export const fields = ["full_count", "reduced_count", "free_count"]
export const types = [t("Intero", "Full price"), t("Ridotto", "Reduced"), t("Gratuito", "Free")]
export const prices = row => [row.price_cents, row.reduced_price_cents, 0]
export const channel = row => row.walk_in ? t("In galleria", "On-site") : "Online"
export const name = row => row.name || t("Profilo eliminato", "Deleted profile")
export const states = {
    confirmed: t("Confermata", "Confirmed"), in_progress: t("In corso", "In progress"),
    checked_in: t("Ingresso registrato", "Checked in"), overdue: t("Oltre l’orario", "Overdue"),
    completed: t("Conclusa", "Completed"), no_show: t("Mancata presentazione", "No-show"),
    cancelled_by_gallery: t("Annullata dalla galleria", "Cancelled by gallery"),
    cancelled_by_visitor: t("Annullata dal visitatore", "Cancelled by visitor")
}

export function link(code, edit = false) {
    const query = new URLSearchParams(params)
    for (const key of ["new", "code", "edit"]) query.delete(key)
    if (code) query.set("code", code)
    if (edit) query.set("edit", "1")
    return location.pathname + (query.size ? "?" + query : "")
}

export function status(node, row) {
    node.textContent = states[row.state]
    node.className = "status " + ({
        confirmed: "success", checked_in: "success", overdue: "error", no_show: "warning",
        cancelled_by_gallery: "error", cancelled_by_visitor: "error"
    }[row.state] || "")
}

export function line(parent, label, value, total = false) {
    const row = add(parent, "div", "", total ? "split total" : "split")
    add(row, "span", label)
    add(row, "span", value)
}

const errors = {
    insufficient_capacity: t("Posti insufficienti. Scegli un altro turno.", "Not enough places. Choose a different slot."),
    price_changed: t("Tariffe aggiornate. Rivedi il totale.", "Prices have changed. Check the total."),
    booking_closed: t("Turno chiuso.", "Slot closed."),
    booking_locked: t("Questa prenotazione non è più modificabile.", "This booking can no longer be changed."),
    editing_closed: t("Il termine per le modifiche è scaduto.", "The deadline for changes has passed."),
    cancellation_closed: t("Il termine per annullare è scaduto.", "The cancellation deadline has passed."),
    not_found: t("Prenotazione o turno non disponibile.", "Booking or slot unavailable."),
    reason_required: t("Inserisci una motivazione.", "Enter a reason.")
}
export function explain(error) {
    if ([401, 403].includes(error.status)) location.reload()
    return errors[error.message] || t("Operazione non riuscita. Riprova.", "The operation failed. Try again.")
}

export function message(text, kind = "error") {
    const box = get("message")
    box.className = "alert " + kind
    box.textContent = text
    box.hidden = !text
    if (text) box.scrollIntoView({ block: "nearest" })
}
