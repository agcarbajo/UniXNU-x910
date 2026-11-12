#!/usr/bin/env python3
"""Source edit for translator patch 0040 (padded rows in place, opt-in M2V_PADDED_IN_PLACE=1): run once on the translator source."""
import pathlib
p = pathlib.Path.home() / 'x910-build/27/UniXNU-ipados27/.cache/gpu-reference/metal2vulkan/crates/metal2vulkan-runtime/src/linear_plan.rs'
s = p.read_text()
old = '''        && texels_alone(layout, image.subresource, image.array_pitch)
        && image.size <= room
}'''
new = '''        && (texels_alone(layout, image.subresource, image.array_pitch)
            || padded_alone(layout, image.subresource, room))
        && image.size <= room
}

/// X910 (0040): with `M2V_PADDED_IN_PLACE=1` in a process's environment, a one-slice texture whose
/// rows lie with bytes between them aliases a linear image whose subresource ends within the
/// buffer. Those are the rows `HostPageTexturePolicy::InPlaceWrites` lets an image hold (it lifts
/// `holding`'s refusal before any image is made, a written texture's only where its tile stores
/// stay within its rows and the buffer, `tile_store_fits`), yet `texels_alone` refused every one,
/// so each was a shadow: a copy in, a copy back and a merge around every pass that drew into it, in
/// every frame of an animation (a window server's icons and snapshots, 52 to 1850 texels wide, rows
/// padded to 64 bytes). The bytes such an image holds past the texels are the rows' padding, which
/// the policy gives up, and the last row's, which lie within the buffer.
fn padded_alone(layout: &BufferLayout, size: u64, room: u64) -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| std::env::var_os("M2V_PADDED_IN_PLACE").is_some_and(|v| v == "1"))
        && layout.slices == 1
        && layout.shared_bytes() == 0
        && apart(layout).0
        && size <= room
}'''
assert s.count(old) == 1, 'anchor'
p.write_text(s.replace(old, new))
print('0040 edit applied')
