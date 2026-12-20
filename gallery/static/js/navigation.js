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
