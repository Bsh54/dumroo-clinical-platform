// Scenes for the Dumroo Problem 3 demo.
// Light studio look: white cards, one accent color, real numbers.

const FILES = [
  { name: 'patients.csv', value: 3539, at: 'patients', numAt: '3,539', icon: 'users' },
  { name: 'conditions.csv', value: 35874, at: 'conditions', numAt: 'conditions', icon: 'activity' },
  { name: 'medications.csv', value: 371210, at: 'medications', numAt: 'medications', icon: 'pill' },
  { name: 'observations.csv', value: 1480409, at: 'observations', numAt: 'observations', icon: 'test-tube' },
];

export default {
  intro(s) {
    const { top, w, h } = s.safe;
    const u = Math.min(w, h) / 100;
    s.title('Mini Clinical Data Platform', { y: top + h * 0.16, size: u * 8.2, at: -1 });
    s.text('Problem 3  ·  Dumroo Hackathon 2026', { y: top + h * 0.26, size: u * 3.6, color: 'muted', at: 0.4 });

    const xs = s.row(4, { width: w * 0.82 });
    const y = top + h * 0.52;
    FILES.forEach((f, i) => {
      const card = s.box(f.name, {
        x: xs[i], y, w: w * 0.19, size: u * 3.6, icon: f.icon,
        at: i === 0 ? 'files' : f.at,
      });
      s.number(f.value, {
        x: xs[i], y: card.bottom + u * 5.2, size: u * 5.6,
        at: f.numAt, dur: 0.9, color: i === 3 ? 'accent' : 'ink',
      });
      s.text(['patients', 'conditions', 'medications', 'observations'][i], {
        x: xs[i], y: card.bottom + u * 10.2, size: u * 3.2, color: 'muted',
        at: f.numAt,
      });
    });
  },

  question(s) {
    const { top, w, h } = s.safe;
    const u = Math.min(w, h) / 100;
    s.title('The question', { y: top + h * 0.13, size: u * 7, at: -1 });
    s.text(
      'Patients aged 18+ at first metformin, with type 2 diabetes, and HbA1c above 5.7 on a later day.',
      { y: top + h * 0.31, size: u * 4.2, maxWidth: w * 0.78, bg: 'surface', padding: u * 3, at: 'Question' }
    );

    const cells = s.grid(2, 2, { y: top + h * 0.64, h: h * 0.42, gap: u * 3 });
    const rules = [
      { text: 'Age 18+', icon: 'user', at: 'Age' },
      { text: 'Type 2 diabetes', icon: 'activity', at: 'diagnosis' },
      { text: 'First metformin', icon: 'pill', at: 'drug' },
      { text: 'A1c > 5.7, later day', icon: 'test-tube', at: 'rule' },
    ];
    rules.forEach((r, i) => {
      s.box(r.text, {
        x: cells[i].x, y: cells[i].y, w: cells[i].w * 0.82,
        size: u * 4.2, icon: r.icon, color: 'accent', at: r.at,
      });
    });
  },

  'first-count'(s) {
    const { top, w, h } = s.safe;
    const u = Math.min(w, h) / 100;
    s.title('From 72 to 66', { y: top + h * 0.13, size: u * 7, at: -1 });
    s.text('We joined the tables and counted.', { y: top + h * 0.24, size: u * 3.6, color: 'muted', at: 'counted' });

    const xs = s.row(3, { width: w * 0.78 });
    const y = top + h * 0.48;
    const steps = [
      { value: 72, at: '72', label: 'first count', note: '>= 5.7, any day', color: 'muted' },
      { value: 70, at: 'threshold', label: 'strict threshold', note: '> 5.7, any day', color: '#c2410c' },
      { value: 66, at: '66', label: 'later day', note: '> 5.7, later day', color: 'accent' },
    ];
    steps.forEach((st, i) => {
      s.number(st.value, { x: xs[i], y, size: u * 13, at: st.at, dur: 0.7, color: st.color });
      s.text(st.label, { x: xs[i], y: y + u * 11, size: u * 4, at: st.at });
      s.text(st.note, { x: xs[i], y: y + u * 16.5, size: u * 3.2, color: 'muted', at: st.at });
    });
  },

  quality(s) {
    const { top, w, h } = s.safe;
    const u = Math.min(w, h) / 100;
    s.title('Data quality', { y: top + h * 0.13, size: u * 7, at: -1 });

    const xs = s.row(4, { width: w * 0.9 });
    const cards = [
      { text: '1,249\nduplicates', icon: 'copy', at: 'duplicates' },
      { text: '70\nstop before start', icon: 'calendar-x', at: 'dates' },
      { text: '281\neGFR no height/weight', icon: 'ruler', at: 'weight' },
      { text: '18\ncode conflicts', icon: 'triangle-alert', at: 'conflicts' },
    ];
    cards.forEach((c, i) => {
      s.box(c.text, {
        x: xs[i], y: top + h * 0.34, w: w * 0.2,
        size: u * 3.6, icon: c.icon, color: i === 3 ? 'red' : 'accent', at: c.at,
      });
    });

    s.box('Code 833036: Captopril  →  acetaminophen / hydrocodone', {
      y: top + h * 0.66, w: w * 0.78, size: u * 4.2,
      icon: 'triangle-alert', color: 'red', at: 'real',
    });
    s.text('RxNorm mismatch', { y: top + h * 0.76, size: u * 3.2, color: 'red', at: 'RxNorm' });
    s.text('rejected.log', {
      y: top + h * 0.86, size: u * 3.8, font: 'mono', color: 'muted', at: 'logged',
    });
  },

  pipeline(s) {
    const { top, w, h } = s.safe;
    const u = Math.min(w, h) / 100;
    s.title('Pipeline', { y: top + h * 0.12, size: u * 7, at: -1 });

    const xs = s.row(4, { width: w * 0.82 });
    const y = top + h * 0.3;
    const steps = [
      { id: 'ingest', text: 'Ingest', icon: 'database-arrow-down', at: '#ingest', note: 'reads 4 files\nbad rows to log' },
      { id: 'norm', text: 'Normalize', icon: 'sliders-horizontal', at: '#normalize', note: 'units, dates\ndrug names' },
      { id: 'pseudo', text: 'Pseudonymize', icon: 'shield-check', at: '#pseudo', note: 'identifiers\nshifted dates' },
      { id: 'query', text: 'Query', icon: 'search', at: '#query', note: 'rules\ncount patients' },
    ];
    steps.forEach((st, i) => {
      const card = s.box(st.text, { id: st.id, x: xs[i], y, w: w * 0.19, size: u * 3.8, icon: st.icon, at: st.at });
      s.text(st.note, { x: xs[i], y: card.bottom + u * 3.2, size: u * 3.2, color: 'muted', at: st.at, maxWidth: w * 0.2 });
      if (i) s.arrow(steps[i - 1].id, st.id, { at: st.at });
    });

    s.terminal([
      { cmd: 'python run.py --data data --out out', at: '#cmd' },
      { out: 'ANSWER = 66', at: '66' },
      { out: '14 tests passed', at: '66' },
    ], { x: s.cx, y: top + h * 0.82, w: w * 0.7, size: u * 2.9, rows: 4, title: 'terminal', at: '#cmd', cps: 32, outputDelay: 0.1 });
  },

  sensitivity(s) {
    const { top, w, h } = s.safe;
    const u = Math.min(w, h) / 100;
    s.title('Other interpretations', { y: top + h * 0.12, size: u * 7, at: -1 });

    const cells = s.grid(2, 2, { y: top + h * 0.55, h: h * 0.62, gap: u * 3 });
    const rows = [
      { label: 'Same day included', value: 70, at: 'day', color: '#c2410c' },
      { label: 'Threshold 5.7 included', value: 68, at: '5.7', color: '#c2410c' },
      { label: 'Diagnosis before metformin', value: 66, at: 'metformin', color: 'accent' },
      { label: 'No age filter', value: 66, at: 'filter', color: 'accent' },
    ];
    rows.forEach((r, i) => {
      s.text(r.label, { x: cells[i].x, y: cells[i].y - u * 7, size: u * 3.8, color: 'muted', maxWidth: cells[i].w * 0.8, at: r.at });
      s.number(r.value, { x: cells[i].x, y: cells[i].y + u * 2, size: u * 10, at: r.at, dur: 0.5, color: r.color });
    });
  },

  privacy(s) {
    const { top, w, h } = s.safe;
    const u = Math.min(w, h) / 100;
    s.title('Privacy', { y: top + h * 0.1, size: u * 7, at: -1 });

    // 66 dots: 60 grey, 6 red. The last 6 turn grey when both cells are hidden.
    const cols = 11, rows = 6;
    const gx = s.safe.left + w * 0.06, gy = top + h * 0.28;
    const dx = w * 0.045, dy = h * 0.085;
    const tHispanic = s.time('Hispanic');
    const tHide = s.time('hide');
    s.draw({
      x: gx, y: gy, at: 'Total', box: { x: w * 0.24, y: h * 0.22, w: w * 0.48, h: h * 0.5 },
    }, (ctx) => {
      for (let i = 0; i < 66; i++) {
        const c = i % cols, r = Math.floor(i / cols);
        const isRed = i >= 60 && s.t >= tHispanic && s.t < tHide;
        ctx.beginPath();
        ctx.arc(c * dx, r * dy, u * 1.15, 0, Math.PI * 2);
        ctx.fillStyle = isRed ? s.color('red') : s.color('muted');
        ctx.globalAlpha = isRed ? 1 : 0.35;
        ctx.fill();
        ctx.globalAlpha = 1;
      }
    });

    const rx = s.safe.left + w * 0.72;
    s.text('Total', { x: rx, y: top + h * 0.26, size: u * 3.4, color: 'muted', at: 'Total' });
    s.number(66, { x: rx, y: top + h * 0.34, size: u * 7.5, at: 'Total', dur: 0.6 });
    s.text('Nonhispanic', { x: rx, y: top + h * 0.46, size: u * 3.4, color: 'muted', at: 'Nonhispanic' });
    s.number(60, { x: rx, y: top + h * 0.54, size: u * 7.5, at: 'Nonhispanic', dur: 0.6 });
    s.text('Hispanic', { x: rx, y: top + h * 0.66, size: u * 3.4, color: 'muted', at: 'Hispanic' });
    s.number(6, { x: rx, y: top + h * 0.74, size: u * 7.5, at: 'Hispanic', dur: 0.6, color: 'red' });

    s.text('66 - 60 = 6', { y: top + h * 0.9, size: u * 4.6, font: 'mono', at: 'six', out: 'hide' });
    s.text('Both cells suppressed', { y: top + h * 0.9, size: u * 4.2, color: 'accent', at: 'hide', out: '#k' });
    s.text('k-anonymity: 23 classes', { y: top + h * 0.9, size: u * 4.2, color: 'accent', at: '#k' });
  },

  'bad-inputs'(s) {
    const { top, w, h } = s.safe;
    const u = Math.min(w, h) / 100;
    s.title('Bad inputs', { y: top + h * 0.12, size: u * 7, at: -1 });

    s.text('5 test cases', { y: top + h * 0.2, size: u * 3.2, color: 'muted', at: 'inputs' });

    s.list([
      { text: '58 mmol/mol  →  7.45784 %', at: '#unit', color: 'green', icon: 'check' },
      { text: '2026-02-30  →  rejected', at: 'date', color: 'red', icon: 'x' },
      { text: 'Unknown patient  →  rejected', at: 'patient', color: 'red', icon: 'x' },
      { text: 'Duplicate  →  rejected', at: 'duplicate', color: 'red', icon: 'x' },
      { text: 'Age >= 50  →  refused', at: 'filter', color: 'red', icon: 'x' },
    ], {
      x: s.safe.left + w * 0.12, y: top + h * 0.26, size: u * 4.6, width: w * 0.76, gap: u * 3.2,
    });
  },

  outro(s) {
    const { top, w, h } = s.safe;
    const u = Math.min(w, h) / 100;
    s.title('The result', { y: top + h * 0.12, size: u * 7, at: -1 });

    const xs = s.row(3, { width: w * 0.78 });
    const y = top + h * 0.38;
    s.number(1, { x: xs[0], y, size: u * 9, at: 'command', dur: 0.4 });
    s.text('command', { x: xs[0], y: y + u * 9, size: u * 3.8, color: 'muted', at: 'command' });
    s.number(14, { x: xs[1], y, size: u * 9, at: 'tests', dur: 0.4 });
    s.text('tests', { x: xs[1], y: y + u * 9, size: u * 3.8, color: 'muted', at: 'tests' });
    s.number(66, { x: xs[2], y, size: u * 13, at: 'patients', dur: 0.7, color: 'accent' });
    s.text('patients', { x: xs[2], y: y + u * 11.5, size: u * 4.2, color: 'accent', at: 'patients' });

    s.text('verified twice', { y: top + h * 0.62, size: u * 3.6, color: 'green', at: 'patients' });

    s.text('github.com/Bsh54/dumroo-clinical-platform', {
      y: top + h * 0.78, size: u * 3.6, font: 'mono', at: '#end',
    });
    s.text('docs/ONE-PAGE.pdf  ·  design, limits, AI log', {
      y: top + h * 0.86, size: u * 3.2, color: 'muted', at: '#end',
    });
  },
};
