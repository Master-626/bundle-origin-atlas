/**
 * Run a real browser against a FRESH local demo (see scripts/browser.md).
 * Every state change is made via visible controls, never mocked requests.
 */
const {chromium}=require('playwright-core'),fs=require('fs'),path=require('path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const [url,out,fixtureDir]=process.argv.slice(2);
if(!url||!out||!fixtureDir)throw Error('Usage: node scripts/browser.cjs LOCAL_URL FRESH_EVIDENCE_DIR DEMO_FIXTURES_DIR');
if(!['127.0.0.1','localhost','[::1]'].includes(new URL(url).hostname))throw Error('Use a loopback demo server.');
const origin=new URL(url).origin,record=process.env.RECORD_VIDEO==='1',viewport={width:1440,height:900};
const files={old:path.join(fixtureDir,'old.jar'),fixed:path.join(fixtureDir,'corrected.jar'),contract:path.join(fixtureDir,'contract.json')};
for(const f of Object.values(files))if(!fs.existsSync(f))throw Error('Missing demo fixture: '+f);
fs.mkdirSync(out,{recursive:true});if(fs.existsSync(path.join(out,'e2e.json')))throw Error('Use a fresh evidence directory.');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
(async()=>{const browser=await chromium.launch(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{});
const context=await browser.newContext({viewport,deviceScaleFactor:1,reducedMotion:'reduce',...(record?{recordVideo:{dir:out,size:viewport}}:{})});
let p;const t0=performance.now()/1000,scenes=[],shots=[],exceptions=[],external=[];
const time=()=>+(performance.now()/1000-t0).toFixed(3);
try{
 p=await context.newPage();p.setDefaultTimeout(6500);p.on('pageerror',e=>exceptions.push(e.message));p.on('request',r=>{if(new URL(r.url()).origin!==origin)external.push(r.url());});
 const q=s=>p.locator(s),hold=t=>p.waitForTimeout(record?Math.round(t*1.60):120),see=async t=>{await p.getByText(t,{exact:false}).first().waitFor();};
 const scene=(title,caption)=>{scenes.push({start:scenes.length?time():0,title,caption});console.log(title);};
 const click=async s=>{await (typeof s==='string'?q(s):s).click();await hold(720);};
 const snap=async name=>{await hold(1250);await p.screenshot({path:path.join(out,name+'.png')});shots.push({name,at:time(),text:await q('body').innerText()});};
 const route=async(request,host,key)=>{await q('#family').selectOption('com.quayside.Messages');await q('#request').selectOption(request);await q('#host').selectOption(host);await q('#key').selectOption(key);};
 scene('Open the release atlas','Compare two original data-only JARs against a contract for com.quayside.Messages.');
 await p.goto(url,{waitUntil:'networkidle'});await q('#tab-atlas').waitFor();await hold(1500);
 scene('Trace a regional override','The fr-CA bundle is still selected, but its departure key vanished. The new value comes from the French parent.');
 await route('fr-CA','fr','departure');await see('Monter à bord');await see('Embarquer');await hold(1200);await snap('route');
 scene('Change the requested locale','With an en-US request and a French host default, the removed English bundle allows the host fallback to supply the new value.');
 await route('en-US','fr','departure');await see('Board the ferry');await see('Embarquer');await click(q('#trace summary'));await snap('host');
 scene('Inspect a filename mismatch','On a root-default host, a case change in the Chinese bundle name leaves the candidate using the root text for departure.');
 await route('zh-CN','root','departure');await see('现在登船');await see('Board now');await snap('case');
 scene('Find a same-value source change','The caption still reads “Transit”. Compare its supplying file before approving that change.');
 await route('fr-CA','fr','same.caption');await see('Transit');await hold(1600);await click('#tab-gate');
 const finding=q('.finding[data-key="same.caption"][data-request="fr-CA"][data-kind="origin_changed"]').first();
 await click(finding);await q('#reason').fill('Reviewed the identical caption; regional ownership change is documented.');await snap('gate');
 scene('Acknowledge without repairing','Save the reason, then reload the audit. An acknowledgement records a review; it does not restore the missing resource.');
 await click('#ack');await hold(1200);await p.reload({waitUntil:'networkidle'});await click('#tab-gate');await click(finding);await q('#reopen').waitFor();await hold(1300);
 await q('#export-name').fill('reviewed-regression');await click('#export');await q('#download-proof').waitFor();
 const [openDl]=await Promise.all([p.waitForEvent('download'),q('#download-proof').click()]);const openBytes=fs.readFileSync(await openDl.path()),openProof=JSON.parse(openBytes.toString('utf8'));
 assert.equal(openProof.gate.status,'blocked');assert.equal(openProof.gate.acknowledged,1);assert(openProof.gate.open>0);
 assert(Object.values(openProof.acknowledgements).includes('Reviewed the identical caption; regional ownership change is documented.'));
 scene('Compare a corrected candidate','Start a separate comparison with the original baseline, corrected candidate and unchanged contract.');
 await click('#new-audit');await q('#jar-old').setInputFiles(files.old);await q('#jar-new').setInputFiles(files.fixed);await q('#contract-file').setInputFiles(files.contract);
 await hold(1300);await click('#compare-files');await q('#request').waitFor();await route('fr-CA','fr','departure');await see('Monter à bord');await hold(1500);
 scene('Verify the new release gate','Read the independent audit for the corrected JAR and export its evidence. The original review remains in the audit history.');
 await click('#tab-gate');await q('#export-name').fill('rechecked-release');await click('#export');await q('#download-proof').waitFor();
 const [dl]=await Promise.all([p.waitForEvent('download'),q('#download-proof').click()]);const blob=fs.readFileSync(await dl.path()),report=JSON.parse(blob.toString('utf8'));
 await snap('recheck');await hold(1600);
 assert.equal(exceptions.length,0,'Browser exception');assert.equal(external.length,0,'Unexpected off-origin request');
 assert.equal(report.inputs_sha256.old,sha(fs.readFileSync(files.old)),'The proof names a different baseline.');
 assert.equal(report.inputs_sha256.new,sha(fs.readFileSync(files.fixed)),'The corrected candidate is not the one exported.');assert.equal(report.gate.status,'pass');assert.equal(report.gate.open,0);
 assert.equal(report.gate.acknowledged,0,'The new audit inherited decisions.');
 fs.writeFileSync(path.join(out,'chapters.json'),JSON.stringify({scenes,end:time()},null,2));
 fs.writeFileSync(path.join(out,'e2e.json'),JSON.stringify({result:'passed',browser:browser.version(),viewport,shots,exceptions,external,blockedReceipt:{sha256:sha(openBytes),gate:openProof.gate,audit:openProof.audit_id},receipt:{file:dl.suggestedFilename(),sha256:sha(blob),size:blob.length,report}},null,2));
 console.log('PASS: real routes, acknowledged finding, fresh corrected audit and downloaded proof.');
}catch(e){if(p){await p.screenshot({path:path.join(out,'failure.png')}).catch(()=>{});fs.writeFileSync(path.join(out,'failure.txt'),await p.locator('body').innerText().catch(()=>''));}throw e;}
finally{await context.close();if(record&&p)console.log('Raw video:',await p.video().path());await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});




