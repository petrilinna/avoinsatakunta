(() => {
  const script = document.currentScript;
  const root = new URL(script.dataset.root, location.href);
  const query = new URLSearchParams(location.search);
  const current = decodeURI(location.pathname).replace(/\/index\.html$/, "/").replace(/\/?$/, "/");
  const relative = current.slice(decodeURI(root.pathname).length - 1);
  if (relative === "/" && query.has("s")) {
    location.replace(new URL("_haku/?" + new URLSearchParams({s: query.get("s")}), root));
    return;
  }
  if (!location.search && !script.dataset.notFound) return;
  const aliases = document.createElement("script");
  aliases.src = new URL("_mirror/aliases.js", root);
  aliases.onload = () => {
    const target = window.avoinSatakuntaAliases[relative + location.search] ||
      window.avoinSatakuntaAliases[relative];
    if (target) location.replace(new URL(target + location.hash, root));
  };
  document.head.append(aliases);
})();
