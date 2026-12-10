'use strict';
const fixtures = [
  {name:'Professional services invoice', ref:'INV-DEMO-1042', extracted:45000, source:42500, state:'mismatch', page:2, line:'Bookkeeping and month-end reconciliation'},
  {name:'Courier receipt photo', ref:'REC-DEMO-1190', extracted:null, source:null, state:'unreadable', page:1, line:'The amount in this sample is deliberately not shown.'},
  {name:'Office supplies invoice', ref:'INV-DEMO-1045', extracted:4790, source:4790, state:'match', page:1, pdf:'./fixtures/office-supplies-invoice.pdf', line:'Printer paper and office stationery'},
  {name:'Utility bill', ref:'BILL-DEMO-2011', extracted:6820, source:6820, state:'match', page:1, line:'Workplace electricity and meter charges'}
];
const format = new Intl.NumberFormat('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
const amount = n => n === null ? '—' : format.format(n);
const labels = {match:'Matched',mismatch:'Mismatch',unreadable:'Unreadable'};
const el = id => document.getElementById(id);
const table = el('rows');
let selected = fixtures[0].ref;
for (const entry of fixtures) {
  const row = table.insertRow();
  row.dataset.ref = entry.ref;
  const button = document.createElement('button');
  button.className = 'row-button';
  button.type = 'button';
  button.textContent = entry.name;
  const ref = document.createElement('span');
  ref.className = 'ref';
  ref.textContent = entry.ref;
  button.append(ref);
  row.insertCell().append(button);
  const value = row.insertCell();
  value.className = 'money';
  value.textContent = amount(entry.extracted);
  if (entry.extracted === null) value.setAttribute('aria-label','Amount not available');
  const pill = document.createElement('span');
  pill.className = 'pill '+entry.state;
  pill.textContent = labels[entry.state];
  row.insertCell().append(pill);
  button.addEventListener('click', () => select(entry.ref, true));
}
function select(ref, announce = false) {
  const entry = fixtures.find(item => item.ref === ref);
  selected = ref;
  for (const row of table.rows) {
    row.classList.toggle('active',row.dataset.ref===ref);
    row.querySelector('button').setAttribute('aria-pressed',String(row.dataset.ref===ref));
  }
  el('page-mark').textContent = 'Page '+entry.page;
  const source = el('pdf-preview');
  const embed = el('pdf-embed');
  source.hidden = !entry.pdf;
  el('facsimile-preview').hidden = Boolean(entry.pdf);
  embed.replaceChildren();
  if (entry.pdf) {
    const url = entry.pdf+'#page='+entry.page;
    el('pdf-open').setAttribute('href',url);
    const view = document.createElement('object');
    view.className = 'source-pdf';
    view.setAttribute('type','application/pdf');
    view.setAttribute('aria-label','Fictional source PDF: '+entry.name+', page '+entry.page);
    view.setAttribute('data',url);
    const fallback = document.createElement('p');
    fallback.textContent = 'Inline PDF preview is unavailable in this browser. Use Open source PDF above.';
    view.append(fallback);
    embed.append(view);
  }
  el('paper-title').textContent = entry.name;
  el('paper-ref').textContent = entry.ref+' · Aster & Finch';
  el('paper-line').textContent = entry.line;
  el('paper-total').textContent = entry.source === null ? 'Total not legible' : 'Source total  ₹'+amount(entry.source);
  const finding = el('finding');
  finding.className = 'finding '+entry.state;
  if (entry.state === 'mismatch') finding.textContent = 'Mismatch: extraction ₹'+amount(entry.extracted)+' vs. source ₹'+amount(entry.source)+'. Check the source before approving.';
  if (entry.state === 'unreadable') finding.textContent = 'Unreadable: the sample amount cannot be verified. Ask for a clearer copy; no amount assumed.';
  if (entry.state === 'match') finding.textContent = 'Matched: source and extracted totals are both ₹'+amount(entry.source)+'.';
  if (announce) el('review-announcement').textContent = entry.name+'. '+finding.textContent;
}
el('attention').addEventListener('change', event => {
  const keep = fixtures.filter(item=>!event.currentTarget.checked||item.state!=='match');
  for (const row of table.rows) row.hidden = !keep.some(item=>item.ref===row.dataset.ref);
  if (!keep.some(item=>item.ref===selected)) select(keep[0].ref, true);
  else el('review-announcement').textContent = keep.length+' records shown.';
});
select(selected);
