const { chromium } = require('@playwright/test');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../..');
(async () => {
 const browser = await chromium.launch({channel:'msedge',headless:true});
 const context = await browser.newContext({viewport:{width:1440,height:1000}});
 const token = fs.readFileSync(path.join(root,'.venv/audit-reviewer-token'),'utf8');
 await context.addInitScript(token => {
   localStorage.setItem('relay_staff_token', token);
   localStorage.setItem('relay_staff_role', 'ADMIN');
 }, token);
 const page = await context.newPage();
 const errors=[]; const results=[]; const pages=[];
 page.on('pageerror', e=>errors.push(e.message.slice(0,250)));
 const url=process.env.AUDIT_UI_URL || 'http://127.0.0.1:5174';
 const out=path.join(root,'docs/screenshots'); fs.mkdirSync(out,{recursive:true});
 await page.goto(url+'/simulator');
 for(const label of ['1. Hot Lead','2. Warm Lead','3. Cold Lead','4. Prompt Injection','7. Human Request','8. Multilingual (Tanglish)','9. Missing Info','10. Opt-Out','6. Duplicate Lead']) {
   await page.getByRole('button',{name:label,exact:true}).click();
   const responsePromise=page.waitForResponse(r=>r.url().includes('/webhooks/')&&r.request().method()==='POST');
   await page.getByRole('button',{name:'Run AI Qualification',exact:true}).click();
   const response=await responsePromise;
   const data=await response.json();
   results.push({label,http:response.status(),lead_id:data.lead_id,score:data.score,points:data.points,status:data.status,duplicate:data.duplicate,workflow_id:data.workflow_id});
   await page.getByRole('button',{name:'Open CRM Record'}).waitFor();
 }
 const hot=results[0], warm=results[1], cold=results[2], risk=results[3];
 if (hot.score !== 'Hot' || warm.status !== 'Followed up' || cold.status !== 'Parked' ||
     risk.status !== 'Review' || results[7].status !== 'Opted out' ||
     results[8].lead_id !== hot.lead_id || results[8].duplicate !== 'matched') {
   throw new Error('Unexpected simulator outcomes.');
 }
 await page.goto(url+'/simulator');
 await page.locator('input[name="email"]').fill('browser-booking@example.test');
 await page.locator('textarea[name="message"]').fill('Need a website in 20 days. Confirmed budget INR 100000.');
 const bookingLeadResponse=page.waitForResponse(r=>r.url().endsWith('/webhooks/website')&&r.request().method()==='POST');
 await page.getByRole('button',{name:'Run AI Qualification',exact:true}).click();
 const bookingLead=await (await bookingLeadResponse).json();
 if (bookingLead.status !== 'Invited') throw new Error('Booking lead was not invited.');
 await page.getByRole('button',{name:'Open CRM Record'}).click();
 await page.getByRole('button',{name:'View Conversation'}).click();
 const slot=new Date(Date.now()+2*86400000);
 while ([0,6].includes(slot.getUTCDay())) slot.setUTCDate(slot.getUTCDate()+1);
 await page.getByPlaceholder(/Simulate customer reply/).fill(slot.toISOString().slice(0,10)+' 15:00 IST');
 const bookingResponse=page.waitForResponse(r=>r.url().endsWith('/reply')&&r.request().method()==='POST');
 await page.getByRole('button',{name:'Send',exact:true}).click();
 const booking=(await (await bookingResponse).json()).booking;
 if (booking?.status !== 'SIMULATED_CONFIRMED' || booking.meeting_url) throw new Error('Expected a simulated booking without an external URL.');
 for(const [name,route] of [
 ['01-overview','/'],['02-lead-inbox','/leads'],['03-lead-simulator','/simulator'],
 ['04-hot-lead','/leads/'+bookingLead.lead_id],['05-warm-lead','/leads/'+warm.lead_id],
 ['06-cold-lead','/leads/'+cold.lead_id],['07-ai-workflow','/workflow?id='+hot.workflow_id],
 ['08-human-review','/human-review'],['09-meeting-booking','/meetings'],
 ['10-evaluation-dashboard','/evaluation'],['11-confusion-matrix','/evaluation'],
 ['12-guardrail-detection','/leads/'+risk.lead_id],['14-analytics','/analytics']]) {
  const response=await page.goto(url+route);
  await page.getByRole('heading',{level:1}).first().waitFor();
  await page.getByText('Backend Connected',{exact:true}).waitFor();
  if (name==='09-meeting-booking') await page.getByText('SIMULATED_CONFIRMED',{exact:true}).first().waitFor();
  if(name==='11-confusion-matrix') await page.getByRole('heading',{name:/Confusion Matrix/}).scrollIntoViewIfNeeded();
  await page.waitForTimeout(600);
  const body=await page.locator('body').innerText();
  pages.push({route,status:response.status(),hasApp:body.includes('Relay'),hasError:/Network Error|Request failed with status code|Something went wrong/.test(body)});
  await page.screenshot({path:path.join(out,name+'.png'),fullPage:false,animations:'disabled'});
 }
 await page.setViewportSize({width:390,height:844});
 await page.goto(url+'/');
 await page.getByRole('heading',{name:'Overview',exact:true}).waitFor();
 const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth);
 await page.screenshot({path:path.join(out,'13-mobile-overview.png'),animations:'disabled'});
 const report={timestamp:new Date().toISOString(),browser:'Microsoft Edge / Playwright',viewport:'1440x1000',results,pages,errors,booking:{leadId:bookingLead.lead_id,status:booking.status,externalLink:Boolean(booking.meeting_url)},mobile:{width:390,height:844,horizontalOverflow:overflow}};
 fs.writeFileSync(path.join(root,'docs/browser_verification.json'),JSON.stringify(report,null,2));
 console.log(JSON.stringify(report,null,2));
 await browser.close();
 if(errors.length || pages.some(p=>p.hasError||!p.hasApp) || results.some(r=>r.http!==200)) process.exitCode=1;
})().catch(e=>{console.error(e.message);process.exitCode=1;});

