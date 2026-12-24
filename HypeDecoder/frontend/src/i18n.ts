import messages from "./messages.json";

export const languages = ["en", "ru", "kk"] as const;
export type Language = (typeof languages)[number];
const names = { en: "English", ru: "Русский", kk: "Қазақша" };
export function languageName(code: Language) {
  return names[code];
}
const stored = localStorage.getItem("hype.language");
export let language: Language =
  languages.find((code) => code === stored) ?? "en";
export let locale: string;

export function t(key: string, params: Record<string, string | number> = {}) {
  const entry = Object.hasOwn(messages, key)
    ? messages[key as keyof typeof messages]
    : undefined;
  const text =
    entry && language !== "en" ? entry[language === "ru" ? 0 : 1] : key;
  return text.replace(/\{(\w+)\}/g, (token: string, name: string) =>
    String(params[name] ?? token),
  );
}
export function setLanguage(code: Language) {
  language = code;
  locale = { en: "en-US", ru: "ru-RU", kk: "kk-KZ" }[code];
  document.documentElement.lang = code;
  document.title = t("Dashboard") + " · HypeDecoder";
}
setLanguage(language);
export function money(value: number) {
  return value.toLocaleString(locale, {
    style: "currency",
    currency: "USD",
    currencyDisplay: "narrowSymbol",
  });
}
export function decimal(value: number, digits: number) {
  return value.toLocaleString(locale, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}
export function displayName(text: string) {
  return text === "Unbranded" || text === "Custom product" ? t(text) : text;
}
