package com.example.homeserver.data.api;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import android.util.Log;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * Stores the server API key encrypted with an AES-GCM key held in the Android
 * Keystore. A plaintext value saved by older app versions is migrated on first
 * read.
 */
public final class ApiKeyStore {

    private static final String TAG = "ApiKeyStore";
    private static final String PREFS_NAME = "HomeServerPrefs";
    private static final String KEY_PLAIN = "api_key";        // legacy plaintext entry
    private static final String KEY_ENCRYPTED = "api_key_enc";

    private static final String KEYSTORE = "AndroidKeyStore";
    private static final String KEY_ALIAS = "homedrive_api_key";
    private static final String TRANSFORMATION = "AES/GCM/NoPadding";
    private static final int GCM_TAG_BITS = 128;

    private static volatile String cached = null;

    private ApiKeyStore() { }

    /** Returns the stored API key, or an empty string if none is set. */
    public static String get(Context context) {
        String value = cached;
        if (value != null) return value;
        return load(context);
    }

    private static synchronized String load(Context context) {
        if (cached != null) return cached;

        SharedPreferences prefs = prefs(context);
        String legacy = prefs.getString(KEY_PLAIN, null);
        if (legacy != null) {
            set(context, legacy);   // re-saves encrypted and drops the plaintext copy
            return cached;
        }

        String value = "";
        String encrypted = prefs.getString(KEY_ENCRYPTED, "");
        if (!encrypted.isEmpty()) {
            try {
                value = decrypt(encrypted);
            } catch (Exception e) {
                // e.g. restored from a backup on another device: the Keystore key differs
                Log.w(TAG, "Stored API key could not be decrypted; it must be entered again.");
            }
        }
        cached = value;
        return value;
    }

    public static synchronized void set(Context context, String apiKey) {
        String value = apiKey == null ? "" : apiKey.trim();
        SharedPreferences.Editor editor = prefs(context).edit();

        if (value.isEmpty()) {
            editor.remove(KEY_ENCRYPTED).remove(KEY_PLAIN);
        } else {
            try {
                editor.putString(KEY_ENCRYPTED, encrypt(value)).remove(KEY_PLAIN);
            } catch (Exception e) {
                // Keystore unavailable: keep the old behaviour rather than losing the key.
                Log.e(TAG, "Could not encrypt API key; storing it unencrypted.", e);
                editor.putString(KEY_PLAIN, value).remove(KEY_ENCRYPTED);
            }
        }
        editor.commit();
        cached = value;
    }

    private static SharedPreferences prefs(Context context) {
        return context.getApplicationContext().getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
    }

    private static SecretKey secretKey() throws Exception {
        KeyStore keyStore = KeyStore.getInstance(KEYSTORE);
        keyStore.load(null);
        KeyStore.Entry entry = keyStore.getEntry(KEY_ALIAS, null);
        if (entry instanceof KeyStore.SecretKeyEntry) {
            return ((KeyStore.SecretKeyEntry) entry).getSecretKey();
        }

        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE);
        generator.init(new KeyGenParameterSpec.Builder(
                KEY_ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build());
        return generator.generateKey();
    }

    private static String encrypt(String plain) throws Exception {
        Cipher cipher = Cipher.getInstance(TRANSFORMATION);
        cipher.init(Cipher.ENCRYPT_MODE, secretKey());
        byte[] iv = cipher.getIV();
        byte[] data = cipher.doFinal(plain.getBytes(StandardCharsets.UTF_8));
        return Base64.encodeToString(iv, Base64.NO_WRAP) + ":" + Base64.encodeToString(data, Base64.NO_WRAP);
    }

    private static String decrypt(String stored) throws Exception {
        int sep = stored.indexOf(':');
        if (sep <= 0) throw new IllegalArgumentException("Malformed encrypted value");
        byte[] iv = Base64.decode(stored.substring(0, sep), Base64.NO_WRAP);
        byte[] data = Base64.decode(stored.substring(sep + 1), Base64.NO_WRAP);
        Cipher cipher = Cipher.getInstance(TRANSFORMATION);
        cipher.init(Cipher.DECRYPT_MODE, secretKey(), new GCMParameterSpec(GCM_TAG_BITS, iv));
        return new String(cipher.doFinal(data), StandardCharsets.UTF_8);
    }
}
