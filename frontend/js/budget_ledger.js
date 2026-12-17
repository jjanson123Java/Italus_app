window.ItalusBudgetLedger = (() => {
  function element(tag, text, cls) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }

  function button(text, action) {
    const node = element('button', text, 'secondary-button');
    node.type = 'button';
    node.onclick = action;
    return node;
  }

  function amounts(totals) {
    return Object.entries(totals).map(([currency, value]) => currency + ' ' + value).join(' · ') || 'No recorded charges';
  }

  function date(stamp) {
    return new Date(stamp).toLocaleString();
  }

  function callLocation(call) {
    const node = element('span', null, 'budget-call-location');
    if (call.book_number && call.chapter_number) {
      node.append(element('span', 'Book ' + call.book_number + ', Chapter ' + call.chapter_number));
      if (call.chapter_title) node.append(element('span', call.chapter_title, 'budget-call-chapter-title'));
    } else {
      node.textContent = call.location;
    }
    return node;
  }

  async function request(url, method = 'GET') {
    const response = await fetch(url, {method, cache: 'no-store'});
    if (!response.ok) {
      const failure = await response.json().catch(() => ({}));
      throw Error(failure.detail || 'Could not load the Budget Ledger.');
    }
    return response.json();
  }

  async function mount(panel, projectId, book = 0, chapter = 0) {
    const base = '/api/project/' + encodeURIComponent(projectId) + '/budget-ledger';
    const query = '?book=' + book + '&chapter=' + chapter;
    const root = element('div', null, 'workspace-content ledger-screen');
    const overview = element('section', null, 'workspace-panel');
    const reports = element('section', null, 'workspace-panel');
    const savedList = element('div', null, 'budget-ledger-saved-list');
    const activity = element('section', null, 'workspace-panel');
    const notice = element('p', 'Loading recorded costs…');
    notice.setAttribute('role', 'status');
    root.append(overview, reports, activity);
    reports.append(notice);
    panel.replaceChildren(root);

    let reportRefresh = 0;
    async function showReports(scope) {
      const refresh = ++reportRefresh;
      const saved = (await request(base + '/reports')).filter(report => report.scope === scope);
      if (refresh !== reportRefresh) return;
      savedList.replaceChildren();
      if (!saved.length) savedList.append(element('p', 'No saved report for ' + scope + ' yet.'));
      const earlier = element('details', null, 'ledger-fold');
      if (saved.length > 1) earlier.append(element('summary', 'Earlier reports (' + (saved.length - 1) + ')'));
      for (const [index, report] of saved.entries()) {
        const row = element('div', null, 'budget-ledger-report');
        const actions = element('div', null, 'ledger-controls');
        const path = base + '/reports/' + report.key;
        row.append(element('h4', (index ? '' : 'Latest saved report · ') + date(report.created)),
          element('p', report.call_count + (report.call_count === 1 ? ' call · ' : ' calls · ') + amounts(report.totals)), actions);
        for (const [fmt, label] of [['docx','Word'], ['pdf','PDF'], ['xlsx','Excel'], ['csv','CSV'], ['md','Markdown']]) {
          const link = element('a', 'Download ' + label, 'secondary-button');
          link.href = path + '/' + fmt;
          link.download = '';
          actions.append(link);
        }
        actions.append(button('Copy plain text', async () => {
          try {
            const response = await fetch(path + '/txt', {cache:'no-store'});
            if (!response.ok) throw Error('Could not read the saved report.');
            await navigator.clipboard.writeText(await response.text());
            notice.textContent = 'Report copied.';
          } catch (_) { notice.textContent = 'Copy unavailable. Choose Download Markdown.'; }
        }));
        const remove = button('Delete report', async event => {
          if (!window.confirm('Delete this saved budget report? The project’s usage history will be kept.')) return;
          const control = event.currentTarget;
          control.disabled = true;
          try {
            await request(path, 'DELETE');
            await showReports(scope);
            notice.textContent = 'Budget report deleted.';
          } catch (error) { notice.textContent = error.message; }
          finally { control.disabled = false; }
        });
        remove.classList.add('budget-ledger-delete');
        actions.append(remove);
        (index ? earlier : savedList).append(row);
      }
      if (saved.length > 1) savedList.append(earlier);
    }

    try {
      const data = await request(base + query);
      const controls = element('div', null, 'ledger-controls');
      function selector(label, all, prefix, max, value, change) {
        const field = element('label', null, 'ledger-field');
        const select = element('select');
        select.add(new Option(all, '0'));
        for (let i = 1; i <= max; i++) select.add(new Option(prefix + ' ' + i, String(i)));
        select.value = String(value);
        select.onchange = () => change(Number(select.value));
        field.append(element('span', label), select);
        controls.append(field);
      }
      selector('Book', 'Entire project', 'Book', data.books, book, n => mount(panel, projectId, n, 0));
      if (book) {
        const chapterLabel = n => 'Chapter ' + n + (data.chapter_titles?.[String(n)] ? ' · ' + data.chapter_titles[String(n)] : '');
        const field = element('label', null, 'ledger-field');
        const select = element('select');
        select.add(new Option('All chapters', '0'));
        for (let n = 1; n <= data.chapters; n++) select.add(new Option(chapterLabel(n), String(n)));
        select.value = String(chapter);
        select.onchange = () => mount(panel, projectId, book, Number(select.value));
        field.append(element('span', 'Chapter'), select);
        controls.append(field);
      }
      const save = button('Save budget report', async () => {
        save.disabled = true;
        try {
          await request(base + '/reports' + query, 'POST');
          try {
            await showReports(data.scope);
            notice.textContent = (chapter ? 'Chapter' : book ? 'Book' : 'Project') + ' report saved. Downloads are ready below.';
          } catch (error) {
            notice.textContent = 'Report saved. Reopen the Budget Ledger to reload its downloads.';
          }
        } catch (error) { notice.textContent = error.message; }
        finally { save.disabled = false; }
      });
      overview.append(controls, element('h3', data.project + ' · ' + data.scope), element('h4', 'Cost Breakdown by Model'));
      for (const grid of data.breakdown) {
        const wrap = element('div', null, 'workspace-table-wrap');
        const table = element('table', null, 'workspace-table');
        for (const [index, cells] of grid.entries()) {
          const row = element('tr');
          for (const value of cells) row.append(element(index === 0 ? 'th' : 'td', value));
          table.append(row);
        }
        wrap.append(table);
        overview.append(wrap);
      }
      if (!data.calls.length) overview.append(element('p', 'No recorded charges.'));
      overview.append(element('p', data.calls.length + ' recorded calls. ' + data.basis));
      const reportHeader = element('div', null, 'ledger-controls budget-ledger-report-header');
      reportHeader.append(element('h3', 'Budget reports · ' + data.scope), save);
      reports.replaceChildren(reportHeader, notice, savedList);
      const callHistory = element('details', null, 'ledger-fold');
      callHistory.append(element('summary', 'Individual calls (' + data.calls.length + ') · Newest first'));
      const list = element('div');
      const calls = data.calls.slice().reverse().sort((a,b) => Date.parse(b.recorded_at) - Date.parse(a.recorded_at));
      let shown = 0;
      function more() {
        const next = calls.slice(shown, shown + 40);
        for (const call of next) {
          const line = element('details', null, 'ledger-fold');
          const unit = call.currency + ' ';
          const summary = element('summary');
          summary.append(callLocation(call), document.createTextNode(' · ' + call.operation + ' · ' + unit + call.actual_cost +
            ' · Project total ' + unit + call.running_cost + ' · ' + date(call.recorded_at)));
          line.append(summary);
          line.append(element('p', 'Provider and model · ' + call.provider_id + ' / ' + call.model_id));
          for (const sentence of call.explanation) line.append(element('p', sentence));
          const refs = element('details', null, 'ledger-fold');
          refs.append(element('summary', 'Receipt and billing references'));
          for (const [label, value] of call.references) refs.append(element('p', label + ' · ' + value, 'ledger-id'));
          line.append(refs);
          list.append(line);
        }
        shown += next.length;
        older.hidden = shown >= calls.length;
      }
      const older = button('Show earlier calls', more);
      older.hidden = true;
      callHistory.append(list, older);
      callHistory.addEventListener('toggle', () => {
        if (callHistory.open && !shown) more();
      });
      activity.append(callHistory);
      if (book && data.unassigned) overview.append(element('p', data.unassigned +
        ' project calls have no chapter assignment. Select Entire project to see them.'));
      if (data.pending.length) {
        const pending = element('details', null, 'ledger-fold');
        pending.append(element('summary', 'Operations needing confirmation · ' + data.pending.length),
          element('p', 'Any recorded charges for these operations are already included above.'));
        for (const item of data.pending) {
          pending.append(element('p', item.operation + ' · ' + item.explanation), element('p',item.id,'ledger-id'));
        }
        activity.append(pending);
      }
      notice.textContent = '';
      await showReports(data.scope);
    } catch (error) { notice.textContent = error.message; }
  }
  return {mount};
})();
