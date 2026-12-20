import { request } from "./api.js"

const account = document.querySelector("#account")
const feedback = document.querySelector("#feedback")
const t = (it, en) => document.documentElement.lang === "en" ? en : it
const flashKey = "profile-message-" + account.dataset.user
const messages = {
    cancel: t("Prenotazione annullata. Puoi ritrovarla nello storico.", "Booking cancelled. You can find it in your history."),
    personal: t("Dati personali aggiornati.", "Personal details updated."),
    password: t("Password aggiornata.", "Password updated."),
    cancellation_closed: t("Il termine per annullare la prenotazione è scaduto.", "The cancellation deadline has passed."),
    booking_locked: t("La prenotazione non può più essere modificata.", "This booking can no longer be changed."),
    not_found: t("Voce non disponibile. Aggiorna la pagina.", "Item unavailable. Refresh the page."),
    permission_denied: t("Password attuale errata.", "Incorrect current password.")
}

function report(text, type = "success") {
    feedback.textContent = text
    feedback.hidden = !text
    feedback.className = "alert " + type
    if (text) feedback.focus()
}

function errorMessage(error) {
    if (error.status === 401) location.replace(account.dataset.login)
    const details = Object.values(error.data?.errors || {}).flat()
    return details.map(item => item.message).join(" ") || messages[error.message] ||
        t("Richiesta non riuscita. Aggiorna la pagina e riprova.", "Request failed. Refresh the page and retry.")
}

function reloadWithMessage(key) {
    try {
        sessionStorage.setItem(flashKey, key)
    } catch {
        report(messages[key])
    }
    location.reload()
}

for (const modal of account.querySelectorAll("dialog")) {
    const form = modal.querySelector("form")
    modal.querySelector("[data-close]").onclick = () => modal.close()
    modal.addEventListener("close", () => {
        form.reset()
        form.querySelector('[role="alert"]').textContent = ""
    })
}

for (const form of account.querySelectorAll("form[data-action]")) {
    form.addEventListener("submit", async event => {
        event.preventDefault()
        const action = form.dataset.action
        const failure = form.querySelector('[role="alert"]')
        const submit = form.querySelector('[type="submit"]')
        if (submit.disabled) return
        const data = Object.fromEntries(new FormData(form))
        delete data.csrfmiddlewaretoken
        const method = {personal: "PATCH", cancel: "DELETE"}[action] || "POST"
        failure.textContent = ""
        report("")
        submit.disabled = true
        try {
            await request(form.action, {method, data})
            if (action === "remove") location.replace(account.dataset.login)
            else reloadWithMessage(action)
        } catch (error) {
            failure.textContent = errorMessage(error)
            submit.disabled = false
        }
    })
}

for (const button of account.querySelectorAll("[data-read]")) {
    button.addEventListener("click", async () => {
        button.disabled = true
        try {
            await request(button.dataset.read, {method: "POST"})
            const label = button.closest(".notice").querySelector(".label")
            label.textContent = t("Letta", "Read")
            label.tabIndex = -1
            label.focus({preventScroll: true})
            button.remove()
            const badge = document.querySelector("#unread")
            const remaining = Math.max(0, Number(badge.textContent) - 1)
            badge.textContent = remaining
            badge.hidden = remaining === 0
        } catch (error) {
            button.disabled = false
            report(errorMessage(error), "error")
        }
    })
}

const logout = account.querySelector(".leave")
logout.addEventListener("click", async () => {
    logout.disabled = true
    try {
        await request(logout.dataset.url, {method: "POST", data: {}})
        location.replace(account.dataset.login)
    } catch (error) {
        logout.disabled = false
        report(errorMessage(error), "error")
    }
})

window.addEventListener("pageshow", event => {
    if (event.persisted) location.reload()
})

try {
    const result = sessionStorage.getItem(flashKey)
    sessionStorage.removeItem(flashKey)
    if (messages[result]) report(messages[result])
} catch {
    report("")
}
