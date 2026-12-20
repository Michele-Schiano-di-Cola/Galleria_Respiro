import { request } from "./api.js"

export function setupAccess(form, report, resume) {
    const t = (it, en) => document.documentElement.lang === "en" ? en : it
    const labels = {
        login: t("Accedi", "Sign in"),
        register: t("Crea un account", "Create an account"),
        reset: t("Recupera password", "Reset password")
    }
    const submit = form.querySelector(".cta")
    const password = form.elements.password1
    let mode

    function switchMode(next) {
        mode = next
        const register = mode === "register"
        form.querySelector("h2").textContent = labels[mode]
        submit.textContent = labels[mode] + " →"
        form.querySelector(".names").hidden = !register
        form.elements.first_name.disabled = form.elements.last_name.disabled = !register
        password.autocomplete = register ? "new-password" : "current-password"
        for (const field of [password, form.elements.password2]) {
            field.disabled = field.closest(".inputRow").hidden = mode === "reset" || field !== password && !register
            field.value = ""
            field.type = "password"
            field.nextElementSibling.setAttribute("aria-pressed", "false")
        }
        for (const button of form.querySelectorAll("[data-mode]")) {
            button.hidden = (button.dataset.mode === "login") === (mode === "login")
        }
        report("")
    }

    form.addEventListener("click", event => {
        const button = event.target.closest("button")
        if (button?.dataset.mode) switchMode(button.dataset.mode)
        if (button?.classList.contains("eye")) {
            const field = button.previousElementSibling
            field.type = field.type === "password" ? "text" : "password"
            button.setAttribute("aria-pressed", String(field.type === "text"))
        }
    })
    form.addEventListener("submit", async event => {
        event.preventDefault()
        if (submit.disabled) return
        const data = Object.fromEntries(new FormData(form))
        submit.disabled = true
        try {
            if (mode === "reset") {
                await request("/api/accounts/password/reset/", {method: "POST", data: {email: data.email}})
                switchMode("login")
                report(t("Se l’account esiste, il link di recupero è disponibile nella console locale.", "If the account exists, the reset link is available in the local console."), "success")
                return
            }
            if (mode === "register") await request("/api/accounts/register/", {method: "POST", data})
            const result = await request("/api/accounts/login/", {
                method: "POST", data: {email: data.email, password: data.password1}
            })
            if (!result.user.can_book) location.assign("/dashboard/")
            else resume()
        } catch (error) {
            const errors = Object.values(error.data?.errors || {}).flat()
            report(errors.map(item => item.message).join(" ") || (error.message === "invalid_credentials"
                ? t("Email o password non corrette.", "Incorrect email or password.")
                : t("Accesso non riuscito. Controlla i dati e riprova.", "Unable to sign in. Check your details and retry.")))
        } finally {
            submit.disabled = false
        }
    })
    switchMode("login")
}
