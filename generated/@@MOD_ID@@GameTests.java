    @GameTest
    public void testAiCompanionLogic(GameTestHelper helper) {
        endpoint_cases = [
            ("https://api.openai.com/v1", "https://api.openai.com/v1/chat/completions"),
            ("https://api.openai.com/v1/", "https://api.openai.com/v1/chat/completions"),
            ("https://example.com/chat/completions", "https://example.com/chat/completions"),
            ("https://example.com/chat/completions/", "https://example.com/chat/completions"),
            ("https://example.com/v1?api-version=1", "https://example.com/v1/chat/completions?api-version=1"),            ("https://example.com/v1/?api-version=1", "https://example.com/v1/chat/completions?api-version=1"),            ("https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent",             "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent"),            ("https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-pro:generateContent",             "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-pro:generateContent"),            ("https://generativelanguage.googleapis.com/v1beta/models/gemini-1.0-pro:generateContent",             "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.0-pro:generateContent"),        ]
        for (String[] rawExpected : endpoint_cases) {
            String raw = rawExpected[0];
            String expected = rawExpected[1];
            if (!api.endpoint(raw).equals(expected)) {
                helper.fail("endpoint mismatch: " + raw);
                return;
            }
        }
        for (String badUrl : new String[]{"ftp://example.com/v1", "not a url", ""}) {
            boolean threw = false;
            try {
                api.endpoint(badUrl);
            } catch (IllegalArgumentException expected) {
                threw = true;
            }
            if (!threw) {
                helper.fail("endpoint() accepted invalid URL: " + badUrl);
                return;
            }
        }
        if (!api.isLocalEndpoint("http://127.0.0.1:11434/v1") || !api.isLocalEndpoint("http://localhost:1234/v1")) {
            helper.fail("loopback endpoints should be detected as local");
            return;
        }
        if (api.isLocalEndpoint("https://api.openai.com/v1")) {
            helper.fail("public endpoint must not be treated as local");
            return;
        }
        if (api.isLocalEndpoint("https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent")) {
            helper.fail("Gemini public endpoint must not be treated as local");
            return;
        }
        String trig_py = "/ai";
        String[][] prompt_cases = {
            (trig_py + " chop some wood", "chop some wood"),
            (trig_py, ""),
            ("/ai  mine stone", "mine stone"),
        };
        for (String[] prompt : prompt_cases) {
            String text = prompt[0];
            String expected = prompt[1];
            if (!trigger.parse(text).equals(expected)) {
                helper.fail("trigger parse mismatch: " + text);
                return;
            }
        }
        helper.succeed();
    }
