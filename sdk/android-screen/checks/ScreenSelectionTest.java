// SPDX-License-Identifier: Apache-2.0
package io.archsonde.screen;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Одинаковые классы и equals не должны менять привязку к конкретной ссылке. */
public final class ScreenSelectionTest {
    private static final class Node {
        final List<Node> children = new ArrayList<>();
        final String name;
        Node(String name) { this.name = name; }
        @Override public boolean equals(Object other) { return other instanceof Node; }
        @Override public int hashCode() { return 1; }
    }
    private static final ScreenObservation.Access ACCESS = new ScreenObservation.Access() {
        public String className(Object node) { return ((Node) node).name; }
        public List<?> children(Object node) { return ((Node) node).children; }
    };
    private static ScreenObservation.Selection select(Node root, Node target) {
        return ScreenObservation.captureSelected("select-test", "com.example", 42, 0,
                Collections.singletonList(root), ACCESS, target);
    }
    private static void check(boolean condition) {
        if (!condition) throw new AssertionError();
    }
    private static void rejected(Runnable action) {
        try { action.run(); } catch (IllegalArgumentException expected) { return; }
        throw new AssertionError("Expected rejection");
    }
    public static void main(String[] args) {
        Node root = new Node("com.example.A"), first = new Node("com.example.F"),
                second = new Node("com.example.F"), nested = new Node("com.example.F");
        root.children.add(first); root.children.add(second); first.children.add(nested);
        ScreenObservation.Selection result = select(root, nested);
        check(result.instanceId.equals("n4"));
        check(select(root, first).instanceId.equals("n2"));
        check(select(root, second).instanceId.equals("n3"));
        check(result.observation.equals(ScreenObservation.capture("select-test", "com.example", 42, 0,
                Collections.singletonList(root), ACCESS)));
        rejected(() -> select(root, new Node("com.example.F")));
        rejected(() -> select(root, root));
        rejected(() -> select(root, null));
        second.children.add(nested);
        rejected(() -> select(root, nested));
        System.err.println("8/8 ScreenSelection checks PASS");
        System.out.println(result.instanceId);
        System.out.println(result.observation);
    }
}
