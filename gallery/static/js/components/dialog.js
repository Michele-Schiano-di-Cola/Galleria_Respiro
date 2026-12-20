document.addEventListener("click", event => {
    const trigger = event.target.closest("[data-dialog]")
    if (!trigger) return
    const dialog = document.getElementById(trigger.dataset.dialog)
    if (!(dialog instanceof HTMLDialogElement) || dialog.open) return
    dialog.returnValue = "cancel"
    dialog.showModal()
})
