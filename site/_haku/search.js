(async () => {
  const input = document.getElementById("query");
  const status = document.getElementById("status");
  const results = document.getElementById("results");
  const normalize = value => value.normalize("NFC").toLocaleLowerCase("fi");
  const query = new URLSearchParams(location.search).get("s") || "";
  input.value = query;
  const terms = normalize(query).trim().split(/\s+/).filter(Boolean);
  if (terms.length === 0) return;
  status.textContent = "Haetaan…";
  try {
    const response = await fetch("index.json");
    if (!response.ok) throw new Error("Hakemisto ei vastannut");
    const pages = await response.json();
    const matches = pages.flatMap(page => {
      const title = normalize(page.title);
      const text = normalize(page.text);
      if (!terms.every(term => title.includes(term) || text.includes(term))) return [];
      const score = terms.filter(term => title.includes(term)).length;
      const index = text.indexOf(terms[0]);
      const start = Math.max(0, index - 50);
      return [{page, score, excerpt: (start ? "…" : "") + page.text.slice(start, start + 185)}];
    }).sort((a, b) => b.score - a.score);
    status.textContent = matches.length ? `${matches.length} tulosta` : "Hakutuloksia ei löytynyt.";
    for (const {page, excerpt} of matches.slice(0, 100)) {
      const item = document.createElement("li");
      const link = document.createElement("a");
      const description = document.createElement("p");
      link.href = page.url;
      link.textContent = page.title;
      description.textContent = excerpt;
      item.append(link, description);
      results.append(item);
    }
    if (matches.length > 100) status.textContent += ". Näytetään 100 osuvinta tulosta.";
  } catch {
    status.textContent = "Hakemiston lataaminen epäonnistui.";
  }
})();
