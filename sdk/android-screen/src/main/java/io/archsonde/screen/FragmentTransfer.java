// SPDX-License-Identifier: Apache-2.0
package io.archsonde.screen;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.regex.Pattern;

/** Перенос одного результата SDK, без I/O и зависимости от Android API. */
final class FragmentTransfer {
    private static final byte[] MAGIC = "ARCHSONDE-FRAGMENT-1\n".getBytes(StandardCharsets.US_ASCII);
    private static final int MAX_OBSERVATION = 4 * 1024 * 1024;
    private static final int MAX_PNG = 16 * 1024 * 1024;
    private static final Pattern ID = Pattern.compile("[A-Za-z0-9_.:$-]{1,128}");

    private FragmentTransfer() {}

    static byte[] encode(String observation, String instance, byte[] png) {
        if (observation == null || instance == null || !ID.matcher(instance).matches()
                || observation.length() > MAX_OBSERVATION || png == null
                || png.length == 0 || png.length > MAX_PNG) {
            throw new IllegalArgumentException("Invalid Fragment transfer inputs");
        }
        byte[] raw = observation.getBytes(StandardCharsets.UTF_8);
        byte[] id = instance.getBytes(StandardCharsets.US_ASCII);
        if (raw.length == 0 || raw.length > MAX_OBSERVATION) {
            throw new IllegalArgumentException("Observation byte budget exceeded");
        }
        ByteBuffer out = ByteBuffer.allocate(MAGIC.length + 12 + raw.length + id.length + png.length + 32);
        out.put(MAGIC).putInt(raw.length).putInt(id.length).putInt(png.length);
        out.put(raw).put(id).put(png);
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            digest.update(out.array(), 0, out.position());
            out.put(digest.digest());
        } catch (NoSuchAlgorithmException impossible) {
            throw new IllegalStateException("SHA-256 unavailable", impossible);
        }
        return out.array();
    }
}
