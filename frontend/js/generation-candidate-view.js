(function attachGenerationCandidateView(global) {
  'use strict';

  function definition(escapeHtml, label, value) {
    return `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value == null || value === '' ? '—' : value)}</dd></div>`;
  }

  function render(payload, utilities) {
    const data = payload || {};
    const provider = data.provider || {};
    const usage = data.usage || {};
    const draft = data.draft || {};
    const escapeHtml = utilities.escapeHtml;
    const formatNumber = utilities.formatNumber;
    const preparing = data.review_preparing === true;
    const cost = usage.actual_cost == null
      ? '—'
      : `${usage.currency || 'USD'} ${usage.actual_cost}`;

    return `
      <section class="workspace-section-card workspace-generated-candidate">
        <h3>Generated Candidate</h3>
        <div class="workspace-generation-result-cards">
          <div class="workspace-generation-summary-card">
            <h4>Generation Information</h4>
            <dl class="workspace-generation-metadata">
              ${definition(escapeHtml, 'Generation ID', data.generation_id)}
              ${definition(escapeHtml, 'Provider', provider.provider_id)}
              ${definition(escapeHtml, 'Model', provider.model_id)}
              ${definition(escapeHtml, 'Input Tokens', formatNumber(usage.actual_input_tokens || 0))}
              ${definition(escapeHtml, 'Output Tokens', formatNumber(usage.actual_output_tokens || 0))}
              ${definition(escapeHtml, 'Actual Cost', cost)}
            </dl>
          </div>
          <article class="workspace-generation-prose-card">
            <h4>Returned Chapter Text</h4>
            <div class="workspace-generation-prose-text">${escapeHtml(draft.text || '')}</div>
          </article>
        </div>
        <div class="workspace-actions workspace-generation-review-actions">
          <button type="button" id="generation-open-review" class="primary-button primary-action" ${preparing ? 'disabled' : ''}>
            ${preparing ? 'Preparing Validation &amp; Review…' : 'Open Validation &amp; Review'}
          </button>
        </div>
      </section>`;
  }

  global.ItalusGenerationCandidate = Object.freeze({ render });
})(window);
