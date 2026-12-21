package fr.openbridge.companion;

import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Rect;
import android.os.BatteryManager;
import android.os.Build;
import android.util.DisplayMetrics;
import android.view.Display;
import android.view.WindowManager;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

/** Dedicated lightweight HTTP micro-server for OpenBridgeVR on TCP port 18792.
 *  Zero external dependencies; strictly enforces VR consent, touch opt-in, and X-OB-VR-Token. */
public final class VrHttpServer {
    public static final int API_VERSION = 1;
    private static final int SOCKET_TIMEOUT_MS = 3000;
    private static final int MAX_HEADER_BYTES = 8192;
    private static final int MAX_BODY_BYTES = 4096;
    private static final int MAX_WORKERS = 4;
    private static final int MAX_QUEUE = 16;

    private static final Object LIFECYCLE_LOCK = new Object();
    private static final AtomicReference<FrameData> LATEST_FRAME = new AtomicReference<>();

    private static volatile boolean running;
    private static volatile int boundPort = VrPrefs.DEFAULT_PORT;
    private static Context appContext;
    private static ServerSocket serverSocket;
    private static Thread acceptThread;
    private static ExecutorService workerPool;

    private VrHttpServer() { }

    /** Starts the VR HTTP server idempotently on the configured port (default 18792). */
    public static void start(Context ctx) {
        if (ctx == null) return;
        Context app = ctx.getApplicationContext();
        int port = VrPrefs.port(app);
        synchronized (LIFECYCLE_LOCK) {
            appContext = app;
            if (running && serverSocket != null && !serverSocket.isClosed() && boundPort == port) {
                return;
            }
            stopLocked();
            try {
                ServerSocket ss = new ServerSocket();
                ss.setReuseAddress(true);
                ss.bind(new InetSocketAddress(port), 16);
                serverSocket = ss;
                boundPort = port;
                running = true;

                final AtomicInteger seq = new AtomicInteger(1);
                ThreadFactory tf = r -> {
                    Thread t = new Thread(r, "ob-vr-http-" + seq.getAndIncrement());
                    t.setDaemon(true);
                    return t;
                };
                workerPool = new ThreadPoolExecutor(
                        1, MAX_WORKERS, 30L, TimeUnit.SECONDS,
                        new ArrayBlockingQueue<>(MAX_QUEUE), tf,
                        new ThreadPoolExecutor.AbortPolicy());

                acceptThread = new Thread(() -> acceptLoop(ss), "ob-vr-http-accept");
                acceptThread.setDaemon(true);
                acceptThread.start();
            } catch (IOException ignored) {
                stopLocked();
            }
        }
    }

    /** Stops the VR HTTP server cleanly and drops any buffered frame. */
    public static void stop() {
        synchronized (LIFECYCLE_LOCK) {
            stopLocked();
        }
    }

    public static boolean isRunning() {
        return running;
    }

    /** Publishes the latest JPEG frame captured by VrScreenService. */
    public static void setFrame(byte[] jpeg, int width, int height) {
        if (jpeg == null || jpeg.length == 0 || width <= 0 || height <= 0) {
            LATEST_FRAME.set(null);
            return;
        }
        LATEST_FRAME.set(new FrameData(jpeg, width, height));
    }

    /** Immediately clears any cached JPEG frame (e.g. on consent revocation). */
    public static void clearFrame() {
        LATEST_FRAME.set(null);
    }

    private static void stopLocked() {
        running = false;
        LATEST_FRAME.set(null);
        if (serverSocket != null) {
            try { serverSocket.close(); } catch (IOException ignored) { }
            serverSocket = null;
        }
        if (workerPool != null) {
            workerPool.shutdownNow();
            workerPool = null;
        }
        acceptThread = null;
    }

    private static void acceptLoop(ServerSocket ss) {
        while (running && !ss.isClosed()) {
            try {
                final Socket client = ss.accept();
                ExecutorService pool = workerPool;
                if (!running || pool == null) {
                    closeQuietly(client);
                    break;
                }
                try {
                    pool.execute(() -> handleClient(client));
                } catch (RejectedExecutionException full) {
                    try {
                        client.setSoTimeout(500);
                        writeJson(client.getOutputStream(), 503, "Service Unavailable",
                                "{\"ok\":false,\"error\":\"busy\"}");
                    } catch (IOException ignored) { }
                    closeQuietly(client);
                }
            } catch (IOException e) {
                if (!running || ss.isClosed()) break;
            }
        }
    }

    private static void handleClient(Socket socket) {
        try {
            socket.setSoTimeout(SOCKET_TIMEOUT_MS);
            socket.setTcpNoDelay(true);
            BufferedInputStream in = new BufferedInputStream(socket.getInputStream(), 4096);
            OutputStream out = socket.getOutputStream();

            byte[] headBytes = readHeaderBlock(in);
            if (headBytes == null) {
                return;
            }
            if (headBytes.length == 0) {
                writeJson(out, 431, "Request Header Fields Too Large",
                        "{\"ok\":false,\"error\":\"headers_too_large\"}");
                return;
            }

            String headText = new String(headBytes, StandardCharsets.ISO_8859_1);
            String[] lines = headText.split("\r\n");
            if (lines.length == 0) {
                writeJson(out, 400, "Bad Request", "{\"ok\":false,\"error\":\"bad_request\"}");
                return;
            }

            String[] reqLine = lines[0].split(" ");
            if (reqLine.length < 2) {
                writeJson(out, 400, "Bad Request", "{\"ok\":false,\"error\":\"bad_request_line\"}");
                return;
            }
            String method = reqLine[0].toUpperCase(Locale.ROOT);
            String rawTarget = reqLine[1];
            int qIdx = rawTarget.indexOf('?');
            String path = qIdx >= 0 ? rawTarget.substring(0, qIdx) : rawTarget;

            Map<String, String> headers = new HashMap<>();
            for (int i = 1; i < lines.length; i++) {
                int colon = lines[i].indexOf(':');
                if (colon > 0) {
                    String k = lines[i].substring(0, colon).trim().toLowerCase(Locale.ROOT);
                    String v = lines[i].substring(colon + 1).trim();
                    headers.put(k, v);
                }
            }

            Context ctx = appContext;
            if (ctx == null) {
                writeJson(out, 503, "Service Unavailable", "{\"ok\":false,\"error\":\"no_context\"}");
                return;
            }

            if ("GET".equals(method) && "/vr/status".equals(path)) {
                handleStatus(ctx, out);
            } else if ("GET".equals(method) && "/vr/frame.jpg".equals(path)) {
                handleFrame(ctx, headers, out);
            } else if ("POST".equals(method) && "/vr/input".equals(path)) {
                handleInput(ctx, headers, in, out);
            } else {
                writeJson(out, 404, "Not Found", "{\"ok\":false,\"error\":\"not_found\"}");
            }
        } catch (SocketTimeoutException ignored) {
            // Peer stalled; close quietly.
        } catch (IOException ignored) {
            // Peer disconnected.
        } finally {
            closeQuietly(socket);
        }
    }

    private static void handleStatus(Context ctx, OutputStream out) throws IOException {
        boolean authorized = VrPrefs.isAuthorized(ctx);
        boolean inputAllowed = VrPrefs.isInputAllowed(ctx);
        boolean a11yEnabled = VrAccessibilityService.isEnabled();
        boolean streaming = authorized && VrScreenService.isRunning();

        FrameData frame = LATEST_FRAME.get();
        int width;
        int height;
        if (streaming && frame != null) {
            width = frame.width;
            height = frame.height;
        } else {
            int[] screen = currentScreenSize(ctx);
            width = screen[0];
            height = screen[1];
        }

        JSONObject obj = new JSONObject();
        try {
            obj.put("api_version", API_VERSION);
            obj.put("device_id", VrPrefs.deviceId(ctx));
            obj.put("name", VrPrefs.deviceName(ctx));
            obj.put("width", width);
            obj.put("height", height);
            obj.put("vr_authorized", authorized);
            obj.put("vr_input_allowed", inputAllowed);
            obj.put("accessibility_enabled", a11yEnabled);
            obj.put("streaming", streaming);
            obj.put("battery", readBatteryPercent(ctx));
            obj.put("port", boundPort);
        } catch (JSONException ignored) { }

        writeJson(out, 200, "OK", obj.toString());
    }

    private static void handleFrame(Context ctx, Map<String, String> headers, OutputStream out) throws IOException {
        if (!VrPrefs.isAuthorized(ctx)) {
            writeJson(out, 403, "Forbidden", "{\"ok\":false,\"error\":\"vr_not_authorized\"}");
            return;
        }
        String suppliedToken = headers.get("x-ob-vr-token");
        if (suppliedToken != null && !VrPrefs.verifyToken(ctx, suppliedToken)) {
            writeJson(out, 403, "Forbidden", "{\"ok\":false,\"error\":\"invalid_token\"}");
            return;
        }
        FrameData frame = LATEST_FRAME.get();
        if (frame == null || frame.jpeg == null || frame.jpeg.length == 0) {
            writeEmpty(out, 204, "No Content");
            return;
        }
        writeBytes(out, 200, "OK", "image/jpeg", frame.jpeg);
    }

    private static void handleInput(Context ctx, Map<String, String> headers,
                                    InputStream in, OutputStream out) throws IOException {
        if (!VrPrefs.isAuthorized(ctx) || !VrPrefs.isInputAllowed(ctx)) {
            writeJson(out, 403, "Forbidden", "{\"ok\":false,\"error\":\"vr_input_forbidden\"}");
            return;
        }
        String suppliedToken = headers.get("x-ob-vr-token");
        if (!VrPrefs.verifyToken(ctx, suppliedToken)) {
            writeJson(out, 403, "Forbidden", "{\"ok\":false,\"error\":\"invalid_token\"}");
            return;
        }

        int contentLength = 0;
        String clHeader = headers.get("content-length");
        if (clHeader != null) {
            try {
                contentLength = Integer.parseInt(clHeader);
            } catch (NumberFormatException e) {
                writeJson(out, 400, "Bad Request", "{\"ok\":false,\"error\":\"invalid_content_length\"}");
                return;
            }
        }
        if (contentLength <= 0) {
            writeJson(out, 400, "Bad Request", "{\"ok\":false,\"error\":\"empty_body\"}");
            return;
        }
        if (contentLength > MAX_BODY_BYTES) {
            writeJson(out, 413, "Payload Too Large", "{\"ok\":false,\"error\":\"body_too_large\"}");
            return;
        }

        byte[] bodyBytes = readExact(in, contentLength);
        if (bodyBytes == null) {
            writeJson(out, 400, "Bad Request", "{\"ok\":false,\"error\":\"truncated_body\"}");
            return;
        }

        VrAccessibilityService a11y = VrAccessibilityService.getInstance();
        if (a11y == null) {
            writeJson(out, 503, "Service Unavailable", "{\"ok\":false,\"error\":\"accessibility_disabled\"}");
            return;
        }

        JSONObject req;
        try {
            req = new JSONObject(new String(bodyBytes, StandardCharsets.UTF_8));
        } catch (JSONException e) {
            writeJson(out, 400, "Bad Request", "{\"ok\":false,\"error\":\"invalid_json\"}");
            return;
        }

        String action = req.optString("action", "").toLowerCase(Locale.ROOT).trim();
        boolean dispatched;
        switch (action) {
            case "tap": {
                if (!req.has("x") || !req.has("y")) {
                    writeJson(out, 400, "Bad Request", "{\"ok\":false,\"error\":\"missing_coords\"}");
                    return;
                }
                float x = (float) req.optDouble("x", Double.NaN);
                float y = (float) req.optDouble("y", Double.NaN);
                if (!Float.isFinite(x) || !Float.isFinite(y)) {
                    writeJson(out, 400, "Bad Request", "{\"ok\":false,\"error\":\"invalid_coords\"}");
                    return;
                }
                long dur = req.optLong("duration_ms", 50L);
                dispatched = a11y.dispatchTap(x, y, dur);
                break;
            }
            case "swipe": {
                if (!req.has("x") || !req.has("y") || !req.has("x2") || !req.has("y2")) {
                    writeJson(out, 400, "Bad Request", "{\"ok\":false,\"error\":\"missing_coords\"}");
                    return;
                }
                float x1 = (float) req.optDouble("x", Double.NaN);
                float y1 = (float) req.optDouble("y", Double.NaN);
                float x2 = (float) req.optDouble("x2", Double.NaN);
                float y2 = (float) req.optDouble("y2", Double.NaN);
                if (!Float.isFinite(x1) || !Float.isFinite(y1) || !Float.isFinite(x2) || !Float.isFinite(y2)) {
                    writeJson(out, 400, "Bad Request", "{\"ok\":false,\"error\":\"invalid_coords\"}");
                    return;
                }
                long dur = req.optLong("duration_ms", 250L);
                dispatched = a11y.dispatchSwipe(x1, y1, x2, y2, dur);
                break;
            }
            case "back":
                dispatched = a11y.performBack();
                break;
            case "home":
                dispatched = a11y.performHome();
                break;
            case "recents":
                dispatched = a11y.performRecents();
                break;
            default:
                writeJson(out, 400, "Bad Request", "{\"ok\":false,\"error\":\"unknown_action\"}");
                return;
        }

        if (!dispatched) {
            if (!VrPrefs.isInputAllowed(ctx)) {
                writeJson(out, 403, "Forbidden", "{\"ok\":false,\"error\":\"vr_input_forbidden\"}");
            } else {
                writeJson(out, 500, "Internal Server Error", "{\"ok\":false,\"error\":\"dispatch_failed\"}");
            }
            return;
        }
        writeJson(out, 200, "OK", "{\"ok\":true}");
    }

    /** Reads HTTP request headers up to \r\n\r\n. Returns null on EOF before any byte, empty array if > MAX_HEADER_BYTES. */
    private static byte[] readHeaderBlock(InputStream in) throws IOException {
        ByteArrayOutputStream buf = new ByteArrayOutputStream(512);
        int state = 0;
        int b;
        while ((b = in.read()) != -1) {
            buf.write(b);
            if (buf.size() > MAX_HEADER_BYTES) {
                return new byte[0];
            }
            if (state == 0 && b == '\r') state = 1;
            else if (state == 1 && b == '\n') state = 2;
            else if (state == 2 && b == '\r') state = 3;
            else if (state == 3 && b == '\n') return buf.toByteArray();
            else state = (b == '\r') ? 1 : 0;
        }
        return buf.size() == 0 ? null : buf.toByteArray();
    }

    private static byte[] readExact(InputStream in, int len) throws IOException {
        byte[] data = new byte[len];
        int off = 0;
        while (off < len) {
            int n = in.read(data, off, len - off);
            if (n < 0) return null;
            off += n;
        }
        return data;
    }

    private static void writeJson(OutputStream out, int code, String reason, String json) throws IOException {
        writeBytes(out, code, reason, "application/json; charset=utf-8", json.getBytes(StandardCharsets.UTF_8));
    }

    private static void writeEmpty(OutputStream out, int code, String reason) throws IOException {
        String head = "HTTP/1.1 " + code + " " + reason + "\r\n"
                + "Cache-Control: no-store\r\n"
                + "Connection: close\r\n"
                + "Content-Length: 0\r\n\r\n";
        out.write(head.getBytes(StandardCharsets.ISO_8859_1));
        out.flush();
    }

    private static void writeBytes(OutputStream out, int code, String reason,
                                   String contentType, byte[] body) throws IOException {
        String head = "HTTP/1.1 " + code + " " + reason + "\r\n"
                + "Content-Type: " + contentType + "\r\n"
                + "Content-Length: " + body.length + "\r\n"
                + "Cache-Control: no-store\r\n"
                + "Connection: close\r\n\r\n";
        out.write(head.getBytes(StandardCharsets.ISO_8859_1));
        out.write(body);
        out.flush();
    }

    private static int readBatteryPercent(Context ctx) {
        try {
            BatteryManager bm = (BatteryManager) ctx.getSystemService(Context.BATTERY_SERVICE);
            if (bm != null) {
                int pct = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
                if (pct >= 0 && pct <= 100) return pct;
            }
            Intent bi = ctx.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (bi != null) {
                int level = bi.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int scale = bi.getIntExtra(BatteryManager.EXTRA_SCALE, -1);
                if (level >= 0 && scale > 0) {
                    return Math.max(0, Math.min(100, (level * 100) / scale));
                }
            }
        } catch (RuntimeException ignored) { }
        return -1;
    }

    @SuppressWarnings("deprecation")
    private static int[] currentScreenSize(Context ctx) {
        try {
            WindowManager wm = (WindowManager) ctx.getSystemService(Context.WINDOW_SERVICE);
            if (wm != null) {
                if (Build.VERSION.SDK_INT >= 30) {
                    Rect b = wm.getCurrentWindowMetrics().getBounds();
                    if (b.width() > 0 && b.height() > 0) {
                        return new int[]{b.width(), b.height()};
                    }
                } else {
                    Display d = wm.getDefaultDisplay();
                    if (d != null) {
                        DisplayMetrics dm = new DisplayMetrics();
                        d.getRealMetrics(dm);
                        if (dm.widthPixels > 0 && dm.heightPixels > 0) {
                            return new int[]{dm.widthPixels, dm.heightPixels};
                        }
                    }
                }
            }
        } catch (RuntimeException ignored) { }
        DisplayMetrics dm = ctx.getResources().getDisplayMetrics();
        return new int[]{dm.widthPixels, dm.heightPixels};
    }

    private static void closeQuietly(Socket s) {
        if (s != null) {
            try { s.close(); } catch (IOException ignored) { }
        }
    }

    private static final class FrameData {
        final byte[] jpeg;
        final int width;
        final int height;

        FrameData(byte[] jpeg, int width, int height) {
            this.jpeg = jpeg;
            this.width = width;
            this.height = height;
        }
    }
}
