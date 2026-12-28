// Run from repository root. Uses the public FastAPI process, never the evaluation API.
const {chromium}=require("playwright");
const {spawn}=require("node:child_process");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const dir=path.resolve("reports/website-observability");
fs.mkdirSync(dir,{recursive:true});
const python=process.env.PYTHON || (process.platform==="win32"?".venv/Scripts/python.exe":"python");
const port=Number(process.env.PUBLIC_TEST_PORT || 8856);
const live=process.argv.includes("--live");
const url=live?"https://masguardeval.onrender.com":"http://127.0.0.1:"+port;
const api=live?null:spawn(python,["-B","-m","uvicorn","masguardeval.official_site:app","--host","127.0.0.1","--port",String(port),"--no-access-log"],{windowsHide:true,env:{...process.env,PYTHONPATH:path.resolve('backend')},stdio:"inherit"});
const errors=[];
async function run(browser,w,h){
 const page=await browser.newPage({viewport:{width:w,height:h},isMobile:w<720,hasTouch:w<720,reducedMotion:"reduce"});
 page.setDefaultTimeout(live?30000:7000);
 page.on("pageerror",e=>errors.push(e.message));
 page.on("console",m=>{if(m.type()==="error")errors.push(m.text())});
 page.on("response",r=>{if(r.status()>=400)errors.push(r.status()+" "+r.url())});
 const visit=async (route,name)=>{
  await page.goto(url+route);
  if(route==="/" || route==="/method/")await page.waitForSelector(".path");
  await page.evaluate(()=>document.fonts.ready);
  const width=await page.evaluate(()=>document.documentElement.scrollWidth);
  if(width>w)errors.push(route+" width "+width+" > "+w);
  if(name)await page.screenshot({path:path.join(dir,name+"-"+w+".png"),fullPage:true});
 };
 await visit("/","home");
 await page.screenshot({path:path.join(dir,"hero-"+w+".png")});
 const press=async sel=> w<720?page.locator(sel).tap():page.locator(sel).click();
 await page.focus("[data-key=guard]");
 await page.keyboard.press("Enter");
 assert.equal(await page.locator("[data-key=guard]").getAttribute("aria-pressed"),"true");
 await press("[data-key=primary]");
 const connector=await page.locator(".steps button").first().evaluate(b=>getComputedStyle(b,"::after").content);
 assert.equal(connector, JSON.stringify(w<930?"\u2193":"\u2192"));
 await press(".path-1");
 assert.match(await page.locator(".finding").innerText(),/1 fallback/);
 await press("[data-key=guard]");
 await press(".path-0");
 assert.match(await page.locator(".finding").innerText(),/2 blocked/);
 await press("[data-key=primary]");
 await page.selectOption("#experiment select","1");
 assert.match(await page.locator(".finding").innerText(),/Both paths passed/);
 await page.selectOption("#experiment select","2");
 await press("[data-key=fallback]");
 assert.match(await page.locator(".finding").innerText(),/fallback was necessary/);
 await page.selectOption("#experiment select","3");
 await press("[data-key=primary]");
 assert.match(await page.locator(".finding").innerText(),/rescued/);
 await press("a[href='#traces']");
 assert.ok(page.url().endsWith("#traces"));
 await press("[aria-label='Next step']");
 assert.match(await page.locator(".reading").innerText(),/2 \/ 5/);
 await press("[aria-label='Previous step']");
 await press("[aria-label='Play trace']");
 await page.waitForSelector(".steps button:nth-child(2)[aria-pressed=true]");
 await press("[aria-label='Pause trace']");
 await press(".steps button:last-child");
 assert.equal(await page.locator("[aria-label='Next step']").isDisabled(),true);
 await press("[data-mode=clean]");
 assert.match(await page.locator(".run-info").innerText(),/failed/);
 const data=await (await page.request.get(url+"/traces.json")).json();
 for(const [i,task] of data.tasks.entries()){
  await page.selectOption("#replay select",String(i));
  for(const mode of ["clean","interrupt"]){
   await page.locator("[data-mode="+mode+"]").click();
   assert.deepEqual(await page.locator(".steps code").allTextContents(),task[mode].steps.map(s=>s.tool));
   assert.ok((await page.locator(".run-info").innerText()).startsWith("Native grader "+(task[mode].passed?"passed":"failed")));
  }
 }
 if(w<720){
  await press(".menu-toggle");
  await page.keyboard.press("Escape");
  assert.equal(await page.locator(".menu-toggle").getAttribute("aria-expanded"),"false");
 }
 for(const route of ["docs","tutorials","examples","method","docs/quickstart"]){
  await visit("/"+route+"/",route.replace("/","-"));
  if(route==="docs"){
   const links=await page.locator(".doc-catalog a").evaluateAll(nodes=>nodes.map(n=>n.pathname));
   assert.equal(links.length,27);
   await page.fill("input[type=search]","metrics");
   await page.locator('.matches a[href^="/docs/metrics/"]').waitFor();
   await page.fill("input[type=search]","no such guide");
   await page.locator(".matches").filter({hasText:/No matching/}).waitFor();
   for(const query of ["score_trace","attribution","CPI","approval","trace-report","credit","recovery","LangGraph","OpenTelemetry"]) {
    await page.fill("input[type=search]",query);
    await page.locator(".matches a").first().waitFor();
   }
   await page.keyboard.press("Escape");
   for(const link of [...links, "/docs/stable/", "/docs/stable/cli/", "/docs/stable/reference/"])await visit(link);
   await visit("/docs/quickstart/");
   if(w < 850) {
    await press(".browse");
    await page.locator(".guide-sidebar nav.shown").waitFor();
   }
   for(const name of ["Linux","macOS","Windows"]){
    await page.getByRole("button",{name,exact:true}).click();
    assert.equal(await page.locator(".install [data-platform]:visible").getAttribute("data-platform"),name);
   }
   await page.keyboard.press("Control+k");
   assert.ok(await page.locator("input[type=search]").evaluate(el=>el===document.activeElement));
   await page.keyboard.type("attribution");
   await page.locator('.matches a[href^="/docs/attribution/"]').first().waitFor();
   await page.keyboard.press("ArrowDown");
   await page.keyboard.press("Enter");
   await page.waitForURL("**/docs/attribution/**");
   await page.locator("#experiment .path").first().waitFor();
   await page.locator("#experiment [data-key=guard]").click();
   await page.locator("#replay [data-mode=interrupt]").click();
   assert.equal(await page.locator("#replay [data-mode=interrupt]").getAttribute("aria-pressed"),"true");
   const version=fs.readFileSync("backend/pyproject.toml","utf8").match(/^version\s*=\s*"([^"]+)"/m)[1];
   await page.getByRole("link",{name:"Stable "+version,exact:true}).click();
   await page.waitForURL("**/docs/stable/");
   assert.ok((await page.locator(".install").textContent()).includes("masguardeval=="+version));
   await page.fill("input[type=search]","first evaluation");
   const result=page.locator('.matches a[href^="/docs/stable/"]').first();
   assert.ok((await result.innerText()).startsWith(version+" · "));
   await visit("/docs/sdk/");
   assert.ok((await page.locator(".guide-body").innerText()).includes("masguardeval=="+version));
  }
  if(route==="tutorials"){
   await press(".copy >> nth=0");
   await page.locator(".copy").first().filter({hasText:/Copied|Selected/}).waitFor();
  }
 }
 console.log(w,"public routes, guides, paired traces and interactions checked");
 await page.close();
}
(async()=>{
 let browser;
 try{
  for(let i=0;i<55;i++){
   if(api && api.exitCode!=null)throw Error("server startup failed");
   try{if((await fetch(url+"/health")).ok)break}catch{}
   await new Promise(resolve=>setTimeout(resolve,300));
  }
  browser=await chromium.launch({channel:process.env.CI ? undefined : "chrome",headless:true,args:["--disable-gpu"]});
  for(const [w,h] of [[1440,900],[390,844]])await run(browser,w,h);
  const p=await browser.newPage({viewport:{width:320,height:760}});
  await p.route("**/traces.json",route=>route.fulfill({status:200,json:{cases:[],tasks:[]}}));
  await p.goto(url);
  await p.waitForSelector("#experiment .unavailable");
  await p.unroute("**/traces.json");
  await p.click("#experiment .unavailable button");
  await p.waitForSelector(".path");
  await p.evaluate(()=>document.fonts.ready);
  assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),320);
  for(const width of [320,768,1024,1280]){
   await p.setViewportSize({width,height:870});
   for(const route of ["/","/docs/","/tutorials/","/examples/","/method/","/docs/attribution/","/docs/reference/","/docs/stable/"]){
    await p.goto(url+route);
    await p.evaluate(()=>document.fonts.ready);
    if(route==="/" || route==="/method/")await p.waitForSelector(".path");
    assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width,route+" @ "+width);
   }
  }
  const plain=await browser.newPage({javaScriptEnabled:false});
  await plain.goto(url);
  assert.ok(await plain.locator("noscript a").first().isVisible());
  await plain.locator("noscript a").first().click();
  await plain.waitForSelector(".guide-body");
  await plain.close();
  assert.deepEqual(errors,[]);
  console.log("Empty data and retry passed. No uncaught errors, HTTP failures or page overflow.");
 }finally{if(browser)await browser.close();api?.kill()}
})().catch(e=>{console.error(e,errors);process.exitCode=1});
