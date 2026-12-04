(() => {
  document.querySelectorAll("a[href]").forEach((link) => {
    const href = link.getAttribute("href")?.trim();
    if (!href || href.startsWith("#") || href.startsWith("/") || /^(?:mailto|tel|javascript):/i.test(href)) return;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
  });
  const screens = [...document.querySelectorAll("body > .traffic-screen, body > .story-screen")].filter((screen) => screen.id);
  const edges = document.querySelector(".page-edges");
  const outline = document.querySelector(".page-outline");
  if (!edges || !outline || !screens.length) return;
  const links = outline.querySelector(".page-outline-links");
  const toggle = outline.querySelector(".page-outline-toggle");
  const titleOf = (screen, index) => screen.querySelector("h1, h2")?.textContent.trim() || `화면 ${index + 1}`;
  links.innerHTML = screens.map((screen, index) => `<a href="#${screen.id}">${index + 1}. ${titleOf(screen, index)}</a>`).join("");
  toggle.addEventListener("click", () => {
    const collapsed = outline.classList.toggle("is-collapsed");
    toggle.setAttribute("aria-expanded", String(!collapsed));
    toggle.textContent = collapsed ? "목차 펼치기" : "목차 접기";
  });
  const currentIndex = () => {
    const center = window.scrollY + window.innerHeight * .48;
    let best = 0;
    screens.forEach((screen, index) => { if (screen.offsetTop <= center) best = index; });
    return best;
  };
  const updateOutline = () => {
    const index = currentIndex();
    outline.classList.toggle("is-first-page", index === 0);
    links.querySelectorAll("a").forEach((link, linkIndex) => link.classList.toggle("is-current", linkIndex === index));
  };
  edges.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-edge]");
    if (!button) return;
    const delta = button.dataset.edge === "previous" ? -1 : 1;
    screens[Math.max(0, Math.min(screens.length - 1, currentIndex() + delta))].scrollIntoView({ behavior: "smooth", block: "start" });
  });
  let ticking = false;
  window.addEventListener("scroll", () => {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(() => {
      updateOutline();
      ticking = false;
    });
  }, { passive: true });
  updateOutline();
})();
