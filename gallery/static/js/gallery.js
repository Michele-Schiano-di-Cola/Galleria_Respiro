const dialog = document.querySelector("#photo")
const photo = dialog.querySelector("img")

for (const button of document.querySelectorAll(".view")) {
    button.addEventListener("click", () => {
        const image = button.querySelector("img")
        photo.src = image.src
        photo.alt = image.alt
    })
}
dialog.addEventListener("click", event => {
    if (event.target === dialog) dialog.close()
})
