import { request } from "../api.js"
import { add, date, explain, get, locked, message, pair, state, t, title, urls } from "./shared.js"

const params = new URLSearchParams(location.search)
const showId = params.get("show")
const order = ["draft", "ongoing", "scheduled", "finished", "cancelled"]

function card(show) {
    const row = add(get("shows"), "article", "", "show")
    const cover = show.images.find(image => image.position === 0)
    if (cover) {
        const image = add(row, "img")
        image.style.objectPosition = cover.focus_x + "% " + cover.focus_y + "%"
        image.src = cover.url
        image.alt = cover.alt
        image.loading = "lazy"
    } else {
        add(row, "span", t("Senza copertina", "No cover"), "placeholder")
    }
    const info = add(row, "div", "", "intro-show")
    add(info, "span", state(show), show.state)
    add(info, "h2", title(show))
    add(info, "span", show.artists.join(", "))
    pair(row, t("Periodo", "Dates"), show.start_date || show.end_date ? date(show.start_date) + " – " + date(show.end_date) : "—")
    const capacity = add(row, "div")
    pair(capacity, t("Posti prenotati", "Booked places"), show.capacity ? show.reserved + " / " + show.capacity : "—")
    if (show.capacity) {
        const bar = add(capacity, "progress")
        bar.max = show.capacity
        bar.value = show.reserved
        bar.setAttribute("aria-label", t("Posti prenotati", "Booked places"))
    }
    const actions = add(row, "div", "", "show-actions")
    const url = "?show=" + show.id
    add(actions, "a", locked(show) ? t("Dettagli", "Details") : t("Modifica", "Edit"), "btn outline").href = url
    add(actions, "a", t("Vedi turni", "View slots")).href = url + "&tab=schedule"
}

async function list() {
    get("listing").hidden = false
    const saved = sessionStorage.getItem("exhibition-message")
    if (saved) {
        message(saved, "success")
        sessionStorage.removeItem("exhibition-message")
    }
    const { exhibitions } = await request(urls.api)
    exhibitions.sort((a, b) => order.indexOf(a.state) - order.indexOf(b.state) ||
        (a.state === "scheduled" ? 1 : -1) * (a.start_date || "").localeCompare(b.start_date || ""))
    const filter = () => {
        const search = get("search").value.trim().toLowerCase()
        const status = get("state").value
        get("shows").replaceChildren()
        const matches = exhibitions.filter(show => (!status || show.state === status) &&
            (!search || [...show.artists, ...Object.values(show.translations).map(row => row.title)]
                .some(value => value.toLowerCase().includes(search))))
        if (!matches.length) add(get("shows"), "p", t("Nessuna mostra trovata.", "No exhibitions found."))
        for (const show of matches) card(show)
    }
    get("search").addEventListener("input", filter)
    get("state").addEventListener("change", filter)
    filter()
}

async function open() {
    if (!showId) return list()
    get("back").href = location.pathname
    get("back").textContent = t("← Tutte le mostre", "← All exhibitions")
    if (showId !== "new" && !/^[1-9]\d{0,17}$/.test(showId)) throw new Error("not_found")
    const show = showId === "new" ? {
        state: "draft", artists: [], categories: [], translations: {}, slot_minutes: 60, slot_capacity: 30
    } : await request(urls.api + showId + "/")
    const { edit } = await import("./editor.js")
    edit(show, params.get("tab"))
}

window.addEventListener("pageshow", event => {
    if (event.persisted) location.reload()
})
open().catch(error => message(explain(error)))
