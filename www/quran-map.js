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
    .replace(/[أإآٱ]/g, "ا")
    .replace(/ى/g, "ي")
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
  heading.append(
    $("h2", "", "الخريطة القرآنية"),
    $("p", "qm-sub", "استكشاف النص والمفردات والعلاقات المرشحة دون اعتماد دلالي آلي")
  );

  const close = $("button", "qm-close", "إغلاق");
  close.type = "button";
  close.addEventListener("click", () => {
    panel.hidden = true;
    launcher.hidden = false;
  });
  head.append(heading, close);

  const search = $("input", "qm-search");
  search.type = "search";
  search.placeholder = "ابحث في القرآن أو اكتب رقم السورة:الآية";
  search.autocomplete = "off";
  search.setAttribute("aria-label", "البحث في القرآن");

  const status = $("div", "qm-status", "جارٍ تحميل البيانات المحلية...");
  const tabs = $("div", "qm-tabs");
  const versesTab = $("button", "qm-tab active", "الآيات");
  const topicsTab = $("button", "qm-tab", "المفردات والمرشحات");
  const relationsTab = $("button", "qm-tab", "العلاقات");
  [versesTab, topicsTab, relationsTab].forEach(b => b.type = "button");
  tabs.append(versesTab, topicsTab, relationsTab);

  const results = $("div", "qm-results");
  const detail = $("div", "qm-detail", "اختر آية أو مفردة لعرض التفاصيل.");
  panel.append(head, search, status, tabs, results, detail);
  document.body.appendChild(panel);

  let all = [];
  let mapData = null;
  let active = "verses";

  const byIndex = new Map();

  function message(msg) {
    results.replaceChildren($("p", "qm-empty", msg));
  }

  function setStatus(msg) {
    status.textContent = msg;
  }

  function setTab(name) {
    active = name;
    versesTab.classList.toggle("active", name === "verses");
    topicsTab.classList.toggle("active", name === "topics");
    relationsTab.classList.toggle("active", name === "relations");
    search.hidden = name !== "verses";
    detail.hidden = false;
    detail.replaceChildren();
  }

  function verseButton(v, parent = results) {
    const b = $("button", "qm-result");
    b.type = "button";
    b.append(
      $("span", "qm-ref", `سورة ${v.s} · آية ${v.a}`),
      $("span", "qm-verse", v.t)
    );
    b.addEventListener("click", () => showContext(v));
    parent.appendChild(b);
    return b;
  }

  function showContext(v) {
    const same = all.filter(x => x.s === v.s);
    const pos = same.findIndex(x => x.i === v.i);
    const box = $("div", "qm-context");
    box.append($("h3", "", `سورة ${v.s} · الآية ${v.a}`));

    for (const x of same.slice(Math.max(0, pos - 2), pos + 3)) {
      const p = $("p", x.i === v.i ? "qm-current" : "qm-context-verse");
      p.append(
        $("small", "", `${x.s}:${x.a}`),
        document.createTextNode(" " + x.t)
      );
      box.appendChild(p);
    }

    const relationButton = $("button", "qm-action", "استكشاف العلاقات اللفظية لهذه الآية");
    relationButton.type = "button";
    relationButton.addEventListener("click", () => showRelations(v));
    box.appendChild(relationButton);

    detail.replaceChildren(box);
  }

  function renderVerses(list) {
    results.replaceChildren();
    if (!list.length) return message("لا توجد نتائج مطابقة.");

    const frag = document.createDocumentFragment();
    for (const v of list.slice(0, 80)) {
      const b = $("button", "qm-result");
      b.type = "button";
      b.append(
        $("span", "qm-ref", `سورة ${v.s} · آية ${v.a}`),
        $("span", "qm-verse", v.t)
      );
      b.addEventListener("click", () => showContext(v));
      frag.appendChild(b);
    }
    results.appendChild(frag);
    setStatus(`عدد النتائج المعروضة: ${Math.min(list.length, 80)} من ${list.length}`);
  }

  function runSearch() {
    if (active !== "verses" || !all.length) return;
    const q = search.value.trim();

    if (!q) {
      setStatus(`السجل الكامل: ${all.length} آية`);
      return message("ابدأ بكتابة كلمة أو عبارة أو رقم السورة والآية.");
    }

    const ref = q.match(/^(\d{1,3})\s*[:：/]\s*(\d{1,3})$/);
    if (ref) {
      const v = all.find(x => x.s === +ref[1] && x.a === +ref[2]);
      return v ? renderVerses([v]) : message("لم يُعثر على هذه الآية.");
    }

    const needle = norm(q);
    if (!needle) return message("أدخل نصاً صالحاً للبحث.");

    renderVerses(all.filter(v => norm(v.t).includes(needle)));
  }

  function showTopics() {
    setTab("topics");
    results.replaceChildren();

    const intro = $("div", "qm-notice",
      "هذا مستكشف للمفردات والمرشحات اللفظية. لا تمثل المفردة موضوعاً قرآنياً معتمداً، ولا يثبت تكررها وحدة المعنى.");
    results.appendChild(intro);

    const input = $("input", "qm-search");
    input.type = "search";
    input.placeholder = "ابحث عن مفردة في فهرس المرشحات...";
    input.autocomplete = "off";
    results.appendChild(input);

    const list = $("div", "qm-topic-list");
    results.appendChild(list);

    function draw(query) {
      list.replaceChildren();
      const q = norm(query);
      const matches = mapData.terms.filter(t => !q || norm(t.k).includes(q));
      const shown = matches.slice(0, 100);

      setStatus(`المرشحات اللفظية: ${mapData.terms.length.toLocaleString("ar")} · المعروض: ${shown.length}`);

      if (!shown.length) {
        list.appendChild($("p", "qm-empty", "لا توجد مفردات مطابقة."));
        return;
      }

      for (const t of shown) {
        const b = $("button", "qm-result qm-topic-item");
        b.type = "button";
        b.append(
          $("span", "qm-ref", t.k),
          $("span", "qm-verse",
            `الورود: ${t.o} · الآيات: ${t.v} · التوزيع: ${t.f}`)
        );
        b.addEventListener("click", () => showTerm(t));
        list.appendChild(b);
      }
    }

    input.addEventListener("input", () => draw(input.value));
    draw("");
  }

  function showTerm(term) {
    const box = $("div", "qm-context");
    box.append(
      $("h3", "", `المفردة: ${term.k}`),
      $("p", "qm-meta", `إجمالي الورود: ${term.o} · عدد الآيات: ${term.v}`),
      $("p", "qm-meta", `فئة التوزيع: ${term.f}`),
      $("p", "qm-meta", "هذه بيانات لفظية محسوبة، وليست تصنيفاً دلالياً.")
    );

    const verses = $("div", "qm-topic-list");
    for (const posting of term.p.slice(0, 100)) {
      const v = byIndex.get(posting[0]);
      if (!v) continue;
      const b = $("button", "qm-result");
      b.type = "button";
      b.append(
        $("span", "qm-ref", `${v.s}:${v.a} · مرات الورود في الآية: ${posting[1]}`),
        $("span", "qm-verse", v.t)
      );
      b.addEventListener("click", () => showContext(v));
      verses.appendChild(b);
    }
    box.appendChild(verses);
    detail.replaceChildren(box);
  }

  function showRelations(v) {
    setTab("relations");
    search.value = `${v.s}:${v.a}`;
    results.replaceChildren();

    const list = mapData.relations[String(v.i)] || [];
    const intro = $("div", "qm-notice",
      `الآية ${v.s}:${v.a}. النتائج التالية روابط لفظية مرشحة وليست إثباتاً لوحدة الموضوع أو الدلالة. الحد الأقصى المعروض 8 روابط لهذه الآية.`);
    results.appendChild(intro);

    setStatus(`عدد الروابط المرشحة المعروضة: ${list.length}`);

    if (!list.length) {
      message("لا توجد روابط لفظية مرشحة مسجلة لهذه الآية ضمن حدود الفهرس.");
      return;
    }

    for (const edge of list) {
      const other = byIndex.get(edge.i);
      if (!other) continue;

      const card = $("div", "qm-relation");
      const b = $("button", "qm-result");
      b.type = "button";
      b.append(
        $("span", "qm-ref", `${other.s}:${other.a} · مفردات مشتركة: ${edge.n}`),
        $("span", "qm-verse", other.t)
      );
      b.addEventListener("click", () => showContext(other));

      card.appendChild(b);
      card.appendChild($("p", "qm-meta",
        `نوع الدليل: ${edge.t} · حالة المراجعة: ${edge.r}`));

      const words = $("p", "qm-shared");
      words.appendChild($("strong", "", "المفردات المشتركة: "));
      words.appendChild(document.createTextNode(edge.w.join("، ") || "غير متاحة"));
      card.appendChild(words);
      results.appendChild(card);
    }
  }

  function showCoverage() {
    const coverage = mapData.coverage || {};
    const box = $("div", "qm-notice");
    box.appendChild($("h3", "", "حالة التغطية الموضوعية"));
    box.appendChild($("p", "", `إجمالي الآيات: ${mapData.source_verse_count}`));

    for (const [key, value] of Object.entries(coverage)) {
      box.appendChild($("p", "", `${key}: ${value}`));
    }

    box.appendChild($("p", "",
      "عدم التصنيف فجوة بحثية معلنة، ولا يعني عدم وجود صلة موضوعية."));
    detail.replaceChildren(box);
  }

  function showRelationSearch() {
    setTab("relations");
    results.replaceChildren();

    const intro = $("div", "qm-notice",
      "أدخل مرجع آية لعرض روابطها اللفظية المرشحة. لا تمثل هذه الروابط حكماً دلالياً.");
    results.appendChild(intro);

    const input = $("input", "qm-search");
    input.type = "search";
    input.placeholder = "رقم السورة:رقم الآية، مثال 2:255";
    results.appendChild(input);

    const go = $("button", "qm-action", "عرض العلاقات");
    go.type = "button";
    results.appendChild(go);

    function execute() {
      const m = input.value.trim().match(/^(\d{1,3})\s*[:：/]\s*(\d{1,3})$/);
      if (!m) {
        setStatus("أدخل مرجعاً صحيحاً مثل 2:255.");
        return;
      }
      const v = all.find(x => x.s === +m[1] && x.a === +m[2]);
      if (!v) {
        setStatus("لم يُعثر على الآية.");
        return;
      }
      showRelations(v);
    }

    go.addEventListener("click", execute);
    input.addEventListener("keydown", e => {
      if (e.key === "Enter") execute();
    });
    showCoverage();
  }

  versesTab.addEventListener("click", () => {
    setTab("verses");
    runSearch();
  });
  topicsTab.addEventListener("click", showTopics);
  relationsTab.addEventListener("click", showRelationSearch);
  search.addEventListener("input", runSearch);

  async function loadData() {
    if (all.length && mapData) return;

    try {
      setStatus("جارٍ تحميل سجل القرآن والفهارس المحلية...");
      const [verseResponse, mapResponse] = await Promise.all([
        fetch("./data/quran-verses.json"),
        fetch("./data/quran-map-index.json")
      ]);

      if (!verseResponse.ok || !mapResponse.ok) {
        throw new Error("تعذر تحميل أحد ملفات البيانات المحلية.");
      }

      const [verseData, indexData] = await Promise.all([
        verseResponse.json(),
        mapResponse.json()
      ]);

      if (!verseData.verses || verseData.verses.length !== 6236) {
        throw new Error("عدد الآيات في سجل القرآن غير مطابق.");
      }
      if (indexData.schema_version !== 1 ||
          indexData.source_verse_count !== 6236 ||
          !Array.isArray(indexData.terms) ||
          !indexData.relations) {
        throw new Error("بنية فهرس الخريطة غير مطابقة.");
      }

      all = verseData.verses;
      mapData = indexData;
      for (const v of all) byIndex.set(v.i, v);

      setStatus(`تم تحميل ${all.length.toLocaleString("ar")} آية والفهارس المحلية.`);
      showCoverage();
      runSearch();
    } catch (e) {
      setStatus("تعذر تحميل البيانات: " + e.message);
      message("تحقق من وجود ملفات البيانات المحلية وإعادة بناء التطبيق.");
    }
  }

  launcher.addEventListener("click", async () => {
    panel.hidden = false;
    launcher.hidden = true;
    await loadData();
  });
})();
