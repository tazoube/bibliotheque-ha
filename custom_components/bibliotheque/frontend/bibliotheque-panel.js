// Bibliothèque — panneau de gestion (séries, éditions, tomes, envies, emplacements)
const TYPES = { bd: "BD", manga: "Manga", comics: "Comics", roman: "Roman", autre: "Autre" };
const STATUTS = { possede: "Possédé", envie: "Envie" };
// Éditeurs et collections de manga (texte normalisé : minuscules, sans accents)
const MANGA_RE = /\b(manga|mangas|shonen|shounen|shojo|shoujo|seinen|josei|kodomo|kaze|kana|pika|ki oon|kioon|kurokawa|glenat manga|tonkam|akata|doki doki|soleil manga|panini manga|nobi nobi|meian|ototo|mangetsu|vega|black box|taifu|komikku|delcourt tonkam|crunchyroll|noeve|isan manga|kotoji|naban|h2t|lezard noir|imho|kami|ynnis|michel lafon manga|pika edition)\b/;

const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const norm = (v) =>
  String(v ?? "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
const isInt = (v) => /^\d+$/.test(String(v ?? "").trim());
const numKey = (v) => {
  const s = String(v ?? "").trim().replace(",", ".");
  const n = parseFloat(s);
  return isNaN(n) || !/^\d/.test(s) ? [1, 0, norm(s)] : [0, n, s];
};
const cmpNum = (a, b) => {
  const x = numKey(a), y = numKey(b);
  return x[0] - y[0] || x[1] - y[1] || String(x[2]).localeCompare(String(y[2]));
};
const isbnOk = (raw) => {
  const t = String(raw || "").replace(/[^0-9Xx]/g, "").toUpperCase();
  if (t.length === 13 && /^\d+$/.test(t)) return /^97[89]/.test(t);
  return t.length === 10 && /^\d{9}[\dX]$/.test(t);
};

const STYLE = `
:host{display:block;min-height:100vh;background:var(--primary-background-color);color:var(--primary-text-color);font-family:var(--ha-font-family-body,Roboto,sans-serif)}
*{box-sizing:border-box}
header{position:sticky;top:0;z-index:3;display:flex;align-items:center;gap:8px;padding:0 12px;height:56px;background:var(--app-header-background-color,var(--primary-color));color:var(--app-header-text-color,#fff)}
header h1{font-size:20px;font-weight:400;margin:0 12px 0 4px;white-space:nowrap}
header .tabs{display:flex;gap:2px;overflow-x:auto;flex:1}
header .tab{background:none;border:none;color:inherit;opacity:.75;padding:8px 12px;font-size:14px;cursor:pointer;border-bottom:2px solid transparent;white-space:nowrap}
header .tab.on{opacity:1;border-bottom-color:currentColor}
.iconbtn{background:none;border:none;color:inherit;cursor:pointer;font-size:22px;padding:6px;line-height:1}
main{padding:16px;max-width:1400px;margin:0 auto}
.toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:14px}
input,select,textarea{font:inherit;color:var(--primary-text-color);background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:8px;padding:9px 10px;min-width:0}
input:focus,select:focus,textarea:focus{outline:2px solid var(--primary-color);outline-offset:-1px}
.grow{flex:1;min-width:180px}
button.b{font:inherit;font-size:14px;border-radius:8px;border:1px solid var(--divider-color);background:var(--card-background-color);color:var(--primary-text-color);padding:8px 14px;cursor:pointer;white-space:nowrap}
button.b.p{background:var(--primary-color);border-color:var(--primary-color);color:var(--text-primary-color,#fff)}
button.b.d{color:var(--error-color,#db4437);border-color:var(--error-color,#db4437)}
button.b.s{padding:4px 10px;font-size:13px}
button.b:disabled{opacity:.5;cursor:default}
.chips{display:flex;gap:6px;flex-wrap:wrap}
.chip{border:1px solid var(--divider-color);background:var(--card-background-color);color:var(--primary-text-color);border-radius:16px;padding:5px 12px;font-size:13px;cursor:pointer}
.chip.on{background:var(--primary-color);color:var(--text-primary-color,#fff);border-color:var(--primary-color)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(112px,1fr));gap:12px}
.card{background:var(--card-background-color);border-radius:12px;box-shadow:var(--ha-card-box-shadow,0 1px 3px rgba(0,0,0,.2));overflow:hidden;cursor:pointer;display:flex;flex-direction:column}
.card .cov{position:relative;aspect-ratio:2/3;background:var(--secondary-background-color);display:flex;align-items:center;justify-content:center;overflow:hidden}
.card .cov img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.ph{font-size:30px;font-weight:600;color:var(--secondary-text-color);text-transform:uppercase}
.card .inf{padding:7px 8px}
.card .t{font-weight:500;font-size:13.5px;line-height:1.25;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.muted{color:var(--secondary-text-color);font-size:12.5px}
.badge{display:inline-block;font-size:11px;padding:1px 7px;border-radius:10px;background:var(--secondary-background-color);color:var(--secondary-text-color);margin-right:4px}
.badge.m{background:rgba(255,152,0,.18);color:var(--warning-color,#ff9800)}
.badge.ok{background:rgba(76,175,80,.18);color:var(--success-color,#4caf50)}
.panel{background:var(--card-background-color);border-radius:12px;box-shadow:var(--ha-card-box-shadow,0 1px 3px rgba(0,0,0,.2));padding:14px 16px;margin-bottom:14px}
.panel h2{margin:0;font-size:20px;font-weight:500}
.panel h3{margin:0;font-size:16px;font-weight:500}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.sp{flex:1}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(74px,1fr));gap:8px;margin-top:12px}
.tile{position:relative;aspect-ratio:2/3;border-radius:6px;overflow:hidden;display:flex;align-items:center;justify-content:center;font-weight:600;font-size:15px;cursor:pointer;background:var(--secondary-background-color);border:2px solid transparent}
.tile img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.tile .n{position:absolute;left:3px;bottom:3px;background:rgba(0,0,0,.65);color:#fff;font-size:11px;padding:1px 5px;border-radius:4px}
.tile.miss{border:2px dashed var(--divider-color);color:var(--secondary-text-color);background:transparent}
.tile.wish{border:2px dashed var(--warning-color,#ff9800);color:var(--warning-color,#ff9800);background:rgba(255,152,0,.08)}
.tile.cov2{border:2px solid var(--success-color,#4caf50);color:var(--success-color,#4caf50);background:rgba(76,175,80,.08);font-size:11px;text-align:center;padding:3px}
.tile.own{border-color:var(--success-color,#4caf50)}
.legend{display:flex;gap:12px;flex-wrap:wrap;margin-top:8px}
.list .it{display:flex;gap:12px;align-items:center;padding:10px 0;border-bottom:1px solid var(--divider-color)}
.list .it:last-child{border-bottom:none}
.thumb{width:48px;height:72px;flex:none;border-radius:4px;background:var(--secondary-background-color);overflow:hidden;display:flex;align-items:center;justify-content:center}
.thumb img{width:100%;height:100%;object-fit:cover}
.it .txt{flex:1;min-width:0}
.it .txt b{font-weight:500}
.err{color:var(--error-color,#db4437);margin:8px 0}
.warn{background:rgba(255,152,0,.12);color:var(--primary-text-color);border-left:3px solid var(--warning-color,#ff9800);padding:8px 10px;border-radius:4px;margin:8px 0}
.empty{padding:40px 10px;text-align:center;color:var(--secondary-text-color)}
.spin{display:inline-block;width:16px;height:16px;border:2px solid var(--divider-color);border-top-color:var(--primary-color);border-radius:50%;animation:r 0.8s linear infinite;vertical-align:middle}
@keyframes r{to{transform:rotate(360deg)}}
.ov{position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:10;display:flex;align-items:flex-start;justify-content:center;padding:24px 8px;overflow-y:auto}
.dlg{background:var(--card-background-color);border-radius:14px;width:100%;max-width:640px;padding:18px 18px 14px;box-shadow:0 8px 30px rgba(0,0,0,.4)}
.dlg h3{margin:0 0 12px;font-size:18px;font-weight:500}
.fg{display:grid;grid-template-columns:1fr 1fr;gap:10px 12px}
.fg label{display:flex;flex-direction:column;gap:4px;font-size:12.5px;color:var(--secondary-text-color)}
.fg label.full{grid-column:1/-1}
.fg fieldset{grid-column:1/-1;border:1px solid var(--divider-color);border-radius:10px;padding:10px 12px}
.fg legend{font-size:12.5px;color:var(--secondary-text-color);padding:0 4px}
.chk{flex-direction:row!important;align-items:center;gap:8px!important;color:var(--primary-text-color)!important;font-size:14px!important}
.acts{display:flex;gap:8px;justify-content:flex-end;margin-top:16px;flex-wrap:wrap}
.toast{position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:#323232;color:#fff;padding:10px 16px;border-radius:8px;z-index:20;font-size:14px;max-width:90vw}
.uni{margin-bottom:18px}.uh{font-size:16px;font-weight:500;margin:4px 0 10px}
.typ{margin-bottom:10px}.th{font-size:20px;font-weight:500;margin:6px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--divider-color)}
.stats{display:flex;gap:18px;flex-wrap:wrap;margin-bottom:14px}
.stats div{font-size:13px;color:var(--secondary-text-color)}
.stats b{display:block;font-size:22px;color:var(--primary-text-color);font-weight:500}
@media(max-width:600px){.tiles{grid-template-columns:repeat(auto-fill,minmax(52px,1fr));gap:6px}.fg{grid-template-columns:1fr}main{padding:10px}.grid{grid-template-columns:repeat(auto-fill,minmax(84px,1fr));gap:8px}}
`;

class BibliothequePanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._data = null;
    this._view = "collection";
    this._serieId = null;
    this._filter = { q: "", type: "", personne: "" };
    this._localHits = null;
    this._add = { mode: "isbn", isbn: "", query: "", loading: false, result: null, error: "" };
    this._dialog = null;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      this._render();
      this._subscribe();
    }
  }
  get hass() { return this._hass; }
  set narrow(v) { this._narrow = v; }
  set panel(v) { this._panel = v; }
  set route(v) { this._route = v; this._deepLink(); }

  // Lien direct /bibliotheque?serie=<id> (carte « Séries »)
  _deepLink() {
    const sid = new URLSearchParams(location.search).get("serie");
    if (!sid) { this._deepDone = null; return; }
    if (!this._data || sid === this._deepDone) return;
    this._deepDone = sid;
    if (this._data.series.some((x) => x.id === sid)) this._setView("serie", sid);
  }

  connectedCallback() { if (this._hass && !this._unsub) this._subscribe(); }
  disconnectedCallback() {
    if (this._unsub) { this._unsub.then((u) => u && u()).catch(() => {}); this._unsub = null; }
  }

  get admin() { return !!this._hass?.user?.is_admin; }

  _subscribe() {
    if (!this._hass?.connection || this._unsub) return;
    this._unsub = this._hass.connection
      .subscribeMessage((data) => { const first = !this._data; this._data = data; this._renderMain(); if (first) this._deepLink(); }, { type: "bibliotheque/subscribe" })
      .catch((e) => { this._fatal = e.message || String(e); this._unsub = null; this._renderMain(); });
  }

  _ws(msg) { return this._hass.callWS(msg); }

  _toast(text) {
    const old = this.shadowRoot.querySelector(".toast");
    if (old) old.remove();
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = text;
    this.shadowRoot.appendChild(el);
    setTimeout(() => el.remove(), 3500);
  }

  async _write(msg, okText) {
    try {
      const res = await this._ws(msg);
      if (okText) this._toast(okText);
      return res;
    } catch (e) {
      this._toast("Erreur : " + (e.message || e.code || e));
      throw e;
    }
  }

  // ------------------------------------------------------------ données

  _idx() {
    const d = this._data || { personnes: [], univers: [], series: [], editions: [], volumes: [], locations: [], manquants: {}, stats: {} };
    const series = new Map(d.series.map((s) => [s.id, s]));
    const editions = new Map(d.editions.map((e) => [e.id, e]));
    const edBySerie = new Map();
    d.editions.forEach((e) => { if (!edBySerie.has(e.serie_id)) edBySerie.set(e.serie_id, []); edBySerie.get(e.serie_id).push(e); });
    const volByEd = new Map();
    d.volumes.forEach((v) => { if (!volByEd.has(v.edition_id)) volByEd.set(v.edition_id, []); volByEd.get(v.edition_id).push(v); });
    const locations = new Map(d.locations.map((l) => [l.id, l]));
    const personnes = new Map((d.personnes || []).map((p) => [p.id, p]));
    const univers = new Map((d.univers || []).map((u) => [u.id, u]));
    return { d, series, editions, edBySerie, volByEd, locations, personnes, univers };
  }

  _serieInfo(ix, serie) {
    const eds = ix.edBySerie.get(serie.id) || [];
    let owned = 0, wish = 0, miss = 0, cover = "";
    eds.forEach((e) => {
      (ix.volByEd.get(e.id) || []).forEach((v) => {
        if (v.statut === "possede") { owned++; if (!cover && v.couverture) cover = v.couverture; }
        else wish++;
      });
      miss += (ix.d.manquants[e.id] || []).length;
    });
    return { eds, owned, wish, miss, cover };
  }

  _locLabel(l) { return l ? [l.piece, l.etagere].filter(Boolean).join(" – ") : ""; }

  _volLabel(ix, v) {
    const e = ix.editions.get(v.edition_id) || {};
    const s = ix.series.get(e.serie_id) || {};
    let t = s.nom || "?";
    if (v.numero) t += ` T.${v.numero}`;
    if (v.titre && norm(v.titre) !== norm(s.nom)) t += ` – ${v.titre}`;
    if (e.nom && norm(e.nom) !== "originale") t += ` (${e.nom})`;
    return t;
  }

  // ------------------------------------------------------------ rendu

  _render() {
    const tabs = [
      ["collection", "Collection"],
      ["ajout", "Ajouter"],
      ["envies", "Envies"],
      ["reglages", "Réglages"],
    ].filter(([k]) => this.admin || (k !== "ajout" && k !== "reglages"));
    const active = this._view === "serie" ? "collection" : this._view;
    this.shadowRoot.innerHTML = `<style>${STYLE}</style>
      <header>
        <button class="iconbtn" data-a="menu" title="Menu">☰</button>
        <h1>Bibliothèque</h1>
        <div class="tabs">${tabs.map(([k, l]) => `<button class="tab ${k === active ? "on" : ""}" data-a="tab" data-v="${k}">${l}</button>`).join("")}</div>
      </header>
      <main id="main"></main>`;
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
    this.shadowRoot.addEventListener("input", (ev) => this._onInput(ev));
    this.shadowRoot.addEventListener("change", (ev) => this._onChange(ev));
    this.shadowRoot.addEventListener("keydown", (ev) => this._onKey(ev));
    this.shadowRoot.addEventListener("submit", (ev) => this._onSubmit(ev));
    this._renderMain();
  }

  _setView(view, serieId = null) {
    this._view = view;
    this._serieId = serieId;
    this.shadowRoot.querySelectorAll(".tab").forEach((t) =>
      t.classList.toggle("on", t.dataset.v === (view === "serie" ? "collection" : view)));
    this._renderMain();
    this.scrollTo?.(0, 0);
    window.scrollTo(0, 0);
  }

  _renderMain() {
    const main = this.shadowRoot.getElementById("main");
    if (!main) return;
    if (this._fatal) { main.innerHTML = `<div class="err">Impossible de charger la bibliothèque : ${esc(this._fatal)}</div>`; return; }
    if (!this._data) { main.innerHTML = `<div class="empty"><span class="spin"></span> Chargement…</div>`; return; }
    const v = this._view;
    if (v === "collection") main.innerHTML = this._vCollection();
    else if (v === "serie") main.innerHTML = this._vSerie();
    else if (v === "ajout") main.innerHTML = this._vAjout();
    else if (v === "envies") main.innerHTML = this._vEnvies();
    else if (v === "reglages") main.innerHTML = this._vReglages();
    if (v === "collection") this._renderSeriesGrid();
    if (!this.shadowRoot.querySelector(".ov")) this._renderDialog();
  }

  // ------------------------------------------------------------ collection

  _filterChips() {
    const chips = [["", "Tous types"], ...Object.entries(TYPES)]
      .map(([k, l]) => `<button class="chip ${this._filter.type === k ? "on" : ""}" data-a="ftype" data-v="${k}">${l}</button>`).join("");
    const pers = this._data.personnes || [];
    const pchips = pers.length ? [["", "Tout le monde"], ...pers.slice().sort((a, b) => norm(a.nom).localeCompare(norm(b.nom))).map((p) => [p.id, p.nom]), ["none", "Sans propriétaire"]]
      .map(([k, l]) => `<button class="chip ${this._filter.personne === k ? "on" : ""}" data-a="fpers" data-v="${k}">${esc(l)}</button>`).join("") : "";
    return { chips, pchips };
  }

  _keepSerie(s) {
    const f = this._filter;
    if (!s) return false;
    if (f.type && s.type !== f.type) return false;
    if (f.personne === "none") return !s.personne_id;
    return !f.personne || s.personne_id === f.personne;
  }

  _vCollection() {
    const st = this._data.stats || {};
    const { chips, pchips } = this._filterChips();
    return `
      <div class="stats">
        <div><b>${st.livres ?? 0}</b>livres</div><div><b>${st.series ?? 0}</b>séries</div>
        <div><b>${st.manquants ?? 0}</b>tomes manquants</div><div><b>${st.envies ?? 0}</b>envies</div>
      </div>
      <div class="toolbar">
        <input class="grow" id="q" type="search" placeholder="Rechercher dans ma collection (titre, auteur, ISBN…)" value="${esc(this._filter.q)}">
        ${this.admin ? `<button class="b p" data-a="tab" data-v="ajout">+ Ajouter</button>` : ""}
      </div>
      ${pchips ? `<div class="toolbar chips">${pchips}</div>` : ""}
      <div class="toolbar chips">${chips}</div>
      <div id="sgrid"></div>`;
  }

  _renderSeriesGrid() {
    const box = this.shadowRoot.getElementById("sgrid");
    if (!box) return;
    const ix = this._idx();
    let list;
    if (this._filter.q && this._localHits) {
      list = this._localHits.map((h) => ix.series.get(h.serie_id)).filter(Boolean);
    } else {
      list = [...ix.series.values()].sort((a, b) => norm(a.nom).localeCompare(norm(b.nom)));
    }
    if (this._filter.type) list = list.filter((s) => s.type === this._filter.type);
    if (this._filter.personne === "none") list = list.filter((s) => !s.personne_id);
    else if (this._filter.personne) list = list.filter((s) => s.personne_id === this._filter.personne);
    if (!list.length) {
      box.innerHTML = `<div class="empty">${ix.series.size ? "Aucune série ne correspond." : "La bibliothèque est vide. Commence par « Ajouter »."}</div>`;
      return;
    }
    // Une section par type (BD, Manga…), puis dans chaque type :
    // les séries seules dans leur univers côte à côte, puis les univers à plusieurs séries.
    const sorted = !(this._filter.q && this._localHits);
    const sections = Object.keys(TYPES).map((t) => {
      const ss = list.filter((s) => (TYPES[s.type] ? s.type : "autre") === t);
      if (!ss.length) return "";
      const n = ss.length;
      return `<section class="typ"><h2 class="th">${TYPES[t]} <span class="muted">${n} série${n > 1 ? "s" : ""}</span></h2>${this._byUnivers(ix, ss, sorted)}</section>`;
    });
    box.innerHTML = sections.join("");
  }

  _byUnivers(ix, list, sorted) {
    const groups = new Map();
    list.forEach((s) => {
      const key = s.univers_id || "";
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(s);
    });
    const keys = [...groups.keys()];
    if (sorted) keys.sort((a, b) => norm((ix.univers.get(a) || {}).nom).localeCompare(norm((ix.univers.get(b) || {}).nom)));
    const singles = [];
    const blocks = [];
    keys.forEach((k) => {
      const u = ix.univers.get(k);
      const ss = groups.get(k);
      if (ss.length === 1) singles.push(ss[0]);
      else blocks.push(`<div class="uni"><h3 class="uh">${esc(u ? u.nom : "Sans univers")} <span class="muted">${ss.length} séries</span></h3>${this._cards(ix, ss)}</div>`);
    });
    return (singles.length ? `<div class="uni">${this._cards(ix, singles)}</div>` : "") + blocks.join("");
  }

  _cards(ix, list) {
    return `<div class="grid">${list.map((s) => {
      const i = this._serieInfo(ix, s);
      return `<div class="card" data-a="serie" data-id="${s.id}">
        <div class="cov"><span class="ph">${esc((s.nom || "?").slice(0, 2))}</span>${i.cover ? `<img loading="lazy" src="${esc(i.cover)}" alt="" onerror="this.remove()">` : ""}</div>
        <div class="inf"><div class="t">${esc(s.nom)}</div>
          <div class="muted"><span class="badge">${TYPES[s.type] || s.type}</span>${i.owned} tome${i.owned > 1 ? "s" : ""}</div>
          <div class="muted">${i.miss ? `<span class="badge m">${i.miss} manquant${i.miss > 1 ? "s" : ""}</span>` : ""}${i.wish ? `<span class="badge">${i.wish} envie${i.wish > 1 ? "s" : ""}</span>` : ""}</div>
          ${s.personne_id && ix.personnes.get(s.personne_id) ? `<div class="muted">👤 ${esc(ix.personnes.get(s.personne_id).nom)}</div>` : ""}
        </div></div>`;
    }).join("")}</div>`;
  }

  // ------------------------------------------------------------ série

  _vSerie() {
    const ix = this._idx();
    const s = ix.series.get(this._serieId);
    if (!s) return `<div class="empty">Série introuvable. <button class="b" data-a="tab" data-v="collection">Retour</button></div>`;
    const eds = (ix.edBySerie.get(s.id) || []).slice().sort((a, b) => (a.ajoute_le || "").localeCompare(b.ajoute_le || ""));
    const admin = this.admin;
    const head = `<div class="panel">
      <div class="row"><button class="b s" data-a="tab" data-v="collection">← Collection</button><span class="sp"></span>
        <a class="b s" style="text-decoration:none" target="_blank" rel="noopener noreferrer"
          href="${esc(this._bdtLink(ix, s, eds))}">Voir sur Bédéthèque ↗</a>
        ${admin && this._emptyCount(ix, eds) ? `<button class="b s" data-a="completeSerie" title="Cherche titre, auteurs, année et couverture des tomes vides">🔎 Compléter les tomes vides (${this._emptyCount(ix, eds)})</button>` : ""}
        ${admin ? `<button class="b s" data-a="editSerie">Modifier</button><button class="b s" data-a="addEdition">+ Édition</button><button class="b s d" data-a="delSerie">Supprimer</button>` : ""}</div>
      <h2 style="margin-top:10px">${esc(s.nom)}</h2>
      <div class="muted"><span class="badge">${TYPES[s.type] || s.type}</span>${s.envie ? `<span class="badge m">Collection en envie</span>` : ""}${esc(s.auteurs || "")}</div>
      <div class="muted" style="margin-top:4px">Univers : ${esc((ix.univers.get(s.univers_id) || {}).nom || "—")} · Propriétaire : ${esc((ix.personnes.get(s.personne_id) || {}).nom || "personne")}
        · Rangée : ${esc(this._locLabel(ix.locations.get(s.emplacement_id)) || "non rangée")}</div>
      ${s.notes ? `<div class="muted" style="margin-top:6px;white-space:pre-wrap">${esc(s.notes)}</div>` : ""}
    </div>`;
    if (!eds.length) return head + `<div class="empty">Aucune édition. ${admin ? `<button class="b" data-a="addEdition">+ Édition</button>` : ""}</div>`;
    return head + eds.map((e) => this._vEdition(ix, s, e)).join("");
  }

  _emptyCount(ix, eds) {
    // Tomes numérotés sans titre ni ISBN (créés avec « Je l'ai » / « Envie »)
    return eds.reduce((n, e) => n + (ix.volByEd.get(e.id) || []).filter(
      (v) => !v.isbn && !v.titre && !v.contient && isInt(v.numero)).length, 0);
  }

  _allEditionOptions(selected) {
    // Toutes les éditions, groupées par série : permet de déplacer un tome vers une autre série.
    const ix = this._idx();
    return [...ix.series.values()].sort((a, b) => norm(a.nom).localeCompare(norm(b.nom))).map((s) => {
      const eds = ix.edBySerie.get(s.id) || [];
      if (!eds.length) return "";
      return `<optgroup label="${esc(s.nom)}">${eds.map((e) => `<option value="${e.id}" ${e.id === selected ? "selected" : ""}>${esc(s.nom)} – ${esc(e.nom)}</option>`).join("")}</optgroup>`;
    }).join("");
  }

  _bdtLink(ix, s, eds) {
    // 1) lien enregistré sur la série ; 2) recherche par ISBN d'un tome ; 3) recherche par nom.
    if (s.lien && /^https?:\/\//.test(s.lien)) return s.lien;
    const isbn = eds.flatMap((e) => ix.volByEd.get(e.id) || []).map((v) => v.isbn).find(Boolean) || "";
    // La Bédéthèque range les articles à la fin : « Aventures de Kirby (Les) ».
    const nom = String(s.nom || "").replace(/^(les|le|la|l'|l’|un|une|des)\s*/i, "");
    const q = new URLSearchParams({ RechIdSerie: "", RechSerie: isbn ? "" : nom, RechTitre: "", RechIdAuteur: "", RechAuteur: "",
      RechEditeur: "", RechCollection: "", RechOrigine: "", RechDL: "", RechISBN: isbn, RechEO: "0" });
    return `https://m.bedetheque.com/album?${q.toString()}`;
  }

  _coveredBy(ix, editionId) {
    // n -> libellé de l'intégrale qui le contient
    const map = new Map();
    ix.d.volumes.forEach((v) => {
      const c = v.contient;
      if (v.statut === "possede" && c && c.edition_id === editionId) {
        for (let n = c.de; n <= c.a; n++) if (!map.has(n)) map.set(n, v);
      }
    });
    return map;
  }

  _vEdition(ix, s, e) {
    const vols = (ix.volByEd.get(e.id) || []).slice().sort((a, b) => cmpNum(a.numero, b.numero));
    const byNum = new Map();
    const others = [];
    vols.forEach((v) => {
      if (isInt(v.numero)) {
        const n = parseInt(v.numero, 10);
        if (!byNum.has(n)) byNum.set(n, []);
        byNum.get(n).push(v);
      } else others.push(v);
    });
    const covered = this._coveredBy(ix, e.id);
    const nums = [...byNum.keys()];
    const top = Math.max(e.tomes_parus || 0, nums.length ? Math.max(...nums) : 0);
    const owned = vols.filter((v) => v.statut === "possede").length;
    const miss = (ix.d.manquants[e.id] || []).length;
    const toWish = (ix.d.manquants[e.id] || []).filter((n) => !byNum.has(n)).length;
    const tiles = [];
    const tile = (v) => {
      const cls = v.statut === "possede" ? "own" : "wish";
      const img = v.couverture && v.statut === "possede"
        ? `<img loading="lazy" src="${esc(v.couverture)}" alt="" onerror="this.nextElementSibling&&this.nextElementSibling.remove();this.remove()"><span class="n">${esc(v.numero || "")}</span>` : "";
      return `<div class="tile ${cls}" data-a="tome" data-id="${v.id}" title="${esc(this._volLabel(ix, v))}${v.statut === "envie" ? " (envie)" : ""}">${esc(v.numero || "?")}${img}</div>`;
    };
    for (let n = 1; n <= top; n++) {
      if (byNum.has(n)) byNum.get(n).forEach((v) => tiles.push(tile(v)));
      else if (covered.has(n)) {
        const iv = covered.get(n);
        tiles.push(`<div class="tile cov2" data-a="tome" data-id="${iv.id}" title="Inclus dans ${esc(this._volLabel(ix, iv))}">${n}<br>intégrale</div>`);
      } else tiles.push(`<div class="tile miss" data-a="missing" data-ed="${e.id}" data-n="${n}" title="Tome ${n} manquant">${n}</div>`);
    }
    others.forEach((v) => tiles.push(tile(v)));
    const admin = this.admin;
    return `<div class="panel">
      <div class="row"><h3>${esc(e.nom)}</h3>
        ${e.editeur ? `<span class="muted">${esc(e.editeur)}</span>` : ""}
        <span class="badge ${miss ? "m" : "ok"}">${owned} possédé${owned > 1 ? "s" : ""}${e.tomes_parus ? ` / ${e.tomes_parus} parus` : ""}</span>
        ${e.terminee ? `<span class="badge ok">terminée</span>` : ""}
        ${miss ? `<span class="badge m">${miss} manquant${miss > 1 ? "s" : ""}</span>` : ""}
        <span class="sp"></span>
        ${admin && toWish ? `<button class="b s" data-a="wishMissing" data-id="${e.id}" title="Ajoute aux envies les ${toWish} tomes manquants">+ Manquants en envie (${toWish})</button>` : ""}
        ${admin ? `<button class="b s" data-a="addTome" data-ed="${e.id}">+ Tome</button><button class="b s" data-a="editEdition" data-id="${e.id}">Modifier</button><button class="b s d" data-a="delEdition" data-id="${e.id}">Supprimer</button>` : ""}
      </div>
      ${tiles.length ? `<div class="tiles">${tiles.join("")}</div>` : `<div class="muted" style="margin-top:8px">Aucun tome.</div>`}
      ${others.length && e.tomes_parus ? `<div class="warn">${others.length} tome${others.length > 1 ? "s" : ""} sans numéro (à la fin de la grille) : touche-les et indique leur numéro pour qu'ils comptent dans les ${e.tomes_parus} tomes.</div>` : ""}
      ${!e.tomes_parus ? `<div class="muted" style="margin-top:8px">Indique le nombre de tomes parus (Modifier) pour voir tous les manquants.</div>` : ""}
    </div>`;
  }

  // ------------------------------------------------------------ ajout

  _vAjout() {
    if (!this.admin) return `<div class="empty">Réservé aux administrateurs.</div>`;
    const a = this._add;
    const scan = this._canScan();
    const tabs = `<div class="toolbar chips">
      <button class="chip ${a.mode === "isbn" ? "on" : ""}" data-a="amode" data-v="isbn">Par ISBN</button>
      <button class="chip ${a.mode === "recherche" ? "on" : ""}" data-a="amode" data-v="recherche">Par titre / auteur</button>
      <span class="sp"></span><button class="b" data-a="manual">Saisie manuelle</button></div>`;
    const form = a.mode === "isbn"
      ? `<form class="toolbar" data-f="isbn"><input class="grow" name="isbn" inputmode="numeric" autocomplete="off" placeholder="ISBN (10 ou 13 chiffres, au dos du livre)" value="${esc(a.isbn)}">
          <button class="b p" type="submit">Chercher</button>${scan ? `<button class="b" type="button" data-a="scan">📷 Scanner</button>` : ""}</form>
          ${scan ? "" : `<div class="muted">Le scan du code-barres est disponible dans l'application Home Assistant du téléphone.</div>`}`
      : `<form class="toolbar" data-f="search"><input class="grow" name="query" autocomplete="off" placeholder="Mots du titre, de la série ou de l'auteur (fautes tolérées)" value="${esc(a.query)}">
          <button class="b p" type="submit">Chercher</button></form>
          <div class="muted">Recherche sur la BnF puis Open Library. Pas besoin du titre exact : quelques mots suffisent.</div>`;
    return `<div class="panel">${tabs}${form}</div>${this._vResults()}`;
  }

  _vResults() {
    const a = this._add;
    if (a.loading) return `<div class="empty"><span class="spin"></span> Recherche en cours…</div>`;
    if (a.error) return `<div class="err">${esc(a.error)}</div>`;
    const r = a.result;
    if (!r) return "";
    const warn = [];
    if (r.deja_present) warn.push(`<div class="warn">Déjà dans ta bibliothèque : <b>${esc(r.deja_present)}</b></div>`);
    if (r.erreurs && r.erreurs.length) warn.push(`<div class="muted">Sources indisponibles : ${esc(r.erreurs.join(" · "))}</div>`);
    if (!r.resultats.length) {
      return `<div class="panel">${warn.join("")}<div class="empty">Rien trouvé${r.isbn ? ` pour l'ISBN ${esc(r.isbn)}` : ""}.
        <div style="margin-top:10px"><button class="b p" data-a="manual">Saisir à la main</button></div></div></div>`;
    }
    return `<div class="panel">${warn.join("")}<div class="list">${r.resultats.map((c, i) => `
      <div class="it"><div class="thumb">${c.couverture ? `<img loading="lazy" src="${esc(c.couverture)}" alt="" onerror="this.remove()">` : ""}</div>
        <div class="txt"><b>${esc(c.serie || c.titre)}${c.numero ? ` T.${esc(c.numero)}` : ""}</b>${c.titre && norm(c.titre) !== norm(c.serie) ? ` – ${esc(c.titre)}` : ""}
          <div class="muted">${esc([c.auteurs, c.editeur, c.annee].filter(Boolean).join(" · "))}</div>
          <div class="muted">${c.isbn ? `ISBN ${esc(c.isbn)} · ` : ""}<span class="badge">${c.source === "bnf" ? "BnF" : "Open Library"}</span>${c.collection ? `<span class="badge">${esc(c.collection)}</span>` : ""}</div></div>
        <button class="b p s" data-a="pick" data-i="${i}">Choisir</button></div>`).join("")}</div>
      <div class="acts"><button class="b" data-a="manual">Pas dans la liste : saisie manuelle</button></div></div>`;
  }

  async _searchIsbn(raw) {
    this._add.isbn = raw;
    if (!isbnOk(raw)) { this._add.error = "ISBN invalide : il faut 10 ou 13 chiffres (978… / 979…)."; this._add.result = null; this._renderMain(); return; }
    this._add.loading = true; this._add.error = ""; this._renderMain();
    try { this._add.result = await this._ws({ type: "bibliotheque/lookup_isbn", isbn: raw }); }
    catch (e) { this._add.error = "Erreur : " + (e.message || e); }
    this._add.loading = false;
    this._renderMain();
    const r = this._add.result;
    if (r && r.resultats.length === 1 && !r.deja_present) this._openBook({ ...r.resultats[0] });
  }

  async _searchText(q) {
    this._add.query = q;
    if (!q.trim()) return;
    this._add.loading = true; this._add.error = ""; this._renderMain();
    try { this._add.result = await this._ws({ type: "bibliotheque/search_online", query: q }); }
    catch (e) { this._add.error = "Erreur : " + (e.message || e); }
    this._add.loading = false;
    this._renderMain();
  }

  // ------------------------------------------------------------ scan (app compagnon)

  _canScan() {
    const ext = this._hass?.auth?.external;
    return !!(ext && ext.config && ext.config.hasBarCodeScanner);
  }

  _scan() {
    // L'app compagnon renvoie le résultat via window.externalBus : on l'intercepte
    // le temps du scan, puis on laisse Home Assistant traiter le message normalement.
    const ext = this._hass.auth.external;
    const orig = window.externalBus;
    if (typeof orig !== "function") { this._toast("Scanner indisponible"); return; }
    const restore = () => { if (window.externalBus === wrapper) window.externalBus = orig; };
    const wrapper = (raw) => {
      let msg = raw;
      if (typeof raw === "string") { try { msg = JSON.parse(raw); } catch (e) { msg = {}; } }
      if (msg && msg.type === "command" && msg.command === "bar_code/scan_result") {
        restore();
        ext.fireMessage({ type: "bar_code/close" });
        const code = msg.payload?.rawValue || "";
        setTimeout(() => { this._add.mode = "isbn"; this._searchIsbn(code); }, 0);
      } else if (msg && msg.type === "command" && msg.command === "bar_code/aborted") {
        restore();
        if (msg.payload?.reason === "alternative_options") setTimeout(() => this.shadowRoot.querySelector('input[name="isbn"]')?.focus(), 300);
      }
      return orig(raw);
    };
    window.externalBus = wrapper;
    ext.fireMessage({
      type: "bar_code/scan",
      payload: {
        title: "Scanner un livre",
        description: "Vise le code-barres ISBN au dos du livre.",
        alternative_option_label: "Saisir l'ISBN",
      },
    });
  }

  // ------------------------------------------------------------ envies

  _vEnvies() {
    const ix = this._idx();
    const admin = this.admin;
    const { chips, pchips } = this._filterChips();
    const byName = (a, b) => norm(a.nom).localeCompare(norm(b.nom));
    const who = (s) => (ix.personnes.get(s.personne_id) || {}).nom || "";
    // 1. Collections en envie
    const cols = [...ix.series.values()].filter((s) => s.envie && this._keepSerie(s)).sort(byName);
    const colHtml = cols.map((s) => {
      const eds = ix.edBySerie.get(s.id) || [];
      const vols = eds.flatMap((e) => ix.volByEd.get(e.id) || []);
      const owned = vols.filter((v) => v.statut === "possede").length;
      const wished = vols.filter((v) => v.statut === "envie").length;
      const parus = eds.reduce((n, e) => n + (e.tomes_parus || 0), 0);
      const cover = vols.find((v) => v.couverture);
      return `<div class="it">
        <div class="thumb" data-a="serie" data-id="${s.id}" style="cursor:pointer">${cover ? `<img loading="lazy" src="${esc(cover.couverture)}" alt="" onerror="this.remove()">` : ""}</div>
        <div class="txt" data-a="serie" data-id="${s.id}" style="cursor:pointer"><b>${esc(s.nom)}</b>
          <div class="muted"><span class="badge">${TYPES[s.type] || s.type}</span>${esc([who(s), owned + " possédé" + (owned > 1 ? "s" : "") + (parus ? " / " + parus + " parus" : ""), wished ? wished + " tome" + (wished > 1 ? "s" : "") + " en envie" : ""].filter(Boolean).join(" · "))}</div></div>
        ${admin ? `<button class="b s" data-a="unwishSerie" data-id="${s.id}" title="Retirer la collection des envies">✕</button>` : ""}
      </div>`;
    }).join("");
    // 2. Tomes en envie, groupés par série
    const groups = new Map();
    ix.d.volumes.filter((v) => v.statut === "envie").forEach((v) => {
      const e = ix.editions.get(v.edition_id) || {};
      const s = ix.series.get(e.serie_id);
      if (!this._keepSerie(s)) return;
      if (!groups.has(s.id)) groups.set(s.id, []);
      groups.get(s.id).push(v);
    });
    const tomeHtml = [...groups.entries()].map(([sid, vols]) => ix.series.get(sid))
      .sort(byName).map((s) => {
        const vols = groups.get(s.id).slice().sort((a, b) => (a.edition_id || "").localeCompare(b.edition_id || "") || cmpNum(a.numero, b.numero));
        const multiEd = new Set(vols.map((v) => v.edition_id)).size > 1;
        const loc = this._locLabel(ix.locations.get(s.emplacement_id));
        return `<div class="panel">
          <div class="row"><h3 data-a="serie" data-id="${s.id}" style="cursor:pointer;margin:0">${esc(s.nom)} ›</h3>
            <span class="badge m">${vols.length} envie${vols.length > 1 ? "s" : ""}</span><span class="sp"></span>
            <span class="muted">${esc([who(s), loc].filter(Boolean).join(" · "))}</span></div>
          <div class="tiles" style="grid-template-columns:repeat(auto-fill,minmax(92px,1fr))">${vols.map((v) => {
            const e = ix.editions.get(v.edition_id) || {};
            const lab = (v.numero ? "T." + v.numero : "") + (multiEd && e.nom ? " " + e.nom : "");
            return `<div>
              <div class="tile wish" data-a="tome" data-id="${v.id}" title="${esc(this._volLabel(ix, v))}">${v.couverture ? `<img loading="lazy" src="${esc(v.couverture)}" alt="" onerror="this.remove()"><span class="n">${esc(lab)}</span>` : esc(lab || "?")}</div>
              ${v.titre ? `<div class="muted" style="font-size:11px;margin-top:3px;line-height:1.2">${esc(v.titre)}</div>` : ""}
              ${admin ? `<div class="row" style="gap:4px;margin-top:4px;flex-wrap:nowrap"><button class="b p s" style="flex:1;padding:4px 0" data-a="acquis" data-id="${v.id}" title="Je l'ai acheté">✓</button><button class="b s d" style="flex:1;padding:4px 0" data-a="delTome" data-id="${v.id}" title="Retirer des envies">✕</button></div>` : ""}
            </div>`;
          }).join("")}</div>
        </div>`;
      }).join("");
    const filters = `${pchips ? `<div class="toolbar chips">${pchips}</div>` : ""}<div class="toolbar chips">${chips}</div>`;
    if (!colHtml && !tomeHtml) {
      const any = ix.d.volumes.some((v) => v.statut === "envie") || ix.d.series.some((s) => s.envie);
      return filters + `<div class="empty">${any ? "Aucune envie ne correspond aux filtres." : "Aucune envie pour le moment."}<br><span class="muted">Dans une série : touche un tome manquant, « + Manquants en envie » sur une édition, ou coche « Collection en envie » (Modifier).</span></div>`;
    }
    return filters
      + (colHtml ? `<h3 style="margin:14px 4px 6px">Collections en envie</h3><div class="panel list">${colHtml}</div>` : "")
      + (tomeHtml ? `<h3 style="margin:14px 4px 6px">Tomes en envie</h3>${tomeHtml}` : "");
  }

  // ------------------------------------------------------------ réglages

  _vReglages() {
    const ix = this._idx();
    const byName = (a, b) => norm(a.nom).localeCompare(norm(b.nom));
    // Compteurs
    const seriesPers = new Map(), seriesUni = new Map(), volsLoc = new Map();
    ix.d.series.forEach((s) => {
      if (s.personne_id) seriesPers.set(s.personne_id, (seriesPers.get(s.personne_id) || 0) + 1);
      if (s.univers_id) seriesUni.set(s.univers_id, (seriesUni.get(s.univers_id) || 0) + 1);
    });
    ix.d.volumes.forEach((v) => { if (v.emplacement_id) volsLoc.set(v.emplacement_id, (volsLoc.get(v.emplacement_id) || 0) + 1); });
    const pers = [...ix.personnes.values()].sort(byName);
    const unis = [...ix.univers.values()].sort(byName);
    const locs = ix.d.locations.slice().sort((a, b) => norm(this._locLabel(a)).localeCompare(norm(this._locLabel(b))));
    const row = (label, sub, kind, id) => `<div class="it"><div class="txt"><b>${esc(label)}</b><div class="muted">${sub}</div></div>
      <button class="b s" data-a="rename" data-k="${kind}" data-id="${id}">Renommer</button><button class="b s d" data-a="delItem" data-k="${kind}" data-id="${id}">✕</button></div>`;
    return `
    <div class="panel"><h3>Personnes</h3><div class="muted" style="margin:4px 0 10px">À qui appartient chaque série.</div>
      <form class="toolbar" data-f="pers"><input class="grow" name="nom" placeholder="Prénom"><button class="b p" type="submit">Ajouter</button></form>
      <div class="list">${pers.map((p) => row(p.nom, `${seriesPers.get(p.id) || 0} série(s)`, "personne", p.id)).join("") || `<div class="muted">Aucune personne.</div>`}</div></div>
    <div class="panel"><h3>Univers</h3><div class="muted" style="margin:4px 0 10px">Regroupe des séries (ex. Dragon Ball → Dragon Ball, Dragon Ball Z, Dragon Ball Super). Créé automatiquement avec chaque nouvelle série.</div>
      <form class="toolbar" data-f="uni"><input class="grow" name="nom" placeholder="Nom de l'univers"><button class="b p" type="submit">Ajouter</button></form>
      <div class="list">${unis.map((u) => row(u.nom, `${seriesUni.get(u.id) || 0} série(s)`, "univers", u.id)).join("") || `<div class="muted">Aucun univers.</div>`}</div></div>
    <div class="panel"><h3>Emplacements</h3><div class="muted" style="margin:4px 0 10px">Pièce et étagère où est rangé chaque livre (facultatif).</div>
      <form class="toolbar" data-f="loc"><input class="grow" name="piece" placeholder="Pièce (ex. Salon)"><input class="grow" name="etagere" placeholder="Meuble / étagère (ex. Kallax haut)">
        <button class="b p" type="submit">Ajouter</button></form>
      ${locs.length ? `<div class="list">${locs.map((l) => `<div class="it"><div class="txt"><b>${esc(this._locLabel(l))}</b><div class="muted">${volsLoc.get(l.id) || 0} livre(s)</div></div>
        <button class="b s" data-a="editLoc" data-id="${l.id}">Modifier</button><button class="b s d" data-a="delLoc" data-id="${l.id}">✕</button></div>`).join("")}</div>`
        : `<div class="muted">Aucun emplacement.</div>`}
    </div>`;
  }

  // ------------------------------------------------------------ dialogues

  _renderDialog() {
    this.shadowRoot.querySelector(".ov")?.remove();
    const d = this._dialog;
    if (!d) return;
    const html = d.kind === "book" ? this._dlgBook(d)
      : d.kind === "serie" ? this._dlgSerie(d)
      : d.kind === "edition" ? this._dlgEdition(d)
      : d.kind === "tome" ? this._dlgTome(d)
      : d.kind === "missing" ? this._dlgMissing(d)
      : d.kind === "loc" ? this._dlgLoc(d)
      : d.kind === "msg" ? this._dlgMsg(d)
      : d.kind === "pick" ? this._dlgPick(d)
      : d.kind === "fill" ? this._dlgFill(d) : "";
    const ov = document.createElement("div");
    ov.className = "ov";
    ov.innerHTML = `<div class="dlg">${html}</div>`;
    ov.addEventListener("click", (ev) => { if (ev.target === ov) this._closeDialog(); });
    this.shadowRoot.appendChild(ov);
    if (d.kind === "book") this._syncBookForm();
  }

  _closeDialog() { this._dialog = null; this._renderDialog(); }

  _locOptions(selected) {
    const ix = this._idx();
    return `<option value="">— Non rangé —</option>` + ix.d.locations
      .slice().sort((a, b) => norm(this._locLabel(a)).localeCompare(norm(this._locLabel(b))))
      .map((l) => `<option value="${l.id}" ${l.id === selected ? "selected" : ""}>${esc(this._locLabel(l))}</option>`).join("")
      + (this.admin ? `<option value="__new__">+ Nouvel emplacement…</option>` : "");
  }

  _newPersField() {
    return `<label data-pnew style="display:none">Prénom de la nouvelle personne<input name="personne_new" autocomplete="off"></label>`;
  }

  _newLocFields() {
    return `<label data-lnew style="display:none">Nouvelle pièce<input name="loc_piece" autocomplete="off" placeholder="ex. Chambre Nathan"></label>
      <label data-lnew style="display:none">Nouvelle étagère<input name="loc_etagere" autocomplete="off" placeholder="ex. Étagère du haut"></label>`;
  }

  _toggleNew(f) {
    const pers = f.personne_id;
    const persVisible = pers && pers.closest("label").style.display !== "none";
    f.querySelectorAll("[data-pnew]").forEach((el) => (el.style.display = persVisible && pers.value === "__new__" ? "" : "none"));
    const loc = f.emplacement_id;
    const locVisible = loc && loc.closest("label").style.display !== "none";
    f.querySelectorAll("[data-lnew]").forEach((el) => (el.style.display = locVisible && loc.value === "__new__" ? "" : "none"));
  }

  async _createNew(f) {
    // Crée la personne / l'emplacement saisis sur place ; renvoie leurs id.
    const out = {};
    if (f.personne_id && f.personne_id.value === "__new__" && f.personne_id.closest("label").style.display !== "none") {
      const nom = String(f.personne_new.value || "").trim();
      if (!nom) { this._toast("Indique le prénom de la nouvelle personne"); throw new Error("prenom"); }
      out.personne_id = (await this._write({ type: "bibliotheque/save", kind: "personne", item: { nom } })).id;
    }
    if (f.emplacement_id && f.emplacement_id.value === "__new__" && f.emplacement_id.closest("label").style.display !== "none") {
      const piece = String(f.loc_piece.value || "").trim(), etagere = String(f.loc_etagere.value || "").trim();
      if (!piece && !etagere) { this._toast("Indique la pièce ou l'étagère du nouvel emplacement"); throw new Error("emplacement"); }
      out.emplacement_id = (await this._write({ type: "bibliotheque/save", kind: "emplacement", item: { piece, etagere } })).id;
    }
    return out;
  }

  _persOptions(selected) {
    const ix = this._idx();
    return `<option value="">— Personne —</option>` + [...ix.personnes.values()].sort((a, b) => norm(a.nom).localeCompare(norm(b.nom)))
      .map((p) => `<option value="${p.id}" ${p.id === selected ? "selected" : ""}>${esc(p.nom)}</option>`).join("")
      + (this.admin ? `<option value="__new__">+ Nouvelle personne…</option>` : "");
  }

  _uniOptions(selected, withNew = true) {
    const ix = this._idx();
    return (withNew ? `<option value="">— Nouvel univers —</option>` : "") + [...ix.univers.values()].sort((a, b) => norm(a.nom).localeCompare(norm(b.nom)))
      .map((u) => `<option value="${u.id}" ${u.id === selected ? "selected" : ""}>${esc(u.nom)}</option>`).join("");
  }

  _typeOptions(selected) {
    return Object.entries(TYPES).map(([k, l]) => `<option value="${k}" ${k === selected ? "selected" : ""}>${l}</option>`).join("");
  }

  _openBook(c, preset = {}) {
    const ix = this._idx();
    let serieId = preset.serie_id || "";
    if (!serieId && c.serie) {
      const found = [...ix.series.values()].find((s) => norm(s.nom) === norm(c.serie));
      if (found) serieId = found.id;
    }
    this._dialog = { kind: "book", c, serieId, editionId: preset.edition_id || "" };
    this._renderDialog();
  }

  _dlgBook(d) {
    const c = d.c || {};
    const ix = this._idx();
    const series = [...ix.series.values()].sort((a, b) => norm(a.nom).localeCompare(norm(b.nom)));
    const guessType = c.type || (MANGA_RE.test(norm(`${c.collection} ${c.editeur}`)) ? "manga" : "bd");
    return `<h3>${d.c && (d.c.isbn || d.c.serie) ? "Ajouter ce livre" : "Saisie manuelle"}</h3>
    <form data-f="book" class="fg">
      <label class="full">Série
        <select name="serie_id" data-r="serie"><option value="">— Nouvelle série —</option>${series.map((s) => `<option value="${s.id}" ${s.id === d.serieId ? "selected" : ""}>${esc(s.nom)}</option>`).join("")}</select></label>
      <label data-new="serie">Nom de la nouvelle série<input name="serie_nom" value="${esc(c.serie || c.titre || "")}"></label>
      <label data-new="serie">Type<select name="type">${this._typeOptions(guessType)}</select></label>
      <label data-new="serie">Propriétaire<select name="personne_id" data-r="new">${this._persOptions(this._lastPers || "")}</select></label>
      ${this._newPersField()}
      <label data-new="serie">Univers<select name="univers_id" data-r="uni">${this._uniOptions(this._guessUni(c))}</select></label>
      <label data-new="serie" data-newuni>Nom du nouvel univers<input name="univers_nom" value="${esc(c.serie || c.titre || "")}" placeholder="Par défaut : le nom de la série"></label>
      <label>Édition<select name="edition_id" data-r="edition"></select></label>
      <label data-new="edition">Nom de l'édition<input name="edition_nom" value="${esc(c.edition_nom || "Originale")}" placeholder="Originale, Intégrale, Perfect…"></label>
      <label data-new="edition">Éditeur<input name="editeur" value="${esc(c.editeur || "")}"></label>
      <label data-new="edition">Tomes parus<input name="tomes_parus" type="number" min="0" inputmode="numeric" value="${esc(c.tomes_parus || "")}"></label>
      <label>Numéro du tome<input name="numero" value="${esc(c.numero ?? "")}" placeholder="1, 12.5, HS 1… (vide si one-shot)"></label>
      <label>Titre du tome<input name="titre" value="${esc(c.titre && norm(c.titre) !== norm(c.serie) ? c.titre : "")}"></label>
      <label>Auteurs<input name="auteurs" value="${esc(c.auteurs || "")}"></label>
      <label>ISBN<input name="isbn" inputmode="numeric" value="${esc(c.isbn || "")}"></label>
      <label>Année<input name="annee" value="${esc(c.annee || "")}"></label>
      <label data-new="serie">Emplacement de la série<select name="emplacement_id" data-r="new">${this._locOptions(c.emplacement_id || this._lastLoc || "")}</select></label>
      ${this._newLocFields()}
      <label class="full">Couverture (adresse de l'image)<input name="couverture" value="${esc(c.couverture || "")}"></label>
      <label class="chk full"><input type="radio" name="statut" value="possede" ${c.statut !== "envie" ? "checked" : ""}> Je l'ai
        <input type="radio" name="statut" value="envie" ${c.statut === "envie" ? "checked" : ""} style="margin-left:16px"> Envie (à acheter)</label>
      <fieldset><legend>Intégrale / recueil</legend>
        <label class="chk"><input type="checkbox" name="integrale" data-r="integ" ${c.contient ? "checked" : ""}> Ce livre contient plusieurs tomes d'une autre édition</label>
        <div class="fg" data-integ style="margin-top:8px">
          <label class="full">Édition contenue<select name="contient_edition"></select></label>
          <label>Du tome<input name="contient_de" type="number" min="1" value="${esc(c.contient?.de || "")}"></label>
          <label>Au tome<input name="contient_a" type="number" min="1" value="${esc(c.contient?.a || "")}"></label>
        </div></fieldset>
      <div class="acts full" style="grid-column:1/-1"><button class="b" type="button" data-a="close">Annuler</button><button class="b p" type="submit">Enregistrer</button></div>
    </form>`;
  }

  _guessUni(c) {
    const ix = this._idx();
    const name = norm(c.serie || c.titre);
    if (!name) return "";
    const u = [...ix.univers.values()].find((x) => norm(x.nom) && (name === norm(x.nom) || name.startsWith(norm(x.nom) + " ")));
    return u ? u.id : "";
  }

  _syncBookForm() {
    const f = this.shadowRoot.querySelector('form[data-f="book"]');
    if (!f) return;
    const ix = this._idx();
    const serieId = f.serie_id.value;
    f.querySelectorAll('[data-new="serie"]').forEach((el) => (el.style.display = serieId ? "none" : ""));
    const nu = f.querySelector("[data-newuni]");
    if (nu && !serieId) nu.style.display = f.univers_id.value ? "none" : "";
    const eds = serieId ? (ix.edBySerie.get(serieId) || []) : [];
    const edSel = f.edition_id;
    const want = edSel.value || this._dialog?.editionId || "";
    let pick = want && eds.some((e) => e.id === want) ? want : "";
    if (!pick && eds.length) {
      const c = this._dialog?.c || {};
      const byPub = c.editeur && eds.find((e) => norm(e.editeur) && norm(c.editeur).includes(norm(e.editeur)));
      pick = (byPub || eds.find((e) => norm(e.nom) === "originale") || eds[0]).id;
    }
    edSel.innerHTML = `<option value="">— Nouvelle édition —</option>` +
      eds.map((e) => `<option value="${e.id}" ${e.id === pick ? "selected" : ""}>${esc(e.nom)}${e.editeur ? ` (${esc(e.editeur)})` : ""}</option>`).join("");
    f.querySelectorAll('[data-new="edition"]').forEach((el) => (el.style.display = edSel.value ? "none" : ""));
    this._toggleNew(f);
    // intégrale
    const integ = f.integrale.checked;
    f.querySelector("[data-integ]").style.display = integ ? "" : "none";
    const cs = f.contient_edition;
    const prev = cs.value || this._dialog?.c?.contient?.edition_id || "";
    cs.innerHTML = eds.length
      ? eds.map((e) => `<option value="${e.id}" ${e.id === prev ? "selected" : ""}>${esc(e.nom)}${e.editeur ? ` (${esc(e.editeur)})` : ""}</option>`).join("")
      : `<option value="">(enregistre d'abord l'édition normale de la série)</option>`;
  }

  _dlgSerie(d) {
    const s = d.item || {};
    return `<h3>${s.id ? "Modifier la série" : "Nouvelle série"}</h3>
      <form data-f="serie" class="fg">
        <label class="full">Nom<input name="nom" required value="${esc(s.nom || "")}"></label>
        <label>Type<select name="type">${this._typeOptions(s.type || "bd")}</select></label>
        <label>Propriétaire<select name="personne_id" data-r="new">${this._persOptions(s.personne_id)}</select></label>
        ${this._newPersField()}
        <label>Univers<select name="univers_id">${this._uniOptions(s.univers_id, false)}</select></label>
        <label>Auteurs<input name="auteurs" value="${esc(s.auteurs || "")}"></label>
        <label>Emplacement (tous les tomes)<select name="emplacement_id" data-r="new">${this._locOptions(s.emplacement_id)}</select></label>
        ${this._newLocFields()}
        <label class="chk full"><input type="checkbox" name="envie" ${s.envie ? "checked" : ""}> Collection en envie (série à commencer ou compléter)</label>
        <label class="full">Lien Bédéthèque (facultatif)<input name="lien" value="${esc(s.lien || "")}" placeholder="https://www.bedetheque.com/serie-…html"></label>
        <label class="full">Notes<textarea name="notes" rows="3">${esc(s.notes || "")}</textarea></label>
        <div class="acts" style="grid-column:1/-1"><button class="b" type="button" data-a="close">Annuler</button><button class="b p" type="submit">Enregistrer</button></div>
      </form>`;
  }

  _dlgEdition(d) {
    const e = d.item || {};
    return `<h3>${e.id ? "Modifier l'édition" : "Nouvelle édition"}</h3>
      <form data-f="edition" class="fg">
        <label>Nom<input name="nom" required value="${esc(e.nom || "")}" placeholder="Originale, Réédition, Intégrale, Perfect…"></label>
        <label>Éditeur<input name="editeur" value="${esc(e.editeur || "")}"></label>
        <label>Tomes parus<input name="tomes_parus" type="number" min="0" value="${esc(e.tomes_parus ?? "")}"></label>
        <label class="chk"><input type="checkbox" name="terminee" ${e.terminee ? "checked" : ""}> Série terminée</label>
        <div class="acts" style="grid-column:1/-1"><button class="b" type="button" data-a="close">Annuler</button><button class="b p" type="submit">Enregistrer</button></div>
      </form>`;
  }

  _dlgTome(d) {
    const ix = this._idx();
    const v = d.item;
    const e = ix.editions.get(v.edition_id) || {};
    const eds = ix.edBySerie.get(e.serie_id) || [];
    const admin = this.admin;
    const ro = admin ? "" : "disabled";
    return `<h3>${esc(this._volLabel(ix, v))}</h3>
      <div class="row" style="align-items:flex-start;gap:14px;margin-bottom:12px">
        ${v.couverture ? `<div class="thumb" style="width:90px;height:135px"><img src="${esc(v.couverture)}" alt="" onerror="this.remove()"></div>` : ""}
        <div class="muted">${esc([v.auteurs, v.annee, v.isbn ? "ISBN " + v.isbn : "", this._locLabel(ix.locations.get(v.emplacement_id))].filter(Boolean).join(" · "))}
          <div style="margin-top:6px"><span class="badge ${v.statut === "possede" ? "ok" : "m"}">${STATUTS[v.statut]}</span></div></div>
      </div>
      <form data-f="tome" class="fg">
        <label>Série / édition<select name="edition_id" ${ro}>${this._allEditionOptions(v.edition_id)}</select></label>
        <label>Numéro<input name="numero" value="${esc(v.numero || "")}" ${ro}></label>
        <label class="full">Titre<input name="titre" value="${esc(v.titre || "")}" ${ro}></label>
        <label>Auteurs<input name="auteurs" value="${esc(v.auteurs || "")}" ${ro}></label>
        <label>ISBN<input name="isbn" value="${esc(v.isbn || "")}" ${ro}></label>
        <label>Année<input name="annee" value="${esc(v.annee || "")}" ${ro}></label>
        <label>Rangement<input value="${esc(this._locLabel(ix.locations.get(v.emplacement_id)) || "— (choisi sur la série)")}" disabled></label>
        <label>Statut<select name="statut" ${ro}>${Object.entries(STATUTS).map(([k, l]) => `<option value="${k}" ${k === v.statut ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <label class="full">Couverture (adresse de l'image, vide = recherche automatique)<input name="couverture" value="${esc(v.couverture || "")}" ${ro}></label>
        ${admin ? `<div style="grid-column:1/-1" class="row">
          ${isInt(v.numero) ? `<button class="b s" type="button" data-a="fill" data-id="${v.id}">🔎 Compléter depuis internet</button>` : ""}
          ${v.isbn || v.isbn_ref ? `<button class="b s" type="button" data-a="cover" data-id="${v.id}">Rechercher la couverture</button>` : ""}
          <button class="b s" type="button" data-a="photoPick" data-id="${v.id}">📷 Photo</button>
          <button class="b s" type="button" data-a="pickFile" data-id="${v.id}">🗂 Image déjà dans HA</button>
          <input type="file" accept="image/*" capture="environment" data-photo="${v.id}" style="display:none">
          ${v.couverture ? `<button class="b s d" type="button" data-a="coverBad" data-id="${v.id}">Mauvaise image</button>` : ""}</div>` : ""}
        ${v.contient ? `<div class="muted full" style="grid-column:1/-1">Intégrale : contient les tomes ${v.contient.de} à ${v.contient.a} de « ${esc((ix.editions.get(v.contient.edition_id) || {}).nom || "?")} ».</div>` : ""}
        <label class="full">Notes<textarea name="notes" rows="2" ${ro}>${esc(v.notes || "")}</textarea></label>
        <div class="acts" style="grid-column:1/-1">
          ${admin ? `<button class="b d" type="button" data-a="delTome" data-id="${v.id}">Supprimer</button><span class="sp"></span>` : ""}
          <button class="b" type="button" data-a="close">Fermer</button>${admin ? `<button class="b p" type="submit">Enregistrer</button>` : ""}</div>
      </form>`;
  }

  _dlgMissing(d) {
    const ix = this._idx();
    const e = ix.editions.get(d.ed) || {};
    const s = ix.series.get(e.serie_id) || {};
    return `<h3>${esc(s.nom)} – tome ${d.n}</h3>
      <div class="muted">Ce tome n'est pas dans ta bibliothèque (${esc(e.nom || "")}).</div>
      ${this.admin ? `<div class="acts" style="justify-content:flex-start">
        <button class="b p" data-a="quick" data-st="possede">Je l'ai</button>
        <button class="b" data-a="quick" data-st="envie">Ajouter aux envies</button>
        <button class="b" data-a="findMissing">Chercher en ligne</button></div>` : ""}
      <div class="acts"><button class="b" data-a="close">Fermer</button></div>`;
  }

  _dlgMsg(d) {
    return `<h3>${esc(d.title)}</h3><div>${esc(d.text)}</div>
      <div class="acts">${d.back ? `<button class="b" data-a="msgBack" data-id="${d.back}">Retour au tome</button>` : ""}<button class="b p" data-a="close">OK</button></div>`;
  }

  _dlgPick(d) {
    const ix = this._idx();
    const v = ix.d.volumes.find((x) => x.id === d.volumeId) || {};
    let body;
    if (d.files === null) body = `<div class="empty"><span class="spin"></span> Lecture du dossier…</div>`;
    else if (d.error) body = `<div class="err">${esc(d.error)}</div>`;
    else {
      const q = norm(d.q);
      let files = d.files.filter((f) => !q || norm(f.nom).includes(q));
      // Le fichier qui porte l'ISBN du tome d'abord
      if (v.isbn) files = files.sort((a, b) => (b.nom.includes(v.isbn) ? 1 : 0) - (a.nom.includes(v.isbn) ? 1 : 0));
      body = files.length
        ? `<div class="tiles" style="grid-template-columns:repeat(auto-fill,minmax(90px,1fr))">${files.map((f) => `
            <div class="tile own" data-a="useFile" data-nom="${esc(f.nom)}" title="${esc(f.nom)}" style="${v.isbn && f.nom.includes(v.isbn) ? "border-color:var(--primary-color)" : ""}">
              <img loading="lazy" src="${esc(f.url)}" alt="" onerror="this.remove()"><span class="n">${esc(f.nom.replace(/\.[a-z]+$/i, ""))}</span></div>`).join("")}</div>`
        : `<div class="muted">Aucune image${q ? " ne correspond" : " dans le dossier"}.</div>`;
    }
    return `<h3>Image déjà dans HA</h3>
      <div class="muted" style="margin-bottom:8px">Dossier <code>/config/www/bibliotheque/couvertures</code>. Tu peux y déposer des images (par le partage Samba, par exemple) : elles apparaîtront ici.</div>
      <input id="pickq" class="grow" style="width:100%;margin-bottom:6px" placeholder="Filtrer par nom de fichier (ISBN…)" value="${esc(d.q)}">
      ${body}
      <div class="acts"><button class="b" data-a="close">Fermer</button></div>`;
  }

  _dlgFill(d) {
    const ix = this._idx();
    const v = ix.d.volumes.find((x) => x.id === d.volumeId) || {};
    const srcs = { bnf: "BnF", google: "Google Books", openlibrary: "Open Library" };
    let body;
    if (!d.res && !d.error) body = `<div class="empty"><span class="spin"></span> Recherche en ligne…</div>`;
    else if (d.error) body = `<div class="err">${esc(d.error)}</div>`;
    else if (!d.res.resultats.length) {
      body = `<div class="muted">Aucun tirage trouvé pour ce numéro.${d.res.erreurs.length ? " Sources indisponibles : " + esc(d.res.erreurs.join(" ; ")) : ""}</div>`;
    } else {
      body = `<div class="muted" style="margin-bottom:8px">Choisis le tirage qui correspond à ton livre (regarde l'ISBN au dos). Seuls les champs vides du tome seront remplis.</div>
        ${d.res.erreurs.length ? `<div class="muted" style="margin-bottom:6px">Sources indisponibles : ${esc(d.res.erreurs.join(" ; "))}</div>` : ""}
        <div class="list">${d.res.resultats.map((c, i) => `
          <div class="it" data-a="fillPick" data-i="${i}" style="cursor:pointer">
            <div class="thumb" style="width:44px;height:66px;flex:none">${c.couverture && c.source !== "bnf" ? `<img loading="lazy" src="${esc(c.couverture)}" alt="" onerror="this.remove()">` : ""}</div>
            <div><b>${esc(c.titre || "(sans titre)")}</b>
              <div class="muted">${esc([c.annee, c.editeur, c.isbn ? "ISBN " + c.isbn : "sans ISBN", srcs[c.source] || c.source].filter(Boolean).join(" · "))}</div></div>
          </div>`).join("")}</div>`;
    }
    return `<h3>Compléter : ${esc(this._volLabel(ix, v))}</h3>${body}
      <div class="acts"><button class="b" data-a="msgBack" data-id="${esc(d.volumeId)}">Retour au tome</button></div>`;
  }

  _dlgLoc(d) {
    const l = d.item || {};
    return `<h3>Modifier l'emplacement</h3>
      <form data-f="locedit" class="fg">
        <label>Pièce<input name="piece" value="${esc(l.piece || "")}"></label>
        <label>Meuble / étagère<input name="etagere" value="${esc(l.etagere || "")}"></label>
        <div class="acts" style="grid-column:1/-1"><button class="b" type="button" data-a="close">Annuler</button><button class="b p" type="submit">Enregistrer</button></div>
      </form>`;
  }

  // ------------------------------------------------------------ événements

  _onKey(ev) {
    if (ev.key === "Escape" && this._dialog) this._closeDialog();
  }

  _onInput(ev) {
    const t = ev.target;
    if (t.id === "pickq" && this._dialog?.kind === "pick") {
      this._dialog.q = t.value;
      clearTimeout(this._pTimer);
      this._pTimer = setTimeout(() => {
        const pos = t.selectionStart;
        this._renderDialog();
        const ni = this.shadowRoot.getElementById("pickq");
        if (ni) { ni.focus(); ni.setSelectionRange(pos, pos); }
      }, 200);
      return;
    }
    if (t.id === "q") {
      this._filter.q = t.value;
      clearTimeout(this._qTimer);
      this._qTimer = setTimeout(async () => {
        if (!this._filter.q.trim()) { this._localHits = null; this._renderSeriesGrid(); return; }
        try { this._localHits = await this._ws({ type: "bibliotheque/search_local", query: this._filter.q }); }
        catch (e) { this._localHits = []; }
        this._renderSeriesGrid();
      }, 250);
    }
  }

  async _uploadPhoto(input) {
    const file = input.files && input.files[0];
    if (!file) return;
    try {
      this._toast("Envoi de la photo…");
      const data = await this._shrink(file, 700);
      await this._write({ type: "bibliotheque/cover_upload", item_id: input.dataset.photo, data }, "Couverture enregistrée");
      this._closeDialog();
    } catch (e) {
      if (!(e && e.code)) this._toast("Photo illisible : " + (e.message || e));
    }
  }

  async _shrink(file, maxSide) {
    // Réduit la photo (au plus maxSide px de haut) en JPEG, en respectant l'orientation.
    let bmp;
    try { bmp = await createImageBitmap(file, { imageOrientation: "from-image" }); }
    catch (e) {
      bmp = await new Promise((ok, ko) => {
        const img = new Image();
        img.onload = () => ok(img);
        img.onerror = () => ko(new Error("format non reconnu"));
        img.src = URL.createObjectURL(file);
      });
    }
    const w = bmp.width, h = bmp.height;
    const scale = Math.min(1, maxSide / Math.max(w, h));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(w * scale);
    canvas.height = Math.round(h * scale);
    canvas.getContext("2d").drawImage(bmp, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/jpeg", 0.85);
  }

  _onChange(ev) {
    if (ev.target.dataset?.photo) { this._uploadPhoto(ev.target); return; }
    const r = ev.target.dataset?.r;
    if (r === "serie") {
      const f = ev.target.form;
      f.edition_id.value = "";
      if (this._dialog) this._dialog.editionId = "";
      this._syncBookForm();
    } else if (r === "edition" || r === "integ" || r === "uni") this._syncBookForm();
    else if (r === "new") this._toggleNew(ev.target.form);
  }

  async _onClick(ev) {
    const el = ev.target.closest("[data-a]");
    if (!el || !this.shadowRoot.contains(el)) return;
    const a = el.dataset.a;
    const id = el.dataset.id;
    const ix = this._idx();
    try {
      switch (a) {
        case "menu": this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true })); break;
        case "tab": this._setView(el.dataset.v); break;
        case "ftype": this._filter.type = el.dataset.v; this._renderMain(); break;
        case "fpers": this._filter.personne = el.dataset.v; this._renderMain(); break;
        case "serie": this._setView("serie", id); break;
        case "amode": this._add.mode = el.dataset.v; this._add.result = null; this._add.error = ""; this._renderMain(); break;
        case "scan": this._scan(); break;
        case "manual": this._openBook({}); break;
        case "pick": this._openBook({ ...this._add.result.resultats[parseInt(el.dataset.i, 10)] }); break;
        case "close": this._closeDialog(); break;
        case "editSerie": this._dialog = { kind: "serie", item: ix.series.get(this._serieId) }; this._renderDialog(); break;
        case "addEdition": this._dialog = { kind: "edition", item: { serie_id: this._serieId } }; this._renderDialog(); break;
        case "editEdition": this._dialog = { kind: "edition", item: ix.editions.get(id) }; this._renderDialog(); break;
        case "addTome": this._openBook({ serie: (ix.series.get(this._serieId) || {}).nom }, { serie_id: this._serieId, edition_id: el.dataset.ed }); break;
        case "tome": this._dialog = { kind: "tome", item: ix.d.volumes.find((v) => v.id === id) }; this._renderDialog(); break;
        case "missing": this._dialog = { kind: "missing", ed: el.dataset.ed, n: el.dataset.n }; this._renderDialog(); break;
        case "quick": {
          const d = this._dialog;
          await this._write({ type: "bibliotheque/save", kind: "tome", item: { edition_id: d.ed, numero: String(d.n), statut: el.dataset.st } },
            el.dataset.st === "envie" ? "Ajouté aux envies" : "Tome ajouté");
          this._closeDialog();
          break;
        }
        case "findMissing": {
          const d = this._dialog;
          const e = ix.editions.get(d.ed) || {};
          const s = ix.series.get(e.serie_id) || {};
          this._dialog = null;
          this._add = { mode: "recherche", isbn: "", query: `${s.nom} ${d.n} ${e.editeur || ""}`.trim(), loading: false, result: null, error: "" };
          this._setView("ajout");
          this._searchText(this._add.query);
          break;
        }
        case "delSerie": {
          const s = ix.series.get(this._serieId);
          if (!confirm(`Supprimer la série « ${s.nom} » avec toutes ses éditions et tous ses tomes ?`)) break;
          await this._write({ type: "bibliotheque/delete", kind: "serie", item_id: s.id }, "Série supprimée");
          this._setView("collection");
          break;
        }
        case "delEdition": {
          const e = ix.editions.get(id);
          if (!confirm(`Supprimer l'édition « ${e.nom} » et ses tomes ?`)) break;
          await this._write({ type: "bibliotheque/delete", kind: "edition", item_id: id }, "Édition supprimée");
          break;
        }
        case "delTome": {
          const v = ix.d.volumes.find((x) => x.id === id);
          if (!confirm(`Supprimer « ${this._volLabel(ix, v)} » ?`)) break;
          await this._write({ type: "bibliotheque/delete", kind: "tome", item_id: id }, "Tome supprimé");
          if (this._dialog?.kind === "tome") this._closeDialog();
          break;
        }
        case "photoPick": this.shadowRoot.querySelector(`input[data-photo="${id}"]`)?.click(); break;
        case "coverBad": await this._write({ type: "bibliotheque/cover_reject", item_id: id }, "Image refusée, recherche d'une autre couverture"); this._closeDialog(); break;
        case "cover": {
          el.disabled = true;
          el.textContent = "Recherche en cours…";
          const names = { bnf: "la BnF", google: "Google Books", openlibrary: "Open Library" };
          let res;
          try { res = await this._write({ type: "bibliotheque/cover", item_id: id }); }
          finally { el.disabled = false; el.textContent = "Rechercher la couverture"; }
          if (res && res.trouve) {
            this._dialog = { kind: "msg", title: "Couverture trouvée", text: `Image trouvée sur ${names[res.trouve] || res.trouve}.` };
          } else {
            this._dialog = { kind: "msg", title: "Aucune couverture trouvée",
              text: "Ni Google Books ni Open Library n'ont d'image pour cet ISBN. Tu peux prendre une photo (📷 Photo), choisir une image déjà dans HA (🗂) ou coller l'adresse d'une image.",
              back: id };
          }
          this._renderDialog();
          break;
        }
        case "fill": {
          this._dialog = { kind: "fill", volumeId: id, res: null };
          this._renderDialog();
          try { this._dialog.res = await this._ws({ type: "bibliotheque/tome_candidates", item_id: id }); }
          catch (e) { this._dialog.error = e.message || String(e); }
          if (this._dialog?.kind === "fill" && this._dialog.volumeId === id) this._renderDialog();
          break;
        }
        case "fillPick": {
          const d = this._dialog;
          const c = d.res.resultats[parseInt(el.dataset.i, 10)];
          const candidat = {};
          ["titre", "annee", "auteurs", "editeur", "isbn"].forEach((k) => { if (c[k]) candidat[k] = String(c[k]); });
          let vol;
          try { vol = await this._write({ type: "bibliotheque/tome_fill", item_id: d.volumeId, candidat, avec_isbn: true }, "Tome complété"); }
          catch (e) { break; }
          this._dialog = { kind: "tome", item: vol };
          this._renderDialog();
          break;
        }
        case "wishMissing": {
          const res = await this._write({ type: "bibliotheque/wish_missing", item_id: id });
          if (res) this._toast(`${res.ajoutes} tome${res.ajoutes > 1 ? "s" : ""} ajouté${res.ajoutes > 1 ? "s" : ""} aux envies`);
          break;
        }
        case "unwishSerie": {
          const sr = ix.series.get(id);
          if (sr) await this._write({ type: "bibliotheque/save", kind: "serie", item: { ...sr, envie: false } }, "Collection retirée des envies");
          break;
        }
        case "completeSerie": {
          el.disabled = true;
          el.textContent = "Recherche en cours…";
          let res;
          try { res = await this._write({ type: "bibliotheque/complete_serie", item_id: this._serieId }); }
          catch (e) { el.disabled = false; el.textContent = "🔎 Compléter les tomes vides"; break; }
          const parts = [];
          if (res.completes.length) parts.push(`Tomes complétés : ${res.completes.join(", ")}. Les couvertures arrivent dans quelques secondes. L'ISBN n'est pas rempli : il sera ajouté quand tu scanneras le livre (ou via « Compléter depuis internet » dans le tome).`);
          if (res.introuvables.length) parts.push(`Rien trouvé pour : ${res.introuvables.join(", ")}.`);
          if (res.erreurs.length) parts.push(`Sources indisponibles : ${res.erreurs.join(" ; ")}.`);
          this._dialog = { kind: "msg", title: res.completes.length ? "Tomes complétés" : "Rien de complété", text: parts.join(" ") || "Aucun tome à compléter." };
          this._renderDialog();
          break;
        }
        case "msgBack": this._dialog = { kind: "tome", item: ix.d.volumes.find((v) => v.id === el.dataset.id) }; this._renderDialog(); break;
        case "pickFile": {
          this._dialog = { kind: "pick", volumeId: id, files: null, q: "" };
          this._renderDialog();
          try { this._dialog.files = await this._ws({ type: "bibliotheque/cover_files" }); }
          catch (e) { this._dialog.files = []; this._dialog.error = e.message || String(e); }
          if (this._dialog?.kind === "pick") this._renderDialog();
          break;
        }
        case "useFile": {
          await this._write({ type: "bibliotheque/cover_use_file", item_id: this._dialog.volumeId, nom: el.dataset.nom }, "Couverture enregistrée");
          this._closeDialog();
          break;
        }
        case "acquis": await this._write({ type: "bibliotheque/set_statut", item_id: id, statut: "possede" }, "Bien noté : tu l'as !"); break;
        case "rename": {
          const kind = el.dataset.k;
          const item = kind === "personne" ? ix.personnes.get(id) : ix.univers.get(id);
          const nom = prompt("Nouveau nom :", item.nom);
          if (nom && nom.trim() && nom.trim() !== item.nom) await this._write({ type: "bibliotheque/save", kind, item: { id, nom: nom.trim() } }, "Renommé");
          break;
        }
        case "delItem": {
          const kind = el.dataset.k;
          const item = kind === "personne" ? ix.personnes.get(id) : ix.univers.get(id);
          const msg = kind === "personne" ? `Supprimer « ${item.nom} » ? Ses séries n'auront plus de propriétaire.` : `Supprimer l'univers « ${item.nom} » ?`;
          if (!confirm(msg)) break;
          await this._write({ type: "bibliotheque/delete", kind, item_id: id }, "Supprimé");
          break;
        }
        case "editLoc": this._dialog = { kind: "loc", item: ix.locations.get(id) }; this._renderDialog(); break;
        case "delLoc": {
          const l = ix.locations.get(id);
          if (!confirm(`Supprimer l'emplacement « ${this._locLabel(l)} » ? Les livres resteront, sans emplacement.`)) break;
          await this._write({ type: "bibliotheque/delete", kind: "emplacement", item_id: id }, "Emplacement supprimé");
          break;
        }
      }
    } catch (e) { /* message déjà affiché */ }
  }

  async _onSubmit(ev) {
    ev.preventDefault();
    const f = ev.target;
    const kind = f.dataset.f;
    const val = (n) => (f[n] ? String(f[n].value || "").trim() : "");
    try {
      if (kind === "isbn") { this._searchIsbn(val("isbn")); return; }
      if (kind === "search") { this._searchText(val("query")); return; }
      if (kind === "pers" || kind === "uni") {
        if (!val("nom")) return;
        await this._write({ type: "bibliotheque/save", kind: kind === "pers" ? "personne" : "univers", item: { nom: val("nom") } }, "Ajouté");
        f.reset();
        return;
      }
      if (kind === "loc") {
        await this._write({ type: "bibliotheque/save", kind: "emplacement", item: { piece: val("piece"), etagere: val("etagere") } }, "Emplacement ajouté");
        f.reset();
        return;
      }
      if (kind === "locedit") {
        await this._write({ type: "bibliotheque/save", kind: "emplacement", item: { id: this._dialog.item.id, piece: val("piece"), etagere: val("etagere") } }, "Emplacement modifié");
        this._closeDialog();
        return;
      }
      if (kind === "serie") {
        const nw = await this._createNew(f);
        const item = { ...(this._dialog.item || {}), nom: val("nom"), type: val("type"), auteurs: val("auteurs"), notes: val("notes"),
          personne_id: nw.personne_id || val("personne_id") || null, univers_id: val("univers_id") || null, lien: val("lien"),
          emplacement_id: nw.emplacement_id || val("emplacement_id") || null, envie: f.envie.checked };
        await this._write({ type: "bibliotheque/save", kind: "serie", item }, "Série enregistrée");
        this._closeDialog();
        return;
      }
      if (kind === "edition") {
        const item = { ...(this._dialog.item || {}), nom: val("nom"), editeur: val("editeur"), tomes_parus: val("tomes_parus") || null, terminee: f.terminee.checked };
        await this._write({ type: "bibliotheque/save", kind: "edition", item }, "Édition enregistrée");
        this._closeDialog();
        return;
      }
      if (kind === "tome") {
        const nw = await this._createNew(f);
        const v = this._dialog.item;
        const item = { ...v, edition_id: val("edition_id"), numero: val("numero"), titre: val("titre"), auteurs: val("auteurs"), isbn: val("isbn") || null,
          annee: val("annee"), emplacement_id: nw.emplacement_id || v.emplacement_id || null, statut: val("statut"), couverture: val("couverture"), notes: val("notes") };
        await this._write({ type: "bibliotheque/save", kind: "tome", item }, "Tome enregistré");
        this._closeDialog();
        return;
      }
      if (kind === "book") {
        if (!val("serie_id") && !val("serie_nom")) { this._toast("Indique le nom de la série"); return; }
        const nw = await this._createNew(f);
        const livre = {
          numero: val("numero"), titre: val("titre"), auteurs: val("auteurs"), isbn: val("isbn") || null, annee: val("annee"),
          couverture: val("couverture"), emplacement_id: nw.emplacement_id || val("emplacement_id") || null, statut: f.statut.value,
        };
        if (val("serie_id")) livre.serie_id = val("serie_id");
        else {
          livre.serie_nom = val("serie_nom"); livre.type = val("type");
          livre.personne_id = nw.personne_id || val("personne_id") || null;
          if (val("univers_id")) livre.univers_id = val("univers_id");
          else livre.univers_nom = val("univers_nom") || livre.serie_nom;
          this._lastPers = livre.personne_id || "";
        }
        if (!livre.serie_id && !livre.serie_nom) { this._toast("Indique le nom de la série"); return; }
        if (val("edition_id")) livre.edition_id = val("edition_id");
        else { livre.edition_nom = val("edition_nom") || "Originale"; livre.editeur = val("editeur"); livre.tomes_parus = val("tomes_parus") || null; }
        if (f.integrale.checked && val("contient_edition") && val("contient_de") && val("contient_a")) {
          livre.contient = { edition_id: val("contient_edition"), de: val("contient_de"), a: val("contient_a") };
        }
        this._lastLoc = livre.emplacement_id || this._lastLoc;
        let res;
        try {
          res = await this._ws({ type: "bibliotheque/add", livre });
        } catch (e) {
          if (e.code === "doublon" && confirm((e.message || "Déjà présent") + "\nL'ajouter quand même (deuxième exemplaire) ?")) {
            res = await this._ws({ type: "bibliotheque/add", livre: { ...livre, forcer: true } });
          } else { this._toast("Erreur : " + (e.message || e)); return; }
        }
        this._toast(livre.statut === "envie" ? "Ajouté aux envies" : "Livre ajouté");
        this._dialog = null;
        this._renderDialog();
        this._add.result = null;
        this._add.isbn = "";
        if (this._view === "ajout") this._renderMain();
        if (this._view === "serie" && res?.serie && res.serie.id !== this._serieId) this._setView("serie", res.serie.id);
      }
    } catch (e) { /* message déjà affiché */ }
  }
}

if (!customElements.get("bibliotheque-panel")) customElements.define("bibliotheque-panel", BibliothequePanel);
