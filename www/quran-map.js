
(() => {
  "use strict";
  const $ = (tag, cls, txt) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (txt !== undefined) e.textContent = txt;
    return e;
  };
  const norm = s => (s || "").normalize("NFKD")
    .replace(/[\u064B-\u065F\u0670\u0640]/g, "")
    .replace(/[أإآٱ]/g, "ا").replace(/ى/g, "ي")
    .replace(/[^\u0621-\u064A0-9\s]/g, " ")
    .replace(/\s+/g, " ").trim().toLowerCase();

  const launcher = $("button", "qm-launcher", "الخريطة القرآنية");
  launcher.type = "button";
  launcher.setAttribute("aria-label", "فتح الخريطة القرآنية");
  document.body.appendChild(launcher);

  const panel = $("section", "qm-panel");
  panel.dir = "rtl";
  panel.setAttribute("aria-label", "مستكشف الخريطة القرآنية");
  panel.hidden = true;

  const head = $("div", "qm-head");
  const heading = $("div");
  heading.append($("h2", "", "الخريطة القرآنية"),
    $("p", "qm-sub", "استكشاف النص والسياق — دون تصنيف آلي للموضوعات"));
  const close = $("button", "qm-close", "إغلاق");
  close.type = "button";
  close.addEventListener("click", () => panel.hidden = true);
  head.append(heading, close);

  const search = $("input", "qm-search");
  search.type = "search";
  search.placeholder = "ابحث في نص القرآن أو اكتب رقم السورة:الآية";
  search.autocomplete = "off";
  search.setAttribute("aria-label", "البحث في القرآن");

  const status = $("div", "qm-status", "جارٍ تحميل سجل الآيات...");
  const results = $("div", "qm-results");
  const detail = $("div", "qm-detail", "اختر آية لعرض سياقها.");
  const tabs = $("div", "qm-tabs");
  const versesTab = $("button", "qm-tab active", "الآيات");
  const topicsTab = $("button", "qm-tab", "الموضوعات");
  const relationsTab = $("button", "qm-tab", "العلاقات");
  [versesTab, topicsTab, relationsTab].forEach(b => b.type = "button");
  tabs.append(versesTab, topicsTab, relationsTab);

  panel.append(head, search, status, tabs, results, detail);
  document.body.appendChild(panel);

  let all = [];
  let active = "verses";
  function showMessage(message) {
    results.replaceChildren($("p", "qm-empty", message));
  }
  function render(list) {
    results.replaceChildren();
    if (!list.length) return showMessage("لا توجد نتائج مطابقة.");
    const frag = document.createDocumentFragment();
    for (const v of list.slice(0, 80)) {
      const b = $("button", "qm-result");
      b.type = "button";
      const label = $("span", "qm-ref", `سورة ${v.s} · آية ${v.a}`);
      const text = $("span", "qm-verse", v.t);
      b.append(label, text);
      b.addEventListener("click", () => showContext(v));
      frag.appendChild(b);
    }
    results.appendChild(frag);
    status.textContent = `عدد النتائج المعروضة: ${Math.min(list.length, 80)} من ${list.length}`;
  }
  function showContext(v) {
    const same = all.filter(x => x.s === v.s);
    const pos = same.findIndex(x => x.i === v.i);
    const box = $("div", "qm-context");
    box.append($("h3", "", `سورة ${v.s} · الآية ${v.a}`));
    for (const x of same.slice(Math.max(0, pos - 2), pos + 3)) {
      const p = $("p", x.i === v.i ? "qm-current" : "qm-context-verse");
      p.append($("small", "", `${x.s}:${x.a}`), document.createTextNode(" " + x.t));
      box.appendChild(p);
    }
    detail.replaceChildren(box);
  }
  function runSearch() {
    if (active !== "verses") return;
    const q = search.value.trim();
    if (!q) {
      status.textContent = `السجل الكامل: ${all.length} آية`;
      return showMessage("ابدأ بكتابة كلمة أو عبارة أو رقم السورة والآية.");
    }
    const ref = q.match(/^(\d{1,3})\s*[:：/]\s*(\d{1,3})$/);
    if (ref) {
      const v = all.find(x => x.s === +ref[1] && x.a === +ref[2]);
      return v ? render([v]) : showMessage("لم يُعثر على هذه الآية.");
    }
    const needle = norm(q);
    if (!needle) return showMessage("أدخل نصاً صالحاً للبحث.");
    const found = all.filter(v => norm(v.t).includes(needle));
    render(found);
  }

  search.addEventListener("input", runSearch);
  versesTab.addEventListener("click", () => {
    active = "verses";
    versesTab.classList.add("active");
    topicsTab.classList.remove("active");
    relationsTab.classList.remove("active");
    search.hidden = false;
    detail.hidden = false;
    runSearch();
  });
  topicsTab.addEventListener("click", () => {
    active = "topics";
    topicsTab.classList.add("active");
    versesTab.classList.remove("active");
    relationsTab.classList.remove("active");
    search.hidden = true;
    detail.hidden = true;
    showMessage("سجل الموضوعات مفتوح للبناء والمراجعة البشرية. لم تُعتمد تصنيفات موضوعية آلية.");
  });
  relationsTab.addEventListener("click", () => {
    active = "relations";
    relationsTab.classList.add("active");
    versesTab.classList.remove("active");
    topicsTab.classList.remove("active");
    search.hidden = true;
    detail.hidden = true;
    showMessage("العلاقات اللفظية والتراكيب إشارات استكشافية، وليست دليلاً كافياً على وحدة الموضوع أو المعنى. ستُعرض بعد تجهيز طبقة الاستعلام والمراجعة.");
  });

  launcher.addEventListener("click", async () => {
    panel.hidden = false;
    launcher.hidden = true;
    if (all.length) return;
    try {
      const response = await fetch("./data/quran-verses.json");
      if (!response.ok) throw new Error("تعذر قراءة سجل القرآن");
      const data = await response.json();
      if (!data.verses || data.verses.length !== 6236) throw new Error("عدد الآيات غير مطابق");
      all = data.verses;
      status.textContent = `تم تحميل ${all.length} آية من النسخة المحلية.`;
      showMessage("ابحث بكلمة أو عبارة، أو اكتب مثلاً 2:255.");
    } catch (e) {
      status.textContent = "تعذر تحميل بيانات القرآن: " + e.message;
    }
  });
  close.addEventListener("click", () => launcher.hidden = false);
})();
