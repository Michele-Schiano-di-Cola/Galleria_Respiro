export class ApiError extends Error {
    constructor(status, data) {
        super(data?.error || String(status))
        this.status = status
        this.data = data
    }
}

export async function request(url, { method = "GET", data, signal } = {}) {
    const headers = new Headers({ Accept: "application/json" })
    method = method.toUpperCase()
    if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
        const token = document.querySelector('input[name="csrfmiddlewaretoken"]')?.value
        if (!token) throw new Error("Missing CSRF token")
        headers.set("X-CSRFToken", token)
    }
    const json = data !== undefined && !(data instanceof FormData)
    if (json) headers.set("Content-Type", "application/json")
    const response = await fetch(url, {
        method, headers, signal, mode: "same-origin", credentials: "same-origin",
        body: json ? JSON.stringify(data) : data
    })
    const result = response.status !== 204 && response.headers.get("content-type")?.includes("application/json")
        ? await response.json() : null
    if (!response.ok) throw new ApiError(response.status, result)
    return result
}
