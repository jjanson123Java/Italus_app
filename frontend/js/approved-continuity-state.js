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

  function reopenDisabled({ busy, readOnly, upstreamCorrectionLocked, reopening } = {}) {
    return Boolean(busy || readOnly || upstreamCorrectionLocked || reopening);
  }

  function downstreamRefreshPresentation(refresh) {
    const value = refresh && typeof refresh === 'object' ? refresh : {};
    const status = String(value.status || '').toLowerCase();
    const count = Array.isArray(value.refreshed_chapters) ? value.refreshed_chapters.length : 0;
    if (status === 'compiled') {
      return {
        tone: 'success',
        title: 'Later Chapter Knowledge Updated',
        message: `${count} compatible planned chapter${count === 1 ? '' : 's'} refreshed automatically. No Chapter Plan or draft was changed.`
      };
    }
    if (status === 'review_required') {
      const stopped = value.stopped_at || {};
      const position = Number(stopped.book_number) > 0 && Number(stopped.chapter_number) > 0
        ? `Book ${Number(stopped.book_number)}, Chapter ${Number(stopped.chapter_number)}`
        : 'the next planned chapter';
      return {
        tone: 'warning',
        title: 'Later Chapter Review Needed',
        message: `${position} may be affected by this correction. Its plan and draft were preserved unchanged.`
      };
    }
    if (status === 'error') {
      return {
        tone: 'warning',
        title: 'Continuity Saved; Knowledge Refresh Needs Retry',
        message: String(value.message || 'Approved Continuity is safely committed. Retry Update Chapter Knowledge for the affected chapter.')
      };
    }
    return null;
  }

  return {
    defaultSelection,
    missingRequired,
    acceptedPresentation,
    reopenDisabled,
    downstreamRefreshPresentation
  };
});

