/** «until 15 May» → «Until 15 May»: a line of its own begins with a capital. */
export const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
