import { request } from "../api.js"
import { calendar, settings, summary, validateCalendar } from "./calendar.js"
import { collectImages, images } from "./photos.js"
import { add, explain, get, locked, message, pair, state, t, title, urls } from "./shared.js"

const categories = {
    painting: t("Pittura", "Painting"), sculpture: t("Scultura", "Sculpture"),
    photography: t("Fotografia", "Photography"), drawing: t("Disegno", "Drawing"),
    ceramics: t("Ceramica", "Ceramics"), installation: t("Installazione", "Installation"),
    digital_art: t("Arte digitale", "Digital art"), art_objects: t("Oggetti d’arte", "Art objects"),
    other: t("Altro", "Other")
}
const texts = ["title", "theme", "description"]
const languages = ["it", "en"]
const prices = ["price_cents", "reduced_price_cents"]
const tabs = Array.from(document.querySelectorAll("[data-tab]"), button => button.dataset.tab)
const dialog = get("review-dialog")
let show, current, dirty = false, busy = false, pending

function tab(key) {
    current = tabs.includes(key) ? key : "details"
    for (const button of document.querySelectorAll("[data-tab]")) {
        const active = button.dataset.tab === current
        get(button.dataset.tab).hidden = !active
        button.setAttribute("aria-pressed", active)
    }
    get("next").hidden = current === tabs.at(-1)
    const url = new URL(location.href)
    url.searchParams.set("tab", current)
    history.replaceState(null, "", url)
    document.querySelector(".languages [name=next]").value = url.pathname + url.search
    scrollTo(0, 0)
}

function fields() {
    const translations = {}
    for (const lang of languages) {
        translations[lang] = Object.fromEntries(texts.map(key => [key, get(key + "_" + lang).value.trim()]))
        const original = show.translations[lang]?.theme
        if (original && translations[lang].theme === original.replaceAll(" · ", " — ")) translations[lang].theme = original
    }
    const artists = get("artists").value.split(",").map(value => value.trim()).filter(Boolean)
    const chosen = Array.from(get("categories").querySelectorAll(":checked"), node => node.value)
    const changes = {
        ...settings(), translations, artists, categories: chosen,
        artwork_count: get("artwork_count").value ? Number(get("artwork_count").value) : null
    }
    for (const key of prices) changes[key] = get(key).value ? Math.round(Number(get(key).value) * 100) : null
    return changes
}

function issue(section, text) {
    tab(section)
    message(text)
}

async function prepare(draft) {
    const data = {
        action: draft ? "draft" : show.state === "draft" ? "publish" : "edit",
        id: show.id, revision: show.revision, changes: fields()
    }
    const item = data.changes
    const form = new FormData()
    const invalid = get("fields").querySelector(":invalid")
    if (invalid) {
        tab(invalid.closest("section").id)
        requestAnimationFrame(() => invalid.reportValidity())
        return
    }
    if (!draft && (!item.artists.length || !item.artwork_count || !item.categories.length ||
        languages.some(lang => texts.some(key => !item.translations[lang][key])))) {
        return issue("details", t("Completa la scheda in entrambe le lingue, gli artisti, le categorie e il numero di opere.",
            "Complete both languages, artists, categories and artwork count."))
    }
    if (item.artists.some(name => name.length > 200) || new Set(item.artists).size !== item.artists.length) {
        return issue("details", t("Verifica i nomi degli artisti. Evita duplicati e nomi oltre 200 caratteri.",
            "Check artist names. Avoid duplicates and names over 200 characters."))
    }
    try {
        collectImages(data, form, draft)
    } catch (error) {
        return issue("images", explain(error))
    }
    if (item.start_date && item.end_date && item.start_date > item.end_date) {
        return issue("schedule", explain(new Error("invalid_period")))
    }
    if (!draft) {
        const problem = await validateCalendar()
        if (problem) return issue("schedule", problem)
    }
    if ((!draft && prices.some(key => item[key] === null)) ||
        (item.price_cents !== null && item.reduced_price_cents > item.price_cents)) {
        return issue("prices", t("Verifica i prezzi. Il ridotto non può superare l’intero.",
            "Check prices. The reduced price cannot exceed the full price."))
    }
    return { data, form }
}

function review(impact, changed = false) {
    const action = pending.data.action
    const labels = {
        publish: t("Pubblicare la mostra?", "Publish exhibition?"),
        edit: t("Conferma modifiche", "Review changes"),
        cancel: t("Annullare la mostra?", "Cancel exhibition?"),
        delete: t("Eliminare la bozza?", "Delete draft?"),
        discard: t("Uscire senza salvare?", "Discard changes?")
    }
    get("modal-title").textContent = labels[action]
    get("subtitle").textContent = pending.data.changes ? title(pending.data.changes) : title(show)
    const body = get("impact")
    body.replaceChildren()
    const destructive = ["delete", "cancel", "discard"].includes(action)
    if (!destructive) summary(body)
    if (impact) {
        pending.data.confirmation = impact.confirmation
        pair(body, t("Prenotazioni annullate", "Cancelled bookings"), impact.cancelled_bookings, "warning")
        pair(body, t("Visitatori coinvolti negli annullamenti", "Visitors affected by cancellations"), impact.cancelled_visitors)
        pair(body, t("Avvisi nel profilo", "Profile notifications"), impact.notifications)
    }
    get("policy").hidden = !impact?.cancelled_bookings
    get("reason").parentElement.hidden = !impact?.requires_confirmation
    if (!changed) get("reason").value = ""
    get("review-error").hidden = !changed
    get("review-error").textContent = changed ? t("Le prenotazioni sono cambiate. Verifica il nuovo riepilogo.",
        "Bookings have changed. Check the updated summary.") : ""
    get("confirm").classList.toggle("danger", destructive || Boolean(impact?.cancelled_bookings))
    if (!dialog.open) dialog.showModal()
}

async function start(action) {
    if (locked(show)) return leave()
    if (action === "review" || action === "draft") {
        pending = await prepare(action === "draft")
        if (!pending) return
    } else {
        pending = { data: { action, id: show.id, revision: show.revision }, form: new FormData() }
    }
    if (action === "draft") return save()
    const { data } = pending
    if (["edit", "cancel"].includes(data.action)) {
        const preview = await request(urls.api + show.id + "/", {
            method: "POST", data: { action: data.action, changes: data.changes, preview: true }
        })
        review(preview.impact)
    } else {
        review()
    }
}

function leave(text) {
    dirty = false
    if (text) sessionStorage.setItem("exhibition-message", text)
    location.replace(location.pathname)
}

async function save() {
    const { data, form } = pending
    if (data.action === "discard") return leave()
    if (data.action === "delete") {
        await request(urls.api + show.id + "/", { method: "DELETE", data: { revision: show.revision } })
        return leave(t("Bozza eliminata.", "Draft deleted."))
    }
    if (dialog.open && !get("reason").parentElement.hidden) {
        const reason = get("reason")
        reason.value = reason.value.trim()
        if (!reason.reportValidity()) return
        data.reason = reason.value
    }
    form.set("data", JSON.stringify(data))
    await request(urls.save, { method: "POST", data: form })
    const messages = {
        draft: t("Bozza salvata.", "Draft saved."), edit: t("Modifiche salvate.", "Changes saved."),
        publish: t("Mostra pubblicata.", "Exhibition published."), cancel: t("Mostra annullata.", "Exhibition cancelled.")
    }
    leave(messages[data.action])
}

async function run(task) {
    if (busy) return
    message("")
    busy = true
    get("editor").inert = true
    get("confirm").disabled = get("return").disabled = true
    try {
        await task()
    } catch (error) {
        if (error.status === 409 && error.data?.impact) {
            review(error.data.impact, true)
        } else if (dialog.open) {
            get("review-error").textContent = explain(error)
            get("review-error").hidden = false
        } else {
            message(explain(error))
        }
    } finally {
        busy = false
        get("editor").inert = false
        get("confirm").disabled = get("return").disabled = false
    }
}

export function edit(item, section) {
    show = item
    const draft = show.state === "draft"
    const readOnly = locked(show)
    get("editor").hidden = false
    get("name").textContent = show.id ? title(show) : t("Nuova mostra", "New exhibition")
    get("phase").textContent = state(show)
    if (show.cancellation_reason) {
        get("cancellation").hidden = false
        get("cancellation").textContent = show.cancellation_reason
    }
    for (const lang of languages) {
        for (const key of texts) {
            const value = show.translations[lang]?.[key] || ""
            get(key + "_" + lang).value = key === "theme" ? value.replaceAll(" · ", " — ") : value
        }
    }
    get("artists").value = show.artists.join(", ")
    get("artwork_count").value = show.artwork_count || ""
    for (const [key, label] of Object.entries(categories)) {
        const row = add(get("categories"), "label", "", "checkbox")
        const input = add(row, "input")
        input.type = "checkbox"
        input.value = key
        input.checked = show.categories.includes(key)
        add(row, "span", label)
    }
    for (const key of prices) get(key).value = show[key] == null ? "" : show[key] / 100
    images(show)
    if (readOnly) for (const field of get("fields").elements) field.disabled = true
    calendar(show)
    get("draft").hidden = !draft
    get("delete").hidden = !draft || !show.id
    if (get("cancel")) get("cancel").hidden = draft || readOnly
    get("review").textContent = readOnly ? t("Torna alle mostre", "Back to exhibitions")
        : draft ? t("Pubblica mostra", "Publish exhibition") : t("Verifica modifiche", "Review changes")
    for (const button of document.querySelectorAll("[data-tab]")) button.onclick = () => tab(button.dataset.tab)
    get("next").onclick = () => tab(tabs[tabs.indexOf(current) + 1])
    for (const key of ["draft", "delete", "cancel", "review"]) {
        get(key)?.addEventListener("click", () => run(() => start(key)))
    }
    get("confirm").onclick = () => run(save)
    get("return").onclick = () => dialog.close()
    dialog.oncancel = event => { if (busy) event.preventDefault() }
    get("fields").onsubmit = event => event.preventDefault()
    get("fields").oninput = event => {
        if (!readOnly && event.target !== get("day")) dirty = true
    }
    get("back").onclick = event => {
        if (!dirty) return
        event.preventDefault()
        run(() => start("discard"))
    }
    window.addEventListener("beforeunload", event => {
        if (dirty) event.preventDefault()
    })
    tab(section)
}
