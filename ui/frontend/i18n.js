// Select the interface language and format localized messages.
const SUPPORTED_LOCALES = Object.freeze(["en", "ru"]);
const DEFAULT_LOCALE = "en";
const STORAGE_KEY = "toyougen.locale";
const catalogs = new Map();
let activeLocale = DEFAULT_LOCALE;

export async function initI18n() {
  await Promise.all(SUPPORTED_LOCALES.map(loadCatalog));
  const saved = localStorage.getItem(STORAGE_KEY);
  const browserLocale = navigator.language?.toLowerCase().startsWith("ru")
    ? "ru"
    : DEFAULT_LOCALE;
  activeLocale = SUPPORTED_LOCALES.includes(saved) ? saved : browserLocale;
  document.documentElement.lang = activeLocale;
  applyStaticTranslations(document);
  return activeLocale;
}

export async function setLocale(locale) {
  const normalized = SUPPORTED_LOCALES.includes(locale) ? locale : DEFAULT_LOCALE;
  await loadCatalog(normalized);
  activeLocale = normalized;
  localStorage.setItem(STORAGE_KEY, normalized);
  document.documentElement.lang = normalized;
  applyStaticTranslations(document);
  document.dispatchEvent(new CustomEvent("toyougen:locale-changed", {
    detail: { locale: normalized },
  }));
}

export function getLocale() {
  return activeLocale;
}

export function t(key, params = {}, locale = activeLocale) {
  const fallback = catalogs.get(DEFAULT_LOCALE) || {};
  const selected = catalogs.get(locale) || fallback;
  const template = selected[key] ?? fallback[key];
  if (template === undefined) return `⟦${key}⟧`;
  return String(template).replace(/\{([a-zA-Z0-9_]+)\}/g, (_match, name) => (
    Object.hasOwn(params, name) ? String(params[name]) : `{${name}}`
  ));
}

export function translateStatus(value) {
  const normalized = String(value || "not_started").toLowerCase();
  const aliases = {
    needs_action: "blocked",
    not_generated: "not_started",
    generated: "generated",
    ready_with_warnings: "blocked",
    invalid: "failed",
    valid: "valid",
    default: "default",
  };
  return t(`status.${aliases[normalized] || normalized}`);
}

export function formatLocalizedDate(value, options = {}) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(activeLocale === "ru" ? "ru-RU" : "en-US", {
    dateStyle: "medium",
    timeStyle: options.withTime === false ? undefined : "short",
  }).format(date);
}

export function applyStaticTranslations(root = document) {
  translateAttribute(root, "[data-i18n]", "data-i18n", "textContent");
  translateAttribute(root, "[data-i18n-title]", "data-i18n-title", "title");
  translateAttribute(
    root,
    "[data-i18n-aria-label]",
    "data-i18n-aria-label",
    "aria-label",
  );
  translateAttribute(
    root,
    "[data-i18n-placeholder]",
    "data-i18n-placeholder",
    "placeholder",
  );
  root.querySelectorAll?.("[data-locale]").forEach((node) => {
    const selected = node.dataset.locale === activeLocale;
    node.classList.toggle("active", selected);
    node.setAttribute("aria-pressed", String(selected));
  });
}

export function supportedLocales() {
  return [...SUPPORTED_LOCALES];
}

async function loadCatalog(locale) {
  if (catalogs.has(locale)) return catalogs.get(locale);
  const response = await fetch(`/frontend/i18n/${locale}.json`, {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new Error(`Could not load locale: ${locale}`);
  const catalog = await response.json();
  catalogs.set(locale, Object.freeze(catalog));
  return catalog;
}

function translateAttribute(root, selector, keyAttribute, target) {
  root.querySelectorAll?.(selector).forEach((node) => {
    const value = t(node.getAttribute(keyAttribute));
    if (target === "textContent") node.textContent = value;
    else node.setAttribute(target, value);
  });
}
