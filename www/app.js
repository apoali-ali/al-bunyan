const $ = s => document.querySelector(s);

const SURAH_NAMES = [
  "الفاتحة","البقرة","آل عمران","النساء","المائدة","الأنعام",
  "الأعراف","الأنفال","التوبة","يونس","هود","يوسف","الرعد",
  "إبراهيم","الحجر","النحل","الإسراء","الكهف","مريم","طه",
  "الأنبياء","الحج","المؤمنون","النور","الفرقان","الشعراء",
  "النمل","القصص","العنكبوت","الروم","لقمان","السجدة","الأحزاب",
  "سبأ","فاطر","يس","الصافات","ص","الزمر","غافر","فصلت",
  "الشورى","الزخرف","الدخان","الجاثية","الأحقاف","محمد","الفتح",
  "الحجرات","ق","الذاريات","الطور","النجم","القمر","الرحمن",
  "الواقعة","الحديد","المجادلة","الحشر","الممتحنة","الصف",
  "الجمعة","المنافقون","التغابن","الطلاق","التحريم","الملك",
  "القلم","الحاقة","المعارج","نوح","الجن","المزمل","المدثر",
  "القيامة","الإنسان","المرسلات","النبأ","النازعات","عبس",
  "التكوير","الانفطار","المطففين","الانشقاق","البروج","الطارق",
  "الأعلى","الغاشية","الفجر","البلد","الشمس","الليل","الضحى",
  "الشرح","التين","العلق","القدر","البينة","الزلزلة","العاديات",
  "القارعة","التكاثر","العصر","الهمزة","الفيل","قريش","الماعون",
  "الكوثر","الكافرون","النصر","المسد","الإخلاص","الفلق","الناس"
];

let data = {
  tracks: [],
  tasks: JSON.parse(localStorage.tasks || "[]"),
  projects: JSON.parse(localStorage.projects || "[]"),
  profile: localStorage.profile || ""
};

let quranVerses = [];
let verseByRef = new Map();
let currentTrackId = null;

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;",
    '"': "&quot;", "'": "&#39;"
  }[c]));
}

function save() {
  localStorage.tasks = JSON.stringify(data.tasks);
  localStorage.projects = JSON.stringify(data.projects);
  localStorage.profile = data.profile;
}

async function init() {
  const [tracksResponse, quranResponse] = await Promise.all([
    fetch("data/tracks.json"),
    fetch("data/quran-verses.json")
  ]);

  if (!tracksResponse.ok || !quranResponse.ok) {
    throw new Error("تعذر تحميل بيانات المسارات أو القرآن.");
  }

  data.tracks = (await tracksResponse.json()).tracks;
  const quran = await quranResponse.json();

  if (!Array.isArray(quran.verses) || quran.verses.length !== 6236) {
    throw new Error("عدد الآيات في المصدر غير مطابق.");
  }

  quranVerses = quran.verses;
  verseByRef = new Map(quranVerses.map(v => [`${v.s}:${v.a}`, v]));

  renderTracks();
  renderTasks();
  renderProjects();
  $("#profileText").value = data.profile;
  updateProgress();
}

function renderTracks(filter = "") {
  const host = $("#tracks");
  host.replaceChildren();

  data.tracks
    .filter(t => (t.name + t.goal).includes(filter))
    .forEach((t, i) => {
      const el = document.createElement("article");
      el.className = "track";
      el.innerHTML = `
        <div class="num">المسار ${String(i + 1).padStart(2, "0")}</div>
        <h3>${esc(t.name)}</h3>
        <p>${esc(t.goal)}</p>
        <div class="chips">
          ${t.links.slice(0, 3).map(id => {
            const linked = data.tracks.find(x => x.id === id);
            return `<span class="chip">${esc(linked?.name || "مسار مترابط")}</span>`;
          }).join("")}
        </div>`;
      el.onclick = () => showTrack(t.id);
      host.append(el);
    });
}

function getReferenceRange(ref) {
  const surahNumber = SURAH_NAMES.indexOf(ref.surah) + 1;
  const match = String(ref.ayah).match(/(\d+)\s*[–—-]\s*(\d+)/);
  const single = String(ref.ayah).match(/^\s*(\d+)\s*$/);

  if (!surahNumber) return null;

  const start = match ? Number(match[1]) : single ? Number(single[1]) : 0;
  const end = match ? Number(match[2]) : start;

  if (!start || end < start) return null;

  const verses = [];
  for (let a = start; a <= end; a++) {
    const verse = verseByRef.get(`${surahNumber}:${a}`);
    if (!verse) return null;
    verses.push(verse);
  }

  return { surahNumber, start, end, verses };
}

function showTrack(id) {
  currentTrackId = id;
  const t = data.tracks.find(x => x.id === id);
  if (!t) return;

  const linked = t.links
    .map(linkId => data.tracks.find(x => x.id === linkId))
    .filter(Boolean);

  const refsHtml = (t.refs || []).map((ref, i) => `
    <div class="ref">
      <button type="button" class="qm-reference-button"
        data-open-ref="${i}">
        <strong>${esc(ref.surah)} · ${esc(ref.ayah)}</strong>
        <span aria-hidden="true"> ← عرض الآيات</span>
      </button>
      <p>${esc(ref.note)}</p>
      <button type="button" class="primary"
        data-add-ref-task="${i}">
        أضف مهمة استقرائية لهذا المرجع
      </button>
    </div>
  `).join("");

  $("#detailBody").innerHTML = `
    <span class="eyebrow">دليل المسار</span>
    <h2>${esc(t.name)}</h2>
    <h3>الغاية</h3>
    <p>${esc(t.goal)}</p>
    <h3>النص التوجيهي</h3>
    <p>${esc(t.guidance)}</p>
    <h3>خطوات التطبيق</h3>
    <ol>${t.steps.map(x => `<li>${esc(x)}</li>`).join("")}</ol>
    <h3>المسارات المرتبطة</h3>
    <div class="chips">
      ${linked.map(x => `<button class="chip" data-link="${esc(x.id)}">${esc(x.name)}</button>`).join("")}
    </div>
    <h3>مداخل المرجعية القرآنية</h3>
    ${refsHtml}
    <p><small>هذه مداخل أولية للاستقراء، وليست استقراءً شاملاً أو اعتماداً تفسيرياً نهائياً.</small></p>
    <button class="primary" id="addTrackTask">
      أضف خطوة من هذا المسار إلى مهامي
    </button>
  `;

  $("#detail").classList.remove("hidden");

  $("#detailBody").querySelectorAll("[data-link]").forEach(b => {
    b.onclick = () => showTrack(b.dataset.link);
  });

  $("#detailBody").querySelectorAll("[data-open-ref]").forEach(b => {
    b.onclick = () => showVerse(id, Number(b.dataset.openRef));
  });

  $("#detailBody").querySelectorAll("[data-add-ref-task]").forEach(b => {
    b.onclick = () => addReferenceTask(id, Number(b.dataset.addRefTask));
  });

  $("#addTrackTask").onclick = () => {
    addTrackTask(id);
  };
}

function showVerse(trackId, refIndex) {
  const track = data.tracks.find(x => x.id === trackId);
  const ref = track?.refs?.[refIndex];
  if (!track || !ref) return;

  const range = getReferenceRange(ref);
  if (!range) {
    alert("تعذر مطابقة هذا المرجع مع مصدر القرآن. راجع اسم السورة أو أرقام الآيات.");
    return;
  }

  const contextStart = Math.max(1, range.start - 1);
  const contextEnd = range.end + 1;
  const context = [];

  for (let a = contextStart; a <= contextEnd; a++) {
    const v = verseByRef.get(`${range.surahNumber}:${a}`);
    if (v) context.push(v);
  }

  $("#detailBody").innerHTML = `
    <button type="button" class="ghost" id="backToTrack">العودة إلى المسار</button>
    <span class="eyebrow">المرجعية القرآنية · ${esc(track.name)}</span>
    <h2>${esc(ref.surah)} · ${esc(ref.ayah)}</h2>
    <p>${esc(ref.note)}</p>
    <div class="qm-quran-verses">
      ${context.map(v => {
        const isReference = v.a >= range.start && v.a <= range.end;
        return `
          <article class="qm-quran-verse ${isReference ? "qm-reference-selected" : ""}">
            <div class="qm-quran-ref">${esc(ref.surah)} · ${v.a}</div>
            <p>${esc(v.t.replace(/^\uFEFF/, ""))}</p>
          </article>`;
      }).join("")}
    </div>
    <p><small>النص من المصدر القرآني المحلي. التحديد يبيّن الآيات الداخلة في المدخل المرجعي، ولا يمثل تفسيراً لها.</small></p>
    <button class="primary" id="addVerseTask">
      أضف مهمة استقرائية مرتبطة بهذه الآيات
    </button>
  `;

  $("#backToTrack").onclick = () => showTrack(trackId);
  $("#addVerseTask").onclick = () => addReferenceTask(trackId, refIndex);
}

function addTask(task) {
  const duplicate = data.tasks.some(x =>
    x.trackId === task.trackId &&
    x.reference === task.reference &&
    x.text === task.text
  );

  if (duplicate) {
    alert("هذه المهمة موجودة بالفعل في قائمة مهامك.");
    return;
  }

  data.tasks.push({
    ...task,
    done: false,
    createdAt: new Date().toISOString()
  });

  save();
  renderTasks();
  updateProgress();
  $("#detail").classList.add("hidden");
}

function addReferenceTask(trackId, refIndex) {
  const track = data.tracks.find(x => x.id === trackId);
  const ref = track?.refs?.[refIndex];
  if (!track || !ref) return;

  const range = getReferenceRange(ref);
  if (!range) {
    alert("تعذر إنشاء المهمة لأن المرجع لم يطابق مصدر القرآن.");
    return;
  }

  addTask({
    text: `${track.name}: استقراء ${ref.surah} ${ref.ayah} — ${ref.note}`,
    trackId: track.id,
    trackName: track.name,
    reference: `${range.surahNumber}:${range.start}-${range.end}`,
    referenceLabel: `${ref.surah} · ${ref.ayah}`,
    referenceNote: ref.note,
    taskType: "QURAN_INQUIRY"
  });
}

function addTrackTask(trackId) {
  const track = data.tracks.find(x => x.id === trackId);
  if (!track) return;

  addTask({
    text: `${track.name}: ${track.steps[0]}`,
    trackId: track.id,
    trackName: track.name,
    references: (track.refs || []).map(ref => ({
      surah: ref.surah,
      ayah: ref.ayah,
      note: ref.note
    })),
    taskType: "TRACK_STEP"
  });
}

function renderTasks() {
  const host = $("#tasks");

  if (!data.tasks.length) {
    host.innerHTML = '<p class="muted">لا توجد مهام بعد.</p>';
    return;
  }

  host.innerHTML = data.tasks.map((task, i) => `
    <div class="entry">
      <label>
        <input type="checkbox" data-task="${i}" ${task.done ? "checked" : ""}>
        <span class="${task.done ? "done" : ""}">${esc(task.text)}</span>
      </label>
      ${task.referenceLabel ? `
        <button type="button" class="ghost" data-task-ref="${i}">
          ${esc(task.referenceLabel)} · فتح المرجع
        </button>` : ""}
      ${task.trackName ? `<small>${esc(task.trackName)}</small>` : ""}
    </div>
  `).join("");

  host.querySelectorAll("[data-task]").forEach(c => {
    c.onchange = () => {
      data.tasks[Number(c.dataset.task)].done = c.checked;
      save();
      renderTasks();
      updateProgress();
    };
  });

  host.querySelectorAll("[data-task-ref]").forEach(b => {
    b.onclick = () => {
      const task = data.tasks[Number(b.dataset.taskRef)];
      if (!task?.reference) return;

      const match = task.reference.match(/^(\d{1,3}):(\d{1,3})(?:-(\d{1,3}))?$/);
      if (!match) return;

      const surah = Number(match[1]);
      const first = Number(match[2]);
      const last = Number(match[3] || match[2]);
      if (last < first || last - first > 200) return;

      const verses = [];
      for (let ayah = first; ayah <= last; ayah++) {
        const verse = verseByRef.get(`${surah}:${ayah}`);
        if (verse) verses.push(verse);
      }

      const missing = last - first + 1 - verses.length;

      $("#detailBody").innerHTML = `
        <h2>${esc(task.referenceLabel || "المرجع القرآني")}</h2>
        <div class="qm-quran-verses">
          ${verses.map(v => `
            <article class="qm-quran-verse">
              <span class="qm-quran-ref">${esc(String(v.s))} : ${esc(String(v.a))}</span>
              <p>${esc(v.t.replace(/^\uFEFF/, ""))}</p>
            </article>
          `).join("")}
        </div>
        ${missing ? `<p class="qm-reference-warning">تعذر العثور على ${missing} آية من النطاق.</p>` : ""}
        <p class="qm-reference-selected">${esc(task.text || "")}</p>
        <button class="ghost" id="closeTaskReference" type="button">إغلاق</button>
      `;
      $("#detail").classList.remove("hidden");
      $("#closeTaskReference").onclick = () =>
        $("#detail").classList.add("hidden");
    };
  });
}

function renderProjects() {
  $("#projects").innerHTML = data.projects.length
    ? data.projects.map((p, i) => `
      <div class="entry">
        <span>◆ ${esc(p)}</span>
        <button class="ghost" data-del="${i}">حذف</button>
      </div>`).join("")
    : '<p class="muted">لم تضف مشاريع بعد.</p>';

  $("#projects").querySelectorAll("[data-del]").forEach(b => {
    b.onclick = () => {
      data.projects.splice(Number(b.dataset.del), 1);
      save();
      renderProjects();
    };
  });
}

function updateProgress() {
  const done = data.tasks.filter(x => x.done).length;
  $("#progressText").textContent =
    `${done} من ${data.tasks.length} مهمة مكتملة`;
}

$("#search").oninput = e => renderTracks(e.target.value.trim());

$("#taskForm").onsubmit = e => {
  e.preventDefault();
  const value = $("#taskInput").value.trim();
  if (!value) return;

  data.tasks.push({ text: value, done: false });
  $("#taskInput").value = "";
  save();
  renderTasks();
  updateProgress();
};

$("#projectForm").onsubmit = e => {
  e.preventDefault();
  const value = $("#projectInput").value.trim();
  if (!value) return;

  data.projects.push(value);
  $("#projectInput").value = "";
  save();
  renderProjects();
};

$("#profileBtn").onclick = () => $("#profile").classList.remove("hidden");
$("#closeProfile").onclick = () => $("#profile").classList.add("hidden");

$("#saveProfile").onclick = () => {
  data.profile = $("#profileText").value;
  save();
  $("#profile").classList.add("hidden");
};

$("#closeDetail").onclick = () => $("#detail").classList.add("hidden");
$("#detail").onclick = e => {
  if (e.target.id === "detail") $("#detail").classList.add("hidden");
};

$("#startBtn").onclick = () =>
  document.querySelector(".section").scrollIntoView({ behavior: "smooth" });

init().catch(error => {
  console.error(error);
  alert("تعذر تهيئة التطبيق: " + error.message);
});

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () =>
    navigator.serviceWorker.register("./sw.js").catch(console.error)
  );
}
