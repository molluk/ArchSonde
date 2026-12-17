// SPDX-License-Identifier: Apache-2.0
package io.archsonde.screen;

import android.content.pm.ApplicationInfo;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.os.Looper;
import android.os.Process;
import android.view.SurfaceView;
import android.view.TextureView;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.WebView;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;
import java.io.ByteArrayOutputStream;
import java.io.OutputStream;
import java.util.ArrayDeque;
import java.util.Collections;
import java.util.List;
import java.util.UUID;

/** Явные debug-only вызовы для одной живой AndroidX Activity. */
public final class AndroidXScreenCapture {
    private static final int MAX_SIDE = 4096;
    private static final long MAX_PIXELS = 2_073_600L;
    private static final int MAX_PNG_BYTES = 16 * 1024 * 1024;
    private static final int MAX_VIEWS = 4096;

    private AndroidXScreenCapture() {}

    private static void requireActivity(FragmentActivity activity) {
        if (activity == null || (activity.getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) == 0) {
            throw new IllegalStateException("Debuggable application required");
        }
        if (Looper.myLooper() != Looper.getMainLooper() || activity.isDestroyed()) {
            throw new IllegalStateException("Live activity on main thread required");
        }
    }

    private static ScreenObservation.Access access(FragmentActivity activity) {
        return new ScreenObservation.Access() {
            @Override public String className(Object node) {
                return node.getClass().getName();
            }

            @Override public List<?> children(Object node) {
                if (node == activity) return activity.getSupportFragmentManager().getFragments();
                Fragment fragment = (Fragment) node;
                if (!fragment.isAdded()) {
                    throw new IllegalStateException("Fragment is not attached; retry capture");
                }
                return fragment.getChildFragmentManager().getFragments();
            }
        };
    }

    public static String capture(FragmentActivity activity) {
        requireActivity(activity);
        return ScreenObservation.capture(UUID.randomUUID().toString(), activity.getPackageName(),
                Process.myPid(), System.currentTimeMillis(), Collections.singletonList(activity), access(activity));
    }

    /** Только данные; не удерживает ссылки на Activity, Fragment или View. */
    public static final class FragmentImage {
        public final String observation, instanceId;
        private final byte[] png;
        private FragmentImage(ScreenObservation.Selection selected, byte[] png) {
            this.observation = selected.observation;
            this.instanceId = selected.instanceId;
            this.png = png;
        }
        public byte[] png() { return png.clone(); }
        /** Явная упаковка в RAM; запись файла остаётся ответственностью вызывающего кода. */
        public byte[] transferBytes() { return FragmentTransfer.encode(observation, instanceId, png); }
    }

    private static View requireView(FragmentActivity activity, Fragment fragment) {
        if (fragment == null || fragment.getActivity() != activity || !fragment.isAdded()
                || activity.isFinishing()) {
            throw new IllegalStateException("Select an attached Fragment of this Activity");
        }
        Window window = activity.getWindow();
        if (window == null || (window.getAttributes().flags & WindowManager.LayoutParams.FLAG_SECURE) != 0) {
            throw new IllegalStateException("Protected or unavailable window; capture refused");
        }
        View view = fragment.getView();
        if (view == null || window.peekDecorView() == null || view.getRootView() != window.peekDecorView()
                || !view.isAttachedToWindow() || !view.isShown() || view.isLayoutRequested()) {
            throw new IllegalStateException("Laid-out Fragment View in the same window required");
        }
        int width = view.getWidth(), height = view.getHeight();
        if (width < 1 || height < 1 || width > MAX_SIDE || height > MAX_SIDE
                || (long) width * height > MAX_PIXELS) {
            throw new IllegalStateException("Fragment image pixel budget exceeded");
        }
        return view;
    }

    /** Не пытаемся захватывать отдельные поверхности, WebView, защищённое видео или чужие окна. */
    private static void requireDrawableTree(View root) {
        ArrayDeque<View> pending = new ArrayDeque<>();
        pending.add(root);
        int visited = 0;
        while (!pending.isEmpty()) {
            View view = pending.removeFirst();
            if (++visited > MAX_VIEWS || view instanceof SurfaceView || view instanceof TextureView
                    || view instanceof WebView) {
                throw new IllegalStateException("Unsupported Fragment View tree");
            }
            if (view instanceof ViewGroup) {
                ViewGroup group = (ViewGroup) view;
                int count = group.getChildCount();
                if ((long) visited + pending.size() + count > MAX_VIEWS) {
                    throw new IllegalStateException("Fragment View tree budget exceeded");
                }
                for (int i = 0; i < count; i++) pending.addLast(group.getChildAt(i));
            }
        }
    }

    /** Ограничиваем PNG до передачи в память; не пишем на диск даже при ошибке. */
    private static final class BoundedPng extends OutputStream {
        private final ByteArrayOutputStream data = new ByteArrayOutputStream();
        private void reserve(int length) {
            if (length < 0 || length > MAX_PNG_BYTES - data.size()) {
                throw new IllegalStateException("Fragment PNG byte budget exceeded");
            }
        }
        @Override public void write(int value) {
            reserve(1);
            data.write(value);
        }
        @Override public void write(byte[] bytes, int offset, int length) {
            reserve(length);
            data.write(bytes, offset, length);
        }
        byte[] bytes() { return data.toByteArray(); }
    }

    /**
     * Один явно выбранный объект Fragment: наблюдение и его ID из одного обхода,
     * программная отрисовка локального View, не снимок композитора и не доказательство видимости.
     * Вызов только из собственного разрешённого debug-действия на главном потоке.
     */
    public static FragmentImage captureFragmentView(FragmentActivity activity, Fragment fragment) {
        requireActivity(activity);
        View view = requireView(activity, fragment);
        requireDrawableTree(view);
        ScreenObservation.Selection selected = ScreenObservation.captureSelected(UUID.randomUUID().toString(),
                activity.getPackageName(), Process.myPid(), System.currentTimeMillis(),
                Collections.singletonList(activity), access(activity), fragment);
        if (requireView(activity, fragment) != view) throw new IllegalStateException("Fragment View changed");
        requireDrawableTree(view);
        Bitmap bitmap = Bitmap.createBitmap(view.getWidth(), view.getHeight(), Bitmap.Config.ARGB_8888);
        try {
            view.draw(new Canvas(bitmap));
            if (requireView(activity, fragment) != view) throw new IllegalStateException("Fragment View changed");
            BoundedPng png = new BoundedPng();
            if (!bitmap.compress(Bitmap.CompressFormat.PNG, 100, png)) {
                throw new IllegalStateException("Fragment PNG encoding failed");
            }
            return new FragmentImage(selected, png.bytes());
        } finally {
            bitmap.recycle();
        }
    }
}
