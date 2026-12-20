import { request } from "../api.js"

export const get = id => document.getElementById(id)
export const en = document.documentElement.lang === "en"
export const t = (it, english) => en ? english : it
export const locale = t("it-IT", "en-GB")

export function add(parent, tag, content = "", className = "") {
    const node = document.createElement(tag)
    node.textContent = content
    node.className = className
    parent.append(node)
    return node
}

export function fail(error) {
    if (error.status === 403) {
        location.reload()
        return
    }
    const alert = get("dashboard-error")
    alert.textContent = error.message === "invalid_period"
        ? t("Verifica le date del periodo selezionato.", "Check the selected dates.")
        : t("Impossibile aggiornare i dati. Riprova.", "Unable to update the data. Please try again.")
    alert.hidden = false
}

let pending
export async function load(url, render) {
    pending?.abort()
    const controller = new AbortController()
    pending = controller
    try {
        const data = await request(url, { signal: controller.signal })
        if (controller.signal.aborted) return
        get("dashboard-error").hidden = true
        render(data)
    } catch (error) {
        if (!controller.signal.aborted) fail(error)
    }
}
