// SPDX-License-Identifier: Apache-2.0
package io.archsonde.screen;

import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import javax.imageio.ImageIO;

/** Синтетический PNG и пакет JVM для проверки Python-импорта. */
public final class FragmentTransferTest {
    public static void main(String[] args) throws Exception {
        String raw = "{\"schema_version\":1,\"capture_id\":\"test\",\"package\":\"com.example\","
                + "\"pid\":1,\"captured_at_ms\":0,\"instances\":["
                + "{\"id\":\"a\",\"kind\":\"activity\",\"class_name\":\"com.example.A\",\"parent_id\":null},"
                + "{\"id\":\"f1\",\"kind\":\"fragment\",\"class_name\":\"com.example.F\",\"parent_id\":\"a\"},"
                + "{\"id\":\"f2\",\"kind\":\"fragment\",\"class_name\":\"com.example.F\",\"parent_id\":\"f1\"}]}";
        ByteArrayOutputStream png = new ByteArrayOutputStream();
        if (!ImageIO.write(new BufferedImage(2, 1, BufferedImage.TYPE_INT_ARGB), "PNG", png)) {
            throw new AssertionError("PNG encoder missing");
        }
        byte[] data = FragmentTransfer.encode(raw, "f2", png.toByteArray());
        try {
            FragmentTransfer.encode(raw, "../bad", png.toByteArray());
            throw new AssertionError("Expected invalid ID");
        } catch (IllegalArgumentException expected) {}
        try {
            FragmentTransfer.encode(raw, "f2", new byte[0]);
            throw new AssertionError("Expected empty PNG refusal");
        } catch (IllegalArgumentException expected) {}
        System.err.println("2/2 FragmentTransfer input checks PASS");
        System.out.write(data);
        System.out.flush();
    }
}
