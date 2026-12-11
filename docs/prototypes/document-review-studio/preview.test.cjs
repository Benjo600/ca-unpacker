const assert = require('node:assert/strict');
const {test} = require('node:test');
const {chromium} = require('playwright');
const {pathToFileURL} = require('node:url');
const {join} = require('node:path');
test('local review pilot renders and responds to pointer, keyboard and preferences', async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:900}});
    const errors = [];
    page.on('pageerror', error => errors.push(error));
    await page.goto(pathToFileURL(join(__dirname,'index.html')).href);
    const heading = page.locator('#finding');
    const get = async () => heading.textContent();
    assert.equal(await page.locator('#record-count').textContent(),'4 documents');
    assert.equal(await page.locator('#page-mark').textContent(),'Sample page 2');
    assert.match(await get(),/45,000\.00 vs\. source ₹42,500\.00/);
    assert.equal(await page.locator('tbody tr:visible').count(),4);
    const publisher = page.getByRole('button',{name:/Office supplies invoice/});
    await publisher.click();
    assert.match(await get(),/Matched.*4,790\.00/);
    assert.equal(await publisher.getAttribute('aria-pressed'),'true');
    assert.equal(await page.locator('#pdf-preview').isVisible(),true);
    assert.equal(await page.locator('#page-mark').textContent(),'Page 1');
    const scan = page.locator('#pdf-render img');
    await scan.evaluate(image=>image.decode());
    assert.ok(await scan.evaluate(image=>image.naturalWidth>700&&image.naturalHeight>1000));
    const scanBox = await scan.boundingBox();
    const queueBox = await page.getByRole('table').boundingBox();
    assert.ok(scanBox.x>queueBox.x+queueBox.width);
    assert.equal(await page.getByRole('link',{name:'Open original PDF'}).getAttribute('href'),'./fixtures/office-supplies-invoice.pdf#page=1');
    if (process.env.PILOT_PDF_SCREENSHOT) await page.screenshot({path:process.env.PILOT_PDF_SCREENSHOT});
    assert.equal(await page.locator('#facsimile-preview').isVisible(),false);
    const filter = page.getByRole('checkbox',{name:'Needs attention only'});
    await filter.focus();
    await page.keyboard.press('Space');
    assert.equal(await page.locator('tbody tr:visible').count(),2);
    assert.match(await get(),/^Mismatch/);
    assert.equal(await page.locator('#record-count').textContent(),'2 of 4 documents shown');
    await page.keyboard.press('Tab');
    await page.keyboard.press('Tab');
    assert.match(await page.locator(':focus').textContent(),/Courier receipt/);
    assert.equal(await page.locator(':focus').evaluate(e=>getComputedStyle(e).outlineWidth),'2px');
    await page.keyboard.press('Enter');
    assert.match(await get(),/Unreadable/);
    assert.match(await page.locator('#paper-total').textContent(),/not legible/);
    assert.equal(await page.locator('#review-announcement').textContent().then(s=>s.includes('Unreadable')),true);
    const ledger = page.locator('.ledger'), source = page.locator('.source');
    async function noOverflow(width,height){
      await page.setViewportSize({width,height});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    }
    for (const width of [1440,1280,960]) {
      await noOverflow(width,900);
      assert.ok((await source.boundingBox()).x>(await ledger.boundingBox()).x);
    }
    for (const width of [800,390,360,320]) {
      await noOverflow(width,800);
      assert.ok((await source.boundingBox()).y>(await ledger.boundingBox()).y);
    }
    await page.emulateMedia({reducedMotion:'reduce',forcedColors:'active'});
    assert.equal(await source.evaluate(e=>getComputedStyle(e).transitionDuration),'0s');
    assert.equal(await heading.evaluate(e=>getComputedStyle(e).borderLeftWidth),'1px');
    await page.emulateMedia({reducedMotion:'no-preference',forcedColors:'none'});
    await page.setViewportSize({width:1440,height:900});
    await page.reload();
    if (process.env.PILOT_SCREENSHOT) await page.screenshot({path:process.env.PILOT_SCREENSHOT});
    assert.deepEqual(errors,[]);
  } finally { await browser.close(); }
});
