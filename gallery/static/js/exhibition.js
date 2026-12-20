const viewer = document.querySelector("#viewer")

if (viewer) {
    const images = Array.from(document.querySelectorAll("#expand img"))
    const credits = document.querySelectorAll(".credits span")
    const enlarged = viewer.querySelector("img")
    const counters = document.querySelectorAll(".counter")
    const format = number => String(number).padStart(2, "0")
    let position = 0

    function display(index) {
        position = (index + images.length) % images.length
        images.forEach((image, i) => {
            image.hidden = i !== position
            credits[i].hidden = image.hidden
        })
        counters.forEach(counter => {
            counter.textContent = format(position + 1) + " / " + format(images.length)
        })
        enlarged.src = images[position].src
        enlarged.alt = images[position].alt
    }

    for (const image of document.querySelectorAll(".view img")) {
        const fit = () => image.classList.toggle("vertical", image.naturalWidth < image.naturalHeight)
        if (image.complete) fit()
        else image.addEventListener("load", fit)
    }
    for (const button of document.querySelectorAll("[data-move]")) {
        button.addEventListener("click", () => display(position + Number(button.dataset.move)))
    }
    document.querySelector("#other")?.addEventListener("click", () => display(1))
    viewer.addEventListener("click", event => {
        if (event.target === viewer) viewer.close()
    })
    function navigate(event) {
        if (event.key === "ArrowLeft") display(position - 1)
        if (event.key === "ArrowRight") display(position + 1)
    }
    viewer.addEventListener("keydown", navigate)
    document.querySelector("figure").addEventListener("keydown", navigate)
    display(0)
}
