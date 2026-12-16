// SPDX-License-Identifier: Apache-2.0
package io.archsonde.screen;

import java.util.ArrayDeque;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.regex.Pattern;

/** Независимый от Android контракт одного снимка, без сохранения и транспорта. */
public final class ScreenObservation {
    public static final int MAX_INSTANCES = 4096;
    public static final int MAX_DEPTH = 128;
    private static final Pattern TOKEN = Pattern.compile("[A-Za-z0-9_.:$-]{1,128}");
    private static final Pattern CLASS = Pattern.compile("[A-Za-z_$][A-Za-z0-9_$]*(?:\\.[A-Za-z_$][A-Za-z0-9_$]*)*");

    private ScreenObservation() {}

    public interface Access {
        String className(Object node);
        List<?> children(Object node);
    }

    private static final class Entry {
        final Object node;
        final String id, parent;
        final int depth;

        Entry(Object node, String id, String parent, int depth) {
            this.node = node;
            this.id = id;
            this.parent = parent;
            this.depth = depth;
        }
    }

    private static void enqueue(ArrayDeque<Entry> queue, IdentityHashMap<Object, Boolean> seen,
                                Object node, String parent, int depth) {
        if (node == null || seen.containsKey(node)) {
            throw new IllegalArgumentException("Null or repeated runtime instance");
        }
        if (depth > MAX_DEPTH || seen.size() >= MAX_INSTANCES) {
            throw new IllegalArgumentException("Runtime observation budget exceeded");
        }
        seen.put(node, Boolean.TRUE);
        queue.addLast(new Entry(node, "n" + seen.size(), parent, depth));
    }

    private static boolean validClass(String name, int maxLength) {
        return name != null && name.length() <= maxLength && CLASS.matcher(name).matches();
    }

    /** Идентичность по ссылке, не equals/hashCode. Ошибка отменяет весь снимок. */
    public static String capture(String captureId, String packageName, int pid, long timeMs,
                                 List<?> activities, Access access) {
        return captureInternal(captureId, packageName, pid, timeMs, activities, access, null).observation;
    }

    /** Результат одного обхода: ID по ссылке объекта, без удержания Activity/Fragment. */
    public static final class Selection {
        public final String observation, instanceId;
        private Selection(String observation, String instanceId) {
            this.observation = observation;
            this.instanceId = instanceId;
        }
    }

    public static Selection captureSelected(String captureId, String packageName, int pid, long timeMs,
                                            List<?> activities, Access access, Object selectedFragment) {
        if (selectedFragment == null) throw new IllegalArgumentException("Select an exact Fragment instance");
        return captureInternal(captureId, packageName, pid, timeMs, activities, access, selectedFragment);
    }

    private static Selection captureInternal(String captureId, String packageName, int pid, long timeMs,
                                             List<?> activities, Access access, Object selectedFragment) {
        if (captureId == null || !TOKEN.matcher(captureId).matches() || !validClass(packageName, 255)
                || pid <= 0 || timeMs < 0 || activities == null || access == null) {
            throw new IllegalArgumentException("Invalid observation metadata");
        }
        ArrayDeque<Entry> queue = new ArrayDeque<>();
        IdentityHashMap<Object, Boolean> seen = new IdentityHashMap<>();
        for (Object activity : activities) enqueue(queue, seen, activity, null, 0);
        // Все строковые поля ограничены ASCII-грамматикой, кавычки и escapes невозможны.
        StringBuilder json = new StringBuilder(1024);
        json.append("{\"schema_version\":1,\"capture_id\":\"").append(captureId)
                .append("\",\"package\":\"").append(packageName).append("\",\"pid\":").append(pid)
                .append(",\"captured_at_ms\":").append(timeMs).append(",\"instances\":[");
        boolean first = true;
        String selectedId = null;
        while (!queue.isEmpty()) {
            Entry entry = queue.removeFirst();
            if (entry.node == selectedFragment) {
                if (entry.parent == null) throw new IllegalArgumentException("Selected instance is not a Fragment");
                selectedId = entry.id;
            }
            String cls = access.className(entry.node);
            if (!validClass(cls, 512)) throw new IllegalArgumentException("Invalid runtime class name");
            if (!first) json.append(',');
            first = false;
            json.append("{\"id\":\"").append(entry.id).append("\",\"kind\":\"")
                    .append(entry.parent == null ? "activity" : "fragment")
                    .append("\",\"class_name\":\"").append(cls).append("\",\"parent_id\":");
            if (entry.parent == null) json.append("null");
            else json.append('"').append(entry.parent).append('"');
            json.append('}');
            List<?> children = access.children(entry.node);
            if (children == null) throw new IllegalArgumentException("Missing child list");
            for (Object child : children) enqueue(queue, seen, child, entry.id, entry.depth + 1);
        }
        if (selectedFragment != null && selectedId == null) {
            throw new IllegalArgumentException("Selected Fragment is not in this observation");
        }
        return new Selection(json.append("]}").toString(), selectedId);
    }
}
