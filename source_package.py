"""Build a source-only archive using the release source allowlist."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import re
ROOT = Path(__file__).resolve().parent
NAMES = """licenses/GPL-3.0-only.txt
licenses/LGPL-3.0-only.txt
licenses/NOTICE.txt
.gitignore
appearance.py
batch_capacity.py
browsing.py
build.ps1
canvas.py
catalog_details.py
controls.py
desktop.py
details_ui.py
docs/3.1.md
docs/3.2.md
focus.py
gallery_tools.py
gallery_view.py
jobs.py
legacy_rules.py
library.py
make_msi.py
model_backends.py
model_library.py
onboarding.py
package_assets.py
photo_files.py
photo_metadata.py
photo_search.py
PLAN.md
portable.py
preferences.py
README.md
recognition_queue.py
requirements.txt
review.py
search_dates.py
Setup.cs
sidebar.py
similar_ui.py
similarity.py
source_package.py
studio.py
task_center.py
task_log.py
tests/batch_stress.py
tests/details_smoke.py
tests/guide_smoke.py
tests/large_canvas.py
tests/msi_dialog.py
tests/preview.py
tests/review_smoke.py
tests/scene_probe.py
tests/search_scale_smoke.py
tests/smoke.py
tests/studio_smoke.py
tests/task_smoke.py
tests/test_batch.py
tests/test_classification.py
tests/test_desktop.py
tests/test_details.py
tests/test_integrity.py
tests/test_local_models.py
tests/test_release.py
tests/test_scene_rules.py
tests/test_search.py
tests/top_level_smoke.py
tests/upgrade_msi.py
tests/verify_package.py
tests/workspace_smoke.py
vision.py
widgets.py
workspace.py
发布验证-3.0.0.md
桌面版.md""".splitlines()
DEST = ROOT / 'dist' / 'Shiguang-Source-3.2.0.zip'
DEST.parent.mkdir(exist_ok=True)
with ZipFile(DEST, 'w', ZIP_DEFLATED) as z:
    for name in NAMES:
        p = ROOT / name
        if p.is_symlink() or not p.resolve().is_relative_to(ROOT):
            raise ValueError(name)
        data = p.read_text('utf-8')
        if re.search(r'(?i)[A-Z]:[\\/]Users[\\/]|BEGIN (RSA |EC )?PRIVATE KEY', data):
            raise ValueError(name)
        z.writestr('Shiguang/' + name, data)
with ZipFile(DEST) as z:
    assert z.testzip() is None
    print(len(z.namelist()), 'source files verified')