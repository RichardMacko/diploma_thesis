// Builds the Slovak (sk) or English (en) deck: node build2.js sk|en out.pptx
const pptxgen = require("pptxgenjs");
const path = require("path");
const { applyTheme } = require("C:/Users/macko/.claude/skills/synced/977ba61c-f011-4de7-b013-b666ab174496_8c80bbcd-5ed6-48b2-a7d8-99c26c005d1f/pptx/scripts/apply_theme.js");

const LANG = process.argv[2] || "sk";
const OUT = process.argv[3] || path.join(__dirname, `prezentacia-${LANG}.pptx`);
const L = (sk, en) => (LANG === "en" ? en : sk);
const IMG = p => path.join(__dirname, "img", p);

const THEME = {
  name: "ASR seminar", headFontFace: "Century Gothic", bodyFontFace: "Century Gothic",
  colors: { dk1: "0B1F33", lt1: "FFFFFF", dk2: "123B57", lt2: "D6E6F0", accent1: "5CC8E8", accent2: "F2B35A", accent3: "E5655B",
    accent4: "4CC38A", accent5: "8FA8FF", accent6: "B0C4D4", hlink: "8FD8F0", folHlink: "B0C4D4" },
};
const HEX = { cyan: "5CC8E8", amber: "F2B35A", red: "E5655B", green: "4CC38A", violet: "8FA8FF", ink: "0B1F33", muted: "B0C4D4", lt2: "D6E6F0" };

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = L("Projektový seminár 2", "Project Seminar 2");
pres.author = "Bc. Richard Macko";
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "TITLE_ONLY", background: { path: IMG("bg.png") },
  objects: [{ placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9.0, h: 0.7, fontSize: 28, color: C.background1, valign: "middle", align: "left", margin: 0 }, text: "" } }],
  slideNumber: { x: 9.2, y: 5.2, w: 0.5, h: 0.3, fontSize: 10, color: C.accent6, align: "right" },
});
pres.defineSlideMaster({
  title: "COVER", background: { path: IMG("bg.png") },
  objects: [{ placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.9, w: 9.0, h: 1.6, fontSize: 30, color: C.background1, valign: "top", align: "left", margin: 0 }, text: "" } }],
});

const text = (s, t, o) => s.addText(t, { isTextBox: true, margin: 0, fontFace: THEME.bodyFontFace, color: C.background1, ...o });
function bullets(s, items, o) {
  const runs = items.map((it, k) => {
    const sub = typeof it === "object";
    return { text: sub ? it.text : it, options: { bullet: { indent: 14 }, indentLevel: sub ? 1 : 0, breakLine: k < items.length - 1,
      fontSize: sub ? 13 : 15, color: sub ? C.background2 : C.background1, paraSpaceAfter: 7 } };
  });
  s.addText(runs, { isTextBox: true, margin: 0, valign: "top", fontFace: THEME.bodyFontFace, ...o });
}
const card = (s, x, y, w, h, name, fill = "FFFFFF", transparency = 90, line = HEX.lt2) =>
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill, transparency }, line: { color: line, transparency: 60, width: 0.75 }, objectName: name });
const dot = (s, x, y, color, name, d = 0.36) => s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color }, line: { color, width: 0 }, objectName: name });
function badge(s, x, y, label, color, name, d = 0.42) {
  dot(s, x, y, color, name, d);
  s.addText(label, { isTextBox: true, x, y, w: d, h: d, margin: 0, align: "center", valign: "middle", fontSize: 14, bold: true, color: HEX.ink, fontFace: THEME.bodyFontFace });
}
function picture(s, file, x, y, w, ratio, name, caption, capH = 0.3) {
  const h = w / ratio;
  s.addShape(pres.shapes.RECTANGLE, { x: x - 0.03, y: y - 0.03, w: w + 0.06, h: h + 0.06, fill: { color: "FFFFFF" }, line: { color: "FFFFFF", width: 0 },
    shadow: { type: "outer", color: "000000", opacity: 0.35, blur: 8, offset: 3, angle: 90 }, objectName: name + " frame" });
  s.addImage({ path: IMG(file), x, y, w, h, objectName: name, altText: caption || name });
  if (caption) text(s, caption, { x, y: y + h + 0.1, w, h: capH, fontSize: 10, italic: true, color: C.accent6, valign: "top" });
  return h;
}
function terminal(s, x, y, w, h, lines, name) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.06, fill: { color: "0A1420" }, line: { color: "2A4458", width: 1 }, objectName: name });
  s.addText(lines.map(([t, col], k) => ({ text: t, options: { color: col, breakLine: k < lines.length - 1 } })),
    { isTextBox: true, x: x + 0.15, y: y + 0.13, w: w - 0.3, h: h - 0.26, margin: 0, fontFace: "Consolas", fontSize: 10.5, valign: "top", paraSpaceAfter: 2 });
}
const sec = t => pres.addSection({ title: t });
const slide = (master, section, title) => { const s = pres.addSlide({ masterName: master, sectionTitle: section }); s.addText(title, { placeholder: "title" }); return s; };

// ============================================================ 1 title
const S_INTRO = L("Úvod", "Introduction");
sec(S_INTRO);
let s = slide("COVER", S_INTRO, L("Automatizovaná oprava softvéru riadená umelou inteligenciou: adaptívne procesy na generovanie testov a opráv",
  "AI-driven automated software repair: adaptive processes for generating tests and fixes"));
text(s, L("Hľadanie a oprava chýb pri prerušení v asynchrónnych programoch v jazyku Python",
  "Finding and fixing interruption bugs in asynchronous Python programs"), { x: 0.5, y: 2.55, w: 7.2, h: 0.5, fontSize: 15, color: C.accent1, italic: true });
text(s, [
  { text: "Bc. Richard Macko", options: { bold: true, breakLine: true } },
  { text: L("Projektový seminár 2", "Project Seminar 2"), options: { breakLine: true } },
  { text: L("FMFI UK Bratislava", "FMPI, Comenius University Bratislava"), options: { breakLine: true } },
  { text: L("Školiteľ: doc. Ing. Ivan Polášek, PhD.", "Supervisor: doc. Ing. Ivan Polášek, PhD."), options: { breakLine: true } },
  { text: L("Konzultant: Martin Marko", "Consultant: Martin Marko") },
], { x: 5.2, y: 3.55, w: 4.3, h: 1.5, fontSize: 13, align: "right", valign: "bottom", color: C.background2 });
s.addNotes(L(
`Dobrý deň, volám sa Richard Macko a predstavím stav svojej diplomovej práce.
Názov témy ostáva rovnaký ako minulý semester, ale prácu som zúžil na konkrétnu a dobre overiteľnú triedu chýb: chyby pri prerušení v asynchrónnych programoch v Pythone.
Ukážem, prečo práve tieto chyby, čo som navrhol a implementoval, prvé výsledky na reálnych projektoch, prečítané články a plán do budúcna.`,
`Hello, my name is Richard Macko and I will present the current state of my master's thesis.
The topic stays the same as last semester, but I narrowed the work to one specific class of bugs that can be verified well: interruption bugs in asynchronous Python programs.
I will show why these bugs, what I designed and implemented, the first results on real projects, the papers I read, and my plan for the future.`));

// ============================================================ 2 motivation
const S_MOT = L("Motivácia", "Motivation");
sec(S_MOT);
s = slide("TITLE_ONLY", S_MOT, S_MOT);
bullets(s, [
  L("asynchrónne programy v Pythone (asyncio, Trio, AnyIO) môžu byť zrušené alebo prerušené časovým limitom pri každom await",
    "asynchronous Python programs (asyncio, Trio, AnyIO) can be cancelled or hit a timeout at every await"),
  L("ak prerušenie príde na nevhodnom mieste:", "if the interruption arrives at the wrong place:"),
  { text: L("zdroj sa neuvoľní (spojenie, zámok, proces)", "a resource is not released (connection, lock, process)") },
  { text: L("stav ostane nekonzistentný", "the state is left inconsistent") },
  { text: L("upratovanie sa vôbec nevykoná", "the cleanup never runs") },
  L("chyby závisia od načasovania, bežné testy ich spravidla neodhalia", "the bugs depend on timing; ordinary tests rarely catch them"),
  L("jazykové modely vedia písať testy aj opravy, ich výsledky však treba overiť", "language models can write tests and fixes, but their output must be verified"),
], { x: 0.5, y: 1.2, w: 4.6, h: 3.9 });
// two-column illustration: normal run vs cancelled run
card(s, 5.35, 1.2, 4.15, 3.95, "illustration card", "FFFFFF", 92);
const cols = [
  [L("Bežný priebeh", "Normal run"), HEX.green, [[L("otvorí spojenie", "open a connection"), HEX.green], [L("čaká na odpoveď", "wait for the reply"), HEX.green], [L("vráti spojenie", "return the connection"), HEX.green]],
    L("spojenie je opäť voľné", "the connection is free again"), C.accent4],
  [L("Pri zrušení", "When cancelled"), HEX.red, [[L("otvorí spojenie", "open a connection"), HEX.green], [L("čaká… zrušenie!", "wait… cancelled!"), HEX.amber], [L("vrátenie sa nevykoná", "return is skipped"), HEX.red]],
    L("spojenie ostane obsadené", "the connection stays taken"), C.accent3],
];
cols.forEach(([head, hcol, steps, result, rcol], c) => {
  const x = 5.5 + c * 2.0;
  text(s, head, { x, y: 1.35, w: 1.85, h: 0.35, fontSize: 13, bold: true, color: c ? C.accent3 : C.accent4 });
  steps.forEach(([t, col], k) => {
    const y = 1.85 + k * 0.72;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 1.85, h: 0.5, rectRadius: 0.06, fill: { color: col, transparency: 75 }, line: { color: col, width: 1 }, objectName: `step ${c}-${k}` });
    text(s, t, { x: x + 0.08, y, w: 1.69, h: 0.5, fontSize: 11, align: "center", valign: "middle" });
    if (k < 2) s.addShape(pres.shapes.DOWN_ARROW, { x: x + 0.83, y: y + 0.52, w: 0.2, h: 0.18, fill: { color: HEX.muted }, line: { color: HEX.muted, width: 0 }, objectName: `arrow ${c}-${k}` });
  });
  text(s, "→ " + result, { x, y: 4.05, w: 1.9, h: 0.5, fontSize: 11, bold: true, color: rcol, valign: "top" });
});
text(s, L("Ilustrácia: zrušenie počas čakania preskočí upratovanie.", "Illustration: a cancellation while waiting skips the cleanup."),
  { x: 5.5, y: 4.7, w: 3.9, h: 0.3, fontSize: 10, italic: true, color: C.accent6 });
s.addNotes(L(
`V asynchrónnom Pythone úloha odovzdáva riadenie na miestach await. Na týchto miestach ju možno aj zrušiť, napríklad keď vyprší časový limit.
Vpravo je jednoduchá ilustrácia. Vľavo bežný priebeh: program otvorí spojenie, počká na odpoveď a spojenie vráti. Vpravo ten istý kód, ale počas čakania príde zrušenie. Krok, ktorý spojenie vracia, sa preskočí a spojenie ostane obsadené. Ak sa to opakuje, aplikácii časom dôjdu spojenia.
Takéto chyby sa prejavia len pri určitom načasovaní, preto ich bežné testy zvyčajne nenájdu. Zároveň sa dajú dobre overiť: keď chybu vyvoláme testom, ktorý ju spoľahlivo zopakuje, nejde o domnienku. Preto sú vhodné na overenie, či umelá inteligencia vie hľadať a opravovať skutočné chyby.`,
`In asynchronous Python a task gives up control at every await. At those same points it can also be cancelled, for example when a timeout expires.
On the right is a simple illustration. On the left, the normal run: the program opens a connection, waits for the reply and returns the connection. On the right, the same code, but a cancellation arrives while it is waiting. The step that returns the connection is skipped, so the connection stays taken. If that keeps happening, the application eventually runs out of connections.
Bugs like this only show up with particular timing, so ordinary tests usually miss them. At the same time they are easy to verify: once a test triggers the bug reliably, it is no longer a guess. That makes them a good way to check whether AI can find and fix real bugs.`));

// ============================================================ 3 goal
const S_CONTR = L("Náš prínos", "Our contribution");
sec(S_CONTR);
s = slide("TITLE_ONLY", S_CONTR, L("Cieľ a prínos práce", "Goal and contribution"));
[["1", L("Nájsť", "Find"), L("chyby pri prerušení v reálnom open-source projekte, bez hlásenia o chybe", "interruption bugs in a real open-source project, without a bug report"), HEX.cyan],
 ["2", L("Dokázať", "Prove"), L("každú chybu deterministickým testom: pred opravou zlyhá, po oprave prejde", "each bug with a deterministic test: it fails before the fix and passes after it"), HEX.amber],
 ["3", L("Opraviť", "Fix"), L("navrhnúť minimálnu opravu a overiť ju; o prijatí rozhoduje človek", "propose a minimal fix and verify it; a human decides whether to accept it"), HEX.green],
 ["4", L("Učiť sa", "Learn"), L("zo skúseností z behov; čo si systém zapamätá, schvaľuje človek", "from earlier runs; a human approves what the system remembers"), HEX.violet],
].forEach(([n, h, d, col], k) => {
  const x = 0.5 + k * 2.3;
  card(s, x, 1.35, 2.1, 2.75, "goal card " + n);
  badge(s, x + 0.2, 1.55, n, col, "goal number " + n, 0.5);
  text(s, h, { x: x + 0.2, y: 2.2, w: 1.75, h: 0.4, fontSize: 18, bold: true });
  text(s, d, { x: x + 0.2, y: 2.65, w: 1.75, h: 1.35, fontSize: 12, valign: "top", color: C.background2 });
});
text(s, L("Výsledkom je prototyp nástroja s adaptívnym procesom: model sám rozhoduje, kde hľadať a aké testy napísať; framework zabezpečuje izoláciu, overenie a záznamy.",
  "The result is a prototype tool with an adaptive process: the model decides where to look and which tests to write; the framework provides isolation, verification and records."),
  { x: 0.5, y: 4.35, w: 9.0, h: 0.6, fontSize: 13, italic: true, color: C.accent1 });
s.addNotes(L(
`Cieľ práce stojí na štyroch krokoch.
Prvý: nájsť chybu v reálnom projekte bez toho, aby niekto vopred povedal, kde je.
Druhý: chybu dokázať testom. Test musí na pôvodnom kóde spoľahlivo zlyhať a po oprave prejsť, takže dôkaz je spustiteľný, nie len tvrdenie modelu.
Tretí: navrhnúť opravu a overiť ju. O jej prijatí rozhoduje človek.
Štvrtý je adaptívna časť: systém sa učí z predchádzajúcich behov. Poučenia a vzory testov sa do znalostí dostanú až po schválení človekom, aby sa systém nenaučil nesprávny záver.
Proces nie je pevne naskriptovaný. Model sám rozhoduje, čo preskúmať a aké testy napísať, a framework mu dáva bezpečné prostredie, overenie a záznamy.`,
`The goal rests on four steps.
First, find a bug in a real project without anyone saying in advance where it is.
Second, prove the bug with a test. The test must fail reliably on the original code and pass after the fix, so the evidence can be run; it is not just the model's claim.
Third, propose a fix and verify it. A human decides whether it is accepted.
Fourth, the adaptive part: the system learns from earlier runs. Lessons and test patterns enter its knowledge only after a human approves them, so the system does not learn a wrong conclusion.
The process is not a fixed script. The model decides what to examine and which tests to write; the framework gives it a safe environment, verification and records.`));

// ============================================================ 4 run flow
const S_IMPL = L("Implementácia", "Implementation");
sec(S_IMPL);
s = slide("TITLE_ONLY", S_IMPL, L("Ako prebieha jeden beh", "How one run works"));
const flow = [
  [L("Repozitár", "Repository"), L("zafixovaná revízia projektu", "a fixed project revision")],
  [L("Izolované prostredie", "Isolated environment"), L("Docker, bez siete a bez histórie gitu", "Docker, no network, no git history")],
  [L("Agent", "Agent"), L("postup + skúsenosti + vzory testov", "procedure + experience + test patterns")],
  [L("Overený nález", "Verified finding"), L("test zlyhá, oprava ho napraví", "the test fails, the fix makes it pass")],
  [L("Rozhodnutie človeka", "Human decision"), L("prijať / zamietnuť opravu", "accept / reject the fix")],
];
flow.forEach(([h, d], k) => {
  const x = 0.4 + k * 1.88, w = 1.62;
  card(s, x, 1.5, w, 1.55, "flow step " + (k + 1), k === 2 ? HEX.cyan : "FFFFFF", k === 2 ? 70 : 88);
  text(s, h, { x: x + 0.1, y: 1.62, w: w - 0.2, h: 0.55, fontSize: 13, bold: true, align: "center", valign: "middle" });
  text(s, d, { x: x + 0.1, y: 2.2, w: w - 0.2, h: 0.75, fontSize: 11, align: "center", valign: "top", color: C.background2 });
  if (k < flow.length - 1) s.addShape(pres.shapes.RIGHT_ARROW, { x: x + w + 0.04, y: 2.13, w: 0.2, h: 0.28, fill: { color: HEX.cyan }, line: { color: HEX.cyan, width: 0 }, objectName: "flow arrow " + (k + 1) });
});
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.4, y: 3.45, w: 9.14, h: 0.95, rectRadius: 0.08, fill: { color: HEX.amber, transparency: 85 }, line: { color: HEX.amber, width: 1, dashType: "dash" }, objectName: "learning loop" });
text(s, [
  { text: L("Učenie medzi behmi: ", "Learning between runs: "), options: { bold: true, color: C.accent2 } },
  { text: L("beh navrhne poučenia a nové vzory testov  →  človek ich posúdi  →  ďalší beh pracuje so schválenou verziou znalostí",
    "a run proposes lessons and new test patterns  →  a human reviews them  →  the next run works with the approved knowledge") },
], { x: 0.6, y: 3.5, w: 8.8, h: 0.85, fontSize: 13, valign: "middle" });
text(s, L("Každý beh si zapíše revíziu projektu, verzie znalostí, všetky spustenia testov, report a zmeny v kóde.",
  "Every run records the project revision, the knowledge versions, every test run, a report and the code changes."), { x: 0.5, y: 4.6, w: 9.0, h: 0.35, fontSize: 12, italic: true, color: C.accent6 });
s.addNotes(L(
`Takto vyzerá jeden beh. Na vstupe je repozitár na konkrétnej revízii.
Framework z neho pripraví izolované prostredie v Dockeri. Nemá sieť ani históriu gitu, takže agent si nemôže pozrieť budúcu opravu. Závislosti sa inštalujú podľa dátumu revízie a existujúce testy projektu v prostredí musia bežať.
V strede je agent, teda jazykový model, ktorý pracuje s nástrojmi. Dostane postup práce, schválené skúsenosti z predchádzajúcich behov a sadu všeobecných vzorov testov. Sám si zmapuje asynchrónne časti kódu, vyberie rizikové a napíše na ne testy.
Keď test zlyhá, agent sa zastaví: ukáže zlyhávajúci test, vysvetlí, prečo ide o chybu, a overí opravu na kópii kódu. Až potom rozhodnem ja, či sa oprava prijme.
Dole je učenie: po behu vzniknú návrhy poučení a nových vzorov testov. Do znalostí idú až po mojom posúdení a ďalší beh už pracuje s novou verziou.`,
`This is what one run looks like. The input is a repository at a specific revision.
The framework prepares an isolated Docker environment from it. It has no network and no git history, so the agent cannot look up the later fix. Dependencies are installed as of the revision date, and the project's existing tests must run in the environment.
In the middle is the agent: a language model working with tools. It receives a working procedure, the approved experience from earlier runs, and a set of general test patterns. It maps the asynchronous parts of the code itself, picks the risky ones and writes tests for them.
When a test fails, the agent stops: it shows the failing test, explains why it is a bug, and verifies a fix on a copy of the code. Only then do I decide whether the fix is accepted.
At the bottom is learning: after a run there are proposed lessons and new test patterns. They enter the knowledge only after my review, and the next run works with the new version.`));

// ============================================================ 5 validity
s = slide("TITLE_ONLY", S_IMPL, L("Kedy považujeme nález za platný", "When a finding counts as valid"));
bullets(s, [
  L("test na pôvodnom kóde zlyhá v 3 z 3 spustení", "the test fails on the original code in 3 of 3 runs"),
  L("po oprave ten istý test prejde", "after the fix the same test passes"),
  L("ten istý scenár bez zrušenia (s bežnou chybou) prejde, takže problém je naozaj v zrušení",
    "the same scenario without the cancellation (with an ordinary error) passes, so the problem really is the cancellation"),
  L("projekt sám sľubuje správanie, ktoré test overuje (v dokumentácii alebo vo vlastnom teste)",
    "the project itself promises the behaviour the test checks (in its documentation or its own tests)"),
  L("pôvodné testy projektu po oprave stále prechádzajú", "the project's existing tests still pass after the fix"),
], { x: 0.5, y: 1.25, w: 4.0, h: 3.8, fontSize: 14 });
picture(s, "run_top.png", 4.75, 1.3, 4.75, 2720 / 900, "web: run overview",
  L("Webové rozhranie: prehľad jedného behu a poradie všetkých 56 spustení testov",
    "Web interface: overview of one run and the order of all 56 test runs"), 0.45);
text(s, L("Červené štvorce pred opravou sú dôkazom chyby; modro orámované behy bežali na opravenej kópii.",
  "Red squares before a fix are the evidence of a bug; runs framed in blue ran on the fixed copy."), { x: 4.75, y: 3.4, w: 4.75, h: 0.5, fontSize: 11, color: C.background2 });
s.addNotes(L(
`Najväčšie riziko pri hľadaní chýb pomocou AI sú falošné poplachy. Preto má nález päť podmienok.
Prvá: test na pôvodnom kóde zlyhá trikrát z troch, takže nejde o náhodu.
Druhá: po oprave prejde.
Tretia: kontrola, či je problém naozaj v zrušení. Ten istý scenár zopakujeme, ale namiesto zrušenia vyvoláme obyčajnú chybu. Ak v tom prípade kód upratal správne a test prejde, vieme, že chyba vzniká práve pri zrušení, a nie niekde inde.
Štvrtá: test overuje niečo, čo projekt sám sľubuje, napríklad v dokumentácii alebo vo vlastných testoch. Nevymýšľame si teda, ako by sa mal kód správať.
Piata: oprava nesmie rozbiť existujúce testy.
Vpravo je nové webové rozhranie. Každý štvorec je jedno spustenie testov počas jedného behu. Je vidieť, ako agent testy píše a overuje opravy na kópii kódu, tie sú modro orámované.`,
`The biggest risk when hunting bugs with AI is false alarms, so a finding has five conditions.
First, the test fails on the original code three times out of three, so it is not chance.
Second, it passes after the fix.
Third, a check that the problem really is the cancellation. We repeat the same scenario, but raise an ordinary error instead of cancelling. If the code cleans up correctly in that case and the test passes, we know the bug appears precisely on cancellation and not somewhere else.
Fourth, the test checks something the project itself promises, for example in its documentation or its own tests. So we do not invent how the code ought to behave.
Fifth, the fix must not break the existing tests.
On the right is the new web interface. Each square is one test run during a single run of the tool. You can see the agent writing tests and verifying fixes on a copy of the code; those are framed in blue.`));

// ============================================================ 6 adaptivity
const S_ADAPT = L("Adaptivita", "Adaptivity");
sec(S_ADAPT);
s = slide("TITLE_ONLY", S_ADAPT, L("Adaptivita: tri druhy znalostí", "Adaptivity: three kinds of knowledge"));
[[L("Postup práce", "Working procedure"), L("verzovaný návod, ako má agent postupovať; mení sa len po posúdení človekom", "a versioned guide to how the agent works; it changes only after human review"), HEX.cyan],
 [L("Skúsenosti", "Experience"), L("krátke poučenia z predchádzajúcich behov; agent sám vyberie, ktoré sa ho týkajú", "short lessons from earlier runs; the agent picks the ones that apply"), HEX.amber],
 [L("Sada vzorov testov", "Test pattern set"), L("všeobecné scenáre testov; pribúdajú a spresňujú sa z reálnych nálezov", "general test scenarios; they grow and are refined from real findings"), HEX.green],
].forEach(([h, d, col], k) => {
  const y = 1.2 + k * 1.18;
  card(s, 0.5, y, 4.3, 1.02, "layer " + (k + 1));
  dot(s, 0.68, y + 0.32, col, "layer dot " + (k + 1), 0.38);
  text(s, h, { x: 1.25, y: y + 0.1, w: 3.45, h: 0.35, fontSize: 14, bold: true });
  text(s, d, { x: 1.25, y: y + 0.45, w: 3.45, h: 0.52, fontSize: 11, color: C.background2, valign: "top" });
});
text(s, L("Nič sa nezapamätá bez rozhodnutia človeka.", "Nothing is remembered without a human decision."), { x: 0.5, y: 4.75, w: 4.3, h: 0.3, fontSize: 12, italic: true, color: C.accent2 });
picture(s, "battery.png", 5.05, 1.25, 4.45, 2720 / 1420, "web: test patterns",
  L("Pri každom vzore: koľkokrát test podľa neho odhalil chybu (červená) a koľkokrát prešiel, teda kód sa správal správne (zelená)",
    "For each pattern: how often a test built from it found a bug (red) and how often it passed, i.e. the code behaved correctly (green)"), 0.6);
s.addNotes(L(
`Adaptivita je jadro práce. Systém pracuje s tromi druhmi znalostí.
Prvý je postup práce: verzovaný návod, ako má agent pri hľadaní postupovať. Mení sa len cez návrh a moje posúdenie.
Druhý sú skúsenosti: krátke poučenia z predchádzajúcich behov, momentálne ich je 19. Agent si na začiatku behu sám vyberie, ktoré sa ho týkajú, a v reporte uvedie, ktoré použil.
Tretí je sada vzorov testov: všeobecné scenáre bez názvov konkrétnych projektov, napríklad „úloha je zrušená, kým čaká vo fronte“. Agent si vyberie tie, ktoré sedia na daný projekt, a urobí z nich konkrétne testy.
Vpravo je pri každom vzore vidieť, koľkokrát test podľa neho našiel chybu a koľkokrát prešiel. Prejdený test znamená, že kód sa v tom scenári správal správne, čo je tiež užitočná informácia. Jeden zo vzorov pribudol práve z chyby, ktorú agent našiel v reálnom projekte, takže znalosti rastú z reálnych nálezov.
Nič sa však nezapamätá automaticky, všetko prechádza mojím posúdením.`,
`Adaptivity is the core of the work. The system uses three kinds of knowledge.
The first is the working procedure: a versioned guide to how the agent should proceed. It changes only through a proposal and my review.
The second is experience: short lessons from earlier runs, currently 19 of them. At the start of a run the agent picks the ones that apply and states in its report which it used.
The third is a set of test patterns: general scenarios without project names, for example "a task is cancelled while it waits in a queue". The agent chooses those that fit the project and turns them into concrete tests.
On the right you can see, for each pattern, how often a test built from it found a bug and how often it passed. A passing test means the code behaved correctly in that scenario, which is useful information too. One of the patterns was added from a bug the agent found in a real project, so the knowledge grows from real findings.
Nothing is remembered automatically, though: everything goes through my review.`));

// ============================================================ 7 implementation
s = slide("TITLE_ONLY", S_IMPL, S_IMPL);
const cmd = "8FD8F0", cmt = "7F95A8";
terminal(s, 0.5, 1.2, 5.0, 2.55, [
  [L("# zaregistruje repozitár", "# register a repository"), cmt],
  ["$ asr repo add <url> --name <project>", cmd],
  [L("# zistí a overí prostredie pre testy", "# detect and check the test environment"), cmt],
  ["$ asr repo env <project>", cmd],
  [L("# spustí agenta na celom repozitári", "# run the agent on the whole repository"), cmt],
  ["$ asr run <project>", cmd],
  [L("# posúdenie poučení a vzorov testov", "# review lessons and test patterns"), cmt],
  ["$ asr review", cmd],
  [L("# webové rozhranie", "# web interface"), cmt],
  ["$ asr web", cmd],
], "terminal");
bullets(s, [
  L("Python, Docker; agent = jazykový model s nástrojmi", "Python and Docker; the agent is a language model with tools"),
  L("prostredie sa zostaví podľa dátumu revízie", "the environment is built as of the revision date"),
  L("záznam behu: report, testy, opravy", "run record: report, tests, fixes, test runs"),
], { x: 0.5, y: 3.95, w: 5.0, h: 1.15, fontSize: 12 });
picture(s, "dash.png", 5.75, 1.25, 3.75, 2720 / 1100, "web: experiments dashboard", L("Webové rozhranie: prehľad všetkých behov", "Web interface: overview of all runs"));
s.addNotes(L(
`Implementácia je v Pythone a ovláda sa cez príkazový riadok asr alebo cez webové rozhranie.
Postup je jednoduchý. asr repo add zaregistruje repozitár. asr repo env zistí, aké prostredie projekt na danej revízii potrebuje: verziu Pythonu, závislosti podľa dátumu a balíky, ktoré sú priamo v repozitári. asr run spustí agenta na celom repozitári a asr review slúži na posúdenie poučení a vzorov testov po behu.
Vpravo je prehľad vo webovom rozhraní, ktoré som tento semester prerobil. Ukazuje počet preskúmaných repozitárov, počet chýb dokázaných testom a počet prijatých opráv.
Podrobnosti ukážem v demonštrácii.`,
`The implementation is in Python and is controlled through the asr command line or a web interface.
The workflow is simple. asr repo add registers a repository. asr repo env detects what environment the project needs at that revision: the Python version, dependencies as of the date, and packages that live inside the repository. asr run starts the agent on the whole repository, and asr review is where lessons and test patterns are reviewed after a run.
On the right is the overview in the web interface, which I rebuilt this semester. It shows how many repositories were examined, how many bugs were proven by a test, and how many fixes were accepted.
I will show the details in the demo.`));

// ============================================================ 8 results
const S_RES = L("Výsledky", "Results");
sec(S_RES);
s = slide("TITLE_ONLY", S_RES, L("Prvé výsledky na reálnych projektoch", "First results on real projects"));
const projects = ["httpcore", "aiolimiter", "MCP Python SDK"];
s.addChart(pres.charts.BAR, [
  { name: L("dokázané chyby", "proven bugs"), labels: projects, values: [5, 0, 3] },
  { name: L("nové testové súbory", "new test files"), labels: projects, values: [3, 1, 5] },
], {
  x: 0.4, y: 1.15, w: 4.5, h: 3.4, barDir: "col", barGapWidthPct: 60, chartColors: [HEX.red, HEX.cyan],
  showValue: true, dataLabelPosition: "outEnd", dataLabelColor: "FFFFFF", dataLabelFontSize: 12, dataLabelFontFace: "+mn-lt",
  catAxisLabelColor: "D6E6F0", catAxisLabelFontSize: 11, catAxisLabelFontFace: "+mn-lt", valAxisHidden: true, valGridLine: { style: "none" }, catGridLine: { style: "none" },
  showLegend: true, legendPos: "b", legendColor: "D6E6F0", legendFontSize: 11, legendFontFace: "+mn-lt", catAxisLineShow: false, objectName: "results chart",
});
[["httpcore", L("historická revízia (5/2023)", "historical revision (5/2023)"), L("5 chýb; 3 zodpovedajú neskoršej oprave autorov (PR #726)", "5 bugs; 3 match the authors' later fix (PR #726)")],
 ["aiolimiter", L("aktuálna revízia", "current revision"), L("chyba nenájdená; testy dokumentujú, čo kód zvláda", "no bug found; the tests document what the code handles")],
 ["MCP Python SDK", L("aktuálna revízia (11/2026)", "current revision (11/2026)"), L("3 chyby, 3 opravy prijaté; 2 zodpovedajú otvoreným hláseniam používateľov (#3877, #3801)", "3 bugs, 3 fixes accepted; 2 match open user reports (#3877, #3801)")],
].forEach(([p, kind, r], k) => {
  const y = 1.2 + k * 1.12;
  card(s, 5.15, y, 4.35, 0.98, "result " + p);
  text(s, p, { x: 5.3, y: y + 0.08, w: 2.1, h: 0.3, fontSize: 14, bold: true });
  text(s, kind, { x: 7.3, y: y + 0.08, w: 2.1, h: 0.3, fontSize: 10, color: C.accent6, align: "right" });
  text(s, r, { x: 5.3, y: y + 0.42, w: 4.05, h: 0.5, fontSize: 11, color: C.background2, valign: "top" });
});
text(s, L("Pri historickej revízii mohol model poznať opravu z trénovania, preto hlavný dôkaz stavia na aktuálnej revízii.",
  "On the historical revision the model may have seen the fix in training, so the main evidence rests on the current revision."), { x: 5.15, y: 4.6, w: 4.35, h: 0.45, fontSize: 10, italic: true, color: C.accent2 });
s.addNotes(L(
`Prvé výsledky som získal na troch projektoch.
httpcore je historický experiment: použil som revíziu z mája 2023 a nálezy som porovnal s tým, čo autori neskôr opravili. Agent našiel päť chýb a tri z nich zodpovedajú zmenám v neskoršej oprave autorov, PR 726. Musím dodať, že model mohol túto opravu poznať z trénovania.
aiolimiter je malá a stabilná knižnica. Chybu sme nenašli a nové testy dokumentujú, že kód v testovaných scenároch obstojí. Aj negatívny výsledok je výsledok.
Najzaujímavejší je MCP Python SDK na aktuálnej revízii z novembra 2026, teda z obdobia, keď už model nemohol vidieť opravy počas trénovania. Agent našiel tri chyby, každú dokázal testom a opravy som prijal. Dve z nich zodpovedajú hláseniam, ktoré nezávisle podali používatelia knižnice a ktoré sú zatiaľ otvorené. Nálezy teda nie sú falošné poplachy.
Sú to prvé výsledky, systematické meranie ešte len príde.`,
`I have first results from three projects.
httpcore is a historical experiment: I used a revision from May 2023 and compared the findings with what the authors fixed later. The agent found five bugs, and three of them match changes in the authors' later fix, PR 726. I have to add that the model may have known this fix from its training.
aiolimiter is a small, stable library. No bug was found, and the new tests document that the code holds in the tested scenarios. A negative result is still a result.
The most interesting one is the MCP Python SDK at a current revision from November 2026, a time the model could not have seen in training. The agent found three bugs, proved each one with a test, and I accepted the fixes. Two of them match reports filed independently by users of the library, which are still open. So the findings are not false alarms.
These are first results; systematic measurement is still to come.`));

// ============================================================ 9 example finding
s = slide("TITLE_ONLY", S_RES, L("Príklad nálezu: MCP Python SDK", "Example finding: MCP Python SDK"));
text(s, L("Nález: zrušené pripájanie k serveru", "Finding: a cancelled connection to a server"), { x: 0.5, y: 1.2, w: 4.6, h: 0.4, fontSize: 15, bold: true, color: C.accent1 });
bullets(s, [
  L("pripájanie k serveru je zrušené počas inicializácie", "connecting to a server is cancelled during initialisation"),
  L("upratovanie bolo v bloku except Exception; zrušenie však nie je Exception, takže sa preskočilo",
    "the cleanup was in an except Exception block; a cancellation is not an Exception, so it was skipped"),
  L("proces servera ostal bežať a volajúci neskôr dostal RuntimeError", "the server process kept running and the caller later got a RuntimeError"),
], { x: 0.5, y: 1.8, w: 4.6, h: 3.2 });
terminal(s, 5.35, 1.2, 4.15, 2.35, [
  ["# src/mcp/client/session_group.py", "7F95A8"],
  ["    return result.server_info, session", "C9D4DE"],
  ["- except Exception:  # pragma: no cover", "FF9B93"],
  ["+ except BaseException:", "7EE2A8"],
  ["+     # ... including a cancellation, which", "7EE2A8"],
  ["+     # would otherwise abandon the transport", "7EE2A8"],
  ["      await session_stack.aclose()", "C9D4DE"],
  ["      raise", "C9D4DE"],
], "fix code");
text(s, L("Prijatá oprava (skrátené). Test, ktorý zrušenie vyvolá počas inicializácie, zlyhal v 3 z 3 spustení; s opravou prechádza.",
  "The accepted fix (shortened). The test that cancels during initialisation failed in 3 of 3 runs; with the fix it passes."),
  { x: 5.35, y: 3.7, w: 4.15, h: 0.8, fontSize: 11, color: C.background2, valign: "top" });
s.addNotes(L(
`Ako príklad ukážem jednu z chýb v MCP SDK.
Keď sa klient pripája k serveru a pripájanie sa zruší počas inicializácie, napríklad časovým limitom, upratovanie sa nevykoná. Je totiž v bloku except Exception, a zrušenie v Pythone nie je Exception, ale BaseException. Proces servera preto ostane bežať a volajúci neskôr dostane chybu RuntimeError.
Agent napísal test, ktorý zrušenie vyvolá presne vo chvíli, keď inicializácia čaká na server. Na pôvodnom kóde test zlyhal trikrát z troch.
Oprava je malá: zachytiť BaseException, upratať a výnimku poslať ďalej. S opravou test prechádza a existujúce testy projektu tiež.`,
`As an example, here is one of the bugs in the MCP SDK.
When a client connects to a server and the connection is cancelled during initialisation, for example by a timeout, the cleanup does not run. It sits in an except Exception block, and in Python a cancellation is not an Exception but a BaseException. So the server process keeps running and the caller later gets a RuntimeError.
The agent wrote a test that cancels exactly while initialisation is waiting for the server. On the original code the test failed three times out of three.
The fix is small: catch BaseException, clean up and re-raise. With the fix the test passes, and so do the project's existing tests.`));

// ============================================================ 10-12 papers, one per slide
const S_PAP = L("Články", "Papers");
sec(S_PAP);
function paperSlide(n, title, venue, rows, related, fig, notes) {
  const s = slide("TITLE_ONLY", S_PAP, L(`Prečítaný článok ${n}/3`, `Paper ${n}/3`));
  text(s, title, { x: 0.5, y: 1.1, w: 9.0, h: 0.45, fontSize: 17, bold: true, color: C.accent1 });
  text(s, venue, { x: 0.5, y: 1.55, w: 9.0, h: 0.3, fontSize: 12, color: C.accent6 });
  const w = fig ? 4.9 : 9.0;
  rows.forEach(([h, d], k) => {
    const y = 2.0 + k * 0.82;
    text(s, h, { x: 0.5, y, w, h: 0.28, fontSize: 12, bold: true, color: C.accent2 });
    text(s, d, { x: 0.5, y: y + 0.28, w, h: 0.52, fontSize: 12, valign: "top" });
  });
  card(s, 0.5, 4.5, w, 0.6, "relation", HEX.cyan, 85, HEX.cyan);
  text(s, [{ text: L("Súvis s prácou: ", "Link to my work: "), options: { bold: true, color: C.accent1 } }, { text: related }], { x: 0.65, y: 4.5, w: w - 0.3, h: 0.6, fontSize: 12, valign: "middle" });
  if (fig) picture(s, fig.file, fig.x, fig.y, fig.w, fig.ratio, "paper figure", fig.caption);
  s.addNotes(notes);
}
paperSlide(1, "Automated Repair of Programs from Large Language Models",
  "Z. Fan, X. Gao, M. Mirchev, A. Roychoudhury, S. H. Tan · ICSE 2023 · 12 " + L("strán", "pages"),
  [[L("Otázka", "Question"), L("vedia techniky automatickej opravy programov opraviť chybný kód, ktorý vygeneroval jazykový model?", "can automated program repair fix incorrect code generated by a language model?")],
   [L("Metóda", "Method"), L("chybné riešenia od Codexu z úloh LeetCode; porovnanie nástrojov TBar a Recoder s Codexom v režime úprav", "incorrect Codex solutions to LeetCode tasks; repair tools TBar and Recoder compared with Codex edit mode")],
   [L("Zistenia", "Findings"), L("vygenerovaný kód má podobné chyby ako kód od ľudí; Codex s informáciou o mieste chyby opravuje rovnako dobre alebo lepšie ako nástroje", "generated code shares common mistakes with human code; given the bug location, Codex repairs as well as or better than the tools")]],
  L("oprava kódu jazykovým modelom potrebuje informáciu o mieste chyby a overenie; u nás chybu lokalizuje a dokazuje test", "repair by a language model needs the bug location and verification; in my work a test locates and proves the bug"),
  null,
  L(`Prvý článok som čítal už minulý semester a ponechávam ho, lebo sa priamo týka automatickej opravy. Autori skúmali, či nástroje na automatickú opravu programov dokážu opraviť chybný kód od jazykového modelu Codex, konkrétne riešenia súťažných úloh z LeetCode.
Zistili, že vygenerovaný kód robí podobné chyby ako ľudia, a že keď Codex dostane informáciu, kde je chyba, opravuje rovnako dobre alebo lepšie ako klasické nástroje TBar a Recoder.
Pre moju prácu z toho plynie, že model na opravu potrebuje vedieť, kde chyba je, a opravu treba overiť. U mňa túto úlohu plní test, ktorý chybu vyvolá a po oprave prejde.`,
  `I read the first paper last semester and I keep it because it deals directly with automated repair. The authors studied whether automated program repair tools can fix incorrect code produced by the Codex language model, specifically solutions to LeetCode contest tasks.
They found that generated code makes similar mistakes to human code, and that when Codex is told where the bug is, it repairs as well as or better than the classic tools TBar and Recoder.
For my work this means the model needs to know where the bug is, and the fix has to be verified. In my tool that role is played by a test that triggers the bug and passes after the fix.`));
paperSlide(2, "Mutation-Guided LLM-based Test Generation at Meta",
  L("C. Foster, M. Harman a kol.", "C. Foster, M. Harman et al.") + " · FSE 2025 (Companion) · 12 " + L("strán", "pages"),
  [[L("Problém", "Problem"), L("generovať testy zamerané na konkrétny druh chýb (napr. súkromie), nie len na pokrytie", "generate tests aimed at one kind of fault (e.g. privacy), not just coverage")],
   [L("Metóda", "Method"), L("model vytvorí mutanty (umelé chyby) k danému problému a potom testy, ktoré ich odhalia", "the model creates mutants (simulated faults) for the concern, then tests that catch them")],
   [L("Výsledky", "Results"), L("10 795 tried, 9 095 mutantov, 571 testov; inžinieri prijali 73 % testov", "10,795 classes, 9,095 mutants, 571 tests; engineers accepted 73% of the tests")]],
  L("mutácie ako meradlo, či testy chybu naozaj zachytia", "mutants as a measure of whether tests really catch a fault"),
  { file: "ach_architektura.png", x: 5.6, y: 2.05, w: 3.9, ratio: 2088 / 963, caption: L("Architektúra ACH (prevzaté z článku)", "ACH architecture (from the paper)") },
  L(`Druhý článok je z Mety. Nástroj ACH negeneruje testy len kvôli pokrytiu, ale cielene proti jednému druhu chýb, v ich prípade proti problémom so súkromím.
Najprv jazykový model vytvorí mutanty, teda zámerne pokazené verzie kódu, ktoré zodpovedajú danému problému. Ďalší model vyradí mutanty, ktoré sa správajú rovnako ako pôvodný kód. Potom sa generujú testy, ktoré zvyšné mutanty odhalia.
Nasadili ho na 10 795 tried, vytvoril 9 095 mutantov a 571 testov, z ktorých inžinieri prijali 73 percent.
S mojou prácou to súvisí v tom, že aj ja používam mutácie zamerané na jeden druh chýb, na prerušenie, ako kontrolu, či testy chybu naozaj zachytia.`,
  `The second paper is from Meta. Their tool ACH does not generate tests just for coverage but specifically against one kind of fault; in their case, privacy issues.
First a language model creates mutants, that is deliberately broken versions of the code that match the concern. Another model filters out mutants that behave the same as the original code. Then tests are generated that catch the remaining mutants.
They applied it to 10,795 classes; it produced 9,095 mutants and 571 tests, and engineers accepted 73 percent of the tests.
It relates to my work because I also use mutants aimed at one kind of fault, interruption, to check whether the tests really catch it.`));
paperSlide(3, "Reflexion: Language Agents with Verbal Reinforcement Learning",
  "N. Shinn, F. Cassano, E. Berman, A. Gopinath, K. Narasimhan, S. Yao · NeurIPS 2023 · 19 " + L("strán", "pages"),
  [[L("Problém", "Problem"), L("agent s jazykovým modelom sa ťažko učí z pokusov a omylov bez drahého pretrénovania", "language agents struggle to learn from trial and error without expensive fine-tuning")],
   [L("Metóda", "Method"), L("po pokuse agent slovne zhodnotí spätnú väzbu, zapíše si reflexiu do pamäte a použije ju v ďalšom pokuse", "after a trial the agent reflects on the feedback in words, stores the reflection in memory and uses it next time")],
   [L("Výsledky", "Results"), L("zlepšenie na viacerých typoch úloh; na HumanEval 91 % oproti 80 % pre GPT-4", "improvements across several task types; 91% on HumanEval versus 80% for GPT-4")]],
  L("skúsenosti medzi behmi bez zmeny modelu; u nás ich schvaľuje človek", "experience across runs without changing the model; in my tool a human approves it"),
  { file: "reflexion_schema.png", x: 6.35, y: 1.95, w: 2.75, ratio: 820 / 720, caption: L("Schéma Reflexion (prevzaté z článku)", "Reflexion diagram (from the paper)") },
  L(`Tretí článok, Reflexion, je základom myšlienky skúseností v mojom systéme. Agent s jazykovým modelom sa pri ňom zlepšuje bez toho, aby sa model pretrénoval.
Po každom pokuse agent slovne zhodnotí, čo sa stalo, zapíše si túto reflexiu do pamäte a v ďalšom pokuse ju má k dispozícii. Takto sa zlepšil na viacerých typoch úloh, napríklad pri programovaní na HumanEval dosiahol 91 percent oproti 80 percentám pre GPT-4.
U mňa funguje podobný princíp medzi behmi, s jedným rozdielom: poučenia sa do pamäte nezapíšu automaticky, ale až po schválení človekom. Tak sa chránime pred tým, aby si systém zapamätal nesprávny záver.`,
  `The third paper, Reflexion, is the basis of the experience idea in my system. A language agent improves without retraining the model.
After each trial the agent reflects in words on what happened, writes this reflection into memory, and has it available in the next trial. This way it improved on several types of tasks; for example, on the HumanEval coding benchmark it reached 91 percent compared to 80 percent for GPT-4.
My tool uses a similar principle between runs, with one difference: lessons are not written to memory automatically, only after a human approves them. That protects the system from remembering a wrong conclusion.`));

// ============================================================ 13 future
const S_PLAN = L("Plán", "Plan");
sec(S_PLAN);
s = slide("TITLE_ONLY", S_PLAN, L("Plán do budúcna", "Future plan"));
[[L("Vývoj frameworku", "Development"), L("ladenie a spoľahlivosť; jednoduchšie spúšťanie na nových projektoch", "debugging and reliability; easier runs on new projects"), HEX.cyan],
 [L("Experimenty", "Experiments"), L("ďalšie behy a zber skúseností; zmerať, či skúsenosti pomáhajú", "more runs and collected experience; measure whether experience helps"), HEX.amber],
 [L("Rôzne projekty", "Different projects"), L("spúšťať nástroj na projektoch rôzneho typu s asynchrónnym kódom", "run the tool on different kinds of projects with asynchronous code"), HEX.green],
 [L("Mutácie", "Mutations"), L("doladiť mutácie zamerané na prerušenie ako kontrolu sily testov", "refine interruption-focused mutants as a check of test strength"), HEX.violet],
 [L("Overené opravy", "Verified fixes"), L("chybu dokázať testom, opraviť a poslať autorom ako pull request", "prove a bug with a test, fix it and send it to the authors as a pull request"), HEX.red],
].forEach(([h, d, col], k) => {
  const W = 2.85, G = 0.225, top = k < 3;
  const x = top ? 0.5 + k * (W + G) : 0.5 + (W + G) / 2 + (k - 3) * (W + G);
  const y = top ? 1.2 : 3.15;
  card(s, x, y, W, 1.75, "plan " + (k + 1));
  dot(s, x + 0.2, y + 0.2, col, "plan dot " + (k + 1), 0.32);
  text(s, h, { x: x + 0.62, y: y + 0.14, w: W - 0.75, h: 0.44, fontSize: 14, bold: true, valign: "middle" });
  text(s, d, { x: x + 0.2, y: y + 0.66, w: W - 0.4, h: 1.0, fontSize: 12, color: C.background2, valign: "top" });
});
s.addNotes(L(
`Čo ma čaká ďalej.
Framework budem ďalej vyvíjať: ladiť ho, zvyšovať spoľahlivosť a zjednodušiť jeho spúšťanie na nových projektoch.
Budem pokračovať v experimentoch a z nich zbierať skúsenosti a vzory testov. Chcem tiež zmerať, či skúsenosti naozaj pomáhajú, teda porovnať behy so skúsenosťami a bez nich.
Nástroj chcem spúšťať na projektoch rôzneho typu, nielen na sieťových knižniciach, ale všade, kde je asynchrónny kód.
Mutácie zamerané na prerušenie už mám, chcem ich doladiť ako kontrolu, či testy niečo znamenajú aj vtedy, keď chybu nenájdeme.
A napokon overené opravy: nájsť skutočnú chybu, dokázať ju testom, opraviť ju a ponúknuť autorom projektu ako pull request. Ak autori takúto opravu prijmú, existujúce open-source projekty budú vďaka nástroju spoľahlivejšie.`,
`What comes next.
I will keep developing the framework: debugging it, making it more reliable, and making it easier to run on new projects.
I will continue the experiments and collect experience and test patterns from them. I also want to measure whether experience really helps, by comparing runs with and without it.
I want to run the tool on different kinds of projects, not only networking libraries, but anywhere there is asynchronous code.
I already have interruption-focused mutants; I want to refine them as a check that the tests mean something even when no bug is found.
And finally, verified fixes: find a real bug, prove it with a test, fix it, and offer it to the project's authors as a pull request. If the authors accept such a fix, existing open-source projects become more reliable thanks to the tool.`));

// ============================================================ 14 thanks
s = slide("TITLE_ONLY", S_PLAN, L("Ďakujem za pozornosť", "Thank you for your attention"));
bullets(s, [
  "https://github.com/RichardMacko/diploma-thesis",
  L("Kontakt: macko77@uniba.sk", "Contact: macko77@uniba.sk"),
  "Web: http://www.st.fmph.uniba.sk/~macko77/",
], { x: 0.5, y: 1.4, w: 6.0, h: 1.8, fontSize: 16 });
s.addNotes(L("Ďakujem za pozornosť. Rád odpoviem na otázky k práci aj k prečítaným článkom.",
  "Thank you for your attention. I am happy to answer questions about the work or the papers."));

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("written", OUT);
})();
