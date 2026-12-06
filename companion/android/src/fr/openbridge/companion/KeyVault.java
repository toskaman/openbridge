package fr.openbridge.companion;

import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.security.KeyStore;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * Android Keystore AES-256-GCM wrapper for the paired relay secret in SharedPreferences.
 * Migrates legacy plaintext hex keys transparently on first read; fails closed on Keystore errors.
 */
final class KeyVault {
    static final String PREFIX = "ks1:";
    private static final String STORE = "AndroidKeyStore";
    private static final String ALIAS = "openbridge_relay_wrap_v1";
    private static final String TRANSFORMATION = "AES/GCM/NoPadding";
    private static final int IV_BYTES = 12;
    private static final int TAG_BITS = 128;

    private KeyVault() {}

    private static SecretKey masterKey() throws Exception {
        KeyStore ks = KeyStore.getInstance(STORE);
        ks.load(null);
        KeyStore.Entry entry = ks.getEntry(ALIAS, null);
        if (entry instanceof KeyStore.SecretKeyEntry) {
            return ((KeyStore.SecretKeyEntry) entry).getSecretKey();
        }
        KeyGenerator gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, STORE);
        gen.init(new KeyGenParameterSpec.Builder(
                ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .setRandomizedEncryptionRequired(true)
                .build());
        return gen.generateKey();
    }

    static synchronized String seal(byte[] rawKey) throws Exception {
        if (rawKey == null || rawKey.length != 32) {
            throw new SecurityException("relay key must be 32 bytes");
        }
        Cipher cipher = Cipher.getInstance(TRANSFORMATION);
        cipher.init(Cipher.ENCRYPT_MODE, masterKey());
        byte[] iv = cipher.getIV();
        if (iv == null || iv.length != IV_BYTES) {
            throw new SecurityException("unexpected GCM IV length");
        }
        byte[] ct = cipher.doFinal(rawKey);
        byte[] combined = new byte[IV_BYTES + ct.length];
        System.arraycopy(iv, 0, combined, 0, IV_BYTES);
        System.arraycopy(ct, 0, combined, IV_BYTES, ct.length);
        return PREFIX + Base64.encodeToString(combined, Base64.NO_WRAP);
    }

    static synchronized byte[] open(String stored) {
        if (stored == null || !stored.startsWith(PREFIX)) {
            return null;
        }
        try {
            byte[] combined = Base64.decode(stored.substring(PREFIX.length()), Base64.DEFAULT);
            if (combined.length <= IV_BYTES + 16) {
                return null;
            }
            byte[] iv = Arrays.copyOfRange(combined, 0, IV_BYTES);
            byte[] ct = Arrays.copyOfRange(combined, IV_BYTES, combined.length);
            Cipher cipher = Cipher.getInstance(TRANSFORMATION);
            cipher.init(Cipher.DECRYPT_MODE, masterKey(), new GCMParameterSpec(TAG_BITS, iv));
            return cipher.doFinal(ct);
        } catch (Exception e) {
            Diag.log("KeyVault open failed: " + e.getClass().getSimpleName());
            return null;
        }
    }
}
