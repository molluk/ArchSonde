// SPDX-License-Identifier: Apache-2.0
package io.archsonde.screen;

import android.content.pm.ApplicationInfo;
import android.os.Looper;
import android.os.Process;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;
import java.util.Collections;
import java.util.List;
import java.util.UUID;

/** Явный debug-only вызов для одной живой AndroidX Activity. */
public final class AndroidXScreenCapture {
    private AndroidXScreenCapture() {}

    public static String capture(FragmentActivity activity) {
        if (activity == null || (activity.getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) == 0) {
            throw new IllegalStateException("Debuggable application required");
        }
        if (Looper.myLooper() != Looper.getMainLooper() || activity.isDestroyed()) {
            throw new IllegalStateException("Live activity on main thread required");
        }
        return ScreenObservation.capture(UUID.randomUUID().toString(), activity.getPackageName(),
                Process.myPid(), System.currentTimeMillis(), Collections.singletonList(activity),
                new ScreenObservation.Access() {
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
                });
    }
}
