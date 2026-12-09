// Bibliothèque — carte de tableau de bord (chiffres, derniers ajouts, envies)
// type: custom:bibliotheque-card
// options : title (texte), derniers (nombre, 0 = masqué), envies (nombre, 0 = masqué), panel (chemin du panneau)
(() => {
  const esc = (v) =>
    String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const norm = (v) =>
    String(v ?? "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

  class BibliothequeCard extends HTMLElement {
    static getStubConfig() { return { title: "Bibliothèque", derniers: 6, envies: 5 }; }

    setConfig(config) {
      this._config = Object.assign({ title: "Bibliothèque", derniers: 6, envies: 5, panel: "/bibliotheque" }, config || {});
      if (!this.shadowRoot) this.attachShadow({ mode: "open" });
      this._render();
    }

    set hass(hass) {
      const first = !this._hass;
      this._hass = hass;
      if (first || !this._unsub) this._subscribe();
    }

    connectedCallback() { if (this._hass && !this._unsub) this._subscribe(); }
    disconnectedCallback() {
      if (this._unsub) { this._unsub.then((u) => u && u()).catch(() => {}); this._unsub = null; }
    }

    _subscribe() {
      if (!this._hass?.connection || this._unsub) return;
      this._unsub = this._hass.connection
        .subscribeMessage((d) => { this._data = d; this._render(); }, { type: "bibliotheque/subscribe" })
        .catch((e) => { this._error = e.message || String(e); this._unsub = null; this._render(); });
    }

    _label(d, v) {
      const e = d.editions.find((x) => x.id === v.edition_id) || {};
      const s = d.series.find((x) => x.id === e.serie_id) || {};
      let t = s.nom || "?";
      if (v.numero) t += ` T.${v.numero}`;
      if (e.nom && norm(e.nom) !== "originale") t += ` (${e.nom})`;
      return t;
    }

    _render() {
      if (!this.shadowRoot || !this._config) return;
      const c = this._config;
      const d = this._data;
      let body;
      if (this._error) body = `<div class="muted">Bibliothèque indisponible : ${esc(this._error)}</div>`;
      else if (!d) body = `<div class="muted">Chargement…</div>`;
      else {
        const st = d.stats || {};
        const recent = d.volumes.filter((v) => v.statut === "possede")
          .sort((a, b) => (b.ajoute_le || "").localeCompare(a.ajoute_le || "")).slice(0, c.derniers || 0);
        const wishes = d.volumes.filter((v) => v.statut === "envie")
          .map((v) => this._label(d, v)).sort((a, b) => norm(a).localeCompare(norm(b))).slice(0, c.envies || 0);
        const nbWish = d.volumes.filter((v) => v.statut === "envie").length;
        body = `
          <div class="stats">
            <div><b>${st.livres ?? 0}</b>livres</div><div><b>${st.series ?? 0}</b>séries</div>
            <div><b>${st.manquants ?? 0}</b>manquants</div><div><b>${st.envies ?? 0}</b>envies</div>
          </div>
          ${recent.length ? `<div class="h">Derniers ajouts</div><div class="covers">${recent.map((v) =>
            `<div class="cv" title="${esc(this._label(d, v))}">${v.couverture ? `<img loading="lazy" src="${esc(v.couverture)}" alt="" onerror="this.remove()">` : ""}<span>${esc(this._label(d, v))}</span></div>`).join("")}</div>` : ""}
          ${wishes.length ? `<div class="h">Envies</div><ul>${wishes.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>${nbWish > wishes.length ? `<div class="muted">et ${nbWish - wishes.length} autre(s)…</div>` : ""}` : ""}`;
      }
      this.shadowRoot.innerHTML = `<style>
        ha-card{padding:14px 16px;cursor:pointer}
        .t{font-size:1.1em;font-weight:500;margin-bottom:10px;display:flex;align-items:center;gap:8px}
        .stats{display:flex;justify-content:space-between;gap:8px;text-align:center}
        .stats div{font-size:12px;color:var(--secondary-text-color);flex:1}
        .stats b{display:block;font-size:22px;font-weight:500;color:var(--primary-text-color)}
        .h{margin:14px 0 6px;font-size:13px;color:var(--secondary-text-color);text-transform:uppercase;letter-spacing:.04em}
        .covers{display:grid;grid-template-columns:repeat(auto-fill,minmax(60px,1fr));gap:8px}
        .cv{position:relative;aspect-ratio:2/3;border-radius:5px;overflow:hidden;background:var(--secondary-background-color);display:flex;align-items:flex-end}
        .cv img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
        .cv span{position:relative;font-size:10px;line-height:1.15;padding:3px;background:rgba(0,0,0,.6);color:#fff;width:100%;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
        ul{margin:0;padding-left:18px}li{margin:2px 0}
        .muted{color:var(--secondary-text-color);font-size:13px}
      </style>
      <ha-card><div class="t">📚 ${esc(c.title)}</div>${body}</ha-card>`;
      this.shadowRoot.querySelector("ha-card").addEventListener("click", () => {
        if (!c.panel) return;
        history.pushState(null, "", c.panel);
        window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
      });
    }

    getCardSize() { return 5; }
    getGridOptions() { return { columns: 12, rows: "auto" }; }
  }

  // ---------------------------------------------------------------- séries par personne
  // type: custom:bibliotheque-series-card
  // options : personne (nom, vide = tout le monde), title, genre (bd|manga|comics|roman|autre),
  //           taille (largeur mini d'une vignette en px, défaut 96), panel (chemin du panneau)
  const TYPES = { bd: "BD", manga: "Manga", comics: "Comics", roman: "Roman", autre: "Autre" };
  const num = (v) => { const m = String(v ?? "").match(/\d+/); return m ? parseInt(m[0], 10) : 1e9; };

  class BibliothequeSeriesCard extends BibliothequeCard {
    static getStubConfig() { return { personne: "", taille: 96 }; }

    setConfig(config) {
      this._config = Object.assign({ personne: "", title: "", genre: "", taille: 96, panel: "/bibliotheque" }, config || {});
      if (!this.shadowRoot) this.attachShadow({ mode: "open" });
      this._render();
    }

    _render() {
      if (!this.shadowRoot || !this._config) return;
      const c = this._config;
      const d = this._data;
      const title = c.title || (c.personne ? `Séries de ${c.personne}` : "Séries");
      let body;
      if (this._error) body = `<div class="muted">Bibliothèque indisponible : ${esc(this._error)}</div>`;
      else if (!d) body = `<div class="muted">Chargement…</div>`;
      else {
        const p = c.personne ? d.personnes.find((x) => norm(x.nom) === norm(c.personne)) : null;
        if (c.personne && !p) body = `<div class="muted">Personne inconnue : « ${esc(c.personne)} ». Personnes : ${esc(d.personnes.map((x) => x.nom).join(", "))}</div>`;
        else {
          const list = d.series.filter((s) => (!p || s.personne_id === p.id) && (!c.genre || s.type === c.genre))
            .sort((a, b) => norm(a.nom).localeCompare(norm(b.nom)));
          let livres = 0;
          const tiles = list.map((s) => {
            const eds = d.editions.filter((e) => e.serie_id === s.id);
            const vols = d.volumes.filter((v) => eds.some((e) => e.id === v.edition_id));
            const owned = vols.filter((v) => v.statut === "possede");
            livres += owned.length;
            const wish = vols.length - owned.length;
            const parus = eds.reduce((n, e) => n + (e.tomes_parus || 0), 0);
            const miss = eds.reduce((n, e) => n + ((d.manquants || {})[e.id] || []).length, 0);
            const cover = owned.concat(vols).filter((v) => v.couverture).sort((a, b) => num(a.numero) - num(b.numero))[0];
            const pct = parus ? Math.min(100, Math.round((owned.length / parus) * 100)) : 0;
            return `<div class="sv" data-id="${esc(s.id)}" title="${esc(s.nom)}">
              <div class="cv">${cover ? `<img loading="lazy" src="${esc(cover.couverture)}" alt="" onerror="this.remove()">` : `<i>${esc(s.nom)}</i>`}
                ${s.envie ? `<b class="tag w">★</b>` : ""}${miss ? `<b class="tag m">-${miss}</b>` : ""}
                ${parus ? `<div class="bar"><div style="width:${pct}%"></div></div>` : ""}</div>
              <div class="nm">${esc(s.nom)}</div>
              <div class="sub">${owned.length}${parus ? " / " + parus : ""} tome${Math.max(owned.length, parus) > 1 ? "s" : ""}${wish ? ` · ${wish} envie${wish > 1 ? "s" : ""}` : ""}</div>
            </div>`;
          });
          body = list.length
            ? `<div class="sum">${list.length} série${list.length > 1 ? "s" : ""} · ${livres} livre${livres > 1 ? "s" : ""}</div><div class="grid">${tiles.join("")}</div>`
            : `<div class="muted">Aucune série${p ? " pour " + esc(p.nom) : ""}.</div>`;
        }
      }
      this.shadowRoot.innerHTML = `<style>
        ha-card{padding:14px 16px}
        .t{font-size:1.1em;font-weight:500;display:flex;align-items:center;gap:8px}
        .sum{font-size:12px;color:var(--secondary-text-color);margin:2px 0 10px}
        .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(${parseInt(c.taille, 10) || 96}px,1fr));gap:12px 10px}
        .sv{cursor:pointer;min-width:0}
        .cv{position:relative;aspect-ratio:2/3;border-radius:6px;overflow:hidden;background:var(--secondary-background-color);display:flex;align-items:center;justify-content:center;box-shadow:0 2px 6px rgba(0,0,0,.35)}
        .cv img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
        .cv i{font-style:normal;font-size:12px;text-align:center;padding:6px;color:var(--secondary-text-color)}
        .tag{position:absolute;top:4px;font-size:11px;padding:1px 6px;border-radius:9px;color:#fff}
        .tag.m{right:4px;background:rgba(230,120,0,.92)}
        .tag.w{left:4px;background:rgba(200,40,120,.92)}
        .bar{position:absolute;left:0;right:0;bottom:0;height:5px;background:rgba(0,0,0,.55)}
        .bar div{height:100%;background:var(--success-color,#4caf50)}
        .nm{font-size:13px;font-weight:500;margin-top:5px;line-height:1.2;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
        .sub{font-size:11px;color:var(--secondary-text-color);margin-top:2px}
        .muted{color:var(--secondary-text-color);font-size:13px}
      </style>
      <ha-card><div class="t">📚 ${esc(title)}</div>${body}</ha-card>`;
      this.shadowRoot.querySelectorAll(".sv").forEach((el) => el.addEventListener("click", () => {
        if (!c.panel) return;
        history.pushState(null, "", `${c.panel}?serie=${encodeURIComponent(el.dataset.id)}`);
        window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
      }));
    }

    getCardSize() { return 6; }
  }

  if (!customElements.get("bibliotheque-series-card")) customElements.define("bibliotheque-series-card", BibliothequeSeriesCard);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === "bibliotheque-series-card")) {
    window.customCards.push({ type: "bibliotheque-series-card", name: "PERSO: Bibliothèque – Séries", description: "Les séries d'une personne, avec couverture, progression et manquants" });
  }

  if (!customElements.get("bibliotheque-card")) customElements.define("bibliotheque-card", BibliothequeCard);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === "bibliotheque-card")) {
    window.customCards.push({ type: "bibliotheque-card", name: "PERSO: Bibliothèque", description: "Chiffres de la bibliothèque, derniers ajouts et envies" });
  }
})();
