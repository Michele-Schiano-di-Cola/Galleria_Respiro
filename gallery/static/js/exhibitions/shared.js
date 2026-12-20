import { add, get, locale, t } from "../dashboard/common.js"

export { add, get, t }
export const urls = get("manager").dataset
export const date = value => value ? new Date(value + "T12:00:00").toLocaleDateString(locale, {
    day: "numeric", month: "short", year: "numeric"
}) : "—"

export const title = show => show.translations?.[document.documentElement.lang]?.title ||
    show.translations?.it?.title || show.translations?.en?.title || t("Senza titolo", "Untitled")
export const locked = show => ["finished", "cancelled"].includes(show.state)
export const state = show => get("state").querySelector('[value="' + show.state + '"]').textContent

export function message(text, kind = "error") {
    const box = get("message")
    box.hidden = !text
    box.className = "alert " + kind
    box.textContent = text
    if (text) box.scrollIntoView({ block: "nearest" })
}

export function pair(parent, label, value, style = "") {
    const row = add(parent, "div", "", "readout")
    add(row, "span", label)
    add(row, "strong", value, style)
}

const errors = {
    overlapping_exhibition: t("Il periodo si sovrappone a un’altra mostra pubblicata.", "Dates overlap another published exhibition."),
    missing_cover: t("Aggiungi l’immagine di copertina.", "Add a cover image."),
    missing_alt: t("Completa entrambi i testi alternativi per ogni immagine.", "Complete both alternative texts for each image."),
    invalid_focus: t("Scegli un punto all’interno dell’immagine.", "Select a point within the image."),
    invalid_image: t("Immagine non valida. Usa JPEG, PNG o WebP.", "Invalid image. Use JPEG, PNG or WebP."),
    invalid_image_size: t("Ogni immagine può pesare fino a 8 MiB.", "Images must be at most 8 MiB each."),
    image_too_large: t("L’immagine supera 20 megapixel.", "The image exceeds 20 megapixels."),
    missing_dates: t("Seleziona le date di inizio e fine.", "Select start and end dates."),
    invalid_period: t("La fine deve essere uguale o successiva all’inizio.", "End date must be on or after the start date."),
    closed_day_override: t("Il giorno scelto è chiuso. Ripristina l’orario ordinario.", "The selected day is closed. Restore regular hours."),
    outside_opening_hours: t("Controlla gli orari di apertura e chiusura.", "Check opening and closing times."),
    incomplete_slot: t("Gli orari devono consentire turni completi.", "Opening hours must allow complete slots."),
    no_future_slots: t("Prevedi almeno un turno futuro attivo.", "Include at least one active future slot."),
    conflict_with_current_visitors: t("Il nuovo orario è incompatibile con un turno in corso.", "The new schedule conflicts with an ongoing slot."),
    duration_locked: t("Non puoi cambiare la durata con prenotazioni future.", "Duration is locked while future bookings exist."),
    too_many_slots: t("Riduci il periodo della mostra.", "Shorten the exhibition period."),
    stale_revision: t("La mostra è stata modificata. Ricarica la pagina prima di riprovare.", "The exhibition has changed. Reload the page before trying again."),
    exhibition_finished: t("La mostra è conclusa.", "This exhibition has ended."),
    permission_denied: t("Non hai accesso a questa operazione.", "You cannot perform this action."),
    authentication_required: t("Accedi di nuovo per continuare.", "Sign in again to continue."),
    not_found: t("Mostra non trovata.", "Exhibition not found.")
}

export function explain(error) {
    const data = error.data
    const code = Array.isArray(data?.errors) ? data.errors[0] : data?.error || error.message
    return errors[code] || (error.status === 400
        ? t("Verifica i dati inseriti e le date della mostra.", "Check the exhibition details and dates.")
        : t("Operazione non riuscita. Riprova.", "The operation failed. Try again."))
}
