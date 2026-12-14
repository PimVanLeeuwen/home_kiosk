/** Leaving the hub for another site's sign-in page; an object so tests can watch it. */
export const browser = { go: (url: string) => window.location.assign(url) }
