package com.example.aicompanion;

import java.io.IOException;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.ArrayList;
import java.util.List;
import net.fabricmc.loader.api.FabricLoader;

/**
 * Runtime configuration for the AI companion.
 *
 * Defaults come from the MCPort spec. The API key is never hardcoded: it is
 * read from config/aicompanion.properties (created empty on first launch) and
 * can be changed in-game with /ai config set api_keys &lt;key1,key2,key3,key4&gt; or /ai config set api_key &lt;key&gt; (backward compatibility).
 */
public final class AiCompanionConfig {
    public static final String FILE_NAME = "aicompanion.properties";
    private static final String HEADER = "# AicompanionInitializer configuration (AI companion)\n"
            + "# Edit values and run /ai config reload, or use /ai config set <key> <value>.\n"
            + "# Keep this file private: it may contain your API key.\n\n";

    public static boolean enabled = true;
    public static String api_url = "https://api.openai.com/v1";
    // Multiple API keys for Gemini failover support
// Format in config file: api_keys=key1,key2,key3,key4 (comma-separated, up to 4 keys)
// Currently active key index (cycles on failure)
public static int currentKeyIndex = 0;
// Failure count with current key (switch after MAX_FAILURES_BEFORE_SWITCH)
public static int failureCount = 0;
// Switch after this many failures (user requested: 2 failures = switch)
public static final int MAX_FAILURES_BEFORE_SWITCH = 2;
// API keys array (loaded from config file on startup, max 4 keys)
public static String[] api_keys = new String[4];
    public static String model = "gpt-4o-mini";
    public static String trigger = "@ai";
    public static String companion_name = "Companion";
    public static String extra_instructions = "";
    public static int request_timeout_seconds = 45;
    // Rate limit configuration for Gemini API
    public static boolean enable_hunger = false;
    public static boolean auto_eat = false;
    public static boolean eat_golden_foods = false;
    public static boolean emote_on_task_complete = false;
    public static boolean regen_when_satiated = false;
    public static int rpm_limit = 15;        // Requests per minute (default: 15)
    public static int tpm_limit = 250000;        // Tokens per million (default: 250000)
    public static int rpd_limit = 500;        // Requests per day (default: 500)
    public static int qps_limit = 1000;        // Queries per second (default: 1000)
    public static int action_radius = 16;
    public static int max_tool_rounds = 8;
    public static int max_history_turns = 6;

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
        api_url = "https://api.openai.com/v1";
        // Initialize 4 API keys for failover support
        api_keys = new String[4];
        currentKeyIndex = 0;
        failureCount = 0;
        model = "gpt-4o-mini";
        trigger = "@ai";
        companion_name = "Companion";
        extra_instructions = "";
        request_timeout_seconds = 45;
        enable_hunger = false;
        auto_eat = false;
        eat_golden_foods = false;
        emote_on_task_complete = false;
        regen_when_satiated = false;
        action_radius = 16;
        max_tool_rounds = 8;
        max_history_turns = 6;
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
                case "api_url": {
                    String value = unescape(rawValue).trim();
                    if (!isValidUrl(value)) {
                        LAST_ERRORS.add("Line " + lineNo + ": invalid URL for 'api_url'");
                    } else {
                        api_url = value;
                    }
                    break;
                }
                case "api_key": {
                    String value = unescape(rawValue).trim();
                    if (!isValidApiKey(value)) {
                        LAST_ERRORS.add("Line " + lineNo + ": invalid value for 'api_key'");
                    } else {
                        api_keys[0] = value;
                        currentKeyIndex = 0;
                        failureCount = 0;
                    }
                    break;
                }
                case "api_keys": {
                    String value = rawValue.trim();
                    // Parse comma-separated keys, max 4
                    String[] keys = value.split(",");
                    for (int i = 0; i < keys.length && i < api_keys.length; i++) {
                        api_keys[i] = keys[i].trim(); // set new value
                    }
                    // Start with first key if any keys provided
                    if (api_keys.length > 0 && keys.length > 0) {
                        currentKeyIndex = 0;
                        failureCount = 0;
                    }
                    break;
                }
                case "enable_hunger":
                case "auto_eat":
                case "eat_golden_foods":
                case "emote_on_task_complete":
                case "regen_when_satiated": {
                    Boolean parsed = parseBool(rawValue);
                    if (parsed == null) {
                        LAST_ERRORS.add("Line " + lineNo + ": invalid boolean for '" + key + "'");
                    } else {
                        setBooleanFlag(key, parsed);
                    }
                    break;
                }
                case "model": {
                    String value = unescape(rawValue).trim();
                    if (value.isEmpty() || value.length() > 128) {
                        LAST_ERRORS.add("Line " + lineNo + ": 'model' must be 1-128 characters");
                    } else {
                        model = value;
                    }
                    break;
                }
                case "trigger": {
                    String value = unescape(rawValue);
                    if (!isValidTrigger(value)) {
                        LAST_ERRORS.add("Line " + lineNo + ": 'trigger' must be 1-16 characters without whitespace");
                    } else {
                        trigger = value;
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
                case "extra_instructions": {
                    String value = unescape(rawValue);
                    if (value.length() > 2000) {
                        LAST_ERRORS.add("Line " + lineNo + ": 'extra_instructions' must be at most 2000 characters");
                    } else {
                        extra_instructions = value;
                    }
                    break;
                }
                case "request_timeout_seconds": {
                    Integer parsed = parseIntInRange(rawValue, 5, 180);
                    if (parsed == null) {
                        LAST_ERRORS.add("Line " + lineNo + ": 'request_timeout_seconds' must be an integer in 5..180");
                    } else {
                        request_timeout_seconds = parsed;
                    }
                    break;
                }
                case "rpm_limit": {
                    Integer parsed = parseIntInRange(rawValue, 1, 100);
                    if (parsed == null) {
                        LAST_ERRORS.add("Line " + lineNo + ": 'rpm_limit' must be an integer in 1..100");
                    } else {
                        rpm_limit = parsed;
                    }
                    break;
                }
                case "tpm_limit": {
                    Integer parsed = parseIntInRange(rawValue, 1000, 1000000);
                    if (parsed == null) {
                        LAST_ERRORS.add("Line " + lineNo + ": 'tpm_limit' must be an integer in 1000..1000000");
                    } else {
                        tpm_limit = parsed;
                    }
                    break;
                }
                case "rpd_limit": {
                    Integer parsed = parseIntInRange(rawValue, 1, 10000);
                    if (parsed == null) {
                        LAST_ERRORS.add("Line " + lineNo + ": 'rpd_limit' must be an integer in 1..10000");
                    } else {
                        rpd_limit = parsed;
                    }
                    break;
                }
                case "qps_limit": {
                    Integer parsed = parseIntInRange(rawValue, 10, 5000);
                    if (parsed == null) {
                        LAST_ERRORS.add("Line " + lineNo + ": 'qps_limit' must be an integer in 10..5000");
                    } else {
                        qps_limit = parsed;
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
                case "max_tool_rounds": {
                    Integer parsed = parseIntInRange(rawValue, 1, 20);
                    if (parsed == null) {
                        LAST_ERRORS.add("Line " + lineNo + ": 'max_tool_rounds' must be an integer in 1..20");
                    } else {
                        max_tool_rounds = parsed;
                    }
                    break;
                }
                case "max_history_turns": {
                    Integer parsed = parseIntInRange(rawValue, 0, 20);
                    if (parsed == null) {
                        LAST_ERRORS.add("Line " + lineNo + ": 'max_history_turns' must be an integer in 0..20");
                    } else {
                        max_history_turns = parsed;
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
        sb.append("# Enable or disable AI replies (true/false)\n");
        sb.append("enabled=").append(enabled).append("\n\n");
        sb.append("# OpenAI-compatible API base URL, or a full .../chat/completions URL\n");
        sb.append("api_url=").append(escape(api_url)).append("\n\n");
        sb.append("# API keys sent as 'Authorization: Bearer <key>' (comma-separated, up to 4; leave empty for local servers)\n");
        sb.append("api_keys=").append(escape(joinApiKeys())).append("\n\n");
        sb.append("# Model name understood by your provider\n");
        sb.append("model=").append(escape(model)).append("\n\n");
        sb.append("# Chat prefix that wakes the companion, e.g. @ai\n");
        sb.append("trigger=").append(escape(trigger)).append("\n\n");
        sb.append("# Display name used in chat and as the entity name\n");
        sb.append("companion_name=").append(escape(companion_name)).append("\n\n");
        sb.append("# Optional extra instructions appended to the system prompt\n");
        sb.append("extra_instructions=").append(escape(extra_instructions)).append("\n\n");
        sb.append("# HTTP request timeout in seconds (5..180)\n");
        sb.append("request_timeout_seconds=").append(request_timeout_seconds).append("\n\n");
        sb.append("# Search radius in blocks for logs, blocks, mobs and dropped items (4..32)\n");
        sb.append("action_radius=").append(action_radius).append("\n\n");
        sb.append("# Maximum model round-trips per player request (1..20)\n");
        sb.append("max_tool_rounds=").append(max_tool_rounds).append("\n\n");
        sb.append("# Number of previous conversation turns kept in memory (0..20)\n");
        sb.append("max_history_turns=").append(max_history_turns).append("\n\n");
        sb.append("# Rate limits for the API provider\n");
        sb.append("rpm_limit=").append(rpm_limit).append("\n");
        sb.append("tpm_limit=").append(tpm_limit).append("\n");
        sb.append("rpd_limit=").append(rpd_limit).append("\n");
        sb.append("qps_limit=").append(qps_limit).append("\n\n");
        sb.append("# Optional play features (off by default)\n");
        sb.append("enable_hunger=").append(enable_hunger).append("\n");
        sb.append("auto_eat=").append(auto_eat).append("\n");
        sb.append("eat_golden_foods=").append(eat_golden_foods).append("\n");
        sb.append("emote_on_task_complete=").append(emote_on_task_complete).append("\n");
        sb.append("regen_when_satiated=").append(regen_when_satiated).append("\n");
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

    /**
     * Validate and set one setting, then persist the file. Never logs secret
     * values (in particular api_key).
     */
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
            case "api_url": {
                String value = raw.trim();
                if (!isValidUrl(value)) {
                    return false;
                }
                api_url = value;
                return save();
            }
            case "api_keys": {
                // Support comma-separated keys: api_keys=key1,key2,key3,key4
                String value = raw.trim();
                // Parse up to 4 keys
                String[] keys = value.split(",");
                for (int i = 0; i < keys.length && i < api_keys.length; i++) {
                    api_keys[i] = keys[i].trim();
                }
                // Start with first key if any keys provided
                if (api_keys.length > 0 && keys.length > 0) {
                    currentKeyIndex = 0;
                    failureCount = 0;
                }
                return save();
            }
            case "api_key": { // Backward compatibility - set the first key
                String value = raw.trim();
                if (!isValidApiKey(value)) {
                    return false;
                }
                api_keys[0] = value;
                currentKeyIndex = 0;
                failureCount = 0;
                return save();
            }
            case "enable_hunger":
            case "auto_eat":
            case "eat_golden_foods":
            case "emote_on_task_complete":
            case "regen_when_satiated": {
                Boolean parsed = parseBool(raw);
                if (parsed == null) {
                    return false;
                }
                setBooleanFlag(key, parsed);
                return save();
            }
            case "model": {
                String value = raw.trim();
                if (value.isEmpty() || value.length() > 128) {
                    return false;
                }
                model = value;
                return save();
            }
            case "trigger": {
                if (!isValidTrigger(raw)) {
                    return false;
                }
                trigger = raw;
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
            case "extra_instructions": {
                if (raw.length() > 2000) {
                    return false;
                }
                extra_instructions = raw;
                return save();
            }
            case "request_timeout_seconds": {
                Integer parsed = parseIntInRange(raw, 5, 180);
                if (parsed == null) {
                    return false;
                }
                request_timeout_seconds = parsed;
                return save();
            }
            case "rpm_limit": {
                Integer parsed = parseIntInRange(raw, 1, 100);
                if (parsed == null) {
                    return false;
                }
                rpm_limit = parsed;
                return save();
            }
            case "tpm_limit": {
                Integer parsed = parseIntInRange(raw, 1000, 1000000);
                if (parsed == null) {
                    return false;
                }
                tpm_limit = parsed;
                return save();
            }
            case "rpd_limit": {
                Integer parsed = parseIntInRange(raw, 1, 10000);
                if (parsed == null) {
                    return false;
                }
                rpd_limit = parsed;
                return save();
            }
            case "qps_limit": {
                Integer parsed = parseIntInRange(raw, 10, 5000);
                if (parsed == null) {
                    return false;
                }
                qps_limit = parsed;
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
            case "max_tool_rounds": {
                Integer parsed = parseIntInRange(raw, 1, 20);
                if (parsed == null) {
                    return false;
                }
                max_tool_rounds = parsed;
                return save();
            }
            case "max_history_turns": {
                Integer parsed = parseIntInRange(raw, 0, 20);
                if (parsed == null) {
                    return false;
                }
                max_history_turns = parsed;
                return save();
            }
            default:
                return false;
        }
    }

    /** Human-readable config summary with the API key masked. */
    public static String describe() {
        int configured = 0;
        for (String k : api_keys) {
            if (k != null && !k.isEmpty()) configured++;
        }
        boolean currentSet = api_keys[currentKeyIndex] != null && !api_keys[currentKeyIndex].isEmpty();
        String keyInfo = "api_keys=" + configured + "/" + api_keys.length
                + " current=" + (currentKeyIndex + 1) + "/" + api_keys.length
                + " key=" + (currentSet ? "(set)" : "(not set)") + "\n";
        String rateInfo = "rpm_limit=" + rpm_limit + "\ntpm_limit=" + tpm_limit + "\nrpd_limit=" + rpd_limit + "\nqps_limit=" + qps_limit + "\n";
        return "enabled=" + enabled + "\n"
                + "api_url=" + api_url + "\n"
                + keyInfo
                + "model=" + model + "\n"
                + "trigger=" + trigger + "\n"
                + "companion_name=" + companion_name + "\n"
                + "request_timeout_seconds=" + request_timeout_seconds + "\n"
                + "action_radius=" + action_radius + "\n"
                + "max_tool_rounds=" + max_tool_rounds + "\n"
                + "max_history_turns=" + max_history_turns + "\n"
                + rateInfo;
    }

    public static boolean isValidUrl(String value) {
        if (value == null) {
            return false;
        }
        String trimmed = value.trim();
        if (trimmed.isEmpty() || trimmed.length() > 2048) {
            return false;
        }
        try {
            URI uri = URI.create(trimmed);
            String scheme = uri.getScheme();
            return uri.getHost() != null
                    && ("https".equalsIgnoreCase(scheme) || "http".equalsIgnoreCase(scheme));
        } catch (IllegalArgumentException e) {
            return false;
        }
    }

    /** API keys are optional (local servers) but must be printable ASCII without whitespace. */
    private static boolean isValidApiKey(String value) {
        if (value == null || value.length() > 512) {
            return false;
        }
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            if (c < 33 || c > 126) {
                return false;
            }
        }
        return true;
    }

    private static boolean isValidTrigger(String value) {
        if (value == null || value.isEmpty() || value.length() > 16) {
            return false;
        }
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            if (Character.isWhitespace(c) || c < 32) {
                return false;
            }
        }
        return true;
    }

    private static String joinApiKeys() {
        StringBuilder sb = new StringBuilder();
        for (String key : api_keys) {
            if (key == null || key.isEmpty()) {
                continue;
            }
            if (sb.length() > 0) {
                sb.append(',');
            }
            sb.append(key);
        }
        return sb.toString();
    }

    private static void setBooleanFlag(String key, boolean value) {
        switch (key) {
            case "enable_hunger" -> enable_hunger = value;
            case "auto_eat" -> auto_eat = value;
            case "eat_golden_foods" -> eat_golden_foods = value;
            case "emote_on_task_complete" -> emote_on_task_complete = value;
            case "regen_when_satiated" -> regen_when_satiated = value;
            default -> { }
        }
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

    /** Current API key, or the first non-empty key, or "" when none is set. */
    public static String activeApiKey() {
        if (currentKeyIndex >= 0 && currentKeyIndex < api_keys.length) {
            String key = api_keys[currentKeyIndex];
            if (key != null && !key.isEmpty()) {
                return key;
            }
        }
        for (String key : api_keys) {
            if (key != null && !key.isEmpty()) {
                return key;
            }
        }
        return "";
    }

    /** Moves to the next non-empty key after an API error. Returns true if the key changed. */
    public static boolean rotateKey() {
        int total = api_keys.length;
        for (int step = 1; step < total; step++) {
            int next = (currentKeyIndex + step) % total;
            String key = api_keys[next];
            if (key != null && !key.isEmpty()) {
                currentKeyIndex = next;
                failureCount = 0;
                return true;
            }
        }
        return false;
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
