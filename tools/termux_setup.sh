#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
cd "$HOME/al-bunyan"
echo "البنيان 0.1 — فحص الملفات"
for f in index.html styles.css app.js manifest.webmanifest sw.js README_AR.md .github/workflows/android-apk.yml; do
  test -s "$f" || { echo "ملف مفقود: $f"; exit 1; }
done
echo "نجح فحص ملفات التطبيق."
echo "لتشغيله الآن نفّذ: python -m http.server 8765"
echo "ثم افتح: http://127.0.0.1:8765"
