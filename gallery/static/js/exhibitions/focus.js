import { add, get, t } from "./shared.js"

const dialog = get("focus-dialog")
const target = get("focus-target")
const image = target.querySelector("img")
const crops = get("crops")
const labels = {
    hero: t("Carosello homepage", "Homepage carousel"),
    catalogue: t("Catalogo", "Catalogue"),
    detail: t("Scheda mostra", "Exhibition details"),
    booking: t("Prenotazione", "Booking"),
    summary: t("Riepilogo", "Booking summary"),
    home: t("Mostre in homepage", "Homepage listings"),
    story: t("Approfondimento", "Exhibition story")
}
const devices = dialog.querySelectorAll("[data-device]")
const clamp = value => Math.max(0, Math.min(100, Math.round(value)))
let x, y, apply, pointer

export function position(image, point) {
    image.style.objectPosition = point.focus_x + "% " + point.focus_y + "%"
}

function move(left, top) {
    x = clamp(left)
    y = clamp(top)
    dialog.style.setProperty("--focus-x", x + "%")
    dialog.style.setProperty("--focus-y", y + "%")
    get("focus-value").textContent = "X " + x + "% / Y " + y + "%"
}

function showDevice(device) {
    crops.dataset.view = device
    for (const button of devices) button.setAttribute("aria-pressed", button.dataset.device === device)
    const dimensions = device === "phone" ? "390 × 844" : "1440 × 900"
    get("focus-note").textContent = crops.querySelector(".crop-hero")
        ? t("Carosello simulato a ", "Carousel simulated at ") + dimensions +
            t(" px. Il ritaglio varia con lo schermo.", " px. The crop varies with screen size.")
        : t("Le immagini verticali nella scheda sono mostrate per intero.", "Portrait images are shown in full on the exhibition page.")
}

function select(event) {
    const rect = image.getBoundingClientRect()
    if (rect.width && rect.height) move((event.clientX - rect.left) * 100 / rect.width, (event.clientY - rect.top) * 100 / rect.height)
}

target.addEventListener("pointerdown", event => {
    if (!event.isPrimary || event.button !== 0) return
    pointer = event.pointerId
    target.setPointerCapture(pointer)
    select(event)
})
target.addEventListener("pointermove", event => {
    if (pointer === event.pointerId) select(event)
})
target.addEventListener("lostpointercapture", () => { pointer = null })
target.addEventListener("keydown", event => {
    const directions = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }
    const direction = directions[event.key]
    if (!Array.isArray(direction)) return
    event.preventDefault()
    const step = event.shiftKey ? 10 : 1
    move(x + direction[0] * step, y + direction[1] * step)
})

for (const button of devices) button.onclick = () => showDevice(button.dataset.device)
get("focus-reset").onclick = () => move(50, 50)
get("focus-close").onclick = get("focus-cancel").onclick = () => dialog.close()
get("focus-apply").onclick = () => {
    apply({ focus_x: x, focus_y: y })
    dialog.close()
}
dialog.addEventListener("close", () => {
    image.removeAttribute("src")
    crops.replaceChildren()
    apply = null
})

export function chooseFocus(preview, label, point, isCover, isStory, onApply) {
    apply = onApply
    get("focus-title").textContent = t("Punto focale", "Focal point") + " / " + label
    image.src = preview.src
    image.alt = preview.alt
    const frames = isCover ? ["hero", "catalogue", "detail", "booking", "home", "summary"]
        : isStory ? ["detail", "story"] : ["detail"]
    crops.replaceChildren()
    for (const key of frames) {
        const frame = add(crops, "figure", "", "crop-" + key)
        const picture = add(frame, "img")
        picture.alt = ""
        picture.src = image.src
        add(frame, "figcaption", labels[key])
    }
    crops.classList.toggle("portrait", preview.naturalWidth < preview.naturalHeight)
    showDevice(matchMedia("(max-width:760px)").matches ? "phone" : "desktop")
    move(point.focus_x, point.focus_y)
    dialog.showModal()
    dialog.scrollTop = 0
}
