package com.example.aicompanion;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import net.fabricmc.loader.api.FabricLoader;

/**
 * Runtime configuration for the AI companion.
 *
 * The mod is 100% script-based: there is no API URL, no API key and no
 * network access. Everything the companion does is driven by the /ai command
 * tree (or the built-in phrase parser behind /ai ask).
 */
public final class AiCompanionConfig {
    public static final String FILE_NAME = "aicompanion.properties";
    private static final String HEADER = "# AI Companion configuration (script-based, no API key/URL needed)\n"
            + "# Edit values and run /ai config reload, or use /ai config set <key> <value>.\n\n";

    /** Keys written by older versions that talked to an AI API. Silently ignored. */
    private static final Set<String> LEGACY_KEYS = Set.of(
            "api_url", "api_key", "api_keys", "model", "trigger", "extra_instructions",
            "request_timeout_seconds", "rpm_limit", "tpm_limit", "rpd_limit", "qps_limit",
            "max_tool_rounds", "max_history_turns");

    public static boolean enabled = true;
    public static String companion_name = "Companion";
    /** Search radius in blocks for logs, blocks, mobs and dropped items (4..32). */
    public static int action_radius = 16;
    /** Automatically respawn the companion near its owner a few seconds after it dies. */
    public static boolean auto_respawn = true;
    /** Let the companion occasionally say something on its own. */
    public static boolean chatter = true;

    private static final List<String> LAST_ERRORS = new ArrayList<>();

    private AiCompanionConfig() {
    }

    public static List<String> getLastErrors() {
        return List.copyOf(LAST_ERRORS);
    }

    public static Path configPath() {
        return FabricLoader.getInstance().getConfigDir().resolve(FILE_NAME);
    }

    private static void resetDefaults() {
        enabled = true;
        companion_name = "Companion";
        action_radius = 16;
        auto_respawn = true;
        chatter = true;
    }

    public static void load() {
        LAST_ERRORS.clear();
        resetDefaults();
        Path path = configPath();
        if (!Files.exists(path)) {
            if (!save()) {
                LAST_ERRORS.add("Could not create default config file " + FILE_NAME);
            }
            return;
        }
        List<String> lines;
        try {
            lines = Files.readAllLines(path, StandardCharsets.UTF_8);
        } catch (IOException e) {
            LAST_ERRORS.add("Could not read " + FILE_NAME + ": " + e.getMessage());
            return;
        }
        int lineNo = 0;
        for (String rawLine : lines) {
            lineNo++;
            String trimmed = rawLine.trim();
            if (trimmed.isEmpty() || trimmed.startsWith("#")) {
                continue;
            }
            int eq = rawLine.indexOf('=');
            if (eq <= 0) {
                LAST_ERRORS.add("Line " + lineNo + ": expected key=value");
                continue;
            }
            String key = rawLine.substring(0, eq).trim();
            String rawValue = rawLine.substring(eq + 1);
            if (LEGACY_KEYS.contains(key)) {
                // Old API-related settings from previous versions: ignore them.
                continue;
            }
            switch (key) {
                case "enabled": {
                    Boolean parsed = parseBool(rawValue);
                    if (parsed == null) {
                        LAST_ERRORS.add("Line " + lineNo + ": invalid boolean for 'enabled'");
                    } else {
                        enabled = parsed;
                    }
                    break;
                }
                case "companion_name": {
                    String value = unescape(rawValue).trim();
                    if (value.isEmpty() || value.length() > 32) {
                        LAST_ERRORS.add("Line " + lineNo + ": 'companion_name' must be 1-32 characters");
                    } else {
                        companion_name = value;
                    }
                    break;
                }
                case "action_radius": {
                    Integer parsed = parseIntInRange(rawValue, 4, 32);
                    if (parsed == null) {
                        LAST_ERRORS.add("Line " + lineNo + ": 'action_radius' must be an integer in 4..32");
                    } else {
                        action_radius = parsed;
                    }
                    break;
                }
                case "auto_respawn": {
                    Boolean parsed = parseBool(rawValue);
                    if (parsed == null) {
                        LAST_ERRORS.add("Line " + lineNo + ": invalid boolean for 'auto_respawn'");
                    } else {
                        auto_respawn = parsed;
                    }
                    break;
                }
                case "chatter": {
                    Boolean parsed = parseBool(rawValue);
                    if (parsed == null) {
                        LAST_ERRORS.add("Line " + lineNo + ": invalid boolean for 'chatter'");
                    } else {
                        chatter = parsed;
                    }
                    break;
                }
                default:
                    LAST_ERRORS.add("Line " + lineNo + ": unknown setting '" + key + "'");
                    break;
            }
        }
        for (String error : LAST_ERRORS) {
            AicompanionInitializer.LOGGER.warn("AI companion config {}: {}", FILE_NAME, error);
        }
    }

    public static boolean reload() {
        load();
        return LAST_ERRORS.isEmpty();
    }

    public static boolean save() {
        StringBuilder sb = new StringBuilder(HEADER);
        sb.append("# Enable or disable the companion's script replies (true/false)\n");
        sb.append("enabled=").append(enabled).append("\n\n");
        sb.append("# Display name used in chat and as the entity name\n");
        sb.append("companion_name=").append(escape(companion_name)).append("\n\n");
        sb.append("# Search radius in blocks for logs, blocks, mobs and dropped items (4..32)\n");
        sb.append("action_radius=").append(action_radius).append("\n\n");
        sb.append("# Respawn near the owner automatically after dying (true/false)\n");
        sb.append("auto_respawn=").append(auto_respawn).append("\n\n");
        sb.append("# Occasional idle chatter and observations (true/false)\n");
        sb.append("chatter=").append(chatter).append("\n");
        try {
            Path path = configPath();
            Path parent = path.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            Files.writeString(path, sb.toString(), StandardCharsets.UTF_8);
            restrictPermissions(path);
            return true;
        } catch (IOException e) {
            AicompanionInitializer.LOGGER.error("Failed to save AI companion config {}: {}", FILE_NAME, e.toString());
            return false;
        }
    }

    /** Validate and set one setting, then persist the file. */
    public static boolean set(String key, String raw) {
        if (key == null || raw == null) {
            return false;
        }
        switch (key) {
            case "enabled": {
                Boolean parsed = parseBool(raw);
                if (parsed == null) {
                    return false;
                }
                enabled = parsed;
                return save();
            }
            case "companion_name": {
                String value = raw.trim();
                if (value.isEmpty() || value.length() > 32) {
                    return false;
                }
                companion_name = value;
                return save();
            }
            case "action_radius": {
                Integer parsed = parseIntInRange(raw, 4, 32);
                if (parsed == null) {
                    return false;
                }
                action_radius = parsed;
                return save();
            }
            case "auto_respawn": {
                Boolean parsed = parseBool(raw);
                if (parsed == null) {
                    return false;
                }
                auto_respawn = parsed;
                return save();
            }
            case "chatter": {
                Boolean parsed = parseBool(raw);
                if (parsed == null) {
                    return false;
                }
                chatter = parsed;
                return save();
            }
            default:
                // No API settings exist anymore; unknown keys are rejected.
                return false;
        }
    }

    /** Human-readable config summary. */
    public static String describe() {
        return "enabled=" + enabled + "\n"
                + "companion_name=" + companion_name + "\n"
                + "action_radius=" + action_radius + "\n"
                + "auto_respawn=" + auto_respawn + "\n"
                + "chatter=" + chatter + "\n"
                + "mode=script-only (no API key, no API URL)";
    }

    private static Boolean parseBool(String raw) {
        if (raw == null) {
            return null;
        }
        String value = raw.trim();
        if ("true".equals(value)) {
            return Boolean.TRUE;
        }
        if ("false".equals(value)) {
            return Boolean.FALSE;
        }
        return null;
    }

    private static Integer parseIntInRange(String raw, int min, int max) {
        if (raw == null) {
            return null;
        }
        try {
            int parsed = Integer.parseInt(raw.trim());
            if (parsed < min || parsed > max) {
                return null;
            }
            return parsed;
        } catch (NumberFormatException e) {
            return null;
        }
    }

    private static String escape(String value) {
        if (value == null) {
            return "";
        }
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            if (c == '\\') {
                sb.append("\\\\");
            } else if (c == '\n') {
                sb.append("\\n");
            } else if (c == '\r') {
                sb.append("\\r");
            } else if (c == '\t') {
                sb.append("\\t");
            } else {
                sb.append(c);
            }
        }
        return sb.toString();
    }

    private static String unescape(String value) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            if (c == '\\' && i + 1 < value.length()) {
                char next = value.charAt(++i);
                if (next == 'n') {
                    sb.append('\n');
                } else if (next == 'r') {
                    sb.append('\r');
                } else if (next == 't') {
                    sb.append('\t');
                } else if (next == '\\') {
                    sb.append('\\');
                } else {
                    sb.append('\\').append(next);
                }
            } else {
                sb.append(c);
            }
        }
        return sb.toString();
    }

    /** Best-effort owner-only permissions on POSIX filesystems. */
    private static void restrictPermissions(Path path) {
        try {
            if (Files.getFileStore(path).supportsFileAttributeView("posix")) {
                Files.setPosixFilePermissions(path, PosixFilePermissions.fromString("rw-------"));
            }
        } catch (IOException | UnsupportedOperationException | SecurityException ignored) {
            // Non-POSIX filesystems simply keep their default permissions.
        }
    }
}
