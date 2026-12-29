package com.example.crystal_kit;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Properties;

public class CrystalConfigHandler {
    public static final String CONFIG_FILE = "config/crystal_kit.properties";
    public static boolean enabled = true;

    public static void register() {
        Path path = Path.of(CONFIG_FILE);
        Properties props = new Properties();
        props.setProperty("enabled", "true");
        try {
            if (Files.exists(path)) {
                try (InputStream in = Files.newInputStream(path)) {
                    props.load(in);
                }
            } else {
                Files.createDirectories(path.getParent());
                try (OutputStream out = Files.newOutputStream(path)) {
                    props.store(out, "crystal_kit configuration");
                }
            }
            enabled = Boolean.parseBoolean(props.getProperty("enabled", "true"));
        } catch (IOException e) {
            // Keep defaults when the config file cannot be read or written.
        }
    }
}
