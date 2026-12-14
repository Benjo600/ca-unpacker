// Run against Vite with VITE_SUPABASE_URL=https://portal-fixture.invalid.
// Requires Playwright; set CHROMIUM_PATH if using a system Chromium.
const { chromium } = require(process.env.PLAYWRIGHT_DIR || 'playwright');
const assert = require('node:assert/strict');
(async () => {
const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
try {
const page = await browser.newPage();
let mode = 'fail';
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
 return route.fulfill({json:{firmName:'Fixture Firm',email:'fixture@example.invalid',plan:'starter',month:'2026-12',
 filesUsed:mode==='updated'?10:7,fileLimit:100,filesRemaining:mode==='updated'?90:93,
 paidThrough:null,lastActiveAt:null,createdAt:'2026-12-01',usageHistory:[],devices:[]}});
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
console.log('PASS: signed-in Dashboard retries initial failures, retains a labeled snapshot during refresh failures, and recovers with fresh usage');
} finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
