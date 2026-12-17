(function generationProgressModule(global) {
  'use strict';

  const PHASE_LABELS = Object.freeze({
    preparing_provider_request: 'Preparing provider request',
    composition_started: 'Composition pass 1',
    composition_completed: 'Checking composition',
    editorial_started: 'Editorial pass 2',
    editorial_completed: 'Checking editorial revision',
    word_count_repair_started: 'Word-count repair',
    word_count_repair_completed: 'Checking word-count repair',
    bounded_repair_started: 'Bounded prose repair',
    bounded_repair_completed: 'Checking bounded repair',
    committing_provider_receipt: 'Recording provider receipt',
    validation_handoff: 'Starting validation',
    semantic_review: 'Local validation',
    completed: 'Completed'
  });

  function viewModel(result) {
    const payload = result && typeof result === 'object' ? result : {};
    const progress = payload.progress && typeof payload.progress === 'object'
      ? payload.progress : {};
    const status = String(payload.status || '').toLowerCase();
    const phase = String(progress.phase || 'preparing_provider_request').toLowerCase();
    const rawPercent = Number(payload.overall_percent);
    const percent = status === 'completed'
      ? 100
      : Math.max(4, Math.min(99, Number.isFinite(rawPercent) ? Math.round(rawPercent) : 4));
    return {
      visible: status === 'running' || status === 'completed',
      status,
      phase,
      phase_label: PHASE_LABELS[phase]
        || phase.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase()),
      message: String(progress.author_message || 'Italus is preparing the provider workflow.'),
      percent
    };
  }

  global.ItalusGenerationProgress = Object.freeze({ viewModel });
}(window));
