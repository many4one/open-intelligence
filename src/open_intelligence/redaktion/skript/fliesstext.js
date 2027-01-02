// The page of an article (ADR-082, point 10). It turns the fields of the form into a text to write in and
// fills the same fields when the form is sent. The locked quotes are blocks that can be moved or taken out, never
// changed. What it sends is checked by the server as if it had been typed into the fields.
"use strict";
(() => {
  const form = document.getElementById("fliesstext"), felder = document.getElementById("felder");
  if (!form || !window.HTMLDialogElement) return;               // the plain form stays
  const ADRESSE = form.dataset.adresse, DENKGUT = "https://denkgut.eu/";
  const csrf = form.elements.csrf.value;
  const wortlaute = new Map([...document.querySelectorAll("#wortlaute [data-a]")].map(e =>
    [e.dataset.a, { text: e.textContent, verwendbar: e.dataset.verwendbar === "ja" }]));

  const belege = new Map((form.dataset.belege || "").split(" ").filter(Boolean).map(z => z.split(":")).map(([nr, zahl]) => [nr, Number(zahl)]));

  const neu = (tag, eigen = {}, ...kinder) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(eigen))
      if (k === "text") e.textContent = v; else if (k === "class") e.className = v; else e.setAttribute(k, v);
    e.append(...kinder);
    return e;
  };

  // -- the simple Markdown of a line, read as ``orders._inline`` and ``orders._linked`` read it -----------------------
  const LINK = /\[([^\[\]\n]+)\]\((https?:\/\/[^\s()<>"]+)\)/g, AUSSAGE = /\[\[A(\d{1,12})\]\]/g;
  const [BA, BE, IA, IE] = ["\uE000", "\uE001", "\uE002", "\uE003"];

  function betont(text, href) {          // pieces {t, b, i, href} or {a, href}
    const s = text.replace(/\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*/g, `${BA}${IA}$1${IE}${BE}`)
      .replace(/\*\*(?=\S)(.+?)(?<=\S)\*\*/g, `${BA}$1${BE}`)
      .replace(/(?<![\p{L}\p{N}_*])\*(?=\S)([^*]+?)(?<=\S)\*(?![\p{L}\p{N}_*])/gu, `${IA}$1${IE}`);
    const teile = [];
    let b = false, i = false;
    for (const stueck of s.split(/([\uE000-\uE003])/)) {
      if (stueck === BA) b = true; else if (stueck === BE) b = false;
      else if (stueck === IA) i = true; else if (stueck === IE) i = false;
      else if (stueck) {
        let ab = 0;
        for (const m of stueck.matchAll(AUSSAGE)) {
          if (m.index > ab) teile.push({ t: stueck.slice(ab, m.index), b, i, href });
          teile.push({ a: m[1], href });
          ab = m.index + m[0].length;
        }
        if (ab < stueck.length) teile.push({ t: stueck.slice(ab), b, i, href });
      }
    }
    return teile;
  }

  function gelesen(text) {
    const teile = [];
    let ab = 0;
    for (const m of text.matchAll(LINK)) {
      teile.push(...betont(text.slice(ab, m.index), null), ...betont(m[1], m[2]));
      ab = m.index + m[0].length;
    }
    return zusammen([...teile, ...betont(text.slice(ab), null)]);
  }

  const note = teil => !!teil?.href && /^\d{1,4}$/.test(teil.t || "");      // a numbered note: never one piece with the next

  function zusammen(teile) {             // neighbours of the same kind are one piece
    const aus = [];
    for (const teil of teile) {
      const vor = aus[aus.length - 1];
      if (teil.t === "") continue;
      if (vor && vor.t !== undefined && teil.t !== undefined && vor.b === teil.b && vor.i === teil.i && vor.href === teil.href
          && !(note(vor) && note(teil)))
        vor.t += teil.t;
      else aus.push({ ...teil });
    }
    return aus;
  }

  function alsKnoten(teile) {
    return teile.map((teil, n) => {
      let k = teil.a !== undefined ? neu("span", { class: "marke", contenteditable: "false", "data-a": teil.a, text: `A${teil.a}` })
        : document.createTextNode(teil.t);
      if (teil.i) k = neu("em", {}, k);
      if (teil.b) k = neu("strong", {}, k);
      if (teil.href) k = neu("a", { href: teil.href }, k);
      if (note(teil)) k = neu("sup", note(teile[n - 1]) ? { class: "auch" } : {}, k);      // a numbered note
      return k;
    });
  }

  function teileVon(knoten, b = false, i = false, href = null, aus = []) {
    for (const k of knoten.childNodes) {
      if (k.nodeType === Node.TEXT_NODE) aus.push({ t: k.data.replace(/[\uE000-\uE003\u200B]/g, "").replace(/[ \t\r\n]+/g, " "), b, i, href });
      else if (k.nodeType !== Node.ELEMENT_NODE) continue;
      else if (k.matches(".belege")) continue;             // how many quotes a source has: no text
      else if (k.matches(".marke")) aus.push({ a: k.dataset.a, href });
      else if (k.tagName === "BR") aus.push({ t: " ", b, i, href });
      else {
        const ziel = k.tagName === "A" ? k.getAttribute("href") || "" : "";
        teileVon(k, b || /^(B|STRONG)$/.test(k.tagName), i || /^(I|EM)$/.test(k.tagName), /^https?:\/\//.test(ziel) ? ziel : href, aus);
      }
    }
    return aus;
  }

  const rohtext = teile => teile.map(t => t.a !== undefined ? `[[A${t.a}]]` : t.t).join("");
  const gleich = (x, y) => JSON.stringify(x.map(t => [t.t ?? null, t.a ?? null, !!t.b, !!t.i, t.href || null])) ===
    JSON.stringify(y.map(t => [t.t ?? null, t.a ?? null, !!t.b, !!t.i, t.href || null]));

  function randfrei(teile) {             // no space at the edge of a line, none inside the marks of emphasis
    const aus = [];
    for (const teil of teile) {
      if (teil.a !== undefined || !(teil.b || teil.i)) { aus.push(teil); continue; }
      const [, vor, mitte, nach] = teil.t.match(/^(\s*)([^]*?)(\s*)$/);
      aus.push({ ...teil, t: vor, b: false, i: false }, { ...teil, t: mitte }, { ...teil, t: nach, b: false, i: false });
    }
    const fertig = zusammen(aus);
    if (fertig[0]?.t !== undefined) fertig[0].t = fertig[0].t.trimStart();
    const letzter = fertig[fertig.length - 1];
    if (letzter?.t !== undefined) letzter.t = letzter.t.trimEnd();
    return zusammen(fertig);
  }

  const zeile = knoten => zeileMit(knoten).text;
  function zeileMit(knoten) {            // the Markdown of a line, and whether emphasis or a link could not be written
    const alles = zusammen(teileVon(knoten)), kaputt = new Set();
    for (const [n, teil] of alles.entries())       // a link holds neither the mark of a quote nor square brackets
      if (teil.href && (teil.a !== undefined || /[\[\]]/.test(teil.t))) {
        for (let k = n; alles[k]?.href === teil.href; k--) kaputt.add(k);
        for (let k = n; alles[k]?.href === teil.href; k++) kaputt.add(k);
      }
    const teile = randfrei(zusammen(alles.map((teil, n) => kaputt.has(n) ? { ...teil, href: null } : teil)));
    const schreiben = an => {
      let aus = "", href = null;
      for (const [n, teil] of [...teile, { t: "", href: null }].entries()) {
        const ziel = teil.href || null;
        if (ziel !== href || note(teil) && note(teile[n - 1])) { if (href) aus += `](${href})`; if (ziel) aus += "["; href = ziel; }
        const zeichen = teil.t === undefined ? "" : "*".repeat((teil.b && an.has(`b${n}`) ? 2 : 0) + (teil.i && an.has(`i${n}`) ? 1 : 0));
        aus += teil.a !== undefined ? `[[A${teil.a}]]` : zeichen + teil.t + zeichen;
      }
      return aus;
    };
    const alle = teile.flatMap((teil, n) => [...(teil.b ? [`b${n}`] : []), ...(teil.i ? [`i${n}`] : [])]);
    const voll = schreiben(new Set(alle));
    if (gleich(gelesen(voll), teile)) return { text: voll, verloren: kaputt.size > 0 };
    const selbst = /\*|\]\(/.test(rohtext(teile));        // marks a person typed are read as marks, whatever stands around them
    const soll = rohtext(gelesen(schreiben(new Set()))), an = new Set();
    for (const eins of alle) {           // every emphasis that is read back as it stands here; the others go
      an.add(eins);
      const wieder = gelesen(schreiben(an));
      if (rohtext(wieder) !== soll || !selbst && !gleich(wieder, zusammen(teile.map((teil, n) => teil.t === undefined ? teil
        : { ...teil, b: teil.b && an.has(`b${n}`), i: teil.i && an.has(`i${n}`) })))) an.delete(eins);
    }
    return { text: schreiben(an), verloren: kaputt.size > 0 || an.size < alle.length };
  }

  // -- blocks: a text as Markdown <-> the blocks of the page ---------------------------------------------------------
  const BILD = /^!\[([^\[\]\n]*)\]\(bild:([a-z0-9][a-z0-9-]{0,80}\.(?:svg|png|jpg|webp))\)$/;
  const ROH = /^(\s+\S|\||!\[|```|~~~|<|(?:-{3,}|\*{3,}|_{3,})\s*$|=+\s*$)|\{:\s*\.[a-zäöü_]+\s*\}\s*$/;
  const GESAGT = /^— (.+), (\d{4}-\d{2}-\d{2})$/;
  const knopf = (tun, text, titel) => neu("button", { type: "button", "data-tun": tun, title: titel || text, text });

  function fest(art, inhalt, text, ...knoepfe) {
    return neu("figure", { class: `fest ${art}`, contenteditable: "false" }, inhalt,
      neu("figcaption", {}, neu("span", { text }), ...knoepfe, knopf("hoch", "↑", "Eine Stelle nach oben"),
        knopf("runter", "↓", "Eine Stelle nach unten"), knopf("weg", "Herausnehmen")));
  }

  function zitat(nummer, platz) {
    const w = wortlaute.get(String(nummer));
    const e = fest("zitat", neu("blockquote", { text: w ? w.text : "Der Wortlaut erscheint nach dem Speichern." }),
      `A${nummer}, wörtliches Zitat${w && !w.verwendbar ? " · gerade nicht verwendbar" : ""}`, knopf("original", "Im Original"));
    if (w && !w.verwendbar) e.classList.add("gesperrt");
    e.dataset.a = nummer;
    if (platz !== undefined) e.dataset.platz = platz;
    return e;
  }

  function interview(quelle) {
    const zeilen = quelle.split("\n").map(z => z.trim().replace(/^>\s?/, ""));
    const gesagt = zeilen.pop().trim().match(GESAGT);
    const tag = gesagt[2].split("-").reverse().map(Number).join(".");
    const e = fest("interview", neu("blockquote", { text: zeilen.join("\n") }), `${gesagt[1]}, Gespräch am ${tag}`, knopf("aendern", "Ändern"));
    e.dataset.quelle = quelle;
    return e;
  }

  function tabelle(quelle) {
    const reihen = quelle.split("\n").map(z => z.trim().replace(/^\||\|$/g, "").split("|").map(t => t.trim()));
    const kopf = reihen.length > 1 && reihen[1].every(t => /^:?-+:?$/.test(t));
    return neu("div", { class: "tabelle" }, neu("table", {}, ...reihen.filter((_, i) => !(kopf && i === 1)).map((r, i) =>
      neu("tr", {}, ...r.map(t => neu(kopf && !i ? "th" : "td", {}, ...alsKnoten(gelesen(t))))))));
  }

  function roh(quelle) {
    const bild = quelle.trim().match(BILD), tafel = !bild && quelle.split("\n").every(z => z.trim().startsWith("|"));
    if (bild || tafel) {
      const e = fest("roh tafel", bild ? neu("img", { src: `/bild/${bild[2]}`, alt: bild[1] }) : tabelle(quelle),
        bild ? "Bild" : "Tabelle", knopf("aendern", bild ? "Beschreibung ändern" : "Ändern"));
      e.dataset.quelle = quelle;
      return e;
    }
    const e = fest("roh", neu("pre", { text: quelle }), "Besonderer Aufbau", knopf("aendern", "Ändern"));
    e.dataset.quelle = quelle;
    return e;
  }

  function zitatzahl(nr) {               // „3 Zitate“ behind a source: drawn by the style sheet, so it is never text
    const zahl = belege.get(String(nr));
    return zahl ? [neu("span", { class: "belege", contenteditable: "false", role: "button", "aria-label": `Zitate zu Quelle ${nr} zeigen`,
      "data-nr": nr, "data-zahl": zahl === 1 ? "1 Zitat" : `${zahl} Zitate` })] : [];
  }

  function block(art, zeilen, werte) {
    if (art === "quote") {
      const quelle = zeilen.join("\n"), eine = zeilen.length === 1 && zeilen[0].match(/^\s*>\s*\[\[A(\d{1,12})\]\]\s*$/);
      if (eine) return zitat(eine[1]);
      const letzte = zeilen[zeilen.length - 1].trim().slice(1).trim();
      return zeilen.length > 1 && GESAGT.test(letzte) ? interview(quelle) : roh(quelle);
    }
    let e;
    if (art === "text") e = neu("p", {}, ...alsKnoten(gelesen(zeilen.join(" "))));
    else {
      const quellen = zeilen.every(z => /^\[[^\[\]]+\]\(https?:/.test(z));        // the notes name these numbers: each keeps its own
      e = neu(art === "list" ? "ul" : "ol", {}, ...zeilen.map((z, i) =>       // a number out of the row keeps its own ("25. Juni")
        neu("li", art === "numbers" && (quellen || werte[i] !== (i ? werte[i - 1] + 1 : 1)) ? { value: werte[i] } : {}, ...alsKnoten(gelesen(z)),
          ...(quellen && art === "numbers" ? zitatzahl(werte[i]) : []))));
    }
    return e;
  }

  function bloecke(text) {               // the same steps as ``orders.as_html``
    const aus = [];
    for (const stueck of text.split(/\n[ \t]*(?:\n[ \t]*)+/)) {
      const zeilen = stueck.split("\n").filter(z => z.trim());
      if (!zeilen.length) continue;
      if (zeilen.some(z => ROH.test(z))) { aus.push(gemerkt(roh(zeilen.join("\n")), zeilen.join("\n"))); continue; }
      let art = null, inhalt = [], werte = [], quelle = [];
      const zu = () => { if (inhalt.length) aus.push(gemerkt(block(art, inhalt, werte), quelle.join("\n"))); art = null; inhalt = []; werte = []; quelle = []; };
      for (const z of zeilen) {
        const titel = z.match(/^(#{1,6})\s+(.*)$/);
        if (titel) { zu(); aus.push(gemerkt(neu(`h${titel[1].length}`, {}, ...alsKnoten(gelesen(titel[2].trim()))), z)); continue; }
        const kurz = z.trim(), nr = kurz.match(/^(\d{1,9})[.)] /);
        let jetzt = /^[-*] /.test(kurz) ? "list" : nr ? "numbers" : kurz.startsWith(">") ? "quote" : "text";
        if (jetzt === "numbers" && (art === "text" || art === "list") && Number(nr[1]) !== 1) jetzt = "text";
        if (jetzt !== art && !((art === "list" || art === "numbers") && jetzt === "text")) zu();
        art = art || jetzt;
        quelle.push(z);
        if (jetzt === "numbers") werte.push(Number(nr[1]));
        if (jetzt === "text" && (art === "list" || art === "numbers")) inhalt[inhalt.length - 1] += ` ${kurz}`;
        else inhalt.push(jetzt === "list" ? kurz.slice(1).trim() : jetzt === "numbers" ? kurz.slice(nr[0].length).trim() : jetzt === "quote" ? z : kurz);
      }
      zu();
    }
    return aus;
  }

  function gemerkt(e, quelle) {          // a block nobody changed goes back exactly as it came
    if (!e.matches(".fest")) { e.dataset.norm = geschrieben(e); e.dataset.quelle = quelle; }
    return e;
  }

  function geschrieben(e) {
    if (e.matches(".zitat")) return `> [[A${e.dataset.a}]]`;
    if (e.matches(".fest")) return e.dataset.quelle;
    if (/^(UL|OL)$/.test(e.tagName)) {
      const werte = [...e.querySelectorAll("li[value]")].map(li => Number(li.getAttribute("value")));
      let nr = 0;
      const weiter = () => werte.includes(nr + 1) ? Math.max(...werte) + 1 : nr + 1;       // one put in between takes no other's number
      return [...e.querySelectorAll("li")].map(li => [li, zeile(li)]).filter(([, z]) => z)
        .map(([li, z]) => e.tagName === "UL" ? `- ${z}` : `${nr = Number(li.getAttribute("value")) || weiter()}. ${z}`).join("\n");
    }
    const stufe = e.tagName.match(/^H([1-6])$/), text = stufe ? zeile(e)
      : zeile(e).replace(/^(\d{1,2}\.) (?=(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)(?!\p{L}))/u, "$1\u00A0");   // a date, no list
    return text && stufe ? `${"#".repeat(stufe[1])} ${text}` : text;
  }

  const markdown = e => { const m = geschrieben(e); return m && m === e.dataset.norm ? e.dataset.quelle : m; };

  // -- what counts as a block
  const BLOCK = /^(P|H[1-6]|UL|OL|FIGURE)$/;
  const istFest = e => !!e && e.matches(".fest");
  const leer = e => !!e && e.tagName === "P" && !e.textContent.replace(/\u200B/g, "").trim() && !e.querySelector(".marke");

  // -- the page of the editor ----------------------------------------------------------------------------------------
  const texte = [...felder.querySelectorAll("textarea")], ordnung = form.elements.zitate.value.split(",").filter(Boolean);
  const wegfeld = i => form.elements[`weg_${i}`];
  const werkzeug = neu("div", { id: "werkzeug", role: "toolbar", "aria-label": "Werkzeuge" });
  const blatt = neu("div", { id: "blatt", contenteditable: "true", role: "textbox", "aria-multiline": "true", "aria-label": "Dein Text", lang: "de", spellcheck: "true" });
  const stand = document.getElementById("stand"), schreiben = document.getElementById("schreiben");
  const WERKZEUGE = [["h1", "Titel"], ["h2", "Überschrift"], ["h3", "Kleine Überschrift"], ["p", "Absatz"], null, ["bold", "Fett"],
    ["italic", "Kursiv"], null, ["ul", "Liste"], ["ol", "Nummern"], null, ["link", "Link"], ["zitat", "Zitat einfügen"],
    ["interview", "Interview-Zitat"], null, ["undo", "↶", "Rückgängig"], ["redo", "↷", "Wiederholen"]];
  for (const w of WERKZEUGE) werkzeug.append(w ? knopf(...w) : neu("span", { class: "trenner" }));
  const ablehnung = neu("p", { class: "fehler", role: "alert", hidden: "" });
  schreiben.append(ablehnung, werkzeug, blatt);
  document.execCommand("defaultParagraphSeparator", false, "p");

  texte.forEach((feld, i) => {
    blatt.append(...bloecke(feld.value));
    if (i < ordnung.length && !wegfeld(i).checked) blatt.append(zitat(ordnung[i], i));
  });

  function abschnitte() {                // the fields as the page stands: the texts, and which quotes are out
    const aus = ordnung.concat(null).map(() => []), weg = ordnung.map(() => true);
    let jetzt = 0;
    for (const e of blatt.children) {
      const platz = e.matches(".zitat") && e.dataset.platz !== undefined ? Number(e.dataset.platz) : -1;
      if (platz >= jetzt && ordnung[platz] === e.dataset.a) { weg[platz] = false; jetzt = platz + 1; continue; }
      const m = markdown(e);             // a quote that was moved behind another one is a new one there
      if (m) aus[jetzt].push(m);
    }
    return { texte: aus.map(t => t.join("\n\n")), weg };
  }
  ordne();
  const anfang = abschnitte(), anfangsform = form.elements.form.value;
  const vorher = texte.map(f => f.value.replace(/\r\n/g, "\n"));
  const seofelder = [...document.querySelectorAll("#seo input, #seo textarea")], anfangseo = seofelder.map(f => f.value);
  let gesendet = false, lizenzGesendet = false, sendet = false, beiseite = false;

  function geaendert() {
    return form.dataset.geaendert === "ja" || form.elements.form.value !== anfangsform || seofelder.some((f, i) => f.value !== anfangseo[i]) ||
      JSON.stringify(abschnitte()) !== JSON.stringify(anfang);
  }

  async function sichern(mit) {          // the page as the server answered it, or null; what is refused stays here
    if (sendet) return null;
    const jetzt = abschnitte();
    texte.forEach((feld, i) => { feld.value = jetzt.texte[i] === anfang.texte[i] ? vorher[i] : jetzt.texte[i]; });
    ordnung.forEach((_, i) => { wegfeld(i).checked = jetzt.weg[i]; });
    const daten = new FormData(form);
    if (mit?.name) daten.append(mit.name, mit.value);        // the button that was pressed: a quote is taken out
    sendet = true;
    blatt.contentEditable = "false";     // nothing is typed that would not be sent
    ablehnung.hidden = true;
    melde("Wird gespeichert …");
    let fertig = null, grund = "Die Redaktion antwortet nicht. Läuft sie noch?";
    try {
      const antwort = await fetch(form.action, { method: "POST", body: new URLSearchParams(daten), credentials: "same-origin" });
      const seite = new DOMParser().parseFromString(await antwort.text(), "text/html");
      if (antwort.ok) fertig = { ziel: antwort.url, seite };
      else {
        const sagt = seite.querySelector(".fehler, h1 + p");
        grund = antwort.status === 403 ? "Die Redaktion wurde neu gestartet, oder in einem anderen Fenster ist jetzt ein anderer Fall geöffnet. Kopiere deinen Text, bevor du die Seite verlässt."
          : (sagt?.firstChild?.textContent || "Das ging nicht.").replace(/^Nicht gespeichert: /, "").trim().replace(/([^.!?])$/, "$1.");
      }
    } catch { /* no answer: the reason stands above */ }
    sendet = false;
    if (fertig) { gesendet = true; return fertig; }
    blatt.contentEditable = "true";
    melde("Nicht gespeichert");
    ablehnung.textContent = `Nicht gespeichert: ${grund} Dein Text steht unverändert hier. Kopiere ihn (Cmd + A, Cmd + C), bevor du diese Seite neu lädst oder schließt.`;
    ablehnung.hidden = false;
    ablehnung.scrollIntoView({ block: "center" });
    return null;
  }

  form.addEventListener("submit", async e => {     // the page is left only when the text is stored
    e.preventDefault();
    e.submitter?.closest("dialog")?.fertig();
    const fertig = await sichern(e.submitter);
    if (!fertig) return;
    try { sessionStorage.setItem("fliesstext-stelle", String(Math.round(scrollY))); } catch { /* not kept */ }
    location.assign(fertig.ziel);
  });
  for (const daneben of document.querySelectorAll("form.sichern")) daneben.addEventListener("submit", async e => {
    if (!geaendert()) { if (daneben.querySelector(".lizenz")) lizenzGesendet = true; return; }            // what was written goes into the store first, then the form is sent for that version
    e.preventDefault();
    const fertig = await sichern(), stand = fertig?.seite.querySelector("#fliesstext [name=basis_version]")?.value;
    if (!fertig) return;
    if (!stand) return location.assign(fertig.ziel);
    // saving took out or put back sources: the person sees what it says before the text is released
    const gesagt = new URL(fertig.ziel, location.href).searchParams.get("ok") || "";
    if ((e.submitter?.hasAttribute("formaction") ? e.submitter.formAction : daneben.action).endsWith("/freigeben") && !/^Gespeichert als Fassung \d+\.$/.test(gesagt)) return location.assign(fertig.ziel);
    if (e.submitter?.hasAttribute("formaction")) daneben.action = e.submitter.formAction;
    if (daneben.elements.basis_version) daneben.elements.basis_version.value = stand;
    beiseite = true;
    daneben.submit();
  });
  const einordnen = document.getElementById("einordnen");
  let offen = 0;                         // choices the server has not answered yet
  if (einordnen) {                       // a choice is kept at once; only a new topic has a button and a page of its own
    const { reihe, thema, neu, reihe_vorher, thema_vorher } = einordnen.elements, knopf = einordnen.querySelector("button");
    const stand = document.getElementById("einordnungsstand"), fehlt = document.getElementById("einordnungfehlt");
    let vorige = Promise.resolve();
    const zeige = () => {
      const anlegen = thema.value === "+";
      document.getElementById("neuesthema").hidden = knopf.hidden = !anlegen;
      neu.required = anlegen;
      return anlegen;
    };
    knopf.textContent = "Weiter";
    zeige();
    addEventListener("pageshow", zeige);
    for (const wahl of [reihe, thema]) wahl.addEventListener("change", () => {
      const anlegen = zeige();
      if (anlegen && wahl === thema) { neu.focus(); return; }
      const format = reihe.value, gewaehlt = anlegen ? null : thema.value;      // a topic not added yet changes nothing
      offen += 1;
      knopf.disabled = true;             // „Weiter“ says what was chosen before: not while that is on its way
      stand.textContent = "Wird gespeichert …";
      vorige = vorige.then(async () => {  // one after the other: the last choice is the one that stays
        const daten = new URLSearchParams(new FormData(einordnen)), name = gewaehlt ?? thema_vorher.value;
        daten.set("reihe", format);
        daten.set("thema", name);
        let gut = false;
        try {                             // a redirect is the yes; the page behind it is not needed
          gut = (await fetch(einordnen.action, { method: "POST", body: daten, credentials: "same-origin", keepalive: true, redirect: "manual" })).type === "opaqueredirect";
        } catch { /* no answer */ }
        if (gut) [reihe_vorher.value, thema_vorher.value] = [format, name];
        document.getElementById("dossierwahl").hidden = reihe_vorher.value !== "dossier";
        if (fehlt) fehlt.hidden = !!(reihe_vorher.value && thema_vorher.value);
        offen -= 1;
        knopf.disabled = offen > 0;
        if (!offen) stand.textContent = gut ? "Gespeichert." : "Nicht gespeichert. Lade die Seite neu und wähle noch einmal.";
      });
    });
  }
  for (const wahl of document.querySelectorAll(".lizenz input")) wahl.addEventListener("change", () => {
    form.elements.lizenz.value = wahl.value;         // „Speichern“ keeps the choice too
  });
  addEventListener("pageshow", e => { if (e.persisted && beiseite) location.reload(); else if (e.persisted) gesendet = lizenzGesendet = false; });
  addEventListener("beforeunload", e => { if (offen || !gesendet && (geaendert() || !lizenzGesendet && form.elements.lizenz.value !== form.elements.lizenz_vorher.value)) { e.preventDefault(); e.returnValue = ""; } });

  // -- order in the blocks -------------------------------------------------------------------------------------------
  function ordne() {                     // only blocks at the top, and a line to write in beside every quote
    const wahl = getSelection(), hier = wahl.rangeCount && blatt.contains(wahl.anchorNode)
      ? [wahl.anchorNode, wahl.anchorOffset, wahl.focusNode, wahl.focusOffset] : null;
    let anders = false, sammel = null;
    for (const k of [...blatt.childNodes]) {
      if (k.nodeType === Node.ELEMENT_NODE && BLOCK.test(k.tagName)) {
        sammel = null;
        if (k.tagName !== "FIGURE" && !/^(UL|OL)$/.test(k.tagName)) {
          const innen = [...k.children].filter(x => BLOCK.test(x.tagName) || x.tagName === "DIV");
          if (innen.length) { k.replaceWith(...k.childNodes); return ordne(); }
        }
        continue;
      }
      anders = true;
      if (k.nodeType === Node.ELEMENT_NODE && /^(DIV|BLOCKQUOTE|SECTION|PRE)$/.test(k.tagName)) {
        sammel = null;
        const innen = [...k.children].some(x => BLOCK.test(x.tagName) || x.tagName === "DIV");
        if (innen) { k.replaceWith(...k.childNodes); return ordne(); }
        const p = neu("p"); p.append(...k.childNodes); k.replaceWith(p);
      } else if (k.nodeType === Node.TEXT_NODE && !k.data.trim()) k.remove();
      else {
        if (!sammel) { sammel = neu("p"); k.before(sammel); }
        sammel.append(k);
      }
    }
    const zeileNeu = () => neu("p", { class: "leer" }, neu("br"));
    for (const e of [...blatt.children]) {
      if (!istFest(e)) { if (e.classList.contains("leer") && !leer(e)) e.classList.remove("leer"); continue; }
      if (!e.previousElementSibling || istFest(e.previousElementSibling)) { e.before(zeileNeu()); anders = true; }
      if (!e.nextElementSibling) { e.after(zeileNeu()); anders = true; }
    }
    if (!blatt.firstElementChild) { blatt.append(neu("p", {}, neu("br"))); anders = true; }
    if (anders && hier && blatt.contains(hier[0]) && blatt.contains(hier[2])) {
      try { wahl.setBaseAndExtent(...hier); } catch { /* the place is gone */ }
    }
  }

  // -- the place in the text, undo -------------------------------------------------------------------------------------
  const oben = k => { while (k && k.parentNode !== blatt) k = k.parentNode; return k; };
  function stelle() {
    const wahl = getSelection();
    if (!wahl.rangeCount || !blatt.contains(wahl.anchorNode) || wahl.anchorNode === blatt) return null;
    const ort = (k, o) => {
      const b = oben(k), r = document.createRange();
      r.setStart(b, 0); r.setEnd(k, o);
      return [[...blatt.childNodes].indexOf(b), r.toString().length];
    };
    if (wahl.focusNode === blatt) return null;
    return [ort(wahl.anchorNode, wahl.anchorOffset), ort(wahl.focusNode, wahl.focusOffset)];
  }
  function hin(orte) {
    blatt.focus({ preventScroll: true });
    if (!orte) return;
    const punkt = ([nr, zeichen]) => {
      const b = blatt.childNodes[Math.min(nr, blatt.childNodes.length - 1)];
      const lauf = document.createTreeWalker(b, NodeFilter.SHOW_TEXT);
      let k = null, rest = zeichen;
      while (lauf.nextNode()) { k = lauf.currentNode; if (rest <= k.length) return [k, rest]; rest -= k.length; }
      return k ? [k, k.length] : [b, 0];
    };
    getSelection().setBaseAndExtent(...punkt(orte[0]), ...punkt(orte[1]));
  }
  const cursorIn = (e, ende = false) => {
    blatt.focus({ preventScroll: true });
    const r = document.createRange();
    r.selectNodeContents(e); r.collapse(!ende);
    getSelection().removeAllRanges(); getSelection().addRange(r);
  };

  let verlauf = [{ html: blatt.innerHTML, ort: null }], wo = 0, zuletzt = 0, letzteStelle = null;
  function merken(tippen = false) {
    const html = blatt.innerHTML, ort = stelle();
    if (html === verlauf[wo].html) { verlauf[wo].ort = ort; return; }
    verlauf = verlauf.slice(0, wo + 1);
    const jetzt = Date.now();
    if (tippen && jetzt - zuletzt < 900 && wo > 0 && verlauf[wo].tippen) verlauf[wo] = { ...verlauf[wo], html, ort };
    else { verlauf.push({ html, ort, tippen }); if (verlauf.length > 200) verlauf.shift(); wo = verlauf.length - 1; zuletzt = jetzt; }
    spaeter();
  }
  function zurueck(schritt) {
    if (!verlauf[wo + schritt]) return;
    wo += schritt; zuletzt = 0;
    blatt.innerHTML = verlauf[wo].html;  // only what this page itself wrote before
    hin(verlauf[wo].ort);
    melde("");
    spaeter();
  }

  // -- the tools ---------------------------------------------------------------------------------------------------------
  const melde = text => { stand.textContent = text; };
  function ausserhalb(r, e, davor) {     // the words of ``e`` before the selection, or after it
    const t = document.createRange();
    t.selectNodeContents(e);
    if (davor) { if (t.comparePoint(r.startContainer, r.startOffset) < 0) return ""; t.setEnd(r.startContainer, r.startOffset); }
    else { if (t.comparePoint(r.endContainer, r.endOffset) > 0) return ""; t.setStart(r.endContainer, r.endOffset); }
    return t.toString();
  }
  function beruehrt(r) {                 // the selected blocks; one the selection only touches at its beginning is none
    const alle = [...blatt.children].filter(e => r.intersectsNode(e)), letzter = alle[alle.length - 1];
    if (alle.length > 1 && !istFest(letzter) && letzter.textContent && ausserhalb(r, letzter, false) === letzter.textContent) alle.pop();
    return alle;
  }
  function gewaehlt() {
    const wahl = getSelection();
    if (!wahl.rangeCount || !blatt.contains(wahl.anchorNode)) return [];
    return beruehrt(wahl.getRangeAt(0)).filter(e => !istFest(e));
  }
  function wandle(tag) {
    const orte = stelle(), alle = gewaehlt();
    if (!alle.length) return;
    const listig = /^(ul|ol)$/.test(tag), schon = alle.every(e => e.tagName.toLowerCase() === tag);
    if (listig && !schon) {
      let liste = null, letzte = null;
      for (const e of alle) {
        if (!liste || e.previousElementSibling !== liste) { liste = neu(tag); e.before(liste); }        // a quote between: a list of its own
        if (/^(UL|OL)$/.test(e.tagName)) liste.append(...e.children);
        else if (!leer(e) || alle.length === 1) { const li = neu("li"); li.append(...e.childNodes); liste.append(li); }
        e.remove();
        if (liste.hasChildNodes()) letzte = liste; else { liste.remove(); liste = null; }
      }
      if (letzte) cursorIn(letzte.lastElementChild, true);
    } else {
      const ziel = listig ? "p" : tag;
      for (const e of alle) {
        if (/^(UL|OL)$/.test(e.tagName)) e.replaceWith(...[...e.children].map(li => { const x = neu(ziel); x.append(...li.childNodes); return x; }));
        else if (e.tagName.toLowerCase() !== ziel) { const x = neu(ziel); x.append(...e.childNodes); e.replaceWith(x); }
      }
      hin(orte);
    }
    ordne(); merken();
  }

  werkzeug.addEventListener("mousedown", e => e.preventDefault());       // the selection in the text stays
  werkzeug.addEventListener("click", e => {
    const tun = e.target.closest("button")?.dataset.tun;
    if (!tun) return;
    if (!blatt.contains(getSelection().anchorNode)) hin(letzteStelle);
    if (tun === "undo" || tun === "redo") zurueck(tun === "undo" ? -1 : 1);
    else if (tun === "bold" || tun === "italic") { document.execCommand(tun); merken(); }
    else if (tun === "link") linkFenster();
    else if (tun === "zitat") zitatFenster();
    else if (tun === "interview") interviewFenster();
    else wandle(tun);
  });

  document.addEventListener("selectionchange", () => {
    const ort = stelle();
    if (!ort) return;
    letzteStelle = ort;
    const b = oben(getSelection().anchorNode), tag = b && b.tagName ? b.tagName.toLowerCase() : "";
    for (const k of werkzeug.querySelectorAll("button")) {
      const tun = k.dataset.tun;
      if (/^(h[1-3]|p|ul|ol)$/.test(tun)) k.setAttribute("aria-pressed", String(tun === tag));
      else if (tun === "bold" || tun === "italic") k.setAttribute("aria-pressed", String(!/^h/.test(tag) && document.queryCommandState(tun)));
    }
  });

  blatt.addEventListener("keydown", e => {
    const befehl = e.metaKey || e.ctrlKey, taste = e.key.toLowerCase();
    if (!befehl || e.altKey) return;
    if (taste === "z") { e.preventDefault(); zurueck(e.shiftKey ? 1 : -1); }
    else if (taste === "y") { e.preventDefault(); zurueck(1); }
    else if (taste === "k") { e.preventDefault(); linkFenster(); }
  });
  document.addEventListener("keydown", e => {
    if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "s") {
      e.preventDefault();
      if (!document.querySelector("dialog[open]")) form.requestSubmit();
    }
  });

  function ganzeWeg() {                  // whole blocks go as a whole; the browser would join what stands after them
    const wahl = getSelection();
    if (!wahl.rangeCount || wahl.isCollapsed) return false;
    const r = wahl.getRangeAt(0), alle = beruehrt(r);
    if (alle.length < 2 && !istFest(alle[0]) || ausserhalb(r, alle[0], true) || ausserhalb(r, alle[alle.length - 1], false)) return false;
    const p = neu("p", {}, neu("br"));
    alle[0].before(p);
    alle.forEach(e => e.remove());
    cursorIn(p);
    return true;
  }

  let feste = 0;
  function sagWeg() {
    const fehlen = feste - blatt.querySelectorAll(".fest").length;
    if (fehlen > 0) melde(`${fehlen === 1 ? "Ein festes Zitat ist" : `${fehlen} feste Zitate sind`} jetzt aus dem Text. Mit ↶ holst du es zurück.`);
  }
  blatt.addEventListener("beforeinput", e => {
    feste = blatt.querySelectorAll(".fest").length;
    if (e.inputType === "historyUndo" || e.inputType === "historyRedo") { e.preventDefault(); zurueck(e.inputType === "historyUndo" ? -1 : 1); return; }
    if (e.inputType === "insertLineBreak") { e.preventDefault(); document.execCommand("insertParagraph"); return; }
    if (/^delete.*(Backward|Forward)$/.test(e.inputType)) {
      const wahl = getSelection(), b = oben(wahl.anchorNode);
      if (ganzeWeg()) { e.preventDefault(); ordne(); sagWeg(); merken(); return; }
      if (!wahl.isCollapsed || !b || b.nodeType !== Node.ELEMENT_NODE) return;
      const zurueckhin = /Backward$/.test(e.inputType), nachbar = zurueckhin ? b.previousElementSibling : b.nextElementSibling;
      const r = document.createRange();
      r.selectNodeContents(b);
      if (zurueckhin) r.setEnd(wahl.anchorNode, wahl.anchorOffset); else r.setStart(wahl.anchorNode, wahl.anchorOffset);
      if (istFest(nachbar) && !r.toString().replace(/\u200B/g, "") && !r.cloneContents().querySelector(".marke")) {
        e.preventDefault();
        melde("Hier steht ein festes Zitat. Du nimmst es mit „Herausnehmen“ weg.");
      }
    }
  });

  blatt.addEventListener("input", e => {
    if (e.isComposing) return;
    ordne();
    if (e.inputType === "insertParagraph") {
      const b = oben(getSelection().anchorNode), punkt = b?.tagName === "OL" && [...b.children].find(li => li.contains(getSelection().anchorNode));
      if (punkt && punkt.previousElementSibling?.getAttribute("value") === punkt.getAttribute("value")) punkt.removeAttribute("value");
      if (b?.tagName === "OL" && b.querySelector(".belege")) for (const li of b.children) {     // the count stays with its number
        li.querySelectorAll(".belege").forEach(z => z.remove());
        if (li.getAttribute("value")) li.append(...zitatzahl(li.getAttribute("value")));
      }
      if (b && /^H[1-6]$/.test(b.tagName) && (!b.textContent.trim() || b.previousElementSibling?.tagName === "H1")) {
        const p = neu("p");
        p.append(...b.childNodes);
        if (!p.hasChildNodes()) p.append(neu("br"));
        b.replaceWith(p);
        cursorIn(p);
      }
    }
    sagWeg();
    merken(/^(insertText|deleteContent)/.test(e.inputType));
  });
  blatt.addEventListener("compositionend", () => { ordne(); merken(true); });
  blatt.addEventListener("dragstart", e => e.preventDefault());
  blatt.addEventListener("drop", e => e.preventDefault());

  // -- copy and paste: quotes stay quotes, foreign formatting stays outside ------------------------------------------------
  const EIGEN = `application/x-oi-fliesstext-${form.dataset.bereich}`;      // of this area only: A1 is another quote elsewhere
  function kopiert(e) {
    const wahl = getSelection();
    if (wahl.isCollapsed || !blatt.contains(wahl.anchorNode)) return false;
    const inhalt = neu("div");
    inhalt.append(wahl.getRangeAt(0).cloneContents());
    if (inhalt.firstElementChild?.tagName === "LI") {             // points of one list: the clone has lost the list
      const liste = neu(oben(wahl.anchorNode).tagName);
      liste.append(...inhalt.childNodes);
      inhalt.append(liste);
    }
    const ganze = [...inhalt.children].some(k => BLOCK.test(k.tagName));
    const text = ganze ? [...inhalt.children].map(k => istFest(k) ? k.firstElementChild.textContent
      : /^(UL|OL)$/.test(k.tagName) ? [...k.children].map(li => li.textContent).join("\n") : k.textContent).filter(t => t.trim()).join("\n\n") : inhalt.textContent;
    e.clipboardData.setData("text/plain", text);
    e.clipboardData.setData(EIGEN, ganze ? [...inhalt.children].filter(k => BLOCK.test(k.tagName)).map(geschrieben).filter(Boolean).join("\n\n") : zeile(inhalt));
    e.preventDefault();
    return true;
  }
  blatt.addEventListener("copy", kopiert);
  blatt.addEventListener("cut", e => {
    if (!kopiert(e)) return;
    if (!ganzeWeg()) document.execCommand("delete");
    ordne(); merken();
  });
  blatt.addEventListener("paste", e => {
    e.preventDefault();
    const eigen = e.clipboardData.getData(EIGEN), text = e.clipboardData.getData("text/plain").replace(/\r\n?/g, "\n");
    const teile = eigen ? bloecke(eigen) : fremde(text);
    if (!teile.length) { if (text) document.execCommand("insertText", false, " "); return; }
    if (teile.length === 1 && teile[0].tagName === "P") {
      if (eigen) document.execCommand("insertHTML", false, teile[0].innerHTML);
      else document.execCommand("insertText", false, text.replace(/\s*\n\s*/g, " "));
      return;
    }
    if (!getSelection().isCollapsed && !ganzeWeg()) document.execCommand("delete");
    setze(...teile);
  });

  function fremde(text) {                // text of another program: its lines as paragraphs and lists, nothing in it read as Markdown
    const aus = [], PUNKT = /^\s*(?:[-*•◦▪–]|(\d{1,3})[.)])\s+(?=\S)/;
    let offen = false;                   // whether the next line may belong to the last paragraph
    for (const z of text.split("\n")) {
      const punkt = z.match(PUNKT), letzter = aus[aus.length - 1];
      if (!z.trim()) { offen = false; continue; }
      if (punkt && (!punkt[1] || Number(punkt[1]) === 1 || letzter?.tagName === "OL")) {
        const art = punkt[1] ? "ol" : "ul", liste = letzter?.tagName === art.toUpperCase() ? letzter : neu(art);
        liste.append(neu("li", { text: z.slice(punkt[0].length).trim() }));
        if (liste !== letzter) aus.push(liste);
        offen = false;
      } else if (offen) letzter.textContent += ` ${z.trim()}`;
      else aus.push(neu("p", { text: z.trim() }));
      if (!punkt) offen = !/[.!?:…][“”"»«)’\]]*\s*$/.test(z);      // a sentence ended with the line: a paragraph did too
    }
    return aus;
  }

  function setze(...teile) {             // after the block the cursor is in; an empty one is replaced
    let b = oben(getSelection().anchorNode);
    if (!b || b.nodeType !== Node.ELEMENT_NODE) b = blatt.children[Math.min(letzteStelle ? letzteStelle[0][0] : Infinity, blatt.children.length - 1)];
    if (b.tagName === "H1" && leer(b)) b = blatt.lastElementChild;
    b.after(...teile);
    if (leer(b)) b.remove();
    ordne();
    const letzter = teile[teile.length - 1], danach = istFest(letzter) ? letzter.nextElementSibling : letzter;
    if (danach && !istFest(danach)) cursorIn(danach, danach === letzter);
    merken();
    letzter.scrollIntoView({ block: "nearest" });
  }

  // -- the blocks that stand as they are ---------------------------------------------------------------------------------------
  blatt.addEventListener("click", e => {   // a numbered note, or the number of quotes behind a source
    let hoch = e.target.closest("sup");
    if (hoch && !e.target.closest("a")) {                  // on the comma between two numbers: the nearer one
      const weit = s => { const r = (s.querySelector("a") || s).getBoundingClientRect(); return Math.max(r.left - e.clientX, e.clientX - r.right, 0); };
      const davor = hoch.previousElementSibling;
      if (hoch.matches(".auch") && davor?.matches("sup") && weit(davor) < weit(hoch)) hoch = davor;
    }
    const nr = hoch?.textContent.trim() || e.target.closest(".belege")?.dataset.nr;
    if (!/^\d{1,4}$/.test(nr || "") || !belege.size || !getSelection().isCollapsed) return;
    e.preventDefault();
    const gleiche = [...blatt.querySelectorAll("sup, .roh pre")].flatMap(s => s.matches("pre")      // notes in a block shown as its source count too
      ? Array(s.textContent.split(`[${nr}](http`).length - 1).fill(null) : s.textContent.trim() === nr ? [s] : []);
    if (belege.has(nr)) originalFenster(nr, true, hoch ? gleiche.indexOf(hoch) + 1 : 0); else ohneZitat(nr, hoch.querySelector("a")?.href);
  });
  blatt.addEventListener("click", e => {
    const k = e.target.closest("button[data-tun]"), b = k && k.closest(".fest");
    if (!b) return;
    e.preventDefault();
    if (k.dataset.tun === "weg") { b.remove(); melde("Herausgenommen. Mit ↶ holst du es zurück."); }
    else if (k.dataset.tun === "original") return originalFenster(b.dataset.a);
    else if (k.dataset.tun === "aendern") return b.matches(".interview") ? interviewFenster(b) : rohFenster(b);
    else {
      const hoch = k.dataset.tun === "hoch", weiter = x => hoch ? x.previousElementSibling : x.nextElementSibling;
      let ziel = weiter(b);
      while (ziel && leer(ziel) && weiter(ziel)) ziel = weiter(ziel);
      if (!ziel) return;
      if (hoch) ziel.before(b); else ziel.after(b);
      b.scrollIntoView({ block: "nearest" });
    }
    ordne(); merken();
  });

  // -- windows ------------------------------------------------------------------------------------------------------------------
  function fenster(titel, ...inhalt) {
    const orte = stelle() || letzteStelle, d = neu("dialog", { "aria-label": titel }, neu("h2", { text: titel }), ...inhalt);
    let offen = true;
    d.fertig = tun => {                  // closes the window, puts the cursor back, then does what was chosen
      if (!offen) return;
      offen = false;
      d.close(); d.remove(); hin(orte);
      tun?.();
    };
    d.addEventListener("close", () => d.fertig());
    document.body.append(d);
    d.showModal();
    return d;
  }
  const reihe = (...k) => neu("div", { class: "knopfreihe" }, ...k);
  const zu = d => { const k = knopf("zu", "Abbrechen"); k.addEventListener("click", () => k.closest("dialog").fertig()); return k; };
  const feld = (name, text, e) => { e.id = `f-${name}`; return [neu("label", { for: e.id, text }), e]; };
  const fehler = () => neu("p", { role: "alert" });
  const warne = (e, text) => { e.className = "fehler"; e.textContent = text; };

  const bereich = { "X-Bereich": form.dataset.bereich };        // another area may be open by now: its quotes are not for this text
  async function hole(adresse, daten) {
    let antwort;
    try {
      antwort = await fetch(adresse, daten ? { method: "POST", body: new URLSearchParams({ csrf, ...daten }), headers: bereich, credentials: "same-origin" } : { headers: bereich, credentials: "same-origin" });
    } catch { throw new Error("Die Redaktion antwortet nicht. Läuft sie noch?"); }
    const seite = new DOMParser().parseFromString(await antwort.text(), "text/html");
    if (!antwort.ok) throw new Error(seite.querySelector(".fehler")?.textContent || "Das ging nicht. Bitte speichere deinen Text und lade die Seite neu.");
    return { seite, adresse: new URL(antwort.url).pathname };
  }

  async function originalFenster(nummer, fussnote, stelle) {     // stelle: which of the notes with this number was clicked
    const platz = neu("div", { text: "Wird geladen …" }), schluss = zu();
    schluss.textContent = "Schließen";
    fenster(fussnote ? `Zitate zu Fußnote ${nummer}` : `Zitat A${nummer} im Original`, platz, reihe(schluss));
    try {
      const { seite } = await hole(`${ADRESSE}/zitat/${nummer}${fussnote ? "?fussnote=fenster" : ""}${stelle ? `&stelle=${stelle}` : ""}`);
      platz.replaceChildren(...seite.body.childNodes);
      const zeigeMarke = kasten => {
        const marke = kasten.querySelector("mark");
        if (marke) kasten.scrollTop = marke.offsetTop - kasten.offsetTop - 80;
      };
      platz.querySelectorAll(".original").forEach(zeigeMarke);
      // in a closed entry of the list nothing has a height yet
      for (const e of platz.querySelectorAll("details.stelle")) e.addEventListener("toggle", () => { if (e.open) e.querySelectorAll(".original").forEach(zeigeMarke); });
    } catch (f) { warne(platz, f.message); }
  }

  function ohneZitat(nummer, adresse) {       // a note no quote hangs on yet: say so, and lead to its source
    const schluss = zu();
    schluss.textContent = "Schließen";
    fenster(`Fußnote ${nummer}`, neu("p", { text: "Zu dieser Fußnote ist noch kein Zitat hinterlegt." }),
      ...(/^https?:/.test(adresse || "") ? [neu("p", {}, neu("a", { href: adresse, target: "_blank", rel: "noreferrer noopener", text: "Quelle im Internet öffnen" }))] : []),
      reihe(schluss));
  }

  let quelle = form.dataset.fall ? `fall:${form.dataset.fall}` : "", suche = "";
  function zitatFenster() {
    const platz = neu("div", { text: "Wird geladen …" }), sagt = fehler(), schluss = zu();
    const d = fenster("Zitat einfügen", neu("p", { class: "muted", text: "Das Zitat kommt unter den Absatz, in dem du gerade schreibst." }), sagt, platz, reihe(schluss));
    let lauf = 0;
    const lade = async (seite = 1) => {
      const dieser = ++lauf;
      try {
        const antwort = await hole(`${ADRESSE}/zitate?${new URLSearchParams({ quelle, suche, seite })}`);
        if (dieser === lauf) platz.replaceChildren(...antwort.seite.body.childNodes);
      } catch (f) { platz.replaceChildren(); warne(sagt, f.message); }
    };
    const neuSuchen = () => { quelle = platz.querySelector("#z-quelle").value; suche = platz.querySelector("#z-suche").value; sagt.className = sagt.textContent = ""; lade(); };
    platz.addEventListener("submit", e => { e.preventDefault(); neuSuchen(); });
    platz.addEventListener("change", e => { if (e.target.id === "z-quelle") neuSuchen(); });
    platz.addEventListener("click", async e => {
      const k = e.target.closest("button");
      if (k?.dataset.seite) return lade(k.dataset.seite);
      if (k?.dataset.tun !== "zitat-nehmen") return;
      let wahl = k.closest(".wahl");
      k.disabled = true;
      try {
        if (!wahl.dataset.a)
          wahl = (await hole(`${ADRESSE}/zitat-holen`, { auftrag: wahl.dataset.auftrag, ergebnis: wahl.dataset.ergebnis, nr: wahl.dataset.nr })).seite.querySelector(".wahl");
        if (!d.open) return;             // closed in the meantime: nothing goes in unseen
        wortlaute.set(wahl.dataset.a, { text: wahl.querySelector(".wortlaut").textContent, verwendbar: true });
        d.fertig(() => { setze(zitat(wahl.dataset.a)); melde("Zitat eingesetzt. Es wird beim Speichern noch einmal geprüft."); });
      } catch (f) { k.disabled = false; warne(sagt, f.message); sagt.scrollIntoView({ block: "nearest" }); }
    });
    lade();
  }

  function interviewFenster(alt) {
    const wort = neu("textarea", { rows: "5" }), name = neu("input", { type: "text", maxlength: "200" }), tag = neu("input", { type: "date" });
    if (alt) {
      const zeilen = alt.dataset.quelle.split("\n").map(z => z.trim().replace(/^>\s?/, "")), m = zeilen.pop().trim().match(GESAGT);
      wort.value = zeilen.join("\n"); name.value = m[1]; tag.value = m[2];
    }
    const sagt = fehler(), ok = knopf("ok", alt ? "Ändern" : "Einfügen");
    const d = fenster("Interview-Zitat", ...feld("wort", "Zitat, so wie es abgestimmt ist", wort), ...feld("name", "Wer hat das gesagt?", name),
      ...feld("tag", "Wann war das Gespräch?", tag), sagt, reihe(zu(), ok));
    ok.addEventListener("click", () => {
      const zeilen = wort.value.trim().split("\n").map(z => z.trim().replace(/^>+\s*/, "")), wer = name.value.replace(/\s+/g, " ").trim();
      if (!zeilen.some(Boolean) || !/[\p{L}\p{N}]/u.test(wer) || !tag.value) return warne(sagt, "Es fehlt noch der Wortlaut, der Name oder das Datum.");
      if (/\[\[/.test(wort.value + wer)) return warne(sagt, "Doppelte eckige Klammern gehen hier nicht.");
      const e = interview([...zeilen, `— ${wer}, ${tag.value}`].map(z => `> ${z}`.trim()).join("\n"));
      d.fertig(() => { if (alt) { alt.replaceWith(e); ordne(); merken(); } else setze(e); });
    });
  }

  function rohFenster(alt) {
    const text = neu("textarea", { rows: "12" }), ok = knopf("ok", "Ändern");
    text.value = alt.dataset.quelle;
    const d = fenster("Diesen Teil ändern", neu("p", { class: "muted", text: "So ist dieser Teil gespeichert. In einer Tabelle trennt der Strich | die Spalten." }),
      ...feld("roh", "Text", text), reihe(zu(), ok));
    ok.addEventListener("click", () => d.fertig(() => { alt.replaceWith(...bloecke(text.value)); ordne(); merken(); }));
  }

  function linkFenster() {
    const wahl = getSelection(), k = wahl.anchorNode && blatt.contains(wahl.anchorNode) ? wahl.anchorNode : null;
    const alt = k && (k.nodeType === Node.ELEMENT_NODE ? k : k.parentElement).closest("#blatt a");
    if (!alt && (!k || wahl.isCollapsed || oben(wahl.anchorNode) !== oben(wahl.focusNode) || !wahl.toString().trim()))
      return melde("Markiere zuerst die Wörter in einem Absatz, die zum Link werden sollen.");
    if (!alt && (/[\[\]]/.test(wahl.toString()) || wahl.getRangeAt(0).cloneContents().querySelector(".marke")))
      return melde("Wörter mit eckigen Klammern oder der Nummer eines Zitats können kein Link sein.");
    const innen = alt && alt.getAttribute("href").startsWith(DENKGUT), art = (wert, an) => {
      const e = neu("input", { type: "radio", name: "linkart", value: wert });
      e.checked = an;
      return e;
    };
    const aussen = art("aussen", !innen), eigen = art("eigen", innen), ziel = neu("input", { type: "text", placeholder: "https://…" });
    const zeigen = () => { ziel.placeholder = eigen.checked ? "zum Beispiel altersvorsorgereform" : "https://…"; };
    if (alt) ziel.value = innen ? alt.getAttribute("href").slice(DENKGUT.length) : alt.getAttribute("href");
    zeigen();
    [aussen, eigen].forEach(e => e.addEventListener("change", zeigen));
    const sagt = fehler(), ok = knopf("ok", alt ? "Ändern" : "Einfügen"), ab = knopf("ab", "Link entfernen");
    const d = fenster("Link", neu("label", {}, aussen, " Andere Internetseite"), neu("label", {}, eigen, " Seite auf denkgut.eu"),
      ...feld("ziel", "Adresse", ziel), sagt, reihe(...(alt ? [ab] : []), zu(), ok));
    ziel.focus();
    ab.addEventListener("click", () => d.fertig(() => { alt.replaceWith(...alt.childNodes); merken(); }));
    ok.addEventListener("click", () => {
      let text = ziel.value.trim(), adresse;
      if (eigen.checked) text = DENKGUT + text.replace(/^(https?:\/\/)?(www\.)?denkgut\.eu/i, "").replace(/^\/+/, "");
      else if (text && !/^[a-z][a-z0-9+.-]*:/i.test(text)) text = `https://${text}`;
      try { adresse = new URL(text); } catch { return warne(sagt, "Das ist keine Internetadresse."); }
      if (!/^https?:$/.test(adresse.protocol) || !/\./.test(adresse.hostname) || adresse.username || adresse.password)
        return warne(sagt, "Die Adresse muss mit https:// oder http:// beginnen.");
      const href = adresse.href.replace(/[()<>"]/g, z => `%${z.charCodeAt(0).toString(16).toUpperCase()}`);
      d.fertig(() => { if (alt) alt.setAttribute("href", href); else document.execCommand("createLink", false, href); merken(); });
    });
  }

  // -- beside the text ----------------------------------------------------------------------------------------------------------
  // For orientation only: nothing is refused for its length. The list of sources at the end does not count.
  const laengenzeile = document.getElementById("laenge"), formatwahl = document.getElementById("reihe");
  function laengeZeigen(teile) {
    const liste = teile.findLastIndex(([e]) => e.matches("h2") && e.textContent.trim() === laengenzeile.dataset.quellen);
    const danach = teile.findIndex(([e], i) => i > liste && e.matches("h1,h2,h3,h4,h5,h6"));      // the list ends at the next heading
    const zeichen = teile.filter((_, i) => liste < 0 || i < liste || (danach >= 0 && i >= danach)).map(([, t]) => t).join("\n").replace(/\s+/g, " ").trim().length;
    const seiten = Math.max(1, Math.round(zeichen / Number(laengenzeile.dataset.seite)));
    const wahl = formatwahl?.selectedOptions[0], { von, bis } = wahl?.dataset ?? {};
    const name = wahl?.textContent.split(" (")[0], ziel = `${name}: ${von} bis ${bis} Seiten`;
    const passt = !von ? "" : seiten < Number(von) ? `, kürzer als gedacht (${ziel})` : seiten > Number(bis) ? `, länger als gedacht (${ziel})` : `, passt (${ziel})`;
    laengenzeile.textContent = `Etwa ${seiten} ${seiten === 1 ? "Seite" : "Seiten"} ohne Quellenliste${passt}`;
  }
  formatwahl?.addEventListener("change", () => uebersicht());
  const ueberblick = document.getElementById("ueberblick"), seostand = document.getElementById("seostand");
  let wartet = 0;
  const spaeter = () => { clearTimeout(wartet); wartet = setTimeout(uebersicht, 250); };
  function uebersicht() {
    const zahl = n => n.toLocaleString("de-DE"), mehr = (n, eins, viele) => `${n} ${n === 1 ? eins : viele}`, kopf = [...blatt.querySelectorAll("h1")];
    const teile = [...blatt.children].map(e => [e, istFest(e) ? e.firstElementChild.textContent : e.textContent]);
    laengeZeigen(teile);
    const text = teile.map(([, t]) => t).join("\n").replace(/\s+/g, " ").trim();
    const woerter = text ? text.split(" ").length : 0, links = [...blatt.querySelectorAll("a[href]")];
    const innen = links.filter(a => a.getAttribute("href").startsWith(DENKGUT)).length, laenge = kopf[0]?.textContent.trim().length || 0;
    const meinung = form.elements.form.dataset.meinung.split(" ").includes(form.elements.form.value);
    const verloren = [...blatt.querySelectorAll(":scope>p,:scope>h1,:scope>h2,:scope>h3,li")].filter(e => zeileMit(e).verloren);
    const nichtverwendbar = blatt.querySelectorAll(".zitat.gesperrt").length;
    const zeilen = [
      [false, `${zahl(woerter)} Wörter, ${zahl(text.length)} Zeichen, etwa ${Math.max(1, Math.round(woerter / 200))} Min. Lesezeit`],
      kopf.length === 1 && laenge ? [false, `Titel: ${laenge} Zeichen${laenge > 60 ? " (Suchmaschinen zeigen meist nur etwa 60)" : ""}`] : [true, `Der Text braucht genau einen Titel, jetzt sind es ${kopf.length}`],
      [false, mehr(blatt.querySelectorAll("h2").length, "Überschrift", "Überschriften")],
      [false, `${mehr(blatt.querySelectorAll(".zitat").length, "festes Zitat", "feste Zitate")}, ${mehr(blatt.querySelectorAll(".interview").length, "Interview-Zitat", "Interview-Zitate")}`],
      ...(nichtverwendbar ? [[true, `${mehr(nichtverwendbar, "Zitat", "Zitate")} gerade nicht verwendbar`]] : []),
      [false, `${mehr(links.length, "Link", "Links")}, davon ${innen} auf denkgut.eu`],
      ...(verloren.length ? [[true, `Eine Hervorhebung oder ein Link geht beim Speichern verloren, bei: „${verloren[0].textContent.trim().slice(0, 40)} …“. Hebe ganze Wörter hervor.`]] : []),
      ...(meinung ? [[false, "Über dem Text steht: Meinung der Autorin"]] : []),
    ];
    ueberblick.replaceChildren(...zeilen.map(([achtung, t]) => neu("li", { class: achtung ? "achtung" : "", text: t })));
    if (zeilen.some(([achtung]) => achtung)) document.getElementById("ueberblickrahmen").open = true;
    const [titel, kurz] = seofelder.map(f => f.value.trim().length);
    seostand.textContent = `Suchtitel ${titel} Zeichen (gut sind bis etwa 60), Kurzbeschreibung ${kurz} Zeichen (gut sind bis etwa 155).`;
    const offen = geaendert();
    if (offen && !stand.textContent) melde("Noch nicht gespeichert");
    else if (!offen && stand.textContent === "Noch nicht gespeichert") melde("");
  }
  seofelder.forEach(f => f.addEventListener("input", spaeter));
  form.elements.form.addEventListener("change", uebersicht);

  felder.hidden = true;
  schreiben.hidden = false;
  document.querySelectorAll(".ohne-skript").forEach(e => { e.hidden = true; });
  document.querySelectorAll(".mit-skript").forEach(e => { e.hidden = false; });
  uebersicht();
  const gemeint = location.hash.match(/^#zitat-(\d+)$/);
  if (gemeint) blatt.querySelector(`.zitat[data-platz="${gemeint[1] - 1}"]`)?.scrollIntoView({ block: "center" });
  try {
    const y = sessionStorage.getItem("fliesstext-stelle");
    sessionStorage.removeItem("fliesstext-stelle");
    if (y && document.querySelector(".meldung")) scrollTo(0, Number(y));
  } catch { /* not kept */ }
})();
