(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // 1. Rise-from-bottom reveal
  const revealer = new IntersectionObserver(entries => entries.forEach(e => {
    if (e.isIntersecting) { e.target.classList.add("in"); revealer.unobserve(e.target); }
  }), { threshold: 0.08 });
  const reveal = root => $$(".reveal:not(.in)", root).forEach(el => revealer.observe(el));
  reveal(document);

  // 2. Bottom toasts
  const toasts = $(".toasts");
  function armToast(t) {
    $("button", t).onclick = () => t.remove();
    setTimeout(() => t.remove(), 9000);
  }
  function toast(text, type = "success") {
    const t = document.createElement("div");
    t.className = `toast ${type}`;
    t.append(text, Object.assign(document.createElement("button"), { textContent: "×", ariaLabel: "Dismiss" }));
    toasts.append(t);
    armToast(t);
  }
  $$(".toast").forEach(armToast);

  // 3. "Just joined" bottom sheet
  const sheet = $("#latest-sheet");
  const openSheet = () => { sheet.classList.add("open"); sheet.inert = false; };
  const closeSheet = () => { sheet.classList.remove("open"); sheet.inert = true; };
  $(".close", sheet).onclick = closeSheet;
  addEventListener("keydown", e => e.key === "Escape" && closeSheet());

  async function loadLatest(since) {
    const url = document.body.dataset.latest + (since ? `?since=${encodeURIComponent(since)}` : "");
    const data = await (await fetch(url)).json();
    if (data.count) { $(".sheet-body", sheet).innerHTML = data.html; openSheet(); }
  }

  // Opens once per visit when the reader reaches the end of the page
  const end = $(".end-sentinel");
  if (end && document.body.dataset.sheetOnEnd) {
    let shown = false;
    new IntersectionObserver(([e], obs) => {
      if (e.isIntersecting && !shown && scrollY > 200) { shown = true; obs.disconnect(); loadLatest().catch(() => {}); }
    }).observe(end);
    addEventListener("scroll", () => {
      if (!shown && innerHeight + scrollY >= document.body.scrollHeight - 80) { shown = true; loadLatest().catch(() => {}); }
    }, { passive: true });
  }

  // Also pops up when someone publishes a profile while the page is open
  let since = document.body.dataset.now;
  setInterval(() => {
    if (document.hidden) return;
    const checkedAt = new Date().toISOString();
    loadLatest(since).then(() => { since = checkedAt; }).catch(() => {});
  }, 30000);

  // 4. Infinite scroll with skeletons
  const feed = $("#feed");
  if (feed && feed.dataset.next) {
    const tail = $(".feed-end");
    let busy = false;
    const io = new IntersectionObserver(async ([entry]) => {
      if (!entry.isIntersecting || busy || !feed.dataset.next) return;
      busy = true;
      const skeletons = [1, 2, 3, 4].map(() => Object.assign(document.createElement("div"), { className: "skeleton" }));
      feed.append(...skeletons);
      try {
        const params = new URLSearchParams(feed.dataset.query);
        params.set("page", feed.dataset.next);
        const res = await fetch(`?${params}`, { headers: { "X-Requested-With": "fetch" } });
        if (!res.ok) throw new Error(res.status);
        const data = await res.json();
        skeletons.forEach(s => s.remove());
        feed.insertAdjacentHTML("beforeend", data.html);
        feed.dataset.next = data.next || "";
        reveal(feed);
        if (!data.next) { tail.textContent = "You have seen every matching profile."; io.disconnect(); }
        else { io.unobserve(tail); io.observe(tail); }
      } catch {
        skeletons.forEach(s => s.remove());
        tail.textContent = "Could not load more. Refresh the page to try again.";
        io.disconnect();
      }
      busy = false;
    }, { rootMargin: "200px" });
    io.observe(tail);
  }

  // 5. Shortlist without a page reload
  $$(".shortlist").forEach(btn => btn.addEventListener("click", async e => {
    e.preventDefault();
    const form = btn.form, body = new FormData(form);
    body.set("action", "shortlist");
    const res = await fetch(form.getAttribute("action"), { method: "POST", body, headers: { "X-Requested-With": "fetch" } });
    const data = await res.json();
    if (!res.ok) return toast(data.error, "error");
    btn.setAttribute("aria-pressed", data.on);
    btn.textContent = data.on ? "Shortlisted" : "Add to shortlist";
    toast(data.message);
  }));

  // 6. Scroll progress, count-up, theme, menu, confirmations
  const bar = $(".progress");
  addEventListener("scroll", () => {
    const max = document.documentElement.scrollHeight - innerHeight;
    bar.style.transform = `scaleX(${max > 0 ? scrollY / max : 0})`;
  }, { passive: true });

  if (!reduced) $$("[data-count]").forEach(el => {
    const target = +el.dataset.count, start = performance.now();
    const tick = now => {
      const k = Math.min((now - start) / 900, 1);
      el.textContent = Math.round(target * k);
      if (k < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });

  $(".theme").onclick = () => {
    const root = document.documentElement;
    const dark = root.dataset.theme === "dark" || (root.dataset.theme === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
    root.dataset.theme = dark ? "light" : "dark";
    try { localStorage.setItem("theme", root.dataset.theme); } catch {}
  };
  // A theme saved in Settings replaces the quick toggle
  const themeSelect = $("#id_theme");
  themeSelect?.form.addEventListener("submit", () => { try { localStorage.removeItem("theme"); } catch {} });

  $(".menu").onclick = e => e.target.setAttribute("aria-expanded", $(".top nav").classList.toggle("open"));
  $$("[data-confirm]").forEach(b => b.addEventListener("click", e => confirm(b.dataset.confirm) || e.preventDefault()));
})();
