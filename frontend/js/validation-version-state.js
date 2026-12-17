(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.ItalusValidationVersionState = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  function isStale({ selectedGenerationId, review, validation }) {
    const selected = String(selectedGenerationId || '');
    const currentReview = review && typeof review === 'object' ? review : {};
    const currentValidation = validation && typeof validation === 'object' ? validation : {};
    const context = currentValidation.validator_context && typeof currentValidation.validator_context === 'object'
      ? currentValidation.validator_context
      : {};

    const reviewGenerationId = String(currentReview.generation_id || '');
    const validationGenerationId = String(currentValidation.generation_id || '');
    const currentVersionId = String(currentReview.current_version_id || '');
    const validatedVersionId = String(context.current_content_version_id || '');
    const reviewedHash = String(currentReview.current_content_sha256 || '');
    const validatedHash = String(context.candidate_content_sha256 || '');

    if (
      !selected || !reviewGenerationId || !validationGenerationId
      || reviewGenerationId !== selected || validationGenerationId !== selected
      || !currentVersionId || !validatedVersionId
      || !reviewedHash || !validatedHash || reviewedHash !== validatedHash
    ) return true;

    if (currentVersionId === validatedVersionId) return false;

    const terminalEvent = currentReview.terminal_event && typeof currentReview.terminal_event === 'object'
      ? currentReview.terminal_event
      : {};
    const eventMetadata = terminalEvent.metadata && typeof terminalEvent.metadata === 'object'
      ? terminalEvent.metadata
      : {};
    const acceptance = eventMetadata.acceptance_validation && typeof eventMetadata.acceptance_validation === 'object'
      ? eventMetadata.acceptance_validation
      : {};
    const parents = Array.isArray(terminalEvent.parent_version_ids)
      ? terminalEvent.parent_version_ids.map((item) => String(item || ''))
      : [];
    const acceptedFromExactValidation = currentReview.terminal === true
      && String(currentReview.review_state || '') === 'accepted_pending_approved_continuity'
      && String(terminalEvent.version_id || '') === currentVersionId
      && parents.includes(validatedVersionId)
      && String(acceptance.validated_content_version_id || '') === validatedVersionId
      && String(acceptance.validated_content_sha256 || '') === validatedHash;

    return !acceptedFromExactValidation;
  }

  return { isStale };
});
