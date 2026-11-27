(() => {
  const panel = document.getElementById('chapter-capacity');
  const form = panel.closest('form');
  const words = form.elements.target_words_per_chapter;
  const select = document.getElementById('capacity-model');
  const result = document.getElementById('capacity-result');
  const preview = document.getElementById('capacity-preview');
  const live = document.getElementById('capacity-live');
  const endpoint = '/api/planning/chapter-capacity';
  let models = [];
  let revision = 0;

  function clearResult() {
    revision++;
    result.replaceChildren();
    preview.disabled = live.disabled = !models.length;
  }

  panel.addEventListener('toggle', async () => {
    if (!panel.open || models.length) return;
    clearResult();
    try {
      const reply = await fetch(endpoint + '/models', {cache:'no-store'});
      if (!reply.ok) throw Error();
      models = await reply.json();
      select.replaceChildren(...models.map((m,i) => new Option(
        m.name + (m.selectable ? '' : ' (comparison only)'), String(i))));
      clearResult();
    } catch {
      result.textContent = 'The planning list could not load. Close and reopen this section to try again.';
    }
  });

  function line(text, tag='p') {
    const node = document.createElement(tag);
    node.textContent = text;
    result.append(node);
  }

  async function check(withProvider) {
    const choice = models[select.value];
    const target = words.valueAsNumber;
    if (!choice || !Number.isSafeInteger(target) || target <= 0 || !words.checkValidity()) {
      result.textContent = 'Enter a valid target in Words Per Chapter, then check again.';
      return;
    }
    const id = ++revision;
    preview.disabled = live.disabled = true;
    result.textContent = withProvider ? 'Checking this model with the provider…' : 'Checking the published limit…';
    try {
      const reply = await fetch(endpoint, {method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({words:target,provider:choice.provider,model:choice.model,live:withProvider})});
      if (!reply.ok) throw Error();
      const data = await reply.json();
      if (id !== revision || target !== words.valueAsNumber) return;
      result.replaceChildren();
      line(data.name + ' · ' + data.outcome, 'strong');
      line(target.toLocaleString() + ' words per chapter. Italus requests ' + data.requested.toLocaleString()
        + ' output tokens for composition and the same allowance for editorial revision.');
      if (data.maximum !== null) line('Model output limit per response: ' + data.maximum.toLocaleString() + ' tokens.');
      line(data.basis + '. ' + data.access);
      if (!data.selectable) line('Comparison only. This model is outside the current Italus project-model catalog.');
      line('The full plan, chapter draft and editing instructions also need to fit when you generate. A chapter may still reach its response limit.');
      const source = document.createElement('a');
      source.textContent = 'Provider model specifications';
      source.href = data.source;
      source.target = '_blank';
      source.rel = 'noopener noreferrer';
      result.append(source);
    } catch {
      if (id === revision) result.textContent = 'The check could not finish. Try again.';
    } finally {
      if (id === revision) preview.disabled = live.disabled = false;
    }
  }

  words.addEventListener('input', clearResult);
  select.addEventListener('change', clearResult);
  form.addEventListener('reset', clearResult);
  new MutationObserver(clearResult).observe(form.closest('[role="dialog"]'), {attributes:true,attributeFilter:['hidden']});
  preview.addEventListener('click', () => check(false));
  live.addEventListener('click', () => check(true));
  clearResult();
})();
