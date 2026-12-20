import { add, get, locked, message, t } from "./shared.js"
import { chooseFocus, position as setPosition } from "./focus.js"

const photos = []
const centre = { focus_x: 50, focus_y: 50 }

function photo(position, original, readOnly) {
    const box = get("photo").content.firstElementChild.cloneNode(true)
    const preview = box.querySelector("img")
    const input = box.querySelector("input[type=file]")
    const button = box.querySelector(".upload")
    const focus = box.querySelector(".focus-button")
    const remove = box.querySelector(".remove")
    const captions = box.querySelector(".captions")
    const [it, en] = captions.querySelectorAll("input")
    const label = position ? t("Foto ", "Photo ") + position : t("Copertina", "Cover")
    box.querySelector("h3").textContent = label
    it.value = original?.alt_it || ""
    en.value = original?.alt_en || ""
    it.disabled = en.disabled = readOnly
    let source = original?.url
    let file
    let point = original ? { focus_x: original.focus_x, focus_y: original.focus_y } : centre
    let previous = point
    focus.setAttribute("aria-label", t("Punto focale", "Focal point") + " / " + label)
    preview.onload = () => { focus.disabled = false }
    preview.onerror = () => { focus.disabled = true }
    focus.onclick = () => {
        const firstExtra = photos.slice(1).map(read => read()).find(photo => photo.present)
        chooseFocus(preview, label, point, position === 0, firstExtra?.position === position, next => {
            point = next
            render()
            get("fields").dispatchEvent(new Event("input"))
        })
    }

    function render() {
        if (source && preview.getAttribute("src") !== source) {
            focus.disabled = true
            preview.src = source
        } else if (!source) preview.removeAttribute("src")
        preview.alt = (document.documentElement.lang === "en" ? en.value : it.value) || label
        focus.hidden = readOnly || !source
        setPosition(preview, point)
        preview.hidden = captions.hidden = !source
        button.classList.toggle("empty", !source)
        button.textContent = source ? t("Sostituisci immagine", "Replace image") : t("+ Carica immagine", "+ Upload image")
        button.setAttribute("aria-label", button.textContent + " / " + label)
        button.hidden = readOnly
        remove.hidden = readOnly || (position === 0 && Boolean(original) && !file)
        if (original && file) remove.textContent = t("Ripristina originale", "Restore original")
        if (!position) {
            setPosition(get("thumbnail"), point)
            if (source && get("thumbnail").getAttribute("src") !== source) get("thumbnail").src = source
            else if (!source) get("thumbnail").removeAttribute("src")
            get("thumbnail").hidden = !source
        }
    }

    button.onclick = () => input.click()
    input.onchange = () => {
        const selected = input.files[0]
        if (!selected) return
        input.value = ""
        if (!["image/jpeg", "image/png", "image/webp"].includes(selected.type) || selected.size > 8388608) {
            message(t("Usa JPEG, PNG o WebP fino a 8 MiB.", "Use JPEG, PNG or WebP up to 8 MiB."))
            return
        }
        message("")
        if (file) URL.revokeObjectURL(source)
        if (!file) previous = point
        point = centre
        file = selected
        source = URL.createObjectURL(file)
        render()
    }
    remove.onclick = () => {
        if (file) URL.revokeObjectURL(source)
        point = file ? previous : centre
        source = file ? original?.url : null
        file = null
        it.value = source ? original.alt_it : ""
        en.value = source ? original.alt_en : ""
        remove.textContent = t("Rimuovi", "Remove")
        render()
        get("fields").dispatchEvent(new Event("input"))
    }
    render()
    get("photos").append(box)
    photos.push(() => ({
        position, original, file, ...point, present: Boolean(source), alt_it: it.value.trim(), alt_en: en.value.trim()
    }))
}

export function images(show) {
    for (let position = 0; position <= 5; position++) {
        const original = show.images?.find(item => item.position === position)
        if (!locked(show) || original) photo(position, original, locked(show))
    }
    if (!photos.length) add(get("photos"), "p", t("Nessuna immagine.", "No images."))
}

export function collectImages(data, form, draft) {
    data.photos = {}
    for (const read of photos) {
        const { position, original, file, present, alt_it, alt_en, focus_x, focus_y } = read()
        if (!present) {
            if (!position && !draft) throw new Error("missing_cover")
            if (original) data.photos[position] = null
            continue
        }
        if (!alt_it || !alt_en) throw new Error("missing_alt")
        if (file) form.append(String(position), file)
        if (file || alt_it !== original.alt_it || alt_en !== original.alt_en ||
            focus_x !== original.focus_x || focus_y !== original.focus_y) {
            data.photos[position] = { alt_it, alt_en, focus_x, focus_y }
        }
    }
}
