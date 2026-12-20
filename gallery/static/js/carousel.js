const controls = document.querySelector(".controls")

if (controls) {
    const slides = Array.from(document.querySelectorAll(".slide"))
    const play = controls.querySelector(".play")
    const counter = controls.querySelector("span")
    const format = number => String(number).padStart(2, "0")
    let index = 0
    let timer
    let playing = !matchMedia("(prefers-reduced-motion: reduce)").matches

    function move(step) {
        index = (index + step + slides.length) % slides.length
        slides.forEach((slide, position) => slide.inert = position !== index)
        counter.textContent = format(index + 1) + " / " + format(slides.length)
    }

    function refresh() {
        clearInterval(timer)
        play.textContent = playing ? "Ⅱ" : "▶"
        play.setAttribute("aria-label", playing ? play.dataset.pause : play.dataset.play)
        if (playing && !document.hidden) timer = setInterval(() => move(1), 8000)
    }

    controls.addEventListener("click", event => {
        if (event.target === play) playing = !playing
        else if (event.target.dataset.step) {
            playing = false
            move(Number(event.target.dataset.step))
        }
        refresh()
    })
    document.querySelector(".hero").addEventListener("focusin", event => {
        if (event.target.closest(".slide")) {
            playing = false
            refresh()
        }
    })
    document.addEventListener("visibilitychange", refresh)
    move(0)
    refresh()
}
