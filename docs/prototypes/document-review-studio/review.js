'use strict';
const fixtures = [
  {name:'Professional services invoice', ref:'INV-DEMO-1042', extracted:45000, source:42500, state:'mismatch', page:2, line:'Bookkeeping and month-end reconciliation'},
  {name:'Courier receipt photo', ref:'REC-DEMO-1190', extracted:null, source:null, state:'unreadable', page:1, line:'The amount in this sample is deliberately not shown.'},
  {name:'Office supplies invoice', ref:'INV-DEMO-1045', extracted:4790, source:4790, state:'match', page:1, pdf:'./fixtures/office-supplies-invoice.pdf', pageImage:'./fixtures/office-supplies-invoice-page-1.png', line:'Printer paper and office stationery'},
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
  el('page-mark').textContent = (entry.pdf ? 'Page ' : 'Sample page ')+entry.page;
  const source = el('pdf-preview');
  const raster = el('pdf-render');
  source.hidden = !entry.pdf;
  el('facsimile-preview').hidden = Boolean(entry.pdf);
  raster.replaceChildren();
  if (entry.pdf) {
    const url = entry.pdf+'#page='+entry.page;
    el('pdf-open').setAttribute('href',url);
    const view = document.createElement('img');
    view.className = 'source-pdf';
    view.setAttribute('src',entry.pageImage);
    view.setAttribute('alt','Page '+entry.page+' of '+entry.name+', '+entry.ref+'. Source total ₹'+amount(entry.source)+'.');
    raster.append(view);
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
  el('record-count').textContent = event.currentTarget.checked ? keep.length+' of '+fixtures.length+' documents shown' : fixtures.length+' documents';
  for (const row of table.rows) row.hidden = !keep.some(item=>item.ref===row.dataset.ref);
  if (!keep.some(item=>item.ref===selected)) select(keep[0].ref, true);
  else el('review-announcement').textContent = keep.length+' records shown.';
});
select(selected);
