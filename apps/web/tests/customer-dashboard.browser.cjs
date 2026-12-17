// Run against Vite with VITE_SUPABASE_URL=https://portal-fixture.invalid.
// Requires Playwright; set CHROMIUM_PATH if using a system Chromium.
const { chromium } = require(process.env.PLAYWRIGHT_DIR || 'playwright');
const assert = require('node:assert/strict');
(async () => {
const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
try {
const page = await browser.newPage();
let mode = 'fail';
let installer = null;
await page.route('**/*',async route=>{
const url=new URL(route.request().url());
if(url.pathname==='/src/lib/supabase.ts')
 return route.fulfill({contentType:'text/javascript',body:`
 const session={access_token:'fixture',user:{id:'fixture',email:'fixture@example.invalid'}};
 export const supabase={auth:{getSession:async()=>({data:{session}}),onAuthStateChange(cb){queueMicrotask(()=>cb('INITIAL_SESSION', session));return {data:{subscription:{unsubscribe(){}}}}}}};
 export const getRecoveryClient=()=>supabase;
 export const getRecoveryAccountId=()=>null;
 export const subscribeToRecovery=()=>()=>{};
 `});
if(url.pathname==='/src/lib/account.ts') return route.fulfill({contentType:'text/javascript',body:`
 export async function fetchAccountSnapshot() {
   const r=await fetch('/mock-account');
   if(!r.ok) throw new Error('Fixture unavailable');
   return r.json();
 }
 `});
if(url.pathname==='/mock-account') {
 if(mode==='fail') return route.fulfill({status:503,json:{}});
 return route.fulfill({json:{firmName:'Fixture Firm',email:'fixture@example.invalid',plan:mode==='unlimited'?'pro':mode==='suspended'?'suspended':'starter',month:'2026-12',
 filesUsed:mode==='updated'?10:7,fileLimit:mode==='unlimited'?null:mode==='suspended'?0:100,filesRemaining:mode==='unlimited'?null:mode==='suspended'?0:mode==='updated'?90:93,
 paidThrough:null,lastActiveAt:null,createdAt:'2026-12-01',usageHistory:[],devices:[]}});
}
if(url.hostname==='portal-fixture.invalid' && url.pathname==='/functions/v1/latest-release') {
 return route.fulfill({json:{release:installer},headers:{'access-control-allow-origin':'*'}});
}
if(url.hostname==='portal-fixture.invalid') return route.fulfill({status:404,json:{}});
if(url.hostname!=='127.0.0.1') return route.abort();
return route.continue();
});
await page.goto(process.env.PORTAL_URL || 'http://127.0.0.1:4182/app');
const retry = page.getByRole('button',{name:'Retry account refresh'});
await page.getByText('Fixture unavailable',{exact:true}).waitFor({timeout:10000});
mode='ok';
await retry.click();
const firm = page.getByRole('heading',{name:'Fixture Firm'});
await firm.waitFor();
await page.getByText('93 of 100 remaining',{exact:true}).waitFor();
mode='fail';
await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
await page.getByText('Could not refresh your account. Showing the last loaded information.',{exact:true}).waitFor({timeout:10000});
assert.equal(await firm.isVisible(),true);
assert.equal(await page.getByText('93 of 100 remaining',{exact:true}).isVisible(),true);
mode='updated';
await retry.click();
await page.getByText('90 of 100 remaining',{exact:true}).waitFor();
assert.equal(await retry.count(),0);
const meter = page.getByRole('meter',{name:'Monthly file allowance used'});
assert.equal(await meter.getAttribute('aria-valuenow'),'10');
mode='unlimited';
await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
await page.getByText('Unlimited this month',{exact:true}).waitFor();
assert.equal(await meter.count(),0);
mode='suspended';
await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
await page.getByText('Ingest is blocked',{exact:true}).waitFor();
assert.equal(await meter.count(),0);
const download = page.getByRole('link',{name:'Download Windows installer'});
const unavailable = page.getByText('No Windows installer is available for download yet.',{exact:true});
await unavailable.waitFor();
assert.equal(await download.count(),0);
installer={version:'1.2.3',title:'Test installer',release_notes:'',installer_url:'https://github.com/example/example/releases/download/v1.2.3/setup.exe',installer_sha256:'a'.repeat(64),installer_size:100};
await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
await download.waitFor();
assert.equal(await unavailable.count(),0);
installer=null;
await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
await unavailable.waitFor();
assert.equal(await download.count(),0);
console.log('PASS: Windows download availability is visible; an approved link appears and disappears on refresh');
console.log('PASS: signed-in Dashboard retries initial failures, retains a labeled snapshot during refresh failures, and recovers with fresh usage');
} finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
