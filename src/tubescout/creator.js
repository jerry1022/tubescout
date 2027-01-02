"use strict";
const $ = (s) => document.querySelector(s),
  main = $("main"),
  day = 86400000,
  fmt = (n) =>
    Number.isFinite(n) ? Math.round(n).toLocaleString("zh-TW") : "—",
  date = (t) => new Date(t).toISOString().slice(0, 10);
function el(p, tag, text, props = {}) {
  const n = document.createElement(tag);
  if (text != null) n.textContent = text;
  Object.assign(n, props);
  p.append(n);
  return n;
}
function btn(p, t, f) {
  return el(p, "button", t, { onclick: f });
}
function card(title, p = main) {
  const a = el(p, "article");
  el(a, "h2", title);
  return a;
}
function line(p, a, b) {
  const n = el(p, "div", null, { className: "line" });
  el(n, "span", a);
  el(n, "b", b);
  return n;
}
function input(p, label, value = "", type = "text") {
  const l = el(p, "label", label + " ");
  return el(l, "input", null, { value, type });
}
function select(p, rows, fn) {
  const s = el(p, "select", null, { onchange: () => fn(s.value) });
  for (const [value, t] of rows) el(s, "option", t, { value });
  return s;
}
const grid = (p) => el(p, "div", null, { className: "grid" }),
  row = (p) => el(p, "div", null, { className: "row" });
function save(blob, name) {
  const a = el(main, "a", "", {
    href: URL.createObjectURL(blob),
    download: name,
  });
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
function median(list) {
  let s = list.filter(Number.isFinite).sort((a, b) => a - b);
  return s.length
    ? (s[Math.floor(s.length / 2)] + s[Math.floor((s.length - 1) / 2)]) / 2
    : null;
}
function demo() {
  const result = [];
  for (let d = 0; d < 32; d++)
    ["台灣 AI 研究室", "山海攝影", "AI 工具箱"].forEach((name, i) => {
      const at = Date.now() - (31 - d) * day;
      const videos = Array.from({ length: 6 + Math.floor(d / 8) }, (_, j) => ({
        video: i + "-" + j,
        title: [
          "AI 剪輯 3 招",
          "縮圖實驗",
          "手機攝影",
          "AI 直播",
          "收音教學",
          "剪輯流程",
          "AI 新模型",
          "攝影構圖",
          "AI 剪輯挑戰",
        ][j],
        kind: j % 3 ? "video" : "short",
        duration: j % 3 ? 300 + j * 20 : 45,
        published: date(at - (d + 40 - 8 * j) * day),
        views: Math.round(
          900 * (j + 1) * (i + 1) +
            (j === 3 ? 23000 : 0) +
            d * (j === 3 ? 3 : 120 + i * 40) +
            Math.max(0, d - 23) ** 2 * (j === 8 ? 800 : 2),
        ),
      }));
      result.push({
        channel: name,
        name,
        at: new Date(at).toISOString(),
        videos,
      });
    });
  return result;
}
let data = [],
  cursor = 0,
  isDemo = false,
  tab = 0,
  epoch = 0,
  busy = false,
  topic = "";
const pref = (k, v) =>
  v === undefined
    ? localStorage.getItem("ts5." + k)
    : localStorage.setItem("ts5." + k, v);
let groups = JSON.parse(pref("groups") || "{}"),
  group = pref("group") || "";
function samples() {
  return data.filter((x) => !group || groups[x.channel]?.brand === group);
}
function series(rows = samples()) {
  const m = new Map(),
    earliest = new Map();
  for (const s of rows)
    earliest.set(
      s.channel,
      Math.min(earliest.get(s.channel) ?? Infinity, Date.parse(s.at)),
    );
  for (const s of rows)
    for (const v of s.videos) {
      if (v.views == null) continue;
      const id = s.channel + "|" + v.video;
      if (!m.has(id)) m.set(id, []);
      m.get(id).push({
        ...v,
        channel: s.channel,
        name: s.name || s.handle || s.channel,
        t: Date.parse(s.at),
      });
    }
  return [...m.values()].map((h) => {
    h.sort((a, b) => a.t - b.t);
    const v = h.at(-1),
      old = h
        .slice(0, -1)
        .reverse()
        .find((x) => x.t < v.t);
    const rate = old ? ((v.views - old.views) * day) / (v.t - old.t) : null;
    return {
      ...v,
      h,
      rate,
      newVideo: h.length === 1 && earliest.get(v.channel) < v.t,
    };
  });
}
function channels(rows = samples()) {
  return [
    ...new Map(rows.map((s) => [s.channel, s.name || s.handle || s.channel])),
  ];
}
function message(msg) {
  $("#status").textContent = msg;
}
async function sync(reset = false) {
  if (busy) return;
  busy = true;
  $("#sync").disabled = true;
  try {
    let next = reset ? 0 : cursor,
      items = [];
    while (true) {
      const res = await fetch("/api/v1/timeline?after=" + next);
      if (!res.ok) throw Error();
      const r = await res.json();
      items.push(...r.items);
      next = r.cursor;
      if (!r.more) break;
      message("已讀取 " + items.length + " 份快照");
    }
    data = reset ? items : data.concat(items);
    cursor = next;
    isDemo = false;
    if (reset && items.length === 0) group = "";
    show(tab);
  } catch {
    message("離線中 · 仍可使用示範資料及本機工具。");
  } finally {
    busy = false;
    $("#sync").disabled = false;
  }
}
function welcome() {
  const a = el(main, "section");
  el(a, "h2", "開始第一份研究");
  el(
    a,
    "p",
    "① 用示範資料探索工作台　② 加入頻道　③ 至少擷取兩次快照，觀察觀看增速。",
  );
  btn(a, "試用示範資料", () => {
    if (busy) return message("正在同步，請稍後再試。");
    data = demo();
    isDemo = true;
    group = "";
    show(0);
  });
  const b = card("新增追蹤頻道"),
    h = input(b, "頻道", "@");
  btn(
    b,
    "設定追蹤",
    () => (location.href = "/app?follow=" + encodeURIComponent(h.value)),
  );
}
function ranking(videos) {
  return channels()
    .map(([id, name]) => {
      const list = videos.filter((v) => v.channel === id),
        rates = list.filter((v) => v.rate != null);
      return {
        id,
        name,
        rate: rates.length ? rates.reduce((s, v) => s + v.rate, 0) : null,
        n: list.filter((v) => v.newVideo).length,
        count: rates.length,
      };
    })
    .sort((a, b) => (b.rate ?? -Infinity) - (a.rate ?? -Infinity));
}
function benchmarks(videos) {
  const groups = new Map();
  for (const v of videos) {
    const k = v.channel + "|" + v.kind;
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(v);
  }
  const stats = new Map();
  for (const [key, list] of groups)
    stats.set(key, {
      views: median(list.map((v) => v.views)),
      rate: median(list.map((v) => v.rate)),
    });
  return (v) => stats.get(v.channel + "|" + v.kind);
}
function radar() {
  if (!data.length) {
    welcome();
    queue();
    return;
  }
  const videos = series(),
    ranks = ranking(videos),
    lead = videos.filter((v) => v.rate != null).sort((a, b) => b.rate - a.rate);
  const bench = benchmarks(videos);
  const a = el(main, "section");
  el(a, "h2", lead.length ? "今日焦點　/　" + lead[0].title : "等待第二次觀測");
  el(
    a,
    "p",
    lead.length
      ? lead[0].name +
          " · 最新兩次觀測折算每日 " +
          fmt(lead[0].rate) +
          " 次觀看。檢查開場和標題，再規劃延伸題。"
      : "點選更新，累積有時間差的樣本。",
  );
  btn(a, "建立企劃 →", () => {
    topic = lead[0]?.title || "";
    show(3);
  });
  const g = grid(main);
  for (const [label, value] of [
    ["追蹤頻道", ranks.length],
    ["影片樣本", videos.length],
    ["首次出現", videos.filter((v) => v.newVideo).length],
  ])
    el(card(label, g), "b", fmt(value), { className: "big" });
  const b = card("頻道戰情室 · 樣本每日增量");
  const latest = new Map(samples().map((x) => [x.channel, x]));
  const prev = ranking(
    series(samples().filter((s) => s !== latest.get(s.channel))),
  );
  ranks.forEach((x, i) => {
    const before = prev.findIndex((y) => y.id === x.id && y.rate != null);
    line(
      b,
      i +
        1 +
        "　" +
        x.name +
        "　" +
        (before < 0 || x.rate == null
          ? "—"
          : before === i
            ? "持平"
            : before > i
              ? "↑" + (before - i)
              : "↓" + (i - before)),
      fmt(x.rate) + " / 日 · " + x.count + " 支可比 · 新 " + x.n,
    );
  });
  const c = card("新片與異動 · 最近一次樣本");
  for (const v of videos
    .filter(
      (v) =>
        v.newVideo ||
        (v.h.at(-2)?.title && v.h.at(-2).title !== v.title) ||
        v.rate > 2 * Math.max(0, bench(v).rate ?? 0),
    )
    .slice(0, 25))
    line(
      c,
      v.name + " · " + v.title,
      v.newVideo
        ? "首次觀測"
        : v.h.at(-2).title !== v.title
          ? "標題更新"
          : "增速超過同類中位數兩倍",
    );
  if (!isDemo) queue();
}
async function queue() {
  const token = epoch,
    a = card("更新進度 · 失敗自動重試，最多三次");
  const go = btn(a, "更新追蹤清單", () => load(true)),
    p = el(a, "div");
  let waiting = false;
  async function load(post = false) {
    if (epoch !== token) return;
    go.disabled = true;
    try {
      const res = await fetch(
        "/api/v1/" + (post ? "refresh" : "jobs"),
        post ? { method: "POST", headers: { "x-tubescout": "1" } } : {},
      );
      if (!res.ok) throw Error();
      const list = await res.json(),
        active = list.filter((j) => ["pending", "running"].includes(j.state));
      p.replaceChildren();
      el(p, "progress", null, {
        max: list.length || 1,
        value: list.length - active.length,
      });
      list
        .slice(0, 8)
        .forEach((j) =>
          line(
            p,
            j.target,
            j.state + " · " + j.attempts + " / 3 " + (j.error || ""),
          ),
        );
      if (active.length) {
        waiting = true;
        setTimeout(() => load(), 2000);
      } else if ((waiting || post) && epoch === token) sync();
      else go.disabled = false;
    } catch {
      p.textContent = "無法取得更新狀態";
      go.disabled = false;
    }
  }
  load();
}
function dna() {
  const videos = series(),
    bench = benchmarks(videos);
  const evidence = card("進階比對 · 開場與縮圖");
  el(
    evidence,
    "p",
    "可匯入 tubescout lab 輸出 JSON。此報表依自己的 2 倍門檻分組，與下方 1.5 倍快照比較分開計算。",
  );
  const upload = input(evidence, "分析檔", "", "file"),
    details = el(evidence, "div");
  upload.onchange = async () => {
    try {
      details.replaceChildren();
      const { hits, baseline, scripts } = JSON.parse(
        await upload.files[0].text(),
      );
      for (const [name, r] of [
        ["高觀看", hits],
        ["比較組", baseline],
      ]) {
        line(
          details,
          name + " · " + r.n + " 支",
          "縮圖 " +
            r.thumbnail_n +
            " 張 · 亮度 " +
            fmt(r.brightness) +
            " · 對比 " +
            fmt(r.contrast),
        );
        line(
          details,
          "前三秒開場",
          Object.entries(r.hooks)
            .map(([k, n]) => k + " × " + n)
            .join(" / ") || "無字幕",
        );
      }
      for (const [v, r] of Object.entries(scripts))
        if (r.hook)
          line(
            details,
            v,
            r.hook.text + " · 轉折標記 " + r.turns.length + " 處",
          );
    } catch {
      details.textContent = "請確認 lab JSON 格式";
    }
  };
  for (const kind of new Set(videos.map((v) => v.kind))) {
    const list = videos.filter((v) => v.kind === kind),
      a = card("爆款 DNA · " + kind);
    const top = list.filter((v) => v.views > 1.5 * bench(v).views);
    el(a, "p", "觀看超過同頻道同類型中位數 1.5 倍。樣本不代表因果。");
    for (const set of [top, list.filter((v) => !top.includes(v))]) {
      line(a, set === top ? "高觀看組" : "比較組", set.length + " 支");
      if (set.length)
        line(
          a,
          "標題中位字數 " +
            fmt(median(set.map((v) => [...(v.title || "")].length))) +
            " · 含數字 " +
            fmt(
              (100 * set.filter((v) => /\d/.test(v.title)).length) / set.length,
            ) +
            "%",
          "片長中位 " + fmt(median(set.map((v) => v.duration))) + " 秒",
        );
    }
    top.slice(0, 6).forEach((v) => line(a, v.title, fmt(v.views)));
  }
  const b = card("舊片復活 · 30 天以上，增速低於同頻道同類中位");
  for (const v of videos) {
    const pub = Date.parse(
      String(v.published).replace(/^(\d{4})(\d\d)(\d\d)$/, "$1-$2-$3"),
    );
    const key = (isDemo ? "demo" : "trial") + v.video,
      trial = JSON.parse(pref(key) || "null");
    if (
      !trial &&
      (!(v.t - pub >= 30 * day) || v.rate == null || v.rate >= bench(v).rate)
    )
      continue;
    line(b, v.title, fmt(v.rate) + " / 日");
    if (trial) {
      line(
        b,
        trial.title + " · 基準 " + fmt(trial.rate) + "/日",
        v.t > trial.t
          ? "調整後 " +
              fmt(((v.views - trial.views) * day) / (v.t - trial.t)) +
              "/日"
          : "等待新快照",
      );
      btn(b, "結束追蹤", () => {
        localStorage.removeItem("ts5." + key);
        show(tab);
      });
    } else {
      const t = input(b, "新標題", "重新實測｜" + v.title);
      btn(b, "記錄改版基準", () => {
        pref(
          key,
          JSON.stringify({
            title: t.value,
            t: v.t,
            views: v.views,
            rate: v.rate,
          }),
        );
        show(tab);
      });
    }
  }
}

function audience() {
  const a = card("觀眾需求地圖 · 每行一則留言");
  const box = el(a, "textarea", null, {
    placeholder: "貼上留言，內容只在瀏覽器分析",
    value: isDemo
      ? "剪輯要多少錢？\n可以教我怎麼剪輯嗎？\n剪輯軟體價格？\n推薦什麼相機？"
      : "",
  });
  const b = el(main, "div");
  function run() {
    b.replaceChildren();
    const rows = box.value.split("\n").filter((x) => x.trim()),
      clusters = new Map();
    for (const r of rows) {
      const k =
        [
          ["費用", /價格|多少錢|費用|price|cost/i],
          ["操作教學", /教學|怎麼|如何|教我|how/i],
          ["選購比較", /比較|推薦|哪個|vs|recommend/i],
          ["問題排除", /無法|失敗|錯誤|error|fail/i],
        ].find((x) => x[1].test(r))?.[0] || "其他";
      if (!clusters.has(k)) clusters.set(k, []);
      clusters.get(k).push(r);
    }
    for (const [k, list] of [...clusters].sort(
      (a, b) => b[1].length - a[1].length,
    )) {
      const a = card(k + " · " + list.length, b);
      el(a, "progress", null, { value: list.length, max: rows.length });
      for (const t of list.slice(0, 8)) {
        const n = line(a, t, "");
        btn(n, "加入選題", () => {
          topic = t;
          show(3);
        });
      }
    }
  }
  btn(a, "依需求分群", run);
  run();
}
function planner() {
  const a = card("未來 30 天 · 快照增速優先");
  const all = series()
    .filter((x) => x.rate != null)
    .sort((a, b) => b.rate - a.rate);
  let ranked = all;
  select(a, [["", "全部頻道"], ...channels()], (id) => {
    const own = all.filter((x) => x.channel === id),
      market = all.filter((x) => x.channel !== id);
    ranked = Array.from(
      { length: Math.max(own.length, market.length) },
      (_, i) => [own[i], market[i]],
    )
      .flat()
      .filter(Boolean);
    update();
  });
  const t = input(a, "主題", topic || ranked[0]?.title || "我的第一支影片"),
    n = input(a, "每週支數", 2, "number");
  const b = el(main, "div");
  function update() {
    b.replaceChildren();
    const list = card("拍攝日曆", b),
      slots = Math.max(1, Math.min(7, Math.floor(+n.value) || 1)),
      calendar = [];
    for (let i = 0; i < 30; i++) {
      if (
        Math.floor(((i % 7) * slots) / 7) ===
        Math.floor((((i % 7) - 1) * slots) / 7)
      )
        continue;
      const j = calendar.length,
        base =
          j && ranked.length ? ranked[(j - 1) % ranked.length]?.title : t.value;
      const title =
        base +
        "｜" +
        ["入門指南", "七天實測", "常見誤區", "觀眾問答", "預算比較"][j % 5];
      const when = date(Date.now() + i * day);
      calendar.push(when + " " + title);
      const l = line(list, when, title);
      btn(l, "寫分鏡", () => draft(title));
    }
    btn(list, "下載行事表", () =>
      save(new Blob([calendar.join("\n")]), "plan.txt"),
    );
    const script = card("腳本工作室", b);
    function draft(title) {
      script.replaceChildren();
      el(script, "h2", title);
      const text = el(script, "textarea", null, {
        value: [
          "00:00 開場｜先看成果前後對比。今天挑戰「" +
            title +
            "」，最值得花時間的是哪一步？",
          "00:15 問題｜鏡頭推近失敗案例。先說清楚目標和限制，讓我們用同一把尺比較。",
          "00:40 實作｜錄下完整流程，依序說明準備、操作和檢查方式。保留一次失敗和修正。",
          "02:00 驗證｜分割畫面重播對照。列出實測數據、代價，以及不適用的情況。",
          "02:40 收尾｜你最想看我接著測試哪種情境？把條件留在下面。",
          "素材清單｜前後對照片、計時器、操作錄影、原始紀錄、授權資訊。",
        ].join("\n"),
      });
      text.rows = 12;
      btn(script, "下載腳本", () =>
        save(new Blob([text.value]), "storyboard.txt"),
      );
      el(
        script,
        "pre",
        '本機 AI 逐字稿 · 在終端機使用 tubescout screenplay "主題" 模型名稱\n自動剪輯 · tubescout shorts video.mp4 captions.srt output --model 模型名稱',
      );
    }
    draft(calendar[0]);
    btn(list, "重新產生", update);
  }
  n.onchange = t.onchange = update;
  update();
}
function retention() {
  const a = card("留存熱力圖 · 檔案只在這個分頁讀取");
  el(
    a,
    "p",
    "選擇同一支影片的 tubescout owner JSON 和 SRT / VTT，輸入影片總秒數。曲線顯示相鄰取樣差，不代表單一句話造成流失。",
  );
  const report = input(a, "報表", "", "file"),
    caps = input(a, "字幕", "", "file"),
    duration = input(a, "全長（秒）", "", "number"),
    b = el(main, "article");
  async function run(sample) {
    b.replaceChildren();
    try {
      const total = sample ? 100 : +duration.value;
      const curve = sample
        ? [0.99, 0.87, 0.51, 0.55, 0.32].map((v, i) => ({
            elapsedVideoTimeRatio: i / 4,
            audienceWatchRatio: v,
          }))
        : JSON.parse(await report.files[0].text()).analytics.retention;
      const raw = sample
        ? "00:00.000 --> 00:47.000\n成果展示\n\n00:47.000 --> 01:00.000\n開始教學"
        : await caps.files[0].text();
      const sec = (t) =>
        t
          .replace(",", ".")
          .split(":")
          .reduce((s, x) => s * 60 + Number(x), 0);
      const cues = [
        ...raw
          .replaceAll("\r", "")
          .matchAll(/([\d:. ,]+) --> ([\d:.,]+).*\n([\s\S]*?)(?=\n\n|$)/g),
      ].map((m) => [sec(m[1]), sec(m[2]), m[3]]);
      if (
        !(total > 0) ||
        !cues.length ||
        curve.length < 2 ||
        !curve.every(
          (r) =>
            Number.isFinite(r.audienceWatchRatio) &&
            r.elapsedVideoTimeRatio >= 0 &&
            r.elapsedVideoTimeRatio <= 1,
        )
      )
        throw Error();
      curve.sort((a, b) => a.elapsedVideoTimeRatio - b.elapsedVideoTimeRatio);
      el(b, "h2", sample ? "示範曲線" : "留存變化");
      const bar = row(b);
      bar.style.gap = "1px";
      curve.forEach((r, i) => {
        const t = r.elapsedVideoTimeRatio * total,
          diff =
            (r.audienceWatchRatio - (curve[i - 1] || r).audienceWatchRatio) *
            100;
        const note = cues.find((c) => t >= c[0] && t < c[1])?.[2] || "字幕空白";
        const item = line(
          b,
          t.toFixed(1) + "s · " + note,
          (100 * r.audienceWatchRatio).toFixed(1) +
            "% / " +
            diff.toFixed(1) +
            " 百分點",
        );
        const color = diff < 0 ? "#fead89" : "#9fe5c7";
        const tile = btn(bar, "", () =>
          item.scrollIntoView({ block: "center" }),
        );
        tile.title = item.innerText;
        tile.setAttribute("aria-label", tile.title);
        tile.style.cssText =
          "padding:0;border:0;min-width:2px;flex:1;height:42px;background:" +
          color +
          ";opacity:" +
          Math.min(1, 0.4 + Math.abs(diff) / 12);
        if (diff <= -5) item.style.background = "#ffebe0";
      });
    } catch {
      b.textContent = "請確認報表、時長與字幕格式。";
    }
  }
  btn(a, "對齊字幕", () => run(false));
  btn(a, "看範例", () => run(true));
}
function thumbnails() {
  const a = card("縮圖試映 · 第一張為自己的作品");
  const files = input(a, "選取多張圖片", "", "file");
  files.multiple = true;
  files.accept = "image/png,image/jpeg,image/webp";
  const title = input(a, "測試標題", topic || "我的新影片");
  const b = el(main, "article");
  let mode = "首頁",
    urls = [];
  function render() {
    b.replaceChildren();
    const g = grid(b);
    g.style.gridTemplateColumns =
      mode === "首頁" ? "repeat(auto-fit,minmax(min(250px,100%),1fr))" : "1fr";
    if (mode !== "首頁") g.style.maxWidth = "370px";
    urls.forEach((u, i) => {
      const box = el(g, "div");
      if (mode === "搜尋")
        box.style.cssText =
          "display:grid;grid-template-columns:45% 1fr;gap:10px";
      el(box, "img", null, { src: u, alt: "縮圖 " + (i + 1) });
      el(box, "b", i ? files.files[i].name : title.value);
    });
  }
  select(
    a,
    ["首頁", "手機", "搜尋"].map((x) => [x, x]),
    (x) => {
      mode = x;
      render();
    },
  );
  files.onchange = () => {
    urls.forEach((u) => URL.revokeObjectURL(u));
    urls = [...files.files].slice(0, 12).map((f) => URL.createObjectURL(f));
    render();
  };
  cleanup = () => urls.forEach((u) => URL.revokeObjectURL(u));
  title.oninput = render;
}
function simulate() {
  const a = card("90 天成長情境 · 僅計新片累積觀看");
  const n = input(a, "每週上片", 2, "number"),
    views = input(
      a,
      "單片成熟觀看",
      median(series().map((x) => x.views)) || 1000,
      "number",
    ),
    half = input(a, "達到一半觀看的天數", 7, "number"),
    b = card("情境比較");
  function render() {
    b.replaceChildren();
    for (const count of new Set([1, +n.value, Math.min(14, +n.value + 1)])) {
      if (count <= 0 || count > 14 || +half.value <= 0 || +views.value < 0) {
        el(b, "p", "每週 1–14 支，天數須大於 0");
        continue;
      }
      for (const days of [30, 60, 90]) {
        let sum = 0;
        for (let i = 0; i < days; i += 7 / count)
          sum += +views.value * (1 - 2 ** (-(days - i) / +half.value));
        line(b, "每週 " + count + " 支 · 第 " + days + " 天", fmt(sum) + " 次");
      }
    }
    el(
      b,
      "small",
      "每支影片假設以指數曲線接近成熟觀看量，未計季節波動、舊片與相互排擠。",
    );
  }
  a.oninput = render;
  render();
}

function canvas() {
  const c = el(main, "canvas", null, { width: 1080, height: 650 });
  const g = c.getContext("2d");
  function paint() {
    g.fillStyle = "#102f33";
    g.fillRect(0, 0, c.width, c.height);
  }
  function label(t, x, y, size = 27, color = "#f5f9ef") {
    g.font = "600 " + size + "px system-ui";
    g.fillStyle = color;
    g.fillText(t, x, y, c.width - x - 36);
  }
  return { c, g, paint, label };
}
function universe() {
  const ids = channels().slice(0, 18),
    videos = series();
  const { c, g, paint, label } = canvas();
  const a = card("拖曳旋轉 · 選取節點查看頻道與主題");
  let angle = 0,
    drag = null,
    selected = 0,
    paused = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const words = (t) =>
    t.toLowerCase().match(/[a-z]{2,}|[\u3400-\u9fff]{2,4}/g) || [];
  const nodes = ids.map(([id, name], i) => {
    const tags = new Map();
    for (const v of videos.filter((x) => x.channel === id))
      for (const w of words(v.title || "")) tags.set(w, (tags.get(w) || 0) + 1);
    const list = [...tags]
      .sort((a, b) => b[1] - a[1])
      .slice(0, 4)
      .map((x) => x[0]);
    return {
      name,
      list,
      i,
      y: ids.length === 1 ? 0 : 1 - ((i + 0.5) * 2) / ids.length,
    };
  });
  const detail = el(a, "p");
  function pick(i) {
    selected = i;
    detail.textContent =
      nodes[i]?.name + "　" + (nodes[i]?.list.join(" / ") || "");
  }
  pick(0);
  btn(a, "暫停 / 播放", () => (paused = !paused));
  c.onpointerdown = (e) => {
    drag = e.clientX;
    c.setPointerCapture(e.pointerId);
  };
  c.onpointermove = (e) => {
    if (drag !== null) {
      angle += (e.clientX - drag) * 0.01;
      drag = e.clientX;
    }
  };
  c.onpointerup = (e) => {
    drag = null;
    const r = c.getBoundingClientRect();
    const n = nodes.find(
      (n) =>
        Math.hypot(
          n.x - (e.offsetX * 1080) / r.width,
          n.py - (e.offsetY * 650) / r.height,
        ) < 50,
    );
    if (n) pick(n.i);
  };
  c.onpointercancel = () => (drag = null);
  const token = epoch;
  function frame() {
    if (epoch !== token) return;
    if (!paused && drag === null) angle += 0.002;
    paint();
    for (let i = 0; i < 180; i++) {
      g.fillStyle = "#70b8ac";
      g.fillRect((i * 179) % 1080, (i * i * 41) % 650, 2, 2);
    }
    for (const n of nodes) {
      const theta = n.i * 2.4 + angle,
        r = Math.sqrt(1 - n.y * n.y);
      n.z = r * Math.cos(theta);
      n.scale = 1 / (1 - 0.34 * n.z);
      n.x = 540 + 315 * r * Math.sin(theta) * n.scale;
      n.py = 320 + 230 * n.y * n.scale;
    }
    for (const n of nodes)
      for (const m of nodes)
        if (n.i < m.i && n.list.some((w) => m.list.includes(w))) {
          g.beginPath();
          g.moveTo(n.x, n.py);
          g.lineTo(m.x, m.py);
          g.strokeStyle = "#5ca69d";
          g.stroke();
        }
    for (const n of [...nodes].sort((a, b) => a.z - b.z)) {
      g.beginPath();
      g.arc(n.x, n.py, n.scale * 21, 0, Math.PI * 2);
      g.fillStyle = n.i === selected ? "#ffaf80" : "#c2f493";
      g.fill();
      label(n.name.slice(0, 14), n.x - 65, n.py + 55, 21 * n.scale);
    }
    requestAnimationFrame(frame);
  }
  frame();
}
function replay() {
  const list = series(),
    control = row(main);
  let id = "",
    playing = true,
    start = performance.now();
  const options = [
    ["", "頻道競賽 · 各片最新已知觀看加總"],
    ...list.map((v) => [v.channel + "|" + v.video, v.title]),
  ];
  select(control, options, (x) => {
    id = x;
    start = performance.now();
    playing = true;
  });
  const range = input(control, "時間", 0, "range");
  btn(control, "重播", () => {
    start = performance.now();
    playing = true;
  });
  range.oninput = () => (playing = false);
  const { g, label, paint } = canvas();
  const firstAll = list.reduce((a, v) => Math.min(a, v.h[0].t), Infinity),
    lastAll = list.reduce((a, v) => Math.max(a, v.t), 0);
  const token = epoch;
  let frameTime = -100;
  function frame(t) {
    if (t - frameTime < 60) {
      if (epoch === token) requestAnimationFrame(frame);
      return;
    }
    frameTime = t;
    if (epoch !== token) return;
    if (playing) {
      range.value = Math.min(100, (t - start) / 90);
      if (+range.value >= 100) playing = false;
    }
    const videos = id
      ? list.filter((v) => v.channel + "|" + v.video === id)
      : list;
    const first = id ? videos[0].h[0].t : firstAll,
      last = id ? videos[0].t : lastAll,
      now = first + ((last - first) * +range.value) / 100;
    paint();
    label(date(now), 46, 62, 32, "#c2f493");
    if (id) {
      const v = videos[0],
        h = v.h.filter((x) => x.t <= now);
      label(v.title, 45, 125);
      const max = Math.max(1, v.views, ...h.map((x) => x.views));
      g.beginPath();
      g.strokeStyle = "#c2f493";
      g.lineWidth = 5;
      h.forEach((x) =>
        g.lineTo(
          60 + (950 * (x.t - first)) / (last - first || 1),
          540 - (335 * x.views) / max,
        ),
      );
      g.stroke();
      const rates = h
        .slice(1)
        .map((x, i) => ((x.views - h[i].views) * day) / (x.t - h[i].t || 1));
      const recent = rates.at(-1),
        prior = rates.at(-2);
      label(
        fmt(h.at(-1)?.views) +
          " 次 · " +
          (rates.length < 2
            ? "累積觀測"
            : recent > Math.max(0, prior * 1.5)
              ? "增速回升"
              : recent < prior * 0.65
                ? "增速放慢"
                : "穩定"),
        60,
        607,
      );
    } else {
      const sums = new Map();
      for (const v of list) {
        let x = v.h.findLast((r) => r.t <= now);
        if (x)
          sums.set(v.channel, {
            name: v.name,
            total: (sums.get(v.channel)?.total || 0) + x.views,
          });
      }
      const ranks = [...sums.values()]
        .sort((a, b) => b.total - a.total)
        .slice(0, 8);
      ranks.forEach(({ name, total }, i) => {
        const y = i * 65 + 120;
        label(name.slice(0, 10), 42, y, 23);
        g.fillStyle = i ? "#65bdb1" : "#c2f493";
        g.fillRect(310, y - 24, (540 * total) / (ranks[0].total || 1), 31);
        label(fmt(total), 867, y, 23);
      });
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}
function wrapped() {
  const r = row(main),
    list = series();
  let channel = channels()[0][0],
    year = new Date(samples().at(-1).at).getUTCFullYear();
  const years = [...new Set(samples().map((x) => x.at.slice(0, 4)))]
    .sort()
    .reverse();
  const { c, paint, label, g } = canvas();
  select(r, channels(), (x) => {
    channel = x;
    render();
  });
  select(
    r,
    years.map((y) => [y, y]),
    (x) => {
      year = +x;
      render();
    },
  ).value = year;
  let recording = false;
  function render(progress = 1) {
    const items = list
      .filter((v) => v.channel === channel)
      .map((v) => {
        const h = v.h.filter((x) => new Date(x.t).getUTCFullYear() === year);
        return h.length > 1
          ? { title: h.at(-1).title, delta: h.at(-1).views - h[0].views }
          : null;
      })
      .filter(Boolean)
      .sort((a, b) => b.delta - a.delta);
    paint();
    g.fillStyle = "#1c5957";
    g.beginPath();
    g.arc(960, 65, 255, 0, 7);
    g.fill();
    label("TUBESCOUT    /    " + year, 65, 85, 32, "#c2f493");
    label(channels().find((x) => x[0] === channel)[1], 65, 171, 50);
    label(
      items.length
        ? fmt(progress * items.reduce((s, v) => s + v.delta, 0))
        : "—",
      60,
      320,
      110,
      "#c2f493",
    );
    label(
      "觀測期間觀看增量   /   " + items.length + " 支至少兩次取樣",
      65,
      385,
    );
    items
      .slice(0, 3)
      .forEach((v, i) =>
        label(
          "0" + (i + 1) + "     " + fmt(v.delta) + "   ·   " + v.title,
          65,
          470 + i * 57,
        ),
      );
    if (isDemo) label("DEMO", 900, 80);
  }
  render();
  btn(r, "下載 PNG", () => c.toBlob((b) => save(b, "wrapped.png")));
  if (window.MediaRecorder && c.captureStream)
    btn(r, "錄製 WebM", (e) => {
      if (recording) return;
      const stream = c.captureStream(30),
        chunks = [],
        rec = new MediaRecorder(stream, { mimeType: "video/webm" });
      rec.ondataavailable = (x) => chunks.push(x.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        recording = false;
        e.target.disabled = false;
        save(new Blob(chunks, { type: "video/webm" }), "wrapped.webm");
      };
      rec.start();
      recording = true;
      e.target.disabled = true;
      const start = performance.now();
      const timer = setInterval(() => {
        const p = Math.min(1, (performance.now() - start) / 2400);
        render(p);
        if (p >= 1) {
          clearInterval(timer);
          setTimeout(() => rec.stop(), 800);
        }
      }, 40);
    });
}
function teams() {
  const a = card("品牌與團隊 · 保存在此瀏覽器，分組不改變存取權限");
  for (const [id, name] of channels(data)) {
    const b = card(name, a),
      brand = input(b, "品牌", groups[id]?.brand || ""),
      team = input(b, "負責人", groups[id]?.team || "");
    btn(b, "儲存", () => {
      groups[id] = { brand: brand.value.trim(), team: team.value.trim() };
      pref("groups", JSON.stringify(groups));
      show(tab);
    });
  }
  el(a, "a", "開啟工作分派與角色看板", { href: "/board" });
  el(a, "a", "　管理追蹤清單", { href: "/app?follow=@" });
}
const pages = [
  ["戰情室", radar],
  ["爆款與復活", dna],
  ["觀眾需求", audience],
  ["日曆與腳本", planner],
  ["留存", retention],
  ["縮圖", thumbnails],
  ["成長模擬", simulate],
  ["頻道宇宙", universe],
  ["流量回放", replay],
  ["年度回顧", wrapped],
  ["品牌", teams],
];
let cleanup = () => {};
function show(i) {
  cleanup();
  cleanup = () => {};
  epoch++;
  tab = i;
  document
    .querySelectorAll("nav button")
    .forEach((n, j) => n.classList.toggle("active", i === j));
  main.replaceChildren();
  message(
    (isDemo ? "示範資料 · " : navigator.onLine ? "本機快照 · " : "離線 · ") +
      data.length +
      " 份觀測 · " +
      (group || "全部品牌"),
  );
  const brands = [
    ...new Set(
      channels(data)
        .map(([id]) => groups[id]?.brand)
        .filter(Boolean),
    ),
  ];
  if (data.length && !brands.includes(group)) group = "";
  if (brands.length)
    select(main, [["", "全部品牌"], ...brands.map((b) => [b, b])], (x) => {
      group = x;
      pref("group", x);
      show(i);
    }).value = group;
  el(main, "h1", pages[i][0]);
  if ([1, 7, 8, 9].includes(i) && !series().length) {
    el(main, "p", "尚無可分析的觀看樣本");
    welcome();
    return;
  }
  pages[i][1]();
}
pages.forEach(([t], i) => btn($("nav"), t, () => show(i)));
const dialog = $("dialog"),
  query = $("#query"),
  matches = $("#matches");
function search() {
  matches.replaceChildren();
  const q = query.value.trim().toLowerCase();
  const intent = [
    "戰情 競品 排名 最快 異常",
    "爆款 復活 dna 舊片",
    "留言 觀眾 需求",
    "選題 企劃 腳本 日曆 剪輯",
    "留存 流失",
    "縮圖",
    "成長 預測 模擬",
    "宇宙 3d",
    "播放 回放 生命",
    "回顧 wrapped",
    "品牌 團隊",
  ];
  pages.forEach(([t], i) => {
    if (
      !q ||
      t.includes(q) ||
      intent[i].split(" ").some((w) => q.includes(w) || w.includes(q))
    )
      btn(matches, t, () => {
        dialog.close();
        show(i);
      });
  });
  if (/最快|增長|成長|排名/.test(q)) {
    const days = +(q.match(/(\d+)\s*天/)?.[1] || 7),
      term = q.replace(
        /找出|哪些|最近|過去|七天|\d+\s*天|成長|最快|頻道|增長|排名|的|請|幫我|[？? ]/g,
        "",
      );
    const list = series(),
      end = list.reduce((a, v) => Math.max(a, v.t), 0),
      start = end - days * day;
    const terms =
      term.match(/台灣|香港|日本|[a-z0-9]+|[\u3400-\u9fff]+/g) || [];
    const gains = new Map();
    for (const v of list) {
      const h = v.h.filter((x) => x.t >= start);
      if (
        h.length < 2 ||
        !terms.every((w) => (v.name + " " + v.title).toLowerCase().includes(w))
      )
        continue;
      gains.set(v.name, (gains.get(v.name) || 0) + v.views - h[0].views);
    }
    el(
      matches,
      "p",
      "截至最新樣本 " + days + " 天 · 依名稱和片名比對，地區僅為文字線索。",
    );
    if (!gains.size) el(matches, "p", "沒有符合且至少兩次取樣的影片");
    for (const [k, v] of [...gains].sort((a, b) => b[1] - a[1]))
      line(matches, k, fmt(v));
  }
  for (const [t, url] of Object.entries({
    監控: "/",
    研究: "/app",
    看板: "/board",
    維運: "/ops",
    地圖: "/atlas",
    摘要: "/brief",
  }))
    if (!q || t.includes(q)) btn(matches, t, () => (location.href = url));
}
$("#cmd").onclick = () => {
  query.value = "";
  dialog.showModal();
  query.focus();
  search();
};
query.oninput = search;
query.onkeydown = (e) => {
  if (e.key === "Enter") matches.querySelector("button")?.click();
};
document.onkeydown = (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    $("#cmd").click();
  }
};
$("#sync").onclick = () => sync(isDemo);
if ("serviceWorker" in navigator)
  navigator.serviceWorker
    .register("/sw.js")
    .catch(() => message("離線快取不可用"));
show(0);
sync(true);
