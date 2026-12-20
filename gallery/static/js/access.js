import { request } from "./api.js"

const t = (it, en) => document.documentElement.lang === "en" ? en : it
const labels = {
    login: t("Accedi", "Sign in"),
    register: t("Registrati", "Register"),
    reset: t("Recupera password", "Reset password"),
    sent: t("Controlla la richiesta", "Check your request")
}

for (const button of document.querySelectorAll(".auth .eye")) {
    button.addEventListener("click", () => {
        const input = button.previousElementSibling
        input.type = input.type === "password" ? "text" : "password"
        button.setAttribute("aria-pressed", String(input.type === "text"))
    })
}

export function setupAccess(form, resume, initialMode = form.dataset.mode) {
    const heading = form.querySelector("h1, h2")
    const submit = form.querySelector(".cta")
    const errorBox = form.querySelector("#auth-error")
    const {email, password1, password2, first_name, last_name} = form.elements
    const fields = [first_name, last_name, email, password1, password2]
    const submitText = {
        login: labels.login,
        register: t("Crea account", "Create account"),
        reset: t("Richiedi il link", "Request link")
    }

    function fieldError(field, message = "") {
        form.querySelector("#" + field.id + "-error").textContent = message
        if (message) field.setAttribute("aria-invalid", "true")
        else field.removeAttribute("aria-invalid")
    }

    function clearErrors() {
        fields.forEach(field => fieldError(field))
        errorBox.textContent = ""
    }

    function change(mode, focus = true) {
        const register = mode === "register"
        form.dataset.mode = mode
        heading.textContent = labels[mode]
        if (document.querySelector("#crumb")) {
            document.querySelector("#crumb").textContent = labels[mode]
            document.title = labels[mode] + " — Galleria Respiro"
        }
        for (const section of form.querySelectorAll("[data-view]")) {
            section.hidden = !section.dataset.view.split(" ").includes(mode)
        }
        form.querySelector(".fields").hidden = form.querySelector(".demo").hidden = mode === "sent"
        first_name.disabled = last_name.disabled = !register
        password1.autocomplete = register ? "new-password" : "current-password"
        form.querySelector("#password-tip").hidden = !register
        for (const field of [password1, password2]) {
            field.disabled = field.closest(".inputRow").hidden = !register && (mode !== "login" || field === password2)
            field.value = ""
            field.type = "password"
            field.nextElementSibling.setAttribute("aria-pressed", "false")
        }
        submit.querySelector("span").textContent = submitText[mode] || ""
        clearErrors()
        if (focus) heading.focus()
    }

    form.addEventListener("click", event => {
        const link = event.target.closest("a[data-mode]")
        if (link && resume) {
            event.preventDefault()
            if (!submit.disabled) change(link.dataset.mode)
        }
        if (event.target.closest("[data-fill]")) {
            clearErrors()
            if (form.dataset.mode === "register") {
                first_name.value = "Giulia"
                last_name.value = "Romano"
                email.value = "giulia." + crypto.randomUUID().slice(0, 8) + "@example.test"
            } else {
                email.value = "visitor_001@example.test"
            }
            password1.value = password2.value = ""
            if (!password1.disabled) password1.focus()
            else email.focus()
        }
    })
    form.addEventListener("input", event => {
        if (fields.includes(event.target)) fieldError(event.target)
        errorBox.textContent = ""
    })

    function validate() {
        for (const field of fields) {
            if (field.disabled) continue
            if (field.type !== "password" && !field.name.startsWith("password")) field.value = field.value.trim()
            if (!field.value) fieldError(field, t("Campo obbligatorio.", "This field is required."))
            else if (field === email && !email.validity.valid) fieldError(email, t("Inserisci un indirizzo email valido.", "Enter a valid email address."))
            else if (field === password2 && password1.value !== password2.value) fieldError(field, t("Le password non coincidono.", "Passwords do not match."))
        }
        const invalid = form.querySelector('[aria-invalid="true"]')
        invalid?.focus()
        return !invalid
    }

    function showFailure(error) {
        const errors = error.data?.errors
        if (errors) {
            for (const [name, problems] of Object.entries(errors)) {
                const field = name === "password" ? password1 : form.elements.namedItem(name)
                const text = problems.map(problem => problem.message).join(" ")
                if (field) fieldError(field, text)
                else errorBox.textContent = text
            }
            form.querySelector('[aria-invalid="true"]')?.focus()
        } else if (error.message === "email_unavailable") {
            fieldError(email, t("Indirizzo email non disponibile.", "Email address unavailable."))
            email.focus()
        } else if (error.message === "invalid_credentials") {
            errorBox.textContent = t("Email o password non corrette.", "Incorrect email or password.")
            password1.focus()
        } else if (error.status === 403 || error.message === "already_authenticated") {
            errorBox.textContent = t("La sessione è cambiata. Aggiorna la pagina.", "Your session has changed. Refresh the page.")
        } else {
            errorBox.textContent = t("Richiesta non riuscita. Riprova.", "Request failed. Please try again.")
        }
    }

    form.addEventListener("submit", async event => {
        event.preventDefault()
        const mode = form.dataset.mode
        if (submit.disabled || mode === "sent") return
        clearErrors()
        if (!validate()) return
        const data = Object.fromEntries(fields.filter(field => !field.disabled).map(field => [field.name, field.value]))
        submit.disabled = true
        try {
            if (mode === "reset") {
                await request(form.dataset.reset, {method: "POST", data})
                change("sent")
                return
            }
            if (mode === "register") await request(form.dataset.register, {method: "POST", data})
            const result = await request(form.dataset.login, {
                method: "POST", data: {email: data.email, password: data.password1}
            })
            if (!result.user.can_book) location.replace(form.dataset.staff)
            else if (resume) resume()
            else location.replace(form.dataset.profile)
        } catch (error) {
            showFailure(error)
        } finally {
            submit.disabled = false
        }
    })
    change(initialMode, false)
}

const standalone = document.querySelector(".identity #access")
if (standalone) setupAccess(standalone)
