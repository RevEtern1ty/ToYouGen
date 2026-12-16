// Resolve context-sensitive help for the active form field.
import { t } from "./i18n.js";

function defineField(
  id,
  category,
  level,
  privacyImpact,
  restartRequired,
  defaultBehavior,
) {
  return Object.freeze({
    id,
    translationKey: `field_help.${id}`,
    labelKey: `field_help.${id}.label`,
    shortDescriptionKey: `field_help.${id}.short`,
    detailedExplanationKey: `field_help.${id}.detail`,
    category,
    level,
    privacyImpact,
    restartRequired,
    defaultBehaviorKey: `field_help.default.${defaultBehavior}`,
  });
}

export const FIELD_HELP = Object.freeze({
  text_provider: defineField("text_provider", "text", "basic", "conditional", false, "mock"),
  model: defineField("model", "text", "basic", "conditional", false, "provider"),
  endpoint: defineField("endpoint", "text", "advanced", "high", false, "local"),
  timeout: defineField("timeout", "text", "advanced", "none", false, "thirty_seconds"),
  retry_count: defineField("retry_count", "text", "advanced", "cost", false, "three"),
  default_language: defineField("default_language", "defaults", "basic", "none", false, "russian"),
  channel_style: defineField("channel_style", "defaults", "basic", "none", false, "documentary"),
  default_duration: defineField("default_duration", "defaults", "basic", "none", false, "eight_minutes"),
  text_api_key: defineField("text_api_key", "text", "basic", "secret", false, "empty"),
  application_port: defineField("application_port", "engine", "advanced", "local", true, "port"),
  ffmpeg_path: defineField("ffmpeg_path", "video", "advanced", "none", true, "auto"),
  ffprobe_path: defineField("ffprobe_path", "video", "advanced", "none", true, "auto"),
  asset_size_limit: defineField("asset_size_limit", "media", "advanced", "none", false, "asset_limit"),
  tts_provider: defineField("tts_provider", "narration", "basic", "conditional", false, "not_configured"),
  tts_model: defineField("tts_model", "narration", "advanced", "conditional", false, "provider"),
  tts_voice: defineField("tts_voice", "narration", "basic", "none", false, "provider"),
  tts_endpoint: defineField("tts_endpoint", "narration", "advanced", "high", false, "empty"),
  tts_timeout: defineField("tts_timeout", "narration", "advanced", "none", false, "sixty_seconds"),
  tts_api_key: defineField("tts_api_key", "narration", "advanced", "secret", false, "empty"),
  provider_qualification: defineField("provider_qualification", "providers", "basic", "cost", false, "not_tested"),
  pricing_information: defineField("pricing_information", "providers", "advanced", "cost", false, "estimate"),
  data_dir: defineField("data_dir", "storage", "privacy", "local_files", true, "managed"),
  output_dir: defineField("output_dir", "storage", "privacy", "local_files", true, "managed"),
  export_dir: defineField("export_dir", "storage", "privacy", "local_files", true, "managed"),
  backup_dir: defineField("backup_dir", "storage", "privacy", "local_files", true, "managed"),
});

export function getFieldHelp(id) {
  return FIELD_HELP[id] || null;
}

export function renderFieldHelp(id, { detailed = false } = {}) {
  const field = getFieldHelp(id);
  if (!field) return "";
  const bodyKey = detailed
    ? field.detailedExplanationKey
    : field.shortDescriptionKey;
  const restart = field.restartRequired
    ? `<span>${escapeHtml(t("field_help.restart_required"))}</span>`
    : "";
  return `
    <details class="field-help">
      <summary aria-label="${escapeHtml(t("field_help.open", { field: t(field.labelKey) }))}">ⓘ <span>${escapeHtml(t("field_help.whats_this"))}</span></summary>
      <div>
        <p>${escapeHtml(t(bodyKey))}</p>
        ${detailed ? `<p class="muted">${escapeHtml(t(field.defaultBehaviorKey))}</p>${restart}` : ""}
      </div>
    </details>`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
