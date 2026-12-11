const assert = require('node:assert/strict');
const {test} = require('node:test');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {runInNewContext} = require('node:vm');
const load = name => readFileSync(join(__dirname,name),'utf8');
function demo() {
  const html = load('index.html');
  function node(){
    const classes = new Set(), attributes = new Map();
    return {children:[], rows:[], dataset:{}, handlers:{}, hidden:false,
      replaceChildren(){this.children=[]},append(n){this.children.push(n)}, insertRow(){const row=node();this.rows.push(row);return row},
      insertCell(){const cell=node();this.append(cell);return cell},
      setAttribute(key,value){attributes.set(key,value)},getAttribute(key){return attributes.get(key)},
      querySelector(){return this.children[0].children[0]},classList:{toggle:(key,on)=>on?classes.add(key):classes.delete(key)},
      addEventListener(kind,handler){this.handlers[kind]=handler}};
  }
  const all = Object.fromEntries(Array.from(html.matchAll(/\bid="([^"]+)"/g), ([,id])=>[id,node()]));
  runInNewContext(load('review.js'),{document:{getElementById:id=>all[id],createElement:node}});
  return all;
}
test('extract and source mismatch show both distinct amounts and labels the illustrative page',()=>{
  const all=demo();
  assert.equal(all.rows.rows.length,4);
  assert.match(all.finding.textContent,/45,000\.00 vs\. source ₹42,500\.00/);
  assert.equal(all['page-mark'].textContent,'Sample page 2');
  assert.equal(all.rows.rows[0].querySelector().getAttribute('aria-pressed'),'true');
});
test('native button handlers render unreadable detail without assuming an amount',()=>{
  const all=demo(),row=all.rows.rows[1],btn=row.querySelector();
  assert.equal(btn.type,'button');
  btn.handlers.click();
  assert.equal(btn.getAttribute('aria-pressed'),'true');
  assert.equal(all.rows.rows[0].querySelector().getAttribute('aria-pressed'),'false');
  assert.equal(row.children[1].getAttribute('aria-label'),'Amount not available');
  assert.match(all['paper-total'].textContent,/not legible/);
  assert.match(all['review-announcement'].textContent,/Unreadable/);
});
test('attention filter finds the two exceptions and switches an out-of-view selection',()=>{
  const all=demo();
  all.rows.rows[2].querySelector().handlers.click();
  assert.match(all.finding.textContent,/Matched/);
  all.attention.handlers.change({currentTarget:{checked:true}});
  assert.deepEqual(all.rows.rows.map(row=>row.hidden),[false,false,true,true]);
  assert.equal(all['record-count'].textContent,'2 of 4 documents shown');
  assert.match(all.finding.textContent,/Mismatch/);
  all.attention.handlers.change({currentTarget:{checked:false}});
  assert.ok(all.rows.rows.every(row=>!row.hidden));
  assert.equal(all['record-count'].textContent,'4 documents');
});
test('preview sources are offline and accessibility settings are present',()=>{
  const html=load('index.html'),css=load('studio.css');
  assert.doesNotMatch(html,/https?:/);
  assert.match(html,/<script src="\.\/review\.js" defer>/);
  assert.match(html,/role="status"/);
  assert.match(css,/prefers-reduced-motion:reduce/);
  assert.match(css,/forced-colors:active/);
  assert.match(css,/:focus-visible\{outline:2px/);
});

test('office supplies row opens its original fixture PDF on page 1; other rows remain facsimiles',()=>{
  const all=demo();
  assert.equal(all['pdf-preview'].hidden,true);
  assert.equal(all['facsimile-preview'].hidden,false);
  all.rows.rows[2].querySelector().handlers.click();
  assert.equal(all['pdf-preview'].hidden,false);
  assert.equal(all['facsimile-preview'].hidden,true);
  const raster=all['pdf-render'].children[0];
  assert.equal(raster.getAttribute('src'),'./fixtures/office-supplies-invoice-page-1.png');
  assert.match(raster.getAttribute('alt'),/Page 1.*INV-DEMO-1045.*4,790/);
  assert.equal(all['pdf-open'].getAttribute('href'),'./fixtures/office-supplies-invoice.pdf#page=1');
  assert.equal(readFileSync(join(__dirname,'fixtures/office-supplies-invoice-page-1.png')).subarray(1,4).toString(),'PNG');
  assert.match(all.finding.textContent,/4,790\.00/);
  assert.match(load('fixtures/office-supplies-invoice.pdf'),/^%PDF-/);
  all.rows.rows[1].querySelector().handlers.click();
  assert.equal(all['pdf-render'].children.length,0);
  assert.equal(all['pdf-preview'].hidden,true);
  assert.equal(all['facsimile-preview'].hidden,false);
});
