import { request } from "./api.js"

const header = document.querySelector(".site-header")
const toggle = header?.querySelector(".menu-toggle")
const menu = header?.querySelector(".site-menu")

if (header) {
    const compact = () => header.classList.toggle("compact", window.scrollY > 84)
    compact()
    window.addEventListener("scroll", compact, { passive: true })
}

if (toggle && menu) {
    const opened = () => toggle.getAttribute("aria-expanded") === "true"
    const close = () => toggle.setAttribute("aria-expanded", "false")
    toggle.addEventListener("click", () => toggle.setAttribute("aria-expanded", String(!opened())))
    document.addEventListener("click", event => {
        if (!menu.contains(event.target) && !toggle.contains(event.target)) close()
        if (menu.contains(event.target) && event.target.closest("a")) close()
    })
    document.addEventListener("focusin", event => {
        if (!menu.contains(event.target) && !toggle.contains(event.target)) close()
    })
    document.addEventListener("keydown", event => {
        if (opened() && event.key === "Escape") {
            close()
            toggle.focus()
        }
    })
    window.matchMedia("(max-width: 1120px)").addEventListener("change", close)
}

const account = document.getElementById("staff-account")
if (account) {
    const logout = account.querySelector("[data-logout]")
    const error = account.querySelector('[role="alert"]')
    account.addEventListener("close", () => {
        error.hidden = true
        if (menu?.querySelector('[data-dialog="staff-account"]') && toggle.offsetWidth) toggle.focus()
    })
    logout.onclick = async () => {
        logout.disabled = true
        error.hidden = true
        try {
            await request(logout.dataset.logout, { method: "POST", data: {} })
            location.replace(logout.dataset.login)
        } catch (failure) {
            if (failure.status === 401) location.replace(logout.dataset.login)
            else error.hidden = false
            logout.disabled = false
        }
    }
}
