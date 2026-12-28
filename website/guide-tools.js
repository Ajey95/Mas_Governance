// Loaded only for the guide catalogue and public articles.
const searchBox = document.querySelector(".searchbox");
const input = searchBox.querySelector("input");
const results = searchBox.querySelector(".matches");
let indexRequest;

function getIndex() {
  if (!indexRequest) {
    indexRequest = fetch("/docs/search.json").then(response => {
      if (!response.ok) throw new Error("Missing index");
      return response.json();
    }).catch(error => {
      indexRequest = null;
      throw error;
    });
  }
  return indexRequest;
}

function closeResults() {
  results.hidden = true;
  results.replaceChildren();
  input.setAttribute("aria-expanded", "false");
}

async function find() {
  const query = input.value.toLowerCase().trim();
  if (!query) return closeResults();
  results.hidden = false;
  input.setAttribute("aria-expanded", "true");
  results.textContent = "Searching…";
  let entries;
  try {
    entries = await getIndex();
  } catch {
    if (!results.hidden) results.textContent = "Search unavailable. Press Enter to retry or browse the guide list.";
    return;
  }
  if (query !== input.value.toLowerCase().trim() || results.hidden) return;
  const terms = query.split(/\s+/);
  const ranked = [];
  for (const entry of entries) {
    const title = entry.title.toLowerCase();
    const heading = entry.heading.toLowerCase();
    const body = entry.text.toLowerCase();
    const all = title + " " + heading + " " + body;
    if (!all.includes(query)) continue;
    const preferred = entry.slug.startsWith("stable") === (searchBox.dataset.version === "stable");
    const score = (heading === query ? 3 : 0) + (entry.anchor === "" ? 1 : 0) + (preferred ? 10 : 0) + (title === query ? 6 : title.includes(query) ? 4 : 0)
      + (heading.includes(query) ? 3 : 0) + (body.includes(query) ? 1 : 0);
    ranked.push({entry, score});
  }
  const seen = new Set();
  results.replaceChildren();
  for (const {entry} of ranked.sort((a,b) => b.score - a.score)) {
    if (seen.has(entry.slug)) continue;
    seen.add(entry.slug);
    const link = document.createElement("a");
    link.href = "/docs/" + entry.slug + "/" + (entry.anchor ? "#" + entry.anchor : "");
    const edition = entry.slug.startsWith("stable") ? searchBox.dataset.stableVersion : "Dev";
    link.textContent = edition + " · " + entry.title;
    const context = document.createElement("small");
    const start = Math.max(0, entry.text.toLowerCase().indexOf(terms[0]) - 32);
    context.textContent = (entry.heading ? entry.heading + " · " : "") + entry.text.slice(start, start + 110);
    link.append(context);
    link.addEventListener("click", closeResults);
    results.append(link);
    if (seen.size === 10) break;
  }
  if (!seen.size) results.textContent = "No matching guides. Try a command, metric or shorter phrase.";
}


input.setAttribute("aria-expanded","false");
input.addEventListener("input", find);
input.addEventListener("focus", () => { if (input.value) find(); });
document.addEventListener("keydown", event => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    input.focus();
    input.select();
  }
  if (!searchBox.contains(event.target)) return;
  if (event.key === "Escape") {
    event.preventDefault();
    input.focus();
    closeResults();
  }
  const links = [...results.querySelectorAll("a")];
  if (event.key === "Enter" && event.target === input) {
    event.preventDefault();
    if (links.length) links[0].click();
    else find();
  }
  if (links.length && ["ArrowDown","ArrowUp"].includes(event.key)) {
    event.preventDefault();
    const i = links.indexOf(event.target);
    if (event.key === "ArrowUp" && i === 0) input.focus();
    else links[event.key === "ArrowUp" ? (i < 0 ? links.length-1 : i-1) : (i+1)%links.length].focus();
  }
});
document.addEventListener("focusin", e => { if (!searchBox.contains(e.target)) closeResults(); });
document.addEventListener("click", e => { if (!searchBox.contains(e.target)) closeResults(); });

for (const group of document.querySelectorAll(".install")) {
  const tabs = document.createElement("div");
  tabs.className = "platforms";
  tabs.setAttribute("role","group");
  tabs.setAttribute("aria-label","Installation platform");
  const panels = [...group.querySelectorAll("[data-platform]")];
  function show(selected) {
    panels.forEach((panel,i) => {
      panel.hidden = i !== selected;
      tabs.children[i].setAttribute("aria-pressed",String(i === selected));
    });
  }
  panels.forEach((panel,i) => {
    const button = document.createElement("button");
    button.textContent = panel.dataset.platform;
    button.type = "button";
    button.onclick = () => show(i);
    tabs.append(button);
    panel.querySelector("strong").hidden = true;
  });
  group.prepend(tabs);
  show(/Mac/.test(navigator.platform) ? 1 : /Linux/.test(navigator.platform) ? 2 : 0);
}

const sidebar = document.querySelector(".guide-sidebar nav");
if (sidebar) {
  const toggle = document.createElement("button");
  toggle.className = "browse";
  toggle.textContent = "Browse guides";
  toggle.type = "button";
  toggle.setAttribute("aria-expanded","false");
  sidebar.before(toggle);
  toggle.onclick = () => toggle.setAttribute("aria-expanded", String(sidebar.classList.toggle("shown")));
}
for (const image of document.querySelectorAll(".guide-body img")) {
  const link = document.createElement("a");
  link.href = image.src;
  link.title = "Open full screenshot";
  image.before(link);
  link.append(image);
}
