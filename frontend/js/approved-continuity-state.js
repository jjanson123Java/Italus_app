(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.ItalusApprovedContinuityState = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  function allowedItems(continuity) {
    const allowed = continuity && typeof continuity === 'object'
      ? continuity.allowed_establishments || {}
      : {};
    return ['event_established', 'reveal_established'].flatMap((type) => {
      const entries = Array.isArray(allowed[type]) ? allowed[type] : [];
      return entries
        .filter((item) => item && typeof item === 'object' && String(item.target_ref || ''))
        .map((item) => ({
          type,
          target_ref: String(item.target_ref || ''),
          label: String(item.label || item.target_ref || ''),
          required: item.required === true
        }));
    });
  }

  function defaultSelection(continuity) {
    return Array.from(new Set(
      allowedItems(continuity)
        .filter((item) => item.required)
        .map((item) => `${item.type}::${item.target_ref}`)
    ));
  }

  function missingRequired(continuity, selection) {
    const selected = new Set(Array.isArray(selection) ? selection.map(String) : []);
    return allowedItems(continuity)
      .filter((item) => item.required && !selected.has(`${item.type}::${item.target_ref}`))
      .map(({ type, target_ref, label }) => ({ type, target_ref, label }));
  }

  function acceptedPresentation(reviewState) {
    if (String(reviewState || '') !== 'accepted_pending_approved_continuity') return null;
    return {
      buttonLabel: 'Draft Accepted',
      instruction: 'Draft acceptance is complete. Review the established events and reveals below, then select Commit Approved Continuity.'
    };
  }

  return { defaultSelection, missingRequired, acceptedPresentation };
});

