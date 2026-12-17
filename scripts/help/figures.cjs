// Requires Node.js 20+ and Playwright (or playwright-core with Edge/Chrome installed).
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright-core');
const [port, output] = process.argv.slice(2);
const origin = 'http://127.0.0.1:'+Number(port);
const workspace = origin+'/workspace?project_id=lantern-atlas';
const figures = [];
async function main() {
  const installed = [process.env.ITALUS_HELP_BROWSER,
    path.join(process.env['ProgramFiles(x86)']||'', 'Microsoft/Edge/Application/msedge.exe'),
    path.join(process.env.ProgramFiles||'', 'Google/Chrome/Application/chrome.exe'),
    chromium.executablePath()].find(p=>p && fs.existsSync(p));
  const browser=await chromium.launch({headless:true,executablePath:installed});
  try {
    const ctx=await browser.newContext({viewport:{width:1440,height:900},deviceScaleFactor:2,locale:'en-US',timezoneId:'UTC',reducedMotion:'reduce'});
    await ctx.route('**/*',r=>r.request().url().startsWith(origin+'/')?r.continue():r.abort());
    await ctx.route('**/workspace/bootstrap',async r=>{
      const response=await r.fetch();const data=await response.json();
      await r.fulfill({response,json:{...data,validation_enabled:true}});
    });
    const page=await ctx.newPage();
    page.setDefaultTimeout(6500);
    async function go(url) { await page.goto(url,{waitUntil:'networkidle'}); }
    async function press(s) { await page.locator(s).first().evaluate(e=>e.click()); }
    async function visible(s) { await page.locator(s).first().waitFor({state:'visible'}); }
    async function shot(section,slug,title,caption,sel,tab=page) {
      const index=figures.length+1;
      const file='fig-'+String(index).padStart(2,'0')+'-'+slug+'.png';
      const target=sel?tab.locator(sel).first():tab;
      if(sel) await target.waitFor({state:'visible'});
      await tab.evaluate(()=>document.fonts.ready);
      await target.screenshot({path:path.join(output,file),animations:'disabled',timeout:12000});
      figures.push({section,file,title,caption}); console.log(file);
    }
    async function area(id,heading) {
      await press('[data-workspace-section="'+id+'"]');
      await page.waitForFunction(h=>document.querySelector('#workspace-heading').textContent===h,heading);
      await page.waitForLoadState('networkidle');
      await page.evaluate(()=>{window.scrollTo(0,0);document.querySelector('#workspace-main-panel').scrollTop=0;});
    }
    async function homeModal(selector,id) {
      await go(origin); await press(selector); await visible('#'+id);
    }
    async function theme(name) {
      await homeModal('[data-theme-settings-open]','theme-settings-modal');
      await page.locator('[data-theme-option="'+name+'"]').click();
      await go(workspace); await visible('#workspace-heading:text-is("Dashboard")');
    }
    await go(workspace); await visible('#workspace-heading:text-is("Dashboard")');
    await shot('architecture','workspace','The author workspace','Use the top row for commands and the Project Explorer to move between project records.');
    await homeModal('[data-theme-settings-open]','theme-settings-modal');
    await shot('themes','themes','Theme picker','The selected card identifies the theme remembered by this browser.','#theme-settings-modal');
    for (const [id,label] of [['original','Original'],['sci-fi','Sci-Fi'],['mystery','Mystery'],['fantasy','Fantasy']]) {
      await theme(id);
      await shot('themes',id+'-workspace',label+' workspace','Compare the navigation, reading surface and activity area in the '+label+' theme.');
      await area('settings','Settings');
      await shot('themes',id+'-settings',label+' project settings','The project settings use the same '+label+' theme as the workspace.');
    }
    await theme('original');
    await homeModal('[data-provider-settings-open]','provider-settings-modal');
    await shot('cloud','provider','Provider configuration','Choose a provider and model before saving the profile and its key.','#provider-settings-modal');
    await page.locator('#provider-settings-modal input[type=password]').fill('demo-value-never-submitted');
    await page.getByRole('button',{name:'Save API Key Securely',exact:true}).click();
    await visible('[aria-label="Replace stored API key confirmation"]');
    await shot('cloud','replace-key','Replacing a saved key','Check the provider name and cancel if you intended to keep its existing key.','[aria-label="Replace stored API key confirmation"]');
    await page.locator('[aria-label="Replace stored API key confirmation"]').getByRole('button',{name:'Cancel'}).click();
    await page.getByRole('button',{name:'Remove Stored API Key',exact:true}).click();
    await shot('cloud','credential-removal','Removing a stored key','Read which provider this affects before confirming credential removal.','[aria-labelledby="provider-settings-remove-key-title"]');
    await page.locator('[aria-labelledby="provider-settings-remove-key-title"]').getByRole('button',{name:/cancel/i}).click();
    const profileDelete=page.getByRole('button',{name:'Delete Provider Profile',exact:true});
    await profileDelete.click();
    await shot('cloud','profile-action','Removing a provider profile','Review the association and credential consequences before changing a saved profile.','[aria-labelledby="provider-settings-profile-action-title"]');
    await page.locator('[aria-labelledby="provider-settings-profile-action-title"]').getByRole('button',{name:/cancel/i}).click();
    await page.getByRole('heading',{name:'Provider Pricing Registry',exact:true}).scrollIntoViewIfNeeded();
    await shot('cloud','pricing','Provider pricing registry','The price schedule is associated with a model, service tier and inference scope.','#provider-settings-modal');
    await press('.provider-datetime-button:last-of-type');
    await shot('cloud','pricing-date','Pricing date and time','Set the date that applies to the price record you are documenting.','.provider-settings-picker-dialog');
    await go(workspace);await press('#settings-trigger');await press('[data-top-menu=engine]');
    await visible('#workspace-heading:text-is("Engine")');
    await shot('ollama','engine','Local semantic engine','The engine panel reports service reachability, model installation and readiness.');
    await area('budget_plan','Budget Plan');
    await shot('parameters','budget-plan','Budget plan','Compare the chapter target and project allowance when planning a longer book.');
    await homeModal('[data-project-action=new]','new-project-modal');
    await page.locator('[name=project_name]').fill('Winter Soundings');
    await shot('wizard','new-project','New project setup','Book count, chapters and target length determine the scale of the project.','#new-project-modal');
    await page.locator('#chapter-capacity summary').click(); await page.locator('#capacity-preview').click();
    await visible('#capacity-result:not(:empty)');
    await shot('wizard','capacity','Chapter capacity check','Read the estimated allowance and the source of the model limit before committing to a chapter length.','#new-project-modal');
    await page.locator('#chapter-capacity summary').click();
    await page.locator('[name=token_budget_total]').fill('8000000');
    await page.locator('#new-project-form button[type=submit]').click();
    await visible('#canon-setup-modal');
    await shot('canon','template','Canon template','Confirm the genre template to begin the project’s canon setup.','#canon-setup-modal');
    await press('#accept-genre-template');
    await visible('[data-canon-open-section]');
    await press('[data-canon-open-section]');
    await visible('[data-canon-expand-textarea]');
    await shot('canon','canon-workbook','Canon Workbook','The selected section presents the fields and repeatable records for this genre.','#canon-setup-modal');
    await press('[data-canon-expand-textarea]');
    await visible('[data-canon-expanded-field-input]');
    await page.locator('[data-canon-expanded-field-input]').fill('A winter flood erased the crossing. Only the ferry register preserves its old name.');
    await shot('canon','expanded-canon','Expanded canon field','Write longer source notes here, then return to the form to save them.','.canon-expanded-field-panel');
    await go(workspace);
    for(const [id,heading,sec,slug,caption] of [
      ['author_canon','Author Canon','canon','author-canon','Review the canon sections supplied by the project template.'],
      ['project_runtime_context','Project Context','canon','project-context','Project context brings approved facts into later planning.'],
      ['manuscript_plan','Manuscript Plan','outline','manuscript','Check book and chapter totals against the planned manuscript.'],
      ['book_plan','Book Planner','outline','book-planner','Set book-level scope before approving chapter plans.'],
      ['chapter_planner','Chapter Planner','outline','chapter-planner','Select a book and chapter to plan its events, participants and reveals.'],
      ['book_runtime_context','Book Knowledge','outline','book-knowledge','Review book-specific knowledge and readiness before generating chapters.']]) {
      await area(id,heading); await shot(sec,slug,heading,caption);
      if(id==='chapter_planner'){
        await page.locator('#chapter-story-controls-section summary').first().click();
        await page.locator('#chapter-story-controls-section').evaluate(e=>e.scrollIntoView({block:'start'}));
        await shot(sec,'story-controls','Chapter Story Controls','Record what the reader may discover now and which facts must wait for a later chapter.');
        await page.locator('#chapter-story-controls-section summary').first().click();
        await page.locator('#chapter-plan-kickoff').evaluate(e=>{e.value='Mara finds the crossing missing from the survey map.';e.dispatchEvent(new Event('input',{bubbles:true}));});
        await press('#chapter-knowledge-pack-compile');
        await shot(sec,'save-plan-first','Unsaved chapter plan','Choose Save Chapter Plan or Keep Editing before preparing knowledge from the revised plan.','#chapter-save-required-modal .workspace-modal-card');
        await press('#chapter-modal-cancel');
      }
    }
    await homeModal('[data-project-action=existing]','existing-project-modal');
    await shot('existing','existing-projects','Existing projects','Resume a workspace-ready project or continue an incomplete setup.','#existing-project-modal');
    await go(workspace);
    for(const [id,heading] of [['books','Library — Books'],['chapters','Library — Chapters'],['scenes','Library — Scenes']]) {
      await area(id,heading); await shot('existing','library-'+id,heading,'The Library groups '+id+' by their project records.');
    }
    await press('[data-top-menu=validation]');await visible('#author-review-content');
    await page.locator('#author-review-content').scrollIntoViewIfNeeded();
    await shot('editor','editor','Saved chapter text','Edit the selected candidate here before choosing Save current text or Save & Revalidate.');
    await page.locator('#author-validation-report-popout').scrollIntoViewIfNeeded();
    await shot('editor','cards','Validation results','Each card applies a writing or narrative requirement to the saved draft.');
    await page.locator('#author-validation-run-semantic').click(); await visible('#author-semantic-escalation-modal');
    await shot('submit','escalation','Escalation estimate','The confirmation shows the project-bound model, eligible cards and planned calls.','.workspace-escalation-modal-card');
    await page.locator('#author-semantic-cancel').click();

    await press('#ledger-trigger');await press('[data-ledger-section=book_ledger]');
    await page.getByRole('button',{name:'Chapter history',exact:true}).click();
    await page.locator('.ledger-fold summary, #workspace-main-panel details summary').first().click();
    await shot('versions','history','Chapter history','Expand a draft to inspect the actions attached to that version.');
    await page.locator('#workspace-main-panel summary').filter({hasText:'Saved author revision'}).click();
    await page.getByText('the winter rope',{exact:true}).scrollIntoViewIfNeeded();
    await shot('versions','revision','Before and after an author edit','The saved revision records the removed and added wording for this passage.');
    for(const name of ['File','Project','Settings','Help']){
      await go(origin); await page.getByRole('button',{name,exact:true}).first().hover();
      await shot('file','home-'+name.toLowerCase(),name+' on Home','Open '+name+' on the landing page to see its available commands.');
    }
    await homeModal('[data-project-action=archived]','archived-project-modal');
    await shot('file','archive-picker','Archived projects','The archive picker offers a way back to a retained project.','#archived-project-modal');
    await go(origin);await page.getByRole('button',{name:'Settings',exact:true}).first().hover();
    await page.getByRole('button',{name:'Application Settings',exact:false}).hover();
    await page.locator('.landing-settings-submenu-trigger').filter({hasText:'View'}).hover();
    await shot('file','landing-options','Application Settings and View','The nested View menu controls the landing tiles and Learn More link.');
    await go(workspace);await area('runtime_storage_preview','Writing Memory');
    await shot('edit','memory','Writing Memory','Use this read-only view to inspect what the project stores.');
    await press('[data-top-menu=generate]');await visible('#workspace-heading:text-is("Generate")');
    await page.waitForLoadState('networkidle');
    await shot('ai','generate','Chapter generation','Review readiness and chapter position before confirming a billable generation.');
    await press('#settings-trigger');await press('[data-top-menu=view]');await press('[data-view-submenu-trigger=chapter_planner]');
    await shot('layout','view','Planner display preferences','Choose Default, Collapse All or Expand All for the selected planner.','#settings-options');
    await go(workspace);await press('#ledger-trigger');
    await shot('layout','ledger-menu','Workspace Ledger menu','Open Book Ledger for authorship history or Budget Ledger for recorded spending.','#ledger-options');
    await homeModal('[data-author-profile-open]','author-profile-modal');
    await shot('utilities','profile','Author profile','Profile fields hold the name, biography and platform details you choose to save.','#author-profile-modal');
    await page.locator('#author-profile-modal input:not([type=hidden])').first().fill('Example author');
    await press('#author-profile-modal [data-author-profile-close]');
    await visible('[data-author-profile-keep-editing]');
    await shot('utilities','unsaved-profile','Unsaved author profile','Choose Keep Editing to return to the form with your changes.','#author-profile-modal');
    await homeModal('[data-project-action=learnMore]','learn-more-modal');
    await shot('utilities','about','About Italus','Learn More introduces the studio and its approach to narrative continuity.','#learn-more-modal');
    await go(workspace);await area('archive','Archive');
    await shot('utilities','archive','Workspace archive','Inspect the project state before deciding whether to archive it.');
    await press('[data-top-menu=validation]');await visible('#author-validation-report-popout');
    const popupPromise=ctx.waitForEvent('page');await page.locator('#author-validation-report-popout').click();
    const popup=await popupPromise; await popup.locator('h1').waitFor();
    await shot('final-review','validation-report','Detailed validation report','The report groups issues and supporting evidence for the selected draft.',null,popup);
    await popup.close();
    await ctx.route('**/generation/demo-lantern-01/review',async r=>{
      const raw=await r.fetch();await r.fulfill({json:{...await raw.json(),review_state:'accepted_pending_approved_continuity',terminal:true}});
    });
    await ctx.route('**/generation/demo-lantern-01/validation',async r=>{
      const raw=await r.fetch();const v=await raw.json();
      await r.fulfill({json:{...v,acceptable_for_author_acceptance:true,checks:v.checks.map(c=>({...c,status:'PASS',message:'The saved version meets this requirement.'}))}});
    });
    await ctx.route('**/generation/demo-lantern-01/approved-continuity',r=>r.fulfill({json:{status:'ready',allowed_establishments:{
      event_established:[{target_ref:'ferry-crossing',label:'Mara discovers the missing crossing'}]}}}));
    await go(workspace);await press('[data-top-menu=validation]');
    await shot('final-review','continuity','Approved Continuity','Select the established events and reveals to carry forward from the accepted chapter.','.workspace-approved-continuity');
    await press('#ledger-trigger');await press('[data-ledger-section=book_ledger]');
    await page.getByRole('button',{name:'Publisher report',exact:true}).click();
    await shot('export','publisher','Publisher report','Choose the manuscript versions and disclosure recipient before saving a report.');
    const deleteReport=page.getByRole('button',{name:'Delete saved report',exact:true,includeHidden:true});
    await deleteReport.evaluate(e=>{for(let p=e.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;});
    await deleteReport.click();
    await page.getByRole('button',{name:'Keep report'}).scrollIntoViewIfNeeded();
    await shot('export','report-retention','Managing a saved report','Keep report cancels removal; deleting the report leaves its underlying chapter history in place.');
    await page.getByRole('button',{name:'Keep report'}).click();
    await press('#ledger-trigger');await press('[data-ledger-section=budget_ledger]');
    await visible('#workspace-main-panel :text-is("Cost Breakdown by Model")');
    await shot('export','budget-ledger','Budget Ledger','Choose the scope and save a report to make its downloads available.');
    await page.getByText('Individual calls (2)',{exact:false}).click();
    await page.locator('.budget-ledger-report').first().scrollIntoViewIfNeeded();
    await shot('export','statement-downloads','Budget report downloads','Each saved statement offers Word, PDF, Excel, CSV, Markdown and plain text.','.budget-ledger-report');
    fs.writeFileSync(path.join(output,'figures.json'),JSON.stringify(figures,null,2));
  } finally { await browser.close(); }
}
main().catch(e=>{console.error(e);process.exitCode=1;});

