package com.example.aicompanion;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParseException;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Locale;

/**
 * Minimal OpenAI-compatible chat completions client using only the JDK HTTP
 * client and Minecraft's bundled Gson. Blocking calls are always made off the
 * server thread by AiCompanionManager. Secrets are never logged.
 */
final class AiCompanionApiClient {
    private AiCompanionApiClient() {
    }

    record Settings(String apiUrl, String apiKey, String model, int timeoutSeconds) {
        @Override
        public String toString() {
            // Never include the API key in string representations or logs.
            return "Settings[apiUrl=" + apiUrl
                    + ", apiKey=" + (apiKey == null || apiKey.isEmpty() ? "(not set)" : "(set)")
                    + ", model=" + model + ", timeoutSeconds=" + timeoutSeconds + "]";
        }
    }

    record ChatResult(JsonObject message, String error) {
        boolean ok() {
            return message != null;
        }
    }

    // Redirects are never followed so the Authorization header cannot be forwarded to another host.
    private static final HttpClient CLIENT = HttpClient.newBuilder()
            .version(HttpClient.Version.HTTP_1_1)
            .connectTimeout(Duration.ofSeconds(10))
            .followRedirects(HttpClient.Redirect.NEVER)
            .build();

    /** Accepts either a base URL (https://host/v1) or a full /chat/completions URL.
 * Also supports Gemini API format: https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent
 */
    static String endpoint(String apiUrl) {
        if (apiUrl == null || apiUrl.isBlank()) {
            throw new IllegalArgumentException("API URL is not configured");
        }
        String trimmed = apiUrl.trim();
        URI uri;
        try {
            uri = URI.create(trimmed);
        } catch (IllegalArgumentException e) {
            throw new IllegalArgumentException("API URL is not a valid URL");
        }
        String scheme = uri.getScheme();
        if (scheme == null
                || !("https".equalsIgnoreCase(scheme) || "http".equalsIgnoreCase(scheme))
                || uri.getHost() == null) {
            throw new IllegalArgumentException("API URL must be an http:// or https:// URL with a host");
        }
        String rawPath = uri.getRawPath() == null ? "" : uri.getRawPath();
        while (rawPath.endsWith("/")) {
            rawPath = rawPath.substring(0, rawPath.length() - 1);
        }
        // Gemini API: generativelanguage.googleapis.com uses :generateContent endpoint, no /chat/completions
        boolean isGemini = trimmed.contains("generativelanguage.googleapis.com");
        if (!isGemini && !rawPath.toLowerCase(Locale.ROOT).endsWith("/chat/completions")) {
            rawPath = rawPath + "/chat/completions";
        }
        StringBuilder out = new StringBuilder();
        out.append(uri.getScheme()).append("://").append(uri.getRawAuthority()).append(rawPath);
        // For Gemini, add ?key={apiKey} query parameter
        if (isGemini && uri.getRawQuery() == null) {
            out.append("?key=").append(uri.getHost()); // host won't have the key, this is just a placeholder
            // Actually, the key will be added as X-goog-api-key header in chat()
        }
        if (uri.getRawQuery() != null && !uri.getRawQuery().isEmpty()) {
            out.append('?').append(uri.getRawQuery());
        }
        return out.toString();
    }

    /** True for loopback and common LAN hosts where keyless local servers usually run. */
    static boolean isLocalEndpoint(String apiUrl) {
        try {
            URI uri = URI.create(apiUrl.trim());
            String host = uri.getHost();
            if (host == null) {
                return false;
            }
            host = host.toLowerCase(Locale.ROOT);
            if (host.startsWith("[") && host.endsWith("]")) {
                host = host.substring(1, host.length() - 1);
            }
            if (host.equals("localhost") || host.equals("127.0.0.1") || host.equals("::1") || host.endsWith(".local")) {
                return true;
            }
            if (host.startsWith("127.") || host.startsWith("10.") || host.startsWith("192.168.")) {
                return true;
            }
            if (host.startsWith("172.")) {
                String[] parts = host.split("\\.");
                if (parts.length == 4) {
                    try {
                        int second = Integer.parseInt(parts[1]);
                        return second >= 16 && second <= 31;
                    } catch (NumberFormatException ignored) {
                        return false;
                    }
                }
            }
            return false;
        } catch (RuntimeException e) {
            return false;
        }
    }

    static ChatResult chat(Settings settings, JsonArray messages, JsonArray tools) {
        String url;
        try {
            url = endpoint(settings.apiUrl());
        } catch (IllegalArgumentException e) {
            return new ChatResult(null, e.getMessage());
        }

        // Determine if using Gemini API format based on URL
        boolean isGemini = settings.apiUrl().contains("generativelanguage.googleapis.com");

        JsonObject body;
        String headerPrefix;
        String responsePath;

        if (isGemini) {
            // Gemini format: X-goog-api-key header, generateContent body
            body = new JsonObject();
            // Extract user message text from the messages array
            String userText = "";
            for (JsonElement msg : messages) {
                if (msg.isJsonObject()) {
                    JsonObject msgObj = msg.getAsJsonObject();
                    if ("user".equals(msgObj.get("role"))) {
                        JsonElement contentEl = msgObj.get("content");
                        if (contentEl != null && contentEl.isJsonPrimitive()) {
                            userText = contentEl.getAsString();
                            break;
                        }
                    }
                }
            }
            // If no user message found, use first message content
            if (userText.isEmpty() && !messages.isEmpty()) {
                JsonElement firstMsg = messages.get(0);
                if (firstMsg.isJsonObject()) {
                    JsonElement contentEl = firstMsg.getAsJsonObject().get("content");
                    if (contentEl != null && contentEl.isJsonPrimitive()) {
                        userText = contentEl.getAsString();
                    }
                }
            }
            JsonArray contents = new JsonArray();
            JsonObject contentPart = new JsonObject();
            contentPart.addProperty("text", userText);
            contents.add(contentPart);
            body.add("contents", contents);

            headerPrefix = "X-goog-api-key";
            responsePath = "candidates";
        } else {
            // OpenAI-compatible format: Bearer token, chat/completions body
            body = new JsonObject();
            body.addProperty("model", settings.model());
            body.add("messages", messages);
            if (tools != null && tools.size() > 0) {
                body.add("tools", tools);
                body.addProperty("tool_choice", "auto");
            }
            body.addProperty("stream", false);

            headerPrefix = "Authorization";
            responsePath = "choices";
        }

        HttpRequest request;
        try {
            HttpRequest.Builder builder = HttpRequest.newBuilder(URI.create(url))
                    .timeout(Duration.ofSeconds(Math.max(5, settings.timeoutSeconds())))
                    .header("Content-Type", "application/json")
                    .header("Accept", "application/json")
                    .header("User-Agent", "aicompanion-fabric/1.0");
            String apiKey = settings.apiKey();
            if (apiKey != null && !apiKey.isEmpty()) {
                if (apiKey.indexOf('\r') >= 0 || apiKey.indexOf('\n') >= 0) {
                    return new ChatResult(null, "API key contains invalid characters");
                }
                if (isGemini) {
                    builder.header(headerPrefix, apiKey);
                } else {
                    builder.header(headerPrefix, "Bearer " + apiKey);
                }
            }
            request = builder.POST(HttpRequest.BodyPublishers.ofString(body.toString(), StandardCharsets.UTF_8)).build();
        } catch (IllegalArgumentException e) {
            return new ChatResult(null, "invalid request: " + redact(truncate(String.valueOf(e.getMessage()), 240), settings.apiKey()));
        }

        HttpResponse<String> response;
        try {
            response = CLIENT.send(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
        } catch (HttpTimeoutException e) {
            return new ChatResult(null, "request timed out after " + Math.max(5, settings.timeoutSeconds()) + "s");
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return new ChatResult(null, "request was interrupted");
        } catch (IOException e) {
            String msg = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
            return new ChatResult(null, "connection failed: " + redact(truncate(msg, 240), settings.apiKey()));
        } catch (IllegalArgumentException e) {
            return new ChatResult(null, "invalid request: " + redact(truncate(String.valueOf(e.getMessage()), 240), settings.apiKey()));
        }

        int status = response.statusCode();
        String responseBody = response.body() == null ? "" : response.body();
        if (status < 200 || status >= 300) {
            String detail = extractError(responseBody);
            String message = "HTTP " + status + (detail.isEmpty() ? "" : ": " + detail);
            return new ChatResult(null, redact(truncate(message, 400), settings.apiKey()));
        }
        try {
            JsonElement rootEl = JsonParser.parseString(responseBody);
            if (!rootEl.isJsonObject()) {
                return new ChatResult(null, "AI response was not a JSON object");
            }
            JsonObject root = rootEl.getAsJsonObject();
            if (root.has("error") && !root.get("error").isJsonNull()) {
                return new ChatResult(null, redact(truncate("provider error: " + extractError(responseBody), 400), settings.apiKey()));
            }
            // Parse response based on API format
            if (isGemini) {
                // Gemini response: {"candidates": [{"content": {"parts": [{"text": "response"}]}}]}
                JsonElement candidatesEl = root.get(responsePath);
                if (candidatesEl == null || !candidatesEl.isJsonArray() || candidatesEl.getAsJsonArray().size() == 0) {
                    return new ChatResult(null, "AI response contained no candidates");
                }
                JsonElement first = candidatesEl.getAsJsonArray().get(0);
                if (!first.isJsonObject()) {
                    return new ChatResult(null, "AI response candidate was malformed");
                }
                String text = extractGeminiText(first);
                if (text != null && !text.isEmpty()) {
                    JsonObject msg = new JsonObject();
                    msg.addProperty("text", text);
                    return new ChatResult(msg, null);
                }
                return new ChatResult(null, "AI response contained no text");
            } else {
                // OpenAI-compatible response: {"choices": [{"message": {"content": "..."}}]}
                JsonElement choicesEl = root.get(responsePath);
                if (choicesEl == null || !choicesEl.isJsonArray() || choicesEl.getAsJsonArray().size() == 0) {
                    return new ChatResult(null, "AI response contained no choices");
                }
                JsonElement first = choicesEl.getAsJsonArray().get(0);
                if (!first.isJsonObject()) {
                    return new ChatResult(null, "AI response choice was malformed");
                }
                JsonElement messageEl = first.getAsJsonObject().get("message");
                if (messageEl == null || !messageEl.isJsonObject()) {
                    return new ChatResult(null, "AI response contained no assistant message");
                }
                JsonObject messageObj = messageEl.getAsJsonObject();
                JsonElement contentEl = messageObj.get("content");
                JsonArray toolCalls = messageObj.has("tool_calls") ? messageObj.getAsJsonArray("tool_calls") : null;
                
                // Build the response message preserving tool calls
                JsonObject msg = new JsonObject();
                if (contentEl != null && contentEl.isJsonPrimitive()) {
                    msg.addProperty("text", contentEl.getAsString());
                }
                if (toolCalls != null && toolCalls.size() > 0) {
                    msg.add("tool_calls", toolCalls);
                }
                if (msg.entrySet().isEmpty()) {
                    return new ChatResult(null, "AI response contained no content or tool calls");
                }
                return new ChatResult(msg, null);
            }
        } catch (JsonParseException e) {
            return new ChatResult(null, "AI returned invalid JSON");
        } catch (RuntimeException e) {
            return new ChatResult(null, "AI response could not be parsed");
        }
    }

    /** Extract text from a Gemini candidate's content.parts[0].text */
    private static String extractGeminiText(JsonElement candidate) {
        if (candidate == null || !candidate.isJsonObject()) {
            return null;
        }
        JsonObject content = null;
        try {
            content = candidate.getAsJsonObject().get("content").getAsJsonObject();
        } catch (Exception e) {
            return null;
        }
        if (content == null) {
            return null;
        }
        JsonElement parts = content.get("parts");
        if (parts == null || !parts.isJsonArray()) {
            return null;
        }
        for (JsonElement part : parts.getAsJsonArray()) {
            if (part.isJsonObject()) {
                JsonElement textEl = part.getAsJsonObject().get("text");
                if (textEl != null && textEl.isJsonPrimitive()) {
                    return textEl.getAsString();
                }
            }
        }
        return null;
    }

    /** Extracts assistant text from string or structured content parts. */
    static String extractContent(JsonObject message) {
        if (message == null) {
            return "";
        }
        JsonElement content = message.get("content");
        if (content == null || content.isJsonNull()) {
            return "";
        }
        if (content.isJsonPrimitive()) {
            return content.getAsString();
        }
        if (content.isJsonArray()) {
            StringBuilder sb = new StringBuilder();
            for (JsonElement part : content.getAsJsonArray()) {
                if (part.isJsonObject()) {
                    JsonElement text = part.getAsJsonObject().get("text");
                    if (text != null && text.isJsonPrimitive()) {
                        sb.append(text.getAsString());
                    }
                } else if (part.isJsonPrimitive()) {
                    sb.append(part.getAsString());
                }
            }
            return sb.toString();
        }
        return "";
    }

    /**
     * Text fallback for providers or models without native tool calling.
     * Accepts {"tool":"chop_tree","arguments":{"count":4}} or an equivalent
     * object using "action"/"args"/"parameters", bare or wrapped in prose.
     */
    static JsonArray parseTextToolCall(String content, int sequence) {
        if (content == null) {
            return null;
        }
        String text = content.trim();
        int start = text.indexOf('{');
        int end = text.lastIndexOf('}');
        if (start < 0 || end <= start || (end - start) > 4000) {
            return null;
        }
        String jsonPart = text.substring(start, end + 1);
        try {
            JsonElement el = JsonParser.parseString(jsonPart);
            if (!el.isJsonObject()) {
                return null;
            }
            JsonObject obj = el.getAsJsonObject();
            String name = null;
            for (String key : new String[]{"tool", "action", "name"}) {
                JsonElement v = obj.get(key);
                if (v != null && v.isJsonPrimitive() && v.getAsJsonPrimitive().isString()) {
                    name = v.getAsString();
                    break;
                }
            }
            if (name == null || name.isBlank()) {
                return null;
            }
            JsonObject args = new JsonObject();
            for (String key : new String[]{"arguments", "args", "parameters"}) {
                JsonElement v = obj.get(key);
                if (v != null && v.isJsonObject()) {
                    args = v.getAsJsonObject().deepCopy();
                    break;
                }
            }
            JsonObject function = new JsonObject();
            function.addProperty("name", name.trim());
            function.addProperty("arguments", args.toString());
            JsonObject call = new JsonObject();
            call.addProperty("id", "call_text_" + sequence);
            call.addProperty("type", "function");
            call.add("function", function);
            JsonArray arr = new JsonArray();
            arr.add(call);
            return arr;
        } catch (RuntimeException e) {
            return null;
        }
    }

    private static String extractError(String body) {
        if (body == null || body.isBlank()) {
            return "";
        }
        try {
            JsonElement el = JsonParser.parseString(body);
            if (el.isJsonObject()) {
                JsonObject obj = el.getAsJsonObject();
                JsonElement err = obj.get("error");
                if (err != null && !err.isJsonNull()) {
                    if (err.isJsonObject()) {
                        JsonElement msg = obj.getAsJsonObject().get("message");
                        if (msg != null && msg.isJsonPrimitive()) {
                            return truncate(msg.getAsString(), 240);
                        }
                    } else if (err.isJsonPrimitive()) {
                        return truncate(err.getAsString(), 240);
                    }
                }
                JsonElement msg = obj.get("message");
                if (msg != null && msg.isJsonPrimitive()) {
                    return truncate(msg.getAsString(), 240);
                }
            }
        } catch (RuntimeException ignored) {
            // Fall through to the plain-text snippet.
        }
        return truncate(body.replaceAll("\\s+", " ").trim(), 200);
    }

    private static String redact(String text, String secret) {
        if (text == null) {
            return "";
        }
        if (secret != null && !secret.isEmpty()) {
            return text.replace(secret, "[redacted]");
        }
        return text;
    }

    private static String truncate(String text, int max) {
        if (text == null) {
            return "";
        }
        String clean = text.replace("\r", " ").replace("\n", " ").trim();
        return clean.length() <= max ? clean : clean.substring(0, max) + "...";
    }
}