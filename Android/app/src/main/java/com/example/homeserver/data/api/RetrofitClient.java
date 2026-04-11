package com.example.homeserver.data.api;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

import com.example.homeserver.BuildConfig;

import java.io.IOException;
import java.util.Locale;
import java.util.concurrent.TimeUnit;

import okhttp3.HttpUrl;
import okhttp3.Interceptor;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.logging.HttpLoggingInterceptor;
import retrofit2.Retrofit;
import retrofit2.converter.gson.GsonConverterFactory;

public class RetrofitClient {

    private static final String TAG = "RetrofitClient";
    private static final String PREFS_NAME = "HomeServerPrefs";
    private static final String KEY_IP = "server_ip";
    public static final String API_KEY_HEADER = "X-Api-Key";

    private static final int TIMEOUT_CONNECT = 15;
    private static final int TIMEOUT_READ = 30;

    private static volatile ApiService apiService = null;
    private static String cachedBaseUrl = null;
    private static OkHttpClient mediaClient = null;

    private RetrofitClient() { }

    /**
     * Shared OkHttp client that attaches the API key header to every request
     * sent to the configured server. Used by Retrofit, Glide and ExoPlayer.
     */
    public static synchronized OkHttpClient getHttpClient(Context context) {
        if (mediaClient == null) {
            mediaClient = new OkHttpClient.Builder()
                    .addInterceptor(new AuthInterceptor(context.getApplicationContext()))
                    .connectTimeout(TIMEOUT_CONNECT, TimeUnit.SECONDS)
                    .readTimeout(TIMEOUT_READ, TimeUnit.SECONDS)
                    .build();
        }
        return mediaClient;
    }

    public static synchronized ApiService getApiService(Context context) {
        if (context == null) return null;

        HttpUrl baseUrl = getServerUrl(context);
        if (baseUrl == null) {
            resetCache();
            return null;
        }

        String normalizedBaseUrl = baseUrl.toString();
        if (apiService != null && normalizedBaseUrl.equals(cachedBaseUrl)) {
            return apiService;
        }

        try {
            // Never log bodies (uploads, responses) or the API key header.
            HttpLoggingInterceptor logging = new HttpLoggingInterceptor();
            logging.redactHeader(API_KEY_HEADER);
            logging.setLevel(BuildConfig.DEBUG
                    ? HttpLoggingInterceptor.Level.BASIC
                    : HttpLoggingInterceptor.Level.NONE);

            OkHttpClient client = getHttpClient(context).newBuilder()
                    .addInterceptor(logging)
                    .build();

            Retrofit retrofit = new Retrofit.Builder()
                    .baseUrl(baseUrl)
                    .addConverterFactory(GsonConverterFactory.create())
                    .client(client)
                    .build();

            apiService = retrofit.create(ApiService.class);
            cachedBaseUrl = normalizedBaseUrl;

            return apiService;

        } catch (Exception e) {
            Log.e(TAG, "getApiService: Failed to build Retrofit", e);
            resetCache();
            return null;
        }
    }

    /** The configured server base URL, or null if none/invalid. */
    public static HttpUrl getServerUrl(Context context) {
        SharedPreferences prefs = context.getApplicationContext()
                .getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        return buildBaseUrl(prefs.getString(KEY_IP, ""));
    }

    private static HttpUrl buildBaseUrl(String rawUrl) {
        String url = safeTrim(rawUrl);
        if (url.isEmpty()) return null;

        if (!url.toLowerCase(Locale.US).startsWith("http://")
                && !url.toLowerCase(Locale.US).startsWith("https://")) {
            url = "http://" + url;
        }

        HttpUrl parsed = HttpUrl.parse(url);
        if (parsed == null) return null;

        if (parsed.encodedPath().endsWith("/")) {
            return parsed;
        }

        return parsed.newBuilder()
                .addPathSegment("")
                .build();
    }

    private static String safeTrim(String value) {
        return value == null ? "" : value.trim();
    }

    private static void resetCache() {
        apiService = null;
        cachedBaseUrl = null;
    }

    public static synchronized void resetClient() {
        resetCache();
    }

    /** Adds the API key header, but only for requests to the configured server. */
    private static final class AuthInterceptor implements Interceptor {
        private final Context appContext;

        AuthInterceptor(Context appContext) {
            this.appContext = appContext;
        }

        @Override
        public Response intercept(Chain chain) throws IOException {
            Request request = chain.request();
            String apiKey = ApiKeyStore.get(appContext);
            if (!apiKey.isEmpty() && isServerRequest(request.url())) {
                request = request.newBuilder().header(API_KEY_HEADER, apiKey).build();
            }
            return chain.proceed(request);
        }

        private boolean isServerRequest(HttpUrl url) {
            HttpUrl server = getServerUrl(appContext);
            return server != null
                    && server.host().equalsIgnoreCase(url.host())
                    && server.port() == url.port();
        }
    }
}
