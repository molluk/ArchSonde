// SPDX-License-Identifier: Apache-2.0
package io.archsonde.screen;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

public final class ScreenObservationTest {
    private static final class Node {
        final String name;
        final List<Node> children = new ArrayList<>();
        Node(String name) { this.name = name; }
        @Override public boolean equals(Object other) { return other instanceof Node; }
        @Override public int hashCode() { return 1; }
    }
    private static final ScreenObservation.Access ACCESS = new ScreenObservation.Access() {
        public String className(Object node) { return ((Node) node).name; }
        public List<?> children(Object node) { return ((Node) node).children; }
    };
    private static String capture(Node... roots) {
        return ScreenObservation.capture("test-capture", "com.example", 42, 0, Arrays.asList(roots), ACCESS);
    }
    private static void check(boolean condition) {
        if (!condition) throw new AssertionError();
    }
    private static void rejected(Runnable action) {
        try { action.run(); } catch (IllegalArgumentException expected) { return; }
        throw new AssertionError("Expected rejection");
    }
    private static Node chain(int depth) {
        Node root = new Node("com.example.MainActivity"), tail = root;
        for (int i = 0; i < depth; i++) {
            Node child = new Node("com.example.RepeatedFragment");
            tail.children.add(child);
            tail = child;
        }
        return root;
    }
    public static void main(String[] args) {
        String deep = capture(chain(25));
        check(deep.contains("\"id\":\"n26\",\"kind\":\"fragment\",\"class_name\":\"com.example.RepeatedFragment\",\"parent_id\":\"n25\""));
        check(capture(chain(128)).contains("\"id\":\"n129\""));
        rejected(() -> capture(chain(129)));
        Node shared = new Node("F"), root = new Node("A");
        root.children.add(shared); root.children.add(shared);
        rejected(() -> capture(root));
        shared.children.add(shared);
        rejected(() -> capture(shared));
        rejected(() -> capture(new Node("bad\"name")));
        Node wide = new Node("A");
        for (int i = 0; i < 4096; i++) wide.children.add(new Node("F"));
        rejected(() -> capture(wide));
        check(capture().endsWith("\"instances\":[]}"));
        rejected(() -> ScreenObservation.capture("../bad", "com.example", 1, 0, Collections.emptyList(), ACCESS));
        check(capture(new Node("A"), new Node("A")).contains("\"id\":\"n2\",\"kind\":\"activity\""));
        System.err.println("10/10 ScreenObservation checks PASS");
        System.out.println(deep);
    }
}
