/* Read-only development history. Explicitly preparing a report freezes a local copy. */
window.ItalusBookLedger = (() => {
  function el(tag, value, cls) {
    const node = document.createElement(tag);
    if (value != null) node.textContent = value;
    if (cls) node.className = cls;
    return node;
  }
  function field(label, input) {
    const wrap = el('label', null, 'ledger-field');
    wrap.append(el('span', label), input);
    return wrap;
  }
  function select(options, value) {
    const box = el('select');
    options.forEach(([key, label]) => box.add(new Option(label, String(key))));
    box.value = String(value);
    return box;
  }
  function section(label, open = false) {
    const node = el('details', null, 'ledger-fold');
    node.open = open;
    node.append(el('summary', label));
    return node;
  }
  function button(text, action) {
    const node = el('button', text, 'secondary-button');
    node.type = 'button';
    node.addEventListener('click', action);
    return node;
  }
  function date(stamp) {
    const value = new Date(stamp);
    return Number.isNaN(value.getTime()) ? 'Date unavailable' : value.toLocaleString(undefined, {dateStyle:'medium', timeStyle:'long'});
  }
  function datasetCount(counts) {
    return Object.values(counts).reduce((n,v) => n + v, 0);
  }
  function amounts(counts) {
    const total = datasetCount(counts);
    if (!total) return '0 words';
    const labels={provider:'provider wording', author:'declared author', external:'external source', unattributed:'unattributed'};
    return Object.entries(counts).map(([key,n]) => n.toLocaleString() + ' ' + labels[key] + ' (' + (100*n/total).toFixed(2) + '%)').join(' · ');
  }
  function chapterHeading(data, chapterNumber, compact = false) {
    const wrap = el('div', null, 'chapter-identity chapter-identity-' + (compact ? 'compact' : 'surface'));
    wrap.append(el('span', 'CHAPTER ' + chapterNumber, 'chapter-identity-number'));
    const title = String(data.chapter_titles?.[chapterNumber] || '').trim();
    const glyphs = {classic_flourish:'───── ✦ ─────', botanical:'───── ❦ ─────', celestial:'─── ✧ ✦ ✧ ───', ornamental_diamond:'─── ◇ ◆ ◇ ───'};
    const glyph = title ? glyphs[data.chapter_decorators?.[chapterNumber]] : '';
    if (glyph) wrap.append(el('span', glyph, 'chapter-identity-decorator'));
    if (title) wrap.append(el('span', title, 'chapter-identity-title'));
    return wrap;
  }
  function chapterLabel(data, chapterNumber) {
    const title = String(data.chapter_titles?.[chapterNumber] || '').trim();
    return 'Chapter ' + chapterNumber + (title ? ' · ' + title : '');
  }
  async function request(url, options) {
    const response = await fetch(url, {cache:'no-store', ...options});
    if (!response.ok) {
      let detail;
      try { detail = (await response.json()).detail; } catch (_) {}
      throw Error(typeof detail === 'string' ? detail : 'Ledger request failed (' + response.status + ').');
    }
    return response.json();
  }
  function drawEvent(row, texts, declare) {
    const node = section(date(row.time) + ' · ' + row.title);
    if (row.version) node.append(el('p', 'Version ' + row.version, 'ledger-id'));
    if (row.parent) node.append(el('p', 'Source generation ' + row.parent + (row.parent_archived ? ' · Archived developmental draft' : '')));
    if (row.model || row.outcome) node.append(el('p', [row.model, row.outcome].filter(Boolean).join(' · ')));
    if (row.executions != null) node.append(el('p', row.executions + ' recorded local model executions · ' + row.reused_batches + ' batches reused prior evidence'));
    for (const part of [...(row.passes || []), ...(row.batches || [])]) {
      node.append(el('p', [part.role || 'Provider batch', part.returned_model_id, part.stop_reason || part.provider_stop_reason,
        part.actual_input_tokens + ' input tokens', part.actual_output_tokens + ' output tokens', part.currency + ' ' + part.actual_cost].filter(Boolean).join(' · ')));
    }
    if (row.diff) {
      node.append(el('h4', row.diff.removed + ' words removed · ' + row.diff.added + ' added'));
      for (const delta of row.diff.passages) {
        const pair = el('div', null, 'ledger-pair');
        for (const [label,value] of [['Before',delta.before],['After',delta.after]]) {
          const col = el('div'); col.append(el('strong',label), el('pre',value || 'Empty passage')); pair.append(col);
        }
        node.append(pair);
      }
    }
    if (row.origin) node.append(el('p', amounts(row.origin)));
    if (row.declaration) node.append(el('p','Source declared by '+row.declaration.reviewer+' · '+row.declaration.note));
    if (row.declarable) {
      const box=section('Declare source of added words');
      const source=select([['unattributed','Unknown or mixed sources'],['author','My own writing'],['external','External or quoted'],['provider','AI-generated']],row.declaration?.source || 'unattributed');
      const reviewer=el('input'), note=el('textarea'), status=el('p');
      status.setAttribute('role','status');
      const save=button('Record source declaration',async()=>{
        save.disabled=true;
        try {await declare(row,source.value,reviewer.value,note.value);}
        catch(error){status.textContent=error.message;} finally {save.disabled=false;}
      });
      box.append(el('p','Applies to all added words in this save. Choose unknown or mixed if their origins differ.'),field('Source',source),field('Declared by',reviewer),field('Source note',note),save,status);
      node.append(box);
    }
    if (row.cards) {
      const cards = section(row.cards.length + ' recorded rule results');
      for (const rule of row.cards) cards.append(el('p', (rule.operationally_unevaluated ? 'Not evaluated' : rule.verdict) + ' · ' + rule.rule_id + '\n' + rule.rationale));
      node.append(cards);
    }
    if (row.snapshot?.length) {
      const snapshot=section('Validation cards at the time of this action');
      for(const card of row.snapshot)snapshot.append(el('p',[card.status,card.rule_type,card.evaluation_mode].filter(Boolean).join(' · ')));
      node.append(snapshot);
    }
    if (row.note || row.rule || row.notice) node.append(el('p',[row.rule,row.note,row.notice].filter(Boolean).join('\n')));
    for (const [label,key] of [['Previous version',row.before_sha],['Saved version',row.sha]]) {
      if (key && Object.hasOwn(texts,key)) {
        const full = section(label); full.addEventListener('toggle', () => {
          if (full.open && full.children.length === 1) full.append(el('pre',texts[key]));
        }); node.append(full);
      }
    }
    return node;
  }
  function drawPlanningEvent(row) {
    const label = row.event_type === 'approved_continuity_committed'
      ? 'Approved Continuity recorded'
      : 'Chapter Plan saved';
    const node = section(date(row.recorded_at) + ' · ' + label);
    if (row.event_type === 'chapter_plan_saved') {
      const recommendation = row.recommendation || {};
      const selection = row.author_selection || {};
      const direction = row.direction || {};
      if (recommendation.recommended_development_type) node.append(el('p',
        'Italus suggested ' + recommendation.recommended_development_type + '. ' + (recommendation.reason || '')));
      node.append(el('p',
        'Author selected ' + (selection.development_type || 'no development type') +
        (selection.author_confirmed ? ' and confirmed the direction.' : '; confirmation remained open.')));
      if ((row.changes || []).length) node.append(el('p', 'Changed · ' + row.changes.join(' · ')));
      for (const [name, value] of [
        ['Starting state', direction.starting_state],
        ['Required advancement', direction.progression_obligation],
        ['Ending condition', direction.ending_condition]
      ]) if (value) node.append(el('p', name + ' · ' + value));
      if (direction.chapter_shape) node.append(el('p', 'Chapter shape · ' + direction.chapter_shape.replaceAll('_', ' ')));
      const beats = row.beats || [];
      if (beats.length) {
        const beatBox = section(beats.length + ' optional chapter beat' + (beats.length === 1 ? '' : 's'));
        for (const beat of beats) beatBox.append(el('p',
          (beat.ordinal ? beat.ordinal + '. ' : '') + (beat.title || 'Untitled beat') + ' · ' + (beat.instruction || '') +
          (beat.approved ? ' · Author approved' : ' · Not approved') +
          (beat.enabled ? ' · Enabled' : ' · Disabled') +
          (beat.required_in_prose ? ' · Required in prose' : '')));
        node.append(beatBox);
      }
    } else {
      const refresh = row.downstream_refresh || {};
      node.append(el('p', refresh.status === 'refreshed'
        ? 'Compatible downstream Chapter Knowledge refreshed automatically.'
        : refresh.status === 'review_required'
          ? 'A downstream chapter requires author review before its Knowledge is refreshed.'
          : 'Continuity was recorded. No downstream refresh was required.'));
      if ((refresh.impact || {}).author_message) node.append(el('p', refresh.impact.author_message));
    }
    return node;
  }

  async function mount(panel, projectId, bookNumber) {
    const root = el('div', null, 'workspace-content ledger-screen');
    panel.replaceChildren(root);
    const base = '/api/project/' + encodeURIComponent(projectId) + '/book-ledger';
    let book = bookNumber || 1, chapter = 0, serial = 0, tab = 'Overview';
    const pending = el('p', '', 'placeholder'); pending.setAttribute('role','status');
    async function load() {
      const seq = ++serial;
      pending.textContent = 'Loading book history…'; root.replaceChildren(pending);
      try {
        const data = await request(base + '?number=' + book + '&chapter=' + chapter);
        if (seq !== serial || !root.isConnected) return;
        const picks = new Map();
        for (const draft of data.drafts) {
          const prev = picks.get(draft.chapter);
          if (draft.state === 'Approved Continuity' || (!prev || prev.state !== 'Approved Continuity') && draft.state !== 'Rejected draft') picks.set(draft.chapter, draft);
        }
        function paint() {
          const nav = el('div', null, 'ledger-controls');
          const books = select(Array.from({length:data.books}, (_,i)=>[i+1,'Book '+(i+1)]),book);
          const chapters = select([[0,'All chapters'],...Array.from({length:data.chapters}, (_,i)=>[i+1,chapterLabel(data,i+1)])],chapter);
          books.onchange = () => {book=Number(books.value);chapter=0;load();};
          chapters.onchange = () => {chapter=Number(chapters.value);load();};
          nav.append(field('Book',books),field('Chapter',chapters));
          const tabs = el('div',null,'workspace-tabs');
          for (const name of ['Overview','Chapter history','Publisher report']) {
            const item = button(name,()=>{tab=name;paint();}); item.classList.toggle('active',tab===name);
            item.setAttribute('aria-pressed',String(tab===name)); tabs.append(item);
          }
          root.replaceChildren(nav,el('h2',data.book_title || 'Book ' + book),tabs);
          for (const warning of data.warnings) root.append(el('p',warning,'workspace-author-review-boundary'));
          const area = el('section',null,'workspace-panel'); root.append(area);
          if (tab === 'Chapter history') {
            area.append(el('h3','How was this book developed?'));
            const planning = data.planning_history || [];
            if (planning.length) {
              const planningBox = section('Chapter planning and continuity · ' + planning.length + ' recorded action' + (planning.length === 1 ? '' : 's'));
              for (const row of [...planning].reverse()) planningBox.append(drawPlanningEvent(row));
              area.append(planningBox);
            }
            if (!data.drafts.length) area.append(el('p','No completed production drafts for this selection.'));
            for (const draft of [...data.drafts].reverse()) {
              const box = section(chapterLabel(data,draft.chapter) + ' · ' + date(draft.created) + ' · ' + draft.state);
              box.append(chapterHeading(data,draft.chapter,true),el('p',draft.provider+' / '+draft.model+' · '+draft.id,'ledger-id'));
              box.addEventListener('toggle',()=>{if(box.open && box.children.length===2) {
                for (const row of draft.events) box.append(drawEvent(row,data.texts,async(e,source,reviewer,note)=>{
                  await request(base+'/sources',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
                    number:book,chapter:draft.chapter,generation:draft.id,version:e.version,sha:e.sha,source,reviewer,note})});
                  await load();
                }));
              }}); area.append(box);
            }
            for (const attempt of data.attempts) {
              const box=section(chapterLabel(data,attempt.chapter)+' · No completed draft recorded');
              box.append(el('p',[date(attempt.time),attempt.model].filter(Boolean).join(' · ')),el('p',attempt.explanation));
              for(const u of attempt.usage)box.append(el('p','Recorded cost for this request: '+u.currency+' '+u.actual_cost+'. Included in project spending.'));
              area.append(box);
            }
          } else if (tab === 'Overview') {
            area.append(el('h3','What wording survives in this manuscript?'));
            const totals={};
            for(const d of picks.values()) for(const [k,v] of Object.entries(d.origin)) totals[k]=(totals[k]||0)+v;
            area.append(el('p',picks.size + ' of ' + (chapter ? 1 : data.chapters) + ' planned chapters selected · ' + datasetCount(totals).toLocaleString() + ' words'),el('p',amounts(totals)));
            area.append(el('p','Counts follow matching wording through saved revisions. Words introduced in an edit have unconfirmed origin until attributed.','placeholder'));
            for(const ch of [...new Set(data.drafts.map(d=>d.chapter))]) {
              const drafts = data.drafts.filter(d=>d.chapter===ch);
              const box = select([['','Omit chapter'],...drafts.map(d=>[d.id,date(d.created)+' · '+d.state])],picks.get(ch)?.id || '');
              box.onchange=()=>{if(box.value)picks.set(ch,drafts.find(d=>d.id===box.value));else picks.delete(ch);paint();};
              area.append(field(chapterLabel(data,ch)+' · included draft',box));
            }
            area.append(el('p',data.drafts.length + ' completed production generations. Drafts from the same chapter are counted once in the selected manuscript.'));
          } else {
            renderReport(area,data,picks);
          }
        }
        async function renderReport(area,data,picks) {
          area.append(el('h3','What disclosure does this recipient ask for?'));
          const profile = select(['General','KDP','Wiley Books','IngramSpark','Draft2Digital'].map(x=>[x,x]),'General');
          const guides = {
            General:'Describe the tools used, affected chapters and your own review.',
            KDP:'This selection contains provider-generated chapter drafts. Confirm the origin of cover art, interior images and translations.',
            'Wiley Books':'Identify the tool, affected sections, purpose, how you verified the work, and its influence on your arguments or conclusions.',
            IngramSpark:'Generated material may require catalog eligibility review. Record any guidance received for this edition.',
            Draft2Digital:'Describe the extent of human revision and the evidence for it.'
          };
          const guide=el('p',guides.General);
          const note=el('textarea');note.rows=4;
          const name=el('input');name.maxLength=160;
          const options=['Unconfirmed','AI-generated','No AI-generated material','None included'].map(x=>[x,x]);
          const images=select(options,'Unconfirmed'),translations=select(options,'Unconfirmed');
          const assets=el('div',null,'ledger-controls');assets.hidden=true;assets.append(field('Images',images),field('Translations',translations));
          profile.onchange=()=>{guide.textContent=guides[profile.value];assets.hidden=profile.value!=='KDP';};
          const priv=el('input');priv.type='checkbox';
          area.append(field('Recipient',profile),guide,assets);
          const titles = new Map();
          for (const draft of picks.values()) {
            if (!data.chapter_titles?.[draft.chapter]) {
              const title = el('input'); title.maxLength = 200;
              titles.set(draft.chapter, title);
              area.append(field('Chapter ' + draft.chapter + ' title (optional, for this report)', title));
            }
          }
          area.append(el('p','The report includes every recorded before-and-after author edit for the selected draft of each chapter.'),
            field('Author declaration',note),field('Prepared by',name),field('Also include private history and validation cards',priv));
          const status=el('p');status.setAttribute('role','status');
          const archive=el('div');
          const boxes=new Map();
          const removed=new Set();
          const renderLinks=(rec,container)=>{
            if (removed.has(rec.key)) return;
            if (boxes.has(rec.key)) return boxes.get(rec.key);
            const caption='Book '+book+(rec.chapter?' · '+chapterLabel(data,rec.chapter):' · Book report')+' · '+date(rec.created)+' · '+rec.recipient+(rec.private_history?' · Private history':' · Disclosure');
            const box=section(caption);
            boxes.set(rec.key,box);
            const bar=el('div',null,'ledger-controls');
            for(const [k,label] of [['docx','Word'],['pdf','PDF'],['md','Markdown']]){
              const link=el('a','Download '+label,'secondary-button');link.href=base+'/reports/'+rec.key+'/'+k;link.download='';bar.append(link);
            }
            bar.append(button('Copy plain text',async()=>{
              try {const res=await fetch(base+'/reports/'+rec.key+'/txt');if(!res.ok)throw Error();await navigator.clipboard.writeText(await res.text());status.textContent='Report copied.';}
              catch(_){status.textContent='Copy unavailable. Download the Markdown report instead.';}
            }));
            const confirmBox=el('div',null,'workspace-panel');
            const remove=button('Delete saved report',()=>{
              confirmBox.hidden=false; remove.hidden=true; cancel.focus();
            });
            const cancel=button('Keep report',()=>{
              confirmBox.hidden=true; remove.hidden=false; remove.focus();
            });
            const confirm=button('Permanently delete report',async()=>{
              confirm.disabled=true; cancel.disabled=true;
              try {
                await request(base+'/reports/'+encodeURIComponent(rec.key),{method:'DELETE'});
                removed.add(rec.key); boxes.delete(rec.key); box.remove();
                status.textContent='Deleted '+caption+'.'; status.focus();
              } catch(error){status.textContent=error.message;}
              finally {confirm.disabled=false; cancel.disabled=false;}
            });
            confirmBox.append(el('p','Delete '+caption+' from Saved reports? Its download links will close. Your chapter, Ledger history and previously downloaded files are preserved.'),cancel,confirm);
            confirmBox.hidden=true;
            status.tabIndex=-1;
            bar.append(remove);box.append(bar,confirmBox);container.append(box);return box;
          };
          const save=button('Prepare and save report',async()=>{
            save.disabled=true;
            try {
              const versions=Object.fromEntries([...picks.values()].map(d=>[d.id,d.version]));
              const chapter_titles = Object.fromEntries([...titles].filter(([,input])=>input.value.trim()).map(([ch,input])=>[ch,input.value.trim()]));
              const rec=await request(base+'/reports',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({number:book,chapter,recipient:profile.value,versions,reviewer:name.value,declaration:note.value,images:images.value,translations:translations.value,private_history:priv.checked,chapter_titles})});
              const node=renderLinks({...rec,chapter,recipient:profile.value,private_history:priv.checked},archive);archive.prepend(node);node.open=true;
              status.textContent='Saved a frozen local report for this selection.';
            } catch(err) {status.textContent=err.message;} finally {save.disabled=picks.size===0;}
          });
          const compatible=data.report_schema==='disclosure-v4';
          save.disabled=!picks.size || !compatible;
          if (!compatible) status.textContent='The report page and server are running different releases. Restart the Italus server and reopen the workspace to prepare a report.';
          area.append(el('p',picks.size+' selected chapters · choose versions in Overview.'),save,status,el('h4','Saved reports'),archive);
          try {const history=await request(base+'/reports?number='+book);for(const rec of history)renderLinks(rec,archive);}
          catch(err){status.textContent=err.message;}
        }
        paint();
      } catch(error) {if(seq===serial) pending.textContent=error.message;}
    }
    await load();
  }
  return {mount};
})();

