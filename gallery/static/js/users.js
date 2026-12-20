import { request } from "./api.js"
import { get, t, add } from "./dashboard/common.js"

const config = get("users").dataset
const heading = document.querySelector(".user-heading h1")
const title = heading.textContent
const back = get("back")
const dashboard = back.href
const editor = get("editor")
const search = get("search")
const roles = get("roles")
const modal = get("dialog")
const body = get("body")
const labels = { visitor: t("Visitatore", "Visitor"), admin: "Admin", head_admin: "Head Admin" }
const full = user => (user.first_name + " " + user.last_name).trim() || user.email
const own = user => user.id === Number(config.id)
const head = user => user.role === "head_admin"
const url = user => config.list + user.id + "/"
const cancel = t("Indietro", "Back")
let users = []
let me
let section = "staff"
let page = 1

function notify(text = "", kind = "success", box = get("feedback")) {
    box.className = "alert " + kind
    box.textContent = text
    box.hidden = !text
    if (text) box.scrollIntoView({ block: "nearest" })
}

function button(parent, text, action, style = "") {
    const node = add(parent, "button", text, style)
    node.type = "button"
    node.onclick = action
    return node
}

function layout(headingText = title, user = null) {
    const separate = headingText !== title
    notify()
    editor.replaceChildren()
    heading.textContent = headingText
    get("badge").textContent = user ? labels[user.role] : ""
    get("directory").hidden = separate || section === "self"
    get("sections").hidden = get("create").hidden = separate
    back.href = separate ? location.pathname : dashboard
    back.textContent = separate ? "← " + get(section).firstChild.textContent.trim() : "← Dashboard"
    back.onclick = separate ? event => { event.preventDefault(); show(section) } : null
    if (separate) heading.focus()
}

function show(next) {
    if (next !== section) {
        page = 1
        roles.value = search.value = ""
    }
    section = next
    layout()
    for (const item of get("sections").children) {
        if (item.id === section) item.setAttribute("aria-current", "page")
        else item.removeAttribute("aria-current")
    }
    if (section === "self") edit(me)
    else list()
}

function list() {
    const staff = section === "staff"
    get("filter").hidden = get("protection").hidden = !staff
    const terms = search.value.toLowerCase().trim().split(/\s+/)
    const filtered = users.filter(user => {
        if (staff !== (user.role !== "visitor") || (roles.value && roles.value !== user.role)) return false
        const value = (full(user) + " " + user.email).toLowerCase()
        return terms.every(term => value.includes(term))
    })
    const pages = Math.ceil(filtered.length / 8)
    page = Math.max(1, Math.min(page, pages))
    const rows = get("rows")
    rows.replaceChildren()
    if (!filtered.length) add(rows, "p", t("Nessun utente trovato.", "No users found."))
    for (const user of filtered.slice(8 * (page - 1), 8 * page)) {
        const row = add(rows, "div", "", "user-row")
        const identity = add(row, "div", "", "identity")
        add(identity, "span", (user.first_name.charAt(0) + user.last_name.charAt(0)).toUpperCase(), "initials")
        const person = add(identity, "span", full(user))
        if (own(user)) add(person, "small", t("Il tuo account", "Your account"))
        add(row, "span", user.email)
        add(row, "span", labels[user.role])
        const manage = button(row, t("Gestisci", "Manage"), () => {
            if (own(user)) show("self")
            else if (head(user) || (user.role === "admin" && !head(me))) dialog(user, true)
            else edit(user)
        })
        manage.setAttribute("aria-label", manage.textContent + " " + full(user))
    }
    get("page").parentElement.hidden = pages <= 1
    get("page").textContent = filtered.length + t(" risultati, pagina ", " results, page ") + page + " / " + pages
    get("prev").disabled = page === 1
    get("next").disabled = page >= pages
}

function formFor(parent, submit) {
    const form = add(parent, "form")
    form.onsubmit = async event => {
        event.preventDefault()
        if (form.inert) return
        const data = Object.fromEntries(new FormData(form))
        form.inert = true
        const box = form.querySelector('[role="alert"]') || add(form, "div")
        box.setAttribute("role", "alert")
        notify("", "error", box)
        notify()
        try {
            await submit(data)
        } catch (error) {
            if (error.status === 401) location.reload()
            const issues = Object.values(error.data?.errors || {}).flat().map(item => item.message)
            const reason = error.status === 403 && data.password ? t("Password attuale errata.", "Incorrect current password.")
                : error.message === "email_unavailable" ? t("Email già utilizzata.", "Email already in use.")
                : t("Operazione non riuscita. Aggiorna la pagina e riprova.", "Unable to complete this action. Refresh and retry.")
            notify(issues.join(" ") || reason, "error", box)
        } finally {
            form.inert = false
        }
    }
    return form
}

function field(parent, key, title, type = "text", value = "") {
    const field = add(parent, "div", "", "field")
    const label = add(field, "label", title)
    const input = add(field, "input")
    input.type = type
    input.name = input.id = label.htmlFor = key
    input.value = value
    input.required = true
    if (type === "text") input.maxLength = 150
    if (type === "password") {
        input.autocomplete = ["old_password", "password"].includes(key) ? "current-password" : "new-password"
        field.classList.add("secret")
        const toggle = button(field, "", () => {
            input.type = input.type === "password" ? "text" : "password"
            toggle.setAttribute("aria-pressed", input.type === "text")
        })
        toggle.setAttribute("aria-label", t("Mostra ", "Show ") + title.toLowerCase())
        toggle.setAttribute("aria-pressed", false)
        toggle.innerHTML = '<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="M2 12Q12 -3 22 12Q12 27 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>'
    }
    return input
}

function personal(form, user) {
    const pair = add(form, "div", "", "names")
    field(pair, "first_name", t("Nome", "First name"), "text", user?.first_name)
    field(pair, "last_name", t("Cognome", "Last name"), "text", user?.last_name)
    field(form, "email", "Email", "email", user?.email).disabled = Boolean(user)
}

function credentials(form, prefix) {
    field(form, prefix + "password1", t("Nuova password", "New password"), "password")
    field(form, prefix + "password2", t("Conferma password", "Confirm password"), "password")
    add(form, "small", t("Usa almeno 8 caratteri. Evita password comuni o simili ai dati personali.", "Use at least 8 characters. Avoid common passwords or personal details."))
}

function create() {
    show("staff")
    layout(t("Nuovo amministratore", "New administrator"))
    const panel = add(editor, "div", "", "creation")
    const form = formFor(panel, async data => {
        const { user } = await request(config.list, { method: "POST", data })
        roles.value = search.value = ""
        update([...users, user])
        show("staff")
        notify(t("Account creato per ", "Account created for ") + full(user) + ".")
    })
    personal(form)
    const select = add(add(form, "label", t("Ruolo", "Role"), "field"), "select")
    select.name = "role"
    select.add(new Option("Admin", "admin"))
    if (head(me)) select.add(new Option("Head Admin", "head_admin"))
    credentials(form, "")
    const actions = add(form, "div", "", "actions")
    button(actions, cancel, () => show("staff"), "btn outline")
    add(actions, "button", t("Crea account", "Create account"), "btn")
    const permissions = add(panel, "aside")
    select.onchange = () => {
        permissions.replaceChildren()
        add(permissions, "h2", t("Permessi ", "Permissions / ") + labels[select.value])
        const items = [
            t("Gestire mostre, turni e prenotazioni", "Manage exhibitions, slots and bookings"),
            t("Registrare ingressi, uscite e pagamenti", "Record entries, exits and payments"),
            t("Creare Admin e gestire visitatori", "Create Admins and manage visitors"),
            t("Creare Head Admin e gestire Admin", "Create Head Admins and manage Admins"),
            t("Annullare mostre pubblicate", "Cancel published exhibitions"),
            t("Consultare l’analisi economica", "Access financial analysis"),
            t("Gestire altri Head Admin", "Manage other Head Admins")
        ]
        items.forEach((text, i) => {
            const row = add(permissions, "div", "", "permission")
            const allowed = i < 3 || (i < 6 && select.value === "head_admin")
            if (allowed) add(row, "span", "✓")
            else row.append(document.querySelector("#protection svg").cloneNode(true))
            row.setAttribute("aria-label", allowed ? t("Consentito", "Allowed") : t("Non consentito", "Restricted"))
            row.append(text)
        })
    }
    select.onchange()
}

function block(title, description) {
    const panel = add(editor, "div", "", "edit-block")
    const intro = add(panel, "div")
    add(intro, "h2", title)
    if (description) add(intro, "p", description)
    return panel
}

function edit(user) {
    const self = own(user)
    if (!self) layout(full(user), user)
    const intro = (self ? t("Accedi come ", "Signed in as ") + labels[user.role] + ". " : "") +
        t("L’email di accesso non può essere modificata.", "Your sign-in email cannot be changed.")
    const details = formFor(block(t("Dati personali", "Personal details"), intro), async data => {
        const result = await request(self ? config.profile : url(user), { method: "PATCH", data })
        Object.assign(user, result.user)
        if (!self) heading.textContent = full(user)
        notify(t("Dati personali aggiornati.", "Personal details updated."))
    })
    personal(details, user)
    add(details, "button", t("Salva modifiche", "Save changes"), "btn")
    const password = formFor(block(self ? t("Modifica password", "Change password") : t("Imposta nuova password", "Set new password"),
        self ? "" : t("L’utente dovrà accedere di nuovo con la nuova password.", "The user must sign in again with the new password.")), async data => {
        await request(self ? config.password : url(user), { method: self ? "POST" : "PATCH", data })
        password.reset()
        notify(t("Password aggiornata.", "Password updated."))
    })
    if (self) field(password, "old_password", t("Password attuale", "Current password"), "password")
    credentials(password, "new_")
    add(password, "button", t("Aggiorna password", "Update password"), "btn outline")
    const deletion = block(t("Elimina account", "Delete account"), self ? t("Perderai l’accesso all’area amministrativa.", "You will lose staff access.") : "")
    button(deletion, self ? t("Elimina il mio account", "Delete my account") : t("Elimina account", "Delete account"), () => dialog(user), "remove")
}

function dialog(user, protectedAccount = false) {
    body.replaceChildren()
    const self = own(user)
    get("modal-title").textContent = protectedAccount ? t("Account protetto", "Protected account") : t("Eliminare questo account?", "Delete this account?")
    add(body, "p", full(user) + " / " + labels[user.role] + "\n" + user.email)
    if (protectedAccount) {
        add(body, "p", head(user) ? get("protection").textContent : t("Solo un Head Admin può gestire un altro Admin.", "Only a Head Admin can manage another Admin."))
        button(body, t("Chiudi", "Close"), () => modal.close(), "btn outline")
    } else {
        add(body, "p", user.role === "visitor" ? t("Le prenotazioni future saranno annullate e i posti torneranno disponibili. Le notifiche saranno eliminate. I movimenti resteranno nello storico senza collegamento al profilo.", "Future bookings will be cancelled and seats released. Notifications will be deleted. Recorded movements will be detached from this profile.")
            : self ? t("La sessione terminerà e perderai l’accesso.", "Your session will end and you will lose access.")
            : t("Questa persona perderà l’accesso all’area amministrativa.", "This person will lose staff access."))
        if (self && head(user) && users.filter(head).length === 1) {
            add(body, "p", t("Sei l’ultimo Head Admin. Per crearne un altro servirà il comando Django createsuperuser.", "You are the last Head Admin. Use Django createsuperuser to create another one."), "alert warning")
        }
        const form = formFor(body, async data => {
            if (self) {
                await request(config.delete, { method: "POST", data })
                location.replace(config.home)
                return
            }
            await request(url(user), { method: "DELETE" })
            modal.close()
            update(users.filter(item => item !== user))
            show(section)
            notify(t("Account eliminato.", "Account deleted."))
        })
        if (self) field(form, "password", t("Password attuale", "Current password"), "password")
        const actions = add(form, "div", "", "actions")
        button(actions, cancel, () => modal.close(), "btn outline")
        add(actions, "button", t("Elimina account", "Delete account"), "btn danger")
    }
    modal.showModal()
}
modal.oncancel = event => {
    if (body.querySelector("form")?.inert) event.preventDefault()
}
modal.onclose = () => body.replaceChildren()

function update(items) {
    users = items.sort((a, b) => a.last_name.localeCompare(b.last_name) || a.first_name.localeCompare(b.first_name))
    me = users.find(own)
    const visitors = users.filter(user => user.role === "visitor").length
    document.querySelector("#visitors span").textContent = visitors
    document.querySelector("#staff span").textContent = users.length - visitors
}

try {
    update((await request(config.list)).users)
    get("create").disabled = false
    get("create").onclick = create
    for (const tab of get("sections").children) tab.onclick = () => show(tab.id)
    search.oninput = roles.onchange = () => { page = 1; list() }
    get("next").onclick = () => { page++; list() }
    get("prev").onclick = () => { page--; list() }
    show("staff")
} catch (error) {
    if (error.status === 401) location.reload()
    notify(t("Impossibile caricare gli utenti. Aggiorna la pagina.", "Could not load users. Refresh the page."), "error")
}
