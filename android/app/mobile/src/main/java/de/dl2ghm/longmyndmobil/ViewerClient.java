package de.dl2ghm.longmyndmobil;

import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

final class ViewerClient {
    private final String installationId;
    private String sessionOrigin = "";
    private String session = "";

    ViewerClient(String installationId) {
        this.installationId = installationId;
    }

    JSONObject poll(String origin, boolean watching, boolean showList) throws Exception {
        return request(origin, "/api/android-presence?active=" + (watching ? "1" : "0")
                + "&list=" + (showList ? "1" : "0"), null);
    }

    void login(String origin, String name, String password) throws Exception {
        request(origin, "/api/login", new JSONObject().put("name", name).put("password", password));
    }

    void logout(String origin) throws Exception {
        request(origin, "/api/logout", new JSONObject());
        session = "";
    }

    private JSONObject request(String origin, String path, JSONObject body) throws Exception {
        if (!origin.equals(sessionOrigin)) {
            sessionOrigin = origin;
            session = "";
        }
        HttpURLConnection connection = (HttpURLConnection) new URL(origin + path).openConnection();
        connection.setInstanceFollowRedirects(false);
        connection.setConnectTimeout(2500);
        connection.setReadTimeout(3500);
        connection.setRequestProperty("X-Longmynd-Installation", installationId);
        if (!session.isEmpty()) connection.setRequestProperty("Cookie", "longmynd_session=" + session);
        try {
            if (body != null) {
                byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
                connection.setRequestMethod("POST");
                connection.setRequestProperty("Origin", origin);
                connection.setRequestProperty("Content-Type", "application/json");
                connection.setFixedLengthStreamingMode(bytes.length);
                connection.setDoOutput(true);
                try (java.io.OutputStream output = connection.getOutputStream()) {
                    output.write(bytes);
                }
            }
            int status = connection.getResponseCode();
            if (status == 401) throw new IOException("Benutzername oder Passwort ungültig.");
            if (status != 200) throw new IOException("Webserver antwortet mit HTTP " + status);
            for (java.util.Map.Entry<String, java.util.List<String>> header : connection.getHeaderFields().entrySet()) {
                if (!"Set-Cookie".equalsIgnoreCase(header.getKey())) continue;
                for (String cookie : header.getValue()) {
                    if (cookie.startsWith("longmynd_session=")) {
                        String value = cookie.split(";", 2)[0].substring("longmynd_session=".length());
                        if (value.matches("[A-Za-z0-9_-]{0,128}")) session = value;
                    }
                }
            }
            try (java.io.InputStream input = connection.getInputStream()) {
                java.io.ByteArrayOutputStream bytes = new java.io.ByteArrayOutputStream();
                byte[] buffer = new byte[4096];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    if (bytes.size() + count > 512_000) throw new IOException("Zuschauerliste zu groß.");
                    bytes.write(buffer, 0, count);
                }
                return new JSONObject(bytes.toString("UTF-8"));
            }
        } finally {
            connection.disconnect();
        }
    }
}
