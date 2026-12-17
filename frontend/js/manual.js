(() => {
  const search = document.querySelector('#topic-search');
  const groups = [...document.querySelectorAll('.topics > li')];
  search.addEventListener('input', () => {
    const query = search.value.trim().toLowerCase();
    let matches = 0;
    for (const group of groups) {
      const all = group.querySelector('strong').textContent.toLowerCase().includes(query);
      let visible = 0;
      for (const item of group.querySelectorAll('ul li')) {
        const topic = document.querySelector(item.querySelector('a').hash).closest('.topic');
        item.hidden = !all && !topic.textContent.toLowerCase().includes(query);
        if (!item.hidden) visible++;
      }
      group.hidden = !visible;
      matches += visible;
    }
    document.querySelector('#search-status').textContent = query
      ? (matches ? matches+' matching topics' : 'No matching topics. Try “chapter”, “model” or “ledger”.') : '';
  });
  const dialog = document.querySelector('#figure-viewer');
  for (const link of document.querySelectorAll('figure a')) {
    link.addEventListener('click', event => {
      if (!dialog.showModal || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const label = link.closest('figure').querySelector('figcaption').textContent;
      dialog.querySelector('strong').textContent = label;
      const image = dialog.querySelector('img');
      image.src = link.href;
      image.alt = link.querySelector('img').alt;
      dialog.showModal();
    });
  }
  dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
  dialog.addEventListener('close', () => dialog.querySelector('img').removeAttribute('src'));
  try {
    const source=new URL(document.referrer);
    if (source.origin===location.origin && source.pathname==='/workspace' && source.searchParams.get('project_id')) {
      const back=document.querySelector('#workspace-return');
      back.href=source.pathname+source.search;
      back.hidden=false;
    }
  } catch { /* Direct help visits have no workspace to return to. */ }
})();

