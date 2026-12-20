import { request } from "./api.js"
import { fail, get } from "./dashboard/common.js"

const logout = get("staff-logout")
logout.addEventListener("click", async () => {
    logout.disabled = true
    try {
        await request(logout.dataset.url, { method: "POST", data: {} })
        location.replace(logout.dataset.login)
    } catch (error) {
        logout.disabled = false
        fail(error)
    }
})

window.addEventListener("pageshow", event => {
    if (event.persisted) location.reload()
})

if (get("live") && location.hash === "#statistics") {
    location.replace(document.querySelector(".dash-tabs a:nth-child(2)").href)
} else if (get("live")) {
    import("./dashboard/live.js")
} else if (get("filters")) {
    import("./dashboard/report.js")
}
