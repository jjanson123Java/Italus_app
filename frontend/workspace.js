(function () {
  const params = new URLSearchParams(window.location.search);
  const projectId = params.get('project_id');
  const legacyMode = params.get('mode') || 'workspace';
  const approvedContinuityState = window.ItalusApprovedContinuityState;

  const state = {
    bootstrap: null,
    activeSection: 'dashboard',
    activeBookNumber: 1,
    activeChapterNumber: 1,
    projectRuntimeContext: null,
    projectRuntimeContextLoading: false,
    projectRuntimeContextApprovalLoading: false,
    bookPlan: null,
    bookPlanLoading: false,
    bookPlanSaving: false,
    bookPlanApprovalLoading: false,
    bookPlanBookNumber: 1,
    bookRuntimeContext: null,
    bookRuntimeContextLoading: false,
    bookRuntimeContextByBook: {},
    dashboardBookKnowledgeRefreshNeeded: true,
    bookScope: null,
    bookScopeCatalog: null,
    bookScopeLoading: false,
    bookScopeSaving: false,
    bookScopeBookNumber: 1,
    bookScopeQuery: '',
    bookScopeIncludeFuture: false,
    bookScopeError: '',
    chapterPlan: null,
    chapterPlanBookCatalog: null,
    chapterPlanEventCandidates: null,
    chapterPlanPossibleDirections: null,
    chapterPlanLoading: false,
    chapterPlanSaving: false,
    chapterPlanBookNumber: 1,
    chapterPlanChapterNumber: 1,
    chapterPlanEventQuery: '',
    chapterPlanAnchorEventId: '',
    chapterPlanEffectiveScope: null,
    chapterPlanAmendCatalog: null,
    chapterPlanAmendQuery: '',
    chapterPlanIntentQuery: '',
    chapterPlanIntentResult: null,
    chapterPlanIntentLoading: false,
    storyControls: null,
    plannerRevealCatalog: null,
    storyControlSaving: false,
    chapterKnowledgePack: null,
    chapterKnowledgePackLoading: false,
    chapterBookKnowledgeCompileLoading: false,
    chapterKnowledgePackError: '',
    chapterPlanDraft: null,
    chapterPlanDirectionsLoading: false,
    chapterPlanBeatSuggestionsLoading: false,
    chapterPlanBeatSuggestionsMessage: '',
    chapterPlanOptionalBeatsOpen: false,
    chapterPlanDirectionsQueried: false,
    chapterPlanAmendLoading: false,
    chapterPlanAmendQueried: false,
    chapterPlanSavedNotice: '',
    chapterPlanDraftDirty: false,
    chapterPlannerDraftVersion: 0,
    chapterKnowledgePackRequestToken: 0,
    chapterEventSequenceDefaultAppliedKey: '',
    plannerViewModes: { book_plan: 'default', chapter_planner: 'default', library: 'default' },
    authorLibrary: null,
    authorLibraryLoading: false,
    providerWorkspaceSummary: null,
    providerWorkspaceSummaryLoading: false,
    providerProjectModelSaving: false,
    authorReviewGenerationOptions: [],
    authorReviewGenerationOptionsLoading: false,
    authorReviewPreloadGenerationId: '',
    authorReviewPreloadPromise: null,
    authorReviewGenerationId: '',
    authorReviewVersionHistory: [],
    authorReviewSelectedVersionId: '',
    authorReviewValidation: null,
    authorReviewStatus: null,
    authorReviewClassification: null,
    authorReviewContinuity: null,
    authorReviewContinuitySelection: [],
    authorReviewLoading: false,
    authorReviewSaving: false,
    authorReviewPendingAction: '',
    authorReviewLocalProgress: null,
    authorReviewLocalOutcome: null,
    authorReviewLocalProgressTimer: null,
    authorReviewGenerationProgress: null,
    authorReviewGenerationProgressTimer: null,
    authorReviewEscalationProgress: null,
    authorReviewEscalationProgressTimer: null,
    authorReviewEditorDraft: null,
    authorReviewResolutionSaving: false,
    authorReviewSemanticValidationRunning: false,
    authorReviewSemanticRefreshTimer: null,
    authorReviewSemanticRefreshGenerationId: '',
    authorReviewSemanticRefreshAttempts: 0,
    authorReviewSemanticValidationIdempotencyKey: '',
    authorReviewEscalationStatus: null,
    authorValidationReportDirty: false,
    approvedContinuitySaving: false,
    approvedContinuityRefreshResult: null,
    approvedContinuityReopening: false,
    authorReviewError: '',
    approvedContinuityError: '',
    generationReadiness: null,
    generationReadinessLoading: false,
    generationInteractionPending: false,
    generationExecuting: false,
    generationRequestKind: '',
    generationResult: null,
    generationFailure: null,
    generationError: '',
    generationBookNumber: 1,
    generationChapterNumber: 1,
    generationIdempotencyKey: ''
  };

  let authorValidationReportWindow = null;
  let authorValidationReportMonitor = null;

  const plannerViewPreferenceStorageKey = 'italus.workspace.plannerViewModes.v1';
  const plannerViewTargets = ['book_plan', 'chapter_planner', 'library'];
  const plannerViewModeValues = ['default', 'collapse', 'expand'];

  const workspaceJsVersion = 'workspace-editorial-observation-disclosure-v2-20261210';
  console.info(`[ITALUS] ${workspaceJsVersion} loaded`);
  const plannerIntentVersion = 'workspace-planner-intent-model-v1-20260817';
  console.info(`[ITALUS] ${plannerIntentVersion} loaded`);
  const chapterKnowledgePackVersion = 'workspace-chapter-knowledge-pack-v1-20260817';
  console.info(`[ITALUS] ${chapterKnowledgePackVersion} loaded`);
  const gatePanelNavigationVersion = 'workspace-gate-panel-navigation-v2-20260708';
  console.info(`[ITALUS] ${gatePanelNavigationVersion} loaded`);
  const providerStatusVersion = 'workspace-provider-authority-v1-20260902';
  console.info(`[ITALUS] ${providerStatusVersion} loaded`);
  const runtimeStoragePreviewVersion = 'workspace-runtime-storage-preview-20260708';
  console.info(`[ITALUS] ${runtimeStoragePreviewVersion} loaded`);
  const primary34AuthorReviewUiVersion = 'workspace-candidate-validation-author-review-v2-20260919';
  console.info(`[ITALUS] ${primary34AuthorReviewUiVersion} loaded`);
  const primary35ProvenanceClassificationUiVersion = 'workspace-primary35-provenance-classification-ui-v1-20260906';
  console.info(`[ITALUS] ${primary35ProvenanceClassificationUiVersion} loaded`);
  const primary36ApprovedContinuityUiVersion = 'workspace-primary36d-approved-continuity-ui-v1-20260907';
  console.info(`[ITALUS] ${primary36ApprovedContinuityUiVersion} loaded`);
  const primary40bWorkspaceGenerationCutoverVersion = 'workspace-primary40b-generation-cutover-v1-20260908';
  console.info(`[ITALUS] ${primary40bWorkspaceGenerationCutoverVersion} loaded`);
  const candidateValidationReviewUxVersion = 'workspace-candidate-validation-author-facing-report-v2d-20260920';
  console.info(`[ITALUS] ${candidateValidationReviewUxVersion} loaded`);

  const modeLabel = document.getElementById('workspace-mode');
  const runtimeLog = document.getElementById('runtime-log');
  const mainPanel = document.getElementById('workspace-main-panel');
  const heading = document.getElementById('workspace-heading');

  const modeNames = {
    new: 'New Project',
    open: 'Existing Project',
    archive: 'Archived Project',
    workspace: 'Workspace'
  };

  document.addEventListener('DOMContentLoaded', init);
  document.addEventListener('italus:themechange', () => renderAuthorValidationReport());
  window.addEventListener('message', (event) => {
    if (event.origin !== window.location.origin || event.source !== authorValidationReportWindow) return;
    const payload = event.data || {};
    if (payload.type !== 'italus:validation-report-locate') return;
    const editor = document.getElementById('author-review-content');
    if (!editor) return;
    const start = Math.max(0, Number(payload.start_offset) || 0);
    const requestedEnd = Math.max(start, Number(payload.end_offset) || start);
    const end = Math.min(editor.value.length, requestedEnd);
    editor.focus();
    editor.setSelectionRange(Math.min(start, end), end);
    editor.scrollIntoView({ block: 'center', behavior: 'smooth' });
    setLog(`Located validation evidence in draft text at characters ${Math.min(start, end)}–${end}.`);
  });

  async function init() {
    restorePlannerViewPreferences();
    bindSidebar();
    bindTopMenu();
    bindRuntimeGateNavigation();
    bindChapterPlannerDelegatedActions();

    if (!projectId) {
      renderNoProject();
      return;
    }

    await loadWorkspace(projectId);
  }

  async function loadWorkspace(id) {
    setLog(`Opening ${id}…`);
    try {
      const bootstrap = await apiFetch(`/api/project/${encodeURIComponent(id)}/workspace/bootstrap`);
      state.bootstrap = bootstrap;
      const activePosition = bootstrap.active_position || {};
      state.activeBookNumber = Math.max(1, Number(activePosition.book_number || 1));
      state.activeChapterNumber = Math.max(1, Number(activePosition.chapter_number || 1));
      state.bookPlanBookNumber = state.activeBookNumber;
      state.bookScopeBookNumber = state.activeBookNumber;
      state.chapterPlanBookNumber = state.activeBookNumber;
      state.chapterPlanChapterNumber = state.activeChapterNumber;
      state.generationBookNumber = state.activeBookNumber;
      state.generationChapterNumber = state.activeChapterNumber;
      state.activeSection = 'dashboard';

      applyMenuState(bootstrap);
      renderSection('dashboard');

      // Populate template-specific Library navigation after the Dashboard paints.
      // This preserves the lightweight bootstrap path while making the full
      // Library menu available after a hard refresh without requiring a Library click first.
      void ensureAuthorLibrary()
        .then(() => {
          if (state.activeSection === 'dashboard') renderSection('dashboard');
        })
        .catch((error) => setLog(`Library navigation unavailable: ${error.message}`));

      setLog(`Project workspace ready for ${id}. Validation & Review is available for completed provider-generated drafts.`);
    } catch (error) {
      renderError(`Project workspace failed to open: ${error.message}`);
      setLog(`Project workspace could not open for ${id}: ${error.message}`);
    }
  }

  function bindSidebar() {
    const explorer = document.querySelector('.project-explorer');
    if (!explorer) return;

    explorer.querySelectorAll('[data-workspace-section]').forEach((button) => {
      // Do not rely on the native disabled property here.
      // Some browsers/extensions can expose it as read-only on mixed elements,
      // and a disabled button will not fire click events needed for explanations.
      button.removeAttribute('disabled');
      button.dataset.workspaceEnabled = button.dataset.workspaceEnabled || 'true';
      button.setAttribute('aria-disabled', button.dataset.workspaceEnabled === 'false' ? 'true' : 'false');
    });

    explorer.addEventListener('click', (event) => {
      const button = event.target.closest('[data-workspace-section]');
      if (!button || !explorer.contains(button)) return;

      event.preventDefault();

      const sectionId = button.dataset.workspaceSection || 'dashboard';
      const enabled = button.dataset.workspaceEnabled !== 'false';

      if (!enabled) {
        const reason = button.dataset.disabledReason || 'This workspace function is not enabled yet.';
        setLog(reason);
        renderDisabled(button.textContent.trim() || labelFor(sectionId), reason);
        return;
      }

      renderSection(sectionId);
      setLog(`Opened ${button.textContent.trim() || labelFor(sectionId)}.`);
    });
  }

  function bindTopMenu() {
    for (const name of ['ledger', 'settings']) {
      const menu = document.getElementById(name + '-nav');
      const trigger = document.getElementById(name + '-trigger');
      const options = document.getElementById(name + '-options');

      function closeMenu() {
        if (options.hidden) return;
        if (name === 'settings') closeWorkspaceViewMenu();
        options.hidden = true;
        trigger.setAttribute('aria-expanded', 'false');
      }

      trigger.addEventListener('click', event => {
        event.preventDefault();
        if (!options.hidden) {
          closeMenu();
          return;
        }
        options.hidden = false;
        trigger.setAttribute('aria-expanded', 'true');
        options.querySelector('button').focus();
      });
      options.addEventListener('click', event => {
        const command = event.target.closest('[data-ledger-section], [data-top-menu], [data-workspace-section]');
        if (!command || command.dataset.topMenu === 'view') return;
        closeMenu();
        trigger.focus();
        if (command.dataset.ledgerSection) renderSection(command.dataset.ledgerSection);
        if (command.dataset.workspaceSection) renderSection(command.dataset.workspaceSection);
      });
      menu.addEventListener('focusout', event => {
        if (!menu.contains(event.relatedTarget)) closeMenu();
      });
      document.addEventListener('click', event => {
        if (!menu.contains(event.target)) closeMenu();
      });
      menu.addEventListener('keydown', event => {
        if (event.key !== 'Escape' || options.hidden) return;
        event.preventDefault();
        const view = document.getElementById('workspace-view-menu-panel');
        if (name === 'settings' && !view.hidden) {
          closeWorkspaceViewMenu();
          document.getElementById('workspace-view-trigger').focus();
        } else {
          closeMenu();
          trigger.focus();
        }
      });
    }
    document.querySelectorAll('[data-top-menu]').forEach((link) => {
      link.addEventListener('click', (event) => {
        const menu = link.dataset.topMenu;
        if (link.classList.contains('disabled-link')) {
          event.preventDefault();
          closeWorkspaceViewMenu();
          const futureMenuMessages = {
            engine: 'Engine will show generation activity, token usage, and generation cost when AI generation is enabled.',
            generate: 'Generation will become available when Italus can prepare the chapter’s current knowledge, connect to the selected writing engine, and safely return a draft for review.',
            validation: 'Validation will become available when generated chapters can be checked against the project’s Canon, Book Knowledge, and Chapter Knowledge.'
          };
          setLog(futureMenuMessages[menu] || `${labelFor(menu)} is not available yet.`);
          return;
        }

        if (menu !== 'file') {
          event.preventDefault();
        }

        if (menu === 'view') {
          toggleWorkspaceViewMenu();
          return;
        }

        closeWorkspaceViewMenu();
        if (menu === 'project') renderSection('dashboard');
        if (menu === 'engine') renderSection('engine');
        if (menu === 'generate') renderSection('generation');
        if (menu === 'validation') renderSection('validation');
        if (menu === 'settings') renderSection('settings');
      });
    });

    document.querySelectorAll('[data-view-submenu-trigger]').forEach((button) => {
      button.addEventListener('click', (event) => {
        event.preventDefault();
        event.stopPropagation();
        const target = String(button.dataset.viewSubmenuTrigger || '');
        toggleWorkspaceViewSubmenu(target);
      });
    });

    document.querySelectorAll('[data-planner-view-target][data-planner-view-mode]').forEach((button) => {
      button.addEventListener('click', (event) => {
        event.preventDefault();
        event.stopPropagation();

        const target = String(button.dataset.plannerViewTarget || '');
        const mode = String(button.dataset.plannerViewMode || 'default');
        if (!plannerViewTargets.includes(target)) return;
        if (!plannerViewModeValues.includes(mode)) return;

        state.plannerViewModes[target] = mode;
        persistPlannerViewPreferences();
        updatePlannerViewMenuSelection(target);
        applyPlannerViewMode(target, mode === 'default');

        const plannerLabel = target === 'book_plan' ? 'Book Planner' : (target === 'chapter_planner' ? 'Chapter Planner' : 'Library');
        const modeLabel = mode === 'collapse' ? 'Collapse All' : (mode === 'expand' ? 'Expand All' : 'Default');
        setLog(`${plannerLabel} view set to ${modeLabel}. This View preference is saved in this browser.`);
      });
    });

    document.addEventListener('click', (event) => {
      const menu = document.querySelector('.workspace-view-menu');
      if (menu && !menu.contains(event.target)) closeWorkspaceViewMenu();
    });

    updatePlannerViewMenuSelection('book_plan');
    updatePlannerViewMenuSelection('chapter_planner');
    updatePlannerViewMenuSelection('library');
  }

  function restorePlannerViewPreferences() {
    try {
      const raw = window.localStorage.getItem(plannerViewPreferenceStorageKey);
      if (!raw) return;
      const saved = JSON.parse(raw);
      if (!saved || typeof saved !== 'object' || Array.isArray(saved)) return;

      plannerViewTargets.forEach((target) => {
        const mode = String(saved[target] || '');
        if (plannerViewModeValues.includes(mode)) {
          state.plannerViewModes[target] = mode;
        }
      });
    } catch (error) {
      console.warn('[ITALUS] Planner View preferences could not be restored.', error);
    }
  }

  function persistPlannerViewPreferences() {
    const saved = Object.fromEntries(
      plannerViewTargets.map((target) => [
        target,
        plannerViewModeValues.includes(String((state.plannerViewModes || {})[target] || ''))
          ? String(state.plannerViewModes[target])
          : 'default'
      ])
    );
    try {
      window.localStorage.setItem(plannerViewPreferenceStorageKey, JSON.stringify(saved));
    } catch (error) {
      console.warn('[ITALUS] Planner View preferences could not be saved.', error);
    }
  }

  async function rememberWorkspacePosition(bookNumber, chapterNumber, { rerender = true } = {}) {
    const manifest = (state.bootstrap || {}).manifest || {};
    const nextBook = Math.min(
      Math.max(1, Number(bookNumber || 1)),
      Math.max(1, Number(manifest.book_count || 1))
    );
    const nextChapter = Math.min(
      Math.max(1, Number(chapterNumber || 1)),
      Math.max(1, Number(manifest.chapters_per_book || 1))
    );
    state.activeBookNumber = nextBook;
    state.activeChapterNumber = nextChapter;
    state.bookPlanBookNumber = nextBook;
    state.bookScopeBookNumber = nextBook;
    state.generationBookNumber = nextBook;
    state.generationChapterNumber = nextChapter;
    try {
      const saved = await apiFetch(`/api/project/${encodeURIComponent(projectId)}/workspace/position`, {
        method: 'PUT',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify({ book_number: nextBook, chapter_number: nextChapter })
      });
      if (state.bootstrap) state.bootstrap.active_position = saved;
      if (state.authorLibrary) state.authorLibrary.active_position = saved;
      if (rerender && ['dashboard', 'books', 'chapters'].includes(state.activeSection)) {
        renderSection(state.activeSection);
      }
      setLog(`Active writing position set to ${chapterCompactText(nextBook, nextChapter)}.`);
      return saved;
    } catch (error) {
      setLog(`Active writing position could not be saved: ${error.message || error}`);
      return null;
    }
  }

  function toggleWorkspaceViewMenu() {
    const trigger = document.getElementById('workspace-view-trigger');
    const panel = document.getElementById('workspace-view-menu-panel');
    if (!trigger || !panel) return;

    const willOpen = panel.hidden === true;
    panel.hidden = !willOpen;
    trigger.setAttribute('aria-expanded', willOpen ? 'true' : 'false');

    if (!willOpen) {
      closeWorkspaceViewSubmenus();
    } else {
      setLog('View controls are available for Book Planner, Chapter Planner, and Library.');
    }
  }

  function closeWorkspaceViewMenu() {
    const trigger = document.getElementById('workspace-view-trigger');
    const panel = document.getElementById('workspace-view-menu-panel');
    if (!panel || panel.hidden) return;
    panel.hidden = true;
    trigger?.setAttribute('aria-expanded', 'false');
    closeWorkspaceViewSubmenus();
  }

  function closeWorkspaceViewSubmenus(exceptTarget = '') {
    document.querySelectorAll('[data-view-submenu-trigger]').forEach((button) => {
      const target = String(button.dataset.viewSubmenuTrigger || '');
      if (target === exceptTarget) return;
      button.setAttribute('aria-expanded', 'false');
      const options = document.querySelector(`[data-view-submenu-options="${CSS.escape(target)}"]`);
      if (options) options.hidden = true;
    });
  }

  function toggleWorkspaceViewSubmenu(target) {
    const button = document.querySelector(`[data-view-submenu-trigger="${CSS.escape(target)}"]`);
    const options = document.querySelector(`[data-view-submenu-options="${CSS.escape(target)}"]`);
    if (!button || !options) return;

    const willOpen = options.hidden === true;
    closeWorkspaceViewSubmenus(target);
    options.hidden = !willOpen;
    button.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
  }

  function updatePlannerViewMenuSelection(target) {
    const mode = String((state.plannerViewModes || {})[target] || 'default');
    document.querySelectorAll(`[data-planner-view-target="${CSS.escape(target)}"]`).forEach((button) => {
      const selected = String(button.dataset.plannerViewMode || '') === mode;
      button.classList.toggle('active', selected);
      button.setAttribute('aria-pressed', selected ? 'true' : 'false');
    });
  }

  function plannerDisclosureNodes(target) {
    if (!mainPanel) return [];
    if (target === 'book_plan') {
      return Array.from(mainPanel.querySelectorAll([
        '.planner-book-plan-unified details.planner-book-canon-embedded',
        '.planner-book-plan-unified details.planner-selected-summary',
        '.planner-book-plan-unified details.book-canon-category'
      ].join(', ')));
    }
    if (target === 'chapter_planner') {
      return Array.from(mainPanel.querySelectorAll('details.chapter-planner-card'));
    }
    if (target === 'library') {
      return Array.from(mainPanel.querySelectorAll('details.library-author-section'));
    }
    return [];
  }

  function applyPlannerViewMode(target, restoreDefault = false) {
    const nodes = plannerDisclosureNodes(target);
    if (!nodes.length) return;

    nodes.forEach((node) => {
      if (!Object.prototype.hasOwnProperty.call(node.dataset, 'viewDefaultOpen')) {
        node.dataset.viewDefaultOpen = node.open === true ? 'true' : 'false';
      }
    });

    const mode = String((state.plannerViewModes || {})[target] || 'default');
    nodes.forEach((node) => {
      if (mode === 'collapse') {
        node.open = false;
      } else if (mode === 'expand') {
        node.open = true;
      } else if (restoreDefault) {
        node.open = node.dataset.viewDefaultOpen === 'true';
      }
    });
  }

  function bindRuntimeGateNavigation() {
    if (!mainPanel) return;

    mainPanel.addEventListener('click', (event) => {
      const trigger = event.target.closest('[data-runtime-gate-section]');
      if (!trigger || !mainPanel.contains(trigger)) return;

      event.preventDefault();

      const targetSection = trigger.dataset.runtimeGateSection || 'dashboard';
      const gateLabel = trigger.dataset.runtimeGateLabel || 'Runtime Gate';
      const targetLabel = trigger.dataset.runtimeGateTargetLabel || labelFor(targetSection);

      renderSection(targetSection);
      setLog(`${gateLabel}: opened ${targetLabel} for review. No project data was changed.`);
    });
  }



  function refreshChapterSelectedCountFromDom() {
    if (!mainPanel) return;
    const canonCount = mainPanel.querySelectorAll('[data-chapter-canon-ref]:checked').length;
    const eventCount = mainPanel.querySelectorAll('#chapter-event-sequence-list [data-chapter-event-ref]:checked').length;
    const target = document.getElementById('chapter-selected-summary-count');
    if (target) target.textContent = `${canonCount} Canon · ${eventCount} sequenced events`;
  }

  function refreshChapterAvailabilityCountsFromDom() {
    if (!mainPanel) return;
    const availableCanonCount = mainPanel.querySelectorAll('#chapter-available-canon-list [data-chapter-canon-row]').length;
    const availableEventCount = mainPanel.querySelectorAll('#chapter-event-available-list [data-chapter-event-row]').length;
    const canonTarget = document.getElementById('chapter-available-canon-count');
    const eventTarget = document.getElementById('chapter-available-event-count');
    if (canonTarget) canonTarget.textContent = `${availableCanonCount} available for this chapter`;
    if (eventTarget) eventTarget.textContent = `${availableEventCount} available for this chapter`;
  }

  function syncChapterPlannerEmptyStates() {
    const states = [
      ['chapter-selected-summary-body', '[data-chapter-canon-row]', 'Nothing selected for this chapter yet.'],
      ['chapter-available-canon-list', '[data-chapter-canon-row]', 'No additional characters or locations are available from Canon for This Book.'],
      ['chapter-event-sequence-list', '[data-chapter-event-row]', 'No events sequenced yet.'],
      ['chapter-event-available-list', '[data-chapter-event-row]', 'No additional Canon events are available.']
    ];
    states.forEach(([containerId, rowSelector, emptyMessage]) => {
      const container = document.getElementById(containerId);
      if (!container) return;
      const hasRows = Boolean(container.querySelector(rowSelector));
      const note = container.querySelector('.workspace-disabled-note');
      if (hasRows && note) note.remove();
      if (!hasRows && !note) {
        const empty = document.createElement('div');
        empty.className = 'workspace-disabled-note';
        empty.textContent = emptyMessage;
        container.appendChild(empty);
      }
    });
  }

  function moveChapterCanonRow(recordId, toSelected) {
    if (!mainPanel || !recordId) return;
    const row = mainPanel.querySelector(`[data-chapter-canon-row="${CSS.escape(recordId)}"]`);
    const selectedFlag = row?.querySelector('[data-chapter-canon-ref]');
    const batchBox = row?.querySelector('[data-chapter-canon-batch-ref]');
    const selectedContainer = document.getElementById('chapter-selected-summary-body');
    const availableContainer = document.getElementById('chapter-available-canon-list');
    if (!row || !selectedFlag || !selectedContainer || !availableContainer) return;
    selectedFlag.checked = toSelected;
    if (batchBox) batchBox.checked = false;
    row.classList.toggle('is-selected', toSelected);
    const povWrap = row.querySelector('[data-chapter-pov-wrap]');
    const pov = row.querySelector('[data-chapter-pov-ref]');
    if (povWrap) povWrap.hidden = !toSelected;
    if (!toSelected && pov) pov.checked = false;
    const actionButton = row.querySelector('[data-chapter-canon-add], [data-chapter-canon-return]');
    if (actionButton) {
      actionButton.textContent = toSelected ? 'Return' : 'Add to Chapter';
      actionButton.classList.toggle('primary-action', !toSelected);
      actionButton.classList.toggle('secondary-action', toSelected);
      actionButton.removeAttribute(toSelected ? 'data-chapter-canon-add' : 'data-chapter-canon-return');
      actionButton.setAttribute(toSelected ? 'data-chapter-canon-return' : 'data-chapter-canon-add', recordId);
    }
    (toSelected ? selectedContainer : availableContainer).appendChild(row);
    syncChapterPlannerEmptyStates();
    refreshChapterSelectedCountFromDom();
    refreshChapterAvailabilityCountsFromDom();
    markChapterPlannerDraftDirty();
  }

  function moveChapterEventCard(recordId, toSequence) {
    if (!mainPanel || !recordId) return;
    const row = mainPanel.querySelector(`[data-chapter-event-row="${CSS.escape(recordId)}"]`);
    const checkbox = row?.querySelector('[data-chapter-event-ref]');
    const controls = row?.querySelector('.chapter-event-controls');
    const sequence = document.getElementById('chapter-event-sequence-list');
    const available = document.getElementById('chapter-event-available-list');
    if (!row || !checkbox || !sequence || !available) return;
    checkbox.checked = toSequence;
    const batchBox = row.querySelector('[data-chapter-event-batch-ref]');
    if (batchBox) batchBox.checked = false;
    row.classList.toggle('is-selected', toSequence);
    if (controls) controls.hidden = !toSequence;
    const actionButton = row.querySelector('[data-event-add], [data-event-return]');
    if (actionButton) {
      actionButton.textContent = toSequence ? 'Return' : 'Add to Chapter';
      actionButton.removeAttribute(toSequence ? 'data-event-add' : 'data-event-return');
      actionButton.setAttribute(toSequence ? 'data-event-return' : 'data-event-add', recordId);
    }
    (toSequence ? sequence : available).appendChild(row);
    syncChapterPlannerEmptyStates();
    refreshChapterSelectedCountFromDom();
    refreshChapterAvailabilityCountsFromDom();
    markChapterPlannerDraftDirty();
  }

  function bindChapterPlannerDelegatedActions() {
    if (!mainPanel || mainPanel.dataset.chapterPlannerDelegatedBound === 'true') return;
    mainPanel.dataset.chapterPlannerDelegatedBound = 'true';
    mainPanel.addEventListener('click', (event) => {
      if (state.activeSection !== 'chapter_planner') return;

      const canonAdd = event.target.closest('[data-chapter-canon-add]');
      if (canonAdd) {
        event.preventDefault();
        moveChapterCanonRow(String(canonAdd.dataset.chapterCanonAdd || ''), true);
        return;
      }
      const canonReturn = event.target.closest('[data-chapter-canon-return]');
      if (canonReturn) {
        event.preventDefault();
        moveChapterCanonRow(String(canonReturn.dataset.chapterCanonReturn || ''), false);
        return;
      }
      const canonBatch = event.target.closest('[data-chapter-canon-batch-action]');
      if (canonBatch) {
        event.preventDefault();
        const action = String(canonBatch.dataset.chapterCanonBatchAction || '');
        const selectedContainer = document.getElementById('chapter-selected-summary-body');
        const availableContainer = document.getElementById('chapter-available-canon-list');

        if (action === 'return_all') {
          const selectedCanonRows = Array.from(
            selectedContainer?.querySelectorAll('[data-chapter-canon-row]') || []
          );
          const sequencedEventRows = Array.from(
            document.getElementById('chapter-event-sequence-list')
              ?.querySelectorAll('[data-chapter-event-row]') || []
          );

          if (!selectedCanonRows.length && !sequencedEventRows.length) return;

          const confirmed = window.confirm(
            `Return all chapter selections? This will return ${selectedCanonRows.length} Canon selection(s) ` +
            `and ${sequencedEventRows.length} sequenced event(s) from this chapter. ` +
            'This changes only the on-screen Chapter Plan draft until you press Save Chapter Plan. ' +
            'Existing Chapter Knowledge remains unchanged until you prepare it again.'
          );
          if (!confirmed) return;

          selectedCanonRows.forEach((row) =>
            moveChapterCanonRow(String(row.dataset.chapterCanonRow || ''), false)
          );
          sequencedEventRows.forEach((row) =>
            moveChapterEventCard(String(row.dataset.chapterEventRow || ''), false)
          );
          return;
        }

        const boxes = action === 'add_selected'
          ? Array.from(availableContainer?.querySelectorAll('[data-chapter-canon-batch-ref]:checked') || [])
          : Array.from(selectedContainer?.querySelectorAll('[data-chapter-canon-batch-ref]:checked') || []);
        boxes.forEach((box) =>
          moveChapterCanonRow(String(box.dataset.chapterCanonBatchRef || ''), action === 'add_selected')
        );
        return;
      }

      const eventBatch = event.target.closest('[data-chapter-event-batch-action]');
      if (eventBatch) {
        event.preventDefault();
        const action = String(eventBatch.dataset.chapterEventBatchAction || '');
        const container = action === 'add_selected'
          ? document.getElementById('chapter-event-available-list')
          : document.getElementById('chapter-event-sequence-list');
        const boxes = Array.from(container?.querySelectorAll('[data-chapter-event-batch-ref]:checked') || []);
        boxes.forEach((box) =>
          moveChapterEventCard(String(box.dataset.chapterEventBatchRef || ''), action === 'add_selected')
        );
        return;
      }

      const add = event.target.closest('[data-event-add]');
      if (add) {
        event.preventDefault();
        moveChapterEventCard(String(add.dataset.eventAdd || ''), true);
        return;
      }
      const remove = event.target.closest('[data-event-return]');
      if (remove) {
        event.preventDefault();
        moveChapterEventCard(String(remove.dataset.eventReturn || ''), false);
        return;
      }
      const move = event.target.closest('[data-event-move]');
      if (move) {
        event.preventDefault();
        const row = move.closest('[data-chapter-event-row]');
        if (!row) return;
        if (move.dataset.eventMove === 'up' && row.previousElementSibling) {
          row.parentElement.insertBefore(row, row.previousElementSibling);
        }
        if (move.dataset.eventMove === 'down' && row.nextElementSibling) {
          row.parentElement.insertBefore(row.nextElementSibling, row);
        }
        // Event order is author-controlled. Synchronize the derived opening
        // placement with the first sequenced event without editing narrative
        // objectives, semantic event roles, or knowledge relationships.
        const ordered = Array.from(
          document.querySelectorAll('#chapter-event-sequence-list [data-chapter-event-row]')
        );
        ordered.forEach((eventRow, index) => {
          const eventId = String(eventRow.dataset.chapterEventRow || '');
          const placementControl = eventRow.querySelector(
            `[data-chapter-event-position="${CSS.escape(eventId)}"]`
          );
          if (!placementControl) return;
          if (index === 0) {
            placementControl.value = 'opening';
          } else if (placementControl.value === 'opening') {
            placementControl.value = 'early';
          }
        });
        refreshChapterSelectedCountFromDom();
        markChapterPlannerDraftDirty();
      }
    });
  }


  function applyMenuState(bootstrap) {
    const items = flattenMenu(bootstrap.workspace_menu || []);

    document.querySelectorAll('[data-workspace-section]').forEach((button) => {
      const item = items[button.dataset.workspaceSection];
      if (!item) return;

      const enabled = item.enabled !== false;
      button.dataset.workspaceEnabled = enabled ? 'true' : 'false';
      button.classList.toggle('workspace-disabled', !enabled);
      button.setAttribute('aria-disabled', enabled ? 'false' : 'true');

      // Keep disabled items clickable so Workspace Activity can explain why.
      // Avoid assigning to button.disabled; the reported browser error was:
      // "TypeError: Cannot assign to read only property" from workspace.js.
      button.removeAttribute('disabled');

      if (!enabled) {
        const authorDisabledReasons = {
          author_voice: 'Author Voice is derived from chapters committed to Approved Continuity.',
          validation: 'Validation will become available when generated chapters can be checked against the project’s Canon, Book Knowledge, and Chapter Knowledge.',
          output: 'Export will become available after manuscript generation and author review are enabled.',
          archive: 'This archived project is read-only.'
        };
        const reason = authorDisabledReasons[button.dataset.workspaceSection]
          || item.disabled_reason
          || 'This workspace function is not available yet.';
        button.dataset.disabledReason = reason;
        button.title = reason;
      } else {
        delete button.dataset.disabledReason;
        button.removeAttribute('title');
      }
    });

    const generateTopMenu = document.querySelector('[data-top-menu="generate"]');
    if (generateTopMenu) {
      const enabled = bootstrap && bootstrap.read_only !== true;
      generateTopMenu.classList.toggle('disabled-link', !enabled);
      generateTopMenu.setAttribute('aria-disabled', enabled ? 'false' : 'true');
      generateTopMenu.title = enabled
        ? 'Generate one project-local chapter candidate using the configured provider after readiness passes and you confirm the billable call.'
        : 'Generation is unavailable for archived projects.';
    }

    const validationTopMenu = document.querySelector('[data-top-menu="validation"]');
    if (validationTopMenu) {
      const enabled = bootstrap && bootstrap.validation_enabled === true;
      validationTopMenu.classList.toggle('disabled-link', !enabled);
      validationTopMenu.setAttribute('aria-disabled', enabled ? 'false' : 'true');
      validationTopMenu.title = enabled
        ? 'Review generated chapter candidates, inspect validation results, and record author accept, edit, or reject decisions.'
        : 'Validation & Review is not available for this project state.';
    }
  }


  function generationPositionFromState(bootstrap) {
    const manifest = (bootstrap && bootstrap.manifest) || {};
    const maxBooks = Math.max(1, Number(manifest.book_count || 1));
    const maxChapters = Math.max(1, Number(manifest.chapters_per_book || 1));
    const bookNumber = Math.min(
      maxBooks,
      Math.max(1, Number(state.generationBookNumber || state.chapterPlanBookNumber || 1))
    );
    const chapterNumber = Math.min(
      maxChapters,
      Math.max(1, Number(state.generationChapterNumber || state.chapterPlanChapterNumber || 1))
    );
    return { bookNumber, chapterNumber, maxBooks, maxChapters };
  }

  function generationIdempotencyKey(bookNumber, chapterNumber) {
    const existing = String(state.generationIdempotencyKey || '').trim();
    if (existing) return existing;
    let nonce = '';
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
      nonce = window.crypto.randomUUID();
    } else {
      nonce = `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    }
    const key = `italus-primary40b-${projectId}-b${bookNumber}-c${chapterNumber}-${nonce}`;
    state.generationIdempotencyKey = key.slice(0, 256);
    return state.generationIdempotencyKey;
  }

  function generationErrorMessage(error) {
    const detail = error && error.detail && typeof error.detail === 'object'
      ? error.detail
      : null;
    const code = String((detail && detail.code) || (error && error.code) || '');
    const structuredMessage = String((detail && detail.message) || '').trim();
    if (code === 'H5_COMPOSITION_TRUNCATED') {
      return `${structuredMessage || 'The composition pass reached the provider output limit.'} ` +
        'No new candidate or validation cards were created. The prior review draft and its cards remain selected.';
    }
    if (structuredMessage) return structuredMessage;
    const raw = error && error.message !== undefined ? error.message : error;
    if (raw && typeof raw === 'object') {
      return String(raw.message || raw.code || JSON.stringify(raw));
    }
    return String(raw || 'Generation request failed.');
  }

  async function loadGenerationReadiness(bootstrap, { render = true } = {}) {
    if (state.generationReadinessLoading) return state.generationReadiness;
    const position = generationPositionFromState(bootstrap);
    state.generationBookNumber = position.bookNumber;
    state.generationChapterNumber = position.chapterNumber;
    state.generationReadinessLoading = true;
    state.generationError = '';
    try {
      state.generationReadiness = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/generation-readiness` +
        `?book_number=${encodeURIComponent(position.bookNumber)}` +
        `&chapter_number=${encodeURIComponent(position.chapterNumber)}`,
        { cache: 'no-store' }
      );
      return state.generationReadiness;
    } catch (error) {
      state.generationReadiness = null;
      state.generationError = generationErrorMessage(error);
      return null;
    } finally {
      state.generationReadinessLoading = false;
      if (render && state.activeSection === 'generation') {
        renderGenerationPanel(bootstrap, { refresh: false });
      }
    }
  }

  function generationReadinessMarkup(readiness) {
    if (!readiness) {
      return `<div class="workspace-disabled-note">${
        state.generationReadinessLoading
          ? 'Checking project-local generation readiness…'
          : escapeHtml(state.generationError || 'Generation readiness has not been checked yet.')
      }</div>`;
    }

    const enabled = readiness.generation_enabled === true
      && readiness.provider_execution_enabled === true
      && ((readiness.production_runtime || {}).control_plane === 'project_local_primary40a')
      && ((readiness.production_runtime || {}).legacy_fallback_allowed === false);
    const blockers = Array.isArray(readiness.blockers) ? readiness.blockers : [];
    const blockerMarkup = blockers.length
      ? `<ul>${blockers.map((item) => `<li>${escapeHtml(item.message || item.check || item.code || 'Blocked')}</li>`).join('')}</ul>`
      : '<p>No readiness blockers reported.</p>';

    return `
      <section class="workspace-section-card">
        <h3>${enabled ? 'Ready to Generate' : 'Generation Blocked'}</h3>
        <dl class="workspace-definition-list compact">
          ${definition('Control Plane', String((readiness.production_runtime || {}).control_plane || '—'))}
          ${definition('Project-Local Runtime', enabled ? 'Ready' : 'Blocked')}
          ${definition('Legacy Fallback', (readiness.production_runtime || {}).legacy_fallback_allowed === false ? 'Disabled' : 'Unexpected')}
          ${definition('Provider Execution', readiness.provider_execution_enabled === true ? 'Ready' : 'Blocked')}
        </dl>
        ${blockerMarkup}
      </section>
    `;
  }

  async function executeWorkspaceGeneration(bootstrap, options = {}) {
    if (state.generationExecuting || state.generationInteractionPending) return;

    const replacement = options.replacement === true;
    const replacementForGenerationId = replacement
      ? String(options.replacementForGenerationId || state.authorReviewGenerationId || '').trim()
      : '';
    if (replacement && !replacementForGenerationId) {
      state.authorReviewError = 'Replacement generation requires the rejected generation identity.';
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || bootstrap || {});
      return;
    }
    const renderExecutionState = async ({ reloadReview = false } = {}) => {
      if (state.activeSection === 'generation') {
        renderGenerationPanel(bootstrap, { refresh: false });
        return;
      }
      if (state.activeSection === 'validation') {
        if (reloadReview) {
          await renderAuthorReviewPanel(
            (state.bootstrap || {}).manifest || {},
            {},
            state.bootstrap || bootstrap || {}
          );
        } else {
          paintAuthorReviewPanel(
            (state.bootstrap || {}).manifest || {},
            state.bootstrap || bootstrap || {}
          );
        }
      }
    };

    state.generationInteractionPending = true;
    state.generationRequestKind = replacement ? 'replacement' : 'chapter';
    const initiatingButton = replacement
      ? document.getElementById('author-review-generate-replacement')
      : document.getElementById('generation-execute');
    if (initiatingButton) {
      initiatingButton.disabled = true;
      initiatingButton.textContent = 'Preparing provider request…';
    }

    const readiness = await loadGenerationReadiness(bootstrap, { render: false });
    const runtime = (readiness || {}).production_runtime || {};
    const allowed = readiness
      && readiness.generation_enabled === true
      && readiness.provider_execution_enabled === true
      && runtime.control_plane === 'project_local_primary40a'
      && runtime.legacy_fallback_allowed === false;

    if (!allowed) {
      const blockers = Array.isArray((readiness || {}).blockers) ? readiness.blockers : [];
      const reasons = blockers.map((item) =>
        String(item.message || item.check || item.code || '').trim()
      ).filter(Boolean);
      const detail = reasons.length
        ? reasons.join(' | ')
        : (state.generationError || 'Generation readiness is unavailable or disabled.');
      state.generationError = `Generation blocked: ${detail}`;
      state.generationInteractionPending = false;
      state.generationRequestKind = '';
      if (replacement) state.authorReviewError = state.generationError;
      setLog(state.generationError);
      await renderExecutionState();
      return;
    }

    const position = generationPositionFromState(bootstrap);
    const priorFailureWarning = state.generationFailure?.freshAttemptRequired === true
      ? ' The prior provider attempt has no complete immutable receipt and will not be replayed. This confirmation creates a new billable attempt. The provider may still report a charge for the prior attempt.'
      : '';
    const confirmed = window.confirm(
      `${replacement ? 'Generate a replacement draft for' : 'Generate'} ` +
      `${chapterCompactText(position.bookNumber, position.chapterNumber)}? ` +
      'This will make a separate billable provider call using the project-bound provider/model and current immutable pricing. ' +
      (replacement
        ? 'The rejected draft remains in provenance and the replacement will receive a new generation identity.'
        : 'The returned candidate will remain subject to Validation & Review.') +
      priorFailureWarning
    );
    if (!confirmed) {
      state.generationInteractionPending = false;
      state.generationRequestKind = '';
      setLog('Generation cancelled before provider execution.');
      await renderExecutionState();
      return;
    }

    state.generationExecuting = true;
    state.generationInteractionPending = false;
    state.generationRequestKind = replacement ? 'replacement' : 'chapter';
    state.generationError = '';
    state.generationFailure = null;
    if (replacement) state.authorReviewError = '';
    state.generationResult = null;
    await renderExecutionState();

    const idempotencyKey = generationIdempotencyKey(position.bookNumber, position.chapterNumber);
    state.authorReviewGenerationProgress = {
      status: 'running', progress: {
        phase: 'preparing_provider_request', phase_index: 1, phase_total: 8,
        author_message: 'Italus is preparing the project-bound provider request and immutable billing identity.'
      }
    };
    paintWorkspaceGenerationProgress();
    pollProviderGenerationProgress(idempotencyKey);
    try {
      const result = await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/generation/execute`,
        {
          method: 'POST',
          headers: {
            Accept: 'application/json',
            'Content-Type': 'application/json',
            'Idempotency-Key': idempotencyKey
          },
          body: JSON.stringify({
            book_number: position.bookNumber,
            chapter_number: position.chapterNumber,
            ...(replacement
              ? { replacement_for_generation_id: replacementForGenerationId }
              : {})
          })
        }
      );
      state.generationResult = result;
      state.authorReviewGenerationProgress = {
        status: 'completed', overall_percent: 100,
        progress: {
          phase: 'completed', phase_index: 8, phase_total: 8,
          author_message: 'The provider workflow, local validation, card reconciliation, and immutable receipts completed.'
        }
      };
      if (state.activeSection === 'validation') {
        paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
        await new Promise((resolve) => window.setTimeout(resolve, 500));
      }
      state.generationIdempotencyKey = '';
      state.authorReviewGenerationId = String(result.generation_id || '');
      state.authorReviewGenerationOptions = mergeAuthorReviewGenerationOptions(
        [authorReviewGenerationOptionFromResult(result)],
        state.authorReviewGenerationOptions
      );
      state.authorReviewValidation = null;
      state.authorReviewStatus = null;
      state.authorReviewClassification = null;
      state.authorReviewContinuity = null;
      state.authorReviewContinuitySelection = [];
      state.authorReviewError = '';
      state.approvedContinuityError = '';
      if (state.authorReviewGenerationId) {
        void preloadAuthorReviewForGeneration(result);
      }
      const qualityGate = result.generation_quality_gate || {};
      const proseFailed = qualityGate.passed === false;
      setLog(
        `${replacement ? 'Replacement generation' : 'Generation'} completed for ` +
        `${chapterCompactText(position.bookNumber, position.chapterNumber)}. ` +
        (proseFailed
          ? 'The returned prose failed deterministic writing checks. The candidate remains available to edit, revalidate, or reject; acceptance is blocked until validation passes. '
          : '') +
        `Candidate ${result.generation_id || 'created'} is ready for Validation & Review.`
      );
    } catch (error) {
      state.generationError = generationErrorMessage(error);
      const failureDetail = error && error.detail && typeof error.detail === 'object'
        ? error.detail
        : {};
      const failureDetails = failureDetail.details && typeof failureDetail.details === 'object'
        ? failureDetail.details
        : {};
      const priorIntent = failureDetails.intent && typeof failureDetails.intent === 'object'
        ? failureDetails.intent
        : {};
      const priorReconciliation = priorIntent.reconciliation && typeof priorIntent.reconciliation === 'object'
        ? priorIntent.reconciliation
        : {};
      const terminalFailureCode = String(failureDetail.code || priorReconciliation.code || '').trim();
      const terminalFailureAllowsNewAttempt = failureDetails.new_attempt_allowed === true
        || ['H5_COMPOSITION_TRUNCATED', 'H5_COMPOSITION_EMPTY'].includes(terminalFailureCode);
      if (terminalFailureAllowsNewAttempt) {
        state.generationIdempotencyKey = '';
      }
      state.generationFailure = {
        code: String((error && error.code) || ((error && error.detail) || {}).code || ''),
        message: state.generationError,
        freshAttemptRequired: failureDetails.fresh_confirmation_required === true,
        possiblePriorCharge: failureDetails.possible_prior_charge === true
      };
      if (replacement) state.authorReviewError = state.generationError;
      setLog(
        `Generation did not complete: ${state.generationError}. ` +
        (terminalFailureAllowsNewAttempt
          ? 'The failed billable attempt remains recorded. If you choose Generate again, Italus will ask for confirmation and create a separate provider attempt.'
          : 'Italus retained the execution identity because the provider outcome still requires reconciliation; no automatic replay will occur.')
      );
    } finally {
      if (state.authorReviewGenerationProgressTimer) window.clearTimeout(state.authorReviewGenerationProgressTimer);
      state.authorReviewGenerationProgressTimer = null;
      state.generationExecuting = false;
      state.generationInteractionPending = false;
      state.generationRequestKind = '';
      await renderExecutionState({ reloadReview: Boolean(state.generationResult?.generation_id) });
    }
  }

  async function executeReplacementGeneration(bootstrap) {
    const validation = state.authorReviewValidation || {};
    const review = state.authorReviewStatus || {};
    const context = validation.validator_context || {};
    if (review.terminal !== true || String(review.review_state || '') !== 'rejected') {
      state.authorReviewError = 'A replacement draft is available only after this candidate has been rejected.';
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || bootstrap || {});
      return;
    }

    const bookNumber = Number(context.book_number || 0);
    const chapterNumber = Number(context.chapter_number || 0);
    if (bookNumber < 1 || chapterNumber < 1) {
      state.authorReviewError = 'The rejected candidate does not have a valid book/chapter position.';
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || bootstrap || {});
      return;
    }

    state.generationBookNumber = bookNumber;
    state.generationChapterNumber = chapterNumber;
    state.generationReadiness = null;
    state.generationError = '';
    state.generationIdempotencyKey = '';
    await executeWorkspaceGeneration(bootstrap, {
      replacement: true,
      replacementForGenerationId: String(validation.generation_id || state.authorReviewGenerationId || '')
    });
  }

  function workspaceGenerationProgressMarkup(progressResult) {
    const generationProgressApi = window.ItalusGenerationProgress;
    const view = generationProgressApi
      ? generationProgressApi.viewModel(progressResult || {})
      : { visible: false };
    return view.visible
      ? `<div class="workspace-local-validation-progress workspace-provider-progress workspace-provider-generation-progress" role="status" aria-live="polite">
          ${view.status === 'running' ? '<span class="workspace-local-validation-spinner" aria-hidden="true"></span>' : ''}
          <span class="workspace-local-validation-copy"><strong>Generation progress · ${escapeHtml(view.phase_label)}</strong>
            ${escapeHtml(view.message)}
            <span class="workspace-local-validation-meter" role="progressbar" aria-label="Generation progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${view.percent}"><span style="width:${view.percent}%"></span></span>
            <small>${view.percent}% complete</small>
          </span>
        </div>`
      : '';
  }

  function paintWorkspaceGenerationProgress() {
    const region = document.getElementById('workspace-generation-progress-region');
    if (!region) return;
    region.innerHTML = workspaceGenerationProgressMarkup(
      state.authorReviewGenerationProgress || {}
    );
  }

  async function renderGenerationPanel(bootstrap, { refresh = true } = {}) {
    setHeading('Generate');
    try {
      await ensureAuthorLibrary(true);
    } catch (error) {
      state.generationError = `Chapter names could not be loaded: ${generationErrorMessage(error)}`;
    }
    const position = generationPositionFromState(bootstrap);
    const generationChapterItems = ((((state.authorLibrary || {}).universal || {}).chapters || {}).items || []);
    const generationBookItems = ((((state.authorLibrary || {}).universal || {}).books || {}).items || []);
    const positionChapterItem = generationChapterItems.find((chapter) =>
      Number(chapter.book_number || 0) === Number(position.bookNumber)
      && Number(chapter.chapter_number || 0) === Number(position.chapterNumber)
    ) || {};
    const positionChapter = {
      title: String(positionChapterItem.chapter_title || '').trim(),
      decorator: chapterDecoratorValue(positionChapterItem.chapter_decorator)
    };
    const manifest = (bootstrap && bootstrap.manifest) || {};
    const readOnly = bootstrap && bootstrap.read_only === true;
    const readiness = state.generationReadiness;
    const runtime = (readiness || {}).production_runtime || {};
    const generationBusy = state.generationExecuting || state.generationInteractionPending;
    const canExecute = !readOnly
      && positionChapterItem.generation_locked !== true
      && !generationBusy
      && readiness
      && readiness.generation_enabled === true
      && readiness.provider_execution_enabled === true
      && runtime.control_plane === 'project_local_primary40a'
      && runtime.legacy_fallback_allowed === false;
    const result = state.generationResult || {};
    const draft = result.draft || {};
    const provider = result.provider || {};
    const usage = result.usage || {};
    const reviewPreparing = Boolean(
      result.generation_id
      && state.authorReviewPreloadGenerationId === String(result.generation_id)
    );
    const resultMarkup = result.generation_id
      ? window.ItalusGenerationCandidate.render(
          {
            generation_id: result.generation_id,
            provider,
            usage,
            draft,
            review_preparing: reviewPreparing
          },
          { escapeHtml, formatNumber: number }
        )
      : '';

    const generationProgressMarkup = workspaceGenerationProgressMarkup(
      state.authorReviewGenerationProgress || {}
    );

    mainPanel.innerHTML = `
      <div class="workspace-content">
        <p class="placeholder">
          Generate a chapter candidate through the project-local Primary 40 runtime. Italus checks the complete
          readiness gate before the author can confirm a billable provider call. No legacy generation fallback is used.
        </p>

        <section class="workspace-section-card">
          <h3>Generation Position</h3>
          ${chapterIdentityMarkup(position.bookNumber, position.chapterNumber, positionChapter, 'surface')}
          <div class="generation-position-grid">
            <label class="generation-position-field">
              <span>Book</span>
              <select id="generation-book-number" ${readOnly || generationBusy ? 'disabled' : ''}>
                ${Array.from({ length: position.maxBooks }, (_, index) => index + 1)
                  .map((bookNumber) => {
                    const bookItem = generationBookItems.find((item) => Number(item.book_number || 0) === bookNumber) || {};
                    const title = String(bookItem.title || '').trim();
                    return `<option value="${bookNumber}" ${bookNumber === position.bookNumber ? 'selected' : ''}>${escapeHtml(`Book ${bookNumber}${title ? ` — ${title}` : ''}`)}</option>`;
                  }).join('')}
              </select>
            </label>
            <label class="generation-position-field">
              <span>Chapter</span>
              <select id="generation-chapter-number" ${readOnly || generationBusy ? 'disabled' : ''}>
                ${Array.from({ length: position.maxChapters }, (_, index) => index + 1)
                  .map((chapterNumber) => {
                    const item = generationChapterItems.find((chapter) =>
                      Number(chapter.book_number || 0) === Number(position.bookNumber)
                      && Number(chapter.chapter_number || 0) === Number(chapterNumber)
                    ) || {};
                    const savedTitle = String(item.chapter_title || '').trim();
                    const locked = item.generation_locked === true;
                    const reopened = item.continuity_reopening === true;
                    const label = `Chapter ${chapterNumber}${savedTitle ? ` · ${savedTitle}` : ''}${reopened ? ' — Correction in progress' : locked ? ' — Approved Continuity' : ''}`;
                    return `
                      <option value="${chapterNumber}" ${chapterNumber === position.chapterNumber ? 'selected' : ''} ${locked ? 'disabled' : ''}>
                        ${escapeHtml(label)}
                      </option>
                    `;
                  }).join('')}
              </select>
            </label>
          </div>
          ${positionChapterItem.continuity_reopening === true ? '<div class="workspace-warning-note"><strong>Correction in progress:</strong> Edit and revalidate the existing accepted draft. New provider generation remains blocked until it is accepted and recommitted.</div>' : positionChapterItem.continuity_locked === true ? '<div class="workspace-success-note"><strong>Approved Continuity:</strong> This chapter is locked against new generation. Its manuscript and history remain available in Validation &amp; Review and the Ledger.</div>' : ''}
          <div class="workspace-generation-action-layout">
            <div class="workspace-actions">
              <button type="button" id="generation-check-readiness" ${generationBusy ? 'disabled' : ''}>
                ${state.generationReadinessLoading ? 'Checking…' : 'Check Readiness'}
              </button>
              <button type="button" id="generation-execute" class="primary-button primary-action" ${canExecute ? '' : 'disabled'}>
                ${state.generationExecuting ? 'Generating…' : (state.generationInteractionPending ? 'Preparing provider request…' : 'Generate Chapter Candidate')}
              </button>
            </div>
            <div id="workspace-generation-progress-region">${generationProgressMarkup}</div>
          </div>
        </section>

        ${generationReadinessMarkup(readiness)}
        ${state.generationError ? `<div class="workspace-disabled-note">${escapeHtml(state.generationError)}</div>` : ''}
        ${resultMarkup}
      </div>
    `;

    const bookInput = document.getElementById('generation-book-number');
    const chapterInput = document.getElementById('generation-chapter-number');
    const resetPosition = () => {
      state.generationBookNumber = Number(bookInput?.value || 1);
      state.generationChapterNumber = Number(chapterInput?.value || 1);
      void rememberWorkspacePosition(state.generationBookNumber, state.generationChapterNumber, { rerender: false });
      state.generationReadiness = null;
      state.generationResult = null;
      state.generationError = '';
      state.generationIdempotencyKey = '';
      state.authorReviewGenerationProgress = null;
      renderGenerationPanel(bootstrap, { refresh: true });
    };
    bookInput?.addEventListener('change', resetPosition);
    chapterInput?.addEventListener('change', resetPosition);
    document.getElementById('generation-check-readiness')?.addEventListener(
      'click',
      () => void loadGenerationReadiness(bootstrap)
    );
    document.getElementById('generation-execute')?.addEventListener(
      'click',
      () => void executeWorkspaceGeneration(bootstrap)
    );
    document.getElementById('generation-open-review')?.addEventListener('click', () => {
      renderSection('validation');
    });

    if (refresh && !state.generationReadinessLoading && !state.generationReadiness) {
      void loadGenerationReadiness(bootstrap);
    }
  }

  function renderSection(sectionId) {
    const bootstrap = state.bootstrap;
    if (!bootstrap) {
      renderNoProject();
      return;
    }

    const nextSection = sectionId || 'dashboard';
    if (state.activeSection === 'dashboard' && nextSection !== 'dashboard') {
      state.dashboardBookKnowledgeRefreshNeeded = true;
    }
    state.activeSection = nextSection;

    document.querySelectorAll('[data-workspace-section]').forEach((button) => {
      button.classList.toggle('active', button.dataset.workspaceSection === state.activeSection);
    });

    const manifest = bootstrap.manifest || {};
    const budget = bootstrap.budget_plan || {};
    const wizard = bootstrap.wizard_state || {};
    const context = bootstrap.project_context || {};
    const summary = bootstrap.summary || {};

    const viewMap = {
      dashboard: () => {
        renderDashboard(manifest, budget, wizard, bootstrap);
        if (state.dashboardBookKnowledgeRefreshNeeded && !state.bookRuntimeContextLoading) {
          void loadBookRuntimeContextStatus();
        }
      },
      manuscript_plan: () => renderManuscriptPlan(manifest, budget, wizard, summary),
      budget_plan: () => { void renderBudgetPlan(budget, manifest); },
      book_ledger: () => {
        setHeading('Book Ledger');
        void window.ItalusBookLedger.mount(mainPanel, projectId, state.bookPlanBookNumber);
      },
      budget_ledger: () => {
        setHeading('Budget Ledger');
        void window.ItalusBudgetLedger.mount(mainPanel, projectId);
      },
      books: () => { void renderAuthorLibrary('books', bootstrap); },
      chapters: () => { void renderAuthorLibrary('chapters', bootstrap); },
      scenes: () => { void renderAuthorLibrary('scenes', bootstrap); },
      events: () => { void renderAuthorLibraryByRecordId('events', bootstrap); },
      characters: () => { void renderAuthorLibraryByRecordId('characters', bootstrap); },
      author_canon: () => renderAuthorCanon(bootstrap),
      project_runtime_context: () => renderProjectRuntimeContext(bootstrap),
      book_canon: () => { state.activeSection = 'book_plan'; renderBookPlan(bootstrap); },
      book_plan: () => renderBookPlan(bootstrap),
      chapter_planner: () => {
        renderChapterPlanner(bootstrap);
        if (state.chapterPlan && !state.chapterKnowledgePackLoading) {
          void loadChapterKnowledgePackStatus();
        }
      },
      generation: () => { void renderGenerationPanel(bootstrap); },
      engine: () => { void renderEnginePanel(); },
      book_runtime_context: () => renderBookRuntimeContext(bootstrap),
      settings: () => { void renderSettings(manifest, context, bootstrap); },
      provider_status: () => { void renderProviderStatusPanel(manifest, bootstrap); },
      runtime_storage_preview: () => renderRuntimeStoragePreview(manifest, context, bootstrap),
      archive: () => renderArchiveView(manifest, wizard),
      author_voice: () => { void renderAuthorVoicePanel(); },
      validation: () => { void renderAuthorReviewPanel(manifest, context, bootstrap); },
      output: () => renderExportReadinessPanel(manifest, context, bootstrap)
    };

    if (state.activeSection.startsWith('library__')) {
      void renderAuthorLibrary(state.activeSection.slice('library__'.length), bootstrap);
      return;
    }

    const renderer = viewMap[state.activeSection] || viewMap.dashboard;
    renderer();
  }

  async function renderAuthorVoicePanel() {
    setHeading("Author's Voice");
    mainPanel.innerHTML = `
      <section class="workspace-panel author-voice-panel">
        <p class="eyebrow">Accepted Book Voice</p>
        <h2>Author's Voice</h2>
        <p>Italus learns a compact style signature only from chapters you accepted and committed to Approved Continuity. Your manuscript prose remains in Approved Continuity and is never copied into this profile.</p>
        <div class="workspace-loading"><span class="workspace-spinner" aria-hidden="true"></span> Reading accepted chapter signatures…</div>
      </section>`;
    try {
      const selectedGeneration = String(state.authorReviewGenerationId || '').trim();
      const voiceUrl = `/api/projects/${encodeURIComponent(projectId)}/author-voice${selectedGeneration ? `?generation_id=${encodeURIComponent(selectedGeneration)}` : ''}`;
      const result = await apiFetch(voiceUrl);
      const sync = result.sync || {};
      const projection = result.projection || {};
      const books = Array.isArray(sync.books) ? sync.books : [];
      const insightByBook = new Map((Array.isArray(result.book_insights) ? result.book_insights : []).map((item) => [Number(item.book_number), item]));
      const baseline = sync.designated_baseline || null;
      const genre = projection.declared_genre || {};
      mainPanel.innerHTML = `
        <section class="workspace-panel author-voice-panel">
          <p class="eyebrow">Accepted Book Voice</p>
          <h2>Author's Voice</h2>
          <p>The finished prose you approve defines this project's voice. Italus stores compact measurements and guidance, while Approved Continuity remains the only source of accepted manuscript text.</p>
          <div class="workspace-stats author-voice-stats">
            ${statCard('Accepted Chapters', String(sync.active_signature_count || 0))}
            ${statCard('Declared Genre', labelFor(genre.genre || 'Not set'))}
            ${statCard('Project Baseline', baseline ? `Book ${baseline.book_number}` : 'Not established')}
            ${statCard('Raw Prose Copied', 'No')}
          </div>
          <section class="author-voice-layers">
            <h3>Voice layers used for generation</h3>
            <ol>
              <li><strong>Core Author Voice</strong> — genre-neutral tendencies from completed book baselines.</li>
              <li><strong>Genre Adaptation</strong> — ${escapeHtml(genre.genre || 'the project genre')} from Project Settings, never guessed from prose.</li>
              <li><strong>Project Book Baseline</strong> — ${baseline ? `Book ${escapeHtml(String(baseline.book_number))}` : 'the first completed book will become the baseline automatically'}.</li>
              <li><strong>Current Book Tendency</strong> — accepted earlier chapters in the book being written.</li>
            </ol>
          </section>
          <section>
            <div class="workspace-section-heading"><div><h3>Books</h3><p>A book becomes eligible only when every planned chapter has Approved Continuity.</p></div></div>
            <div class="author-voice-book-list">
              ${books.map((book) => {
                const insight = insightByBook.get(Number(book.book_number)) || {};
                const confidence = insight.evidence_confidence || {};
                const accepted = insight.accepted_voice || {};
                const provisional = insight.provisional_draft || null;
                const tendencies = Array.isArray(accepted.creative_tendencies) ? accepted.creative_tendencies : [];
                const technical = insight.technical_details || {};
                const acceptedMetrics = technical.accepted_metrics || {};
                const provisionalMetrics = technical.provisional_metrics || {};
                return `
                <details class="workspace-stat-card author-voice-book">
                  <summary>
                    <span class="author-voice-book-summary-copy">
                      <span>BOOK ${escapeHtml(String(book.book_number))}</span>
                      <strong>${escapeHtml(String(book.committed_chapters))} of ${escapeHtml(String(book.expected_chapters))} chapters</strong>
                      <small>${escapeHtml(confidence.label || (book.voice_complete ? 'Established evidence' : 'Voice not established'))}</small>
                    </span>
                    <span class="author-voice-disclosure" aria-hidden="true">⌄</span>
                  </summary>
                  <div class="author-voice-book-body">
                    <section>
                      <h4>Accepted voice</h4>
                      <p>${escapeHtml(accepted.message || 'Accepted voice will appear after a chapter enters Approved Continuity.')}</p>
                      ${confidence.message ? `<p class="author-voice-confidence"><strong>${escapeHtml(confidence.label || 'Evidence')}</strong> — ${escapeHtml(confidence.message)}</p>` : ''}
                      ${tendencies.length ? `<dl class="author-voice-tendencies">${tendencies.map((item) => `<div><dt>${escapeHtml(item.label || '')}</dt><dd>${escapeHtml(item.description || '')}</dd></div>`).join('')}</dl>` : '<p>No accepted creative tendencies are available yet.</p>'}
                    </section>
                    ${provisional ? `<section class="author-voice-provisional">
                      <h4>Current draft preview</h4>
                      <p>${escapeHtml(provisional.message || '')}</p>
                      ${(Array.isArray(provisional.creative_observations) ? provisional.creative_observations : []).length ? `<ul>${provisional.creative_observations.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>` : ''}
                    </section>` : ''}
                    <details class="author-voice-technical">
                      <summary>Technical details</summary>
                      <p>Compact measurements only. Manuscript prose remains in Approved Continuity.</p>
                      <dl>${Object.entries(acceptedMetrics).map(([key, value]) => `<div><dt>${escapeHtml(labelFor(key.replaceAll('_', ' ')))}</dt><dd>${escapeHtml(String(value))}</dd></div>`).join('')}</dl>
                      ${Object.keys(provisionalMetrics).length ? `<h5>Current draft measurements</h5><dl>${Object.entries(provisionalMetrics).map(([key, value]) => `<div><dt>${escapeHtml(labelFor(key.replaceAll('_', ' ')))}</dt><dd>${escapeHtml(String(value))}</dd></div>`).join('')}</dl>` : ''}
                    </details>
                    <button type="button" class="secondary" data-author-voice-baseline="${escapeHtml(String(book.book_number))}" ${book.voice_complete ? '' : 'disabled'}>
                      ${baseline && Number(baseline.book_number) === Number(book.book_number) ? 'Current baseline' : 'Use as project baseline'}
                    </button>
                  </div>
                </details>`;
              }).join('')}
            </div>
          </section>
          <div class="workspace-actions">
            <button type="button" id="author-voice-refresh" class="primary">Refresh from Approved Continuity</button>
          </div>
          <div id="author-voice-message" class="workspace-inline-notice" role="status"></div>
        </section>`;
      document.getElementById('author-voice-refresh')?.addEventListener('click', async () => {
        const message = document.getElementById('author-voice-message');
        if (message) message.textContent = 'Refreshing accepted chapter signatures…';
        try {
          await apiFetch(`/api/projects/${encodeURIComponent(projectId)}/author-voice/refresh`, { method: 'POST' });
          await renderAuthorVoicePanel();
        } catch (error) { if (message) message.textContent = error.message || String(error); }
      });
      mainPanel.querySelectorAll('[data-author-voice-baseline]').forEach((button) => {
        button.addEventListener('click', async () => {
          const bookNumber = Number(button.dataset.authorVoiceBaseline || 0);
          if (!bookNumber || button.disabled) return;
          button.disabled = true;
          try {
            await apiFetch(`/api/projects/${encodeURIComponent(projectId)}/author-voice/baseline`, {
              method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
              body: JSON.stringify({ book_number: bookNumber })
            });
            await renderAuthorVoicePanel();
          } catch (error) {
            const message = document.getElementById('author-voice-message');
            if (message) message.textContent = error.message || String(error);
            button.disabled = false;
          }
        });
      });
    } catch (error) {
      mainPanel.innerHTML = `<section class="workspace-panel"><h2>Author's Voice</h2><div class="workspace-error">${escapeHtml(error.message || String(error))}</div></section>`;
    }
  }

  async function renderEnginePanel() {
    setHeading('Engine');
    mainPanel.innerHTML = '<div class="workspace-content"><p class="placeholder">Loading the last engine check…</p></div>';
    let status;
    try {
      status = await apiFetch('/api/engine/local-semantic/status', { cache: 'no-store' });
    } catch (error) {
      mainPanel.innerHTML = `<div class="workspace-content"><section class="workspace-panel"><h3>Local Semantic Engine</h3><div class="workspace-author-review-error">${escapeHtml(error.message || String(error))}</div></section></div>`;
      return;
    }
    if (state.activeSection !== 'engine') return;
    const readiness = status.startup_readiness || {};
    const checkedAt = Date.parse(readiness.checked_at || '');
    const lastChecked = Number.isFinite(checkedAt)
      ? new Date(checkedAt).toLocaleString(undefined, {
          year: 'numeric', month: 'short', day: 'numeric',
          hour: 'numeric', minute: '2-digit', second: '2-digit', timeZoneName: 'short'
        })
      : readiness.checked ? 'Time unavailable' : 'Not checked yet';
    const ready = readiness.ready === true;
    const reason = String(readiness.reason || (status.configured ? 'not_checked' : 'local_model_not_configured'));
    const installed = readiness.model_installed === true;
    mainPanel.innerHTML = `<div class="workspace-content">
      <p class="placeholder">Manage the nonbillable local validator used by Save &amp; Revalidate.</p>
      <section class="workspace-panel">
        <h3>Ollama / Local Semantic Model</h3>
        <div class="workspace-author-review-check-grid">
          ${definition('Overall Status', ready ? 'READY' : 'NOT READY')}
          ${definition('Last checked', lastChecked)}
          ${definition('Ollama Reachable', readiness.service_reachable === true ? 'Yes' : 'No')}
          ${definition('Configured Model', status.model || 'Not configured')}
          ${definition('Model Installed', installed ? 'Yes' : 'No')}
          ${definition('Context Capacity', readiness.model_context_capacity || 'Unknown')}
          ${definition('Readiness Detail', reason)}
        </div>
        <div class="workspace-author-review-actions">
          <button type="button" id="engine-local-start" class="primary">Start Ollama &amp; Verify Model</button>
          <button type="button" id="engine-local-recheck">Recheck Status</button>
        </div>
        <div class="workspace-author-review-boundary"><strong>Local only:</strong> These controls do not call Claude or any billable provider. Starting Ollama verifies that the configured local semantic model is installed; the configured model is loaded when chapter-planning validation runs.</div>
      </section>
    </div>`;
    const run = async (path, label) => {
      const startButton = document.getElementById('engine-local-start');
      const checkButton = document.getElementById('engine-local-recheck');
      if (startButton) startButton.disabled = true;
      if (checkButton) checkButton.disabled = true;
      setLog(label);
      try {
        const result = await apiFetch(path, { method: 'POST', headers: { Accept: 'application/json' } });
        setLog(result.ready === true ? 'Local Ollama semantic engine is ready.' : `Local semantic engine is not ready: ${String(result.reason || 'unknown reason')}.`);
      } catch (error) {
        setLog(`Local semantic engine action failed: ${error.message || String(error)}`);
      }
      if (state.activeSection === 'engine') await renderEnginePanel();
    };
    document.getElementById('engine-local-start')?.addEventListener('click', () => { void run('/api/engine/local-semantic/start', 'Starting Ollama and verifying the configured model…'); });
    document.getElementById('engine-local-recheck')?.addEventListener('click', () => { void run('/api/engine/local-semantic/recheck', 'Rechecking Ollama model readiness…'); });
  }

  function renderDashboard(manifest, budget, wizard, bootstrap) {
    setHeading('Dashboard');

    const summary = bootstrap.summary || {};
    const runtimeContext = bootstrap.runtime_context || {};
    const projectContext = state.projectRuntimeContext || runtimeContext.project || {};
    const bookContext = state.bookRuntimeContext || runtimeContext.books || {};
    const bookKnowledgeDetailLoaded = Boolean(state.bookRuntimeContext);
    const bookKnowledgeStatusError = String(bookContext.status || '') === 'error';
    const bookKnowledgeStatusFresh = Boolean(
      bookKnowledgeDetailLoaded
      && !bookKnowledgeStatusError
      && state.dashboardBookKnowledgeRefreshNeeded !== true
      && state.bookRuntimeContextLoading !== true
    );
    const bookKnowledgeChecking = Boolean(
      state.dashboardBookKnowledgeRefreshNeeded === true
      || state.bookRuntimeContextLoading === true
    );
    const bookKnowledgeTargets = bookKnowledgeStatusFresh && Array.isArray(bookContext.targets)
      ? bookContext.targets
      : [];
    const actionableBookKnowledgeTargets = bookKnowledgeTargets.filter((target) =>
      target
      && target.compiler_ready === true
      && String(target.status || '').trim().toLowerCase() !== 'current'
    );
    const authorLibrary = state.authorLibrary || null;
    const libraryBooks = Array.isArray((((authorLibrary || {}).universal || {}).books || {}).items)
      ? (((authorLibrary || {}).universal || {}).books || {}).items
      : [];
    const libraryChapters = Array.isArray((((authorLibrary || {}).universal || {}).chapters || {}).items)
      ? (((authorLibrary || {}).universal || {}).chapters || {}).items
      : [];
    const libraryLoaded = Boolean(authorLibrary);
    const attention = [];

    const projectContextStatus = String(projectContext.status || 'not generated').replace(/_/g, ' ');
    let projectContextSummary = `${projectContextStatus} — project-wide Canon knowledge status.`;
    if (projectContext.artifact_current === true && projectContext.approval_fresh === true) {
      projectContextSummary = 'Current and approved — Project Context matches the project’s Canon and is ready to prepare Book Knowledge.';
    } else if (projectContext.artifact_current === true && String(projectContext.approval_status || '') === 'approval_required') {
      projectContextSummary = 'Current — Project Context matches the project’s Canon and is ready for your approval.';
    } else if (String(projectContext.status || '') === 'outdated') {
      projectContextSummary = 'Needs update — Canon changed after this Project Context was created. Update it, then approve the new version.';
    } else if (String(projectContext.status || '') === 'missing') {
      projectContextSummary = 'Ready to create — create Project Context after the required Canon is ready.';
    } else if (String(projectContext.status || '') === 'blocked') {
      projectContextSummary = 'Waiting on Canon — complete the required Canon before Project Context can be prepared.';
    }

    const projectedPosition = (authorLibrary || {}).active_position || (bootstrap || {}).active_position || {};
    const activeBookNumber = Number(projectedPosition.book_number || state.activeBookNumber || 1);
    const activeChapterNumber = Number(projectedPosition.chapter_number || state.activeChapterNumber || 1);
    const activeBook = libraryBooks.find((item) => Number(item.book_number) === activeBookNumber) || {};
    const activeChapter = libraryChapters.find((item) =>
      Number(item.book_number) === activeBookNumber
      && Number(item.chapter_number) === activeChapterNumber
    ) || null;
    const activeBookTitle = String(activeBook.title || '').trim();
    const activeBookDisplay = activeBookNumber
      ? `Book ${activeBookNumber}${activeBookTitle && activeBookTitle !== `Book ${activeBookNumber}` ? ` — ${activeBookTitle}` : ''}`
      : 'No Book Plan activity recorded';

    const bookPlanningSummary = !libraryLoaded
      ? 'Loading Book and Chapter planning summary…'
      : activeBookNumber
        ? `${activeBookDisplay} · ${bookPlanApprovalStatusLabel(activeBook.approval_status || 'not_ready')} · ${number(activeBook.planned_chapters)} / ${number(activeBook.target_chapters || manifest.chapters_per_book)} chapters planned`
        : 'No Book Plan or Chapter Plan activity is recorded yet.';

    const activeChapterSummary = !libraryLoaded
      ? 'Loading active planned Chapter…'
      : activeChapter
        ? `${chapterCompactText(activeChapter.book_number, activeChapter.chapter_number, activeChapter.chapter_title || activeChapter.title)} — ${chapterPlanningStatusLabel(activeChapter.status || 'draft')}`
        : `${chapterCompactText(activeBookNumber, activeChapterNumber)} — no saved Chapter Plan yet`;

    const planningCoverageSummary = !libraryLoaded
      ? 'Loading planning coverage…'
      : activeBookNumber
        ? `${number(activeBook.planned_chapters)} / ${number(activeBook.target_chapters || manifest.chapters_per_book)} chapters planned in Book ${activeBookNumber}`
        : `0 / ${number(manifest.chapters_per_book)} chapters planned`;
    const approvedContinuityCount = Number((authorLibrary || {}).approved_continuity_count || 0);
    const approvedContinuitySummary = approvedContinuityCount
      ? `${number(approvedContinuityCount)} chapter${approvedContinuityCount === 1 ? '' : 's'} Accepted and committed to Approved Continuity.`
      : 'No chapters have been accepted and committed to Approved Continuity yet.';

    const seriesName = String(manifest.series_name || manifest.project_name || 'This project').trim();
    const seriesPlanSummary = number(manifest.book_count) === 1
      ? 'This project is planned as 1 book.'
      : `${seriesName} is planned as a ${number(manifest.book_count)}-book series.`;

    const bookKnowledgeSummary = bookKnowledgeChecking
      ? `Checking current Book Knowledge status across ${number(manifest.book_count)} books…`
      : bookKnowledgeStatusError
        ? 'Book Knowledge status could not be refreshed. Open Book Knowledge and retry the status check.'
        : bookKnowledgeStatusFresh
          ? `${number(bookContext.current_count)} of ${number(bookContext.target_count || manifest.book_count)} books have current Book Knowledge. ${actionableBookKnowledgeTargets.length ? `${number(actionableBookKnowledgeTargets.length)} book(s) are ready to update now.` : 'No Book Knowledge currently needs updating.'} Book Knowledge combines the approved Canon and Book Plan for each book. It prepares that book for Chapter Planner and, once generation is enabled, for writing; it is not manuscript prose.`
          : `Book Knowledge combines the approved Canon and Book Plan for each book. It prepares each book for Chapter Planner and, once generation is enabled, for writing; it is not manuscript prose. Current status has not been checked in this Dashboard session yet.`;

    if (number(summary.attention_required_section_count) > 0) {
      attention.push(`${number(summary.attention_required_section_count)} Canon section(s) need author attention.`);
    }
    if (projectContext.artifact_current === false || String(projectContext.approval_status || '') === 'outdated') {
      attention.push('Project Context needs to be updated so Book Knowledge can stay current.');
    }

    if (libraryLoaded) {
      const approvalNeeded = libraryBooks
        .filter((item) => String(item.approval_status || '').trim().toLowerCase() === 'approval_required')
        .sort((a, b) => number(a.book_number) - number(b.book_number));
      const outdatedPlans = libraryBooks
        .filter((item) => String(item.approval_status || '').trim().toLowerCase() === 'outdated')
        .sort((a, b) => number(a.book_number) - number(b.book_number));
      const chapterIssues = libraryChapters
        .filter((item) => ['outdated', 'reconciliation_required'].includes(String(item.status || '').trim().toLowerCase()))
        .sort((a, b) =>
          number(a.book_number) - number(b.book_number)
          || number(a.chapter_number) - number(b.chapter_number)
        );

      if (approvalNeeded.length) {
        attention.push(`Book ${number(approvalNeeded[0].book_number)} Plan is ready for author approval.`);
      }
      if (outdatedPlans.length) {
        attention.push(`Book ${number(outdatedPlans[0].book_number)} Plan is outdated and needs review.`);
      }
      if (chapterIssues.length) {
        const issue = chapterIssues[0];
        attention.push(`${chapterCompactText(issue.book_number, issue.chapter_number)} planning needs review: ${chapterPlanningStatusLabel(issue.status || 'outdated')}.`);
      }
    }

    if (bookKnowledgeStatusError && !bookKnowledgeChecking) {
      attention.push('Book Knowledge status could not be refreshed. Open Book Knowledge and retry the status check.');
    }
    if (bookKnowledgeStatusFresh && actionableBookKnowledgeTargets.length) {
      const actionableMissing = actionableBookKnowledgeTargets.filter((target) =>
        String(target.status || '').trim().toLowerCase() === 'missing'
      );
      const actionableOutdated = actionableBookKnowledgeTargets.filter((target) =>
        String(target.status || '').trim().toLowerCase() === 'outdated'
      );
      const actionableOther = actionableBookKnowledgeTargets.length - actionableMissing.length - actionableOutdated.length;

      if (actionableMissing.length) {
        attention.push(`${number(actionableMissing.length)} book(s) are ready for Book Knowledge to be prepared.`);
      }
      if (actionableOutdated.length) {
        attention.push(`${number(actionableOutdated.length)} book(s) have Book Knowledge that is ready to update.`);
      }
      if (actionableOther > 0) {
        attention.push(`${number(actionableOther)} book(s) are ready for a Book Knowledge update.`);
      }
    }

    const attentionBody = attention.length
      ? `<ul class="workspace-author-attention-list">${attention.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`
      : `<div class="workspace-success-note">
          No project-wide issue is currently flagged. Book Planner, Chapter Planner, and Book Knowledge
          perform their detailed per-book checks when those pages are opened.
        </div>`;

    mainPanel.innerHTML = `
      <div class="workspace-content workspace-author-dashboard-phase-a">
        <section class="workspace-author-hero">
          <span class="workspace-author-eyebrow">CURRENT PROJECT</span>
          <h3>${escapeHtml(manifest.project_name || 'Untitled Project')}</h3>
          <p>
            Your author command center. This page summarizes project-wide readiness, the latest recorded
            planning position, and where to continue without replacing the dedicated working pages.
          </p>
        </section>

        <section class="workspace-author-dashboard-grid">
          <article class="workspace-author-summary-card">
            <h3>Project Progress</h3>
            <div class="workspace-author-metric-list">
              <div><strong>Author Canon</strong><span>${number(summary.completed_required_author_section_count)} / ${number(summary.required_author_section_count)} required sections complete</span></div>
              <div><strong>Project Context</strong><span>${escapeHtml(projectContextSummary)}</span></div>
              <div><strong>Book Planning</strong><span>${escapeHtml(bookPlanningSummary)}</span></div>
              <div><strong>Book Knowledge</strong><span>${escapeHtml(bookKnowledgeSummary)}</span></div>
            </div>
          </article>

          <article class="workspace-author-summary-card">
            <h3>Writing Position</h3>
            <div class="workspace-author-metric-list">
              <div><strong>Series Plan</strong><span>${escapeHtml(seriesPlanSummary)}</span></div>
              <div><strong>Active Planned Book</strong><span>${escapeHtml(activeBookDisplay)}</span></div>
              <div><strong>Active Planned Chapter</strong><span>${escapeHtml(activeChapterSummary)}</span></div>
              <div><strong>Planning Coverage</strong><span>${escapeHtml(planningCoverageSummary)}</span></div>
              <div><strong>Author-Accepted Chapters</strong><span>${escapeHtml(approvedContinuitySummary)}</span></div>
            </div>
          </article>
        </section>

        <section class="workspace-author-summary-card">
          <h3>Needs Attention</h3>
          ${attentionBody}
        </section>

        <section class="workspace-author-summary-card">
          <h3>Continue</h3>
          <p class="placeholder">Choose the dedicated page for the work you want to do next.</p>
          <div class="workspace-author-action-grid">
            <button type="button" class="workspace-author-action" data-dashboard-target="book_plan">Book Planner</button>
            <button type="button" class="workspace-author-action" data-dashboard-target="chapter_planner">Chapter Planner</button>
            <button type="button" class="workspace-author-action" data-dashboard-target="project_runtime_context">Project Context</button>
            <button type="button" class="workspace-author-action" data-dashboard-target="book_runtime_context">Book Knowledge</button>
            <button type="button" class="workspace-author-action" data-dashboard-target="books">Library — Books</button>
          </div>
        </section>

        <details class="workspace-technical-details workspace-author-dashboard-technical">
          <summary>Technical Status</summary>
          <div class="workspace-lock-grid">
            ${lockCard('Generation', bootstrap.generation_enabled ? 'Enabled' : 'Locked')}
            ${lockCard('Validation', bootstrap.validation_enabled ? 'Enabled' : 'Locked')}
            ${lockCard('Export', bootstrap.exports_enabled ? 'Enabled' : 'Locked')}
          </div>
        </details>
      </div>
    `;

    mainPanel.querySelectorAll('[data-dashboard-target]').forEach((button) => {
      button.addEventListener('click', () => renderSection(button.dataset.dashboardTarget || 'dashboard'));
    });
  }

  function renderManuscriptPlan(manifest, budget, wizard, summary) {
    setHeading('Manuscript Plan');
    mainPanel.innerHTML = `
      <div class="workspace-content">
        <p class="placeholder">
          Your current manuscript size and structure from Project Setup. These targets guide Book Planner and
          Chapter Planner as you build the series.
        </p>
        <dl class="workspace-definition-list">
          ${definition('Books', number(manifest.book_count))}
          ${definition('Chapters per Book', number(manifest.chapters_per_book))}
          ${definition('Target Words per Chapter', number(manifest.target_words_per_chapter))}
          ${definition('Target Words per Book', number(manifest.target_words_per_book))}
          ${definition('Target Total Words', number(manifest.target_total_words))}
          ${definition('Author Canon', summary ? `${number(summary.completed_required_author_section_count)} / ${number(summary.required_author_section_count)} required sections complete` : '—')}
        </dl>
        <div class="workspace-disabled-note">Use Generate when the selected chapter is ready. Italus will check project-local readiness before any provider call.</div>
      </div>
    `;
  }

  async function loadProviderWorkspaceSummary() {
    if (state.providerWorkspaceSummaryLoading) {
      while (state.providerWorkspaceSummaryLoading) {
        await new Promise((resolve) => window.setTimeout(resolve, 25));
      }
      return state.providerWorkspaceSummary;
    }

    state.providerWorkspaceSummaryLoading = true;
    try {
      const payload = await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/workspace-summary`,
        { cache: 'no-store' }
      );
      state.providerWorkspaceSummary = payload;
      return payload;
    } finally {
      state.providerWorkspaceSummaryLoading = false;
    }
  }


  function formatHumanDateTime(value) {
    const raw = String(value || '').trim();
    if (!raw) return '—';
    const parsed = new Date(raw);
    if (Number.isNaN(parsed.getTime())) return raw;
    try {
      return new Intl.DateTimeFormat(undefined, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: 'numeric',
        minute: '2-digit'
      }).format(parsed);
    } catch (_) {
      return parsed.toLocaleString();
    }
  }

  function compactPricingId(value) {
    const raw = String(
      value && typeof value === 'object' ? value.pricing_version_id || '' : value || ''
    ).trim();
    return raw.startsWith('pricing_') ? raw.slice('pricing_'.length) : raw || 'unavailable';
  }

  function samePricingEffectiveDate(left, right) {
    if (!left || !right) return false;
    const leftTime = new Date(left.effective_from || '').getTime();
    const rightTime = new Date(right.effective_from || '').getTime();
    return Number.isFinite(leftTime) && Number.isFinite(rightTime) && leftTime === rightTime;
  }

  function previousPricingLabel(current, previous) {
    return samePricingEffectiveDate(current, previous)
      ? 'Superseded Same-Effective Version'
      : 'Previous Effective Pricing';
  }


  function projectModelControlMarkup(providerSummary) {
    const binding = (providerSummary && providerSummary.binding) || null;
    const control = (providerSummary && providerSummary.project_model_control) || null;
    if (!binding || !control) return '';

    const availableModels = Array.isArray(control.available_models)
      ? control.available_models
      : [];
    const effectiveModelId = String(control.effective_model_id || binding.model_id || '');
    const profileDefaultModelId = String(control.profile_default_model_id || '');
    const locked = Boolean(control.locked);
    const canChange = Boolean(control.can_change) && !locked;
    const canMigrate = locked && Boolean(profileDefaultModelId) && profileDefaultModelId !== effectiveModelId
      && availableModels.some((model) => String((model && model.model_id) || '') === profileDefaultModelId);
    const currentPresent = availableModels.some(
      (model) => String((model && model.model_id) || '') === effectiveModelId
    );
    const modelOptions = [
      ...(currentPresent || !effectiveModelId
        ? []
        : [{ display_name: 'Current project model', model_id: effectiveModelId }]),
      ...availableModels
    ].map((model) => {
      const modelId = String((model && model.model_id) || '');
      const displayName = String((model && model.display_name) || modelId || 'Model');
      const selected = modelId === effectiveModelId ? ' selected' : '';
      return `<option value="${escapeHtml(modelId)}"${selected}>${escapeHtml(`${displayName} — ${modelId}`)}</option>`;
    }).join('');

    const sourceLabel = String(control.model_selection_source || '') === 'project_override'
      ? 'Project override'
      : 'Provider profile default at binding';
    const lockNote = locked
      ? `
        <div class="workspace-disabled-note">
          This project already has provider usage. Direct model changes are locked so historical billing and execution
          lineage cannot be rewritten. Use the later controlled migration workflow to change models after usage begins.
        </div>
      `
      : `
        <p class="placeholder">
          Changing this value updates only this project's effective model. The saved Provider Settings profile and API key
          are not changed. A different model creates a new project binding instance before provider usage begins.
        </p>
      `;

    return `
      <div class="workspace-provider-model-control">
        <dl class="workspace-definition-list compact">
          ${definition('Provider Profile Default Model', profileDefaultModelId || '—')}
          ${definition('Project Model Source', sourceLabel)}
        </dl>
        <label>
          Project Model
          <select id="workspace-provider-model-select" ${canChange ? '' : 'disabled'}>
            ${modelOptions}
          </select>
        </label>
        <div>
          <button
            type="button"
            id="workspace-provider-model-save"
            class="primary-action compact-action"
            ${canChange && availableModels.length ? '' : 'disabled'}
          >Save Project Model</button>
          <button
            type="button"
            id="workspace-provider-model-migrate"
            class="primary-action compact-action"
            ${canMigrate ? '' : 'disabled'}
          >Migrate Project Model</button>
        </div>
        <p id="workspace-provider-model-status" class="placeholder" aria-live="polite"></p>
        ${lockNote}
      </div>
    `;
  }


  async function migrateWorkspaceProjectModel(providerSummary, budget, manifest) {
    const binding = (providerSummary && providerSummary.binding) || {};
    const control = (providerSummary && providerSummary.project_model_control) || {};
    const button = document.getElementById('workspace-provider-model-migrate');
    const status = document.getElementById('workspace-provider-model-status');
    const currentModel = String(binding.model_id || '').trim();
    const targetModel = String(control.profile_default_model_id || '').trim();
    const bindingId = String(binding.binding_instance_id || '').trim();
    if (!button || !status || !currentModel || !targetModel || !bindingId) return;
    const confirmed = window.confirm(
      `Migrate this project from ${currentModel} to ${targetModel}? ` +
      'Historical drafts, receipts, pricing, usage, and authorship lineage remain unchanged. ' +
      'The migration itself does not call Claude and is not billable. Future generations use the new model.'
    );
    if (!confirmed) return;
    button.disabled = true;
    status.textContent = 'Migrating project model without a provider generation call…';
    const idempotencyKey = `project-model-migration-${bindingId}-${targetModel}`.slice(0, 256);
    try {
      await apiFetch(`/api/provider/projects/${encodeURIComponent(projectId)}/migration`, {
        method: 'POST',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify({
          idempotency_key: idempotencyKey,
          expected_current_binding_instance_id: bindingId,
          target_provider_id: String(binding.provider_id || '').trim(),
          target_model_id: targetModel,
          service_tier: String(binding.service_tier || 'standard'),
          inference_scope: String(binding.inference_scope || 'global')
        })
      });
      const preflight = await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/preflight`,
        { method: 'POST', headers: { Accept: 'application/json' } }
      );
      state.providerWorkspaceSummary = null;
      status.textContent = preflight.ready === true
        ? `Project migrated to ${targetModel}. Non-generating provider preflight passed.`
        : `Project migrated to ${targetModel}, but provider preflight needs attention.`;
      await renderBudgetPlan(budget, manifest);
    } catch (error) {
      status.textContent = error.message || String(error);
      button.disabled = false;
    }
  }


  async function saveWorkspaceProjectModel(providerSummary, budget, manifest) {
    const select = document.getElementById('workspace-provider-model-select');
    const button = document.getElementById('workspace-provider-model-save');
    const status = document.getElementById('workspace-provider-model-status');
    if (!select || !button || !status || state.providerProjectModelSaving) return;

    const binding = (providerSummary && providerSummary.binding) || {};
    const currentModelId = String(binding.model_id || '');
    const requestedModelId = String(select.value || '').trim();
    if (!requestedModelId) {
      status.textContent = 'Choose an accepted project model.';
      return;
    }
    if (requestedModelId === currentModelId) {
      status.textContent = 'This project is already using that model.';
      return;
    }

    const confirmed = window.confirm(
      `Change only this project's model from ${currentModelId || 'the current model'} to ${requestedModelId}? ` +
      'The saved Provider Settings profile and API key will not be changed.'
    );
    if (!confirmed) return;

    state.providerProjectModelSaving = true;
    button.disabled = true;
    select.disabled = true;
    status.textContent = 'Saving project model…';

    try {
      await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/model`,
        {
          method: 'PUT',
          headers: {
            Accept: 'application/json',
            'Content-Type': 'application/json'
          },
          body: JSON.stringify({ model_id: requestedModelId })
        }
      );
      state.providerWorkspaceSummary = null;
      status.textContent = 'Project model saved. Refreshing pricing and binding details…';
      await renderBudgetPlan(budget, manifest);
    } catch (error) {
      status.textContent = error.message || String(error);
      button.disabled = false;
      select.disabled = false;
    } finally {
      state.providerProjectModelSaving = false;
    }
  }


  function bindWorkspaceProjectModelControl(providerSummary, budget, manifest) {
    const button = document.getElementById('workspace-provider-model-save');
    if (button && !button.disabled) {
      button.addEventListener('click', () => {
        saveWorkspaceProjectModel(providerSummary, budget, manifest);
      });
    }
    const migrationButton = document.getElementById('workspace-provider-model-migrate');
    if (migrationButton && !migrationButton.disabled) {
      migrationButton.addEventListener('click', () => {
        migrateWorkspaceProjectModel(providerSummary, budget, manifest);
      });
    }
  }


  function pricingDisplayLabel(pricing, providerLabel, modelId) {
    if (!pricing) return 'No active pricing';
    const provider = String(providerLabel || pricing.provider_id || 'Provider');
    const model = String(modelId || pricing.model_id || 'model');
    const verified = pricing.verified_at || pricing.effective_from || pricing.created_at;
    return verified
      ? `${provider} — ${model} — verified ${formatHumanDateTime(verified)}`
      : `${provider} — ${model}`;
  }

  function shortLineageId(value, prefix) {
    const text = String(value || '').trim();
    if (!text || text === 'legacy_unattributed') return 'Legacy / unattributed';
    const compact = text.length > 18 ? `${text.slice(0, 10)}…${text.slice(-6)}` : text;
    return prefix ? `${prefix} ${compact}` : compact;
  }

  function recordedBillingBlock(providerSummary) {
    const summary = (providerSummary && providerSummary.usage_summary) || {};
    const eventCount = Number(summary.event_count || 0);
    if (!eventCount) {
      return `
        <section class="workspace-panel">
          <h3>Recorded Project Billing</h3>
          <p class="placeholder">
            No provider usage has been recorded for this project. This is expected until a real provider generation succeeds.
            Planning prices may exist, but they are not actual project billing.
          </p>
        </section>
      `;
    }

    const totalsByCurrency = summary.totals_by_currency || {};
    const currencyEntries = Object.entries(totalsByCurrency);
    const currencyRows = summary.cumulative_cost_available
      ? ''
      : currencyEntries.map(([currency, item]) => (
          definition(
            `Project Cost (${currency})`,
            formatMoney(item && item.actual_cost, currency)
          )
        )).join('');

    const singleLifetimeCost = summary.cumulative_cost_available
      ? definition(
          'Calculated Project Cost',
          formatMoney(summary.actual_cost, summary.currency)
        )
      : '';

    const mixedCurrencyWarning = summary.has_mixed_currency
      ? `
        <div class="workspace-disabled-note">
          Multiple billing currencies are present. Italus preserves each currency subtotal separately and does not
          create an invalid combined total. No FX conversion is performed.
        </div>
      `
      : '';

    const segments = Array.isArray(providerSummary && providerSummary.billing_history)
      ? providerSummary.billing_history
      : [];

    const segmentCards = segments.map((segment, index) => {
      const snapshot = (segment && segment.pricing_snapshot) || {};
      const segmentRates = snapshot.rates_per_mtok || {};
      const currency = String(segment.currency || snapshot.currency || 'USD');
      const segmentCost = segment.cumulative_cost_available
        ? formatMoney(segment.actual_cost, currency)
        : 'Separate currency totals required';

      return `
        <article class="library-card compact">
          <header>
            <div>
              <span class="library-kicker">Billing Segment ${number(index + 1)}</span>
              <h4>${escapeHtml(`${segment.provider_id || 'provider'} / ${segment.model_id || 'model'}`)}</h4>
            </div>
          </header>
          <dl class="workspace-definition-list compact">
            ${definition(
              'Pricing Used',
              pricingDisplayLabel(
                snapshot,
                labelFor(segment.provider_id || snapshot.provider_id || 'provider'),
                segment.model_id || snapshot.model_id
              )
            )}
            ${definition('Internal Pricing Reference', shortLineageId(segment.pricing_version_id, ''))}
            ${definition('Pricing Integrity Reference', shortLineageId(segment.pricing_version_sha256, ''))}
            ${definition('Credential Instance', shortLineageId(segment.credential_instance_id, ''))}
            ${definition('Binding Instance', shortLineageId(segment.binding_instance_id, ''))}
            ${definition('Recorded Events', number(segment.event_count || 0))}
            ${definition('Actual Input Tokens', number(segment.actual_input_tokens || 0))}
            ${definition('Actual Output Tokens', number(segment.actual_output_tokens || 0))}
            ${definition('Cache Write Tokens', number(segment.cache_write_tokens || 0))}
            ${definition('5m Cache Write Tokens', number(segment.cache_write_5m_tokens || 0))}
            ${definition('1h Cache Write Tokens', number(segment.cache_write_1h_tokens || 0))}
            ${definition('Cache Read Tokens', number(segment.cache_read_tokens || 0))}
            ${definition('Recorded Cost', segmentCost)}
            ${definition(
              'Rate Snapshot — Input / MTok',
              snapshot.currency ? `${snapshot.currency} ${segmentRates.input_per_mtok || '0'}` : 'legacy / unavailable'
            )}
            ${definition(
              'Rate Snapshot — Output / MTok',
              snapshot.currency ? `${snapshot.currency} ${segmentRates.output_per_mtok || '0'}` : 'legacy / unavailable'
            )}
            ${definition(
              'Rate Snapshot — 5m Cache Write / MTok',
              snapshot.currency ? `${snapshot.currency} ${segmentRates.cache_write_5m_per_mtok || '0'}` : 'legacy / unavailable'
            )}
            ${definition(
              'Rate Snapshot — 1h Cache Write / MTok',
              snapshot.currency ? `${snapshot.currency} ${segmentRates.cache_write_1h_per_mtok || '0'}` : 'legacy / unavailable'
            )}
            ${definition(
              'Rate Snapshot — Cache Read / MTok',
              snapshot.currency ? `${snapshot.currency} ${segmentRates.cache_read_per_mtok || '0'}` : 'legacy / unavailable'
            )}
          </dl>
        </article>
      `;
    }).join('');

    return `
      <section class="workspace-panel">
        <h3>Recorded Project Billing</h3>
        <dl class="workspace-definition-list">
          ${definition('Recorded Usage Events', number(eventCount))}
          ${definition('Actual Input Tokens', number(summary.actual_input_tokens || 0))}
          ${definition('Actual Output Tokens', number(summary.actual_output_tokens || 0))}
          ${definition('Cache Write Tokens', number(summary.cache_write_tokens || 0))}
          ${definition('5m Cache Write Tokens', number(summary.cache_write_5m_tokens || 0))}
          ${definition('1h Cache Write Tokens', number(summary.cache_write_1h_tokens || 0))}
          ${definition('Cache Read Tokens', number(summary.cache_read_tokens || 0))}
          ${singleLifetimeCost}
          ${currencyRows}
        </dl>
        <p class="placeholder">
          Calculated from provider-reported token usage and the immutable prices saved by Italus for each call.
          This total is not marked as invoice-confirmed until a future invoice reconciliation is recorded.
        </p>
        ${mixedCurrencyWarning}
        <details class="workspace-technical-details" open>
          <summary>Billing History</summary>
          <p class="placeholder">
            Historical rows retain provider/model, immutable pricing version, non-secret credential instance,
            and project binding instance. Historical costs are never recalculated when current pricing changes.
          </p>
          <div class="library-card-list">
            ${segmentCards || '<p class="placeholder">No billing segments are available.</p>'}
          </div>
        </details>
      </section>
    `;
  }

  async function renderBudgetPlan(budget, manifest) {
    setHeading('Budget Plan');
    mainPanel.innerHTML = `
      <div class="workspace-content">
        <p class="placeholder">Loading project provider pricing and planning estimate…</p>
      </div>
    `;

    let providerSummary;
    try {
      providerSummary = await loadProviderWorkspaceSummary();
    } catch (error) {
      if (state.activeSection !== 'budget_plan') return;
      mainPanel.innerHTML = `
        <div class="workspace-content">
          <p class="placeholder">
            Your project planning token estimate is available, but provider pricing could not be loaded.
          </p>
          <dl class="workspace-definition-list">
            ${definition('Planned Token Budget', number(budget.token_budget_total))}
            ${definition('Estimated Project Usage', `${number(budget.estimated_tokens_total)} planned generated-output tokens`)}
            ${definition('Budget Status', labelFor(budget.token_budget_status || '—'), { humanReadable: true })}
          </dl>
          <div class="workspace-disabled-note">${escapeHtml(error.message || String(error))}</div>
        </div>
      `;
      return;
    }

    if (state.activeSection !== 'budget_plan') return;

    const binding = (providerSummary && providerSummary.binding) || null;
    const pricing = (providerSummary && providerSummary.pricing) || null;
    const scheduledPricing = (providerSummary && providerSummary.scheduled_pricing) || null;
    const previousPricing = (providerSummary && providerSummary.previous_pricing) || null;
    const pricingLifecycle = (providerSummary && providerSummary.pricing_lifecycle) || {};
    const freshness = (providerSummary && providerSummary.pricing_freshness) || {};
    const policy = (providerSummary && providerSummary.pricing_policy) || {};
    const estimate = (providerSummary && providerSummary.planning_estimate) || null;
    const usageSummary = (providerSummary && providerSummary.usage_summary) || {};
    const billingBlock = recordedBillingBlock(providerSummary);
    const providerLabel = boundProviderLabel(providerSummary);
    const rates = (pricing && pricing.rates_per_mtok) || {};
    const previousRates = (previousPricing && previousPricing.rates_per_mtok) || {};
    const previousLabel = previousPricingLabel(pricing, previousPricing);
    const pricingSource = safeHttpUrl(pricing && pricing.source_url);
    const freshnessWarning = freshness.warning
      ? `<div class="workspace-disabled-note">${escapeHtml(freshness.message || 'Provider pricing should be reviewed before relying on this estimate.')}</div>`
      : '';
    const pricingSourceField = pricingSource
      ? `
        <div class="workspace-pricing-source-field">
          <dt>Official Pricing Source</dt>
          <dd>
            <a
              class="workspace-pricing-source-link"
              href="${escapeHtml(pricingSource)}"
              target="_blank"
              rel="noopener noreferrer"
              title="${escapeHtml(pricingSource)}"
            >Open official provider pricing ↗</a>
          </dd>
        </div>
      `
      : `
        <div class="workspace-pricing-source-field">
          <dt>Official Pricing Source</dt>
          <dd class="placeholder">No active official pricing source is available.</dd>
        </div>
      `;

    const projectModelControl = projectModelControlMarkup(providerSummary);
    const providerPlanningBlock = binding
      ? `
        <section class="workspace-panel">
          <h3>Provider Pricing</h3>
          <dl class="workspace-definition-list">
            ${definition('Bound Provider', providerLabel)}
            ${definition('Effective Project Model', binding.model_id || '—')}
            ${definition('Service Tier', labelFor(binding.service_tier || 'standard'))}
            ${definition('Inference Scope', labelFor(binding.inference_scope || 'global'))}
            ${definition(
              'Active Pricing',
              pricing
                ? `${providerLabel} — ${binding.model_id || 'model'}`
                : 'No active pricing version'
            )}
            ${definition(
              'Current Pricing',
              pricing
                ? `${pricing.currency || 'USD'} input ${rates.input_per_mtok || '0'} / output ${rates.output_per_mtok || '0'} per MTok`
                : '—'
            )}
            ${definition(
              'Current Pricing ID',
              pricing && pricing.pricing_version_id ? compactPricingId(pricing) : '—'
            )}
            ${definition(
              'Current Effective From',
              pricing ? formatHumanDateTime(pricing.effective_from) : '—'
            )}
            ${definition(
              'Current Entered in Italus',
              pricing ? formatHumanDateTime(pricing.created_at) : '—'
            )}
            ${definition(
              'Pricing Verified',
              pricing ? formatHumanDateTime(pricing.verified_at) : '—'
            )}
            ${definition(
              previousLabel,
              previousPricing
                ? `${previousPricing.currency || 'USD'} input ${previousRates.input_per_mtok || '0'} / output ${previousRates.output_per_mtok || '0'} per MTok`
                : 'None'
            )}
            ${definition(
              `${previousLabel} ID`,
              previousPricing && previousPricing.pricing_version_id
                ? compactPricingId(previousPricing)
                : 'None'
            )}
            ${definition(
              `${previousLabel} Effective From`,
              previousPricing ? formatHumanDateTime(previousPricing.effective_from) : '—'
            )}
            ${definition(
              `${previousLabel} Entered in Italus`,
              previousPricing ? formatHumanDateTime(previousPricing.created_at) : '—'
            )}
            ${definition(
              'Next Scheduled Pricing',
              scheduledPricing
                ? `${scheduledPricing.currency || 'USD'} input ${(scheduledPricing.rates_per_mtok || {}).input_per_mtok || '0'} / output ${(scheduledPricing.rates_per_mtok || {}).output_per_mtok || '0'} per MTok — Pricing ID: ${compactPricingId(scheduledPricing)} — Effective From ${formatHumanDateTime(scheduledPricing.effective_from)} — Entered in Italus ${formatHumanDateTime(scheduledPricing.created_at)}`
                : 'None'
            )}
            ${definition(
              'Retired Pricing Versions',
              number(pricingLifecycle.retired_count || 0)
            )}
            ${definition('Pricing Review Threshold', `${number(policy.freshness_threshold_days || 30)} days`)}
            ${pricingSourceField}
          </dl>
          ${projectModelControl}
          ${freshnessWarning}
        </section>

        <section class="workspace-panel">
          <h3>Planning Estimate</h3>
          <dl class="workspace-definition-list">
            ${definition('Estimated Project Usage', `${number(budget.estimated_tokens_total)} planned generated-output tokens`)}
            ${definition(
              'Estimated Project Cost (Planning)',
              estimate
                ? `${formatMoney(estimate.estimated_cost, estimate.currency)} — generated output only`
                : 'Unavailable until an active pricing version is configured'
            )}
          </dl>
          <p class="placeholder">
            This is a Planning Estimate, not Actual Cost. It prices the existing Project Setup generated-output
            token estimate against the active saved output rate. Prompt input, cache, provider-tool, tax,
            discount, and provider-rounding charges are not included until exact provider accounting is available.
          </p>
        </section>
      `
      : `
        <section class="workspace-panel">
          <h3>Provider Pricing</h3>
          <p class="placeholder">
            No provider/model is bound to this project. Bind a saved provider profile in Provider Settings
            to view the active pricing version and a provider-priced Planning Estimate.
          </p>
        </section>
      `;

    mainPanel.innerHTML = `
      <div class="workspace-content">
        <p class="placeholder">
          Project AI budget planning. The saved Provider Settings profile remains reusable; this page may change only
          the effective model bound to this project before provider usage begins. No provider call is made.
        </p>

        <section class="workspace-panel">
          <h3>Project Planning</h3>
          <dl class="workspace-definition-list">
            ${definition('Planned Token Budget', number(budget.token_budget_total))}
            ${definition('Estimated Tokens per Chapter', number(budget.estimated_tokens_per_chapter))}
            ${definition('Estimated Project Tokens', number(budget.estimated_tokens_total))}
            ${definition('Estimated Generation Passes', number(budget.estimated_generation_passes_required))}
            ${definition('Budget Status', labelFor(budget.token_budget_status || '—'), { humanReadable: true })}
            ${definition('Project Target Words', number(manifest && manifest.target_total_words))}
          </dl>
        </section>

        ${providerPlanningBlock}

        ${billingBlock}

        <details class="workspace-technical-details">
          <summary>Technical Details</summary>
          <dl class="workspace-definition-list compact">
            ${definition('Token Budget per Generation', number(budget.token_budget_per_generation))}
            ${definition('Token Multiplier', budget.token_multiplier || '—')}
            ${definition('Input Rate / MTok', pricing ? `${pricing.currency || 'USD'} ${rates.input_per_mtok || '0'}` : '—')}
            ${definition('Output Rate / MTok', pricing ? `${pricing.currency || 'USD'} ${rates.output_per_mtok || '0'}` : '—')}
            ${definition('5m Cache Write / MTok', pricing ? `${pricing.currency || 'USD'} ${rates.cache_write_5m_per_mtok || '0'}` : '—')}
            ${definition('1h Cache Write / MTok', pricing ? `${pricing.currency || 'USD'} ${rates.cache_write_1h_per_mtok || '0'}` : '—')}
            ${definition('Cache Read / MTok', pricing ? `${pricing.currency || 'USD'} ${rates.cache_read_per_mtok || '0'}` : '—')}
            ${definition('Pricing Freshness Status', freshness.status || '—')}
            ${definition('Binding Instance', binding && binding.binding_instance_id ? binding.binding_instance_id : 'Not assigned yet')}
            ${definition('Recorded Billing Events', number(usageSummary.event_count || 0))}
            ${definition('Binding Lock', providerSummary && providerSummary.binding_lock && providerSummary.binding_lock.locked ? 'Locked after provider usage' : 'Changeable before provider usage')}
          </dl>
        </details>

        <div class="workspace-disabled-note">
          When a provider generation succeeds and authoritative usage is recorded, this page preserves
          provider/model, pricing-version, credential-instance, binding-instance, token, and currency-separated billing history.
        </div>
      </div>
    `;
    bindWorkspaceProjectModelControl(providerSummary, budget, manifest);
  }

  async function ensureAuthorLibrary(forceRefresh = false) {
    if (state.authorLibrary && !forceRefresh) return state.authorLibrary;
    if (state.authorLibraryLoading) {
      while (state.authorLibraryLoading) {
        await new Promise((resolve) => window.setTimeout(resolve, 25));
      }
      return state.authorLibrary;
    }

    state.authorLibraryLoading = true;
    try {
      const payload = await apiFetch(`/api/project/${encodeURIComponent(projectId)}/workspace/library`);
      state.authorLibrary = payload;
      syncAuthorLibrarySidebar(payload);
      return payload;
    } finally {
      state.authorLibraryLoading = false;
    }
  }

  function syncAuthorLibrarySidebar(library) {
    const container = document.getElementById('workspace-library-canon-menu');
    if (!container || !library) return;
    const navigation = Array.isArray(library.navigation) ? library.navigation : [];
    const dynamic = navigation.filter((item) => item && !['books', 'chapters', 'scenes'].includes(String(item.key || '')));
    container.innerHTML = dynamic.map((item) => {
      const key = String(item.key || '');
      const label = String(item.label || key || 'Library');
      const count = Number.isFinite(Number(item.count)) ? ` <span class="library-menu-count">${number(item.count)}</span>` : '';
      return `<button type="button" data-workspace-section="library__${escapeHtml(key)}" data-workspace-enabled="true">${escapeHtml(label)}${count}</button>`;
    }).join('');
  }

  async function renderAuthorLibraryByRecordId(recordId, bootstrap) {
    const library = await ensureAuthorLibrary();
    const collection = ((library || {}).canon || {}).collections || [];
    const match = collection.find((item) => String(item.record_id || '') === String(recordId || ''));
    if (!match) {
      renderAuthorLibraryEmpty(labelFor(recordId), 'This Canon collection is not defined by the active project template.');
      return;
    }
    await renderAuthorLibrary(String(match.key || ''), bootstrap);
  }

  async function renderAuthorLibrary(key, bootstrap) {
    setHeading('Library');
    mainPanel.innerHTML = `<div class="workspace-content"><p class="placeholder">Loading author Library…</p></div>`;
    let library;
    try {
      library = await ensureAuthorLibrary();
    } catch (error) {
      renderError(`Library failed to load: ${error.message}`);
      return;
    }

    if (!library || state.activeSection === 'dashboard') return;

    if (key === 'books') {
      renderAuthorLibraryBooks(library);
    } else if (key === 'chapters') {
      renderAuthorLibraryChapters(library);
    } else if (key === 'scenes') {
      renderAuthorLibraryScenes(library);
    } else if (String(key).startsWith('canon_collection__')) {
      renderAuthorLibraryCollection(library, key);
    } else if (String(key).startsWith('canon_reference__')) {
      renderAuthorLibraryReference(library, key);
    } else {
      renderAuthorLibraryEmpty('Library', 'This Library view is not available for the active project template.');
    }
    applyPlannerViewMode('library');
  }

  function librarySection(title, subtitle, body) {
    return `
      <details class="library-author-section" open data-view-default-open="true">
        <summary><span class="library-disclosure-chevron" aria-hidden="true"></span><span>${escapeHtml(title)}</span></summary>
        <div class="library-author-section-body">
          ${subtitle ? `<p class="placeholder">${escapeHtml(subtitle)}</p>` : ''}
          ${body}
        </div>
      </details>
    `;
  }

  function libraryProgress(value, label) {
    const numeric = Math.max(0, Math.min(100, Number(value) || 0));
    return `
      <div class="library-progress" role="progressbar" aria-label="${escapeHtml(label)}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${numeric}">
        <span style="width:${numeric}%"></span>
      </div>
    `;
  }

  function bookPlanApprovalStatusLabel(status) {
    const normalized = String(status || 'not_ready').trim().toLowerCase();
    const labels = {
      not_ready: 'PLAN NOT READY',
      approval_required: 'PLAN APPROVAL REQUIRED',
      approved: 'PLAN APPROVED',
      outdated: 'PLAN OUTDATED'
    };
    return labels[normalized] || `PLAN ${String(status || 'not_ready').replace(/_/g, ' ').toUpperCase()}`;
  }

  function renderAuthorLibraryBooks(library) {
    setHeading('Library — Books');
    const books = (((library || {}).universal || {}).books || {});
    const items = Array.isArray(books.items) ? books.items : [];
    const activeBookNumber = Number(((library || {}).active_position || {}).book_number || state.activeBookNumber || 1);
    const visibleItems = items.filter((book) => Number(book.book_number) === activeBookNumber);
    const planned = Number(books.planned_count || 0);
    const expected = Number(books.expected_count || 0);
    const summary = `
      <div class="workspace-stat-grid library-stat-grid">
        ${statCard('Books', `${planned} / ${expected}`)}
        ${statCard('Target Chapters / Book', number(books.chapters_per_book))}
        ${statCard('Genre', labelFor(library.genre || '—'))}
        ${statCard('Token Usage', ((library.budget || {}).actual_usage_available ? 'Tracked' : 'Not yet tracked'))}
      </div>
      <label class="workspace-field">Active Book
        <select id="library-active-book">
          ${items.map((book) => `<option value="${number(book.book_number)}" ${Number(book.book_number) === activeBookNumber ? 'selected' : ''}>${escapeHtml(`Book ${number(book.book_number)}${book.title ? ` — ${book.title}` : ''}`)}</option>`).join('')}
        </select>
      </label>
    `;
    const cards = visibleItems.map((book) => {
      const pct = Number(book.planning_percent || 0);
      const activeChapter = book.active_chapter
        ? ((((library || {}).universal || {}).chapters || {}).items || []).find((item) =>
            Number(item.book_number) === Number(book.book_number)
            && Number(item.chapter_number) === Number(book.active_chapter)
          )
        : null;
      const active = book.active_chapter
        ? chapterCompactText(book.book_number, book.active_chapter, (activeChapter || {}).chapter_title || (activeChapter || {}).title, false)
        : 'Not yet planned';
      const tokens = Number(book.estimated_tokens || 0);
      return `
        <article class="library-card">
          <header><div><span class="library-kicker">Book ${number(book.book_number)}</span><h4>${escapeHtml(book.title || `Book ${number(book.book_number)}`)}</h4></div>${statusBadge(bookPlanApprovalStatusLabel(book.approval_status))}</header>
          ${book.time_span ? `<p class="library-muted">${escapeHtml(book.time_span)}</p>` : ''}
          <div class="library-card-grid">
            <div><strong>Planning Progress</strong><span>${number(book.planned_chapters)} / ${number(book.target_chapters)} chapters</span></div>
            <div><strong>Latest Planned Chapter</strong><span>${escapeHtml(active)}</span></div>
          </div>
          ${libraryProgress(pct, `Book ${number(book.book_number)} planning progress`)}
          <p class="library-progress-label">${pct.toFixed(1)}% planning coverage</p>
          <div class="library-card-grid">
            <div><strong>Estimated Token Usage</strong><span>${tokens ? number(tokens) : 'Not configured'}</span></div>
            <div><strong>Actual Token Usage</strong><span>${book.actual_token_usage_available ? 'Available' : 'Tracking not yet available'}</span></div>
          </div>
        </article>
      `;
    }).join('') || `<p class="placeholder">No Book Plan entries exist yet.</p>`;

    mainPanel.innerHTML = `<div class="workspace-content library-author-view">
      ${librarySection('Series Progress', 'Choose the book you are actively developing. Italus keeps other planned books available without treating the highest-numbered draft as current.', summary)}
      ${librarySection('Active Book', 'Planning coverage, approval state, and configured budget estimates for the selected book.', `<div class="library-card-list">${cards}</div>`)}
    </div>`;
    document.getElementById('library-active-book')?.addEventListener('change', (event) => {
      const nextBook = Number(event.target.value || 1);
      const book = items.find((item) => Number(item.book_number) === nextBook) || {};
      void rememberWorkspacePosition(nextBook, Number(book.active_chapter || 1));
    });
  }

  function chapterPlanningStatusLabel(status) {
    const normalized = String(status || 'draft').trim().toLowerCase();
    const labels = {
      draft: 'PLANNING DRAFT',
      complete: 'PLANNING COMPLETE',
      outdated: 'PLANNING OUTDATED',
      reconciliation_required: 'PLANNING RECONCILIATION REQUIRED'
    };
    return labels[normalized] || `PLANNING ${String(status || 'draft').replace(/_/g, ' ').toUpperCase()}`;
  }

  function renderAuthorLibraryChapters(library) {
    setHeading('Library — Chapters');
    const chapters = (((library || {}).universal || {}).chapters || {});
    const books = (((library || {}).universal || {}).books || {});
    const items = Array.isArray(chapters.items) ? chapters.items : [];
    const bookItems = Array.isArray(books.items) ? books.items : [];
    const activeBookNumber = Number(((library || {}).active_position || {}).book_number || state.activeBookNumber || 1);
    const visibleItems = items.filter((chapter) => Number(chapter.book_number) === activeBookNumber);
    const bookTitleByNumber = new Map(
      bookItems.map((book) => [Number(book.book_number || 0), String(book.title || '').trim()])
    );
    const expected = Number(books.chapters_per_book || 0);
    const planned = visibleItems.length;
    const pct = expected > 0 ? Math.min(100, (planned / expected) * 100) : 0;
    const overview = `
      <div class="workspace-stat-grid library-stat-grid">
        ${statCard('Planned Chapters', `${planned} / ${expected}`)}
        ${statCard('Planning Coverage', `${pct.toFixed(1)}%`)}
      </div>
      ${libraryProgress(pct, 'Overall chapter planning coverage')}
      <label class="workspace-field">Active Book
        <select id="library-active-book">
          ${bookItems.map((book) => `<option value="${number(book.book_number)}" ${Number(book.book_number) === activeBookNumber ? 'selected' : ''}>${escapeHtml(`Book ${number(book.book_number)}${book.title ? ` — ${book.title}` : ''}`)}</option>`).join('')}
        </select>
      </label>
    `;
    const cards = visibleItems.map((chapter) => {
      const bookNumber = Number(chapter.book_number || 0);
      const bookTitle = bookTitleByNumber.get(bookNumber) || '';
      const bookLabel = bookTitle ? `Book ${number(bookNumber)} — ${bookTitle}` : `Book ${number(bookNumber)}`;
      return `
        <article class="library-card compact library-chapter-card">
          <header>
            <div>
              <span class="library-chapter-book-context">${escapeHtml(bookLabel)}</span>
              ${chapterIdentityMarkup(bookNumber, chapter.chapter_number, {
                title: chapter.chapter_title || chapter.title || '',
                decorator: chapter.chapter_decorator || 'none'
              }, 'compact')}
            </div>
            <div class="library-card-status">${statusBadge(chapterPlanningStatusLabel(chapter.status))}</div>
          </header>
          <div class="library-card-grid">
            <div><strong>Selected Canon</strong><span>${number(chapter.canon_count)}</span></div>
            <div><strong>Assigned Events</strong><span>${number(chapter.event_count)}</span></div>
            <div><strong>Saved Version</strong><span>${number(chapter.revision)}</span></div>
             <div><strong>Chapter Development</strong><span>${escapeHtml(String(chapter.chapter_development_type || 'Not selected').replaceAll('_', ' '))}</span></div>
             <div><strong>Chapter Direction</strong><span>${chapter.chapter_direction_confirmed ? 'Author confirmed' : 'Not confirmed'}</span></div>
             <div><strong>Optional Beats</strong><span>${number(chapter.enabled_optional_beat_count)} enabled</span></div>
          </div>
          ${(chapter.selected_canon_labels || []).length ? `<div class="library-chapter-detail-block"><strong>Canon Used</strong><div class="library-chip-list">${chapter.selected_canon_labels.map((label) => `<span>${escapeHtml(label)}</span>`).join('')}</div></div>` : ''}
          ${(chapter.assigned_event_labels || []).length ? `<div class="library-chapter-detail-block"><strong>Events Used</strong><div class="library-readable-text"><ul>${chapter.assigned_event_labels.map((label) => `<li>${escapeHtml(label)}</li>`).join('')}</ul></div></div>` : ''}
          ${chapter.kickoff ? `<p class="library-excerpt"><strong>Kickoff:</strong> ${escapeHtml(chapter.kickoff)}</p>` : ''}
        </article>
      `;
    }).join('') || `<p class="placeholder">No Chapter Plans have been saved yet.</p>`;
    mainPanel.innerHTML = `<div class="workspace-content library-author-view">
      ${librarySection('Chapter Planning Progress', 'Planning coverage reflects saved Chapter Plans in the active book, not manuscript completion.', overview)}
      ${librarySection('Chapters', 'Saved Chapter Plans in the active book.', `<div class="library-card-list">${cards}</div>`)}
    </div>`;
    document.getElementById('library-active-book')?.addEventListener('change', (event) => {
      const nextBook = Number(event.target.value || 1);
      const book = bookItems.find((item) => Number(item.book_number) === nextBook) || {};
      void rememberWorkspacePosition(nextBook, Number(book.active_chapter || 1));
    });
  }

  function renderAuthorLibraryScenes(library) {
    setHeading('Library — Scenes');
    const scenes = (((library || {}).universal || {}).scenes || {});
    const context = scenes.planning_context || {};
    const types = Array.isArray(context.scene_types) ? context.scene_types : [];
    const governing = Array.isArray(context.governing_canon_sections) ? context.governing_canon_sections : [];
    const contextBody = `
      <div class="workspace-stat-grid library-stat-grid">
        ${statCard('Genre', labelFor(library.genre || '—'))}
        ${statCard('Scene Types', types.length ? number(types.length) : 'Template governed')}
        ${statCard('Canon Sections', number(governing.length))}
      </div>
      ${types.length ? `<div class="library-chip-list">${types.map((item) => `<span>${escapeHtml(labelFor(item))}</span>`).join('')}</div>` : ''}
      <div class="library-reference-list">
        ${governing.map((item) => `<article><strong>${escapeHtml(item.label || item.section_id)}</strong>${item.purpose ? `<span>${escapeHtml(item.purpose)}</span>` : ''}</article>`).join('')}
      </div>
    `;
    const sceneItems = Array.isArray(scenes.items) ? scenes.items : [];
    const sceneBody = sceneItems.length
      ? `<div class="library-card-list">${sceneItems.map((scene) => `
          <article class="library-card compact">
            <header><div><span class="library-kicker">${escapeHtml(scene.chapter_id || scene.book_id || 'Scene')}</span><h4>${escapeHtml(scene.title || scene.scene_id || 'Untitled Scene')}</h4></div>${statusBadge(String(scene.status || 'saved').toUpperCase())}</header>
            ${scene.event_name ? `<p class="library-muted">${escapeHtml(scene.event_name)}</p>` : ''}
          </article>`).join('')}</div>`
      : `<div class="library-empty-state"><strong>No manuscript scenes have been created yet.</strong><span>Your current Canon and Chapter Plans remain available as scene-planning context.</span></div>`;
    mainPanel.innerHTML = `<div class="workspace-content library-author-view">
      ${librarySection('Scene Planning Context', 'Genre-aware Canon and optional scene vocabulary that govern scene construction.', contextBody)}
      ${librarySection('Manuscript Scenes', 'Saved manuscript scenes will appear here as they are created.', sceneBody)}
    </div>`;
  }

  function libraryReferenceLabel(value, library) {
    const key = String(value || '').trim();
    return String((((library || {}).reference_labels || {})[key]) || key);
  }

  function libraryRecordHeading(record, library) {
    return String(
      record.name || record.title || record.label || record.event_summary ||
      record.story_code || libraryReferenceLabel(record.internal_id || record.item_id, library) || 'Canon Record'
    );
  }

  function libraryVisibleRecordFields(collection, record) {
    const schemaFields = Array.isArray(collection.fields) ? collection.fields : [];
    const hidden = new Set(schemaFields.filter((field) => field.author_hidden).map((field) => String(field.field_id || '')));
    const preferred = schemaFields.map((field) => String(field.field_id || '')).filter(Boolean);
    const keys = preferred.length ? preferred : Object.keys(record || {});
    return keys.filter((key) => !hidden.has(key) && !['internal_id', 'record_id', 'item_id', 'source_record_hash'].includes(key));
  }

  function libraryInlineRichText(value) {
    return escapeHtml(String(value || '')).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  }

  function libraryFormattedText(value, library) {
    if (value === undefined || value === null || value === '') {
      return '<span class="library-readable-empty">—</span>';
    }

    if (Array.isArray(value)) {
      if (!value.length) return '<span class="library-readable-empty">—</span>';
      return `<div class="library-readable-text"><ul>${value.map((item) => {
        const display = item && typeof item === 'object'
          ? libraryReferenceLabel(item.label || item.name || item.record_id || item.internal_id || formatCell(item), library)
          : libraryReferenceLabel(item, library);
        return `<li>${libraryInlineRichText(display)}</li>`;
      }).join('')}</ul></div>`;
    }

    if (value && typeof value === 'object') {
      const display = libraryReferenceLabel(value.label || value.name || value.record_id || value.internal_id || formatCell(value), library);
      return `<div class="library-readable-text"><p>${libraryInlineRichText(display)}</p></div>`;
    }

    const text = libraryReferenceLabel(value, library).replace(/\r\n/g, '\n').trim();
    if (!text) return '<span class="library-readable-empty">—</span>';

    const lines = text.split('\n');
    const blocks = [];
    let listItems = [];

    const flushList = () => {
      if (!listItems.length) return;
      blocks.push(`<ul>${listItems.join('')}</ul>`);
      listItems = [];
    };

    lines.forEach((rawLine) => {
      const line = rawLine.trim();

      if (!line) {
        flushList();
        return;
      }

      const headingMatch = line.match(/^#{2,4}\s+(.+)$/);
      if (headingMatch) {
        flushList();
        blocks.push(`<h5>${libraryInlineRichText(headingMatch[1])}</h5>`);
        return;
      }

      const bulletMatch = line.match(/^[-•]\s+(.+)$/);
      if (bulletMatch) {
        listItems.push(`<li>${libraryInlineRichText(bulletMatch[1])}</li>`);
        return;
      }

      flushList();
      blocks.push(`<p>${libraryInlineRichText(line)}</p>`);
    });

    flushList();

    return `<div class="library-readable-text">${blocks.join('')}</div>`;
  }

  function renderAuthorLibraryCollection(library, key) {
    const collections = (((library || {}).canon || {}).collections || []);
    const collection = collections.find((item) => String(item.key || '') === String(key || ''));
    if (!collection) {
      renderAuthorLibraryEmpty('Canon Library', 'This collection is not available for the active project.');
      return;
    }
    setHeading(`Library — ${collection.label}`);
    const records = Array.isArray(collection.records) ? collection.records : [];
    const overview = `
      <div class="workspace-stat-grid library-stat-grid">
        ${statCard('Records', number(collection.count))}
        ${statCard('Canon Section', collection.section_label || collection.label)}
      </div>
      ${collection.author_guidance ? `<p class="library-guidance">${escapeHtml(collection.author_guidance)}</p>` : ''}
    `;
    const cards = records.map((record) => {
      const fields = libraryVisibleRecordFields(collection, record).filter((key) => {
        const value = record[key];
        return value !== undefined && value !== null && value !== '';
      });
      return `<article class="library-card compact">
        <header><div><span class="library-kicker">${escapeHtml(collection.label)}</span><h4>${escapeHtml(libraryRecordHeading(record, library))}</h4></div></header>
        <dl class="library-record-fields">
          ${fields.map((field) => `<div><dt>${escapeHtml(labelFor(field))}</dt><dd>${libraryFormattedText(record[field], library)}</dd></div>`).join('')}
        </dl>
      </article>`;
    }).join('') || `<p class="placeholder">No ${escapeHtml(collection.label)} records have been added yet.</p>`;
    mainPanel.innerHTML = `<div class="workspace-content library-author-view">
      ${librarySection(`${collection.label} Overview`, collection.purpose || 'Author Canon collection.', overview)}
      ${librarySection(collection.label, `Author Canon records from ${collection.section_label || collection.label}.`, `<div class="library-card-list">${cards}</div>`)}
    </div>`;
  }

  function renderAuthorLibraryReference(library, key) {
    const references = (((library || {}).canon || {}).references || []);
    const reference = references.find((item) => String(item.key || '') === String(key || ''));
    if (!reference) {
      renderAuthorLibraryEmpty('Canon Reference', 'This reference section is not available for the active project.');
      return;
    }
    setHeading(`Library — ${reference.label}`);
    const answers = reference.answers && typeof reference.answers === 'object' ? reference.answers : {};
    const fields = Array.isArray(reference.fields) ? reference.fields : [];
    const body = fields.map((field) => {
      const value = answers[field.field_id];
      if (value === undefined || value === null || value === '') return '';
      return `<article class="library-reference-card"><strong>${escapeHtml(field.label || labelFor(field.field_id))}</strong>${libraryFormattedText(value, library)}</article>`;
    }).join('') || `<p class="placeholder">No authored values have been saved in this Canon reference section yet.</p>`;
    mainPanel.innerHTML = `<div class="workspace-content library-author-view">
      ${librarySection(`${reference.label} Overview`, reference.purpose || 'Genre-specific Canon guidance.', reference.author_guidance ? `<div class="library-guidance">${libraryFormattedText(reference.author_guidance, library)}</div>` : '')}
      ${librarySection(reference.label, 'Review-only Canon reference for this project.', `<div class="library-reference-grid">${body}</div>`)}
    </div>`;
  }

  function renderAuthorLibraryEmpty(title, message) {
    setHeading(`Library — ${title}`);
    mainPanel.innerHTML = `<div class="workspace-content library-author-view">
      ${librarySection(title, '', `<div class="library-empty-state"><strong>${escapeHtml(message)}</strong></div>`)}
    </div>`;
    applyPlannerViewMode('library');
  }

  function renderAuthorCanon(bootstrap) {
    setHeading('Author Canon');
    const status = bootstrap.author_canon_status || {};
    const markdownStatus = bootstrap.canon_markdown_status || {};
    const summary = bootstrap.summary || {};
    const markdownBySection = Object.fromEntries(
      (markdownStatus.rendered_files || [])
        .filter((item) => item && item.section_id)
        .map((item) => [item.section_id, item])
    );
    const rows = (status.sections || []).map((section) => {
      const markdown = markdownBySection[section.section_id] || {};
      const complete = section.status === 'complete'
        && !(section.missing_required_fields || []).length;
      const markdownState = markdown.render_status || 'not_rendered';
      return `
        <tr>
          <td>${escapeHtml(section.label || section.section_id || 'Canon section')}</td>
          <td>${statusBadge(complete ? 'COMPLETE' : String(section.status || 'NOT_STARTED').toUpperCase())}</td>
          <td>${statusBadge(String(markdownState).toUpperCase())}</td>
          <td>${number((section.missing_required_fields || []).length)}</td>
        </tr>
      `;
    }).join('');

    mainPanel.innerHTML = `
      <div class="workspace-content workspace-navigation-detail-20260707">
        <p class="placeholder">
          Author Canon contains the story facts, world rules, characters, history, and other foundations you
          established for this project. Review the current Canon here. To make changes, return to Project Setup.
        </p>
        <div class="workspace-stat-grid">
          ${statCard('Canon Sections', number(summary.author_section_count))}
          ${statCard('Required Sections Complete', `${number(summary.completed_required_author_section_count)} / ${number(summary.required_author_section_count)}`)}
          ${statCard('Reference Pages Current', number(summary.current_markdown_source_count))}
          ${statCard('Needs Attention', number(summary.attention_required_section_count))}
        </div>
        ${table(['Section', 'Completion', 'Reference Status', 'Missing Required Answers'], rows)}
        <div class="workspace-disabled-note">
          This page is for review. Use Project Setup when you need to change Canon.
        </div>
      </div>
    `;
  }

  function renderProjectRuntimeContext(bootstrap) {
    setHeading('Project Context');

    const bootstrapContext = (bootstrap.runtime_context || {}).project || {};
    const projectContext = state.projectRuntimeContext || bootstrapContext;
    const validation = projectContext.validation || {};
    const targets = projectContext.targets || projectContext.generated_packets || [];
    const locks = projectContext.execution_locks || {};
    const validationReady = projectContext.validation_ready === true;
    const artifactCurrent = projectContext.artifact_current === true;
    const approvalStatus = String(projectContext.approval_status || 'not_ready');
    const approvalFresh = projectContext.approval_fresh === true;
    const loading = state.projectRuntimeContextLoading === true
      || state.projectRuntimeContextApprovalLoading === true;
    const readOnly = bootstrap.read_only === true;
    const artifactExists = Number(projectContext.generated_count || 0) > 0
      || targets.some((target) => target && target.exists === true);
    const needsUpdate = String(projectContext.status || '') === 'outdated';
    const generateEnabled = validationReady && !artifactCurrent && !loading && !readOnly;
    const approveEnabled = artifactCurrent && !approvalFresh && !loading && !readOnly;
    const revokeEnabled = ['approved', 'outdated'].includes(approvalStatus)
      && !loading && !readOnly;

    const contextStateHeading = !validationReady
      ? 'PROJECT CONTEXT WAITING ON CANON'
      : !artifactExists
        ? 'PROJECT CONTEXT READY TO CREATE'
        : !artifactCurrent
          ? 'PROJECT CONTEXT NEEDS UPDATE'
          : !approvalFresh
            ? 'PROJECT CONTEXT READY FOR APPROVAL'
            : 'PROJECT CONTEXT CURRENT';

    const contextStatusLabel = !validationReady
      ? 'Waiting on Canon'
      : !artifactExists
        ? 'Not Created'
        : !artifactCurrent
          ? 'Needs Update'
          : 'Current';

    const approvalLabel = approvalFresh
      ? 'Approved'
      : approvalStatus === 'outdated'
        ? 'Needs Reapproval'
        : artifactCurrent
          ? 'Ready for Approval'
          : 'Not Ready';

    const generateLabel = artifactCurrent
      ? 'Project Context Up to Date'
      : artifactExists
        ? 'Update Project Context'
        : 'Create Project Context';

    const generateTitle = artifactCurrent
      ? 'Project Context already matches the current Canon, so no update is needed. The button is disabled to avoid creating another version and requiring approval again.'
      : artifactExists
        ? 'Updates Project Context from the project’s current Canon because Canon has changed. This does not change Canon or generate prose. Approve the updated version before Book Knowledge uses it.'
        : 'Creates Project Context from the project’s current Canon. This does not change Canon or generate prose. Approve it before Book Knowledge is prepared.';

    const projectContextAuthorMessage = !validationReady
      ? 'Complete the required Canon before Project Context can be prepared.'
      : !artifactExists
        ? 'Project Context is ready to create from the current Canon.'
        : !artifactCurrent
          ? 'Canon has changed. Update Project Context, then approve the new version.'
          : !approvalFresh
            ? 'Project Context matches the current Canon and is ready for your approval.'
            : 'Project Context is current and approved. No action is needed unless Canon changes.';

    const targetRows = targets.map((target) => `
      <tr>
        <td>${escapeHtml(target.label || 'Project Context')}</td>
        <td>${statusBadge(String(target.status || (target.exists ? 'generated' : 'missing')).toUpperCase())}</td>
        <td><code>${escapeHtml(target.project_relative_path || target.relative_path || '—')}</code></td>
        <td>${target.sha256 ? `<code>${escapeHtml(String(target.sha256).slice(0, 16))}…</code>` : '—'}</td>
        <td>${target.source_set_sha256 ? `<code>${escapeHtml(String(target.source_set_sha256).slice(0, 16))}…</code>` : '—'}</td>
      </tr>
    `).join('');

    mainPanel.innerHTML = `
      <div class="workspace-content workspace-project-context-author-phase-a">
        <section class="workspace-author-hero">
          <h3 class="workspace-author-hero-title">PROJECT KNOWLEDGE FOUNDATION</h3>
          <div class="workspace-author-status-heading">${contextStateHeading}</div>
          <p>
            Project Context brings together the current Canon for your project so Italus has a consistent
            understanding of your world, characters, history, and story foundations. When you change Canon,
            update Project Context and approve the new version before continuing with book and chapter planning.
          </p>
        </section>

        <section class="workspace-author-summary-card">
          <div class="workspace-author-metric-list">
            <div>
              <strong>Canon Readiness</strong>
              <span>${validationReady ? 'Ready' : 'Needs Attention'}</span>
              <small>${validationReady
                ? 'Required Canon is complete enough to prepare Project Context.'
                : 'Complete the required Canon and refresh its reference pages before Project Context can be created or updated.'}</small>
            </div>
            <div>
              <strong>Context Status</strong>
              <span>${escapeHtml(contextStatusLabel)}</span>
              <small>${!validationReady
                ? 'Project Context cannot be prepared until Canon is ready.'
                : !artifactExists
                  ? 'No Project Context has been created for this project yet.'
                  : !artifactCurrent
                    ? 'Canon changed after this Project Context was created.'
                    : 'Project Context matches the Canon currently saved for this project.'}</small>
            </div>
            <div>
              <strong>Author Approval</strong>
              <span>${escapeHtml(approvalLabel)}</span>
              <small>${approvalFresh
                ? 'You approved this exact current Project Context.'
                : approvalStatus === 'outdated'
                  ? 'A previously approved version no longer matches the current Project Context.'
                  : artifactCurrent
                    ? 'The current Project Context is ready for your approval.'
                    : 'Approval becomes available after Project Context is current.'}</small>
            </div>
            <div>
              <strong>Needs Update</strong>
              <span>${needsUpdate ? 'Yes' : 'No'}</span>
              <small>${needsUpdate
                ? 'Canon has changed since this Project Context was built.'
                : artifactCurrent
                  ? 'No Canon changes require a Project Context update.'
                  : !artifactExists
                    ? 'Create Project Context first; there is no older context to update.'
                    : 'No update is available until Canon is ready.'}</small>
            </div>
          </div>
        </section>

        <div class="workspace-action-row workspace-author-gold-actions">
          <button type="button" id="project-runtime-context-refresh" class="secondary-action"
            title="Reloads Project Context and approval status. It does not rebuild Project Context or change saved project data."
            ${loading ? 'disabled' : ''}>${loading ? 'Working…' : 'Refresh'}</button>
          <button type="button" id="project-runtime-context-generate" class="primary-action"
            title="${escapeHtml(generateTitle)}" ${generateEnabled ? '' : 'disabled'}>${generateLabel}</button>
          <button type="button" id="project-runtime-context-approve" class="primary-action"
            title="Approves the current Project Context for use when preparing Book Knowledge and Chapter Knowledge. It does not change Canon or generate prose."
            ${approveEnabled ? '' : 'disabled'}>Approve Project Context</button>
          <button type="button" id="project-runtime-context-revoke" class="secondary-action"
            title="Removes approval from the current Project Context without deleting it or changing Canon. Book and chapter readiness may be blocked until Project Context is approved again."
            ${revokeEnabled ? '' : 'disabled'}>Revoke Approval</button>
        </div>

        <div class="workspace-disabled-note">${escapeHtml(projectContextAuthorMessage)}</div>

        <details class="workspace-technical-details">
          <summary>Technical Details</summary>
          <div class="workspace-author-technical-stack">
            <section class="workspace-detail-card">
              <h3>Canon and approval metadata</h3>
              <dl class="workspace-definition-grid workspace-definition-grid--compact">
                ${definition('Required sections', `${number(validation.required_sections_complete)} / ${number(validation.required_sections_total)}`)}
                ${definition('Rendered Markdown sources', number(validation.rendered_sources_total))}
                ${definition('Source-set SHA-256', projectContext.source_set_sha256 ? `${String(projectContext.source_set_sha256).slice(0, 20)}…` : '—')}
                ${definition('Approved artifact SHA-256', projectContext.approved_artifact_sha256 ? `${String(projectContext.approved_artifact_sha256).slice(0, 20)}…` : '—')}
                ${definition('Approved source-set SHA-256', projectContext.approved_source_set_sha256 ? `${String(projectContext.approved_source_set_sha256).slice(0, 20)}…` : '—')}
                ${definition('Approved at', projectContext.approved_at || '—')}
                ${definition('Service message', projectContext.message || '—')}
              </dl>
            </section>
            <section class="workspace-detail-card">
              <h3>Artifact</h3>
              ${table(['Artifact', 'State', 'Project path', 'SHA-256', 'Source-set SHA-256'], targetRows)}
            </section>
            <section class="workspace-detail-card">
              <h3>Execution boundary</h3>
              <div class="workspace-lock-grid">
                ${lockCard('Approval', approvalFresh ? 'Current' : 'Blocked')}
                ${lockCard('Prompt Builder', locks.prompt_builder_called ? 'Called' : 'Not called')}
                ${lockCard('Provider', locks.provider_called ? 'Called' : 'Blocked')}
                ${lockCard('Runtime Writes', locks.runtime_written ? 'Written' : 'Blocked')}
                ${lockCard('Draft Persistence', locks.draft_persisted ? 'Written' : 'Blocked')}
                ${lockCard('Generation Authority', 'Generation Readiness')}
              </div>
            </section>
          </div>
        </details>
      </div>
    `;
    document.getElementById('project-runtime-context-refresh')?.addEventListener('click', () => void loadProjectRuntimeContextStatus());
    document.getElementById('project-runtime-context-generate')?.addEventListener('click', () => void generateProjectRuntimeContext());
    document.getElementById('project-runtime-context-approve')?.addEventListener('click', () => void approveProjectRuntimeContext());
    document.getElementById('project-runtime-context-revoke')?.addEventListener('click', () => void revokeProjectRuntimeContextApproval());
    if (!state.projectRuntimeContext && !state.projectRuntimeContextLoading) void loadProjectRuntimeContextStatus();
  }

  async function loadProjectRuntimeContextStatus() {
    if (!projectId || state.projectRuntimeContextLoading) return;

    state.projectRuntimeContextLoading = true;
    if (state.activeSection === 'project_runtime_context') {
      renderProjectRuntimeContext(state.bootstrap);
    }

    try {
      const status = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/runtime-context/project/status`
      );
      state.projectRuntimeContext = status;
      setLog(`Project Context status refreshed: ${labelFor(status.status || 'unknown')}.`);
    } catch (error) {
      state.projectRuntimeContext = {
        status: 'error',
        validation_ready: false,
        message: `Unable to load Project Context status: ${error.message}`,
        execution_locks: {
          prompt_builder_called: false,
          provider_called: false,
          runtime_written: false,
          draft_persisted: false,
          generation_unlocked: false
        }
      };
      setLog(state.projectRuntimeContext.message);
    } finally {
      state.projectRuntimeContextLoading = false;
      if (state.activeSection === 'project_runtime_context') {
        renderProjectRuntimeContext(state.bootstrap);
      }
    }
  }

  async function generateProjectRuntimeContext() {
    const status = state.projectRuntimeContext
      || ((state.bootstrap.runtime_context || {}).project || {});

    if (status.validation_ready !== true || state.projectRuntimeContextLoading) {
      setLog('Project Context cannot be created or updated until the required Canon is ready.');
      return;
    }

    state.projectRuntimeContextLoading = true;
    renderProjectRuntimeContext(state.bootstrap);
    setLog('Updating Project Context from the current Canon…');

    try {
      const result = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/runtime-context/project/generate`,
        {
          method: 'POST',
          headers: {
            Accept: 'application/json',
            'Content-Type': 'application/json'
          }
        }
      );
      state.projectRuntimeContext = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/runtime-context/project/status`
      );
      setLog('Project Context updated. Review the current version and approve it when ready.');
    } catch (error) {
      state.projectRuntimeContext = {
        ...status,
        status: 'error',
        message: `Project Context update failed: ${error.message}`
      };
      setLog(state.projectRuntimeContext.message);
    } finally {
      state.projectRuntimeContextLoading = false;
      renderProjectRuntimeContext(state.bootstrap);
    }
  }

  async function approveProjectRuntimeContext() {
    if (!projectId || state.projectRuntimeContextApprovalLoading) return;
    state.projectRuntimeContextApprovalLoading = true;
    renderProjectRuntimeContext(state.bootstrap);
    try {
      state.projectRuntimeContext = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/runtime-context/project/approve`,
        { method: 'POST', headers: { Accept: 'application/json' } }
      );
      setLog('Project Context approved.');
    } catch (error) {
      setLog(`Project Context approval failed: ${error.message}`);
    } finally {
      state.projectRuntimeContextApprovalLoading = false;
      renderProjectRuntimeContext(state.bootstrap);
    }
  }

  async function revokeProjectRuntimeContextApproval() {
    if (!projectId || state.projectRuntimeContextApprovalLoading) return;
    state.projectRuntimeContextApprovalLoading = true;
    renderProjectRuntimeContext(state.bootstrap);
    try {
      state.projectRuntimeContext = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/runtime-context/project/revoke`,
        { method: 'POST', headers: { Accept: 'application/json' } }
      );
      setLog('Project Context approval revoked.');
    } catch (error) {
      setLog(`Project Context approval revocation failed: ${error.message}`);
    } finally {
      state.projectRuntimeContextApprovalLoading = false;
      renderProjectRuntimeContext(state.bootstrap);
    }
  }

  function plannerEligibilityRank(status) {
    const normalized = String(status || 'UNKNOWN').toUpperCase();
    if (normalized === 'ACTIVE' || normalized === 'AVAILABLE_TO_ADD') return 0;
    if (normalized === 'FUTURE') return 2;
    if (normalized === 'RESTRICTED') return 3;
    if (normalized === 'CANON_INCOMPLETE') return 4;
    return 5;
  }

  function plannerCatalogItems(catalog) {
    // The backend owns item ordering through the active template's Planner
    // sort policy. Do not re-sort here: client-side Event-only chronology
    // previously overrode genre/template ordering for Interactions.
    return (catalog.categories || []).map((category) => ({
      ...category,
      items: [...(category.items || [])]
    }));
  }

  function renderBookCanonPlanner(bootstrap) {
    setHeading('Planner — Canon for This Book');

    const loading = state.bookScopeLoading === true || state.bookScopeSaving === true;
    const readOnly = bootstrap.read_only === true;
    const bookCount = Math.max(1, Number((bootstrap.manifest || {}).book_count || 1));
    const selectedBookNumber = Math.min(bookCount, Math.max(1, Number(state.bookScopeBookNumber || 1)));
    state.bookScopeBookNumber = selectedBookNumber;

    const scopeResponse = state.bookScope || {};
    const document = scopeResponse.document || {};
    const scopeBook = (document.books || []).find((book) => Number(book.book_number) === selectedBookNumber) || {
      book_number: selectedBookNumber,
      selections: [],
      lifecycle_state: 'NOT_STARTED',
      approval_status: 'not_ready',
      approval_fresh: false,
      revision: 0,
      validation: { valid: false, issues: [] },
      freshness: { fresh: true, reconciliation_required: false }
    };
    const catalog = state.bookScopeCatalog || { categories: [], hidden_status_counts: {}, status_counts: {} };
    const categories = plannerCatalogItems(catalog);
    const approvalStatus = String(scopeBook.approval_status || 'not_ready');
    const approved = approvalStatus === 'approved' && scopeBook.approval_fresh === true;
    const mutationEnabled = !readOnly && !loading && !approved;
    const selectedIds = new Set((scopeBook.selections || []).map((item) => String(item.record_id || '')));
    const visibleCount = categories.reduce((total, category) => total + Number(category.total || (category.items || []).length || 0), 0);
    const availableCount = Number((catalog.status_counts || {}).AVAILABLE_TO_ADD || 0) + Number((catalog.status_counts || {}).ACTIVE || 0);
    const futureCount = Number((catalog.status_counts || {}).FUTURE || 0);

    const categoryMarkup = categories.map((category) => {
      const rows = (category.items || []).map((item) => {
        const recordId = String(item.record_id || '');
        const selected = selectedIds.has(recordId) || item.selected === true;
        const eligibility = item.eligibility || {};
        const status = String(eligibility.status || 'UNKNOWN');
        const addable = ['ACTIVE', 'AVAILABLE_TO_ADD'].includes(status);
        const disabled = !mutationEnabled || (!selected && !addable);
        const action = selected ? 'Return' : 'Add to Book';
        const technical = [item.date_or_sequence, item.story_code].filter(Boolean).join(' · ');
        return `
          <div class="book-canon-browser-row ${selected ? 'is-selected' : ''}">
            <div class="book-canon-browser-main">
              <div class="book-canon-browser-title">
                <strong>${escapeHtml(item.label || recordId)}</strong>
                ${statusBadge(selected ? 'SELECTED' : status)}
              </div>
              <small>${escapeHtml(item.summary || labelFor(item.record_type || category.category_key || 'Canon'))}</small>
              ${technical ? `<small class="planner-technical-id">${escapeHtml(technical)}</small>` : ''}
              <details>
                <summary>Details</summary>
                <div><strong>Type:</strong> ${escapeHtml(labelFor(item.record_group_id || item.record_type || 'Canon'))}</div>
                <div><strong>Available from:</strong> ${escapeHtml(item.available_from_book ? `Book ${item.available_from_book}` : 'All books / not book-gated')}</div>
                </details>
            </div>
            <button type="button" class="${selected ? 'secondary-action' : 'primary-action'} compact-action"
              data-book-canon-action="${selected ? 'remove' : 'add'}"
              data-record-id="${escapeHtml(recordId)}"
              title="${selected ? 'Returns this Canon item from this book’s planning scope. Master Canon is unchanged, and book approval may need to be renewed.' : 'Adds this Canon item to this book’s planning scope. Master Canon is unchanged, and book approval may need to be renewed.'}"
              ${disabled ? 'disabled' : ''}>${action}</button>
          </div>`;
      }).join('');
      return `
        <details class="book-canon-category" open>
          <summary><strong>${escapeHtml(labelFor(category.category_key || 'Canon'))}</strong>
            <span>${number(category.total || (category.items || []).length)} shown · ${number(category.selected_count || 0)} selected</span></summary>
          <div class="book-canon-browser-list">${rows || '<div class="workspace-disabled-note">No records in this category.</div>'}</div>
        </details>`;
    }).join('');

    const issueRows = ((scopeBook.validation || {}).issues || []).map((issue) => `
      <tr><td>${escapeHtml(issue.code || 'issue')}</td><td>${escapeHtml(issue.message || 'Canon selection issue')}</td></tr>
    `).join('');

    const errorMarkup = state.bookScopeError
      ? `<div class="workspace-error-note"><strong>Canon browser could not load.</strong> ${escapeHtml(state.bookScopeError)} <button type="button" id="book-canon-retry" title="Tries to load Canon for This Book again. No Canon selections are changed.">Retry</button></div>`
      : '';

    mainPanel.innerHTML = `
      <div class="workspace-content workspace-book-canon-planner-v2">
        <p class="placeholder">Choose the established Canon that belongs in Book ${selectedBookNumber}. The browser opens with usable Canon first; search is optional filtering only.</p>

        <div class="workspace-stat-grid">
          ${statCard('Book', String(selectedBookNumber))}
          ${statCard('Selected', number((scopeBook.selections || []).length))}
          ${statCard('Available now', number(availableCount))}
          ${statCard('Future', number(futureCount))}
          ${statCard('Approval', labelFor(approvalStatus))}
        </div>

        ${errorMarkup}

        <div class="book-canon-toolbar compact-planner-toolbar">
          <label>Book<select id="book-canon-book">${Array.from({ length: bookCount }, (_, index) => index + 1).map((bookNumber) => `<option value="${bookNumber}" ${bookNumber === selectedBookNumber ? 'selected' : ''}>Book ${bookNumber}</option>`).join('')}</select></label>
          <label class="book-canon-filter">Filter visible Canon (optional)<input id="book-canon-query" type="search" value="${escapeHtml(state.bookScopeQuery || '')}" placeholder="Type a name, event meaning, place, date, or ID" /></label>
          <label class="planner-toggle"><input id="book-canon-show-future" type="checkbox" ${state.bookScopeIncludeFuture ? 'checked' : ''} /> Show future Canon</label>
          <button type="button" id="book-canon-refresh" class="secondary-action" title="Reloads Canon for This Book and its current availability. It does not add, return, or approve Canon." ${loading ? 'disabled' : ''}>${loading ? 'Loading…' : 'Refresh'}</button>
        </div>

        <details class="workspace-detail-card planner-selected-summary" ${selectedIds.size ? 'open' : ''}>
          <summary><strong>Selected for Book ${selectedBookNumber}</strong><span>${number(selectedIds.size)} records</span></summary>
          <div class="planner-selected-summary-body">
            ${(scopeBook.selections || []).map((item) => `<div class="chapter-planner-row planner-choice-row is-selected"><span>${statusBadge('SELECTED')}</span><div><strong>${escapeHtml(item.label || item.record_id || '')}</strong><small>${escapeHtml(labelFor(item.record_type || 'Canon'))}</small></div><button type="button" class="secondary-action compact-action" data-book-canon-action="remove" data-record-id="${escapeHtml(item.record_id || '')}" title="Returns this Canon item from the book’s planning scope. Master Canon is unchanged; book approval may need to be renewed." ${mutationEnabled ? '' : 'disabled'}>Return</button></div>`).join('') || '<div class="workspace-disabled-note">No Canon selected for this book yet.</div>'}
          </div>
        </details>

        <section class="workspace-detail-card">
          <div class="planner-section-heading"><h3>Canon available for Book ${selectedBookNumber}</h3><span>${number(visibleCount)} visible</span></div>
          ${loading && !visibleCount ? '<div class="workspace-disabled-note">Loading Canon browser…</div>' : (categoryMarkup || '<div class="workspace-disabled-note">No Canon records are visible. If this persists after Refresh, use the error message above rather than searching for records.</div>')}
        </section>

        <section class="workspace-detail-card"><h3>Canon for This Book check</h3>${(scopeBook.validation || {}).valid === false ? (issueRows ? table(['Code', 'Issue'], issueRows) : '<div class="workspace-disabled-note">Select at least one Canon record before approval.</div>') : '<div class="workspace-success-note">Current Canon for This Book selections are valid.</div>'}</section>

        <div class="workspace-action-row">
          <button type="button" id="book-canon-approve" class="primary-action" title="Approves the current Canon selection for this book. Master Canon is unchanged; this approval allows the Book Plan and Book Knowledge workflow to use the selection." ${readOnly || loading || approved || !(scopeBook.validation || {}).valid ? 'disabled' : ''}>Approve Canon for This Book</button>
          <button type="button" id="book-canon-revoke" class="secondary-action" title="Removes approval from Canon for This Book without changing the selected Canon or Master Canon. Approval will be required again before Book Knowledge can be prepared." ${readOnly || loading || !['approved','outdated'].includes(approvalStatus) ? 'disabled' : ''}>Revoke Approval</button>
          <button type="button" id="book-canon-open-plan" class="secondary-action" title="Opens Book Planner for this book. Opening the planner does not change Canon or the saved Book Plan." ${selectedIds.size ? '' : 'disabled'}>Continue to Book Plan</button>
        </div>
        <div class="workspace-disabled-note">Add/Return updates Canon for This Book. Approve it when the selection is ready; later chapter-level additions or removals are handled from Chapter Planner.</div>
      </div>`;

    document.getElementById('book-canon-book')?.addEventListener('change', (event) => {
      state.bookScopeBookNumber = Number(event.target.value || 1);
      void rememberWorkspacePosition(
        state.bookScopeBookNumber,
        state.activeBookNumber === state.bookScopeBookNumber ? state.activeChapterNumber : 1,
        { rerender: false }
      );
      state.bookScopeCatalog = null;
      state.bookScopeError = '';
      void loadBookCanonPlanner();
    });
    let filterTimer = null;
    document.getElementById('book-canon-query')?.addEventListener('input', (event) => { clearTimeout(filterTimer); filterTimer = setTimeout(() => { state.bookScopeQuery = String(event.target.value || '').trim(); void loadBookScopeCatalog(); }, 250); });
    document.getElementById('book-canon-show-future')?.addEventListener('change', (event) => { state.bookScopeIncludeFuture = event.target.checked === true; void loadBookScopeCatalog(); });
    mainPanel.querySelectorAll('[data-book-canon-action]').forEach((button) => button.addEventListener('click', () => void mutateBookCanonSelection(button.dataset.recordId, button.dataset.bookCanonAction)));
    document.getElementById('book-canon-refresh')?.addEventListener('click', () => void loadBookCanonPlanner());
    document.getElementById('book-canon-retry')?.addEventListener('click', () => void loadBookCanonPlanner());
    document.getElementById('book-canon-approve')?.addEventListener('click', () => void approveBookCanon());
    document.getElementById('book-canon-revoke')?.addEventListener('click', () => void revokeBookCanonApproval());
    document.getElementById('book-canon-open-plan')?.addEventListener('click', () => renderSection('book_plan'));

    if (!state.bookScope && !state.bookScopeLoading) void loadBookCanonPlanner();
    else if (!state.bookScopeCatalog && !state.bookScopeLoading) void loadBookScopeCatalog();
  }

  function renderBookScopeAwarePlanner() {
    if (!state.bootstrap) return;
    if (state.activeSection === 'book_plan') renderBookPlan(state.bootstrap);
    else if (state.activeSection === 'chapter_planner') renderChapterPlanner(state.bootstrap);
    else if (state.activeSection === 'book_canon') renderBookCanonPlanner(state.bootstrap);
  }

  async function loadBookCanonPlanner() {
    if (!projectId || state.bookScopeLoading || state.bookScopeSaving) return;
    state.bookScopeLoading = true;
    state.bookScopeError = '';
    renderBookScopeAwarePlanner();
    try {
      state.bookScope = await apiFetch(`/api/project/${encodeURIComponent(projectId)}/book-scope`);
      await loadBookScopeCatalog(true);
      setLog(`Canon for Book ${state.bookScopeBookNumber} loaded.`);
    } catch (error) {
      state.bookScopeCatalog = { categories: [], status_counts: {}, hidden_status_counts: {} };
      state.bookScopeError = error.message || String(error);
      setLog(`Canon for This Book could not load: ${state.bookScopeError}`);
    } finally {
      state.bookScopeLoading = false;
      renderBookScopeAwarePlanner();
    }
  }

  async function loadBookScopeCatalog(keepLoading = false) {
    if (!projectId) return;
    if (!keepLoading) state.bookScopeLoading = true;
    renderBookScopeAwarePlanner();
    const params = new URLSearchParams({
      book_number: String(state.bookScopeBookNumber || 1),
      include_future: state.bookScopeIncludeFuture ? 'true' : 'false',
      query: state.bookScopeQuery || ''
    });
    try {
      state.bookScopeError = '';
      state.bookScopeCatalog = await apiFetch(`/api/project/${encodeURIComponent(projectId)}/book-scope/catalog?${params.toString()}`);
      const visible = (state.bookScopeCatalog.categories || []).reduce((sum, category) => sum + Number(category.total || (category.items || []).length || 0), 0);
      setLog(`Canon for This Book refreshed: ${visible} visible item(s).`);
    } catch (error) {
      state.bookScopeCatalog = { categories: [], status_counts: {}, hidden_status_counts: {} };
      state.bookScopeError = error.message || String(error);
      setLog(`Canon for This Book could not refresh: ${state.bookScopeError}`);
    } finally {
      if (!keepLoading) {
        state.bookScopeLoading = false;
        renderBookScopeAwarePlanner();
      }
    }
  }

  async function mutateBookCanonSelection(recordId, action) {
    return mutateBookCanonSelections([recordId], action);
  }

  async function mutateBookCanonSelections(recordIds, action) {
    const ids = [...new Set((recordIds || []).map((value) => String(value || '').trim()).filter(Boolean))];
    if (!ids.length || state.bookScopeSaving || state.bootstrap.read_only === true) return;

    const documentScope = (state.bookScope || {}).document || {};
    const book = (documentScope.books || []).find(
      (item) => Number(item.book_number) === Number(state.bookScopeBookNumber || 1)
    );
    const existing = (book && book.selections) ? book.selections : [];
    let selections = existing.map((item) => ({
      record_id: item.record_id,
      source_class: item.source_class || 'master_canon',
      usage_mode: item.usage_mode || 'direct'
    }));
    const before = new Set(selections.map((item) => String(item.record_id || '')));

    if (action === 'add') {
      ids.forEach((recordId) => {
        if (!before.has(recordId)) {
          selections.push({ record_id: recordId, source_class: 'master_canon', usage_mode: 'direct' });
          before.add(recordId);
        }
      });
    } else if (action === 'remove') {
      const removeIds = new Set(ids);
      selections = selections.filter((item) => !removeIds.has(String(item.record_id || '')));
    } else {
      return;
    }

    const priorIds = existing.map((item) => String(item.record_id || '')).sort().join('|');
    const nextIds = selections.map((item) => String(item.record_id || '')).sort().join('|');
    if (priorIds === nextIds) {
      setLog('No Canon for This Book selections changed.');
      return;
    }

    state.bookScopeSaving = true;
    renderBookScopeAwarePlanner();
    try {
      // One batch action intentionally produces one Book Scope PUT and one
      // catalog refresh, regardless of the number of checked records.
      const saveResult = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/book-scope/${state.bookScopeBookNumber}`,
        {
          method: 'PUT',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
          body: JSON.stringify({ selections, constraints: (book && book.constraints) || {} })
        }
      );
      state.bookScope = saveResult.book_scope || saveResult;
      try {
        await loadBookCanonPlannerAfterMutation(false);
        await refreshBookPlanAfterScopeChange();
      } catch (refreshError) {
        state.bookScopeError = `Selection saved, but the Canon browser refresh failed: ${refreshError.message || refreshError}`;
      }
      setLog(`${ids.length} Canon record${ids.length === 1 ? '' : 's'} ${action === 'remove' ? 'returned from' : 'added to'} Book ${state.bookScopeBookNumber}.`);
    } catch (error) {
      setLog(`Canon for This Book update failed: ${error.message}`);
    } finally {
      state.bookScopeSaving = false;
      renderBookScopeAwarePlanner();
    }
  }

  async function loadBookCanonPlannerAfterMutation(refreshScope = true) {
    if (refreshScope) {
      state.bookScope = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/book-scope`
      );
    }
    const params = new URLSearchParams({
      book_number: String(state.bookScopeBookNumber || 1),
      include_future: state.bookScopeIncludeFuture ? 'true' : 'false',
      query: state.bookScopeQuery || ''
    });
    state.bookScopeCatalog = await apiFetch(
      `/api/project/${encodeURIComponent(projectId)}/book-scope/catalog?${params.toString()}`
    );
  }

  async function refreshBookPlanAfterScopeChange() {
    if (!projectId || (!state.bookPlan && state.activeSection !== 'book_plan')) return;
    state.bookPlan = await apiFetch(`/api/project/${encodeURIComponent(projectId)}/book-plan`);
  }

  async function approveBookCanon() {
    if (state.bookScopeSaving || state.bootstrap.read_only === true) return;
    state.bookScopeSaving = true;
    renderBookScopeAwarePlanner();
    try {
      await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/book-scope/${state.bookScopeBookNumber}/approve`,
        { method: 'POST', headers: { Accept: 'application/json' } }
      );
      await loadBookCanonPlannerAfterMutation();
      await refreshBookPlanAfterScopeChange();
      setLog(`Book ${state.bookScopeBookNumber} Canon approved.`);
    } catch (error) {
      setLog(`Canon for This Book approval failed: ${error.message}`);
    } finally {
      state.bookScopeSaving = false;
      renderBookScopeAwarePlanner();
    }
  }

  async function revokeBookCanonApproval() {
    if (state.bookScopeSaving || state.bootstrap.read_only === true) return;
    state.bookScopeSaving = true;
    renderBookScopeAwarePlanner();
    try {
      await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/book-scope/${state.bookScopeBookNumber}/revoke`,
        { method: 'POST', headers: { Accept: 'application/json' } }
      );
      await loadBookCanonPlannerAfterMutation();
      await refreshBookPlanAfterScopeChange();
      setLog(`Book ${state.bookScopeBookNumber} Canon approval revoked.`);
    } catch (error) {
      setLog(`Canon for This Book approval could not be revoked: ${error.message}`);
    } finally {
      state.bookScopeSaving = false;
      renderBookScopeAwarePlanner();
    }
  }


  function chapterDraftKey() {
    return `${Number(state.chapterPlanBookNumber || 1)}:${Number(state.chapterPlanChapterNumber || 1)}`;
  }

  function captureChapterPlannerDisclosureState() {
    const sectionIds = [
      'chapter-selected-section',
      'chapter-available-canon-section',
      'chapter-available-events-section',
      'chapter-event-sequence-section',
      'chapter-development-section',
      'chapter-optional-beats-section',
      'chapter-related-directions-section',
      'chapter-generation-kickoff-section',
      'chapter-find-more-canon-section',
      'chapter-story-controls-section',
      'chapter-knowledge-pack-section'
    ];
    return Object.fromEntries(
      sectionIds
        .map((sectionId) => [sectionId, document.getElementById(sectionId)])
        .filter(([, element]) => Boolean(element))
        .map(([sectionId, element]) => [sectionId, element.open === true])
    );
  }

  function restoreChapterPlannerDisclosureState(snapshot) {
    Object.entries(snapshot || {}).forEach(([sectionId, isOpen]) => {
      const element = document.getElementById(sectionId);
      if (element && element.tagName === 'DETAILS') {
        element.open = isOpen === true;
      }
    });
  }

  function renderChapterPlannerPreservingUi(anchorId = '') {
    const disclosureState = captureChapterPlannerDisclosureState();
    if (Object.prototype.hasOwnProperty.call(disclosureState, 'chapter-optional-beats-section')) {
      state.chapterPlanOptionalBeatsOpen = disclosureState['chapter-optional-beats-section'] === true;
    }
    if (anchorId === 'chapter-optional-beats-section') {
      disclosureState['chapter-optional-beats-section'] = true;
      state.chapterPlanOptionalBeatsOpen = true;
    }
    const currentAnchor = anchorId ? document.getElementById(anchorId) : null;
    const anchorTop = currentAnchor ? currentAnchor.getBoundingClientRect().top : null;

    renderChapterPlanner(state.bootstrap);
    restoreChapterPlannerDisclosureState(disclosureState);

    if (anchorTop !== null && Number.isFinite(anchorTop)) {
      const nextAnchor = document.getElementById(anchorId);
      if (nextAnchor) {
        const nextTop = nextAnchor.getBoundingClientRect().top;
        const delta = nextTop - anchorTop;
        if (Math.abs(delta) > 1) window.scrollBy(0, delta);
      }
    }
  }

  function applyChapterPlannerAuthorOrder() {
    const orderedIds = [
      'chapter-selected-section',
      'chapter-available-canon-section',
      'chapter-pov-settings-section',
      'chapter-available-events-section',
      'chapter-event-sequence-section',
      'chapter-story-controls-section',
      'chapter-generation-kickoff-section',
      'chapter-development-section',
      'chapter-location-use',
      'chapter-optional-beats-section',
      'chapter-related-directions-section',
      'chapter-find-more-canon-section',
      'chapter-unsaved-reminder',
      'chapter-plan-save-actions',
      'chapter-knowledge-pack-section',
      'chapter-plan-status',
      'chapter-plan-help'
    ];
    orderedIds.forEach((id) => {
      const node = document.getElementById(id);
      if (node && node.parentElement === mainPanel.firstElementChild) {
        node.parentElement.appendChild(node);
      }
    });
  }

  function captureChapterLocationFlow(current = {}) {
    const mode = String(document.getElementById('chapter-location-mode')?.value || '').trim();
    if (!mode) return {};
    const pathRows = Array.from(mainPanel.querySelectorAll('[data-chapter-location-path]'));
    if (mode === 'ordered_travel' && pathRows.length) {
      const paths = pathRows.map((pathRow, pathIndex) => {
        const pathId = String(pathRow.dataset.chapterLocationPath || `path_${pathIndex + 1}`);
        const stages = Array.from(pathRow.querySelectorAll('[data-chapter-location-stage]')).map((stageRow, stageIndex) => {
          const place = String(stageRow.querySelector('[data-chapter-location-stage-place]')?.value || '');
          const local = place === '__chapter_local__';
          return {
            location_ref: local ? '' : place,
            chapter_local_label: local ? String(stageRow.querySelector('[data-chapter-location-local-label]')?.value || '').trim() : '',
            parent_location_ref: local ? String(stageRow.querySelector('[data-chapter-location-parent]')?.value || '') : '',
            role: String(stageRow.querySelector('[data-chapter-location-stage-role]')?.value || ''),
            ordinal: stageIndex + 1
          };
        }).filter((stage) => (stage.location_ref || stage.chapter_local_label) && stage.role);
        const destinationId = String(pathRow.querySelector('[data-chapter-location-destination]')?.value || '');
        return {
          path_id: pathId,
          traveler_refs: Array.from(pathRow.querySelectorAll('[data-chapter-location-traveler]:checked')).map((node) => String(node.value || '')).filter(Boolean),
          stages,
          destination: destinationId ? { location_ref: destinationId, status: 'not_reached' } : { location_ref: '', status: '' }
        };
      });
      return {
        ...(current.location_flow || {}),
        mode,
        author_confirmed: document.getElementById('chapter-location-confirmed')?.checked === true,
        paths,
        scene_locations: [],
        reference_location_ids: Array.from(mainPanel.querySelectorAll('[data-chapter-location-reference]:checked')).map((node) => String(node.value || '')).filter(Boolean),
        derivation_sources: []
      };
    }
    const roles = Array.from(mainPanel.querySelectorAll('[data-chapter-location-role]'))
      .map((node) => ({ recordId: String(node.dataset.chapterLocationRole || ''), role: String(node.value || '') }))
      .filter((item) => item.recordId && item.role);
    const referenceIds = roles.filter((item) => item.role === 'reference_only').map((item) => item.recordId);
    const destination = roles.find((item) => item.role === 'destination_not_reached');
    const stageRoles = new Set(['start_here', 'depart_from', 'travel_through', 'stop_here', 'end_here', 'arrive_here', 'arrive_and_end']);
    const sceneLocations = roles.filter((item) => item.role === 'scene_location').map((item) => item.recordId);
    const existing = current.location_flow || {};
    return {
      ...existing,
      mode,
      author_confirmed: document.getElementById('chapter-location-confirmed')?.checked === true,
      paths: mode === 'ordered_travel' ? [{
        path_id: 'main',
        traveler_refs: [],
        stages: roles.filter((item) => stageRoles.has(item.role)).map((item, index) => ({
          location_ref: item.recordId,
          chapter_local_label: '',
          parent_location_ref: '',
          role: item.role,
          ordinal: index + 1
        })),
        destination: destination
          ? { location_ref: destination.recordId, status: 'not_reached' }
          : { location_ref: '', status: '' }
      }] : [],
      scene_locations: mode === 'separate_scenes' ? sceneLocations : [],
      reference_location_ids: referenceIds,
      derivation_sources: [
        { section: 'Chapter Development', field: 'Starting state', text: String(document.getElementById('chapter-direction-starting-state')?.value || '').trim() },
        { section: 'Chapter Development', field: 'What must advance', text: String(document.getElementById('chapter-direction-progression')?.value || '').trim() },
        { section: 'Chapter Development', field: 'Ending condition', text: String(document.getElementById('chapter-direction-ending')?.value || '').trim() },
        { section: 'Generation Kickoff', field: 'Small starting instruction', text: String(document.getElementById('chapter-plan-kickoff')?.value || '').trim() }
      ].filter((item) => item.text)
    };
  }

  function captureChapterPlannerDraft() {
    if (!mainPanel || state.activeSection !== 'chapter_planner') return;
    const current = (state.chapterPlan || {}).chapter || null;
    if (!current) return;
    if (!document.getElementById('chapter-plan-kickoff')) return;
    const selectedCanonRefs = Array.from(mainPanel.querySelectorAll('[data-chapter-canon-ref]:checked'))
      .map((node) => ({
        record_id: String(node.dataset.chapterCanonRef || ''),
        hide_name_in_prose: Boolean(mainPanel.querySelector(
          `[data-chapter-hide-name="${CSS.escape(String(node.dataset.chapterCanonRef || ''))}"]`)?.checked),
        presentation_name: String(mainPanel.querySelector(
          `[data-chapter-presentation-name="${CSS.escape(String(node.dataset.chapterCanonRef || ''))}"]`)?.value || '').trim(),
        event_presentations: Object.fromEntries(
          Array.from(mainPanel.querySelectorAll('[data-chapter-event-presentation]'))
            .filter((field) => field.dataset.chapterPresentationCharacter === String(node.dataset.chapterCanonRef || ''))
            .map((field) => [String(field.dataset.chapterEventPresentation || ''), String(field.value || '').trim()])
            .filter(([eventId, value]) => eventId && value)
        )
      }))
      .filter((ref) => ref.record_id);
    const pov = Array.from(mainPanel.querySelectorAll('[data-chapter-pov-ref]:checked'))
      .map((node) => ({ record_id: String(node.dataset.chapterPovRef || '') }))
      .filter((ref) => ref.record_id);
    const sequencedRows = Array.from(mainPanel.querySelectorAll('#chapter-event-sequence-list [data-chapter-event-row]'));
    const assignedEventRefs = sequencedRows.map((row) => ({
      record_id: String(row.dataset.chapterEventRow || '')
    })).filter((ref) => ref.record_id);
    const eventPlacements = sequencedRows.map((row) => {
      const recordId = String(row.dataset.chapterEventRow || '');
      const position = row.querySelector(`[data-chapter-event-position="${CSS.escape(recordId)}"]`);
      const role = row.querySelector(`[data-chapter-event-role="${CSS.escape(recordId)}"]`);
      const relationship = row.querySelector(`[data-chapter-event-relationship="${CSS.escape(recordId)}"]`);
      const anchor = row.querySelector(`[data-chapter-event-anchor="${CSS.escape(recordId)}"]`);
      const objective = row.querySelector(`[data-chapter-event-objective="${CSS.escape(recordId)}"]`);
      const anchorId = String(anchor?.value || '');
      return {
        event_ref: { record_id: recordId },
        position: String(position?.value || 'flexible'),
        chapter_role: String(role?.value || ''),
        relationship_to_anchor: String(relationship?.value || ''),
        anchor_event_ref: anchorId ? { record_id: anchorId } : null,
        objective: String(objective?.value || '').trim()
      };
    }).filter((placement) => String((placement.event_ref || {}).record_id || ''));
    const restrictions = String(document.getElementById('chapter-plan-restrictions')?.value || '')
      .split(/\r?\n/).map((value) => value.trim()).filter(Boolean);
    const storyControlRefs = Array.from(mainPanel.querySelectorAll('[data-story-control-ref]:checked'))
      .map((node) => String(node.dataset.storyControlRef || '')).filter(Boolean);
    const povType = String(document.getElementById('chapter-pov-type')?.value || current.pov_type || '');
    const povOmniscientStyle = povType === 'third_person_omniscient'
      ? String(document.getElementById('chapter-pov-omniscient-style')?.value || current.pov_omniscient_style || 'restrained')
      : '';
    const developmentType = String(document.getElementById('chapter-development-type')?.value || current.chapter_development?.selected_type || '');
    const directionConfirmed = document.getElementById('chapter-direction-confirmed')?.checked === true;
    const priorDraft = state.chapterPlanDraft && state.chapterPlanDraft.key === chapterDraftKey()
      ? state.chapterPlanDraft
      : null;
    const priorBeats = priorDraft?.optional_beats || current.optional_beats || [];
    const optionalBeats = Array.from(mainPanel.querySelectorAll('[data-chapter-beat-row]')).map((row, index) => {
      const beatId = String(row.dataset.chapterBeatRow || '');
      const useBeat = row.querySelector('[data-chapter-beat-use]')?.checked === true;
      return {
        ...(priorBeats.find((beat) => String(beat.beat_id || '') === beatId) || {}),
        beat_id: beatId,
        title: String(row.querySelector('[data-chapter-beat-title]')?.value || '').trim(),
        instruction: String(row.querySelector('[data-chapter-beat-instruction]')?.value || '').trim(),
        origin: String(row.dataset.chapterBeatOrigin || 'author'),
        approved: useBeat,
        enabled: useBeat,
        required_in_prose: useBeat,
        ordinal: index + 1
      };
    }).filter((beat) => beat.beat_id && beat.title && beat.instruction);
    const existingDirection = current.chapter_direction || {};
    state.chapterPlanDraft = {
      key: chapterDraftKey(),
      chapter_title: String(document.getElementById('chapter-plan-title')?.value ?? current.chapter_title ?? '').trim(),
      chapter_decorator: String(document.getElementById('chapter-plan-decorator')?.value || current.chapter_decorator || 'none'),
      selected_canon_refs: selectedCanonRefs,
      pov,
      pov_type: povType,
      pov_omniscient_style: povOmniscientStyle,
      assigned_event_refs: assignedEventRefs,
      event_placements: eventPlacements,
      generation_kickoff: String(document.getElementById('chapter-plan-kickoff')?.value || current.generation_kickoff || ''),
      chapter_objective: String(document.getElementById('chapter-plan-objective')?.value || current.chapter_objective || ''),
      restrictions,
      chapter_development: {
        ...(current.chapter_development || {}),
        selected_type: developmentType,
        author_confirmed: directionConfirmed
      },
      chapter_direction: {
        ...existingDirection,
        development_type: developmentType,
        starting_state: {
          ...(existingDirection.starting_state || {}),
          summary: String(document.getElementById('chapter-direction-starting-state')?.value || '').trim()
        },
        progression_obligation: {
          ...(existingDirection.progression_obligation || {}),
          summary: String(document.getElementById('chapter-direction-progression')?.value || '').trim()
        },
        ending_condition: {
          ...(existingDirection.ending_condition || {}),
          summary: String(document.getElementById('chapter-direction-ending')?.value || '').trim()
        },
        chapter_shape: String(document.getElementById('chapter-direction-shape')?.value || existingDirection.chapter_shape || ''),
        author_confirmed: directionConfirmed
      },
      location_flow: captureChapterLocationFlow(current),
      optional_beats: optionalBeats,
      include_approved_beats: optionalBeats.length > 0
        && document.getElementById('chapter-beats-enabled')?.checked === true,
      story_control_refs: storyControlRefs,
      story_control_form: {
        control_type: String(document.getElementById('story-control-type')?.value || ''),
        subject_record_id: String(document.getElementById('story-control-subject')?.value || ''),
        instruction: String(document.getElementById('story-control-instruction')?.value || ''),
        certainty: String(document.getElementById('story-control-certainty')?.value || ''),
        presentation: String(document.getElementById('story-control-presentation')?.value || ''),
        narrative_weight: String(document.getElementById('story-control-weight')?.value || '')
      }
    };
  }

  function updateChapterLocationFlow(mutator) {
    captureChapterPlannerDraft();
    const draft = state.chapterPlanDraft || {};
    const flow = JSON.parse(JSON.stringify(draft.location_flow || {}));
    mutator(flow);
    draft.location_flow = flow;
    state.chapterPlanDraft = draft;
    state.chapterPlanDraftDirty = true;
    state.chapterPlannerDraftVersion = Number(state.chapterPlannerDraftVersion || 0) + 1;
    state.chapterPlanSavedNotice = '';
    renderChapterPlannerPreservingUi('chapter-location-use');
  }

  function addChapterLocationPath() {
    updateChapterLocationFlow((flow) => {
      flow.mode = 'ordered_travel';
      flow.author_confirmed = false;
      flow.paths = Array.isArray(flow.paths) ? flow.paths : [];
      flow.paths.push({
        path_id: `path_${Date.now()}_${flow.paths.length + 1}`,
        traveler_refs: [],
        stages: [],
        destination: { location_ref: '', status: '' }
      });
    });
  }

  function addChapterLocationStage(pathId) {
    updateChapterLocationFlow((flow) => {
      const path = (flow.paths || []).find((item) => String(item.path_id || '') === String(pathId || ''));
      if (!path) return;
      path.stages = Array.isArray(path.stages) ? path.stages : [];
      path.stages.push({ location_ref: '', chapter_local_label: '', parent_location_ref: '', role: 'travel_through', ordinal: path.stages.length + 1 });
      flow.author_confirmed = false;
    });
  }

  function removeChapterLocationStage(pathId, index) {
    updateChapterLocationFlow((flow) => {
      const path = (flow.paths || []).find((item) => String(item.path_id || '') === String(pathId || ''));
      if (!path) return;
      path.stages = (path.stages || []).filter((_, stageIndex) => stageIndex !== Number(index));
      flow.author_confirmed = false;
    });
  }

  function removeChapterLocationPath(pathId) {
    updateChapterLocationFlow((flow) => {
      flow.paths = (flow.paths || []).filter((item) => String(item.path_id || '') !== String(pathId || ''));
      flow.author_confirmed = false;
    });
  }

  function chapterForRender(savedChapter) {
    const draft = state.chapterPlanDraft;
    if (!draft || draft.key !== chapterDraftKey()) return savedChapter;
    return {
      ...savedChapter,
      chapter_title: draft.chapter_title ?? savedChapter.chapter_title ?? '',
      chapter_decorator: draft.chapter_decorator ?? savedChapter.chapter_decorator ?? 'none',
      selected_canon_refs: draft.selected_canon_refs || savedChapter.selected_canon_refs || [],
      pov: draft.pov || savedChapter.pov || [],
      pov_type: draft.pov_type ?? savedChapter.pov_type ?? '',
      pov_omniscient_style: draft.pov_omniscient_style ?? savedChapter.pov_omniscient_style ?? '',
      assigned_event_refs: draft.assigned_event_refs || savedChapter.assigned_event_refs || [],
      event_placements: draft.event_placements || savedChapter.event_placements || [],
      generation_kickoff: draft.generation_kickoff ?? savedChapter.generation_kickoff ?? '',
      chapter_objective: draft.chapter_objective ?? savedChapter.chapter_objective ?? '',
      restrictions: draft.restrictions || savedChapter.restrictions || [],
      chapter_development: draft.chapter_development || savedChapter.chapter_development || {},
      chapter_direction: draft.chapter_direction || savedChapter.chapter_direction || {},
      location_flow: draft.location_flow || savedChapter.location_flow || {},
      optional_beats: draft.optional_beats || savedChapter.optional_beats || [],
      include_approved_beats: Object.prototype.hasOwnProperty.call(draft, 'include_approved_beats')
        ? draft.include_approved_beats === true
        : savedChapter.include_approved_beats === true,
      story_control_refs: draft.story_control_refs || savedChapter.story_control_refs || []
    };
  }

  function clearChapterPlannerDraft() {
    state.chapterPlanDraft = null;
    state.chapterPlanDraftDirty = false;
    state.chapterPlanBeatSuggestionsMessage = '';
    state.chapterPlanOptionalBeatsOpen = false;
  }

  function markChapterPlannerDraftDirty() {
    captureChapterPlannerDraft();
    state.chapterPlanDraftDirty = true;
    state.chapterPlannerDraftVersion = Number(state.chapterPlannerDraftVersion || 0) + 1;
    state.chapterPlanSavedNotice = '';
    const reminder = document.getElementById('chapter-unsaved-reminder');
    if (reminder) reminder.hidden = false;
  }

  function chapterBeatCanMove(beats, index, delta) {
    const target = Number(index) + Number(delta || 0);
    if (index < 0 || target < 0 || target >= beats.length) return false;
    const moving = beats[index] || {};
    const targetBeat = beats[target] || {};
    if (moving.pinned === true || targetBeat.pinned === true) return false;
    if (String(moving.parent_direction_item_id || '') !== String(targetBeat.parent_direction_item_id || '')) return false;
    const reordered = [...beats];
    reordered.splice(index, 1);
    reordered.splice(target, 0, moving);
    return reordered.every((beat, position) =>
      (beat.dependencies || []).every((dependencyId) => {
        const dependencyPosition = reordered.findIndex(
          (candidate) => String(candidate.beat_id || '') === String(dependencyId || '')
        );
        return dependencyPosition < 0 || dependencyPosition < position;
      })
    );
  }

  function moveChapterBeat(beatId, delta) {
    captureChapterPlannerDraft();
    const draft = state.chapterPlanDraft || {};
    const beats = [...(draft.optional_beats || [])];
    const index = beats.findIndex((beat) => String(beat.beat_id || '') === String(beatId || ''));
    const target = index + Number(delta || 0);
    if (index < 0 || target < 0 || target >= beats.length) {
      setLog('This beat cannot move farther in that direction.');
      return;
    }
    if (beats[index].pinned === true) {
      setLog('This beat is pinned by chapter authority and cannot be reordered.');
      return;
    }
    const moving = beats[index];
    const targetBeat = beats[target];
    if (targetBeat.pinned === true) {
      setLog('This beat cannot move across a beat pinned by chapter authority.');
      return;
    }
    if (String(moving.parent_direction_item_id || '') !== String(targetBeat.parent_direction_item_id || '')) {
      setLog('This beat conflicts with current chapter authority and cannot move outside its parent development.');
      return;
    }
    const reordered = [...beats];
    reordered.splice(index, 1);
    reordered.splice(target, 0, moving);
    const dependencyOrderIsValid = chapterBeatCanMove(beats, index, delta);
    if (!dependencyOrderIsValid) {
      setLog('This beat depends on another beat that must remain earlier. The order was not changed.');
      return;
    }
    beats.splice(0, beats.length, ...reordered);
    beats.forEach((beat, position) => { beat.ordinal = position + 1; });
    draft.optional_beats = beats;
    state.chapterPlanDraft = draft;
    state.chapterPlanDraftDirty = true;
    renderChapterPlannerPreservingUi('chapter-optional-beats-section');
    setLog('Beat order updated. Save the Chapter Plan to keep this order.');
  }

  function addChapterBeat() {
    captureChapterPlannerDraft();
    const draft = state.chapterPlanDraft || {};
    const beats = [...(draft.optional_beats || [])];
    beats.push({
      beat_id: `beat_author_${Date.now().toString(36)}_${beats.length + 1}`,
      parent_direction_item_id: 'progression_obligation',
      title: 'New chapter beat',
      instruction: 'Describe the authorized action, consequence, or decision this beat should deliver.',
      origin: 'author',
      approved: false,
      enabled: false,
      required_in_prose: false,
      pinned: false,
      dependencies: [],
      ordinal: beats.length + 1
    });
    draft.optional_beats = beats;
    state.chapterPlanDraft = draft;
    state.chapterPlanDraftDirty = true;
    state.chapterPlanOptionalBeatsOpen = true;
    state.chapterPlanBeatSuggestionsMessage = 'A new editable beat was added to this unsaved Chapter Plan. Complete it, choose Use this beat if wanted, then save the Chapter Plan once.';
    renderChapterPlannerPreservingUi('chapter-optional-beats-section');
  }

  function removeChapterBeat(beatId) {
    captureChapterPlannerDraft();
    const draft = state.chapterPlanDraft || {};
    const beats = [...(draft.optional_beats || [])];
    const removing = beats.find((beat) => String(beat.beat_id || '') === String(beatId || ''));
    if (!removing) return;
    draft.optional_beats = beats
      .filter((beat) => String(beat.beat_id || '') !== String(beatId || ''))
      .map((beat, index) => ({
        ...beat,
        dependencies: (beat.dependencies || []).filter(
          (dependencyId) => String(dependencyId || '') !== String(beatId || '')
        ),
        ordinal: index + 1
      }));
    if (draft.optional_beats.length === 0) {
      draft.include_approved_beats = false;
    }
    state.chapterPlanDraft = draft;
    state.chapterPlanDraftDirty = true;
    state.chapterPlanOptionalBeatsOpen = true;
    state.chapterPlanBeatSuggestionsMessage = 'Suggestion removed from this unsaved Chapter Plan. Save the Chapter Plan once when you finish reviewing the remaining beats.';
    renderChapterPlannerPreservingUi('chapter-optional-beats-section');
    setLog('Suggestion removed from this unsaved Chapter Plan. Save the Chapter Plan when your beat choices are complete.');
  }

  async function suggestChapterBeats() {
    if (!projectId || state.chapterPlanBeatSuggestionsLoading || state.bootstrap.read_only === true) return;
    const requestedDraftKey = chapterDraftKey();
    captureChapterPlannerDraft();
    if (state.chapterPlanDraftDirty === true) {
      setLog('Save the confirmed Chapter Direction before asking Italus to suggest optional beats.');
      return;
    }
    const savedDraft = state.chapterPlanDraft;
    state.chapterPlanBeatSuggestionsLoading = true;
    state.chapterPlanOptionalBeatsOpen = true;
    state.chapterPlanBeatSuggestionsMessage = 'Building optional beats from the saved Chapter Direction…';
    renderChapterPlannerPreservingUi('chapter-optional-beats-section');
    try {
      const response = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/chapter-plan/${state.chapterPlanBookNumber}/${state.chapterPlanChapterNumber}`
      );
      const candidates = ((response.chapter || {}).chapter_planning_vnext || {}).suggested_beats
        || (response.chapter_planning_vnext || {}).suggested_beats
        || [];
      if (chapterDraftKey() !== requestedDraftKey) return;
      const draft = state.chapterPlanDraft?.key === requestedDraftKey
        ? state.chapterPlanDraft
        : savedDraft;
      const beats = [...(draft.optional_beats || [])];
      const existingIds = new Set(beats.map((beat) => String(beat.beat_id || '')));
      const additions = candidates.filter((beat) => !existingIds.has(String(beat.beat_id || '')));
      additions.forEach((beat) => beats.push({ ...beat, approved: false, enabled: false }));
      beats.forEach((beat, index) => { beat.ordinal = index + 1; });
      draft.optional_beats = beats;
      state.chapterPlanDraft = draft;
      if (additions.length > 0) {
        state.chapterPlanDraftDirty = true;
        state.chapterPlanBeatSuggestionsMessage = `Italus added ${additions.length} editable suggestions to this unsaved Chapter Plan. Choose Use this beat for the ones you want, remove the others, then save the Chapter Plan once.`;
        setLog(`Italus added ${additions.length} optional beat suggestions to the unsaved plan. Review your choices, then save once.`);
      } else {
        state.chapterPlanBeatSuggestionsMessage = candidates.length
          ? 'All current suggestions are already listed below.'
          : 'No suggestions were returned. The saved direction remains valid; add an optional beat manually only if the chapter needs more scene direction.';
        setLog(candidates.length
          ? 'All current beat suggestions are already listed.'
          : 'No beats could be suggested from the saved Chapter Direction. Add more detail to What must advance or Ending condition, then save the plan.');
      }
    } catch (error) {
      state.chapterPlanBeatSuggestionsMessage = `Suggestions could not be loaded: ${error.message}`;
      setLog(`Optional beat suggestions could not be loaded: ${error.message}`);
    } finally {
      state.chapterPlanBeatSuggestionsLoading = false;
      renderChapterPlannerPreservingUi('chapter-optional-beats-section');
    }
  }

  function updateChapterDirectionNextStep() {
    const status = document.getElementById('chapter-direction-status');
    const confirmed = document.getElementById('chapter-direction-confirmed')?.checked === true;
    const suggestButton = document.getElementById('chapter-beat-suggest');
    if (status) {
      status.textContent = confirmed
        ? 'Direction confirmed in this draft. Save Chapter Plan, then open Optional Chapter Beats and choose Suggest Optional Beats.'
        : 'Choose and confirm the chapter direction before enabling required beats.';
    }
    if (suggestButton && confirmed) {
      suggestButton.disabled = true;
      suggestButton.title = 'Save the confirmed Chapter Direction before asking Italus to suggest optional beats.';
    }
  }

  function recoverChapterPlannerFromPreviousPack() {
    if (!mainPanel || state.activeSection !== 'chapter_planner') return;

    const snapshot = (state.chapterKnowledgePack || {}).recovery_snapshot || {};
    if (snapshot.available !== true) {
      setLog('No previous Chapter Knowledge selections are available to recover.');
      return;
    }

    const confirmed = window.confirm(
      'Recover the Canon and event selections from the previous prepared Chapter Knowledge? ' +
      'Your current kickoff, objective, restrictions, and Story Controls will be preserved. ' +
      'Nothing is saved until you press Save Chapter Plan.'
    );
    if (!confirmed) return;

    let recoveredCanon = 0;
    let recoveredEvents = 0;
    let skippedCanon = 0;
    let skippedEvents = 0;

    (snapshot.selected_canon_refs || []).forEach((ref) => {
      const recordId = String((ref || {}).record_id || '');
      if (!recordId) return;
      const row = mainPanel.querySelector(
        `[data-chapter-canon-row="${CSS.escape(recordId)}"]`
      );
      if (!row) {
        skippedCanon += 1;
        return;
      }
      moveChapterCanonRow(recordId, true);
      recoveredCanon += 1;
    });

    (snapshot.assigned_event_refs || []).forEach((ref) => {
      const recordId = String((ref || {}).record_id || '');
      if (!recordId) return;
      const row = mainPanel.querySelector(
        `[data-chapter-event-row="${CSS.escape(recordId)}"]`
      );
      if (!row) {
        skippedEvents += 1;
        return;
      }
      moveChapterEventCard(recordId, true);
      recoveredEvents += 1;
    });

    (snapshot.event_placements || []).forEach((placement) => {
      const recordId = String((((placement || {}).event_ref) || {}).record_id || '');
      if (!recordId) return;
      const row = mainPanel.querySelector(
        `#chapter-event-sequence-list [data-chapter-event-row="${CSS.escape(recordId)}"]`
      );
      if (!row) return;

      const assignments = [
        [`[data-chapter-event-position="${CSS.escape(recordId)}"]`, String(placement.position || 'flexible')],
        [`[data-chapter-event-role="${CSS.escape(recordId)}"]`, String(placement.chapter_role || '')],
        [`[data-chapter-event-relationship="${CSS.escape(recordId)}"]`, String(placement.relationship_to_anchor || '')],
        [`[data-chapter-event-anchor="${CSS.escape(recordId)}"]`, String((((placement || {}).anchor_event_ref) || {}).record_id || '')],
        [`[data-chapter-event-objective="${CSS.escape(recordId)}"]`, String(placement.objective || '')]
      ];

      assignments.forEach(([selector, value]) => {
        const control = row.querySelector(selector);
        if (control) control.value = value;
      });
    });

    markChapterPlannerDraftDirty();
    refreshChapterSelectedCountFromDom();
    refreshChapterAvailabilityCountsFromDom();

    if ((recoveredCanon + recoveredEvents) > 0) {
      const recoveryKey = [
        Number(state.chapterPlanBookNumber || 1),
        Number(state.chapterPlanChapterNumber || 1),
        Number(snapshot.source_chapter_plan_revision || 0)
      ].join(':');
      state.chapterRecoveryConsumedKey = recoveryKey;
      document.getElementById('chapter-recovery-note')?.remove();
    }

    const skipped = skippedCanon + skippedEvents;
    setLog(
      `Recovered ${recoveredCanon} Canon selection(s) and ${recoveredEvents} event(s) from previous Chapter Knowledge.` +
      (skipped ? ` ${skipped} previous item(s) were skipped because they are not available in the current Canon for This Book.` : '') +
      ' Review the recovered chapter, then Save Chapter Plan. Prepare Chapter Knowledge afterward.'
    );
  }

  function cacheBookRuntimeContextForBook(status, fallbackBookNumber = 0) {
    const targets = Array.isArray((status || {}).targets) ? status.targets : [];
    const targetBookNumber = Number(
      (status || {}).requested_book_number
      || fallbackBookNumber
      || ((targets[0] || {}).book_number)
      || 0
    );
    if (!targetBookNumber) return;
    state.bookRuntimeContextByBook[String(targetBookNumber)] = status;
  }

  function clearBookRuntimeContextForBook(bookNumber) {
    const key = String(Number(bookNumber || 0));
    if (!key || key === '0') return;
    delete state.bookRuntimeContextByBook[key];
  }

  function bookRuntimeContextForBook(bookNumber) {
    const key = String(Number(bookNumber || 0));
    return state.bookRuntimeContextByBook[key] || state.bookRuntimeContext || {};
  }

  function chapterPlanApprovalBlockerForCurrentBook() {
    const bookNumber = Number(state.chapterPlanBookNumber || 1);
    const status = bookRuntimeContextForBook(bookNumber);
    const target = (status.targets || []).find((item) => Number(item.book_number) === bookNumber) || {};
    return (target.blockers || []).find((item) => String(item.code || '') === 'book_plan_not_approved') || null;
  }

  function currentBookKnowledgeTarget() {
    const bookNumber = Number(state.chapterPlanBookNumber || 1);
    const status = bookRuntimeContextForBook(bookNumber);
    return (status.targets || []).find((item) => Number(item.book_number) === bookNumber) || {};
  }

  function showChapterSaveRequiredModal(nextActionLabel) {
    let modal = document.getElementById('chapter-save-required-modal');
    if (modal) modal.remove();
    modal = document.createElement('div');
    modal.id = 'chapter-save-required-modal';
    modal.className = 'workspace-modal-backdrop';
    modal.innerHTML = `
      <div class="workspace-modal-card" role="dialog" aria-modal="true" aria-labelledby="chapter-save-required-title">
        <h3 id="chapter-save-required-title">Save this Chapter Plan first</h3>
        <p>You have unsaved chapter changes. Save the Chapter Plan so Chapter Knowledge can be prepared from the selections, event order, kickoff, objectives, restrictions, and Story Controls currently on screen.</p>
        <p><strong>Next step after saving:</strong> ${escapeHtml(nextActionLabel || 'continue with Chapter Knowledge preparation')}.</p>
        <div class="workspace-action-row">
          <button type="button" class="primary-action" id="chapter-modal-save" title="Saves the current Chapter Plan before you continue to Chapter Knowledge preparation.">Save Chapter Plan</button>
          <button type="button" class="secondary-action" id="chapter-modal-cancel" title="Closes this message and returns to the unsaved Chapter Plan without changing anything.">Keep Editing</button>
        </div>
      </div>`;
    document.body.appendChild(modal);
    modal.querySelector('#chapter-modal-cancel')?.addEventListener('click', () => modal.remove());
    modal.querySelector('#chapter-modal-save')?.addEventListener('click', async () => {
      modal.remove();
      await saveChapterPlanner();
    });
  }


  function renderChapterPlanner(bootstrap) {
    setHeading('Chapter Planner');

    const plannerLibraryChapters = ((((state.authorLibrary || {}).universal || {}).chapters || {}).items || []);
    const plannerLibraryBooks = ((((state.authorLibrary || {}).universal || {}).books || {}).items || []);
    const plannerLibraryChapter = plannerLibraryChapters.find((item) =>
      Number(item.book_number || 0) === Number(state.chapterPlanBookNumber || 1)
      && Number(item.chapter_number || 0) === Number(state.chapterPlanChapterNumber || 1)
    ) || {};
    const plannerLocked = plannerLibraryChapter.planner_locked === true;
    const continuityLocked = plannerLibraryChapter.continuity_locked === true;
    const upstreamCorrectionLocked = plannerLibraryChapter.upstream_correction_locked === true;
    const upstreamCorrection = plannerLibraryChapter.upstream_correction || {};
    const continuityReopening = plannerLibraryChapter.continuity_reopening === true;
    const continuityReopenMode = String(plannerLibraryChapter.continuity_reopen_mode || '');
    const readOnly = bootstrap.read_only === true || plannerLocked;
    const loading = state.chapterPlanLoading === true || state.chapterPlanSaving === true;
    const manifest = bootstrap.manifest || {};
    const bookCount = Math.max(1, Number(manifest.book_count || 1));
    const chaptersPerBook = Math.max(1, Number(manifest.chapters_per_book || 1));
    state.chapterPlanBookNumber = Math.min(
      bookCount,
      Math.max(1, Number(state.chapterPlanBookNumber || 1))
    );
    state.chapterPlanChapterNumber = Math.min(
      chaptersPerBook,
      Math.max(1, Number(state.chapterPlanChapterNumber || 1))
    );

    const response = state.chapterPlan || {};
    const savedChapter = response.chapter || {
      book_number: state.chapterPlanBookNumber,
      chapter_number: state.chapterPlanChapterNumber,
      chapter_title: '',
      chapter_decorator: 'none',
      lifecycle_state: 'draft',
      revision: 0,
      selected_canon_refs: [],
      assigned_event_refs: [],
      event_placements: [],
      generation_kickoff: '',
      pov: [],
      pov_type: '',
      pov_omniscient_style: '',
      chapter_objective: '',
      restrictions: [],
      story_control_refs: [],
      validation: { valid: true, issues: [] },
      freshness: { fresh: true, changes: [] },
      generation_readiness: { ready: false, generation_enabled: false }
    };
    const chapter = chapterForRender(savedChapter);
    const chapterTitle = String(chapter.chapter_title || '').trim();
    const chapterDecorator = chapterDecoratorValue(chapter.chapter_decorator);

    const catalog = state.chapterPlanBookCatalog || { categories: [] };
    const effectiveScope = state.chapterPlanEffectiveScope || { selection_ids: [] };
    const effectiveIds = new Set(
      (effectiveScope.selection_ids || []).map((value) => String(value || ''))
    );
    const allCatalogItems = (catalog.categories || []).flatMap((category) => category.items || []);
    const catalogById = Object.fromEntries(
      allCatalogItems.map((item) => [String(item.record_id || ''), item])
    );
    const catalogItems = allCatalogItems.filter((item) =>
      effectiveIds.has(String(item.record_id || ''))
    );
    const selectedIds = new Set(
      (chapter.selected_canon_refs || []).map((item) => String(item.record_id || ''))
    );
    const povIds = new Set(
      (chapter.pov || []).map((item) => String(item.record_id || ''))
    );
    const povType = String(chapter.pov_type || '');
    const povOmniscientStyle = String(chapter.pov_omniscient_style || '');
    const povCharacterSelectionDisabled = !povType || povType === 'third_person_objective';
    const povTypeOptions = [
      ['', 'Not configured'],
      ['first_person', 'First-Person'],
      ['second_person', 'Second-Person'],
      ['third_person_limited', 'Third-Person Limited'],
      ['third_person_omniscient', 'Third-Person Omniscient'],
      ['third_person_objective', 'Third-Person Objective'],
      ['choral_collective', 'Choral / Collective']
    ];
    const omniscientStyleOptions = [
      ['restrained', 'Restrained Omniscient'],
      ['broad', 'Broad Omniscient'],
      ['narrator_led', 'Narrator-Led Omniscient']
    ];
    const povHelpByType = {
      '': 'Choose the narrative perspective first. Character POV checkboxes stay disabled until the selected type uses character interior access.',
      first_person: 'Exactly one selected Character may be POV. That Character narrates in first person; all other characters remain fully interactive but their private interiors stay inaccessible.',
      second_person: 'Exactly one selected Character may be POV. The focal Character is rendered through second-person narration; other characters remain external participants.',
      third_person_limited: 'Exactly one selected Character may be POV. Third-person narration may enter only that Character\'s interior; other characters may speak, act, and interact normally.',
      third_person_omniscient: 'One or more selected Characters may be authorized for interior access. The omniscient style controls how the narrator moves among those interiors; rapid ungrounded head-hopping remains prohibited.',
      third_person_objective: 'No Character POV is used. Narration remains external and may report observable action, dialogue, expression, sound, and environment without direct access to any private interior.',
      choral_collective: 'Select at least two Characters to form the collective voice. Shared knowledge may be narrated collectively; private knowledge belonging to one member must not silently become group knowledge.'
    };
    const assignedEventIds = new Set(
      (chapter.assigned_event_refs || []).map((item) => String(item.record_id || ''))
    );
    const selectedStoryControlIds = new Set(
      (chapter.story_control_refs || []).map((value) => String(value || ''))
    );
    const storyControls = (state.storyControls || {}).controls || [];
    const revealThreads = (state.plannerRevealCatalog || {}).threads || [];
    const bookScopeBook = (((state.bookScope || {}).document || {}).books || []).find((item) => Number(item.book_number) === Number(state.chapterPlanBookNumber)) || {};
    const bookScopeApproved = bookScopeBook.approval_status === 'approved' && bookScopeBook.approval_fresh === true;
    const knowledgePackStatusPending = state.chapterKnowledgePack === null;
    const chapterKnowledgePack = state.chapterKnowledgePack || {};
    const knowledgePackStatus = String(chapterKnowledgePack.status || 'missing');
    const knowledgePackBlockers = chapterKnowledgePack.blockers || [];
    const knowledgePackUnlockEvaluations = chapterKnowledgePack.unlock_evaluations || [];
    const knowledgePackTokens = chapterKnowledgePack.token_accounting || {};
    const knowledgePackFile = chapterKnowledgePack.pack || {};
    const recoverySnapshot = chapterKnowledgePack.recovery_snapshot || {};
    const knowledgePackDisplayStatus = knowledgePackStatusPending
      ? 'Checking…'
      : knowledgePackFile.current === true
        ? 'Current'
        : knowledgePackFile.exists === true
          ? 'Needs Update'
          : chapterKnowledgePack.compiler_ready === true
            ? 'Ready to Prepare'
            : labelFor(knowledgePackStatus || 'Blocked');
    const knowledgePackBusy = state.chapterKnowledgePackLoading === true;
    const bookKnowledgeCompileBusy = state.chapterBookKnowledgeCompileLoading === true;
    const bookKnowledgeOnlyBlocker = knowledgePackBlockers.length > 0
      && knowledgePackBlockers.every((item) => String(item.code || '') === 'book_runtime_context_not_current');
    const bookKnowledgeTarget = currentBookKnowledgeTarget();
    const bookPlanApprovalBlocker = chapterPlanApprovalBlockerForCurrentBook();
    const bookKnowledgeIsCurrent = String(bookKnowledgeTarget.status || '') === 'current';
    const bookKnowledgeCompileAllowed = bookKnowledgeTarget.compiler_ready === true && !bookKnowledgeIsCurrent;
    const chapterDraftDirty = state.chapterPlanDraftDirty === true;
    const directionsBusy = state.chapterPlanDirectionsLoading === true;
    const amendBusy = state.chapterPlanAmendLoading === true;
    const storyDraft = (state.chapterPlanDraft && state.chapterPlanDraft.key === chapterDraftKey())
      ? (state.chapterPlanDraft.story_control_form || {})
      : {};
    const chapterDevelopment = chapter.chapter_development || {};
    const chapterDirection = chapter.chapter_direction || {};
    const chapterBeats = chapter.optional_beats || [];
    const beatMasterDisabled = chapterBeats.length === 0;
    const vnext = chapter.chapter_planning_vnext || response.chapter_planning_vnext || {};
    const directionRecommendation = chapterDirection.recommendation || vnext.recommendation || {};
    const selectedDevelopmentType = String(chapterDevelopment.selected_type || chapterDirection.development_type || '');
    const directionConfirmed = chapterDirection.author_confirmed === true || chapterDevelopment.author_confirmed === true;
    const directionStatus = String((vnext.direction_validation || {}).status || '');
    const savedLocationFlow = chapter.location_flow || {};
    const derivedLocationFlow = vnext.location_flow || {};
    const planConsistency = vnext.plan_consistency || { status: 'PASS', cards: [] };
    const locationMode = String(savedLocationFlow.mode || '');
    const selectedLocationItems = allCatalogItems.filter((item) =>
      selectedIds.has(String(item.record_id || ''))
      && (String(item.record_type || '').toLowerCase() === 'location'
        || String(item.record_group_id || '').toLowerCase() === 'locations')
    );
    const locationRoleById = {};
    (savedLocationFlow.reference_location_ids || []).forEach((id) => { locationRoleById[String(id)] = 'reference_only'; });
    (savedLocationFlow.scene_locations || []).forEach((id) => { locationRoleById[String(id)] = 'scene_location'; });
    (savedLocationFlow.paths || []).forEach((path) => {
      (path.stages || []).forEach((stage) => { if (stage.location_ref) locationRoleById[String(stage.location_ref)] = String(stage.role || ''); });
      const destination = path.destination || {};
      if (destination.location_ref && destination.status === 'not_reached') locationRoleById[String(destination.location_ref)] = 'destination_not_reached';
    });
    const locationRoleOptions = locationMode === 'separate_scenes'
      ? [['', 'Choose how this location is used'], ['scene_location', 'Appears in a separate on-page scene'], ['reference_only', 'Reference only—not visited']]
      : [['', 'Choose how this location is used'], ['start_here', 'Start here'], ['depart_from', 'Depart from'], ['travel_through', 'Travel through'], ['stop_here', 'Stop here'], ['arrive_here', 'Arrive here'], ['end_here', 'End here'], ['arrive_and_end', 'Arrive and end here'], ['destination_not_reached', 'Planned destination—not reached'], ['reference_only', 'Reference only—not visited']];
    const locationFlowRows = selectedLocationItems.map((item) => {
      const recordId = String(item.record_id || '');
      return `<label class="chapter-location-use-row"><span>${escapeHtml(item.label || recordId)}</span><select data-chapter-location-role="${escapeHtml(recordId)}" ${readOnly || loading || !locationMode ? 'disabled' : ''}>${locationRoleOptions.map(([value, label]) => `<option value="${value}" ${locationRoleById[recordId] === value ? 'selected' : ''}>${escapeHtml(label)}</option>`).join('')}</select></label>`;
    }).join('');
    const selectedParticipantItems = allCatalogItems.filter((item) =>
      selectedIds.has(String(item.record_id || ''))
      && (String(item.record_type || '').toLowerCase() === 'character'
        || String(item.record_group_id || '').toLowerCase() === 'characters')
    );
    const orderedLocationPathRows = (savedLocationFlow.paths || []).map((path, pathIndex) => {
      const pathId = String(path.path_id || `path_${pathIndex + 1}`);
      const travelerIds = new Set((path.traveler_refs || []).map((value) => String(value || '')));
      const stages = (path.stages || []).map((stage, stageIndex) => {
        const isLocal = !String(stage.location_ref || '') && Boolean(String(stage.chapter_local_label || ''));
        const placeValue = isLocal ? '__chapter_local__' : String(stage.location_ref || '');
        return `<div class="chapter-location-stage" data-chapter-location-stage="${stageIndex}">
          <label>Stage ${stageIndex + 1}<select data-chapter-location-stage-place ${readOnly || loading ? 'disabled' : ''}>
            <option value="">Choose a selected location</option>
            ${selectedLocationItems.map((item) => `<option value="${escapeHtml(item.record_id || '')}" ${placeValue === String(item.record_id || '') ? 'selected' : ''}>${escapeHtml(item.label || item.record_id || '')}</option>`).join('')}
            <option value="__chapter_local__" ${isLocal ? 'selected' : ''}>Chapter-local stop or sublocation</option>
          </select></label>
          <label>Use<select data-chapter-location-stage-role ${readOnly || loading ? 'disabled' : ''}>${[['start_here', 'Start here'], ['depart_from', 'Depart from'], ['travel_through', 'Travel through'], ['stop_here', 'Stop here'], ['arrive_here', 'Arrive here'], ['end_here', 'End here'], ['arrive_and_end', 'Arrive and end here']].map(([value, label]) => `<option value="${value}" ${String(stage.role || '') === value ? 'selected' : ''}>${label}</option>`).join('')}</select></label>
          <label class="chapter-location-local-field" ${isLocal ? '' : 'hidden'}>Local setting name<input data-chapter-location-local-label value="${escapeHtml(stage.chapter_local_label || '')}" placeholder="Example: roadside village" ${readOnly || loading ? 'disabled' : ''}></label>
          <label class="chapter-location-local-field" ${isLocal ? '' : 'hidden'}>Parent selected location<select data-chapter-location-parent ${readOnly || loading ? 'disabled' : ''}><option value="">Choose parent</option>${selectedLocationItems.map((item) => `<option value="${escapeHtml(item.record_id || '')}" ${String(stage.parent_location_ref || '') === String(item.record_id || '') ? 'selected' : ''}>${escapeHtml(item.label || item.record_id || '')}</option>`).join('')}</select></label>
          <button type="button" class="secondary-action compact-action" data-chapter-location-stage-remove data-path-id="${escapeHtml(pathId)}" data-stage-index="${stageIndex}" ${readOnly || loading ? 'disabled' : ''}>Remove Stage</button>
        </div>`;
      }).join('');
      const destinationId = String((path.destination || {}).status || '') === 'not_reached' ? String((path.destination || {}).location_ref || '') : '';
      return `<article class="chapter-location-path" data-chapter-location-path="${escapeHtml(pathId)}">
        <div class="chapter-location-path-heading"><strong>Movement path ${pathIndex + 1}</strong><button type="button" class="secondary-action compact-action" data-chapter-location-path-remove data-path-id="${escapeHtml(pathId)}" ${readOnly || loading ? 'disabled' : ''}>Remove Path</button></div>
        <fieldset><legend>Travelling characters</legend><div class="chapter-location-travelers">${selectedParticipantItems.map((item) => `<label><input type="checkbox" data-chapter-location-traveler value="${escapeHtml(item.record_id || '')}" ${travelerIds.has(String(item.record_id || '')) ? 'checked' : ''} ${readOnly || loading ? 'disabled' : ''}> ${escapeHtml(item.label || item.record_id || '')}</label>`).join('') || '<span class="placeholder">No selected characters.</span>'}</div></fieldset>
        <div class="chapter-location-stage-list">${stages || '<div class="workspace-disabled-note">No stages yet. Add the on-page locations in narrative order.</div>'}</div>
        <div class="chapter-location-path-actions"><button type="button" class="secondary-action compact-action" data-chapter-location-stage-add data-path-id="${escapeHtml(pathId)}" ${readOnly || loading ? 'disabled' : ''}>Add Movement Stage</button></div>
        <label>Planned destination not reached (optional)<select data-chapter-location-destination ${readOnly || loading ? 'disabled' : ''}><option value="">None</option>${selectedLocationItems.map((item) => `<option value="${escapeHtml(item.record_id || '')}" ${destinationId === String(item.record_id || '') ? 'selected' : ''}>${escapeHtml(item.label || item.record_id || '')}</option>`).join('')}</select></label>
      </article>`;
    }).join('');
    const consistencyCards = (planConsistency.cards || []).map((card) => `<article class="chapter-consistency-card is-${escapeHtml(String(planConsistency.status || 'review').toLowerCase())}"><strong>${escapeHtml(card.section || 'Planning conflict')}</strong><p>${escapeHtml(card.message || '')}</p><p><strong>What to do:</strong> ${escapeHtml(card.author_action || '')}</p><div class="chapter-consistency-actions">${(card.navigation_targets || []).map((target) => `<button type="button" class="secondary-action compact-action" data-chapter-consistency-target="${escapeHtml(target)}">Go to ${escapeHtml(target === 'chapter-direction-ending' ? 'Ending condition' : target === 'chapter-generation-kickoff-section' ? 'Generation Kickoff' : target === 'chapter-development-section' ? 'Chapter Development' : 'Location Flow')}</button>`).join('')}</div></article>`).join('');
    const developmentDefinitions = [
      ['introduce', 'Introduce — begin a development'],
      ['continue', 'Continue — carry an active development forward'],
      ['escalate', 'Escalate — increase conflict, danger, certainty, or cost'],
      ['apex', 'Apex — deliver the decisive turn'],
      ['resolve', 'Resolve — complete the active development'],
      ['aftermath', 'Aftermath — dramatize consequences'],
      ['transition', 'Transition — move time, place, or viewpoint focus']
    ];
    const beatRows = chapterBeats.map((beat, index) => {
      const beatId = String(beat.beat_id || `beat-${index + 1}`);
      const stale = String(beat.source_plan_sha256 || '') && String(beat.source_plan_sha256 || '') !== String(chapterDirection.source_plan_sha256 || '');
      const conflict = (beat.preflight || {}).status === 'FAIL';
      const canMoveEarlier = chapterBeatCanMove(chapterBeats, index, -1);
      const canMoveLater = chapterBeatCanMove(chapterBeats, index, 1);
      const orderControls = canMoveEarlier || canMoveLater
        ? `<div class="chapter-beat-order" aria-label="Beat order controls">
            ${canMoveEarlier ? `<button type="button" class="secondary-action compact-action chapter-beat-action" data-chapter-beat-move="earlier" data-beat-id="${escapeHtml(beatId)}" aria-label="Move beat earlier" data-tooltip="Moves this beat earlier within its current Chapter Development group. Canon-authority boundaries and dependencies remain fixed." ${readOnly || loading ? 'disabled' : ''}>Earlier</button>` : ''}
            ${canMoveLater ? `<button type="button" class="secondary-action compact-action chapter-beat-action" data-chapter-beat-move="later" data-beat-id="${escapeHtml(beatId)}" aria-label="Move beat later" data-tooltip="Moves this beat later within its current Chapter Development group. Canon-authority boundaries and dependencies remain fixed." ${readOnly || loading ? 'disabled' : ''}>Later</button>` : ''}
          </div>`
        : `<div class="chapter-beat-position" title="This order is fixed by the Chapter Plan authority.">Beat ${index + 1} of ${chapterBeats.length}</div>`;
      return `<article class="chapter-beat-row ${stale ? 'is-stale' : ''} ${conflict ? 'is-conflict' : ''}" data-chapter-beat-row="${escapeHtml(beatId)}" data-chapter-beat-origin="${escapeHtml(beat.origin || 'author')}">
        ${orderControls}
        <label>Beat title<input data-chapter-beat-title maxlength="160" value="${escapeHtml(beat.title || '')}" ${readOnly || loading ? 'disabled' : ''}></label>
        <label>What should happen?<textarea data-chapter-beat-instruction ${readOnly || loading ? 'disabled' : ''}>${escapeHtml(beat.instruction || '')}</textarea></label>
        <div class="chapter-beat-options">
          <label class="chapter-beat-use"><input type="checkbox" data-chapter-beat-use ${beat.enabled === true ? 'checked' : ''} ${readOnly || loading ? 'disabled' : ''}> <span><strong>Use this beat</strong><small>Approves it, includes it in Chapter Knowledge, and requires it in the prose.</small></span></label>
          <button type="button" class="secondary-action compact-action chapter-beat-action" data-chapter-beat-remove data-beat-id="${escapeHtml(beatId)}" data-tooltip="Removes this beat from the unsaved Chapter Plan draft. Save the Chapter Plan once after all beat choices are complete." ${readOnly || loading ? 'disabled' : ''}>Remove Beat</button>
        </div>
        ${stale ? '<p class="workspace-warning-note">This direction changed after the chapter was prepared. Review this beat before using it.</p>' : ''}
        ${conflict ? '<p class="workspace-error-note">This beat conflicts with current chapter authority. Edit or disable it before preparing Chapter Knowledge.</p>' : ''}
      </article>`;
    }).join('');
    const placementByEvent = {};
    (chapter.event_placements || []).forEach((placement) => {
      const eventId = String(((placement || {}).event_ref || {}).record_id || '');
      if (eventId) placementByEvent[eventId] = placement;
    });

    const canonRow = (item, isSelected) => {
      const recordId = String(item.record_id || '');
      const isCharacter = String(item.record_group_id || '') === 'characters' || String(item.record_type || '') === 'character';
      const isPov = povIds.has(recordId);
      const storedRef = (chapter.selected_canon_refs || []).find((ref) => String(ref.record_id || '') === recordId) || {};
      const hideName = storedRef.hide_name_in_prose === true;
      return `
        <article class="chapter-canon-choice-row book-canon-browser-row ${isSelected ? 'is-selected' : ''}" data-chapter-canon-row="${escapeHtml(recordId)}">
          <input type="checkbox" data-chapter-canon-ref="${escapeHtml(recordId)}" ${isSelected ? 'checked' : ''} hidden />
          <div class="book-canon-browser-main">
            <strong>${escapeHtml(item.label || recordId)}</strong>
            <small>${escapeHtml(item.summary || labelFor(item.record_group_id || item.record_type || 'Canon'))}</small>
            <div class="chapter-canon-choice-flags">
              <label class="book-canon-batch-check chapter-batch-row-selector" title="${isSelected ? 'Select this row for Return Selected' : 'Select this row for Add Selected'}"><input type="checkbox" data-chapter-canon-batch-ref="${escapeHtml(recordId)}" ${readOnly || loading ? 'disabled' : ''} /><span>Select</span></label>
              ${isCharacter && isSelected ? `<label class="chapter-pov-choice" title="Hide this character's Canon name from the chapter prose"><input type="checkbox" data-chapter-hide-name="${escapeHtml(recordId)}" ${hideName ? 'checked' : ''} ${readOnly || loading ? 'disabled' : ''} /><span>Hide canonical name in prose</span></label>` : ''}
              ${isCharacter && isSelected ? `
                 <div class="chapter-name-presentation" data-chapter-presentation-wrap="${escapeHtml(recordId)}" ${hideName ? '' : 'hidden'}>
                   <details class="chapter-name-presentation-details">
                     <summary class="secondary-action compact-action chapter-name-presentation-configure" title="Optional: choose how this hidden-name character is described in this chapter or in individual events. Leave fields blank to use authorized Canon and Story Controls.">Choose character descriptions</summary>
                     <div class="chapter-name-presentation-fields">
                       <label class="chapter-name-presentation-chapter-field">Chapter-wide description (optional)
                         <input type="text" maxlength="80" data-chapter-presentation-name="${escapeHtml(recordId)}" value="${escapeHtml(String(storedRef.presentation_name || ''))}" placeholder="Leave blank for authorized context" ${readOnly || loading ? 'disabled' : ''} />
                       </label>
                       <small class="chapter-name-presentation-guidance">Leave blank to use authorized Canon and Story Controls. Do not reveal protected names or relationships.</small>
                       ${(chapter.assigned_event_refs || []).map((eventRef, index) => {
                         const eventId = String(eventRef.record_id || '');
                         const eventItem = catalogById[eventId] || {};
                         const eventLabel = String(eventItem.label || eventRef.label || ((placementByEvent[eventId] || {}).event_ref || {}).label || '').trim();
                         const displayLabel = eventLabel && eventLabel !== eventId ? eventLabel : 'Selected event #' + (index + 1);
                         const value = String(((storedRef.event_presentations || {})[eventId]) || '');
                         return `<label class="chapter-name-presentation-event-field"><span title="${escapeHtml(displayLabel)}">${escapeHtml(displayLabel.length > 74 ? displayLabel.slice(0, 71).trimEnd() + '…' : displayLabel)} — optional description</span>
                           <input type="text" maxlength="80" data-chapter-event-presentation data-chapter-presentation-character="${escapeHtml(recordId)}" data-chapter-event-presentation="${escapeHtml(eventId)}" value="${escapeHtml(value)}" placeholder="Event-only description (optional)" ${readOnly || loading ? 'disabled' : ''} />
                         </label>`;
                       }).join('')}
                     </div>
                   </details>
                 </div>` : ''}
               ${isCharacter ? `<label class="chapter-pov-choice" data-chapter-pov-wrap="${escapeHtml(recordId)}" ${isSelected ? '' : 'hidden'} title="${povCharacterSelectionDisabled ? 'Choose a POV type that allows character interior access first.' : 'Uses this selected character for interior point of view under the chosen POV type. Other selected characters can still speak, act, and interact.'}"><input type="checkbox" data-chapter-pov-ref="${escapeHtml(recordId)}" ${isPov ? 'checked' : ''} ${readOnly || loading || povCharacterSelectionDisabled ? 'disabled' : ''} /><span>POV</span></label>` : ''}
            </div>
          </div>
          <div class="chapter-row-actions">
            ${isSelected
              ? `<button type="button" class="secondary-action compact-action book-canon-row-action-button" data-chapter-canon-return="${escapeHtml(recordId)}" title="Returns this Canon item from the current chapter only. It remains in Canon for This Book and Master Canon. Save the Chapter Plan to keep the change." ${readOnly || loading ? 'disabled' : ''}>Return</button>`
              : `<button type="button" class="primary-action compact-action book-canon-row-action-button" data-chapter-canon-add="${escapeHtml(recordId)}" title="Adds this Canon item to the current chapter. It does not change Master Canon or remove the item from later chapters. Save the Chapter Plan to keep the change." ${readOnly || loading ? 'disabled' : ''}>Add to Chapter</button>`}
          </div>
        </article>
      `;
    };
    const selectedCanonRows = (chapter.selected_canon_refs || []).map((ref) => {
      const recordId = String((ref || {}).record_id || '');
      const recordType = String((ref || {}).record_type || 'canon');
      const groupByType = { character: 'characters', location: 'locations', event: 'events', interaction: 'interactions' };
      return catalogById[recordId] || {
        record_id: recordId,
        record_type: recordType,
        record_group_id: groupByType[recordType] || '',
        label: (ref || {}).label || recordId,
        summary: `Saved ${labelFor(recordType)} chapter selection`
      };
    }).filter((item) => item.record_id).map((item) => canonRow(item, true)).join('');
    const availableCanonItems = catalogItems
      .filter((item) => !selectedIds.has(String(item.record_id || '')) && ['characters','locations'].includes(String(item.record_group_id || '')));
    const availableCanonRows = availableCanonItems
      .map((item) => canonRow(item, false)).join('');

    const events = ((state.chapterPlanEventCandidates || {}).candidates || [])
      .filter((item) => item.in_book_scope === true);
    const eventById = {};
    events.forEach((item) => { eventById[String(item.record_id || '')] = item; });
    (chapter.assigned_event_refs || []).forEach((ref) => {
      const recordId = String((ref || {}).record_id || '');
      if (!recordId || eventById[recordId]) return;
      eventById[recordId] = {
        record_id: recordId,
        record_type: 'event',
        record_group_id: 'events',
        label: (ref || {}).label || recordId,
        summary: 'Saved Chapter event selection',
        date_or_sequence: ''
      };
    });
    const assignedOrder = (chapter.event_placements || []).map((placement) =>
      String(((placement || {}).event_ref || {}).record_id || '')
    ).filter(Boolean);
    (chapter.assigned_event_refs || []).forEach((ref) => {
      const id = String(ref.record_id || '');
      if (id && !assignedOrder.includes(id)) assignedOrder.push(id);
    });

    const eventCard = (item, assigned) => {
      const recordId = String(item.record_id || '');
      const placement = placementByEvent[recordId] || {};
      const position = String(placement.position || 'flexible');
      const chapterRole = String(placement.chapter_role || '');
      const relationship = String(placement.relationship_to_anchor || '');
      const anchorId = String(((placement.anchor_event_ref || {}).record_id) || '');
      const objective = String(placement.objective || '');
      const technical = [item.date_or_sequence, item.story_code].filter(Boolean).join(' · ');
      const assignedControls = assigned
        ? `<div class="chapter-event-controls">
            <label>Role
              <select data-chapter-event-role="${escapeHtml(recordId)}">
                <option value="">Choose role</option>
                ${['opening','historical_anchor','setup','escalation','reaction','discussion','investigation','reveal','consequence','transition','closing_beat']
                  .map((value) => `<option value="${value}" ${value === chapterRole ? 'selected' : ''}>${escapeHtml(labelFor(value))}</option>`).join('')}
              </select>
            </label>
            <label>Placement
              <select data-chapter-event-position="${escapeHtml(recordId)}">
                ${['opening','early','middle','late','ending','after_break','flexible']
                  .map((value) => `<option value="${value}" ${value === position ? 'selected' : ''}>${escapeHtml(labelFor(value))}</option>`).join('')}
              </select>
            </label>
            <label>Relationship
              <select data-chapter-event-relationship="${escapeHtml(recordId)}">
                <option value="">No anchor relationship</option>
                ${['follows','precedes','same_anchor','parallel_reaction','alternate_perspective','caused_by','consequence_of','occurs_during','immediately_after','discusses','reaction_to','hears_report_of','remembers']
                  .map((value) => `<option value="${value}" ${value === relationship ? 'selected' : ''}>${escapeHtml(labelFor(value))}</option>`).join('')}
              </select>
            </label>
            <label>Anchor event
              <select data-chapter-event-anchor="${escapeHtml(recordId)}">
                <option value="">None</option>
                ${events.filter((candidate) => String(candidate.record_id || '') !== recordId).map((candidate) => `
                  <option value="${escapeHtml(candidate.record_id || '')}" ${String(candidate.record_id || '') === anchorId ? 'selected' : ''}>${escapeHtml(candidate.label || candidate.summary || candidate.record_id || '')}</option>
                `).join('')}
              </select>
            </label>
            <label class="chapter-event-objective">Beat objective
              <textarea rows="2" data-chapter-event-objective="${escapeHtml(recordId)}" placeholder="What must this beat accomplish?">${escapeHtml(objective)}</textarea>
            </label>
            <div class="planner-sequence-actions">
              <button type="button" data-event-move="up" data-record-id="${escapeHtml(recordId)}" title="Moves this event earlier in the chapter’s planned event sequence. Save the Chapter Plan to keep the new order.">↑ Earlier</button>
              <button type="button" data-event-move="down" data-record-id="${escapeHtml(recordId)}" title="Moves this event later in the chapter’s planned event sequence. Save the Chapter Plan to keep the new order.">↓ Later</button>
            </div>
          </div>`
        : '';
      return `
        <article class="chapter-event-card ${assigned ? 'is-selected' : ''}" data-chapter-event-row="${escapeHtml(recordId)}">
          <input type="checkbox" data-chapter-event-ref="${escapeHtml(recordId)}" ${assigned ? 'checked' : ''} hidden />
          <div class="chapter-event-card-head">
            <div>
              <strong>${escapeHtml(item.label || item.summary || recordId)}</strong>
              <small>${escapeHtml(technical || 'Canon event')}</small>
            </div>
            <div class="chapter-row-actions">
              <label class="book-canon-batch-check" title="Mark for batch action"><input type="checkbox" data-chapter-event-batch-ref="${escapeHtml(recordId)}" ${readOnly || loading ? 'disabled' : ''} /></label>
              ${assigned
                ? `<button type="button" class="secondary-action compact-action" data-event-return="${escapeHtml(recordId)}" title="Returns this event from the current chapter only. It remains available to later chapters and books. Save the Chapter Plan to keep the change." ${readOnly || loading ? 'disabled' : ''}>Return</button>`
                : `<button type="button" class="primary-action compact-action" data-event-add="${escapeHtml(recordId)}" title="Adds this event to the current chapter’s event sequence. It remains available to later chapters and books. Save the Chapter Plan to keep the change." ${readOnly || loading ? 'disabled' : ''}>Add to Chapter</button>`}
            </div>
          </div>
          <p>${escapeHtml(item.summary || 'No event summary available.')}</p>
          ${assignedControls}
        </article>`;
    };

    const eventSequenceRows = assignedOrder
      .map((recordId) => eventById[recordId])
      .filter(Boolean)
      .map((item) => eventCard(item, true)).join('');
    const availableEvents = events
      .filter((item) => !assignedEventIds.has(String(item.record_id || '')));
    const availableEventRows = availableEvents
      .map((item) => eventCard(item, false)).join('');

    const recoveryKey = [
      Number(state.chapterPlanBookNumber || 1),
      Number(state.chapterPlanChapterNumber || 1),
      Number(recoverySnapshot.source_chapter_plan_revision || 0)
    ].join(':');
    const recoveryCanBeOffered = recoverySnapshot.available === true
      && selectedIds.size === 0
      && assignedEventIds.size === 0
      && state.chapterRecoveryConsumedKey !== recoveryKey
      && (
        Number(recoverySnapshot.selected_canon_count || 0) > 0
        || Number(recoverySnapshot.assigned_event_count || 0) > 0
      );
    const recoveryNotice = recoveryCanBeOffered
      ? `<div id="chapter-recovery-note" class="workspace-warning-note chapter-recovery-note">
          <strong>Previous Chapter Knowledge selections are available.</strong>
          The current saved Chapter Plan contains no selected Canon or sequenced events, while the previous
          prepared Chapter Knowledge (from saved Chapter Plan version
          ${escapeHtml(number(recoverySnapshot.source_chapter_plan_revision || 0))}) contains
          ${escapeHtml(number(recoverySnapshot.selected_canon_count || 0))} Canon selection(s) and
          ${escapeHtml(number(recoverySnapshot.assigned_event_count || 0))} event(s).
          That Chapter Knowledge is outdated and is not the current Chapter Plan.
          <div class="workspace-action-row compact-action-row">
            <button type="button" id="chapter-recover-previous-pack" class="secondary-action compact-action"
              title="Restores Canon and event selections from previously prepared Chapter Knowledge into the on-screen Chapter Plan. Review and save the Chapter Plan to keep them."
              ${readOnly || loading ? 'disabled' : ''}>Recover Previous Selections</button>
          </div>
        </div>`
      : '';

    const eventOptions = events.map((item) => `
      <option value="${escapeHtml(item.record_id || '')}"
        ${String(state.chapterPlanAnchorEventId || '') === String(item.record_id || '') ? 'selected' : ''}>
        ${escapeHtml(item.label || item.record_id || '')}
      </option>
    `).join('');

    const possibleDirections = ((state.chapterPlanPossibleDirections || {}).results || []);
    const directionRows = possibleDirections.map((item) => {
      const recordId = String(item.record_id || '');
      const status = String(item.status || (item.eligibility || {}).status || 'UNKNOWN');
      const relationships = (item.relationships_to_anchor || [])
        .map((rel) => {
          const anchorLabel = String(rel.anchor_label || '');
          const relation = labelFor(rel.relationship_type || '');
          return anchorLabel ? `${relation} — ${anchorLabel}` : relation;
        })
        .filter(Boolean)
        .join('; ');
      const message = String((item.eligibility || {}).author_message || '');
      const canUseInChapter = item.in_book_scope === true
        && ['ACTIVE', 'AVAILABLE_TO_ADD'].includes(status);
      const canAddToBook = item.in_book_scope !== true
        && ['ACTIVE', 'AVAILABLE_TO_ADD'].includes(status);
      return `
        <div class="chapter-planner-row">
          <span>${statusBadge(status)}</span>
          <div>
            <strong>${escapeHtml(item.label || item.display_name || recordId)}</strong>
            <small>${escapeHtml(relationships || item.narrative_type || 'Related Canon event')}</small>
            ${message && !['ACTIVE', 'AVAILABLE_TO_ADD'].includes(status)
              ? `<small>${escapeHtml(message)}</small>`
              : ''}
          </div>
          ${canUseInChapter
            ? `<button type="button" data-planner-direction-select="${escapeHtml(recordId)}" title="Adds this suggested event to the current chapter’s Event Board. Save the Chapter Plan to keep it."
                ${readOnly || loading ? 'disabled' : ''}>Select in Event Board</button>`
            : canAddToBook
              ? `<button type="button" data-planner-direction-add-book="${escapeHtml(recordId)}" title="Adds this Canon event to Canon for This Book so it can be planned into this or another chapter. Master Canon is unchanged."
                  ${readOnly || loading ? 'disabled' : ''}>Add to Book</button>`
              : '<span></span>'}
        </div>
      `;
    }).join('');

    const intentResult = state.chapterPlanIntentResult || {};
    const intentStatus = String(intentResult.status || '');
    const intentRows = (intentResult.results || []).map((item) => {
      const recordId = String(item.record_id || '');
      const status = String(item.status || (item.eligibility || {}).status || 'UNKNOWN');
      const canUseInChapter = item.in_book_scope === true
        && ['ACTIVE', 'AVAILABLE_TO_ADD'].includes(status);
      const canAddToBook = item.in_book_scope !== true
        && ['ACTIVE', 'AVAILABLE_TO_ADD'].includes(status);
      const relevance = item.relevance || {};
      const matched = [
        ...(relevance.matched_capabilities || []),
        ...(relevance.matched_roles || []),
        ...(relevance.matched_story_functions || [])
      ].filter(Boolean).slice(0, 4).join(', ');
      return `
        <div class="chapter-planner-row">
          <span>${statusBadge(status)}</span>
          <div>
            <strong>${escapeHtml(item.label || item.display_name || recordId)}</strong>
            <small>${escapeHtml(matched || item.summary || 'Canon suggestion')}</small>
          </div>
          ${canUseInChapter
            ? `<button type="button" data-planner-intent-select="${escapeHtml(recordId)}" title="Adds this Canon suggestion to the current chapter. Save the Chapter Plan to keep it."
                ${readOnly || loading ? 'disabled' : ''}>Select for Chapter</button>`
            : canAddToBook
              ? `<button type="button" data-planner-intent-add-book="${escapeHtml(recordId)}" title="Adds this Canon suggestion to Canon for This Book so it can be used in chapter planning. Master Canon is unchanged."
                  ${readOnly || loading ? 'disabled' : ''}>Add to Book</button>`
              : '<span></span>'}
        </div>
      `;
    }).join('');
    const intentAmbiguities = (intentResult.clarification_choices || intentResult.ambiguities || [])
      .map((item) => {
        const question = typeof item === 'string' ? item : String((item || {}).question || '');
        const choices = typeof item === 'object' && item
          ? ((item.choices || []).map((choice) => String(choice || '')).filter(Boolean))
          : [];
        if (!question && !choices.length) return '';
        return `<li>${escapeHtml(question || 'Clarification required')}${
          choices.length ? ` — ${escapeHtml(choices.join(' / '))}` : ''
        }</li>`;
      })
      .filter(Boolean)
      .join('');

    const issues = ((chapter.validation || {}).issues || []).map((issue) => `
      <li>${escapeHtml(issue.message || issue.code || 'Chapter Plan issue')}</li>
    `).join('');

    const knowledgePackBlockerRows = knowledgePackBlockers.map((item) => {
      const code = String(item.code || '');
      const authorMessages = {
        book_runtime_context_not_current: `Book ${state.chapterPlanBookNumber} Knowledge must be current before Chapter Knowledge can be prepared.`,
        chapter_plan_not_complete: 'Save this Chapter Plan first so its selections, event order, kickoff, objectives, restrictions, and Story Controls are current.',
        chapter_plan_invalid: 'Resolve the Chapter Plan items marked as invalid before preparing Chapter Knowledge.',
        chapter_plan_outdated: 'The Book Plan or Book Canon changed after this chapter was saved. Save the Chapter Plan again after reviewing it.',
        chapter_plan_dependencies_not_ready: 'One or more required Book-level planning items are not current yet.',
        story_controls_invalid: 'Resolve the Story Control issue shown above before preparing Chapter Knowledge.'
      };
      return `<li>${escapeHtml(authorMessages[code] || item.message || code || 'Chapter Knowledge needs attention')}</li>`;
    }).join('');

    const knowledgePackUnlockRows = knowledgePackUnlockEvaluations.map((item) => {
      const decision = item.decision || {};
      const status = String(decision.status || 'UNKNOWN');
      const canOverride = decision.available !== true
        && (decision.allowed_actions || []).includes('request_explicit_override');
      const missing = (decision.missing_prerequisites || [])
        .map((req) => req.label || req.target_ref || req.type || '')
        .filter(Boolean)
        .join(', ');
      return `
        <div class="chapter-planner-row">
          <span>${statusBadge(status)}</span>
          <div>
            <strong>${escapeHtml(item.label || item.record_id || 'Canon target')}</strong>
            <small>${escapeHtml(decision.author_message || 'Story Eligibility evaluated this target.')}</small>
            ${missing ? `<small>Missing: ${escapeHtml(missing)}</small>` : ''}
            ${decision.override_applied === true
              ? '<small>Explicit one-time progression override is active for this position.</small>'
              : ''}
          </div>
          ${canOverride
            ? `<button type="button"
                data-progression-override="${escapeHtml(item.record_id || '')}"
                data-progression-requested-use="${escapeHtml(item.requested_use || 'chapter_selection')}"
                title="Allows this Canon item to appear early in this chapter as a one-time exception. It does not change the item’s normal story timing or Master Canon."
                ${readOnly || loading || knowledgePackBusy ? 'disabled' : ''}>
                Authorize Early Use
              </button>`
            : '<span></span>'}
        </div>
      `;
    }).join('');

    mainPanel.innerHTML = `
      <div class="workspace-content workspace-chapter-planner-v1">
        <p class="placeholder">
          Plan the chapter in one place. Choose Canon for This Chapter from the approved
          Canon for This Book, arrange any events you want to use, and add a short Generation Kickoff.
          Detailed beat planning is optional. Generation eligibility is checked on the Generate page.
        </p>

        <div class="workspace-stat-grid">
          ${statCard('Book', String(state.chapterPlanBookNumber))}
          ${statCard('Chapter', String(state.chapterPlanChapterNumber))}
          ${statCard('Lifecycle', labelFor(chapter.lifecycle_state || chapter.status || 'draft'))}
          ${statCard('Saved Version', number(chapter.revision || 0))}
          ${statCard('Generation', 'Check Readiness')}
        </div>

        ${bookScopeApproved ? '' : `<div class="workspace-error-note planner-gate-note"><strong>Canon for Book ${state.chapterPlanBookNumber} is not approved yet.</strong> Choose and approve Canon for This Book in Book Planner before building the chapter. <button type="button" id="chapter-open-book-canon" class="primary-action compact-action" title="Opens Book Planner so you can choose and approve Canon for this book. No Chapter Plan changes are made by opening it.">Open Book Planner</button></div>`}

        <div class="chapter-planner-toolbar">
          <label>
            Book
            <select id="chapter-plan-book" ${loading ? 'disabled' : ''}>
              ${Array.from({ length: bookCount }, (_, index) => index + 1)
                .map((bookNumber) => {
                  const libraryBook = plannerLibraryBooks.find((item) => Number(item.book_number || 0) === bookNumber) || {};
                  const title = String(libraryBook.title || '').trim();
                  return `<option value="${bookNumber}" ${bookNumber === state.chapterPlanBookNumber ? 'selected' : ''}>${escapeHtml(`Book ${bookNumber}${title ? ` — ${title}` : ''}`)}</option>`;
                }).join('')}
            </select>
          </label>
          <label>
            Chapter
            <select id="chapter-plan-chapter" ${loading ? 'disabled' : ''}>
              ${Array.from({ length: chaptersPerBook }, (_, index) => index + 1)
                .map((chapterNumber) => {
                  const libraryChapter = plannerLibraryChapters.find((item) =>
                    Number(item.book_number || 0) === Number(state.chapterPlanBookNumber)
                    && Number(item.chapter_number || 0) === chapterNumber
                  ) || {};
                  const title = String(libraryChapter.chapter_title || '').trim();
                  const locked = libraryChapter.continuity_locked === true;
                  return `<option value="${chapterNumber}" ${chapterNumber === state.chapterPlanChapterNumber ? 'selected' : ''}>${escapeHtml(`Chapter ${chapterNumber}${title ? ` · ${title}` : ''}${locked ? ' — Approved Continuity' : ''}`)}</option>`;
                }).join('')}
            </select>
          </label>
          <label>
            Related-event anchor
            <select id="chapter-plan-anchor" ${loading ? 'disabled' : ''}>
              <option value="">All Book Canon events</option>
              ${eventOptions}
            </select>
          </label>
          <button type="button" id="chapter-plan-refresh" class="secondary-action"
            title="Reloads the saved Chapter Plan and current planning choices. Unsaved changes currently on screen are discarded."
            ${loading ? 'disabled' : ''}>${loading ? 'Loading…' : 'Refresh'}</button>
        </div>
        ${continuityReopening ? `<div class="workspace-warning-note"><strong>Approved Continuity correction:</strong> ${continuityReopenMode === 'planner_and_text_correction' ? 'This plan is open for the approved chapter correction. Save the amended plan, update Chapter Knowledge, then revalidate the existing draft.' : 'This correction is text-only. The Chapter Plan remains locked.'}</div>` : upstreamCorrectionLocked ? `<div class="workspace-warning-note"><strong>Earlier chapter correction in progress:</strong> Book ${escapeHtml(number(upstreamCorrection.book_number || 0))}, Chapter ${escapeHtml(number(upstreamCorrection.chapter_number || 0))} must be recommitted before this later Chapter Plan can change. This chapter remains available for reference.</div>` : continuityLocked ? '<div class="workspace-success-note"><strong>Approved Continuity:</strong> This Chapter Plan remains available for reference, but its authoring controls are locked. Choose another chapter to continue planning.</div>' : ''}

        <section class="chapter-title-composer" aria-labelledby="chapter-title-composer-label">
          <div class="chapter-title-preview" id="chapter-title-preview">
            <span class="chapter-title-number" id="chapter-title-composer-label">CHAPTER ${number(state.chapterPlanChapterNumber)}</span>
            <span class="chapter-title-decorator" id="chapter-title-preview-decorator" aria-hidden="true" ${chapterTitle && chapterDecorator !== 'none' ? '' : 'hidden'}>${escapeHtml(chapterDecoratorGlyph(chapterDecorator))}</span>
            <h2 class="chapter-title-name" id="chapter-title-preview-name" ${chapterTitle ? '' : 'hidden'}>${escapeHtml(chapterTitle)}</h2>
          </div>
          <div class="chapter-title-fields">
            <label class="chapter-planner-field">
              Chapter title (optional)
              <input id="chapter-plan-title" type="text" maxlength="200"
                value="${escapeHtml(chapterTitle)}"
                placeholder="Example: Storm on the Horizon"
                ${readOnly || loading ? 'disabled' : ''}>
            </label>
            <label class="chapter-planner-field">
              Chapter decorator (optional)
              <select id="chapter-plan-decorator" ${readOnly || loading ? 'disabled' : ''}>
                ${chapterDecoratorOptions().map(([value, label]) => `<option value="${escapeHtml(value)}" ${chapterDecorator === value ? 'selected' : ''}>${escapeHtml(label)}</option>`).join('')}
              </select>
            </label>
          </div>
          <p class="placeholder chapter-title-help">The title and ornament are display metadata. They are not manuscript prose and do not change generation or validation authority.</p>
        </section>

        <details id="chapter-selected-section" class="chapter-planner-card planner-selected-summary" open>
          <summary>
            <strong>Chapter Selection Summary</strong>
            <span id="chapter-selected-summary-count">${number(selectedIds.size)} Canon · ${number(assignedEventIds.size)} sequenced events</span>
          </summary>
          <div class="chapter-batch-toolbar">
            <button type="button" class="secondary-action compact-action" data-chapter-canon-batch-action="return_selected" title="Returns the checked Canon from this chapter only. It remains available to the book. Save the Chapter Plan to keep the change." ${readOnly || loading ? 'disabled' : ''}>Return Selected</button>
            <button type="button" class="secondary-action compact-action" data-chapter-canon-batch-action="return_all" title="Returns all selected character and location Canon from this chapter only. It remains available to the book. Save the Chapter Plan to keep the change." ${readOnly || loading ? 'disabled' : ''}>Return All</button>
          </div>
          <div id="chapter-selected-summary-body" class="planner-selected-summary-body">
            ${selectedCanonRows || '<div class="workspace-disabled-note">Nothing selected for this chapter yet.</div>'}
          </div>
        </details>

        <details id="chapter-pov-settings-section" class="chapter-planner-card chapter-pov-settings-card" open>
          <summary><strong>Advanced POV</strong></summary>
          <p class="placeholder">
            Choose how narration handles consciousness for this chapter. The POV checkboxes beside selected Characters authorize
            Character interior access only; they do not remove other selected Characters from dialogue, action, or interaction.
          </p>
          <div class="chapter-pov-settings-grid">
            <label class="chapter-planner-field">
              POV Type
              <select id="chapter-pov-type" ${readOnly || loading ? 'disabled' : ''}>
                ${povTypeOptions.map(([value, label]) => `
                  <option value="${escapeHtml(value)}" ${povType === value ? 'selected' : ''}>${escapeHtml(label)}</option>
                `).join('')}
              </select>
            </label>
            <label class="chapter-planner-field" id="chapter-pov-omniscient-style-wrap" ${povType === 'third_person_omniscient' ? '' : 'hidden'}>
              Omniscient Interior Style
              <select id="chapter-pov-omniscient-style" ${readOnly || loading ? 'disabled' : ''}>
                ${omniscientStyleOptions.map(([value, label]) => `
                  <option value="${escapeHtml(value)}" ${(povOmniscientStyle || 'restrained') === value ? 'selected' : ''}>${escapeHtml(label)}</option>
                `).join('')}
              </select>
            </label>
          </div>
          <div class="workspace-disabled-note chapter-pov-help">
            ${escapeHtml(povHelpByType[povType] || povHelpByType[''])}
          </div>
        </details>

        ${recoveryNotice}
        <div id="chapter-unsaved-reminder" class="workspace-warning-note" ${chapterDraftDirty ? '' : 'hidden'}>
          <strong>Unsaved Chapter Plan changes.</strong>
          Save Chapter Plan to persist the current chapter selections and event order.
          Saving the Chapter Plan does not update Chapter Knowledge. Prepare Chapter Knowledge afterward so it reflects the saved plan.
        </div>

        <details id="chapter-available-canon-section" class="chapter-planner-card planner-selected-summary" open>
          <summary>
            <strong>Available Characters & Locations</strong>
            <span id="chapter-available-canon-count">${escapeHtml(number(availableCanonItems.length))} available for this chapter</span>
          </summary>
          <p class="placeholder">Choose deliberate chapter participants/settings. Mark several rows, then Add Selected, or use the per-item Add to Chapter button. Adding Canon here removes it only from this chapter's available list; it remains available to later chapters and books.</p>
          <div class="chapter-batch-toolbar">
            <button type="button" class="primary-action compact-action" data-chapter-canon-batch-action="add_selected" title="Adds the checked characters and locations to this chapter. Save the Chapter Plan to keep the change." ${readOnly || loading ? 'disabled' : ''}>Add Selected</button>
          </div>
          <div id="chapter-available-canon-list" class="chapter-planner-list">
            ${availableCanonRows || '<div class="workspace-disabled-note">No additional characters or locations are available from the approved Book Canon.</div>'}
          </div>
        </details>

        <details id="chapter-available-events-section" class="chapter-planner-card planner-selected-summary" open>
          <summary>
            <strong>Available Events</strong>
            <span id="chapter-available-event-count">${escapeHtml(number(availableEvents.length))} available for this chapter</span>
          </summary>
          <p class="placeholder">
            Events stay available to later chapters and books. Adding an event here removes it only from this
            chapter's Available Events list and places it in the Chapter Event Sequence.
          </p>
          <label class="chapter-planner-field">
            Filter events
            <input id="chapter-plan-event-query" type="search"
              value="${escapeHtml(state.chapterPlanEventQuery || '')}"
              placeholder="Filter by event meaning, date, or identifier" />
          </label>
          <div class="chapter-batch-toolbar">
            <button type="button" class="primary-action compact-action" data-chapter-event-batch-action="add_selected" title="Adds the checked events to this chapter’s event sequence. Save the Chapter Plan to keep the change." ${readOnly || loading ? 'disabled' : ''}>Add Selected</button>
          </div>
          <div id="chapter-event-available-list" class="chapter-event-sequence-list">
            ${availableEventRows || '<div class="workspace-disabled-note">No additional Book Canon events are available for this chapter.</div>'}
          </div>
        </details>

        <details id="chapter-event-sequence-section" class="chapter-planner-card planner-selected-summary">
          <summary>
            <strong>Chapter Event Sequence</strong>
          </summary>
          <p class="placeholder">This is the Canon event order Italus will use when preparing Chapter Knowledge. Use Earlier/Later to arrange selected Canon events. Canon Event Sequence orders selected Canon events; it does not define travel or replace Chapter Development and Location Flow.</p>
          <div class="chapter-batch-toolbar">
            <button type="button" class="secondary-action compact-action" data-chapter-event-batch-action="return_selected" title="Returns the checked events from this chapter only. They remain available to later chapters and books. Save the Chapter Plan to keep the change." ${readOnly || loading ? 'disabled' : ''}>Return Selected</button>
          </div>
          <div id="chapter-event-sequence-list" class="chapter-event-sequence-list">
            ${eventSequenceRows || '<div class="workspace-disabled-note" id="chapter-event-sequence-empty">No events sequenced yet.</div>'}
          </div>
        </details>

        <details id="chapter-development-section" class="chapter-planner-card chapter-development-card" open>
          <summary><strong>Chapter Development</strong></summary>
          <p class="chapter-direction-help">
            Tell Italus how this chapter changes the story. This is separate from Canon Event Sequence:
            continuation chapters can advance an existing problem without adding a new Canon event.
          </p>
          ${continuityReopening ? '<div class="workspace-warning-note"><strong>Reopened chapter:</strong> review Chapter Direction and enabled beats after the correction, then save and prepare Chapter Knowledge again.</div>' : ''}
          ${directionRecommendation.recommended_development_type ? `<div class="workspace-disabled-note"><strong>Italus suggests ${escapeHtml(labelFor(directionRecommendation.recommended_development_type))}.</strong> ${escapeHtml(directionRecommendation.reason || '')} The suggestion is not saved until you choose and confirm it.</div>` : ''}
          <label class="chapter-planner-field">
            How does this chapter develop the story?
            <select id="chapter-development-type" ${readOnly || loading ? 'disabled' : ''}>
              <option value="">Choose the chapter development</option>
              ${developmentDefinitions.map(([value, label]) => `<option value="${value}" ${selectedDevelopmentType === value ? 'selected' : ''}>${escapeHtml(label)}</option>`).join('')}
            </select>
          </label>
          <div class="chapter-direction-grid">
            <label>Starting state<textarea id="chapter-direction-starting-state" ${readOnly || loading ? 'disabled' : ''} placeholder="What is already true when this chapter opens?">${escapeHtml((chapterDirection.starting_state || {}).summary || '')}</textarea></label>
            <label>What must advance?<textarea id="chapter-direction-progression" ${readOnly || loading ? 'disabled' : ''} placeholder="What changes, escalates, resolves, or becomes harder?">${escapeHtml((chapterDirection.progression_obligation || {}).summary || '')}</textarea></label>
            <label>Ending condition<textarea id="chapter-direction-ending" ${readOnly || loading ? 'disabled' : ''} placeholder="What should be different by the end?">${escapeHtml((chapterDirection.ending_condition || {}).summary || '')}</textarea></label>
            <label>Chapter shape<select id="chapter-direction-shape" ${readOnly || loading ? 'disabled' : ''}>
              ${[['', 'Let Italus derive the shape'], ['continuous_scene', 'Continuous scene'], ['multiple_scenes', 'Multiple scenes'], ['transition', 'Transition'], ['aftermath', 'Aftermath']].map(([value, label]) => `<option value="${value}" ${String(chapterDirection.chapter_shape || '') === value ? 'selected' : ''}>${label}</option>`).join('')}
            </select></label>
          </div>
          <label class="chapter-direction-confirmation"><input type="checkbox" id="chapter-direction-confirmed" ${directionConfirmed ? 'checked' : ''} ${readOnly || loading ? 'disabled' : ''}> I confirm this is the intended direction for the chapter.</label>
          <div id="chapter-direction-status" class="chapter-direction-status" role="status" aria-live="polite">
            ${directionStatus === 'STALE'
              ? 'This direction changed after the chapter was prepared. Review and save it again.'
              : directionConfirmed
                ? (state.chapterPlanDraftDirty
                  ? 'Direction confirmed in this draft. Save Chapter Plan, then open Optional Chapter Beats and choose Suggest Optional Beats.'
                  : 'Chapter Direction is saved and confirmed. Open Optional Chapter Beats and choose Suggest Optional Beats.')
                : 'Choose and confirm the chapter direction before enabling required beats.'}
          </div>
        </details>

        <details id="chapter-location-use" class="chapter-planner-card chapter-location-flow-card" open>
          <summary><strong>Chapter Plan Consistency Check</strong> — ${escapeHtml(labelFor(planConsistency.status || derivedLocationFlow.status || 'Pass'))}</summary>
          <p class="chapter-direction-help">
            Italus checks Chapter Development, Generation Kickoff, selected Canon, Story Controls, restrictions, and location use before Chapter Knowledge is prepared.
            Canon Event Sequence orders selected Canon events; it does not define travel.
          </p>
          ${consistencyCards || `<div class="workspace-success-note"><strong>No planning conflicts found.</strong> ${escapeHtml(derivedLocationFlow.explanation || 'The current Chapter Plan authorities agree.')}</div>`}
          ${selectedLocationItems.length > 1 ? `
            <div class="chapter-location-flow-editor">
              <label class="chapter-planner-field">How are the selected locations used?
                <select id="chapter-location-mode" ${readOnly || loading ? 'disabled' : ''}>
                  <option value="" ${!locationMode ? 'selected' : ''}>More information needed</option>
                  <option value="ordered_travel" ${locationMode === 'ordered_travel' ? 'selected' : ''}>One ordered journey or movement path</option>
                  <option value="separate_scenes" ${locationMode === 'separate_scenes' ? 'selected' : ''}>Separate scenes—do not infer travel order</option>
                </select>
              </label>
              ${locationMode === 'ordered_travel' ? `
                <div class="chapter-location-path-list">${orderedLocationPathRows || '<div class="workspace-disabled-note">No movement paths added yet.</div>'}</div>
                <div class="chapter-planner-actions"><button type="button" class="secondary-action compact-action" data-chapter-location-path-add ${readOnly || loading ? 'disabled' : ''}>Add Traveller Path</button></div>
                <fieldset><legend>Reference-only locations (optional)</legend><div class="chapter-location-travelers">${selectedLocationItems.map((item) => `<label><input type="checkbox" data-chapter-location-reference value="${escapeHtml(item.record_id || '')}" ${(savedLocationFlow.reference_location_ids || []).map(String).includes(String(item.record_id || '')) ? 'checked' : ''} ${readOnly || loading ? 'disabled' : ''}> ${escapeHtml(item.label || item.record_id || '')}</label>`).join('')}</div></fieldset>
              ` : `<div class="chapter-location-use-list">${locationFlowRows}</div>`}
              <label class="chapter-location-confirmation"><input type="checkbox" id="chapter-location-confirmed" ${savedLocationFlow.author_confirmed === true ? 'checked' : ''} ${readOnly || loading || !locationMode ? 'disabled' : ''}> I confirm this is how locations are used in this chapter.</label>
              <div class="workspace-disabled-note">Save Chapter Plan, then update Chapter Knowledge. A destination marked “not reached” may be mentioned but is not required to appear on page.</div>
            </div>` : '<div class="workspace-disabled-note">The selected location authority does not require an additional Location Flow.</div>'}
        </details>

        <details id="chapter-optional-beats-section" class="chapter-planner-card chapter-optional-beats-card" ${state.chapterPlanOptionalBeatsOpen ? 'open' : ''}>
          <summary><strong>Optional Chapter Beats</strong> — ${chapterBeats.length ? number(chapterBeats.length) : 'No beats added'}</summary>
          <p class="chapter-direction-help">Detailed beats are optional and remain off until you enable them. They divide the confirmed direction into smaller actions; they do not replace Canon, events, Story Controls, POV, kickoff, objective, or restrictions.</p>
          <label class="chapter-beats-master"><input type="checkbox" id="chapter-beats-enabled" ${chapterBeats.length > 0 && chapter.include_approved_beats === true ? 'checked' : ''} ${readOnly || loading || beatMasterDisabled ? 'disabled' : ''}><span>Use selected beats for this chapter</span></label>
          <div class="chapter-beat-list">${beatRows || '<div class="workspace-disabled-note">No optional beats added. This is valid. Add a beat before enabling beat guidance, and only when extra scene direction would help.</div>'}</div>
          <div class="chapter-planner-actions">
            <button type="button" id="chapter-beat-suggest" class="secondary-action chapter-beat-action" data-tooltip="Creates editable suggestions only from the saved, confirmed Chapter Direction. Suggestions remain off until you choose Use this beat and enable selected beats for the chapter." ${readOnly || loading || !directionConfirmed || state.chapterPlanDraftDirty || state.chapterPlanBeatSuggestionsLoading ? 'disabled' : ''}>${state.chapterPlanBeatSuggestionsLoading ? 'Suggesting…' : 'Suggest Optional Beats'}</button>
            <button type="button" id="chapter-beat-add" class="secondary-action chapter-beat-action" data-tooltip="Adds one blank, editable beat to the unsaved Chapter Plan. It remains unused until you choose Use this beat." ${readOnly || loading ? 'disabled' : ''}>Add Optional Beat</button>
          </div>
          ${state.chapterPlanBeatSuggestionsMessage ? `<div class="chapter-direction-status" role="status" aria-live="polite">${escapeHtml(state.chapterPlanBeatSuggestionsMessage)}</div>` : ''}
        </details>

        <details id="chapter-related-directions-section" class="chapter-planner-card">
          <summary><strong>Related Canon Events / Possible Next Directions</strong></summary>
          <p class="placeholder">
            Use this when you want help spotting Canon-supported events that could logically follow,
            react to, or connect with an event anchor. This does not set Chapter Development or create Optional Chapter Beats.
            You do not need to add an event to this chapter first:
            choose a <strong>Related-event anchor</strong> at the top of Chapter Planner, or leave that selector
            blank to use events already sequenced in this chapter. If neither exists, Italus has no event anchor
            to evaluate. Suggestions are optional; you decide whether any belong in this chapter.
          </p>
          <div class="chapter-batch-toolbar">
            <button type="button" id="chapter-plan-directions-load" class="secondary-action compact-action" title="Looks for Canon-supported events related to the selected event anchor or the events already planned in this chapter. Suggestions are not added automatically." ${readOnly || loading || directionsBusy ? 'disabled' : ''}>${directionsBusy ? 'Looking…' : 'Load Possible Directions'}</button>
          </div>
          <div class="chapter-planner-list">
            ${directionRows || (state.chapterPlanDirectionsQueried
              ? '<div class="workspace-disabled-note"><strong>No related Canon directions were found.</strong> Choose a different event anchor or continue planning without a suggested direction.</div>'
              : '<div class="workspace-disabled-note">Choose an event anchor when useful, then click Load Possible Directions. Nothing is added to the chapter automatically.</div>')}
          </div>
        </details>

        <details id="chapter-generation-kickoff-section" class="chapter-planner-card" open>
          <summary><strong>Generation Kickoff</strong></summary>
          <label class="chapter-planner-field">
            Small starting instruction
            <textarea id="chapter-plan-kickoff" ${readOnly || loading ? 'disabled' : ''}
              placeholder="Open with…">${escapeHtml(chapter.generation_kickoff || '')}</textarea>
          </label>
          <label class="chapter-planner-field">
            Optional chapter objective
            <textarea id="chapter-plan-objective" ${readOnly || loading ? 'disabled' : ''}
              placeholder="Optional objective">${escapeHtml(chapter.chapter_objective || '')}</textarea>
          </label>
          <label class="chapter-planner-field">
            Optional restrictions — one per line
            <small>Enter one complete restriction per line. Let long text wrap automatically; do not press Enter within a restriction.</small>
            <textarea id="chapter-plan-restrictions" ${readOnly || loading ? 'disabled' : ''}
              placeholder="Do not reveal…">${escapeHtml((chapter.restrictions || []).join('\n'))}</textarea>
          </label>
        </details>

        <details id="chapter-find-more-canon-section" class="chapter-planner-card chapter-plan-amendment-card">
          <summary><strong>Find More Canon</strong></summary>
          ${bookScopeApproved ? '' : '<div class="workspace-disabled-note"><strong>Available after Canon for This Book is approved.</strong> Finish and approve the book’s initial Canon selection before adding new Canon from a chapter.</div>'}
          <p class="placeholder">
            Use this when the chapter needs a character, location, event, or other Canon item that you
            did not originally include in this book. Search the wider project Canon, review the choices,
            and explicitly add only what the chapter needs. The application will prevent future or
            restricted information from being introduced early without authorization.
          </p>
          <div class="workspace-disabled-note chapter-plan-amendment-shared-note">
            <strong>Applies to both options below.</strong> Adding or removing Book Canon through either
            <strong>Search Wider Canon</strong> or <strong>Ask the Planner</strong> changes what is available
            from this chapter forward. Review the change, then re-approve Canon for This Book in Book Planner before
            making another amendment.
          </div>

          <div class="chapter-plan-find-subsection">
            <strong>Search Wider Canon</strong>
            <p class="placeholder">
              Use this when you know roughly what Canon you want. Search by name, place, date, event, or keyword.
            </p>
            <label class="chapter-planner-field">
              Search wider project Canon
              <input id="chapter-plan-amend-query" type="search"
                value="${escapeHtml(state.chapterPlanAmendQuery || '')}"
                placeholder="Find more Canon" />
            </label>
            <div class="chapter-batch-toolbar">
              <button type="button" id="chapter-plan-amend-load" class="secondary-action compact-action" title="Searches the wider project Canon for items not already selected for this book. Searching does not add or remove Canon." ${readOnly || loading || !bookScopeApproved ? 'disabled' : ''}>Search Wider Canon</button>
              <button type="button" id="chapter-plan-amend-reset" class="secondary-action compact-action"
                title="Clears the wider Canon search and its results. It does not change Canon for This Book or the Chapter Plan."
                ${readOnly || loading || (!state.chapterPlanAmendQueried && !String(state.chapterPlanAmendQuery || '').trim()) ? 'disabled' : ''}>Reset Search</button>
            </div>
          </div>
          <div class="chapter-planner-list chapter-plan-search-results">
            ${plannerCatalogItems(state.chapterPlanAmendCatalog || { categories: [] }).flatMap((category) => category.items || []).slice(0, 120).map((item) => {
              const recordId = String(item.record_id || '');
              const status = String((item.eligibility || {}).status || 'UNKNOWN');
              const selected = item.selected === true;
              const action = selected ? 'remove' : 'add';
              const allowed = selected || ['ACTIVE', 'AVAILABLE_TO_ADD'].includes(status);
              const canOverride = !selected
                && ((item.eligibility || {}).allowed_actions || []).includes('request_explicit_override');
              const actionButton = selected || allowed
                ? `<button type="button"
                    data-chapter-book-amend="${action}"
                    data-record-id="${escapeHtml(recordId)}"
                    title="${selected ? 'Removes this item from Canon for This Book. Master Canon is unchanged; the book’s Canon approval must be reviewed again.' : 'Adds this item to Canon for This Book. Master Canon is unchanged; the book’s Canon approval must be reviewed again.'}"
                    ${readOnly || loading || !bookScopeApproved ? 'disabled' : ''}>
                    ${selected ? 'Remove from Book' : 'Add to Book'}
                  </button>`
                : canOverride
                  ? `<button type="button"
                      data-progression-override-add-book="${escapeHtml(recordId)}"
                      title="Allows this item to be used earlier than its normal story timing and adds it to Canon for This Book as a one-time exception. Master Canon is unchanged."
                      ${readOnly || loading || knowledgePackBusy || !bookScopeApproved ? 'disabled' : ''}>
                      Authorize & Add to Book
                    </button>`
                  : `<button type="button" disabled>Add to Book</button>`;
              return `
                <div class="chapter-planner-row">
                  <span>${statusBadge(status)}</span>
                  <div>
                    <strong>${escapeHtml(item.label || recordId)}</strong>
                    <small>${escapeHtml(labelFor(item.record_group_id || item.record_type || 'Canon'))}</small>
                  </div>
                  ${actionButton}
                </div>
              `;
            }).join('') || (state.chapterPlanAmendQueried
              ? '<div class="workspace-disabled-note"><strong>No wider Canon matches this search.</strong> Try a different name, date, place, event, or idea, or continue with the Canon already selected for the book.</div>'
              : '<div class="workspace-disabled-note">Enter a search only when this chapter needs Canon that was not already selected for the book.</div>')}
          </div>

          <div class="chapter-planner-field chapter-plan-find-subsection chapter-plan-intent-subsection">
            <strong>Ask the Planner for Canon (Optional)</strong>
            <p class="placeholder">
              Use this when you know what the story needs but do not know which Canon record fits. Describe
              that need in normal author language. For example: “I need someone who could plausibly hear this
              news without knowing Italus's secret.” The Planner suggests matching Canon; you decide what to use.
              Suggestions never bypass Book eligibility or future-knowledge restrictions.
            </p>
            <textarea id="chapter-plan-intent-query"
              placeholder="Example: I need someone who understands machine identity without involving an authority figure."
              ${state.chapterPlanIntentLoading ? 'disabled' : ''}>${escapeHtml(state.chapterPlanIntentQuery || '')}</textarea>
            <div class="chapter-batch-toolbar">
              <button type="button" id="chapter-plan-intent-run" class="secondary-action compact-action"
                title="Interprets your story need and suggests matching Canon. Nothing is added to the chapter or book until you choose a suggestion."
                ${state.chapterPlanIntentLoading ? 'disabled' : ''}>
                ${state.chapterPlanIntentLoading ? 'Interpreting…' : 'Interpret & Find Canon'}
              </button>
              <button type="button" id="chapter-plan-intent-reset" class="secondary-action compact-action"
                title="Clears the Planner request and its suggestions. It does not change the Chapter Plan or Canon."
                ${state.chapterPlanIntentLoading || (!String(state.chapterPlanIntentQuery || '').trim() && !state.chapterPlanIntentResult) ? 'disabled' : ''}>
                Reset Planner Request
              </button>
            </div>
          </div>

          ${intentStatus === 'model_unavailable'
            ? `<div class="workspace-disabled-note">${escapeHtml(intentResult.message || 'Planner suggestions are temporarily unavailable. Search Wider Canon remains available.')}</div>`
            : ''}
          ${intentStatus === 'invalid_model_output' || intentStatus === 'model_error'
            ? `<div class="workspace-disabled-note">${escapeHtml(intentResult.message || 'The Planner could not interpret this request. Try rewording it or use Search Wider Canon.')}</div>`
            : ''}
          ${intentStatus === 'clarification_required'
            ? `<div class="workspace-disabled-note"><strong>Clarification required.</strong><ul>${intentAmbiguities}</ul></div>`
            : ''}
          ${intentStatus === 'ok'
            ? `<div class="chapter-planner-list">${intentRows || '<div class="workspace-disabled-note">No Canon suggestions matched this request.</div>'}</div>`
            : ''}

        </details>

        <details id="chapter-story-controls-section" class="chapter-planner-card story-control-registry-card">
          <summary><strong>Story Controls</strong></summary>
          <p class="placeholder">
            Use Story Controls to specify an important development this chapter must deliver without
            changing Master Canon. You can control what is revealed, what a character learns or suspects,
            how a relationship changes, and how strongly the development should land. Selected controls
            become part of this Chapter Plan and later guide chapter generation.
          </p>

          <details class="planner-reveal-catalog" open>
            <summary><strong>Available Mystery / Reveal Threads</strong> — ${number(revealThreads.length)}</summary>
            <div class="planner-reveal-grid">
              ${revealThreads.map((thread) => `
                <article class="planner-reveal-card">
                  <header><strong>${escapeHtml(thread.title || thread.reveal_id || 'Reveal')}</strong>
                    <span>${escapeHtml((thread.eligible_books || []).map((n) => `Book ${n}`).join(', '))}</span></header>
                  <p><strong>Reader question:</strong> ${escapeHtml(thread.reader_question || '')}</p>
                  <p>${escapeHtml(thread.purpose || '')}</p>
                  <small><strong>Next permitted reveal:</strong> ${escapeHtml(thread.next_reveal || '')}</small>
                  ${thread.forbidden_early_disclosure ? `<small><strong>Do not reveal early:</strong> ${escapeHtml(thread.forbidden_early_disclosure)}</small>` : ''}
                  <button type="button" class="secondary-action" data-reveal-use="${escapeHtml(thread.reveal_id || '')}"
                    title="Loads this permitted reveal into the Story Control form for this chapter. Review the fields, then save the Story Control to keep it."
                    ${readOnly || loading || state.storyControlSaving ? 'disabled' : ''}>Use This Reveal in Chapter</button>
                </article>`).join('') || '<div class="workspace-disabled-note">No project reveal threads are scheduled for this book.</div>'}
            </div>
          </details>

          <div class="chapter-planner-grid">
            <div>
              <h4>Controls for this chapter</h4>
              <div class="chapter-planner-list">
                ${storyControls.map((control) => {
                  const controlId = String(control.control_id || '');
                  const valid = (control.validation || {}).valid === true;
                  const checked = selectedStoryControlIds.has(controlId);
                  const issueText = ((control.validation || {}).issues || [])
                    .map((issue) => issue.message || issue.code || '')
                    .filter(Boolean)
                    .join(' ');
                  return `
                    <div class="chapter-planner-row">
                      <input type="checkbox" data-story-control-ref="${escapeHtml(controlId)}"
                        ${checked ? 'checked' : ''}
                        ${readOnly || loading || !valid ? 'disabled' : ''} />
                      <div>
                        <strong>${escapeHtml(labelFor(control.control_type || 'Story Control'))}</strong>
                        <small>${escapeHtml(control.instruction || 'No instruction')}</small>
                        ${issueText ? `<small>${escapeHtml(issueText)}</small>` : ''}
                      </div>
                      <span>${valid ? statusBadge('VALID') : statusBadge('RESTRICTED')}</span>
                      <button type="button" class="secondary-action compact-action"
                        data-story-control-delete="${escapeHtml(controlId)}"
                        ${readOnly || loading || state.storyControlSaving || checked ? 'disabled' : ''}
                        title="${checked ? 'This Story Control is used by the current Chapter Plan. Uncheck it and save the Chapter Plan before deleting it.' : 'Deletes this unused Story Control from the project. It does not change Master Canon or manuscript prose.'}">
                        ${checked ? 'Detach & Save First' : 'Delete'}
                      </button>
                    </div>
                  `;
                }).join('') || '<div class="workspace-disabled-note">No Story Controls are defined for this chapter.</div>'}
              </div>
            </div>

            <div class="story-control-form">
              <h4>Add Story Control</h4>
              <p class="placeholder">Choose the kind of development, who or what it affects, what must happen, how certain it becomes, how the reader encounters it, and how much narrative weight it should carry.</p>
              <label class="chapter-planner-field">
                Type
                <select id="story-control-type" ${readOnly || loading || state.storyControlSaving ? 'disabled' : ''}>
                  ${['mystery_reveal', 'knowledge_change', 'relationship_change', 'availability_change', 'escalation_change']
                    .map((value) => `<option value="${value}" ${String(storyDraft.control_type || '') === value ? 'selected' : ''}>${escapeHtml(labelFor(value))}</option>`).join('')}
                </select>
              </label>
              <label class="chapter-planner-field">
                Subject
                <select id="story-control-subject" ${readOnly || loading || state.storyControlSaving ? 'disabled' : ''}>
                  <option value="" ${!storyDraft.subject_record_id ? 'selected' : ''}>No specific Canon subject</option>
                  ${catalogItems.map((item) => `
                    <option value="${escapeHtml(item.record_id || '')}" ${String(storyDraft.subject_record_id || '') === String(item.record_id || '') ? 'selected' : ''}>
                      ${escapeHtml(item.label || item.record_id || '')}
                    </option>
                  `).join('')}
                </select>
              </label>
              <label class="chapter-planner-field">
                What happens here?
                <textarea id="story-control-instruction"
                  ${readOnly || loading || state.storyControlSaving ? 'disabled' : ''}
                  placeholder="State the story development in normal author language.">${escapeHtml(storyDraft.instruction || '')}</textarea>
              </label>
              <label class="chapter-planner-field">
                Certainty / effect
                <select id="story-control-certainty" ${readOnly || loading || state.storyControlSaving ? 'disabled' : ''}>
                  ${['hint', 'suspicion', 'supported_evidence', 'corroborated_fact', 'objective_truth']
                    .map((value) => `<option value="${value}" ${String(storyDraft.certainty || 'supported_evidence') === value ? 'selected' : ''}>${escapeHtml(labelFor(value))}</option>`).join('')}
                </select>
              </label>
              <label class="chapter-planner-field">
                Presentation
                <select id="story-control-presentation" ${readOnly || loading || state.storyControlSaving ? 'disabled' : ''}>
                  ${['foreshadowing', 'memory_fragment', 'physical_artifact', 'technical_record', 'testimony', 'visual_clue', 'dialogue', 'other']
                    .map((value) => `<option value="${value}" ${String(storyDraft.presentation || '') === value ? 'selected' : ''}>${escapeHtml(labelFor(value))}</option>`).join('')}
                </select>
              </label>
              <label class="chapter-planner-field">
                Narrative weight
                <select id="story-control-weight" ${readOnly || loading || state.storyControlSaving ? 'disabled' : ''}>
                  ${['brief_clue', 'short_reveal_beat', 'major_scene_beat']
                    .map((value) => `<option value="${value}" ${String(storyDraft.narrative_weight || '') === value ? 'selected' : ''}>${escapeHtml(labelFor(value))}</option>`).join('')}
                </select>
              </label>
              <div class="chapter-planner-actions">
                <button type="button" id="story-control-save"
                  title="Saves this Story Control to the project so it can be selected for the Chapter Plan. It does not change Master Canon or generate prose."
                  ${readOnly || loading || state.storyControlSaving ? 'disabled' : ''}>
                  ${state.storyControlSaving ? 'Saving…' : 'Save Story Control'}
                </button>
              </div>
            </div>
          </div>
        </details>

        <details id="chapter-knowledge-pack-section" class="chapter-planner-card chapter-knowledge-pack-card" open>
          <summary><strong>Chapter Knowledge</strong></summary>
          <p class="placeholder">
            <strong>Chapter workflow:</strong>
            <strong class="chapter-workflow-emphasis">Plan the chapter → Save Chapter Plan → Prepare Chapter Knowledge.</strong>
            Book ${number(state.chapterPlanBookNumber)} Knowledge is the shared writing foundation for every chapter in this book.
            Normal chapter edits do not require updating it. Italus will ask you to update Book Knowledge only when the approved
            Canon for This Book or the Book Plan changes. Preparing Chapter Knowledge again uses the current saved Chapter Plan,
            so Canon or events you returned and saved are left out of the refreshed Chapter Knowledge.
          </p>

          <div class="workspace-stat-grid">
            ${statCard('Knowledge Status', knowledgePackDisplayStatus)}
            ${statCard('Writing Context', labelFor(chapterKnowledgePack.mode || (state.chapterPlanChapterNumber === 1 ? 'chapter_1' : 'continuity_driven')))}
            ${statCard('Preparation', chapterKnowledgePack.compiler_ready === true ? 'Ready' : 'Blocked')}
            ${statCard('Generation', 'Check Readiness')}
          </div>

          ${knowledgePackStatusPending
            ? '<div class="workspace-disabled-note chapter-pack-next-step"><strong>Checking Chapter Knowledge…</strong> Italus is confirming whether it is current, needs updating, or has not been prepared yet.</div>'
            : chapterDraftDirty
              ? '<div class="workspace-warning-note chapter-pack-next-step"><strong>Next: Save Chapter Plan.</strong> Your current selections and instructions are still only on screen. Save them first; then prepare Chapter Knowledge.</div>'
              : bookKnowledgeOnlyBlocker
              ? `<div class="workspace-warning-note chapter-pack-next-step"><strong>Book ${number(state.chapterPlanBookNumber)} Knowledge needs to be updated first.</strong> This happens when Canon for This Book or the Book Plan changed. Click <strong>Update Book ${number(state.chapterPlanBookNumber)} Knowledge</strong> once, then prepare Chapter Knowledge.</div>`
              : knowledgePackBlockerRows
                ? `<div class="workspace-disabled-note"><strong>This chapter is not ready to prepare yet.</strong><ul>${knowledgePackBlockerRows}</ul>${bookPlanApprovalBlocker ? `<p><strong>Book ${number(state.chapterPlanBookNumber)} Plan changed after its last approval.</strong> Review and approve the Book Plan before updating Book Knowledge.</p>` : ''}</div>`
                : knowledgePackFile.current === true
                  ? '<div class="workspace-success-note chapter-pack-next-step"><strong>Chapter Knowledge is up to date.</strong> No action is needed unless you change and save this Chapter Plan or Italus reports that Book Knowledge needs updating.</div>'
                  : chapterKnowledgePack.compiler_ready === true
                    ? '<div class="workspace-warning-note chapter-pack-next-step"><strong>Next: Prepare Chapter Knowledge.</strong> Italus will rebuild it from the saved Chapter Plan. Canon or events that you returned and saved will not be carried into the refreshed Chapter Knowledge.</div>'
                    : '<div class="workspace-disabled-note chapter-pack-next-step"><strong>Chapter Knowledge cannot be prepared yet.</strong> Follow the planning message above, then return here.</div>'}
          <div class="workspace-action-row compact-action-row knowledge-pack-workflow-actions">
            <button type="button" id="chapter-open-book-plan" class="secondary-action compact-action"
              title="Opens Book ${number(state.chapterPlanBookNumber)} Plan for review. Opening it does not change saved Book or Chapter planning."
              ${bookPlanApprovalBlocker ? '' : 'disabled'}>Open Book ${number(state.chapterPlanBookNumber)} Plan</button>
            <button type="button" id="chapter-compile-book-knowledge" class="primary-action compact-action"
              title="Updates Book ${number(state.chapterPlanBookNumber)} Knowledge from the currently approved Canon for This Book and Book Plan. The Chapter Plan is not changed and no prose is generated."
              ${readOnly || loading || knowledgePackBusy || bookKnowledgeCompileBusy || !bookKnowledgeCompileAllowed ? 'disabled' : ''}>${bookKnowledgeCompileBusy ? 'Updating Book Knowledge…' : bookKnowledgeIsCurrent ? `Book ${number(state.chapterPlanBookNumber)} Knowledge — Up to Date` : `Update Book ${number(state.chapterPlanBookNumber)} Knowledge`}</button>
            <button type="button" id="chapter-open-book-knowledge" class="secondary-action compact-action"
              title="Opens Book Knowledge for review. Opening it does not change saved Book or Chapter planning.">View Book Knowledge</button>
          </div>

          <div class="chapter-planner-list">
            ${knowledgePackUnlockRows || '<div class="workspace-disabled-note">No selected Canon items need an early-use decision.</div>'}
          </div>

          ${state.chapterKnowledgePackError
            ? `<div class="workspace-error-note chapter-pack-next-step"><strong>Chapter Knowledge was not prepared.</strong> ${escapeHtml(state.chapterKnowledgePackError)} Review the message, correct the saved plan if needed, and try again.</div>`
            : ''}

          ${(knowledgePackTokens.chapter_knowledge_pack_estimated_tokens || 0) > 0
            ? `<div class="workspace-disabled-note">
                <strong>Estimated Knowledge Size</strong> — Chapter Knowledge:
                ${escapeHtml(number(knowledgePackTokens.chapter_knowledge_pack_estimated_tokens || 0))} tokens;
                Book Knowledge:
                ${escapeHtml(number(knowledgePackTokens.book_runtime_context_estimated_tokens || 0))} tokens;
                Full Project Reference:
                ${escapeHtml(number(knowledgePackTokens.full_project_runtime_context_estimated_tokens || 0))} tokens.
              </div>`
            : ''}

          <div class="chapter-planner-actions">
            <button type="button" id="chapter-knowledge-pack-compile"
              title="Prepares Chapter Knowledge from the current saved Chapter Plan and current Book Knowledge. It does not generate prose or mark story events as accepted continuity."
              ${readOnly || loading || knowledgePackBusy || chapterKnowledgePack.compiler_ready !== true || knowledgePackFile.current === true ? 'disabled' : ''}>
              ${knowledgePackBusy
                ? 'Preparing…'
                : knowledgePackFile.current === true
                  ? 'Chapter Knowledge — Up to Date'
                  : knowledgePackFile.exists === true
                    ? 'Update Chapter Knowledge'
                    : 'Prepare Chapter Knowledge'}
            </button>
          </div>
        </details>

        <div id="chapter-plan-status" class="chapter-planner-status">
          ${(chapter.validation || {}).valid === false
            ? `<strong>Reconciliation required.</strong><ul>${issues}</ul>`
            : (chapter.freshness || {}).fresh === false
              ? '<strong>Outdated:</strong> Canon for This Book or the Book Plan changed after this chapter draft was saved.'
              : 'Chapter Plan is current and ready for the next planning step.'}
        </div>

        <div id="chapter-plan-save-actions" class="chapter-planner-actions">
          <button type="button" id="chapter-plan-save"
            title="Saves this chapter’s current Canon selections, event order, POV, instructions, restrictions, and Story Control choices. It does not prepare Chapter Knowledge or generate prose."
            ${readOnly || loading ? 'disabled' : ''}>${state.chapterPlanSaving ? 'Saving…' : 'Save Chapter Plan'}</button>
          ${state.chapterPlanSavedNotice ? `<span class="chapter-save-confirmation">✓ ${escapeHtml(state.chapterPlanSavedNotice)}</span>` : ''}
        </div>

        <div id="chapter-plan-help" class="workspace-disabled-note">
          Chapter planning controls what this chapter must use and accomplish. Preparing Chapter Knowledge
          readies the saved plan for later writing. It does not generate prose or mark story events as accepted continuity.
        </div>
      </div>
    `;

    applyChapterPlannerAuthorOrder();

    const disclosureDefaultKey = chapterDraftKey();
    if (state.chapterEventSequenceDefaultAppliedKey !== disclosureDefaultKey) {
      const eventSequenceSection = document.getElementById('chapter-event-sequence-section');
      if (eventSequenceSection && eventSequenceSection.tagName === 'DETAILS') {
        eventSequenceSection.open = false;
      }
      state.chapterEventSequenceDefaultAppliedKey = disclosureDefaultKey;
    }

    document.getElementById('chapter-plan-book')?.addEventListener('change', (event) => {
      state.chapterPlanBookNumber = Number(event.target.value || 1);
      state.chapterPlanChapterNumber = 1;
      void rememberWorkspacePosition(state.chapterPlanBookNumber, 1, { rerender: false });
      state.chapterPlan = null;
      state.chapterPlanBookCatalog = null;
      state.chapterPlanEffectiveScope = null;
      state.chapterPlanAmendCatalog = null;
      state.chapterPlanIntentResult = null;
      state.chapterPlanIntentQuery = '';
      state.storyControls = null;
      state.plannerRevealCatalog = null;
      state.chapterKnowledgePack = null;
      state.chapterKnowledgePackError = '';
      state.chapterPlanEventCandidates = null;
      state.chapterPlanPossibleDirections = null;
      state.chapterPlanAnchorEventId = '';
      clearChapterPlannerDraft();
      state.chapterPlanDirectionsQueried = false;
      state.chapterPlanAmendQueried = false;
      state.chapterPlanSavedNotice = '';
      void loadChapterPlanner();
    });
    document.getElementById('chapter-plan-chapter')?.addEventListener('change', (event) => {
      state.chapterPlanChapterNumber = Number(event.target.value || 1);
      void rememberWorkspacePosition(state.chapterPlanBookNumber, state.chapterPlanChapterNumber, { rerender: false });
      state.chapterPlan = null;
      state.chapterPlanEffectiveScope = null;
      state.chapterPlanIntentResult = null;
      state.chapterPlanIntentQuery = '';
      state.storyControls = null;
      state.chapterKnowledgePack = null;
      state.chapterKnowledgePackError = '';
      state.chapterPlanEventCandidates = null;
      state.chapterPlanPossibleDirections = null;
      clearChapterPlannerDraft();
      state.chapterPlanDirectionsQueried = false;
      state.chapterPlanAmendQueried = false;
      state.chapterPlanSavedNotice = '';
      void loadChapterPlanner();
    });
    document.getElementById('chapter-plan-anchor')?.addEventListener('change', (event) => {
      state.chapterPlanAnchorEventId = String(event.target.value || '');
      state.chapterPlanPossibleDirections = null;
      void loadChapterEventCandidates();
      setLog('Anchor updated. Load Possible Next Directions when you want relationship suggestions.');
    });
    document.getElementById('chapter-plan-event-query')?.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        state.chapterPlanEventQuery = String(event.target.value || '').trim();
        void loadChapterEventCandidates();
      }
    });
    document.getElementById('chapter-plan-directions-load')?.addEventListener('click', () => {
      void loadPossibleNextDirections();
    });
    document.getElementById('chapter-beat-add')?.addEventListener('click', () => addChapterBeat());
    document.getElementById('chapter-beat-suggest')?.addEventListener('click', () => void suggestChapterBeats());
    document.getElementById('chapter-optional-beats-section')?.addEventListener('toggle', (event) => {
      state.chapterPlanOptionalBeatsOpen = event.currentTarget.open === true;
    });
    document.getElementById('chapter-direction-confirmed')?.addEventListener('change', updateChapterDirectionNextStep);
    document.getElementById('chapter-beats-enabled')?.addEventListener('change', (event) => {
      const enabled = event.target.checked === true;
      markChapterPlannerDraftDirty();
      setLog(enabled ? 'Selected beats will be included in Chapter Knowledge after you save the Chapter Plan.' : 'Optional beats are disabled; existing beat drafts remain saved for later review.');
    });
    mainPanel.querySelectorAll('[data-chapter-beat-move]').forEach((button) => {
      button.addEventListener('click', () => {
        moveChapterBeat(
          String(button.dataset.beatId || ''),
          button.dataset.chapterBeatMove === 'earlier' ? -1 : 1
        );
      });
    });
    mainPanel.querySelectorAll('[data-chapter-beat-remove]').forEach((button) => {
      button.addEventListener('click', () => removeChapterBeat(button.dataset.beatId));
    });
    document.getElementById('chapter-plan-amend-load')?.addEventListener('click', () => {
      const input = document.getElementById('chapter-plan-amend-query');
      state.chapterPlanAmendQuery = String(input?.value || '').trim();
      void loadChapterAmendCatalog();
    });
    document.getElementById('chapter-plan-amend-reset')?.addEventListener('click', () => {
      state.chapterPlanAmendQuery = '';
      state.chapterPlanAmendCatalog = null;
      state.chapterPlanAmendQueried = false;
      renderChapterPlannerPreservingUi('chapter-find-more-canon-section');
      document.getElementById('chapter-plan-amend-query')?.focus();
      setLog('Wider Canon search cleared. No Canon was changed.');
    });
    document.getElementById('chapter-plan-amend-query')?.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        state.chapterPlanAmendQuery = String(event.target.value || '').trim();
        void loadChapterAmendCatalog();
      }
    });
    mainPanel.querySelectorAll('[data-chapter-book-amend]').forEach((button) => {
      button.addEventListener('click', () => {
        void amendChapterBookCanon(button.dataset.recordId, button.dataset.chapterBookAmend);
      });
    });
    mainPanel.querySelectorAll('[data-progression-override-add-book]').forEach((button) => {
      button.addEventListener('click', () => {
        void authorizeProgressionOverride(
          String(button.dataset.progressionOverrideAddBook || ''),
          'chapter_selection',
          true
        );
      });
    });
    mainPanel.querySelectorAll('[data-planner-direction-select]').forEach((button) => {
      button.addEventListener('click', () => {
        const recordId = String(button.dataset.plannerDirectionSelect || '');
        const row = mainPanel.querySelector(
          `[data-chapter-event-row="${CSS.escape(recordId)}"]`
        );
        if (!row) {
          setLog('Related event is not currently available in the Event Board.');
          return;
        }
        moveChapterEventCard(recordId, true);
        setLog('Related event added to this chapter. Save the Chapter Plan to persist the updated event order.');
      });
    });
    mainPanel.querySelectorAll('[data-planner-direction-add-book]').forEach((button) => {
      button.addEventListener('click', () => {
        void amendChapterBookCanon(button.dataset.plannerDirectionAddBook, 'add');
      });
    });
    document.getElementById('chapter-plan-intent-run')?.addEventListener('click', () => {
      const input = document.getElementById('chapter-plan-intent-query');
      state.chapterPlanIntentQuery = String(input?.value || '').trim();
      void runPlannerIntentQuery();
    });
    document.getElementById('chapter-plan-intent-reset')?.addEventListener('click', () => {
      state.chapterPlanIntentQuery = '';
      state.chapterPlanIntentResult = null;
      renderChapterPlannerPreservingUi('chapter-find-more-canon-section');
      document.getElementById('chapter-plan-intent-query')?.focus();
      setLog('Planner request cleared. No Canon or Chapter Plan data was changed.');
    });
    mainPanel.querySelectorAll('[data-planner-intent-add-book]').forEach((button) => {
      button.addEventListener('click', () => {
        void amendChapterBookCanon(button.dataset.plannerIntentAddBook, 'add');
      });
    });
    mainPanel.querySelectorAll('[data-planner-intent-select]').forEach((button) => {
      button.addEventListener('click', () => {
        const recordId = String(button.dataset.plannerIntentSelect || '');
        const row = mainPanel.querySelector(
          `[data-chapter-canon-row="${CSS.escape(recordId)}"]`
        );
        if (!row) {
          setLog('Planner suggestion is not currently available in Canon for This Book.');
          return;
        }
        moveChapterCanonRow(recordId, true);
        setLog('Planner suggestion added to this chapter. Save the Chapter Plan to persist it.');
      });
    });
    mainPanel.querySelectorAll('[data-reveal-use]').forEach((button) => {
      button.addEventListener('click', () => {
        const id = String(button.dataset.revealUse || '');
        const thread = revealThreads.find((item) => String(item.reveal_id || '') === id);
        if (!thread) return;
        const type = document.getElementById('story-control-type');
        const instruction = document.getElementById('story-control-instruction');
        const certainty = document.getElementById('story-control-certainty');
        const presentation = document.getElementById('story-control-presentation');
        const weight = document.getElementById('story-control-weight');
        const subject = document.getElementById('story-control-subject');
        if (type) type.value = 'mystery_reveal';
        if (instruction) instruction.value = String(thread.next_reveal || thread.purpose || '');
        if (certainty) certainty.value = String(thread.default_certainty || 'supported_evidence');
        if (presentation) presentation.value = String(thread.default_presentation || 'foreshadowing');
        if (weight) weight.value = String(thread.default_weight || 'brief_clue');
        if (subject && thread.subject_record_id) subject.value = String(thread.subject_record_id);
        setLog(`Reveal loaded: ${thread.title || id}. Review the Story Control fields, then save it.`);
      });
    });
    document.getElementById('story-control-save')?.addEventListener('click', () => void saveStoryControl());
    mainPanel.querySelectorAll('[data-story-control-delete]').forEach((button) => {
      button.addEventListener('click', () => {
        void deleteStoryControl(String(button.dataset.storyControlDelete || ''));
      });
    });
    document.getElementById('chapter-knowledge-pack-compile')?.addEventListener('click', () => {
      if (state.chapterPlanDraftDirty) {
        showChapterSaveRequiredModal('prepare Chapter Knowledge');
        return;
      }
      void compileChapterKnowledgePack();
    });
    mainPanel.querySelectorAll('[data-progression-override]').forEach((button) => {
      button.addEventListener('click', () => {
        void authorizeProgressionOverride(
          String(button.dataset.progressionOverride || ''),
          String(button.dataset.progressionRequestedUse || 'chapter_selection')
        );
      });
    });
    document.getElementById('chapter-plan-refresh')?.addEventListener('click', () => void loadChapterPlanner());
    document.getElementById('chapter-open-book-canon')?.addEventListener('click', () => { state.bookPlanBookNumber = state.chapterPlanBookNumber; state.bookScopeBookNumber = state.chapterPlanBookNumber; state.bookScopeCatalog = null; renderSection('book_plan'); });
    document.getElementById('chapter-open-book-plan')?.addEventListener('click', () => {
      state.bookPlanBookNumber = Number(state.chapterPlanBookNumber || 1);
      renderSection('book_plan');
    });
    document.getElementById('chapter-compile-book-knowledge')?.addEventListener('click', () => {
      if (state.chapterPlanDraftDirty) {
        showChapterSaveRequiredModal(`update Book ${Number(state.chapterPlanBookNumber || 1)} Knowledge`);
        return;
      }
      void compileCurrentBookKnowledgePackFromChapter();
    });
    document.getElementById('chapter-open-book-knowledge')?.addEventListener('click', () => renderSection('book_runtime_context'));
    document.getElementById('chapter-recover-previous-pack')?.addEventListener('click', () => recoverChapterPlannerFromPreviousPack());
    document.getElementById('chapter-plan-save')?.addEventListener('click', () => void saveChapterPlanner());
    mainPanel.querySelectorAll('[data-chapter-consistency-target]').forEach((button) => {
      button.addEventListener('click', () => {
        const target = document.getElementById(String(button.dataset.chapterConsistencyTarget || ''));
        if (!target) return;
        if (target.tagName === 'DETAILS') target.open = true;
        target.scrollIntoView({ behavior: 'smooth', block: 'center' });
        target.focus?.({ preventScroll: true });
      });
    });
    document.getElementById('chapter-location-mode')?.addEventListener('change', () => {
      markChapterPlannerDraftDirty();
      renderChapterPlannerPreservingUi('chapter-location-use');
    });
    mainPanel.querySelectorAll('[data-chapter-location-path-add]').forEach((button) => {
      button.addEventListener('click', () => addChapterLocationPath());
    });
    mainPanel.querySelectorAll('[data-chapter-location-stage-add]').forEach((button) => {
      button.addEventListener('click', () => addChapterLocationStage(String(button.dataset.pathId || '')));
    });
    mainPanel.querySelectorAll('[data-chapter-location-stage-remove]').forEach((button) => {
      button.addEventListener('click', () => removeChapterLocationStage(String(button.dataset.pathId || ''), Number(button.dataset.stageIndex || 0)));
    });
    mainPanel.querySelectorAll('[data-chapter-location-path-remove]').forEach((button) => {
      button.addEventListener('click', () => removeChapterLocationPath(String(button.dataset.pathId || '')));
    });
    mainPanel.querySelectorAll('[data-chapter-location-stage-place]').forEach((select) => {
      select.addEventListener('change', () => {
        const stage = select.closest('[data-chapter-location-stage]');
        stage?.querySelectorAll('.chapter-location-local-field').forEach((field) => {
          field.hidden = select.value !== '__chapter_local__';
        });
        markChapterPlannerDraftDirty();
      });
    });

    document.getElementById('chapter-pov-type')?.addEventListener('change', (event) => {
      const nextType = String(event.target.value || '');
      const povBoxes = Array.from(mainPanel.querySelectorAll('[data-chapter-pov-ref]'));
      const checkedBoxes = povBoxes.filter((node) => node.checked);
      const singleCharacterTypes = new Set(['first_person', 'second_person', 'third_person_limited']);
      if (!nextType || nextType === 'third_person_objective') {
        povBoxes.forEach((node) => { node.checked = false; });
      } else if (singleCharacterTypes.has(nextType) && checkedBoxes.length > 1) {
        povBoxes.forEach((node) => { node.checked = false; });
      }
      markChapterPlannerDraftDirty();
      renderChapterPlannerPreservingUi('chapter-pov-settings-section');
    });

    mainPanel.querySelectorAll('[data-chapter-pov-ref]').forEach((node) => {
      node.addEventListener('change', () => {
        const type = String(document.getElementById('chapter-pov-type')?.value || '');
        if (!type || type === 'third_person_objective') {
          node.checked = false;
        } else if (
          node.checked
          && ['first_person', 'second_person', 'third_person_limited'].includes(type)
        ) {
          mainPanel.querySelectorAll('[data-chapter-pov-ref]').forEach((other) => {
            if (other !== node) other.checked = false;
          });
        }
        markChapterPlannerDraftDirty();
      });
    });

    mainPanel.querySelectorAll('#chapter-plan-title, #chapter-plan-decorator, #chapter-plan-kickoff, #chapter-plan-objective, #chapter-plan-restrictions, #chapter-pov-omniscient-style, #chapter-development-type, #chapter-direction-starting-state, #chapter-direction-progression, #chapter-direction-ending, #chapter-direction-shape, #chapter-direction-confirmed, #chapter-location-confirmed, [data-chapter-location-role], [data-chapter-location-stage-role], [data-chapter-location-local-label], [data-chapter-location-parent], [data-chapter-location-traveler], [data-chapter-location-destination], [data-chapter-location-reference], [data-chapter-beat-title], [data-chapter-beat-instruction], [data-chapter-beat-use], [data-chapter-event-position], [data-chapter-event-role], [data-chapter-event-relationship], [data-chapter-event-anchor], [data-chapter-event-objective], [data-chapter-hide-name], [data-chapter-presentation-name], [data-chapter-event-presentation], [data-story-control-ref], #story-control-type, #story-control-subject, #story-control-instruction, #story-control-certainty, #story-control-presentation, #story-control-weight').forEach((node) => {
      node.addEventListener(node.tagName === 'TEXTAREA' || node.tagName === 'INPUT' ? 'input' : 'change', () => markChapterPlannerDraftDirty());
      if (node.tagName === 'SELECT' || node.type === 'checkbox') node.addEventListener('change', () => markChapterPlannerDraftDirty());
    });

    document.getElementById('chapter-plan-title')?.addEventListener('input', syncChapterTitlePreview);
    document.getElementById('chapter-plan-decorator')?.addEventListener('change', syncChapterTitlePreview);

    mainPanel.querySelectorAll('[data-chapter-hide-name]').forEach((node) => {
      node.addEventListener('change', () => {
        markChapterPlannerDraftDirty();
        const wrap = mainPanel.querySelector(`[data-chapter-presentation-wrap="${CSS.escape(String(node.dataset.chapterHideName || ''))}"]`);
        if (wrap) {
          wrap.hidden = !node.checked;
          if (!node.checked) {
            const details = wrap.querySelector('details');
            if (details) details.open = false;
          }
        }
      });
    });

    applyPlannerViewMode('chapter_planner');

    if (!state.chapterPlan && !state.chapterPlanLoading) {
      void loadChapterPlanner();
    }
  }


  async function loadChapterPlanner() {
    if (!projectId || state.chapterPlanLoading || state.chapterPlanSaving) return;
    const hadLoadedChapter = Boolean((state.chapterPlan || {}).chapter);
    if (hadLoadedChapter) {
      captureChapterPlannerDraft();
    } else {
      clearChapterPlannerDraft();
    }
    state.chapterPlanLoading = true;
    if (state.activeSection === 'chapter_planner') renderChapterPlanner(state.bootstrap);
    try {
      const bookNumber = Number(state.chapterPlanBookNumber || 1);
      const chapterNumber = Number(state.chapterPlanChapterNumber || 1);
      const params = new URLSearchParams({
        book_number: String(bookNumber),
        include_future: 'false',
        query: ''
      });
      const eventParams = new URLSearchParams({
        anchor_event_id: state.chapterPlanAnchorEventId || '',
        query: state.chapterPlanEventQuery || ''
      });
      const [
        chapterPlanResult,
        scopeSnapshotResult,
        catalogResult,
        storyControlsResult,
        revealCatalogResult,
        eventCandidatesResult,
        _authorLibraryResult
      ] = await Promise.all([
        apiFetch(`/api/project/${encodeURIComponent(projectId)}/chapter-plan/${bookNumber}/${chapterNumber}`),
        apiFetch(`/api/project/${encodeURIComponent(projectId)}/book-scope/${bookNumber}/chapter-snapshot?chapter_number=${chapterNumber}`),
        apiFetch(`/api/project/${encodeURIComponent(projectId)}/book-scope/catalog?${params.toString()}`),
        apiFetch(`/api/project/${encodeURIComponent(projectId)}/story-controls?book_number=${bookNumber}&chapter_number=${chapterNumber}`),
        apiFetch(`/api/project/${encodeURIComponent(projectId)}/planner-reveal-catalog?book_number=${bookNumber}`),
        apiFetch(`/api/project/${encodeURIComponent(projectId)}/chapter-plan/${bookNumber}/${chapterNumber}/event-candidates?${eventParams.toString()}`),
        ensureAuthorLibrary(true)
      ]);
      state.chapterPlan = chapterPlanResult;
      state.bookScope = { document: { books: [scopeSnapshotResult.book || {}] } };
      state.chapterPlanBookCatalog = catalogResult;
      state.chapterPlanEffectiveScope = scopeSnapshotResult.effective || { selection_ids: [], selections: [] };
      state.storyControls = storyControlsResult;
      state.plannerRevealCatalog = revealCatalogResult;
      state.chapterPlanEventCandidates = eventCandidatesResult;
      setLog(`Chapter Plan loaded for ${chapterCompactText(bookNumber, chapterNumber)}.`);
    } catch (error) {
      setLog(`Chapter Plan load failed: ${error.message}`);
    } finally {
      state.chapterPlanLoading = false;
      if (state.activeSection === 'chapter_planner') renderChapterPlanner(state.bootstrap);
      if (state.activeSection === 'chapter_planner') void loadChapterKnowledgePackStatus();
    }
  }


  async function loadChapterKnowledgePackStatus(keepLoading = false) {
    if (!projectId) return;
    if (!keepLoading) captureChapterPlannerDraft();
    const requestToken = Number(state.chapterKnowledgePackRequestToken || 0) + 1;
    state.chapterKnowledgePackRequestToken = requestToken;
    const bookNumber = Number(state.chapterPlanBookNumber || 1);
    try {
      const [packStatus, bookStatus] = await Promise.all([
        apiFetch(`/api/project/${encodeURIComponent(projectId)}/chapter-knowledge-pack/${state.chapterPlanBookNumber}/${state.chapterPlanChapterNumber}/status`),
        apiFetch(`/api/project/${encodeURIComponent(projectId)}/runtime-context/books/${encodeURIComponent(bookNumber)}/readiness-fast`)
      ]);
      if (requestToken !== state.chapterKnowledgePackRequestToken) return;
      state.chapterKnowledgePack = packStatus;
      cacheBookRuntimeContextForBook(bookStatus, bookNumber);
    } catch (error) {
      if (requestToken !== state.chapterKnowledgePackRequestToken) return;
      state.chapterKnowledgePack = {
        status: 'blocked',
        compiler_ready: false,
        blockers: [{ code: 'status_load_failed', message: error.message }],
        unlock_evaluations: []
      };
      setLog(`Chapter Knowledge status could not be checked: ${error.message}`);
    } finally {
      if (!keepLoading && state.activeSection === 'chapter_planner' && requestToken === state.chapterKnowledgePackRequestToken) {
        const disclosureState = captureChapterPlannerDisclosureState();
        const anchor = document.getElementById('chapter-plan-save');
        const anchorTop = anchor ? anchor.getBoundingClientRect().top : null;
        renderChapterPlanner(state.bootstrap);
        restoreChapterPlannerDisclosureState(disclosureState);
        if (anchorTop !== null) {
          const nextAnchor = document.getElementById('chapter-plan-save');
          if (nextAnchor) {
            window.scrollBy(0, nextAnchor.getBoundingClientRect().top - anchorTop);
          }
        }
      }
    }
  }


  async function compileCurrentBookKnowledgePackFromChapter() {
    if (!projectId || state.chapterBookKnowledgeCompileLoading || state.bootstrap.read_only === true) return;
    captureChapterPlannerDraft();
    const bookNumber = Number(state.chapterPlanBookNumber || 1);
    state.chapterBookKnowledgeCompileLoading = true;
    if (state.activeSection === 'chapter_planner') renderChapterPlanner(state.bootstrap);
    try {
      const result = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/runtime-context/books/generate?book_number=${encodeURIComponent(bookNumber)}`,
        {
          method: 'POST',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' }
        }
      );
      setLog(
        `Book ${bookNumber} Knowledge ${Number(result.generated_count || 0) > 0 ? 'updated' : 'is already current'}. ` +
        'Checking Chapter Knowledge readiness…'
      );
      const refreshedBookStatus = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/runtime-context/books/status?book_number=${encodeURIComponent(bookNumber)}`
      );
      cacheBookRuntimeContextForBook(refreshedBookStatus, bookNumber);
      state.dashboardBookKnowledgeRefreshNeeded = true;
      state.chapterKnowledgePack = null;
      await loadChapterKnowledgePackStatus(true);
    } catch (error) {
      setLog(`Book ${bookNumber} Knowledge update failed: ${error.message}`);
      state.chapterKnowledgePack = null;
      await loadChapterKnowledgePackStatus(true);
    } finally {
      state.chapterBookKnowledgeCompileLoading = false;
      if (state.activeSection === 'chapter_planner') renderChapterPlanner(state.bootstrap);
    }
  }


  async function compileChapterKnowledgePack() {
    if (!projectId || state.chapterKnowledgePackLoading || state.bootstrap.read_only === true) return;
    captureChapterPlannerDraft();
    state.chapterKnowledgePackError = '';
    state.chapterKnowledgePackLoading = true;
    if (state.activeSection === 'chapter_planner') {
      renderChapterPlannerPreservingUi('chapter-knowledge-pack-section');
    }
    try {
      const result = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/chapter-knowledge-pack/${state.chapterPlanBookNumber}/${state.chapterPlanChapterNumber}/generate`,
        {
          method: 'POST',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
          body: JSON.stringify({})
        }
      );
      state.chapterKnowledgePackError = '';
      setLog(
        `Chapter Knowledge prepared for Book ${state.chapterPlanBookNumber}, ` +
        `${chapterCompactText(state.chapterPlanBookNumber, state.chapterPlanChapterNumber, null, false)}. Writing generation is available from the Generate menu after project-local readiness passes.`
      );
      await loadChapterKnowledgePackStatus(true);
      if ((result.token_accounting || {}).chapter_knowledge_pack_estimated_tokens) {
        state.chapterKnowledgePack.token_accounting = result.token_accounting;
      }
    } catch (error) {
      state.chapterKnowledgePackError = String(error?.message || 'Chapter Knowledge compilation failed.');
      setLog(`Chapter Knowledge could not be prepared: ${error.message}`);
      await loadChapterKnowledgePackStatus(true);
    } finally {
      state.chapterKnowledgePackLoading = false;
      if (state.activeSection === 'chapter_planner') {
        renderChapterPlannerPreservingUi('chapter-knowledge-pack-section');
      }
    }
  }


  async function authorizeProgressionOverride(recordId, requestedUse, addToBookAfter = false) {
    if (!projectId || !recordId || state.chapterKnowledgePackLoading || state.bootstrap.read_only === true) return;
    const confirmed = window.confirm(
      'Authorize one-time early use at this exact book/chapter position? ' +
      'This does not change Canon, revise the original progression boundary, or establish continuity.'
    );
    if (!confirmed) return;

    state.chapterKnowledgePackLoading = true;
    if (state.activeSection === 'chapter_planner') renderChapterPlanner(state.bootstrap);
    try {
      const result = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/progression-overrides/authorize`,
        {
          method: 'POST',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
          body: JSON.stringify({
            book_number: Number(state.chapterPlanBookNumber || 1),
            chapter_number: Number(state.chapterPlanChapterNumber || 1),
            target_ref: recordId,
            requested_use: String(requestedUse || 'chapter_selection'),
            reason: 'Explicit author action from Chapter Planner.'
          })
        }
      );
      const status = String(result.status || 'authorized');
      setLog(
        status === 'already_authorized'
          ? 'One-time early-use authorization was already active for this position.'
          : 'One-time early use allowed. This does not make the item part of accepted story continuity.'
      );
      await loadChapterKnowledgePackStatus(true);
      if (addToBookAfter) {
        state.chapterKnowledgePackLoading = false;
        await amendChapterBookCanon(recordId, 'add');
        return;
      }
    } catch (error) {
      setLog(`Early-use authorization could not be applied: ${error.message}`);
      await loadChapterKnowledgePackStatus(true);
    } finally {
      state.chapterKnowledgePackLoading = false;
      if (state.activeSection === 'chapter_planner') renderChapterPlanner(state.bootstrap);
    }
  }


  async function loadChapterEventCandidates(keepLoading = false) {
    if (!projectId) return;
    if (!keepLoading) captureChapterPlannerDraft();
    if (!keepLoading) state.chapterPlanLoading = true;
    if (!keepLoading && state.activeSection === 'chapter_planner') {
      renderChapterPlanner(state.bootstrap);
    }
    const params = new URLSearchParams({
      anchor_event_id: state.chapterPlanAnchorEventId || '',
      query: state.chapterPlanEventQuery || ''
    });
    try {
      state.chapterPlanEventCandidates = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/chapter-plan/${state.chapterPlanBookNumber}/${state.chapterPlanChapterNumber}/event-candidates?${params.toString()}`
      );
    } catch (error) {
      state.chapterPlanEventCandidates = { candidates: [] };
      setLog(`Event Board load failed: ${error.message}`);
    } finally {
      if (!keepLoading) {
        state.chapterPlanLoading = false;
        if (state.activeSection === 'chapter_planner') renderChapterPlanner(state.bootstrap);
      }
    }
  }


  async function loadPossibleNextDirections(keepLoading = false) {
    if (!projectId || state.chapterPlanDirectionsLoading) return;
    captureChapterPlannerDraft();
    state.chapterPlanDirectionsLoading = true;
    state.chapterPlanDirectionsQueried = true;
    if (state.activeSection === 'chapter_planner') renderChapterPlannerPreservingUi('chapter-related-directions-section');
    try {
      state.chapterPlanPossibleDirections = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/planner-query`,
        {
          method: 'POST',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
          body: JSON.stringify({
            action: 'possible_next_directions',
            book_number: Number(state.chapterPlanBookNumber || 1),
            chapter_number: Number(state.chapterPlanChapterNumber || 1),
            query: '',
            record_types: ['event'],
            include_future: false,
            anchor_event_id: state.chapterPlanAnchorEventId || '',
            limit: 80
          })
        }
      );
    } catch (error) {
      state.chapterPlanPossibleDirections = { results: [] };
      setLog(`Possible Next Directions failed: ${error.message}`);
    } finally {
      state.chapterPlanDirectionsLoading = false;
      if (state.activeSection === 'chapter_planner') renderChapterPlannerPreservingUi('chapter-related-directions-section');
    }
  }


  async function loadChapterAmendCatalog(keepLoading = false) {
    if (!projectId || state.chapterPlanAmendLoading) return;
    captureChapterPlannerDraft();
    state.chapterPlanAmendLoading = true;
    state.chapterPlanAmendQueried = true;
    if (state.activeSection === 'chapter_planner') renderChapterPlannerPreservingUi('chapter-find-more-canon-section');
    try {
      state.chapterPlanAmendCatalog = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/planner-query`,
        {
          method: 'POST',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
          body: JSON.stringify({
            action: 'find_more_canon',
            book_number: Number(state.chapterPlanBookNumber || 1),
            chapter_number: Number(state.chapterPlanChapterNumber || 1),
            query: state.chapterPlanAmendQuery || '',
            record_types: [],
            include_future: true,
            anchor_event_id: '',
            limit: 80
          })
        }
      );
    } catch (error) {
      state.chapterPlanAmendCatalog = { categories: [] };
      setLog(`Find More Canon failed: ${error.message}`);
    } finally {
      state.chapterPlanAmendLoading = false;
      if (state.activeSection === 'chapter_planner') renderChapterPlannerPreservingUi('chapter-find-more-canon-section');
    }
  }


  async function runPlannerIntentQuery() {
    if (!projectId || state.chapterPlanIntentLoading) return;
    const authorQuery = String(state.chapterPlanIntentQuery || '').trim();
    if (!authorQuery) {
      state.chapterPlanIntentResult = {
        status: 'invalid_request',
        message: 'Enter a natural-language planning request first.',
        results: []
      };
      if (state.activeSection === 'chapter_planner') renderChapterPlannerPreservingUi('chapter-find-more-canon-section');
      return;
    }

    const chapter = (state.chapterPlan || {}).chapter || {};
    captureChapterPlannerDraft();
    state.chapterPlanIntentLoading = true;
    if (state.activeSection === 'chapter_planner') renderChapterPlannerPreservingUi('chapter-find-more-canon-section');
    try {
      state.chapterPlanIntentResult = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/planner-query`,
        {
          method: 'POST',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
          body: JSON.stringify({
            action: 'interpret_intent',
            book_number: Number(state.chapterPlanBookNumber || 1),
            chapter_number: Number(state.chapterPlanChapterNumber || 1),
            query: '',
            record_types: [],
            include_future: false,
            anchor_event_id: '',
            limit: 80,
            author_query: authorQuery,
            minimal_context: {
              chapter_goal: String(chapter.chapter_objective || ''),
              chapter_conflict: '',
              current_pov: Array.isArray(chapter.pov) ? chapter.pov : [],
              active_locations: [],
              active_story_opportunity: null,
              story_phase: '',
              current_escalation_envelope: ''
            },
            allowed_search_domains: []
          })
        }
      );
      const status = String((state.chapterPlanIntentResult || {}).status || 'unknown');
      if (status === 'ok') {
        setLog(`Planner found ${Number(state.chapterPlanIntentResult.result_count || 0)} Canon suggestion(s).`);
      } else if (status === 'clarification_required') {
        setLog('The Planner needs a little more detail before it can suggest Canon.');
      } else {
        setLog(`The Planner could not complete this request: ${state.chapterPlanIntentResult.message || status}.`);
      }
    } catch (error) {
      state.chapterPlanIntentResult = { status: 'model_error', results: [], message: error.message };
      setLog(`Planner request failed: ${error.message}`);
    } finally {
      state.chapterPlanIntentLoading = false;
      if (state.activeSection === 'chapter_planner') renderChapterPlannerPreservingUi('chapter-find-more-canon-section');
    }
  }


  async function amendChapterBookCanon(recordId, action) {
    if (!recordId || state.chapterPlanSaving || state.bootstrap.read_only === true) return;
    state.chapterPlanSaving = true;
    renderChapterPlanner(state.bootstrap);
    try {
      await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/book-scope/${state.chapterPlanBookNumber}/amend`,
        {
          method: 'POST',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
          body: JSON.stringify({
            chapter_number: Number(state.chapterPlanChapterNumber || 1),
            action: String(action || ''),
            record_id: recordId,
            source_class: 'master_canon',
            usage_mode: 'direct'
          })
        }
      );
      state.chapterPlan = null;
      state.chapterPlanBookCatalog = null;
      state.chapterPlanEffectiveScope = null;
      state.chapterPlanEventCandidates = null;
      state.chapterPlanPossibleDirections = null;
      state.chapterPlanAmendCatalog = null;
      state.chapterKnowledgePack = null;
      setLog(
        `${action === 'remove' ? 'Removed from' : 'Added to'} Canon for Book ${state.chapterPlanBookNumber} ` +
        `starting with ${chapterCompactText(state.chapterPlanBookNumber, state.chapterPlanChapterNumber, null, false)}. Review and re-approve Canon for This Book before another change.`
      );
      await loadChapterPlannerAfterAmendment();
    } catch (error) {
      setLog(`Canon for This Book could not be changed: ${error.message}`);
    } finally {
      state.chapterPlanSaving = false;
      if (state.activeSection === 'chapter_planner') renderChapterPlanner(state.bootstrap);
    }
  }


  async function loadChapterPlannerAfterAmendment() {
    const bookNumber = Number(state.chapterPlanBookNumber || 1);
    const chapterNumber = Number(state.chapterPlanChapterNumber || 1);
    const [chapterPlanResult, bookScopeResult] = await Promise.all([
      apiFetch(`/api/project/${encodeURIComponent(projectId)}/chapter-plan/${bookNumber}/${chapterNumber}`),
      apiFetch(`/api/project/${encodeURIComponent(projectId)}/book-scope`)
    ]);
    state.chapterPlan = chapterPlanResult;
    state.bookScope = bookScopeResult;
    const normalParams = new URLSearchParams({
      book_number: String(bookNumber),
      include_future: 'false',
      query: ''
    });
    state.chapterPlanBookCatalog = await apiFetch(
      `/api/project/${encodeURIComponent(projectId)}/book-scope/catalog?${normalParams.toString()}`
    );
    state.chapterPlanEffectiveScope = await apiFetch(
      `/api/project/${encodeURIComponent(projectId)}/book-scope/${bookNumber}/effective?chapter_number=${chapterNumber}`
    );
    await loadChapterEventCandidates(true);
    state.chapterPlanPossibleDirections = null;
    state.chapterPlanAmendCatalog = null;
    state.storyControls = await apiFetch(
      `/api/project/${encodeURIComponent(projectId)}/story-controls?book_number=${bookNumber}&chapter_number=${chapterNumber}`
    );
  }


  async function saveStoryControl() {
    if (!projectId || state.storyControlSaving || state.bootstrap.read_only === true) return;
    captureChapterPlannerDraft();
    const formDraft = (state.chapterPlanDraft && state.chapterPlanDraft.key === chapterDraftKey())
      ? (state.chapterPlanDraft.story_control_form || {})
      : {};
    const instruction = String(formDraft.instruction || '').trim();
    if (!instruction) {
      setLog('Story Control requires an explicit author instruction.');
      return;
    }

    const subjectId = String(formDraft.subject_record_id || '').trim();
    state.storyControlSaving = true;
    renderChapterPlannerPreservingUi('chapter-story-controls-section');
    try {
      const result = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/story-controls`,
        {
          method: 'POST',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
          body: JSON.stringify({
            book_number: Number(state.chapterPlanBookNumber || 1),
            chapter_number: Number(state.chapterPlanChapterNumber || 1),
            control_type: String(formDraft.control_type || 'knowledge_change'),
            subject_ref: subjectId ? { record_id: subjectId } : null,
            instruction,
            certainty: String(formDraft.certainty || 'supported_evidence'),
            presentation: String(formDraft.presentation || 'other'),
            narrative_weight: String(formDraft.narrative_weight || 'brief_clue'),
            who_learns: [],
            effective_point: 'current_unit',
            knowledge_ceiling: 'inherit',
            allowed_interpretations: [],
            forbidden_assertions: [],
            persistence: 'chapter_local',
            notes: ''
          })
        }
      );
      state.storyControls = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/story-controls?book_number=${state.chapterPlanBookNumber}&chapter_number=${state.chapterPlanChapterNumber}`
      );
      const valid = ((result.control || {}).validation || {}).valid === true;
      if (state.chapterPlanDraft && state.chapterPlanDraft.key === chapterDraftKey()) {
        state.chapterPlanDraft.story_control_form = {};
      }
      setLog(
        valid
          ? 'Story Control saved. Select it in the chapter and save the Chapter Plan to activate the planning reference.'
          : 'Story Control saved with a validation warning. Resolve the conflict before attaching it to the Chapter Plan.'
      );
    } catch (error) {
      setLog(`Story Control save failed: ${error.message}`);
    } finally {
      state.storyControlSaving = false;
      if (state.activeSection === 'chapter_planner') renderChapterPlannerPreservingUi('chapter-story-controls-section');
    }
  }


  async function deleteStoryControl(controlId) {
    if (!projectId || !controlId || state.storyControlSaving || state.bootstrap.read_only === true) return;

    const control = ((state.storyControls || {}).controls || [])
      .find((item) => String(item.control_id || '') === String(controlId));
    if (!control) {
      setLog('This Story Control no longer exists in the project.');
      return;
    }

    captureChapterPlannerDraft();
    const draft = (state.chapterPlanDraft && state.chapterPlanDraft.key === chapterDraftKey())
      ? state.chapterPlanDraft
      : {};
    if ((draft.story_control_refs || []).map((value) => String(value || '')).includes(String(controlId))) {
      setLog('Uncheck this Story Control and Save Chapter Plan before deleting it.');
      return;
    }

    const confirmed = window.confirm(
      `Delete this PLANNED Story Control?\n\n${String(control.instruction || labelFor(control.control_type || 'Story Control'))}\n\n` +
      'This deletes the unused Story Control from the project. It does not erase Master Canon or manuscript prose. ' +
      'If Chapter Knowledge was prepared while this control was still attached to a saved Chapter Plan, update that Chapter Knowledge before writing. ' +
      'Italus will block deletion if any saved Chapter Plan still references this control.'
    );
    if (!confirmed) return;

    state.storyControlSaving = true;
    renderChapterPlannerPreservingUi('chapter-story-controls-section');
    try {
      await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/story-controls/${encodeURIComponent(controlId)}`,
        { method: 'DELETE', headers: { Accept: 'application/json' } }
      );
      state.storyControls = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/story-controls?book_number=${state.chapterPlanBookNumber}&chapter_number=${state.chapterPlanChapterNumber}`
      );
      setLog('Story Control deleted from the project.');
    } catch (error) {
      setLog(`Story Control could not be deleted: ${error.message}`);
    } finally {
      state.storyControlSaving = false;
      if (state.activeSection === 'chapter_planner') {
        renderChapterPlannerPreservingUi('chapter-story-controls-section');
      }
    }
  }


  async function saveChapterPlanner() {
    if (!projectId || state.chapterPlanSaving || state.bootstrap.read_only === true) return;

    captureChapterPlannerDraft();
    const draft = (state.chapterPlanDraft && state.chapterPlanDraft.key === chapterDraftKey()) ? state.chapterPlanDraft : {};
    const current = (state.chapterPlan || {}).chapter || {};
    const catalogItems = ((state.chapterPlanBookCatalog || {}).categories || [])
      .flatMap((category) => category.items || []);
    const itemById = {};
    catalogItems.forEach((item) => {
      itemById[String(item.record_id || '')] = item;
    });

    const selectedCanonRefs = draft.selected_canon_refs || [];
    const pov = draft.pov || [];
    const assignedEventRefs = draft.assigned_event_refs || [];
    const eventPlacements = draft.event_placements || [];
    const restrictions = draft.restrictions || [];

    const disclosureState = captureChapterPlannerDisclosureState();
    const saveAnchor = document.getElementById('chapter-plan-save');
    const saveAnchorTop = saveAnchor ? saveAnchor.getBoundingClientRect().top : null;

    state.chapterPlanSaving = true;
    if (mainPanel && state.activeSection === 'chapter_planner') {
      mainPanel.setAttribute('aria-busy', 'true');
      mainPanel.querySelectorAll('button, input, select, textarea').forEach((control) => {
        control.disabled = true;
      });
      const saveButton = document.getElementById('chapter-plan-save');
      if (saveButton) saveButton.textContent = 'Saving…';
    }

    try {
      const result = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/chapter-plan/${state.chapterPlanBookNumber}/${state.chapterPlanChapterNumber}`,
        {
          method: 'PUT',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
          body: JSON.stringify({
            chapter_title: String(draft.chapter_title ?? current.chapter_title ?? '').trim(),
            chapter_decorator: String(draft.chapter_decorator || current.chapter_decorator || 'none'),
            selected_canon_refs: selectedCanonRefs,
            assigned_event_refs: assignedEventRefs,
            event_placements: eventPlacements,
            generation_kickoff: String(draft.generation_kickoff || '').trim(),
            pov,
            pov_type: String(draft.pov_type || '').trim(),
            pov_omniscient_style: String(draft.pov_omniscient_style || '').trim(),
            chapter_objective: String(draft.chapter_objective || '').trim(),
            restrictions,
            chapter_development: draft.chapter_development || current.chapter_development || {},
            chapter_direction: draft.chapter_direction || current.chapter_direction || {},
            location_flow: draft.location_flow || current.location_flow || {},
            optional_beats: draft.optional_beats || current.optional_beats || [],
            include_approved_beats: draft.include_approved_beats === true,
            story_control_refs: draft.story_control_refs || [],
            advanced_sequence: current.advanced_sequence || []
          })
        }
      );
      const planDocument = ((result.chapter_plan || {}).document || {});
      const book = (planDocument.books || []).find(
        (item) => Number(item.book_number) === Number(state.chapterPlanBookNumber)
      );
      const chapter = (book && book.chapters || []).find(
        (item) => Number(item.chapter_number) === Number(state.chapterPlanChapterNumber)
      );
      state.chapterPlan = {
        status: 'ok',
        chapter: chapter || {}
      };
      // Chapter identity is shared presentation metadata. Refresh the shared
      // Library projection now so every dependent surface sees the saved value
      // without requiring a browser refresh.
      state.authorLibrary = null;
      await ensureAuthorLibrary();
      clearChapterPlannerDraft();
      state.chapterPlanSavedNotice = `${chapterCompactText(state.chapterPlanBookNumber, state.chapterPlanChapterNumber, null, false)} plan saved. Selections, Chapter Direction and optional beats are current.`;
      await loadChapterEventCandidates(true);
      state.chapterPlanPossibleDirections = null;
      state.chapterPlanDirectionsQueried = false;
      setLog(`Chapter Plan saved for ${chapterCompactText(state.chapterPlanBookNumber, state.chapterPlanChapterNumber)}.`);

      // Saving persists the Chapter Plan only. Refresh readiness without entering the compiler busy state.
      await loadChapterKnowledgePackStatus(true);
    } catch (error) {
      setLog(`Chapter Plan save failed: ${error.message}`);
    } finally {
      state.chapterPlanSaving = false;
      if (state.activeSection === 'chapter_planner') {
        renderChapterPlanner(state.bootstrap);
        restoreChapterPlannerDisclosureState(disclosureState);
        if (saveAnchorTop !== null) {
          const nextSaveAnchor = document.getElementById('chapter-plan-save');
          if (nextSaveAnchor) {
            window.scrollBy(0, nextSaveAnchor.getBoundingClientRect().top - saveAnchorTop);
          }
        }
      }
    }
  }


  function bookPlanScopeBook(bookNumber) {
    return ((((state.bookScope || {}).document || {}).books || []).find(
      (item) => Number(item.book_number) === Number(bookNumber)
    )) || {
      book_number: Number(bookNumber || 1),
      selections: [],
      lifecycle_state: 'NOT_STARTED',
      approval_status: 'not_ready',
      approval_fresh: false,
      revision: 0,
      validation: { valid: false, issues: [] }
    };
  }

  function bookPlanTimeSpanSuggestion(catalog) {
    const years = [];
    (catalog.categories || []).forEach((category) => {
      if (String(category.category_key || '') !== 'events') return;
      (category.items || []).forEach((item) => {
        if (item.selected !== true) return;
        const matches = String(item.date_or_sequence || '').match(/(?<!\d)\d{3,4}(?!\d)/g) || [];
        matches.forEach((value) => years.push(Number(value)));
      });
    });
    const usable = years.filter((year) => Number.isInteger(year) && year > 0);
    if (!usable.length) return { value: '', source_count: 0 };
    const first = Math.min(...usable);
    const last = Math.max(...usable);
    return {
      value: first === last ? String(first) : `${first}–${last}`,
      source_count: usable.length
    };
  }

  function renderEmbeddedBookCanon(bootstrap, bookNumber, scopeBook, catalog) {
    const loading = state.bookScopeLoading === true || state.bookScopeSaving === true;
    const readOnly = bootstrap.read_only === true;
    const categories = plannerCatalogItems(catalog || { categories: [] });
    const approvalStatus = String(scopeBook.approval_status || 'not_ready');
    const approved = approvalStatus === 'approved' && scopeBook.approval_fresh === true;
    const mutationEnabled = !readOnly && !loading && !approved;
    const selectedIds = new Set((scopeBook.selections || []).map((item) => String(item.record_id || '')));
    const availableCount = Number(((catalog || {}).status_counts || {}).AVAILABLE_TO_ADD || 0)
      + Number(((catalog || {}).status_counts || {}).ACTIVE || 0);
    const recommendedCount = Number((catalog || {}).recommended_count || 0);
    const futureCount = Number(((catalog || {}).status_counts || {}).FUTURE || 0);

    const plannerDisplayStatus = (item, selected) => {
      if (selected) return 'SELECTED';
      if (item.recommended_for_book === true) return 'RECOMMENDED_FOR_BOOK';
      const status = String(((item.eligibility || {}).status) || 'UNKNOWN');
      if (['ACTIVE', 'AVAILABLE_TO_ADD'].includes(status)) return 'AVAILABLE';
      return status;
    };

    const categoryMarkup = categories.map((category) => {
      const categoryKey = String(category.category_key || 'other');
      const allowSelectAllAvailable = categoryKey !== 'interactions';
      const rows = (category.items || []).map((item) => {
        const recordId = String(item.record_id || '');
        const selected = selectedIds.has(recordId) || item.selected === true;
        const eligibilityStatus = String(((item.eligibility || {}).status) || 'UNKNOWN');
        const addable = ['ACTIVE', 'AVAILABLE_TO_ADD'].includes(eligibilityStatus);
        const recommended = item.recommended_for_book === true;
        const disabled = !mutationEnabled || (!selected && !addable);
        const action = selected ? 'Return' : 'Add to Book';
        const technical = [item.date_or_sequence, (item.planner_sort_metadata || {}).date_or_period, item.story_code]
          .filter(Boolean).filter((value, index, values) => values.indexOf(value) === index).join(' · ');
        const reasons = (item.recommendation_reasons || []).map((value) => labelFor(value)).join(' · ');
        return `<div class="book-canon-browser-row ${selected ? 'is-selected' : ''} ${recommended ? 'is-recommended' : ''}">
          <div class="book-canon-browser-main">
            <div class="book-canon-browser-title"><strong>${escapeHtml(item.label || recordId)}</strong>${statusBadge(plannerDisplayStatus(item, selected))}</div>
            <small>${escapeHtml(item.summary || labelFor(item.record_type || categoryKey || 'Canon'))}</small>
            ${technical ? `<small class="planner-technical-id">${escapeHtml(technical)}</small>` : ''}
            ${recommended && reasons ? `<small class="planner-recommendation-reason">Recommended: ${escapeHtml(reasons)}</small>` : ''}
            <details><summary>Details</summary>
              <div><strong>Type:</strong> ${escapeHtml(labelFor(item.record_group_id || item.record_type || 'Canon'))}</div>
              <div><strong>Available from:</strong> ${escapeHtml(item.available_from_book ? `Book ${item.available_from_book}` : 'All books / not book-gated')}</div>
            </details>
          </div>
          <div class="book-canon-row-actions">
            <label class="book-canon-batch-check" title="Select this Canon row for a batch action">
              <input type="checkbox" data-book-canon-select="1" data-category-key="${escapeHtml(categoryKey)}"
                data-record-id="${escapeHtml(recordId)}" data-selected="${selected ? 'true' : 'false'}"
                data-addable="${addable ? 'true' : 'false'}" data-recommended="${recommended ? 'true' : 'false'}"
                ${disabled ? 'disabled' : ''} />
              <span>Select</span>
            </label>
            <button type="button" class="${selected ? 'secondary-action' : 'primary-action'} compact-action book-canon-row-action-button"
              data-book-canon-action="${selected ? 'remove' : 'add'}" data-record-id="${escapeHtml(recordId)}"
              title="${selected ? 'Returns this Canon item from this book’s planning scope. Master Canon is unchanged; book approval may need to be renewed.' : 'Adds this Canon item to this book’s planning scope. Master Canon is unchanged.'}" ${disabled ? 'disabled' : ''}>${action}</button>
          </div>
        </div>`;
      }).join('');

      const selectedInCategory = (category.items || []).filter((item) => selectedIds.has(String(item.record_id || '')) || item.selected === true).length;
      const recommendedInCategory = Number(category.recommended_count || 0);
      const availableInCategory = Number(category.available_count || 0);
      return `<details class="book-canon-category">
        <summary><strong>${escapeHtml(labelFor(categoryKey || 'Canon'))}</strong><span>${number(category.total || (category.items || []).length)} shown · ${number(selectedInCategory)} selected · ${number(recommendedInCategory)} recommended</span></summary>
        <div class="book-canon-category-actions" data-category-actions="${escapeHtml(categoryKey)}">
          <button type="button" class="secondary-action compact-action" data-book-canon-batch-action="select_recommended" data-category-key="${escapeHtml(categoryKey)}" title="Checks all recommended Canon currently shown in this category. Nothing is added until you press Add Selected." ${!mutationEnabled || !recommendedInCategory ? 'disabled' : ''}>Select All Recommended</button>
          ${allowSelectAllAvailable ? `<button type="button" class="secondary-action compact-action" data-book-canon-batch-action="select_available" data-category-key="${escapeHtml(categoryKey)}" title="Checks all currently available Canon shown in this category. Nothing is added until you press Add Selected." ${!mutationEnabled || !availableInCategory ? 'disabled' : ''}>Select All Available</button>` : ''}
          <button type="button" class="primary-action compact-action" data-book-canon-batch-action="add_selected" data-category-key="${escapeHtml(categoryKey)}" title="Adds the checked Canon to this book. Master Canon is unchanged; an existing approval may need to be renewed." ${!mutationEnabled ? 'disabled' : ''}>Add Selected</button>
          <button type="button" class="secondary-action compact-action" data-book-canon-batch-action="return_selected" data-category-key="${escapeHtml(categoryKey)}" title="Returns the checked selected Canon from this book. Master Canon is unchanged; an existing approval may need to be renewed." ${!mutationEnabled || !selectedInCategory ? 'disabled' : ''}>Return Selected</button>
          <button type="button" class="secondary-action compact-action" data-book-canon-batch-action="return_all" data-category-key="${escapeHtml(categoryKey)}" title="Returns every selected Canon item in this category from the book. Master Canon is unchanged; book approval may need to be renewed." ${!mutationEnabled || !selectedInCategory ? 'disabled' : ''}>Return All</button>
          ${categoryKey === 'interactions' ? '<small>Historical/genre interactions intentionally omit Select All Available; choose Recommended or specific interactions.</small>' : ''}
        </div>
        <div class="book-canon-browser-list">${rows || '<div class="workspace-disabled-note">No records in this category.</div>'}</div>
      </details>`;
    }).join('');

    const selectedMarkup = (scopeBook.selections || []).map((item) => `<div class="book-canon-browser-row is-selected book-canon-selected-summary-row">
      <div class="book-canon-browser-main">
        <div class="book-canon-browser-title">
          <strong>${escapeHtml(item.label || item.record_id || '')}</strong>
          ${statusBadge('SELECTED')}
        </div>
        <small>${escapeHtml(labelFor(item.record_type || 'Canon'))}</small>
      </div>
      <div class="book-canon-row-actions">
        <label class="book-canon-batch-check" title="Select this Canon row for a batch return">
          <input type="checkbox" data-book-canon-selected-summary="1" data-record-id="${escapeHtml(item.record_id || '')}" ${mutationEnabled ? '' : 'disabled'} />
          <span>Select</span>
        </label>
        <button type="button" class="secondary-action compact-action book-canon-row-action-button"
          data-book-canon-action="remove" data-record-id="${escapeHtml(item.record_id || '')}" title="Returns this Canon item from the book’s planning scope. Master Canon is unchanged; book approval may need to be renewed." ${mutationEnabled ? '' : 'disabled'}>Return</button>
      </div>
    </div>`).join('');

    const errorMarkup = state.bookScopeError
      ? `<div class="workspace-error-note"><strong>Canon for This Book could not load.</strong> ${escapeHtml(state.bookScopeError)} <button type="button" class="secondary-action compact-action" id="book-plan-canon-retry" title="Tries to load Canon for This Book again. No planning data is changed.">Retry</button></div>`
      : '';

    return `<details class="workspace-detail-card planner-book-canon-embedded" ${selectedIds.size && approved ? '' : 'open'}>
      <summary><strong>Canon for This Book</strong><span>${number(selectedIds.size)} selected · ${escapeHtml(labelFor(approvalStatus))}</span></summary>
      <div class="planner-book-canon-body">
        <p class="placeholder">Choose the established canon Book ${bookNumber} may use. These selections become available to Chapter Planner. Required and Major fields in the Book Plan are stronger obligations, not automatic selections.</p>
        <div class="planner-status-chips"><span>${number(recommendedCount)} Recommended</span><span>${number(availableCount)} Available</span><span>${number(selectedIds.size)} Selected</span><span>${number(futureCount)} Future</span></div>
        ${errorMarkup}
        <div class="book-canon-toolbar compact-planner-toolbar">
          <label class="book-canon-filter"><span>Filter visible Canon (optional)</span><input id="book-plan-canon-query" type="search" value="${escapeHtml(state.bookScopeQuery || '')}" placeholder="Filter by name, alias, summary, or date" /></label>
          <label class="planner-toggle book-canon-future-toggle" title="Shows Canon that becomes available in later books. It does not add anything to this book.">
            <input id="book-plan-canon-show-future" type="checkbox" ${state.bookScopeIncludeFuture ? 'checked' : ''}/>
            <span>Show Future Canon</span>
          </label>
          <button type="button" id="book-plan-canon-refresh" class="secondary-action" title="Reloads Canon availability and recommendation status for this book. It does not add or return any Canon." ${loading ? 'disabled' : ''}>${loading ? 'Loading…' : 'Refresh'}</button>
        </div>
        <details class="planner-selected-summary" ${selectedIds.size ? 'open' : ''}><summary><strong>Selected for Book ${bookNumber}</strong><span>${number(selectedIds.size)} records</span></summary><div class="planner-selected-summary-actions">
          <button type="button" class="secondary-action compact-action" data-book-canon-batch-action="return_summary_selected" title="Returns the checked Canon from this book. Master Canon is unchanged; book approval may need to be renewed." ${!mutationEnabled || !selectedIds.size ? 'disabled' : ''}>Return Selected</button>
          <button type="button" class="secondary-action compact-action" data-book-canon-batch-action="return_summary_all" title="Returns all Canon currently selected for this book. Master Canon is unchanged; book approval may need to be renewed." ${!mutationEnabled || !selectedIds.size ? 'disabled' : ''}>Return All</button>
        </div><div class="planner-selected-summary-body">${selectedMarkup || '<div class="workspace-disabled-note">Nothing selected yet.</div>'}</div></details>
        <div class="book-canon-category-stack">${categoryMarkup || (loading ? '<div class="workspace-disabled-note">Loading Canon…</div>' : '<div class="workspace-disabled-note">No Canon records are visible for the current filter.</div>')}</div>
        <div class="workspace-action-row">
          <button type="button" id="book-plan-canon-approve" class="primary-action" title="Approves the current Canon selections for this book. It does not change Master Canon, change the Book Plan, update Book Knowledge, or generate prose." ${readOnly || loading || approved || !(scopeBook.validation || {}).valid ? 'disabled' : ''}>Approve Canon for This Book</button>
          <button type="button" id="book-plan-canon-revoke" class="secondary-action" title="Removes approval from Canon for This Book without removing its selections or changing Master Canon." ${readOnly || loading || !['approved','outdated'].includes(approvalStatus) ? 'disabled' : ''}>Revoke Approval</button>
        </div>
        <div class="workspace-disabled-note">${approved ? 'Canon for This Book is approved. Direct changes are locked; later additions or removals are made from Chapter Planner.' : 'Add/Return and checkbox batch actions update Canon for This Book. Required/Major Book Plan fields are not changed by these actions.'}</div>
      </div>
    </details>`;
  }

  function bindEmbeddedBookCanonControls() {
    let filterTimer = null;
    document.getElementById('book-plan-canon-query')?.addEventListener('input', (event) => {
      clearTimeout(filterTimer);
      filterTimer = setTimeout(() => {
        state.bookScopeQuery = String(event.target.value || '').trim();
        void loadBookScopeCatalog();
      }, 250);
    });
    document.getElementById('book-plan-canon-show-future')?.addEventListener('change', (event) => {
      state.bookScopeIncludeFuture = event.target.checked === true;
      void loadBookScopeCatalog();
    });
    document.getElementById('book-plan-canon-refresh')?.addEventListener('click', () => void loadBookScopeCatalog());
    document.getElementById('book-plan-canon-retry')?.addEventListener('click', () => void loadBookScopeCatalog());
    mainPanel.querySelectorAll('[data-book-canon-action]').forEach((button) => button.addEventListener('click', () => void mutateBookCanonSelection(button.dataset.recordId, button.dataset.bookCanonAction)));
    mainPanel.querySelectorAll('[data-book-canon-batch-action]').forEach((button) => button.addEventListener('click', () => void handleBookCanonBatchAction(button.dataset.bookCanonBatchAction, button.dataset.categoryKey || '')));
    document.getElementById('book-plan-canon-approve')?.addEventListener('click', () => void approveBookCanon());
    document.getElementById('book-plan-canon-revoke')?.addEventListener('click', () => void revokeBookCanonApproval());
  }

  function handleBookCanonBatchAction(action, categoryKey) {
    const categorySelector = categoryKey ? `[data-category-key="${CSS.escape(categoryKey)}"]` : '';
    const rowBoxes = Array.from(mainPanel.querySelectorAll(`[data-book-canon-select]${categorySelector}`));

    if (action === 'select_recommended') {
      rowBoxes.forEach((box) => { box.checked = box.dataset.selected !== 'true' && box.dataset.addable === 'true' && box.dataset.recommended === 'true'; });
      return;
    }
    if (action === 'select_available') {
      rowBoxes.forEach((box) => { box.checked = box.dataset.selected !== 'true' && box.dataset.addable === 'true'; });
      return;
    }
    if (action === 'add_selected') {
      const ids = rowBoxes.filter((box) => box.checked && box.dataset.selected !== 'true' && box.dataset.addable === 'true').map((box) => box.dataset.recordId);
      void mutateBookCanonSelections(ids, 'add');
      return;
    }
    if (action === 'return_selected') {
      const ids = rowBoxes.filter((box) => box.checked && box.dataset.selected === 'true').map((box) => box.dataset.recordId);
      void mutateBookCanonSelections(ids, 'remove');
      return;
    }
    if (action === 'return_all') {
      const ids = rowBoxes.filter((box) => box.dataset.selected === 'true').map((box) => box.dataset.recordId);
      void mutateBookCanonSelections(ids, 'remove');
      return;
    }
    if (action === 'return_summary_selected') {
      const ids = Array.from(mainPanel.querySelectorAll('[data-book-canon-selected-summary]:checked')).map((box) => box.dataset.recordId);
      void mutateBookCanonSelections(ids, 'remove');
      return;
    }
    if (action === 'return_summary_all') {
      const documentScope = (state.bookScope || {}).document || {};
      const book = (documentScope.books || []).find((item) => Number(item.book_number) === Number(state.bookScopeBookNumber || 1));
      const ids = ((book && book.selections) || []).map((item) => item.record_id);
      void mutateBookCanonSelections(ids, 'remove');
    }
  }

  function renderBookPlan(bootstrap) {
    setHeading('Book Planner');

    const bootstrapPlan = (bootstrap.runtime_context || {}).book_plan || {};
    const response = state.bookPlan;
    const plan = response && response.plan ? response.plan : {
      status: bootstrapPlan.status || 'not_started', revision: bootstrapPlan.revision || 0,
      content_hash: bootstrapPlan.content_hash || '',
      book_count: bootstrapPlan.expected_book_count || bootstrapPlan.planned_book_count || (bootstrap.manifest || {}).book_count || 0,
      books: []
    };
    const validation = plan.validation || { valid: bootstrapPlan.valid === true, complete_book_count: bootstrapPlan.complete_book_count || 0, expected_book_count: bootstrapPlan.expected_book_count || plan.book_count || 0, issues: bootstrapPlan.issues || [], books: [] };
    const loading = state.bookPlanLoading === true || state.bookScopeLoading === true;
    const saving = state.bookPlanSaving === true;
    const approvalLoading = state.bookPlanApprovalLoading === true;
    const readOnly = bootstrap.read_only === true || bootstrapPlan.authoring_enabled === false;
    const expectedBookCount = Number(validation.expected_book_count || plan.book_count || (bootstrap.manifest || {}).book_count || 0);
    const books = normalizeBookPlanBooks(plan.books || [], expectedBookCount);
    state.bookPlanBookNumber = Math.min(Math.max(1, Number(state.bookPlanBookNumber || 1)), Math.max(1, expectedBookCount));
    state.bookScopeBookNumber = state.bookPlanBookNumber;
    const bookNumber = Number(state.bookPlanBookNumber || 1);
    const book = books.find((item) => Number(item.book_number) === bookNumber) || books[0] || { book_number: 1 };
    const scopeBook = bookPlanScopeBook(bookNumber);
    const bookValidation = (validation.books || []).find((item) => Number(item.book_number) === bookNumber) || { complete: false, book_scope_approved: false };
    const bookApproval = (plan.book_workflow || []).find((item) => Number(item.book_number) === bookNumber) || { approval_status: 'not_ready', approval_fresh: false, revision: 0 };
    const approvalStatus = String(bookApproval.approval_status || 'not_ready');
    const approvalFresh = bookApproval.approval_fresh === true;
    const scopeApproved = scopeBook.approval_status === 'approved' && scopeBook.approval_fresh === true;
    const canApprove = bookValidation.complete === true && scopeApproved && !readOnly && !loading && !saving && !approvalLoading && approvalStatus !== 'approved';
    const canRevoke = !readOnly && !loading && !saving && !approvalLoading && (approvalStatus === 'approved' || approvalStatus === 'outdated');
    const catalog = state.bookScopeCatalog || { categories: [], status_counts: {}, hidden_status_counts: {} };
    const suggestion = bookPlanTimeSpanSuggestion(catalog);
    const selectedBookIssues = (validation.issues || []).filter((issue) => !issue.book_number || Number(issue.book_number) === bookNumber);
    const issueRows = selectedBookIssues.map((issue) => `<tr><td>${escapeHtml(issue.book_number ? `Book ${issue.book_number}` : 'Plan')}</td><td>${escapeHtml(issue.code || 'validation_issue')}</td><td>${escapeHtml(issue.message || 'Book Plan validation issue.')}</td></tr>`).join('');

    mainPanel.innerHTML = `<div class="workspace-content workspace-book-plan-authoring-v1 planner-book-plan-unified">
      <p class="placeholder">Plan one book at a time. Choose Canon for This Book, then define the book’s story intent. Once Canon for This Book and the Book Plan are approved, Book Knowledge can be prepared for Chapter Planner and, once generation is enabled, for writing.</p>
      <div class="workspace-stat-grid">${statCard('Status', labelFor(plan.status || 'not_started'), { humanReadable: true })}${statCard('Complete Books', `${number(validation.complete_book_count)} / ${number(expectedBookCount)}`)}${statCard('Saved Version', number(plan.revision))}${statCard(`Book ${bookNumber} Approval`, labelFor(approvalStatus), { humanReadable: true })}${statCard('Freshness', approvalFresh ? 'Current' : (approvalStatus === 'outdated' ? 'Outdated' : 'Not Approved'))}</div>

      <section class="workspace-detail-card planner-book-selector">
        <select id="book-plan-book-number" aria-label="Choose book to configure">${Array.from({length: expectedBookCount}, (_, index) => index + 1).map((value) => {
          const plannedBook = books.find((item) => Number(item.book_number || 0) === value) || {};
          const title = String(plannedBook.title || '').trim();
          return `<option value="${value}" ${value === state.bookPlanBookNumber ? 'selected' : ''}>${escapeHtml(`Book ${value}${title ? ` — ${title}` : ''}`)}</option>`;
        }).join('')}</select>
      </section>

      ${renderEmbeddedBookCanon(bootstrap, state.bookPlanBookNumber, scopeBook, catalog)}

      <form id="book-plan-form" class="book-plan-form">${renderBookPlanCard(book, expectedBookCount, readOnly, scopeBook, suggestion)}</form>

      <section class="workspace-detail-card"><h3>Book ${bookNumber} check</h3>${bookValidation.complete && scopeApproved ? '<div class="workspace-success-note">Book ' + bookNumber + ' is complete and Canon for This Book is approved/current.</div>' : (issueRows ? table(['Area','Code','Issue'], issueRows) : '<div class="workspace-disabled-note">Complete the Book Plan and approve Canon for This Book before approving the book.</div>')}</section>
      <section class="workspace-detail-card"><h3>Planning readiness</h3><div class="workspace-lock-grid">${lockCard('Canon for This Book', labelFor(scopeBook.approval_status || 'not_ready'))}${lockCard(`Book ${bookNumber} Plan Approval`, labelFor(approvalStatus))}${lockCard('Book Knowledge', approvalFresh && scopeApproved ? 'Planning Approved' : 'Waiting for Approvals')}${lockCard('Generation','Locked')}</div></section>
      <div class="workspace-action-row">
        <button type="button" id="book-plan-refresh" class="secondary-action"
          title="Reloads the saved Book Plan and Canon for This Book. Unsaved changes currently on screen are discarded. Saved approvals and Book Knowledge are not changed."
          ${loading || saving ? 'disabled' : ''}>${loading ? 'Loading…' : 'Reload Plan'}</button>
        <button type="button" id="book-plan-save" class="primary-action"
          title="Saves your current Book Plan. If an approved plan changed, Italus will ask you to approve the new version again and may require Book Knowledge to be updated."
          ${readOnly || loading || saving || approvalLoading ? 'disabled' : ''}>${saving ? 'Saving…' : 'Save Book Plan'}</button>
        <button type="button" id="book-plan-approve" class="primary-action"
          title="Approves the current saved Book ${bookNumber} Plan for use in Book Knowledge. This does not update Book Knowledge or generate prose."
          ${canApprove ? '' : 'disabled'}>${approvalLoading ? 'Updating…' : `Approve Book ${bookNumber} Plan`}</button>
        <button type="button" id="book-plan-revoke" class="secondary-action"
          title="Removes approval from the current Book ${bookNumber} Plan without changing the plan itself. Italus may require approval again before Book Knowledge can be updated."
          ${canRevoke ? '' : 'disabled'}>${`Revoke Book ${bookNumber} Approval`}</button>
      </div>
    </div>`;

    document.getElementById('book-plan-book-number')?.addEventListener('change', (event) => {
      state.bookPlanBookNumber = Number(event.target.value || 1);
      void rememberWorkspacePosition(
        state.bookPlanBookNumber,
        state.activeBookNumber === state.bookPlanBookNumber ? state.activeChapterNumber : 1,
        { rerender: false }
      );
      state.bookScopeBookNumber = state.bookPlanBookNumber;
      state.bookScopeQuery = '';
      state.bookScopeIncludeFuture = false;
      state.bookScopeCatalog = null;
      void loadBookScopeCatalog();
    });
    bindEmbeddedBookCanonControls();
    document.getElementById('book-plan-use-time-suggestion')?.addEventListener('click', () => {
      const input = document.querySelector(`[data-book-plan-field="time_span"][data-book-number="${state.bookPlanBookNumber}"]`);
      if (input && suggestion.value) input.value = suggestion.value;
    });
    document.getElementById('book-plan-refresh')?.addEventListener('click', () => void loadBookPlan());
    document.getElementById('book-plan-save')?.addEventListener('click', () => void saveBookPlanDraft());
    document.getElementById('book-plan-approve')?.addEventListener('click', () => void approveBookPlan());
    document.getElementById('book-plan-revoke')?.addEventListener('click', () => void revokeBookPlanApproval());

    applyPlannerViewMode('book_plan');

    if (!state.bookPlan && !state.bookPlanLoading) void loadBookPlan();
    else if (!state.bookScopeCatalog && !state.bookScopeLoading) void loadBookScopeCatalog();
  }

  function renderBookPlanCard(book, expectedBookCount, readOnly, scopeBook, timeSuggestion) {
    const bookNumber = Number(book.book_number || 0);
    const isFinalBook = bookNumber === expectedBookCount;
    const readonlyAttribute = readOnly ? 'readonly' : '';
    const disabledAttribute = readOnly ? 'disabled' : '';

    return `
      <article class="book-plan-card" data-book-card="${bookNumber}">
        <header>
          <div>
            <span class="eyebrow">Book ${bookNumber}</span>
            <h3>${escapeHtml(book.title || `Book ${bookNumber}`)}</h3>
          </div>
          ${statusBadge(bookPlanBookComplete(book, isFinalBook) ? 'COMPLETE' : 'DRAFT')}
        </header>

        <div class="book-plan-field-grid">
          ${bookPlanInput(bookNumber, 'title', 'Title', book.title, true, readonlyAttribute)}
          ${bookPlanTimeSpanField(bookNumber, book.time_span, timeSuggestion, readonlyAttribute)}
        </div>

        ${bookPlanTextarea(bookNumber, 'primary_arc', 'Primary arc', book.primary_arc, true, readonlyAttribute)}
        ${bookPlanTextarea(bookNumber, 'ending_state', 'Ending state', book.ending_state, true, readonlyAttribute)}
        ${bookPlanTextarea(
          bookNumber,
          'handoff_to_next_book',
          isFinalBook ? 'Series closing handoff (optional)' : 'Handoff to next book',
          book.handoff_to_next_book,
          !isFinalBook,
          readonlyAttribute
        )}

        <div class="book-plan-field-grid">
          ${bookPlanReferenceField(bookNumber, 'major_events', 'Major events', book.major_events, scopeBook, 'event', disabledAttribute)}
          ${bookPlanReferenceField(bookNumber, 'required_characters', 'Required characters', book.required_characters, scopeBook, 'character', disabledAttribute)}
          ${bookPlanReferenceField(bookNumber, 'required_locations', 'Required locations', book.required_locations, scopeBook, 'location', disabledAttribute)}
          ${bookPlanListField(bookNumber, 'allowed_reveals', 'Allowed reveals', book.allowed_reveals, disabledAttribute)}
          ${bookPlanListField(bookNumber, 'forbidden_future_knowledge', 'Forbidden future knowledge', book.forbidden_future_knowledge, disabledAttribute)}
        </div>

        ${bookPlanTextarea(bookNumber, 'notes', 'Author notes', book.notes, false, readonlyAttribute)}
      </article>
    `;
  }

  function bookPlanInput(bookNumber, field, label, value, required, readonlyAttribute) {
    return `
      <label class="book-plan-field">
        <span>${escapeHtml(label)}${required ? ' *' : ''}</span>
        <input type="text"
          data-book-plan-field="${escapeHtml(field)}"
          data-book-number="${bookNumber}"
          value="${escapeHtml(value || '')}"
          ${required ? 'required' : ''}
          ${readonlyAttribute} />
      </label>
    `;
  }

  function bookPlanTimeSpanField(bookNumber, value, suggestion, readonlyAttribute) {
    const suggested = String((suggestion || {}).value || '');
    const effective = String(value || '').trim() || suggested;
    const suggestionUnavailable = !suggested;
    return `<label class="book-plan-field book-plan-time-span-field">
      <span>Time span *</span>
      <input type="text" data-book-plan-field="time_span" data-book-number="${bookNumber}" value="${escapeHtml(effective)}" required ${readonlyAttribute} />
      ${suggested
        ? `<small>Suggested from selected dated Book Canon events: <strong>${escapeHtml(suggested)}</strong>. You may edit this value.</small>`
        : '<small><strong>Use Canon Suggestion activates after at least one dated Event is selected in Canon for This Book.</strong> Typing a Time span manually does not activate this button; manual entry is already valid.</small>'}
      <button type="button" class="secondary-action compact-action" id="book-plan-use-time-suggestion"
        ${readonlyAttribute || suggestionUnavailable ? 'disabled' : ''}
        ${suggestionUnavailable ? 'title="Select at least one dated Event in Canon for This Book to activate this suggestion."' : 'title="Apply the dated Canon range to Time span."'}>Use Canon Suggestion</button>
    </label>`;
  }

  function bookPlanTextarea(bookNumber, field, label, value, required, readonlyAttribute) {
    return `
      <label class="book-plan-field">
        <span>${escapeHtml(label)}${required ? ' *' : ''}</span>
        <textarea rows="3"
          data-book-plan-field="${escapeHtml(field)}"
          data-book-number="${bookNumber}"
          ${required ? 'required' : ''}
          ${readonlyAttribute}>${escapeHtml(value || '')}</textarea>
      </label>
    `;
  }

  function bookPlanReferenceField(bookNumber, field, label, values, scopeBook, recordType, disabledAttribute) {
    const selectedIds = new Set((values || []).map((item) =>
      String(item && typeof item === 'object' ? (item.record_id || '') : '')
    ).filter(Boolean));
    const options = ((scopeBook || {}).selections || []).filter((item) =>
      String(item.record_type || '').toLowerCase() === String(recordType || '').toLowerCase()
    );
    const chosen = options.filter((item) => selectedIds.has(String(item.record_id || '')));
    const unchosen = options.filter((item) => !selectedIds.has(String(item.record_id || '')));
    const row = (item, checked) => `
      <label class="planner-choice-row ${checked ? 'is-selected' : ''}">
        <input type="checkbox" data-book-plan-ref-field="${escapeHtml(field)}"
          data-book-number="${bookNumber}" data-record-id="${escapeHtml(item.record_id || '')}"
          ${checked ? 'checked' : ''} ${disabledAttribute} />
        <span><strong>${escapeHtml(item.label || item.record_id || '')}</strong>
          <small>${escapeHtml(labelFor(item.record_type || recordType))}</small></span>
      </label>`;
    return `
      <fieldset class="book-plan-field planner-reference-picker">
        <legend>${escapeHtml(label)}</legend>
        <details>
          <summary>${chosen.length} selected · ${options.length} available from Canon for This Book</summary>
          <div class="planner-choice-list">
            ${chosen.map((item) => row(item, true)).join('')}
            ${unchosen.map((item) => row(item, false)).join('')}
            ${options.length ? '' : `<div class="workspace-disabled-note">No matching canon is selected yet. Use Canon for This Book above.</div>`}
          </div>
        </details>
      </fieldset>`;
  }

  function bookPlanListField(bookNumber, field, label, values, disabledAttribute) {
    return `
      <label class="book-plan-field">
        <span>${escapeHtml(label)}</span>
        <textarea rows="4"
          data-book-plan-list-field="${escapeHtml(field)}"
          data-book-number="${bookNumber}"
          placeholder="One item per line"
          ${disabledAttribute}>${escapeHtml((values || []).map((item) => (
            item && typeof item === 'object'
              ? (item.label || item.legacy_label || item.record_id || '')
              : String(item || '')
          )).filter(Boolean).join('\n'))}</textarea>
      </label>
    `;
  }

  function normalizeBookPlanBooks(books, expectedBookCount) {
    const byNumber = new Map(
      (books || []).map((book) => [Number(book.book_number), book])
    );
    const normalized = [];
    for (let bookNumber = 1; bookNumber <= expectedBookCount; bookNumber += 1) {
      normalized.push({
        book_number: bookNumber,
        title: '',
        time_span: '',
        primary_arc: '',
        major_events: [],
        required_characters: [],
        required_locations: [],
        ending_state: '',
        handoff_to_next_book: '',
        allowed_reveals: [],
        forbidden_future_knowledge: [],
        notes: '',
        ...(byNumber.get(bookNumber) || {})
      });
    }
    return normalized;
  }

  function bookPlanBookComplete(book, isFinalBook) {
    return Boolean(
      String(book.title || '').trim()
      && String(book.time_span || '').trim()
      && String(book.primary_arc || '').trim()
      && String(book.ending_state || '').trim()
      && (isFinalBook || String(book.handoff_to_next_book || '').trim())
    );
  }

  function collectBookPlanPayload() {
    const form = document.getElementById('book-plan-form');
    if (!form) throw new Error('Book Plan form is not available.');

    const expectedBookCount = Math.max(1, Number(((state.bookPlan || {}).plan || {}).book_count || (state.bootstrap.manifest || {}).book_count || 1));
    const currentBooks = normalizeBookPlanBooks((((state.bookPlan || {}).plan || {}).books || []), expectedBookCount);
    const bookNumber = Number(state.bookPlanBookNumber || 1);
    const current = { ...(currentBooks.find((item) => Number(item.book_number) === bookNumber) || { book_number: bookNumber }) };

    form.querySelectorAll(`[data-book-plan-field][data-book-number="${bookNumber}"]`).forEach((node) => {
      current[node.dataset.bookPlanField] = String(node.value || '').trim();
    });
    form.querySelectorAll(`[data-book-plan-list-field][data-book-number="${bookNumber}"]`).forEach((node) => {
      current[node.dataset.bookPlanListField] = String(node.value || '').split(/\r?\n/).map((item) => item.trim()).filter(Boolean);
    });
    ['major_events','required_characters','required_locations'].forEach((field) => {
      current[field] = Array.from(form.querySelectorAll(`[data-book-plan-ref-field="${field}"][data-book-number="${bookNumber}"]:checked`)).map((node) => ({ record_id: node.dataset.recordId }));
    });

    return { books: currentBooks.map((item) => Number(item.book_number) === bookNumber ? current : item) };
  }

  async function loadBookPlan() {
    if (!projectId || state.bookPlanLoading || state.bookPlanSaving) return;
    state.bookPlanLoading = true;
    renderBookScopeAwarePlanner();
    try {
      const [bookPlanResult, bookScopeResult] = await Promise.all([
        apiFetch(`/api/project/${encodeURIComponent(projectId)}/book-plan`),
        apiFetch(`/api/project/${encodeURIComponent(projectId)}/book-scope`)
      ]);
      state.bookPlan = bookPlanResult;
      state.bookScope = bookScopeResult;
      state.bookScopeBookNumber = Number(state.bookPlanBookNumber || 1);
      const params = new URLSearchParams({ book_number: String(state.bookScopeBookNumber), include_future: state.bookScopeIncludeFuture ? 'true' : 'false', query: state.bookScopeQuery || '' });
      try {
        state.bookScopeError = '';
        state.bookScopeCatalog = await apiFetch(`/api/project/${encodeURIComponent(projectId)}/book-scope/catalog?${params.toString()}`);
      } catch (catalogError) {
        state.bookScopeCatalog = { categories: [], status_counts: {}, hidden_status_counts: {} };
        state.bookScopeError = catalogError.message || String(catalogError);
      }
      setLog(`Book Plan loaded: ${labelFor(state.bookPlan.plan.status || 'unknown')}.`);
    } catch (error) {
      state.bookPlan = { plan: { status: 'error', revision: 0, books: [], validation: { valid: false, issues: [{ code: 'load_failed', message: error.message }] } } };
      setLog(`Book Plan load failed: ${error.message}`);
    } finally {
      state.bookPlanLoading = false;
      renderBookScopeAwarePlanner();
    }
  }

  async function saveBookPlanDraft() {
    const bootstrapPlan = (state.bootstrap.runtime_context || {}).book_plan || {};
    if (
      state.bootstrap.read_only === true
      || bootstrapPlan.authoring_enabled === false
      || state.bookPlanSaving
      || state.bookPlanLoading
    ) {
      setLog('Book Plan saving is not available in the current project state.');
      return;
    }

    let payload;
    try {
      payload = collectBookPlanPayload();
    } catch (error) {
      setLog(`Book Plan save blocked: ${error.message}`);
      return;
    }

    state.bookPlanSaving = true;
    renderBookPlan(state.bootstrap);
    setLog('Saving Book Plan…');

    try {
      state.bookPlan = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/book-plan`,
        {
          method: 'PUT',
          headers: {
            Accept: 'application/json',
            'Content-Type': 'application/json'
          },
          body: JSON.stringify(payload)
        }
      );
      setLog(
        `Book Plan saved. Review and approve this book before updating its Book Knowledge.`
      );
    } catch (error) {
      setLog(`Book Plan save failed: ${error.message}`);
    } finally {
      state.bookPlanSaving = false;
      renderBookPlan(state.bootstrap);
    }
  }


  async function approveBookPlan() {
    if (
      !projectId
      || state.bookPlanApprovalLoading
      || state.bookPlanLoading
      || state.bookPlanSaving
    ) return;

    state.bookPlanApprovalLoading = true;
    renderBookPlan(state.bootstrap);
    const bookNumber = Number(state.bookPlanBookNumber || 1);
    setLog(`Approving Book ${bookNumber} Plan…`);

    try {
      state.bookPlan = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/book-plan/approve?book_number=${bookNumber}`,
        {
          method: 'POST',
          headers: { Accept: 'application/json' }
        }
      );
      const approval = (state.bookPlan.plan.book_workflow || []).find((item) => Number(item.book_number) === bookNumber) || {};
      setLog(`Book ${bookNumber} Plan approved. Checking Book Knowledge readiness…`);
      try {
        const bookStatus = await apiFetch(`/api/project/${encodeURIComponent(projectId)}/runtime-context/books/status?book_number=${encodeURIComponent(bookNumber)}`);
        cacheBookRuntimeContextForBook(bookStatus, bookNumber);
      } catch (_error) {
        clearBookRuntimeContextForBook(bookNumber);
      }
      state.dashboardBookKnowledgeRefreshNeeded = true;
    } catch (error) {
      setLog(`Book Plan approval failed: ${error.message}`);
    } finally {
      state.bookPlanApprovalLoading = false;
      renderBookPlan(state.bootstrap);
    }
  }

  async function revokeBookPlanApproval() {
    if (
      !projectId
      || state.bookPlanApprovalLoading
      || state.bookPlanLoading
      || state.bookPlanSaving
    ) return;

    state.bookPlanApprovalLoading = true;
    renderBookPlan(state.bootstrap);
    const bookNumber = Number(state.bookPlanBookNumber || 1);
    setLog(`Revoking Book ${bookNumber} Plan approval…`);

    try {
      state.bookPlan = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/book-plan/revoke?book_number=${bookNumber}`,
        {
          method: 'POST',
          headers: { Accept: 'application/json' }
        }
      );
      clearBookRuntimeContextForBook(bookNumber);
      state.dashboardBookKnowledgeRefreshNeeded = true;
      setLog(`Book ${bookNumber} Plan approval revoked. Book Knowledge may need approval again before it can be updated.`);
    } catch (error) {
      setLog(`Book Plan approval revocation failed: ${error.message}`);
    } finally {
      state.bookPlanApprovalLoading = false;
      renderBookPlan(state.bootstrap);
    }
  }

  function renderBookRuntimeContext(bootstrap) {
    setHeading('Book Knowledge');

    const bootstrapContext = (bootstrap.runtime_context || {}).books || {};
    const bookContext = state.bookRuntimeContext || bootstrapContext;
    const plan = bookContext.book_plan || {};
    const scope = bookContext.book_scope || {};
    const authorCanon = bookContext.author_canon || {};
    const canonIndex = bookContext.canon_index || {};
    const targets = bookContext.targets || [];
    const blockers = bookContext.blockers || [];
    const locks = bookContext.execution_locks || {};
    const loading = state.bookRuntimeContextLoading === true;
    const readOnly = bootstrap.read_only === true;
    const compilerReady = bookContext.compiler_ready === true;
    const compileEnabled = compilerReady && !readOnly && !loading;
    const readyCount = number(bookContext.ready_count || 0);

    const bookKnowledgeBlockerMessage = (item) => {
      const code = String((item || {}).code || '');
      const bookNumber = number((item || {}).book_number || 0);
      const messages = {
        book_plan_reference_migration_required: 'Book planning needs an internal update before Book Knowledge can be prepared.',
        author_canon_missing: 'Author Canon must be available before Book Knowledge can be prepared.',
        canon_index_not_current: 'Canon references need to be refreshed before Book Knowledge can be prepared.',
        book_plan_not_complete: `Book ${bookNumber} Plan needs to be completed first.`,
        book_plan_not_approved: `Book ${bookNumber} Plan needs current author approval first.`,
        book_scope_not_approved: `Canon for Book ${bookNumber} needs to be approved and current first.`
      };
      return messages[code] || String((item || {}).message || 'Book Knowledge needs attention before it can be updated.');
    };
    const bookKnowledgeAuthorMessage = loading
      ? 'Checking Book Knowledge status…'
      : String(bookContext.status || '') === 'error'
        ? 'Book Knowledge status could not be refreshed. Use Refresh to try again.'
        : readyCount > 0
          ? `${readyCount} book(s) are ready for Book Knowledge to be updated.`
          : `${number(bookContext.current_count || 0)} of ${number(bookContext.target_count || (bootstrap.manifest || {}).book_count || 0)} books have current Book Knowledge.`;

    const libraryBooks = ((((state.authorLibrary || {}).universal || {}).books || {}).items || []);
    const libraryChapters = ((((state.authorLibrary || {}).universal || {}).chapters || {}).items || []);

    const cards = targets.map((target) => {
      const bookNumber = Number(target.book_number || 0);
      const libraryBook = libraryBooks.find((book) => Number(book.book_number || 0) === bookNumber) || {};
      const plannedChapters = Number(libraryBook.planned_chapters || 0);
      const targetChapters = Number(libraryBook.target_chapters || (bootstrap.manifest || {}).chapters_per_book || 0);
      const activeChapter = Number(libraryBook.active_chapter || 0);
      const chapterRecord = libraryChapters.find((chapter) =>
        Number(chapter.book_number || 0) === bookNumber
        && Number(chapter.chapter_number || 0) === activeChapter
      ) || {};
      const chapterStatus = activeChapter
        ? chapterPlanningStatusLabel(chapterRecord.status || 'draft')
        : 'NOT YET PLANNED';
      const title = String(libraryBook.title || `Book ${bookNumber}`);
      const knowledgeStatus = String(target.status || (target.exists ? 'current' : 'missing')).toUpperCase();
      const targetBlockers = Array.isArray(target.blockers) ? target.blockers : [];

      return `
        <article class="workspace-book-knowledge-card">
          <header>
            <div>
              <span class="workspace-author-eyebrow">BOOK ${number(bookNumber)}</span>
              <h3>${escapeHtml(title)}</h3>
            </div>
            <div>${statusBadge(`KNOWLEDGE ${knowledgeStatus}`)}</div>
          </header>

          <div class="workspace-author-metric-list">
            <div><strong>Planning Coverage</strong><span>${state.authorLibrary ? `${number(plannedChapters)} / ${number(targetChapters)} chapters planned` : 'Loading planning coverage…'}</span></div>
            <div><strong>Author-Accepted Chapters</strong><span>Available after chapter review is enabled</span></div>
            <div><strong>Chapter in Progress</strong><span>${activeChapter ? `${escapeHtml(chapterCompactText(bookNumber, activeChapter, chapterRecord.chapter_title || chapterRecord.title, false))} — ${escapeHtml(chapterStatus)}` : 'Not yet planned'}</span></div>
            <div><strong>Selected Canon</strong><span>${number(target.selected_record_count || 0)} items</span></div>
            <div><strong>Estimated Knowledge Size</strong><span>${number(target.estimated_tokens || 0)} tokens</span></div>
          </div>

          ${targetBlockers.length
            ? `<div class="workspace-author-warning"><strong>Needs attention</strong>${targetBlockers.map((item) => `<span>${escapeHtml(bookKnowledgeBlockerMessage(item))}</span>`).join('')}</div>`
            : ''}

          <details class="workspace-technical-details">
            <summary>Technical Details</summary>
            <dl class="workspace-definition-grid workspace-definition-grid--compact">
              ${definition('Artifact state', knowledgeStatus)}
              ${definition('Compiler readiness', target.compiler_ready === true ? 'Ready' : 'Waiting')}
              ${definition('Artifact path', target.project_relative_path || '—')}
              ${definition('SHA-256', target.sha256 ? `${String(target.sha256).slice(0, 20)}…` : '—')}
              ${definition('Dependency SHA-256', target.dependency_set_sha256 ? `${String(target.dependency_set_sha256).slice(0, 20)}…` : '—')}
            </dl>
          </details>
        </article>
      `;
    }).join('') || '<div class="workspace-disabled-note">No Book Knowledge targets are available yet.</div>';

    mainPanel.innerHTML = `
      <div class="workspace-content workspace-book-knowledge-author-phase-a">
        <section class="workspace-author-hero">
          <span class="workspace-author-eyebrow">BOOK WRITING FOUNDATION</span>
          <h3>Book Knowledge</h3>
          <p>
            Book Knowledge combines the approved Canon and Book Plan for each book. It prepares that book for
            Chapter Planner and, once generation is enabled, for writing. It is preparation for writing, not manuscript prose.
          </p>
          <p class="workspace-author-term-note">
            Each card shows planning coverage, the chapter currently in progress, selected Canon, and the estimated
            size of the knowledge prepared for that book. <strong>Author-Accepted Chapters</strong> will show chapters
            whose manuscript prose you have reviewed and accepted once that workflow is enabled.
          </p>
        </section>

        <div class="workspace-book-knowledge-list">${cards}</div>

        <div class="workspace-action-row workspace-author-gold-actions">
          <button type="button" id="book-runtime-context-refresh" class="secondary-action"
            title="Reloads current Book Knowledge status. It does not update Book Knowledge or change planning."
            ${loading ? 'disabled' : ''}>${loading ? 'Refreshing…' : 'Refresh'}</button>
          <button type="button" id="book-runtime-context-generate" class="primary-action"
            title="Updates only books whose approved Canon for This Book or Book Plan requires new Book Knowledge. Books already current are left unchanged. This does not generate prose."
            ${compileEnabled ? '' : 'disabled'}
            aria-disabled="${compileEnabled ? 'false' : 'true'}">
            ${loading ? 'Working…' : 'Update Ready Book Knowledge'}
          </button>
        </div>

        ${blockers.length ? `
          <details class="workspace-technical-details">
            <summary>Compilation Details</summary>
            ${table(
              ['Scope', 'Code', 'Reason'],
              blockers.map((blocker) => `
                <tr>
                  <td>${escapeHtml(blocker.book_number ? `Book ${blocker.book_number}` : 'Project')}</td>
                  <td>${escapeHtml(blocker.code || 'blocked')}</td>
                  <td>${escapeHtml(blocker.message || 'Compilation is blocked.')}</td>
                </tr>
              `).join('')
            )}
          </details>
        ` : ''}

        <details class="workspace-technical-details">
          <summary>System Details</summary>
          <dl class="workspace-definition-grid workspace-definition-grid--compact">
            ${definition('Book Plan schema', plan.schema_version || '—')}
            ${definition('Service message', bookContext.message || '—')}
            ${definition('Completed Book Plans', number(plan.complete_book_count || 0))}
            ${definition('Ready Book Knowledge', readyCount)}
            ${definition('Approved Book Canons', number(scope.approved_current_count || 0))}
            ${definition('Author Canon', authorCanon.exists ? 'Present' : 'Missing')}
            ${definition('Canon Index', labelFor(canonIndex.state || 'unknown'))}
          </dl>
          <div class="workspace-lock-grid">
            ${lockCard('Compilation', compilerReady ? 'Ready' : 'Blocked')}
            ${lockCard('Full Project Context Append', 'Disabled')}
            ${lockCard('Prompt Builder', locks.prompt_builder_called ? 'Called' : 'Not called')}
            ${lockCard('Provider', locks.provider_called ? 'Called' : 'Blocked')}
            ${lockCard('Approved Continuity Writes', locks.approved_continuity_written ? 'Written' : 'Blocked')}
            ${lockCard('Generation Authority', 'Generation Readiness')}
          </div>
        </details>

        <div class="workspace-disabled-note">
          ${escapeHtml(bookKnowledgeAuthorMessage)}
          ${readOnly ? ' Archived projects are read-only.' : ''}
        </div>
      </div>
    `;

    document.getElementById('book-runtime-context-refresh')?.addEventListener(
      'click',
      () => void loadBookRuntimeContextStatus()
    );
    document.getElementById('book-runtime-context-generate')?.addEventListener(
      'click',
      () => void generateBookRuntimeContext()
    );

    if (!state.bookRuntimeContext && !state.bookRuntimeContextLoading) {
      void loadBookRuntimeContextStatus();
    }

    if (!state.authorLibrary && !state.authorLibraryLoading) {
      void ensureAuthorLibrary()
        .then(() => {
          if (state.activeSection === 'book_runtime_context') renderBookRuntimeContext(bootstrap);
        })
        .catch((error) => setLog(`Book Knowledge planning coverage unavailable: ${error.message}`));
    }
  }

  async function loadBookRuntimeContextStatus() {
    if (!projectId || state.bookRuntimeContextLoading) return;

    state.bookRuntimeContextLoading = true;
    state.dashboardBookKnowledgeRefreshNeeded = false;
    if (state.activeSection === 'book_runtime_context') {
      renderBookRuntimeContext(state.bootstrap);
    }

    try {
      const status = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/runtime-context/books/status`
      );
      state.bookRuntimeContext = status;
      state.bookRuntimeContextByBook = {};
      setLog(`Book Knowledge status refreshed. ${status.ready_count || 0} book(s) are ready to update.`);
    } catch (error) {
      state.bookRuntimeContextByBook = {};
      state.bookRuntimeContext = {
        status: 'error',
        compiler_ready: false,
        target_count: 0,
        current_count: 0,
        missing_count: 0,
        outdated_count: 0,
        targets: [],
        blockers: [{
          code: 'status_load_failed',
          message: error.message
        }],
        message: `Unable to load Book Knowledge status: ${error.message}`,
        execution_locks: {
          book_runtime_context_compilation_enabled: false,
          prompt_builder_called: false,
          provider_called: false,
          registry_written: false,
          runtime_written: false,
          draft_persisted: false,
          generation_unlocked: false
        }
      };
      setLog(state.bookRuntimeContext.message);
    } finally {
      state.bookRuntimeContextLoading = false;
      if (state.activeSection === 'book_runtime_context') {
        renderBookRuntimeContext(state.bootstrap);
      } else if (state.activeSection === 'dashboard') {
        const bootstrap = state.bootstrap || {};
        renderDashboard(
          bootstrap.manifest || {},
          bootstrap.budget_plan || {},
          bootstrap.wizard_state || {},
          bootstrap
        );
      }
    }
  }

  async function generateBookRuntimeContext() {
    const status = state.bookRuntimeContext
      || ((state.bootstrap.runtime_context || {}).books || {});

    if (
      status.compiler_ready !== true
      || state.bootstrap.read_only === true
      || state.bookRuntimeContextLoading
    ) {
      setLog(
        "No Book Knowledge is ready to update yet. Complete and approve Canon for This Book and that book's Book Plan first."
      );
      return;
    }

    state.bookRuntimeContextLoading = true;
    renderBookRuntimeContext(state.bootstrap);
    setLog('Updating Book Knowledge for each ready book…');

    try {
      const result = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/runtime-context/books/generate`,
        {
          method: 'POST',
          headers: {
            Accept: 'application/json',
            'Content-Type': 'application/json'
          }
        }
      );
      setLog(
        `Updated Book Knowledge for ${result.generated_count || 0} book(s). Writing generation is available from the Generate menu after project-local readiness passes.`
      );
      state.bookRuntimeContext = await apiFetch(
        `/api/project/${encodeURIComponent(projectId)}/runtime-context/books/status`
      );
      state.bookRuntimeContextByBook = {};
      state.dashboardBookKnowledgeRefreshNeeded = false;
      state.chapterKnowledgePack = null;
    } catch (error) {
      state.bookRuntimeContextByBook = {};
      state.dashboardBookKnowledgeRefreshNeeded = false;
      state.bookRuntimeContext = {
        ...status,
        status: 'error',
        compiler_ready: false,
        message: `Book Knowledge update failed: ${error.message}`
      };
      setLog(state.bookRuntimeContext.message);
    } finally {
      state.bookRuntimeContextLoading = false;
      renderBookRuntimeContext(state.bootstrap);
    }
  }

  async function renderSettings(manifest, context, bootstrap) {
    setHeading('Settings');

    let providerSummary = state.providerWorkspaceSummary;
    try {
      providerSummary = await loadProviderWorkspaceSummary();
    } catch (error) {
      providerSummary = null;
    }
    if (state.activeSection !== 'settings') return;

    const binding = (providerSummary && providerSummary.binding) || null;
    const providerLabel = binding ? boundProviderLabel(providerSummary) : 'Not bound';
    const providerModel = binding ? (binding.model_id || '—') : 'Not bound';

    mainPanel.innerHTML = `
      <div class="workspace-content workspace-settings-author-view">
        <section class="workspace-author-hero">
          <span class="workspace-author-eyebrow">PROJECT SETTINGS</span>
          <h3>${escapeHtml(manifest.project_name || 'Untitled Project')}</h3>
          <p>
            Review the main settings established for this project. Some settings remain locked while Italus
            protects the project’s current Canon and planning structure.
          </p>
        </section>

        <section class="workspace-author-summary-card">
          <div class="workspace-author-metric-list">
            <div><strong>Project Name</strong><span>${escapeHtml(manifest.project_name || 'Untitled Project')}</span></div>
            <div><strong>Genre</strong><span>${escapeHtml(labelFor(manifest.genre || '—'))}</span></div>
            <div><strong>Project Template</strong><span>${escapeHtml(labelFor(manifest.template_id || '—'))}</span></div>
            <div><strong>Books Planned</strong><span>${number(manifest.book_count)}</span></div>
            <div><strong>Chapters per Book</strong><span>${number(manifest.chapters_per_book)}</span></div>
            <div><strong>Target Words per Chapter</strong><span>${number(manifest.target_words_per_chapter)}</span></div>
            <div><strong>Bound AI Provider</strong><span>${escapeHtml(providerLabel)}</span></div>
            <div><strong>Bound AI Model</strong><span>${escapeHtml(providerModel)}</span></div>
          </div>
        </section>

        <section class="workspace-author-summary-card workspace-theme-panel">
          <h4>Themes</h4>
          <p>Choose how Italus Studio looks. The theme changes immediately and does not alter Canon, planning, manuscript data, or generation settings.</p>
          <div class="theme-option-grid" data-theme-options-root aria-label="Italus Studio themes">
            <button type="button" class="theme-option-card" data-theme-option="original" aria-pressed="false">
              <span class="theme-option-preview theme-option-preview--original" aria-hidden="true"></span>
              <span class="theme-option-copy">
                <strong>Original <span class="theme-option-default-badge">Default</span></strong>
                <span>Classic Italus library, dark green panels, gold accents, and leather-desk atmosphere.</span>
              </span>
            </button>
            <button type="button" class="theme-option-card" data-theme-option="sci-fi" aria-pressed="false">
              <span class="theme-option-preview theme-option-preview--sci-fi" aria-hidden="true"></span>
              <span class="theme-option-copy">
                <strong>Sci-Fi</strong>
                <span>Futuristic night studio with cyan and violet controls, deep-space lighting, and a city beyond the desk.</span>
              </span>
            </button>


            <button type="button" class="theme-option-card" data-theme-option="mystery" aria-pressed="false">
              <span class="theme-option-preview theme-option-preview--mystery" aria-hidden="true"></span>
              <span class="theme-option-copy">
                <strong>Mystery</strong>
                <span>Lamplit detective-writer studio with brass and burgundy accents, classic clues, and literary suspense.</span>
              </span>
            </button>

            <button type="button" class="theme-option-card" data-theme-option="fantasy" aria-pressed="false">
              <span class="theme-option-preview theme-option-preview--fantasy" aria-hidden="true"></span>
              <span class="theme-option-copy">
                <strong>Fantasy</strong>
                <span>Enchanted indigo and violet studio with luminous blue, emerald, silver, and magical authoring atmosphere.</span>
              </span>
            </button>
          </div>
          <p class="theme-current-status">
            Current theme: <strong data-theme-current-label>${escapeHtml(window.ItalusTheme ? window.ItalusTheme.THEMES[window.ItalusTheme.getTheme()].label : 'Original')}</strong>.
            <span data-theme-selection-status>Theme preferences are managed by Italus Studio.</span>
          </p>
        </section>

        <div class="workspace-disabled-note">
          Provider/model binding and pricing are managed in Provider Settings. Project-local provider execution capability is available;
          valid credentials, project setup, and Generation Readiness still govern each generation attempt.
        </div>

        <details class="workspace-technical-details">
          <summary>Technical Details</summary>
          <dl class="workspace-definition-list compact">
            ${definition('Project ID', manifest.project_id)}
            ${definition('Engine ID', manifest.engine_id)}
            ${definition('Authoritative Provider ID', binding ? binding.provider_id : '—')}
            ${definition('Authoritative Model ID', binding ? binding.model_id : '—')}
            ${definition('Legacy Manifest AI Provider', manifest.ai_provider || '—')}
            ${definition('Project Code', context.project_code)}
            ${definition('Storage Mode', context.storage_mode)}
            ${definition('Seed Mode', context.seed_mode)}
            ${definition('Runtime Ready', bootstrap && bootstrap.runtime_ready ? 'Yes' : 'No')}
            ${definition('Generation Enabled', bootstrap && bootstrap.generation_enabled ? 'Yes' : 'No')}
            ${definition('Validation Enabled', bootstrap && bootstrap.validation_enabled ? 'Yes' : 'No')}
            ${definition('Exports Enabled', bootstrap && bootstrap.exports_enabled ? 'Yes' : 'No')}
          </dl>
        </details>
      </div>
    `;
    if (window.ItalusTheme && typeof window.ItalusTheme.syncControls === 'function') {
      window.ItalusTheme.syncControls(window.ItalusTheme.getTheme());
    }
  }

  function renderRuntimeStoragePreview(manifest, context, bootstrap) {
    setHeading('Project Storage Status');

    const projectIdValue = (manifest && manifest.project_id) || projectId || '<project_id>';
    const projectNameValue = (manifest && manifest.project_name) || projectIdValue;
    const runtimeStorage = (bootstrap && bootstrap.runtime_storage) || {};
    const storageRoot = runtimeStorage.runtime_root || (context && context.runtime_data_dir) || `data/projects/${projectIdValue}/runtime/`;
    const runtimeStatus = runtimeStorage.status || 'not_initialized';
    const runtimeFiles = Array.isArray(runtimeStorage.files) && runtimeStorage.files.length
      ? runtimeStorage.files
      : [
          { label: 'Books', role: 'author_facing', relative_path: `${storageRoot}books.json`, description: 'Project-local generated book-level manuscript records.', status: 'not_created' },
          { label: 'Chapters', role: 'author_facing', relative_path: `${storageRoot}chapters.json`, description: 'Project-local generated chapter records.', status: 'not_created' },
          { label: 'Scenes', role: 'author_facing', relative_path: `${storageRoot}scenes.json`, description: 'Project-local generated scene text and scene metadata.', status: 'not_created' },
          { label: 'Writing Session', role: 'author_facing', relative_path: `${storageRoot}session_state.json`, description: 'Project-local resumable writing session state.', status: 'not_created' },
          { label: 'Continuity Coverage', role: 'author_facing', relative_path: `${storageRoot}coverage_map.json`, description: 'Project-local continuity and coverage tracking.', status: 'not_created' },
          { label: 'Book State', role: 'internal_continuity', relative_path: `${storageRoot}book_state.json`, description: 'Internal project-local book generation state.', status: 'not_created' },
          { label: 'Chapter Continuity Digests', role: 'internal_continuity', relative_path: `${storageRoot}chapter_continuity_digests.json`, description: 'Internal project-local continuity digests used by later runtime migration stages.', status: 'not_created' }
        ];

    const storageConcepts = [
      {
        label: 'Manuscript Progress',
        description: 'Keeps track of the books, chapters, and scenes created for this project and where the manuscript currently stands.'
      },
      {
        label: 'Resume Your Work',
        description: 'Remembers where you stopped so you can return to the project and continue from the appropriate book, chapter, or writing step.'
      },
      {
        label: 'Story Continuity',
        description: 'Keeps track of important story developments already established in the manuscript so later writing can remain consistent with what came before.'
      }
    ];

    mainPanel.innerHTML = `
      <div class="workspace-content workspace-writing-memory-author-phase-a">
        <section class="workspace-author-hero">
          <h3 class="workspace-author-hero-title">PROJECT STORAGE STATUS</h3>
          <p>
            Review the project-local runtime files Italus uses for writing position, manuscript records,
            continuity, and generation readiness. This diagnostic page reports storage state; it does not
            generate prose or change Canon.
          </p>
        </section>

        <section class="workspace-author-summary-card">
          <div class="workspace-author-metric-list">
            <div><strong>Project</strong><span>${escapeHtml(projectNameValue)}</span></div>
            <div><strong>Memory Status</strong><span>${runtimeStatus === 'initialized' ? 'Ready' : 'Not Ready Yet'}</span></div>
            <div><strong>Writing Availability</strong><span>${bootstrap && bootstrap.generation_enabled ? 'Available' : 'Not Available Yet'}</span></div>
          </div>
        </section>

        <section class="workspace-author-summary-card">
          <h3>What Italus Stores</h3>
          <div class="workspace-writing-memory-concept-grid">
            ${storageConcepts.map((item) => `
              <article class="workspace-writing-memory-concept-card">
                <h4>${escapeHtml(item.label)}</h4>
                <p>${escapeHtml(item.description)}</p>
              </article>
            `).join('')}
          </div>
        </section>

        <details class="workspace-technical-details">
          <summary>Technical Details</summary>
          <dl class="workspace-definition-list">
            ${definition('Project ID', projectIdValue)}
            ${definition('Runtime Folder', storageRoot)}
            ${definition('Runtime Folder Exists', runtimeStorage.runtime_root_exists ? 'Yes' : 'No')}
            ${definition('Runtime File Contract', runtimeStorage.file_contract_version || 'stage9_seven_file_contract')}
            ${definition('Required Runtime Files', runtimeStorage.required_file_count || runtimeFiles.length)}
            ${definition('Current Storage Mode', context && context.storage_mode ? context.storage_mode : 'legacy root data')}
            ${definition('Runtime Storage', runtimeStatus === 'initialized' ? 'Prepared automatically' : 'Not prepared')}
          </dl>
          <div class="workspace-runtime-storage-grid">
            ${runtimeStorageFolderCard(storageRoot, runtimeStorage).map(runtimeStorageStatusCard).concat(runtimeFiles.map(runtimeStorageStatusCard)).join('')}
          </div>
          <div class="workspace-lock-grid">
            ${lockCard('Runtime Containers', runtimeStatus === 'initialized' ? 'Prepared' : 'Not prepared')}
            ${lockCard('Copy Legacy Data', 'Blocked')}
            ${lockCard('Save Generated Scenes', 'Blocked')}
            ${lockCard('Generation Capability', bootstrap && bootstrap.generation_enabled ? 'Available' : (bootstrap && bootstrap.read_only ? 'Read-only' : 'Blocked'))}
          </div>
        </details>
      </div>
    `;
  }

  function runtimeStorageFolderCard(storageRoot, runtimeStorage) {
    return [
      {
        label: 'Runtime Folder',
        role: 'runtime_root',
        relative_path: storageRoot,
        description: 'Project-local home for generated writing state once runtime storage is initialized.',
        status: runtimeStorage && runtimeStorage.runtime_root_exists ? 'present' : 'not_created'
      }
    ];
  }

  function runtimeStorageStatusCard(item) {
    const roleLabel = item.role === 'internal_continuity' ? 'Internal continuity state' : 'Author-facing writing memory';
    const path = item.relative_path || item.path || item.file_name || '';
    return `
      <article class="workspace-runtime-storage-card">
        <header>
          <strong>${escapeHtml(item.label || item.file_name || 'Runtime File')}</strong>
          <span>${escapeHtml(item.status || 'not_created')}</span>
        </header>
        <p>${escapeHtml(item.description || 'Project-local runtime file.')}</p>
        <div class="workspace-runtime-author-value">${escapeHtml(roleLabel)}</div>
        <code>Technical file: ${escapeHtml(path)}</code>
      </article>
    `;
  }


  function authorReviewGenerationOptionFromResult(result) {
    const provider = (result && result.provider) || {};
    const validatorContext = (result && result.validator_context) || {};
    return {
      generation_id: String((result && result.generation_id) || '').trim(),
      recorded_at: '',
      provider_id: String(provider.provider_id || '').trim(),
      model_id: String(provider.model_id || '').trim(),
      book_number: Number(validatorContext.book_number || 0),
      chapter_number: Number(validatorContext.chapter_number || 0),
      chapter_title: String(validatorContext.chapter_title || '').trim()
    };
  }

  function mergeAuthorReviewGenerationOptions(primary, secondary) {
    const seen = new Set();
    return [...(Array.isArray(primary) ? primary : []), ...(Array.isArray(secondary) ? secondary : [])]
      .filter((item) => {
        const generationId = String((item && item.generation_id) || '').trim();
        if (!generationId || seen.has(generationId)) return false;
        seen.add(generationId);
        return true;
      });
  }

  async function refreshAuthorReviewGenerationOptions(options = {}) {
    if (state.authorReviewGenerationOptionsLoading) return;
    state.authorReviewGenerationOptionsLoading = true;
    try {
      const usage = await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/usage/events?limit=100`,
        { cache: 'no-store' }
      );
      const events = Array.isArray(usage.events)
        ? usage.events.slice().reverse().filter((event) => {
            const operationKind = String((event && event.operation_kind) || 'generation');
            const stopReason = String((event && event.provider_stop_reason) || '').toLowerCase();
            const truncated = ['max_tokens', 'max_output_tokens', 'length', 'token_limit'].includes(stopReason);
            const qualityGatePassed = event && event.generation_quality_gate_passed;
            return operationKind === 'generation'
              && (qualityGatePassed !== false || event.candidate_promoted_to_author_review === true)
              && !truncated;
          })
        : [];
      const loaded = events.map((event) => ({
        generation_id: String((event && event.generation_id) || '').trim(),
        recorded_at: String((event && event.recorded_at) || '').trim(),
        provider_id: String((event && event.provider_id) || '').trim(),
        model_id: String((event && event.model_id) || '').trim(),
        book_number: Number((event && event.book_number) || 0),
        chapter_number: Number((event && event.chapter_number) || 0),
        chapter_title: String((event && event.chapter_title) || '').trim()
      }));
      const selected = String(state.authorReviewGenerationId || '');
      const selectedSeed = state.authorReviewGenerationOptions.filter(
        (item) => String((item && item.generation_id) || '') === selected
      );
      state.authorReviewGenerationOptions = mergeAuthorReviewGenerationOptions(
        selectedSeed,
        mergeAuthorReviewGenerationOptions(loaded, state.authorReviewGenerationOptions)
      );
      if (!state.authorReviewGenerationId && state.authorReviewGenerationOptions.length) {
        state.authorReviewGenerationId = state.authorReviewGenerationOptions[0].generation_id;
      }
    } catch (error) {
      if (!state.authorReviewGenerationOptions.length) {
        state.authorReviewError = error.message || String(error);
      } else {
        setLog(`Generation history refresh did not complete: ${error.message || String(error)}`);
      }
    } finally {
      state.authorReviewGenerationOptionsLoading = false;
    }

    if (options.render !== false && state.activeSection === 'validation') {
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
    }
  }

  function preloadAuthorReviewForGeneration(result) {
    const generationId = String((result && result.generation_id) || '').trim();
    if (!generationId) return null;

    state.authorReviewGenerationId = generationId;
    state.authorReviewGenerationOptions = mergeAuthorReviewGenerationOptions(
      [authorReviewGenerationOptionFromResult(result)],
      state.authorReviewGenerationOptions
    );
    state.authorReviewValidation = null;
    state.authorReviewStatus = null;
    state.authorReviewClassification = null;
    state.authorReviewContinuity = null;
    state.authorReviewContinuitySelection = [];
    state.authorReviewVersionHistory = [];
    state.authorReviewSelectedVersionId = '';
    state.authorReviewError = '';
    state.approvedContinuityError = '';
    state.approvedContinuityRefreshResult = null;
    state.authorReviewPreloadGenerationId = generationId;

    const preload = Promise.allSettled([
      loadAuthorReviewGeneration(generationId, { render: false }),
      refreshAuthorReviewGenerationOptions({ render: false })
    ]).then(() => {
      if (state.authorReviewPreloadGenerationId === generationId) {
        state.authorReviewPreloadGenerationId = '';
        state.authorReviewPreloadPromise = null;
      }
      if (state.activeSection === 'validation') {
        paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
      } else if (state.activeSection === 'generation') {
        renderGenerationPanel(state.bootstrap || {}, { refresh: false });
      }
    });

    state.authorReviewPreloadPromise = preload;
    return preload;
  }

  async function renderAuthorReviewPanel(manifest, context, bootstrap) {
    setHeading('Validation & Author Review');

    try {
      await ensureAuthorLibrary(true);
    } catch (error) {
      state.authorReviewError = state.authorReviewError || `Approved Continuity status could not be loaded: ${error.message || String(error)}`;
    }

    if (state.authorReviewLoading) {
      mainPanel.innerHTML = `
        <div class="workspace-content workspace-author-review">
          <p class="placeholder">Loading generated drafts available for author review…</p>
        </div>
      `;
      return;
    }

    if (!state.authorReviewGenerationOptions.length) {
      state.authorReviewLoading = true;
      state.authorReviewError = '';
      mainPanel.innerHTML = `
        <div class="workspace-content workspace-author-review">
          <p class="placeholder">Loading generated drafts available for author review…</p>
        </div>
      `;
      await refreshAuthorReviewGenerationOptions({ render: false });
      state.authorReviewLoading = false;
    }

    if (
      state.authorReviewGenerationId
      && (
        !state.authorReviewValidation
        || !state.authorReviewStatus
        || !state.authorReviewClassification
      )
      && !state.authorReviewError
    ) {
      await loadAuthorReviewGeneration(state.authorReviewGenerationId, { render: false });
    }

    if (state.activeSection !== 'validation') return;
    paintAuthorReviewPanel(manifest, bootstrap);
  }

  async function loadAuthorReviewGeneration(generationId, options = {}) {
    const selected = String(generationId || '').trim();
    if (
      state.authorReviewSemanticRefreshTimer !== null
      && state.authorReviewSemanticRefreshGenerationId !== selected
    ) {
      window.clearTimeout(state.authorReviewSemanticRefreshTimer);
      state.authorReviewSemanticRefreshTimer = null;
      state.authorReviewSemanticRefreshGenerationId = '';
      state.authorReviewSemanticRefreshAttempts = 0;
    }
    state.authorReviewEditorDraft = null;
    if (!selected) {
      state.authorReviewGenerationId = '';
      state.authorReviewValidation = null;
      state.authorReviewStatus = null;
      state.authorReviewClassification = null;
      state.authorReviewContinuity = null;
      state.authorReviewContinuitySelection = [];
      state.authorReviewVersionHistory = [];
      state.authorReviewSelectedVersionId = '';
      state.authorValidationReportDirty = false;
      state.authorReviewError = '';
      state.approvedContinuityError = '';
      state.approvedContinuityRefreshResult = null;
      if (options.render !== false && state.activeSection === 'validation') {
        paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
      }
      return;
    }

    if (state.authorReviewGenerationId !== selected) {
      state.authorReviewSemanticValidationIdempotencyKey = '';
      state.approvedContinuityRefreshResult = null;
    }
    state.authorReviewGenerationId = selected;
    state.authorReviewLoading = true;
    state.authorReviewError = '';
    state.approvedContinuityError = '';
    state.authorReviewContinuitySelection = [];
    state.authorValidationReportDirty = false;
    try {
      const encodedProject = encodeURIComponent(projectId);
      const encodedGeneration = encodeURIComponent(selected);
      const [validation, review, classification, continuity, versions] = await Promise.all([
        apiFetch(
          `/api/provider/projects/${encodedProject}/generation/${encodedGeneration}/validation`,
          { cache: 'no-store' }
        ),
        apiFetch(
          `/api/provider/projects/${encodedProject}/generation/${encodedGeneration}/review`,
          { cache: 'no-store' }
        ),
        apiFetch(
          `/api/provider/projects/${encodedProject}/generation/${encodedGeneration}/provenance-classification`,
          { cache: 'no-store' }
        ),
        apiFetch(
          `/api/provider/projects/${encodedProject}/generation/${encodedGeneration}/approved-continuity`,
          { cache: 'no-store' }
        ),
        apiFetch(
          `/api/provider/projects/${encodedProject}/generation/${encodedGeneration}/review/versions`,
          { cache: 'no-store' }
        )
      ]);
      state.authorReviewValidation = validation;
      state.authorReviewStatus = review;
      state.authorReviewClassification = classification;
      state.authorReviewContinuity = continuity;
      state.authorReviewContinuitySelection = approvedContinuityState.defaultSelection(continuity);
      state.authorReviewVersionHistory = Array.isArray(versions.revisions) ? versions.revisions : [];
      state.authorReviewSelectedVersionId = String(versions.current_version_id || review.current_version_id || '');
    } catch (error) {
      state.authorReviewValidation = null;
      state.authorReviewStatus = null;
      state.authorReviewClassification = null;
      state.authorReviewContinuity = null;
      state.authorReviewContinuitySelection = [];
      state.authorReviewVersionHistory = [];
      state.authorReviewSelectedVersionId = '';
      state.authorReviewError = error.message || String(error);
    } finally {
      state.authorReviewLoading = false;
    }

    if (options.render !== false && state.activeSection === 'validation') {
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
    }
  }

  function authorValidationReportStatus(item) {
    if (((item || {}).details || {}).operationally_unevaluated === true) return 'NOT EVALUATED';
    const status = String((item || {}).status || 'REVIEW').toUpperCase();
    if (status === 'PASS' || status === 'PASS_BY_AUTHOR' || status === 'FAIL') return status;
    return 'REVIEW';
  }

  function authorValidationReportItems(validation) {
    return [...(Array.isArray(validation.checks) ? validation.checks : []), ...(Array.isArray(validation.diagnostic_checks) ? validation.diagnostic_checks : [])];
  }

  function authorValidationReportCategory(item) {
    const ruleId = String(item.rule_id || '');
    if (String(item.rule_type || '') === 'INTEGRITY' || String(item.source_type || '') === 'PROVIDER_PROVENANCE' || ruleId.startsWith('integrity.') || ruleId.startsWith('contract.')) return 'integrity';
    if (String(item.source_type || '') === 'PROSE_RULEBOOK' || ruleId.startsWith('prose.')) return 'writing';
    if (String(item.rule_type || '') === 'CHAPTER_DIRECTION') return 'chapter_direction';
    return 'canon';
  }

  function authorValidationReportGroups(validation) {
    const items = authorValidationReportItems(validation);
    return [
      { id: 'writing', label: 'Writing Rules', description: 'Prose measurements, punctuation limits, and style diagnostics from the saved draft.', items: items.filter((item) => authorValidationReportCategory(item) === 'writing') },
      { id: 'chapter_direction', label: 'Chapter Direction', description: 'Starting state, required advancement, ending condition, unresolved developments, and required beats.', items: items.filter((item) => authorValidationReportCategory(item) === 'chapter_direction') },
      { id: 'canon', label: 'Canon & Narrative Rules', description: 'Chapter restrictions, reveal boundaries, story controls, required execution, and POV.', items: items.filter((item) => authorValidationReportCategory(item) === 'canon') },
      { id: 'integrity', label: 'Technical Validation', description: 'System integrity, provenance, exact-content, and validator-contract checks.', items: items.filter((item) => authorValidationReportCategory(item) === 'integrity') }
    ];
  }

  function authorValidationRuleLabel(item) {
    const labels = {
      'prose.word_count.quantitative': 'Word Count', 'prose.em_dashes.quantitative': 'Em Dashes',
      'prose.semicolons.quantitative': 'Semicolons', 'prose.colons.quantitative': 'Colons',
      'prose.ellipses.quantitative': 'Ellipses', 'prose.ellipses.narrative_justification': 'Ellipsis Narrative Justification',
      'prose.similes.hard_maximum': 'Simile Limit', 'prose.very_short_sentences.review': 'Very Short Sentence Review',
      'chapter.execution.required_event_sequence': 'Required Event Sequence',
      'chapter.execution.required_participants': 'Required Participants',
      'chapter.execution.required_locations': 'Required Locations',
      'chapter.execution.pov_contract': 'POV Contract',
      'chapter.direction.grouped': 'Chapter Direction'
    };
    const ruleId = String(item.rule_id || '');
    if (labels[ruleId]) return labels[ruleId];
    if (ruleId.startsWith('chapter.restriction.')) return 'Chapter Restriction';
    if (ruleId.startsWith('reveal.forbidden_future.')) return 'Reveal Boundary';
    if (ruleId.startsWith('story_control.')) return 'Story Control';
    if (item.rule_type && !['INTEGRITY', 'PROSE_QUANTITATIVE_METRIC'].includes(String(item.rule_type))) return labelFor(item.rule_type);
    return item.name || ruleId || 'Validation requirement';
  }

  function authorValidationPassDetailsMarkup(item) {
    const descriptor = window.ItalusValidationCardDetails?.describePass(item);
    if (!descriptor || !Array.isArray(descriptor.rows) || !descriptor.rows.length) return '';
    const rows = descriptor.rows.map((row) => `
      <div class="workspace-author-review-pass-detail-row">
        <dt>${escapeHtml(row.label || 'Requirement')}</dt>
        <dd>${escapeHtml(row.value || '')}</dd>
      </div>
    `).join('');
    return `<details class="workspace-author-review-pass-details"><summary>${escapeHtml(descriptor.summary || 'What passed')}</summary><dl>${rows}</dl></details>`;
  }

  function authorValidationReviewDetailsMarkup(item) {
    const descriptor = window.ItalusValidationCardDetails?.describeReview(item);
    if (!descriptor) return '';
    const rows = (descriptor.rows || []).map((row) => `
      <div class="workspace-author-review-pass-detail-row">
        <dt>${escapeHtml(row.label || 'Requirement')}</dt>
        <dd>${escapeHtml(row.value || '')}</dd>
      </div>
    `).join('');
    const evidence = Array.isArray(descriptor.evidence) ? descriptor.evidence : [];
    const visibleEvidence = evidence.slice(0, 3);
    return `<details class="workspace-author-review-pass-details workspace-author-review-review-details">
      <summary>${escapeHtml(descriptor.summary || 'What to review')}</summary>
      ${rows ? `<dl>${rows}</dl>` : ''}
      ${visibleEvidence.length ? `<div class="workspace-author-review-evidence-body">${visibleEvidence.map((excerpt) => `<blockquote>${escapeHtml(excerpt)}</blockquote>`).join('')}${evidence.length > visibleEvidence.length ? `<p class="workspace-author-review-evidence-guidance">${escapeHtml(evidence.length - visibleEvidence.length)} additional passage${evidence.length - visibleEvidence.length === 1 ? '' : 's'} appear in the Validation Report.</p>` : ''}</div>` : ''}
    </details>`;
  }

  function authorValidationSourceContext(item) {
    const labels = {
      CHAPTER_PLAN: 'Chapter Plan',
      BOOK_REVEAL_BOUNDARY: 'Book Reveal Boundary',
      STORY_CONTROL: 'Story Control',
      CHAPTER_EXECUTION_CONTRACT: 'Chapter Execution Contract',
      PROSE_RULEBOOK: 'Writing Rulebook'
    };
    const source = labels[String(item.source_type || '')] || '';
    return source ? `<div class="author-source-context"><strong>Applies from:</strong> ${escapeHtml(source)}</div>` : '';
  }

  function authorValidationEvidenceMarkup(item) {
    const details = item.details || {};
    const evidence = Array.isArray(details.evidence) ? details.evidence : [];
    const status = authorValidationReportStatus(item);
    if (!evidence.length) {
      if (status !== 'REVIEW') return '';
      return `<details class="evidence-list review-guidance"><summary>What to review</summary><p class="evidence-notice">Review the saved draft against this requirement. No specific passage was isolated automatically, so this check requires whole-draft author judgment.</p></details>`;
    }
    const relatedOnly = details.evidence_assessment === 'related_passages_only';
    const rows = evidence.map((entry, index) => {
      const start = Number(entry.context_start_offset ?? entry.start_offset);
      const end = Number(entry.context_end_offset ?? entry.end_offset);
      const location = [entry.paragraph_number ? `Paragraph ${entry.paragraph_number}` : '', entry.sentence_number ? `Sentence ${entry.sentence_number}` : '', entry.line_number ? `Line ${entry.line_number}` : ''].filter(Boolean).join(' · ');
      const diagnostic = entry.word_count !== undefined ? `<span>${escapeHtml(entry.word_count)} words${entry.clustered ? ' · clustered' : ''}</span>` : entry.matched_text ? `<span>Match: <code>${escapeHtml(entry.matched_text)}</code></span>` : '';
      return `<li class="evidence-row"><div class="evidence-heading"><strong>${escapeHtml(location || `Evidence ${index + 1}`)}</strong>${diagnostic}</div><blockquote>${escapeHtml(entry.excerpt || '')}</blockquote>${Number.isFinite(start) && Number.isFinite(end) ? `<button type="button" class="locate-evidence" data-start-offset="${start}" data-end-offset="${end}">Locate in Draft</button>` : ''}</li>`;
    }).join('');
    const summary = relatedOnly ? `${evidence.length} related passage${evidence.length === 1 ? '' : 's'} to review` : `${evidence.length} exact text location${evidence.length === 1 ? '' : 's'}`;
    return `<details class="evidence-list" ${status === 'FAIL' ? 'open' : ''}><summary>${escapeHtml(summary)}</summary>${relatedOnly ? `<p class="evidence-notice">${escapeHtml(details.evidence_notice || 'These passages are review aids only. They do not prove the rule passed or failed.')}</p>` : ''}<ol>${rows}</ol></details>`;
  }

  function authorValidationTechnicalDetailsMarkup(item) {
    const status = authorValidationReportStatus(item);
    const code = String(item.code || (status === 'REVIEW' ? 'AUTHOR_REVIEW_REQUIRED' : '—'));
    return `<dl><dt>Rule</dt><dd>${escapeHtml(item.rule_id || '—')}</dd><dt>Source</dt><dd>${escapeHtml(item.source_type || '—')}${item.source_ref ? ` · ${escapeHtml(item.source_ref)}` : ''}</dd><dt>Evaluation</dt><dd>${escapeHtml(item.evaluation_mode || '—')}</dd><dt>Code</dt><dd>${escapeHtml(code)}</dd></dl>`;
  }

  function authorValidationCheckMarkup(item, options = {}) {
    const details = item.details || {};
    const measurement = details.measurement;
    const threshold = details.threshold;
    const status = authorValidationReportStatus(item);
    const metricSummary = measurement !== undefined && threshold !== undefined ? `<div class="metric"><strong>Measured:</strong> ${escapeHtml(measurement)} · <strong>Required:</strong> ${escapeHtml(String(details.operator || 'threshold').replace(/_/g, ' '))} ${escapeHtml(threshold)}${details.required_reduction ? ` · <strong>Change needed:</strong> reduce by at least ${escapeHtml(details.required_reduction)}` : ''}</div>` : '';
    const resolution = item.resolution || {};
    const authorContext = options.technical === true ? '' : authorValidationSourceContext(item);
    const technicalDetails = options.technical === true ? authorValidationTechnicalDetailsMarkup(item) : '';
    const entity = String(details.rule_entity || '').trim();
    const governingRule = String(details.governing_rule || '').trim();
    const authorAction = String(details.author_action || '').trim();
    const reconciliationGuidance = options.technical === true ? '' : [
      entity ? `<p><strong>Entity:</strong> ${escapeHtml(entity)}</p>` : '',
      governingRule ? `<p><strong>Governing rule:</strong> ${escapeHtml(governingRule)}</p>` : '',
      authorAction ? `<p><strong>What to do:</strong> ${escapeHtml(authorAction)}</p>` : ''
    ].join('');
    return `<article class="validation-check ${status.toLowerCase()}"><div class="check-heading"><strong>${escapeHtml(authorValidationRuleLabel(item))}</strong><span>${escapeHtml(status)}</span></div><p>${escapeHtml(item.message || item.instruction || 'No validation message was provided.')}</p>${metricSummary}${reconciliationGuidance}${item.instruction && item.instruction !== item.message && !authorAction ? `<p><strong>Author action:</strong> ${escapeHtml(item.instruction)}</p>` : ''}${authorContext}${resolution.author_note ? `<p class="resolution-note"><strong>Author resolution:</strong> ${escapeHtml(resolution.author_note)}</p>` : ''}${authorValidationEvidenceMarkup(item)}${technicalDetails}</article>`;
  }

  function authorValidationStatusBlock(label, status, items, options = {}) {
    const emptyMessage = status === 'FAIL' ? 'No detected failures.' : status === 'REVIEW' ? 'No rules require author review.' : 'No passed rules are available in this group.';
    const cards = items.length ? items.map((item) => authorValidationCheckMarkup(item, options)).join('') : `<div class="empty ${status.toLowerCase()}">${emptyMessage}</div>`;
    return `<div class="status-block ${status.toLowerCase()}"><h3>${escapeHtml(label)} <span>${items.length}</span></h3>${cards}</div>`;
  }

  function authorValidationGroupCounts(group) {
    const failed = group.items.filter((item) => authorValidationReportStatus(item) === 'FAIL').length;
    const review = group.items.filter((item) => authorValidationReportStatus(item) === 'REVIEW').length;
    const passed = group.items.filter((item) => authorValidationReportStatus(item) === 'PASS').length;
    const notEvaluated = group.items.filter((item) => authorValidationReportStatus(item) === 'NOT EVALUATED').length;
    return { failed, review, passed, notEvaluated };
  }

  function authorValidationGroupMarkup(group) {
    const failed = group.items.filter((item) => authorValidationReportStatus(item) === 'FAIL');
    const review = group.items.filter((item) => authorValidationReportStatus(item) === 'REVIEW');
    const notEvaluated = group.items.filter((item) => authorValidationReportStatus(item) === 'NOT EVALUATED');
    const passed = group.items.filter((item) => authorValidationReportStatus(item) === 'PASS');
    const counts = authorValidationGroupCounts(group);
    const statusSummary = `<div class="group-status-summary"><span class="is-fail">${counts.failed} failure${counts.failed === 1 ? '' : 's'}</span><span class="is-review">${counts.review} review</span><span class="is-review">${counts.notEvaluated} not evaluated</span><span class="is-pass">${counts.passed} passed</span></div>`;
    const body = authorValidationStatusBlock('Detected Failures', 'FAIL', failed) + authorValidationStatusBlock('Not Evaluated — Operational Recovery Required', 'NOT EVALUATED', notEvaluated) + authorValidationStatusBlock('Author Review Required', 'REVIEW', review) + `<details class="passed-rules"><summary>Passed Rules <span>${passed.length}</span></summary>${passed.length ? passed.map((item) => authorValidationCheckMarkup(item)).join('') : '<div class="empty pass">No passed rules are available in this group.</div>'}</details>`;
    return `<section class="report-group"><header class="group-heading"><div><h2>${escapeHtml(group.label)}</h2><p>${escapeHtml(group.description)}</p>${statusSummary}</div><span class="count">${group.items.length} checks total</span></header>${body}</section>`;
  }

  function authorValidationTechnicalGroupMarkup(group, validation, context) {
    const failed = group.items.filter((item) => authorValidationReportStatus(item) === 'FAIL');
    const review = group.items.filter((item) => authorValidationReportStatus(item) === 'REVIEW');
    const passed = group.items.filter((item) => authorValidationReportStatus(item) === 'PASS');
    const needsAttention = failed.length > 0 || review.length > 0;
    const summary = needsAttention
      ? `${failed.length + review.length} system check${failed.length + review.length === 1 ? '' : 's'} need attention`
      : `${passed.length}/${group.items.length} system checks passed`;
    const identity = `<div class="technical-identity"><div><strong>Generation</strong>${escapeHtml(validation.generation_id || '—')}</div><div><strong>Saved version</strong>${escapeHtml(context.current_content_version_id || '—')}</div><div><strong>Content SHA-256</strong>${escapeHtml(context.candidate_content_sha256 || '—')}</div></div>`;
    const body = authorValidationStatusBlock('Detected Failures', 'FAIL', failed, { technical: true }) + authorValidationStatusBlock('Author Review Required', 'REVIEW', review, { technical: true }) + `<details class="passed-rules"><summary>Passed System Checks <span>${passed.length}</span></summary>${passed.length ? passed.map((item) => authorValidationCheckMarkup(item, { technical: true })).join('') : '<div class="empty pass">No passed system checks are available.</div>'}</details>`;
    return `<details class="technical-validation" ${needsAttention ? 'open' : ''}><summary><span>Technical Validation</span><strong>${escapeHtml(summary)}</strong></summary><div class="technical-validation-body"><p>These checks protect provider receipts, provenance, exact-content identity, and validator lineage. They are system safeguards, not writing decisions. No author action is required when they pass.</p>${identity}${body}</div></details>`;
  }

  function authorValidationReportIsOpen() { return Boolean(authorValidationReportWindow && !authorValidationReportWindow.closed); }

  function syncAuthorValidationReportButton() {
    const button = document.getElementById('author-validation-report-popout');
    if (!button) return;
    const open = authorValidationReportIsOpen();
    button.textContent = open ? 'Bring Report to Front' : 'Open Validation Report';
    button.setAttribute('aria-label', open ? 'Bring the open validation report window to the front' : 'Open validation report in a separate window');
  }

  function stopAuthorValidationReportMonitor() {
    if (authorValidationReportMonitor !== null) { window.clearInterval(authorValidationReportMonitor); authorValidationReportMonitor = null; }
  }

  function startAuthorValidationReportMonitor() {
    stopAuthorValidationReportMonitor();
    authorValidationReportMonitor = window.setInterval(() => {
      if (authorValidationReportIsOpen()) return;
      authorValidationReportWindow = null;
      stopAuthorValidationReportMonitor();
      syncAuthorValidationReportButton();
    }, 400);
  }

  function renderAuthorValidationReport() {
    if (!authorValidationReportIsOpen()) { syncAuthorValidationReportButton(); return; }
    const validation = state.authorReviewValidation || {};
    const context = validation.validator_context || {};
    const groups = authorValidationReportGroups(validation);
    const authorGroups = groups.filter((group) => group.id !== 'integrity');
    const technicalGroup = groups.find((group) => group.id === 'integrity') || { id: 'integrity', label: 'Technical Validation', items: [] };
    const authorItems = authorGroups.flatMap((group) => group.items);
    const failed = authorItems.filter((item) => authorValidationReportStatus(item) === 'FAIL').length;
    const reviewRequired = authorItems.filter((item) => authorValidationReportStatus(item) === 'REVIEW').length;
    const notEvaluated = authorItems.filter((item) => authorValidationReportStatus(item) === 'NOT EVALUATED').length;
    const passed = authorItems.filter((item) => authorValidationReportStatus(item) === 'PASS').length;
    const generatedAt = new Date().toLocaleString();
    const groupMarkup = authorGroups.map(authorValidationGroupMarkup).join('') + authorValidationTechnicalGroupMarkup(technicalGroup, validation, context);
    const activeTheme = ['original', 'sci-fi', 'mystery', 'fantasy'].includes(document.documentElement.dataset.theme) ? document.documentElement.dataset.theme : 'original';
    const reportChapter = chapterMetadata(context.book_number, context.chapter_number);
    const reportDecorator = reportChapter.title ? chapterDecoratorGlyph(reportChapter.decorator) : '';
    const report = authorValidationReportWindow.document;
    report.open();
    report.write(`<!doctype html><html lang="en" data-theme="${escapeHtml(activeTheme)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Italus Validation Report</title><style>
      :root { color-scheme: dark; --report-bg: #07120d; --report-panel: rgba(12,34,23,.96); --report-panel-soft: rgba(20,52,35,.88); --report-border: rgba(214,163,74,.38); --report-accent: #d8ad5d; --report-text: #f1e6d2; --report-muted: #c8b99e; --report-input: rgba(3,15,10,.72); font-family: Georgia,"Times New Roman",serif; }
      html[data-theme="sci-fi"] { --report-bg:#010611; --report-panel:rgba(4,15,34,.96); --report-panel-soft:rgba(7,24,48,.90); --report-border:rgba(70,217,255,.38); --report-accent:#46d9ff; --report-text:#dcefff; --report-muted:#9db5ca; --report-input:rgba(1,8,25,.82); font-family:Inter,"Segoe UI",Arial,sans-serif; }
      html[data-theme="mystery"] { --report-bg:#120d0b; --report-panel:rgba(24,16,13,.97); --report-panel-soft:rgba(35,22,17,.90); --report-border:rgba(201,161,93,.38); --report-accent:#c9a15d; --report-text:#efe5d4; --report-muted:#c8b8a1; --report-input:rgba(14,9,7,.84); }
      html[data-theme="fantasy"] { --report-bg:#070b1d; --report-panel:rgba(10,14,40,.97); --report-panel-soft:rgba(17,23,58,.90); --report-border:rgba(157,107,255,.40); --report-accent:#9d6bff; --report-text:#e7f0ff; --report-muted:#a9b7d0; --report-input:rgba(5,8,29,.84); font-family:Inter,"Segoe UI",Arial,sans-serif; }
      *{box-sizing:border-box} body{margin:0;min-height:100vh;background:radial-gradient(circle at 88% 5%,color-mix(in srgb,var(--report-accent) 12%,transparent),transparent 34%),var(--report-bg);color:var(--report-text)} main{max-width:1120px;margin:0 auto;padding:26px} h1,h2,h3,p{margin-top:0} h1{color:var(--report-accent);font-size:1.65rem;margin-bottom:6px} h2{color:var(--report-accent);font-size:1.18rem;margin-bottom:4px} h3{display:flex;justify-content:space-between;align-items:center;margin:18px 0 9px;font-size:.94rem;text-transform:uppercase;letter-spacing:.05em}
      .chapter-report-identity{display:grid;justify-items:center;gap:7px;margin:18px 0;padding:14px;border-block:1px solid var(--report-border);text-align:center}.chapter-report-identity strong{color:var(--report-accent);font-size:.78rem;letter-spacing:.18em}.chapter-report-identity i{color:var(--report-accent);font-style:normal}.chapter-report-identity span{font-size:1.3rem;font-weight:700}
      h3 span,.count,.passed-rules summary span{min-width:28px;text-align:center;border:1px solid var(--report-border);border-radius:999px;padding:3px 8px;color:var(--report-accent);background:var(--report-input)} .subtitle,.group-heading p,.footer{color:var(--report-muted)} .summary{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:18px 0}.summary>div{background:var(--report-panel);border:1px solid var(--report-border);border-radius:10px;padding:11px 13px;overflow-wrap:anywhere}.summary strong{display:block;color:var(--report-accent);font-size:.73rem;text-transform:uppercase;letter-spacing:.05em;margin-bottom:3px}.result-summary{grid-template-columns:repeat(3,minmax(0,1fr))}.result-summary>div{text-align:center;font-size:1.45rem;font-weight:800}.result-summary span{display:block;font-size:.73rem;font-weight:700;text-transform:uppercase;letter-spacing:.05em;margin-top:3px}.result-summary .failed{border-color:#dc5d5d;color:#ffb4b4}.result-summary .review{border-color:#d99b2b;color:#ffd27a}.result-summary .passed{border-color:#2f9f72;color:#9be7bf}
      .notice{padding:12px 14px;border-radius:9px;margin:16px 0;line-height:1.45}.attention{background:rgba(120,53,15,.64);border:1px solid #d99b2b;color:#fff0c2}.ready{background:rgba(6,78,59,.66);border:1px solid #2f9f72;color:#d1fae5}.report-group{margin-top:28px}.group-heading{display:flex;justify-content:space-between;align-items:flex-start;gap:20px;border-bottom:1px solid var(--report-border);padding-bottom:10px;margin-bottom:12px}.group-heading p{margin-bottom:0;font-size:.9rem}.count{white-space:nowrap}.group-status-summary{display:flex;flex-wrap:wrap;gap:7px;margin-top:9px}.group-status-summary span{border:1px solid var(--report-border);border-radius:999px;padding:4px 8px;font-size:.76rem;font-weight:700}.group-status-summary .is-fail{border-color:#dc5d5d;color:#ffb4b4}.group-status-summary .is-review{border-color:#d99b2b;color:#ffd27a}.group-status-summary .is-pass{border-color:#2f9f72;color:#9be7bf}.validation-check{background:var(--report-panel);border:1px solid var(--report-border);border-left-width:5px;border-radius:10px;padding:15px;margin:10px 0;box-shadow:0 12px 28px rgba(0,0,0,.18)}.validation-check.fail{border-left-color:#ef4444}.validation-check.review{border-left-color:#f59e0b}.validation-check.pass{border-left-color:#10b981}
      .check-heading,.evidence-heading{display:flex;gap:12px;justify-content:space-between;align-items:flex-start}.check-heading>span{font-size:.73rem;font-weight:800;letter-spacing:.05em}.validation-check.fail .check-heading>span{color:#fca5a5}.validation-check.review .check-heading>span{color:#fbbf24}.validation-check.pass .check-heading>span{color:#86efac}.validation-check p{margin:10px 0;line-height:1.5}.metric,.resolution-note,.evidence-notice,.author-source-context{background:var(--report-input);border-radius:7px;padding:9px 11px}.author-source-context{margin-top:10px;color:var(--report-muted);font-size:.84rem}.author-source-context strong{color:var(--report-text)}dl{display:grid;grid-template-columns:92px 1fr;gap:4px 10px;margin-bottom:0;font-size:.8rem}dt{color:var(--report-muted)}dd{margin:0;overflow-wrap:anywhere}.evidence-list,.passed-rules{margin-top:12px}.evidence-list>summary,.passed-rules>summary{cursor:pointer;color:var(--report-accent);font-weight:700}.evidence-list ol{padding-left:26px}.evidence-row{padding:10px 0;border-bottom:1px solid var(--report-border)}.evidence-heading{color:var(--report-muted);font-size:.8rem}blockquote{margin:8px 0;padding:10px 12px;border-left:3px solid var(--report-accent);background:var(--report-input);line-height:1.5;white-space:pre-wrap}code{color:var(--report-accent)}button.locate-evidence{border:1px solid var(--report-border);border-radius:7px;background:var(--report-panel-soft);color:var(--report-text);padding:7px 10px;cursor:pointer}button.locate-evidence:hover,button.locate-evidence:focus-visible{border-color:var(--report-accent);color:var(--report-accent);outline:none}.empty{padding:10px 12px;border:1px solid var(--report-border);border-radius:8px;color:var(--report-muted);background:var(--report-input)}.passed-rules{padding-top:6px}.technical-validation{margin-top:30px;border:1px solid var(--report-border);border-radius:10px;background:var(--report-panel-soft)}.technical-validation>summary{display:flex;justify-content:space-between;gap:16px;cursor:pointer;padding:14px 16px;color:var(--report-accent);font-weight:700}.technical-validation>summary strong{color:var(--report-muted);font-size:.86rem}.technical-validation-body{padding:0 16px 16px}.technical-validation-body>p{color:var(--report-muted);line-height:1.5}.technical-identity{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px;margin:12px 0}.technical-identity>div{background:var(--report-input);border-radius:7px;padding:9px 11px;overflow-wrap:anywhere;font-size:.8rem}.technical-identity strong{display:block;color:var(--report-muted);font-size:.72rem;text-transform:uppercase;margin-bottom:3px}.footer{margin-top:28px;font-size:.82rem}@media(max-width:680px){main{padding:16px}.result-summary{grid-template-columns:1fr}.group-heading,.check-heading,.technical-validation>summary{display:block}.count{display:inline-block;margin-top:8px}dl{grid-template-columns:1fr}}
    </style></head><body><main><h1>Italus Validation Report</h1><p class="subtitle">Keep this themed report open on a second screen while editing the saved draft in the main workspace.</p>
      ${context.chapter_number ? `<div class="chapter-report-identity"><strong>CHAPTER ${escapeHtml(context.chapter_number)}</strong>${reportDecorator ? `<i>${escapeHtml(reportDecorator)}</i>` : ''}${reportChapter.title ? `<span>${escapeHtml(reportChapter.title)}</span>` : ''}</div>` : ''}
      ${state.authorValidationReportDirty ? '<div class="notice attention"><strong>Unsaved editor changes:</strong> this report still describes the last saved version. Click Save &amp; Revalidate to refresh it.</div>' : notEvaluated ? `<div class="notice attention"><strong>${notEvaluated} rule${notEvaluated === 1 ? ' was' : 's were'} not evaluated.</strong> Local semantic recovery did not complete coverage. These are operational gaps, not author judgments; acceptance remains blocked.</div>` : failed || reviewRequired ? '<div class="notice attention"><strong>The saved draft is not acceptance-ready.</strong> Correct detected failures and review every unresolved canon or narrative requirement.</div>' : '<div class="notice ready"><strong>All required checks passed.</strong> The saved draft is acceptance-ready.</div>'}
      <div class="summary result-summary"><div class="failed">${failed}<span>Detected Failures</span></div><div class="review">${notEvaluated}<span>Not Evaluated</span></div><div class="review">${reviewRequired}<span>Author Review</span></div><div class="passed">${passed}<span>Passed Author Rules</span></div></div><div class="summary"><div><strong>Position</strong>${context.book_number && context.chapter_number ? escapeHtml(chapterCompactText(context.book_number, context.chapter_number)) : '—'}</div><div><strong>Validation state</strong>${escapeHtml(labelFor(validation.validation_state || '—'))}</div><div><strong>Acceptance ready</strong>${validation.acceptable_for_author_acceptance === true ? 'Yes' : 'No'}</div></div>${groupMarkup}<p class="footer">Updated ${escapeHtml(generatedAt)}. Exact excerpts identify deterministic findings. Related canon passages are review aids, not automatic verdicts. Technical lineage checks are available in the collapsed Technical Validation section and do not require author action when they pass. This read-only report refreshes after Save &amp; Revalidate or narrative-rule resolution.</p></main><script>document.querySelectorAll('.locate-evidence').forEach(function(button){button.addEventListener('click',function(){if(!window.opener)return;window.opener.postMessage({type:'italus:validation-report-locate',start_offset:Number(button.dataset.startOffset),end_offset:Number(button.dataset.endOffset)},window.location.origin);});});</script></body></html>`);
    report.close();
    syncAuthorValidationReportButton();
  }

  function openAuthorValidationReport() {
    const generation = String(state.authorReviewGenerationId || 'candidate').replace(/[^a-zA-Z0-9_-]/g, '_');
    if (!authorValidationReportIsOpen()) authorValidationReportWindow = window.open('', `italus_validation_${generation}`, 'popup=yes,width=1040,height=900,resizable=yes,scrollbars=yes');
    if (!authorValidationReportWindow) { setLog('Validation report pop-out was blocked by the browser. Allow pop-ups for Italus and try again.'); syncAuthorValidationReportButton(); return; }
    renderAuthorValidationReport(); authorValidationReportWindow.focus(); startAuthorValidationReportMonitor(); syncAuthorValidationReportButton();
  }

  function paintAuthorReviewPanel(manifest, bootstrap) {
    const options = state.authorReviewGenerationOptions || [];
    const validation = state.authorReviewValidation || {};
    const review = state.authorReviewStatus || {};
    const classification = state.authorReviewClassification || {};
    const continuity = state.authorReviewContinuity || {};
    const selected = String(state.authorReviewGenerationId || '');
    const candidate = validation.candidate || {};
    const validatorContext = validation.validator_context || {};
    const checks = Array.isArray(validation.checks) ? validation.checks : [];
    const editorialObservations = Array.isArray(validation.editorial_observations)
      ? validation.editorial_observations
      : [];
    const blockers = Array.isArray(validation.blockers) ? validation.blockers : [];
    const manualRules = Array.isArray(validation.manual_resolution_required)
      ? validation.manual_resolution_required
      : [];
    const semanticEscalationRules = checks.filter((item) => {
      const mode = String(item.evaluation_mode || '').toUpperCase();
      const status = String(item.status || '').toUpperCase();
      return ['MANUAL', 'SEMANTIC'].includes(mode) && !['PASS', 'PASS_BY_AUTHOR'].includes(status);
    });
    const semanticExecution = validation.semantic_validation_execution || {};
    const localSemanticModel = validation.local_semantic_model || {};
    const semanticExecutionStatus = String(semanticExecution.status || 'not_started');
    const semanticPending = semanticExecutionStatus === 'provider_call_pending';
    const selectedGeneration = String(state.authorReviewGenerationId || '').trim();
    if (semanticPending && selectedGeneration) {
      if (
        state.authorReviewSemanticRefreshTimer === null
        && state.authorReviewSemanticRefreshAttempts < 480
      ) {
        state.authorReviewSemanticRefreshGenerationId = selectedGeneration;
        state.authorReviewSemanticRefreshAttempts += 1;
        state.authorReviewSemanticRefreshTimer = window.setTimeout(() => {
          state.authorReviewSemanticRefreshTimer = null;
          if (
            state.activeSection === 'validation'
            && state.authorReviewGenerationId === selectedGeneration
            && state.authorReviewSemanticRefreshGenerationId === selectedGeneration
          ) {
            void loadAuthorReviewGeneration(selectedGeneration);
          }
        }, 2500);
      }
    } else if (state.authorReviewSemanticRefreshTimer !== null) {
      window.clearTimeout(state.authorReviewSemanticRefreshTimer);
      state.authorReviewSemanticRefreshTimer = null;
      state.authorReviewSemanticRefreshGenerationId = '';
      state.authorReviewSemanticRefreshAttempts = 0;
    } else if (!semanticPending) {
      state.authorReviewSemanticRefreshGenerationId = '';
      state.authorReviewSemanticRefreshAttempts = 0;
    }
    const semanticFailure = semanticExecution.failure || {};
    const localReadiness = localSemanticModel.startup_readiness || {};
    const localSemanticStatusMarkup = localSemanticModel.configured === false
      ? `<div class="workspace-author-review-boundary"><strong>Local semantic validation unavailable:</strong> Configure ${escapeHtml('ITALUS_SEMANTIC_VALIDATION_MODEL')} with an installed Ollama model. Narrative cards remain UNKNOWN until local validation or an optional paid escalation completes. <button type="button" data-open-engine>Open Engine</button></div>`
      : localReadiness.checked === true && localReadiness.ready !== true
        ? `<div class="workspace-author-review-boundary"><strong>Local semantic validator not ready:</strong> ${escapeHtml(localReadiness.reason || 'Ollama model readiness check failed')}. Narrative cards remain UNKNOWN until the service and configured model are ready. <button type="button" data-open-engine>Open Engine</button></div>`
        : localReadiness.ready === true
          ? '<div class="workspace-author-review-boundary"><strong>Local semantic validator ready:</strong> The configured local validator is installed and responded to the startup health check.</div>'
          : '';
    const semanticStatusMarkup = semanticPending
      ? '<div class="workspace-author-review-boundary"><strong>Semantic validation in progress:</strong> The provider request is pending. Keep this draft unchanged; results will appear in Validation Results when complete.</div>'
      : ['failed', 'reconciliation_required'].includes(semanticExecutionStatus)
        ? `<div class="workspace-author-review-boundary"><strong>Semantic validation did not complete:</strong> ${escapeHtml(semanticFailure.message || semanticExecutionStatus)} ${semanticExecutionStatus === 'reconciliation_required' ? 'Reconciliation is required before retrying.' : ''}</div>`
        : '';
    const reviewable = validation.reviewable === true;
    const acceptanceReady = validation.acceptable_for_author_acceptance === true;
    const terminal = review.terminal === true;
    const readOnly = bootstrap && bootstrap.read_only === true;
    const libraryChapters = ((((state.authorLibrary || {}).universal || {}).chapters || {}).items || []);
    const lockedChapter = libraryChapters.find((chapter) =>
      Number(chapter.book_number || 0) === Number(validatorContext.book_number || 0)
      && Number(chapter.chapter_number || 0) === Number(validatorContext.chapter_number || 0)
    ) || {};
    const continuityLocked = lockedChapter.continuity_locked === true;
    const upstreamCorrectionLocked = lockedChapter.upstream_correction_locked === true;
    const upstreamCorrection = lockedChapter.upstream_correction || {};
    const authorReviewReadOnly = readOnly || continuityLocked || upstreamCorrectionLocked;
    const busy = (
      state.authorReviewLoading
      || state.authorReviewSaving
      || state.authorReviewResolutionSaving
      || state.authorReviewSemanticValidationRunning
      || state.approvedContinuitySaving
      || state.generationInteractionPending
      || state.generationExecuting
    );
    const reviewState = String(review.review_state || (
      selected ? 'loading' : 'no_candidate_selected'
    ));
    const rejected = terminal && reviewState === 'rejected';
    const persistedCurrentContent = String(
      review.current_content != null ? review.current_content : (candidate.text || '')
    );
    const versionHistory = Array.isArray(state.authorReviewVersionHistory)
      ? state.authorReviewVersionHistory : [];
    const currentVersionFromHistory = versionHistory.find((item) => item.is_current === true) || null;
    const selectedVersionId = String(
      state.authorReviewSelectedVersionId
      || (currentVersionFromHistory || {}).version_id
      || review.current_version_id
      || ''
    );
    const selectedRevision = versionHistory.find((item) => String(item.version_id || '') === selectedVersionId)
      || currentVersionFromHistory;
    const viewingHistoricalRevision = Boolean(selectedRevision && selectedRevision.is_current !== true);
    const currentContent = viewingHistoricalRevision
      ? String(selectedRevision.content || '')
      : state.authorReviewEditorDraft !== null
      ? String(state.authorReviewEditorDraft)
      : persistedCurrentContent;
    const versionState = window.ItalusValidationVersionState;
    // A terminal acceptance is an immutable same-content child of the exact
    // validated revision. The lineage helper verifies that relationship rather
    // than incorrectly requiring parent and child version IDs to be identical.
    const staleValidation = Boolean(selected) && (
      !versionState
      || versionState.isStale({ selectedGenerationId: selected, review, validation })
    );
    const localRevalidationRunning = state.authorReviewSaving && state.authorReviewPendingAction === 'edit';
    const activeProgress = state.authorReviewLocalProgress && state.authorReviewLocalProgress.progress
      ? state.authorReviewLocalProgress.progress : {};
    const progressPhase = String(activeProgress.phase || 'saving_draft').replaceAll('_', ' ');
    const progressCurrent = Number(activeProgress.phase_index || 0);
    const progressTotal = Math.max(Number(activeProgress.phase_total || 8), 1);
    const progressBatchCurrent = Math.max(Number(activeProgress.batch_current || 0), 0);
    const progressBatchTotal = Math.max(Number(activeProgress.batch_total || 0), 0);
    const progressComplete = String(activeProgress.phase || '').toLowerCase() === 'complete';
    const phaseProgress = progressBatchTotal > 0
      ? (Math.max(progressCurrent - 1, 0) + Math.min(progressBatchCurrent / progressBatchTotal, 1)) / progressTotal
      : progressCurrent / progressTotal;
    const progressPercent = progressComplete ? 100
      : Math.max(4, Math.min(96, Math.round(phaseProgress * 100)));
    const currentCards = Array.isArray(activeProgress.current_card_titles) ? activeProgress.current_card_titles : [];
    const progressMessage = String(activeProgress.author_message || 'The local validator is preparing the newly saved text.');
    const localRevalidationMarkup = localRevalidationRunning
      ? `<div class="workspace-local-validation-progress" role="status" aria-live="polite">
          <span class="workspace-local-validation-spinner" aria-hidden="true"></span>
          <span class="workspace-local-validation-copy"><strong>Local validation in progress · ${escapeHtml(labelFor(progressPhase))}</strong>
            ${escapeHtml(progressMessage)}
            ${currentCards.length ? `<small>Current check: ${escapeHtml(currentCards.join(', '))}</small>` : ''}
            <span class="workspace-local-validation-meter" aria-hidden="true"><span style="width:${progressPercent}%"></span></span>
            <small>The current cards remain visible until Italus commits the exact-content receipt.</small>
          </span>
        </div>`
      : '';
    const localOutcome = state.authorReviewLocalOutcome && typeof state.authorReviewLocalOutcome === 'object'
      ? state.authorReviewLocalOutcome : {};
    const localOutcomeStatus = String(localOutcome.status || '').toLowerCase();
    const localUnavailableMarkup = !localRevalidationRunning && localOutcomeStatus === 'unavailable'
      ? `<div class="workspace-local-validation-progress workspace-author-review-boundary" role="alert" aria-live="assertive">
          <span class="workspace-local-validation-copy"><strong>The internal AI engine is not running.</strong>
            Open <strong>Settings &rarr; Engine</strong>. Restart the local AI engine, then try Save &amp; Revalidate again.
            No semantic cards were updated, and no billable provider call was made.
            <button type="button" data-open-engine>Open Engine</button>
          </span>
        </div>`
      : '';
    const providerProgress = (state.authorReviewGenerationProgress || {}).progress || {};
    const providerPhaseIndex = Math.max(Number(providerProgress.phase_index || 1), 1);
    const providerPhaseTotal = Math.max(Number(providerProgress.phase_total || 6), 1);
    const providerPassCurrent = Math.max(Number(providerProgress.pass_current || 0), 0);
    const providerPassTotal = Math.max(Number(providerProgress.pass_total || 0), 0);
    const providerPercent = Math.max(4, Math.min(100, Number(
      (state.authorReviewGenerationProgress || {}).overall_percent
      || Math.round(((providerPhaseIndex - 1) + (providerPassTotal ? providerPassCurrent / providerPassTotal : 0.35)) / providerPhaseTotal * 100)
    )));
    const providerGenerationProgressMarkup = state.generationExecuting && state.generationRequestKind === 'replacement'
      ? `<div class="workspace-local-validation-progress workspace-provider-progress workspace-provider-generation-progress" role="status" aria-live="polite">
          <span class="workspace-local-validation-spinner" aria-hidden="true"></span>
          <span class="workspace-local-validation-copy"><strong>Replacement draft generation in progress · ${escapeHtml(providerProgressPhaseLabel(providerProgress.phase))}</strong>
            ${escapeHtml(String(providerProgress.author_message || 'Italus is preparing the provider workflow.'))}
            <span class="workspace-local-validation-meter" aria-hidden="true"><span style="width:${providerPercent}%"></span></span>
            <small>The rejected draft and current cards remain visible until both provider passes and validation complete.</small>
          </span>
        </div>`
      : '';
    const escalationProgress = (state.authorReviewEscalationProgress || {}).progress || {};
    const escalationPhaseIndex = Math.max(Number(escalationProgress.phase_index || 1), 1);
    const escalationPhaseTotal = Math.max(Number(escalationProgress.phase_total || 4), 1);
    const escalationBatchCurrent = Math.max(Number(escalationProgress.batch_current || 0), 0);
    const escalationBatchTotal = Math.max(Number(escalationProgress.batch_total || 0), 0);
    const escalationPercent = Math.max(4, Math.min(98, Math.round(
      ((escalationPhaseIndex - 1) + (escalationBatchTotal ? escalationBatchCurrent / escalationBatchTotal : 0.35))
      / escalationPhaseTotal * 100
    )));
    const providerEscalationProgressMarkup = state.authorReviewSemanticValidationRunning
      ? `<div class="workspace-local-validation-progress workspace-provider-progress workspace-provider-escalation-progress" role="status" aria-live="polite">
          <span class="workspace-local-validation-spinner" aria-hidden="true"></span>
          <span class="workspace-local-validation-copy"><strong>Provider escalation in progress · ${escapeHtml(providerProgressPhaseLabel(escalationProgress.phase))}</strong>
            ${escapeHtml(String(escalationProgress.author_message || 'Italus is preparing the bounded billable validation audit.'))}
            <span class="workspace-local-validation-meter" aria-hidden="true"><span style="width:${escalationPercent}%"></span></span>
            <small>The current cards remain visible until Italus accepts the complete exact-content receipt.</small>
          </span>
        </div>`
      : '';
    const bookNumber = Number(validatorContext.book_number || 0);
    const chapterNumber = Number(validatorContext.chapter_number || 0);
    const generationOptions = options.map((item) => {
      const labelParts = [
        item.book_number && item.chapter_number
          ? chapterCompactText(item.book_number, item.chapter_number, item.chapter_title)
          : '',
        item.recorded_at ? formatHumanDateTime(item.recorded_at) : 'Generated draft',
        item.provider_id && item.model_id ? `${item.provider_id} / ${item.model_id}` : ''
      ].filter(Boolean);
      return `<option value="${escapeHtml(item.generation_id)}" ${item.generation_id === selected ? 'selected' : ''}>${escapeHtml(labelParts.join(' — '))}</option>`;
    }).join('');
    const revisionOptions = versionHistory.map((item, index) => {
      const action = String(item.review_action || 'revision').toLowerCase();
      const actionLabels = {
        provider_original: 'Provider original',
        save: 'Saved author revision',
        edit: 'Saved & revalidated',
        accept: 'Accepted version',
        reject: 'Rejected version'
      };
      const label = [
        item.is_current === true ? 'Current' : `Revision ${index + 1}`,
        actionLabels[action] || labelFor(action),
        item.recorded_at ? formatHumanDateTime(item.recorded_at) : ''
      ].filter(Boolean).join(' — ');
      return `<option value="${escapeHtml(item.version_id)}" ${String(item.version_id || '') === selectedVersionId ? 'selected' : ''}>${escapeHtml(label)}</option>`;
    }).join('');

    // A manual-resolution requirement does not negate a semantic result.
    // Preserve FAIL/REVIEW/PASS evidence; hide only integrity diagnostics.
    const authorFacingChecks = checks.filter((item) => (
      authorValidationReportCategory(item) !== 'integrity'
    ));
    const checkCards = authorFacingChecks.length
      ? authorFacingChecks.map((item) => {
          const status = authorValidationReportStatus(item);
          const statusClass = status === 'PASS' || status === 'PASS_BY_AUTHOR'
            ? 'is-pass'
            : status === 'FAIL'
              ? 'is-blocked'
              : 'is-review';
          const details = item.details || {};
          const evidence = Array.isArray(details.evidence) ? details.evidence : [];
          const riskEvidence = evidence.filter((entry) => String((entry || {}).evidence_type || '') === 'entity_aware_candidate_risk');
          const visibleRiskEvidence = riskEvidence.slice(0, 3);
          const riskMarkup = riskEvidence.length
            ? `<details class="workspace-author-review-boundary workspace-author-review-evidence"><summary>Review evidence · ${riskEvidence.length} exact passage${riskEvidence.length === 1 ? '' : 's'}</summary><div class="workspace-author-review-evidence-body"><p class="workspace-author-review-evidence-guidance">Expand the evidence here, or use Open Validation Report for complete evidence and passage-location tools.</p>${visibleRiskEvidence.map((entry) => `<blockquote>${escapeHtml(entry.excerpt || '')}</blockquote>`).join('')}${riskEvidence.length > visibleRiskEvidence.length ? `<p class="workspace-author-review-evidence-guidance">${escapeHtml(riskEvidence.length - visibleRiskEvidence.length)} additional passage${riskEvidence.length - visibleRiskEvidence.length === 1 ? '' : 's'} appear in the Validation Report.</p>` : ''}${details.rule_entity ? `<p><strong>Entity:</strong> ${escapeHtml(details.rule_entity)}</p>` : ''}${details.governing_rule ? `<p><strong>Rule:</strong> ${escapeHtml(details.governing_rule)}</p>` : ''}${details.author_action ? `<p><strong>What to do:</strong> ${escapeHtml(details.author_action)}</p>` : ''}</div></details>`
            : '';
          const authorDecisionMarkup = String(details.resolution_authority || '') === 'author_confirmed_compliant'
            ? `<div class="workspace-author-review-boundary"><strong>Author planner exception:</strong> The author approved this exact saved wording after reviewing the semantic result. The decision and required note are retained in the ledger.${details.semantic_verdict_before_author_decision ? `<p><strong>Semantic result before approval:</strong> ${escapeHtml(details.semantic_verdict_before_author_decision)}</p>` : ''}${details.semantic_rationale_before_author_decision ? `<p>${escapeHtml(details.semantic_rationale_before_author_decision)}</p>` : ''}</div>`
            : '';
          const passDetailsMarkup = authorValidationPassDetailsMarkup(item);
          const reviewDetailsMarkup = authorValidationReviewDetailsMarkup(item);
          return `
            <article class="workspace-author-review-check ${statusClass}">
              <strong>${escapeHtml(authorValidationRuleLabel(item))}</strong>
              <span>${escapeHtml(status)}</span>
              <p>${escapeHtml(item.message || '')}</p>
              ${passDetailsMarkup}
              ${reviewDetailsMarkup || riskMarkup}
              ${authorDecisionMarkup}
            </article>
          `;
        }).join('')
      : '<div class="workspace-disabled-note">No completed author-facing validation results are available yet.</div>';

    const editorialObservationDisclosure = window.ItalusValidationCardDetails
      ?.describeEditorialObservations?.({ count: editorialObservations.length }) || {
        closed: {
          chevron: '▶',
          label: `${editorialObservations.length} optional prose observations available`,
          action: 'Expand to review'
        },
        open: {
          chevron: '▼',
          label: 'Optional prose observations',
          action: 'Collapse'
        }
      };
    const editorialObservationMarkup = editorialObservations.length
      ? `<details class="workspace-editorial-observations">
          <summary title="Expand or collapse optional prose observations">
            <span class="workspace-editorial-observations-summary is-closed">
              <span class="workspace-editorial-observations-chevron" aria-hidden="true">${escapeHtml(editorialObservationDisclosure.closed.chevron)}</span>
              <span>${escapeHtml(editorialObservationDisclosure.closed.label)}</span>
              <span class="workspace-editorial-observations-action">${escapeHtml(editorialObservationDisclosure.closed.action)}</span>
            </span>
            <span class="workspace-editorial-observations-summary is-open">
              <span class="workspace-editorial-observations-chevron" aria-hidden="true">${escapeHtml(editorialObservationDisclosure.open.chevron)}</span>
              <span>${escapeHtml(editorialObservationDisclosure.open.label)}</span>
              <span class="workspace-editorial-observations-action">${escapeHtml(editorialObservationDisclosure.open.action)}</span>
            </span>
          </summary>
          <div class="workspace-editorial-observations-body">
            <p>These are nonblocking craft suggestions from the prose rulebook. They are not validation cards and do not affect chapter acceptance.</p>
            ${editorialObservations.map((observation) => {
              const evidence = Array.isArray(observation.evidence) ? observation.evidence.slice(0, 5) : [];
              return `<article class="workspace-editorial-observation">
                <h4>${escapeHtml(observation.title || 'Prose observation')}</h4>
                <p>${escapeHtml(observation.comment || '')}</p>
                ${observation.suggestion ? `<p><strong>Consider:</strong> ${escapeHtml(observation.suggestion)}</p>` : ''}
                ${evidence.length ? `<details class="workspace-author-review-evidence"><summary>Possible passage${evidence.length === 1 ? '' : 's'} · ${evidence.length}</summary><div class="workspace-author-review-evidence-body">${evidence.map((entry) => `<blockquote>${escapeHtml(entry.excerpt || '')}</blockquote>`).join('')}</div></details>` : ''}
              </article>`;
            }).join('')}
          </div>
        </details>`
      : '';

    const blockerMarkup = blockers.length
      ? `
        <div class="workspace-author-review-blockers">
          <strong>${reviewable ? 'Acceptance blockers' : 'Review is blocked'}</strong>
          <ul>
            ${blockers.map((item) => `<li>${escapeHtml(item.message || item.code || 'Validation blocker')}</li>`).join('')}
          </ul>
        </div>
      `
      : '';

    const manualResolutionMarkup = !staleValidation && Boolean(selected)
      ? `
        <section class="workspace-panel">
          <div class="workspace-author-review-heading">
            <div>
              <p class="eyebrow">Narrative Contract Review</p>
              <h3>Provider Semantic Audit &amp; Planner Exceptions</h3>
            </div>
            <span class="workspace-author-review-state">${semanticEscalationRules.length ? `${semanticEscalationRules.length} unresolved` : 'All current cards passed'}</span>
          </div>
          <div class="workspace-author-review-boundary">
            ${semanticEscalationRules.length ? 'These semantic checks remain unresolved.' : 'The current cards pass, but you may still request an independent provider audit of every semantic card.'} A completed semantic REVIEW or FAIL may be recorded as an audited author planner exception for this exact saved text. Deterministic rule failures, incomplete checks, and validator errors cannot be overridden. You may run an
            explicit billable semantic audit against this exact saved draft. Semantic
            validation may return PASS, FAIL, or UNKNOWN. UNKNOWN remains author-review work.
            A content edit invalidates these semantic verdicts and author confirmations automatically.
          </div>
          <div class="workspace-author-review-actions">
            <button type="button" id="author-validation-run-semantic" data-tooltip="Send the exact saved draft and eligible validation results to the project-bound provider. This is billable; the estimate appears before submission."
              title="Billable provider audit of the exact saved draft"
              ${busy || semanticPending || terminal || authorReviewReadOnly ? 'disabled' : ''}>
              ${state.authorReviewSemanticValidationRunning || semanticPending
                ? 'Running Semantic Validation…'
                : 'Escalate Semantic Validation (billable)'}
            </button>
          </div>
          ${state.authorReviewEscalationStatus && state.authorReviewEscalationStatus.kind !== 'working' ? `
            <div id="workspace-escalation-status" class="workspace-escalation-status ${escapeHtml(state.authorReviewEscalationStatus.kind || 'info')}" role="status" aria-live="polite">
              <strong>${escapeHtml(state.authorReviewEscalationStatus.title || 'Provider escalation')}</strong>
              <span>${escapeHtml(state.authorReviewEscalationStatus.message || '')}</span>
            </div>
          ` : ''}
          ${localSemanticStatusMarkup}${semanticStatusMarkup}
          ${manualRules.length ? `<div class="workspace-approved-continuity-options">
            ${manualRules.map((item) => `
              <label class="workspace-approved-continuity-option">
                <input type="checkbox"
                  data-author-validation-rule
                  data-rule-id="${escapeHtml(item.rule_id || '')}"
                  ${terminal || authorReviewReadOnly || state.authorReviewResolutionSaving ? 'disabled' : ''}>
                <span>
                  <strong>${escapeHtml(authorValidationRuleLabel(item))}</strong>
                  <small>${escapeHtml(item.instruction || item.message || '')}</small>
                </span>
              </label>
            `).join('')}
          </div>` : '<div class="workspace-disabled-note">No completed semantic cards in this result are eligible for an author planner exception. Deterministic failures and checks that did not complete must be corrected or rerun. Provider escalation remains available when eligible rules exist.</div>'}
          <label class="workspace-author-review-editor-label" for="author-validation-resolution-note">
            Resolution note
          </label>
          <textarea id="author-validation-resolution-note"
            class="workspace-author-review-editor"
            rows="3"
            maxlength="2000"
            ${terminal || readOnly || state.authorReviewResolutionSaving ? 'readonly' : ''}
            placeholder="Explain why this exact saved wording is an intentional exception to the selected planner rule."></textarea>
          <div class="workspace-author-review-actions">
            <button type="button" id="author-validation-resolve" data-tooltip="Record the selected eligible REVIEW or semantic disagreement as an audited author planner exception for this exact saved text." title="Record selected author planner exceptions"
              ${busy || terminal || readOnly ? 'disabled' : ''}>
              ${state.authorReviewResolutionSaving ? 'Recording…' : 'Record Selected Exceptions'}
            </button>
          </div>
        </section>
      `
      : '';

    // Provenance/HCCS classification is retained in backend state and audit data,
    // but it is not part of the author-facing draft review surface.
    const classificationMarkup = '';

    const continuityStatus = String(continuity.status || 'not_loaded');
    const continuityCommitted = (
      continuityStatus === 'committed'
      || ((continuity.approved_continuity || {}).generation_committed === true)
    );
    const continuityCommit = (
      ((continuity.approved_continuity || {}).generation_commit) || {}
    );
    const continuityCore = (continuity.approved_continuity || {});
    const continuityReopening = continuity.reopening || continuityCore.generation_reopening || {};
    const continuityBlockers = Array.isArray(continuity.blockers) ? continuity.blockers : [];
    const allowedEstablishments = continuity.allowed_establishments || {};
    const selectedEstablishmentKeys = new Set(state.authorReviewContinuitySelection || []);
    const missingRequiredEstablishments = approvedContinuityState.missingRequired(
      continuity,
      state.authorReviewContinuitySelection
    );
    const acceptedPresentation = approvedContinuityState.acceptedPresentation(reviewState);
    const establishmentGroups = [
      ['event_established', 'Events established'],
      ['reveal_established', 'Reveals established']
    ];
    const establishmentMarkup = establishmentGroups.map(([type, label]) => {
      const items = Array.isArray(allowedEstablishments[type]) ? allowedEstablishments[type] : [];
      if (!items.length) return '';
      return `
        <div class="workspace-approved-continuity-group">
          <strong>${escapeHtml(label)}</strong>
          <div class="workspace-approved-continuity-options">
            ${items.map((item) => {
              const targetRef = String(item.target_ref || '');
              const key = `${type}::${targetRef}`;
              const checked = selectedEstablishmentKeys.has(key) ? 'checked' : '';
              return `
                <label class="workspace-approved-continuity-option">
                  <input type="checkbox"
                    data-approved-continuity-establishment
                    data-establishment-type="${escapeHtml(type)}"
                    data-target-ref="${escapeHtml(targetRef)}"
                    ${checked}
                    ${authorReviewReadOnly || continuityStatus !== 'ready' || state.approvedContinuitySaving ? 'disabled' : ''}>
                  <span>
                    <strong>${escapeHtml(item.label || targetRef)}</strong>
                    ${item.required === true ? '<small><strong>Required event — verified in accepted prose</strong></small>' : ''}
                    <small>${escapeHtml(targetRef)}</small>
                  </span>
                </label>
              `;
            }).join('')}
          </div>
        </div>
      `;
    }).join('');

    const continuityMarkup = (
      selected
      && (
        continuityCommitted
        || continuityStatus === 'ready'
        || continuityStatus === 'reopened'
        || reviewState === 'accepted_pending_approved_continuity'
      )
    )
      ? `
        <section class="workspace-panel workspace-approved-continuity">
          <div class="workspace-author-review-heading">
            <div>
              <h3>Approved Continuity</h3>
            </div>
            <span class="workspace-author-review-state">${escapeHtml(labelFor(continuityStatus))}</span>
          </div>

          ${continuityCommitted
            ? `
              <dl class="workspace-definition-list">
                ${definition('Commit ID', continuityCommit.commit_id || '—')}
                ${definition(
                  'Book / Chapter',
                  continuityCommit.book_number && continuityCommit.chapter_number
                    ? chapterCompactText(continuityCommit.book_number, continuityCommit.chapter_number)
                    : '—'
                )}
                ${definition('Accepted Version', continuityCommit.accepted_version_id || '—')}
                ${definition(
                  'Established records',
                  Array.isArray(continuityCommit.established)
                    ? continuityCommit.established.length
                    : 0
                )}
              </dl>
              <div class="workspace-success-note">
                This chapter is part of your approved story continuity. Reopening it preserves the approved version and starts a documented correction cycle.
              </div>
              ${continuityCore.reopen_allowed === true ? `
                <div class="workspace-author-review-actions">
                  <button type="button" id="approved-continuity-reopen" class="secondary-action"
                    data-tooltip="Reopen only this latest committed chapter for a documented correction. Prior acceptance and continuity remain in the ledger as superseded history."
                    ${approvedContinuityState.reopenDisabled({
                      busy,
                      readOnly,
                      continuityLocked,
                      upstreamCorrectionLocked,
                      reopening: state.approvedContinuityReopening
                    }) ? 'disabled' : ''}>
                    ${state.approvedContinuityReopening ? 'Reopening…' : 'Reopen Latest Chapter'}
                  </button>
                </div>
              ` : ''}
            `
            : continuityStatus === 'reopened'
              ? `
                <div class="workspace-warning-note">
                  <strong>Correction cycle open:</strong> ${escapeHtml(continuityReopening.reason || 'The latest continuity chapter is open for correction.')}
                  <p>${continuityReopening.mode === 'planner_and_text_correction' ? 'Chapter Plan and text corrections are permitted.' : 'Only text correction is permitted; the Chapter Plan remains locked.'}</p>
                  <p>Save and revalidate the corrected draft, accept it, then commit Approved Continuity again.</p>
                </div>
                ${continuityReopening.mode === 'text_correction' ? `
                  <div class="workspace-author-review-actions">
                    <button type="button" id="approved-continuity-expand-scope" class="secondary-action"
                      data-tooltip="Preserve the original reopening record and permit Chapter Plan and text corrections in this cycle."
                      ${busy || readOnly || state.approvedContinuityScopeChanging ? 'disabled' : ''}>
                      ${state.approvedContinuityScopeChanging ? 'Expanding…' : 'Expand Correction to Chapter Plan + Text'}
                    </button>
                  </div>
                ` : ''}
              `
            : continuityStatus === 'ready'
              ? `
                <div class="workspace-author-review-boundary">
                  <strong>Continuity boundary:</strong>
                  Checked events and reveals become established story continuity and are carried into later Chapter Knowledge. This confirmation does not directly edit a provider prompt.
                  Required events already verified in the accepted prose are selected automatically and cannot be omitted. Optional reveals remain unchecked until you confirm them.
                </div>
                ${establishmentMarkup || `
                  <div class="workspace-disabled-note">
                    This Chapter Plan has no event or reveal to establish. You may commit the accepted chapter without a selection.
                  </div>
                `}
                ${missingRequiredEstablishments.length ? `
                  <div id="approved-continuity-required-warning" class="workspace-warning-note" tabindex="-1">
                    <strong>Required event selection needed:</strong>
                    Restore ${escapeHtml(missingRequiredEstablishments.map((item) => item.label || item.target_ref).join(', '))}, or reopen the chapter if the event should not become established continuity.
                  </div>
                ` : ''}
                <div class="workspace-author-review-actions">
                  <button type="button" id="approved-continuity-commit" class="primary" data-tooltip="Commit this accepted chapter to Approved Continuity and establish only the selected planned events or reveals." title="Commit accepted chapter continuity"
                    ${busy || authorReviewReadOnly || continuity.commit_ready !== true || missingRequiredEstablishments.length ? 'disabled' : ''}>
                    ${state.approvedContinuitySaving ? 'Committing…' : 'Commit Approved Continuity'}
                  </button>
                </div>
              `
              : `
                <div class="workspace-disabled-note">
                  Approved Continuity is not ready for this generation.
                  ${continuityBlockers.length
                    ? `<ul>${continuityBlockers.map((item) => `<li>${escapeHtml(item.message || item.code || 'Continuity blocker')}</li>`).join('')}</ul>`
                    : ''}
                </div>
              `
          }

          ${state.approvedContinuityError
            ? `<div class="workspace-author-review-error">${escapeHtml(state.approvedContinuityError)}</div>`
            : ''}
          ${(() => {
            const presentation = approvedContinuityState.downstreamRefreshPresentation(
              state.approvedContinuityRefreshResult
            );
            if (!presentation) return '';
            const noteClass = presentation.tone === 'success'
              ? 'workspace-success-note'
              : 'workspace-warning-note';
            return `<div class="${noteClass}"><strong>${escapeHtml(presentation.title)}</strong><p>${escapeHtml(presentation.message)}</p></div>`;
          })()}
        </section>
      `
      : '';

    const selectedMarkup = selected && state.authorReviewValidation && state.authorReviewStatus
      ? `
        <section class="workspace-panel">
          ${chapterIdentityMarkup(bookNumber, chapterNumber, chapterMetadata(bookNumber, chapterNumber), 'surface')}
          <div class="workspace-author-review-heading">
            <div>
              <h3>${viewingHistoricalRevision ? 'Saved Revision Preview' : 'Generated Draft'}</h3>
            </div>
            <span class="workspace-author-review-state">${escapeHtml(labelFor(reviewState))}</span>
          </div>

          <dl class="workspace-definition-list">
            ${definition('Book / Chapter', bookNumber && chapterNumber ? chapterCompactText(bookNumber, chapterNumber) : '—')}
            ${definition('Provider / Model', [validatorContext.provider_id, validatorContext.model_id].filter(Boolean).join(' / ') || '—')}
            ${definition('Validation State', viewingHistoricalRevision ? 'Historical preview — validation cards are not displayed' : localRevalidationRunning ? 'REVALIDATING — previous results remain visible' : staleValidation ? 'STALE — revalidate this draft' : labelFor(validation.validation_state || '—'))}
            ${definition('Acceptance Ready', !viewingHistoricalRevision && !staleValidation && acceptanceReady ? 'Yes' : 'No')}
            ${definition('Approved Continuity', continuityLocked || continuityCommitted ? 'Committed — chapter locked' : labelFor(continuityStatus))}
          </dl>

          ${localRevalidationMarkup}
          ${localUnavailableMarkup}
          ${providerGenerationProgressMarkup}
          ${providerEscalationProgressMarkup}

          ${staleValidation ? (localRevalidationRunning ? '<div class="workspace-author-review-boundary"><strong>Revalidation in progress:</strong> The displayed cards apply to the previous saved version and remain visible for reference. Italus will replace them after the configured local validator completes and an exact-content receipt is accepted.</div>' : '<div class="workspace-author-review-boundary"><strong>Validation is out of date:</strong> These results do not match the currently displayed draft. Save &amp; Revalidate before relying on them or accepting the draft.</div>') : blockerMarkup}

          <label class="workspace-author-review-editor-label" for="author-review-content">
            Draft text
          </label>
          <textarea
            id="author-review-content"
            class="workspace-author-review-editor"
            rows="24"
            ${terminal || authorReviewReadOnly || !reviewable || viewingHistoricalRevision ? 'readonly' : ''}
          ></textarea>

          ${viewingHistoricalRevision
            ? `<div class="workspace-author-review-boundary"><strong>Historical saved revision:</strong> This text is read-only. ${continuityLocked ? 'Approved Continuity locks this chapter, so it cannot become a new working copy.' : 'Use it as a new working copy only when you intend to continue from this earlier wording.'}</div>
              ${!terminal && !authorReviewReadOnly ? '<div class="workspace-author-review-actions"><button type="button" id="author-review-use-version" class="secondary-action" data-tooltip="Create a new append-only author revision from this historical wording. Existing history is preserved.">Use as current working copy</button></div>' : ''}`
            : ''}

          ${continuityLocked ? '<div class="workspace-success-note"><strong>Approved Continuity:</strong> This chapter is locked. Its drafts and saved revisions remain available for audit, but generation and editing are disabled.</div>' : upstreamCorrectionLocked ? `<div class="workspace-warning-note"><strong>Earlier chapter correction in progress:</strong> Book ${escapeHtml(number(upstreamCorrection.book_number || 0))}, Chapter ${escapeHtml(number(upstreamCorrection.chapter_number || 0))} must be recommitted before this later draft can be edited, revalidated, escalated, accepted, or committed to continuity.</div>` : ''}

          ${acceptedPresentation ? `<div class="workspace-success-note"><strong>Draft accepted:</strong> ${escapeHtml(acceptedPresentation.instruction)}</div>` : ''}

          <div class="workspace-author-review-actions">
            <button type="button" data-author-review-action="save" data-tooltip="Save the current draft text and record the author edit. Validation cards are not changed." title="Save text without changing validation cards"
              ${busy || terminal || authorReviewReadOnly || viewingHistoricalRevision || validation.ready_for_author_review !== true ? 'disabled' : ''}>
              ${state.authorReviewSaving && state.authorReviewPendingAction === 'save' ? 'Saving…' : 'Save current text'}
            </button>
            <button type="button" data-author-review-action="edit" data-tooltip="Save the current draft and run deterministic plus configured local validation. No billable authoring-provider call is made." title="Save and run non-billable local validation"
              ${busy || terminal || authorReviewReadOnly || viewingHistoricalRevision || validation.ready_for_author_review !== true ? 'disabled' : ''}>
              ${state.authorReviewSaving && state.authorReviewPendingAction === 'edit' ? 'Saving & Revalidating…' : 'Save & Revalidate'}
            </button>
            <button type="button" data-author-review-action="accept" class="primary" data-tooltip="${escapeHtml(acceptedPresentation ? acceptedPresentation.instruction : 'Accept this exact saved and validated draft. Approved Continuity is committed separately after acceptance.')}" title="${escapeHtml(acceptedPresentation ? 'Draft acceptance is complete' : 'Accept the current validated draft')}"
              ${busy || terminal || authorReviewReadOnly || viewingHistoricalRevision || staleValidation || !acceptanceReady ? 'disabled' : ''}>
              ${escapeHtml(acceptedPresentation ? acceptedPresentation.buttonLabel : 'Accept Draft')}
            </button>
            <button type="button" data-author-review-action="reject" class="danger" data-tooltip="Reject this draft while preserving it in project history. You may then generate a separate replacement." title="Reject and preserve this draft"
              ${busy || terminal || authorReviewReadOnly || viewingHistoricalRevision || validation.ready_for_author_review !== true ? 'disabled' : ''}>
              Reject Draft
            </button>
          </div>
          ${rejected ? `<div class="workspace-author-review-boundary"><strong>Rejected draft:</strong> This draft remains in project history. Generate Replacement Draft starts a separate billable provider call for ${escapeHtml(chapterCompactText(bookNumber, chapterNumber))}.<div class="workspace-author-review-actions"><button type="button" id="author-review-generate-replacement" class="primary" data-tooltip="Run the project-bound provider composition pass, editorial pass, and Italus validation for a new billable replacement draft." title="Generate a separate billable replacement" ${busy || authorReviewReadOnly ? 'disabled' : ''}>${state.generationExecuting && state.generationRequestKind === 'replacement' ? 'Generating Replacement Draft…' : 'Generate Replacement Draft'}</button></div></div>` : ''}
        </section>

        ${viewingHistoricalRevision ? `
          <section class="workspace-panel">
            <div class="workspace-disabled-note">
              Validation cards are bound to an exact saved version and are intentionally hidden while this historical wording is previewed. Select the Current saved revision to see its cards.
            </div>
          </section>
        ` : `<section class="workspace-panel">
          <div class="workspace-author-review-heading"><div><h3>Validation Results</h3><p>Review completed writing and story checks here. The detailed report includes supporting evidence and collapsed technical diagnostics.</p></div><button type="button" id="author-validation-report-popout" class="workspace-author-review-report-button" data-tooltip="Open the detailed exact-content validation report with evidence and technical diagnostics." title="Open detailed validation evidence" ${staleValidation ? 'disabled' : ''}>${authorValidationReportIsOpen() ? 'Bring Report to Front' : 'Open Validation Report'}</button></div>
          ${staleValidation ? `<div class="workspace-author-review-boundary"><strong>Previous validation — not current:</strong> These cards belong to the previously saved text. They remain visible for comparison but do not authorize acceptance of the current draft. Use Save &amp; Revalidate to create an exact-content result.</div><div class="workspace-author-review-check-grid is-historical">${checkCards}</div>` : `${editorialObservationMarkup}<div class="workspace-author-review-check-grid">${checkCards}</div>`}
        </section>`}

        ${viewingHistoricalRevision ? '' : manualResolutionMarkup}

        ${viewingHistoricalRevision ? '' : classificationMarkup}
        ${viewingHistoricalRevision ? '' : continuityMarkup}
      `
      : '';

    mainPanel.innerHTML = `
      <div class="workspace-content workspace-author-review">
        <p class="placeholder">
          Review the generated chapter, correct detected writing issues, and resolve remaining
          story requirements before accepting the draft.
        </p>

        <section class="workspace-panel">
          <h3>Select Generated Draft</h3>
          ${
            options.length
              ? `
                <label class="workspace-author-review-select-label" for="author-review-generation">
                  Provider Draft
                </label>
                <select id="author-review-generation" class="workspace-author-review-select">
                  ${generationOptions}
                </select>
                ${selected && revisionOptions ? `
                  <label class="workspace-author-review-select-label" for="author-review-version">
                    Saved Revision
                  </label>
                  <select id="author-review-version" class="workspace-author-review-select">
                    ${revisionOptions}
                  </select>
                  <small class="workspace-field-help">Provider drafts choose the generation branch. Saved revisions show the provider original and every author save on that branch.</small>
                ` : ''}
              `
              : `
                <div class="workspace-disabled-note">
                  No provider-generated drafts are available for this project yet.
                  A completed provider generation will appear here after its immutable usage/receipt evidence is recorded.
                </div>
              `
          }
          ${
            state.authorReviewError
              ? `<div class="workspace-author-review-error">${escapeHtml(state.authorReviewError)}</div>`
              : ''
          }
        </section>

        ${selectedMarkup}
      </div>
    `;

    document.getElementById('author-review-generation')?.addEventListener('change', (event) => {
      state.authorReviewEditorDraft = null;
      state.authorReviewValidation = null;
      state.authorReviewStatus = null;
      state.authorReviewClassification = null;
      state.authorReviewContinuity = null;
      state.authorReviewContinuitySelection = [];
      state.authorReviewVersionHistory = [];
      state.authorReviewSelectedVersionId = '';
      state.authorValidationReportDirty = false;
      state.approvedContinuityError = '';
      void loadAuthorReviewGeneration(event.target.value);
    });

    document.getElementById('author-review-version')?.addEventListener('change', (event) => {
      state.authorReviewEditorDraft = null;
      state.authorReviewSelectedVersionId = String(event.target.value || '');
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
    });

    document.getElementById('author-review-use-version')?.addEventListener('click', () => {
      void useHistoricalRevisionAsWorkingCopy();
    });

    mainPanel.querySelectorAll('[data-approved-continuity-establishment]').forEach((input) => {
      input.addEventListener('change', () => {
        const type = String(input.dataset.establishmentType || '');
        const targetRef = String(input.dataset.targetRef || '');
        const key = `${type}::${targetRef}`;
        const next = new Set(state.authorReviewContinuitySelection || []);
        if (input.checked) {
          next.add(key);
        } else {
          next.delete(key);
        }
        state.authorReviewContinuitySelection = Array.from(next);
        state.approvedContinuityError = '';
        paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
      });
    });

    document.getElementById('approved-continuity-commit')?.addEventListener('click', () => {
      void submitApprovedContinuityCommit();
    });
    document.getElementById('approved-continuity-reopen')?.addEventListener('click', () => {
      showApprovedContinuityReopenModal();
    });
    document.getElementById('approved-continuity-expand-scope')?.addEventListener('click', () => {
      showApprovedContinuityScopeChangeModal();
    });

    document.getElementById('author-validation-run-semantic')?.addEventListener('click', () => {
      void executeAuthorSemanticValidation();
    });

    document.getElementById('author-validation-resolve')?.addEventListener('click', () => {
      void submitAuthorValidationResolutions();
    });

    document.getElementById('author-validation-report-popout')?.addEventListener('click', openAuthorValidationReport);
    mainPanel.querySelectorAll('[data-open-engine]').forEach((button) => button.addEventListener('click', () => renderSection('engine')));
    document.getElementById('author-review-generate-replacement')?.addEventListener('click', () => { void executeReplacementGeneration(bootstrap); });

    const authorReviewEditor = document.getElementById('author-review-content');
    if (authorReviewEditor) {
      // Populate through the DOM so a leading return is preserved on every repaint.
      authorReviewEditor.defaultValue = viewingHistoricalRevision ? currentContent : persistedCurrentContent;
      authorReviewEditor.value = currentContent;
    }
    const authorAcceptButton = mainPanel.querySelector('[data-author-review-action="accept"]');
    authorReviewEditor?.addEventListener('input', () => {
      if (viewingHistoricalRevision) return;
      const dirty = authorReviewEditor.value !== persistedCurrentContent.replace(/\r\n?/g, '\n');
      state.authorReviewEditorDraft = dirty ? String(authorReviewEditor.value || '') : null;
      state.authorValidationReportDirty = dirty;
      if (authorAcceptButton) authorAcceptButton.disabled = busy || terminal || authorReviewReadOnly || !acceptanceReady || dirty;
      renderAuthorValidationReport();
    });

    mainPanel.querySelectorAll('[data-author-review-action]').forEach((button) => {
      button.addEventListener('click', () => {
        void submitAuthorReviewAction(button.dataset.authorReviewAction || '');
      });
    });
    renderAuthorValidationReport();
  }

  function semanticValidationIdempotencyKey(generationId) {
    const existing = String(state.authorReviewSemanticValidationIdempotencyKey || '').trim();
    if (existing) return existing;
    let nonce = '';
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
      nonce = window.crypto.randomUUID();
    } else {
      nonce = `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    }
    const key = `italus-primary45-${projectId}-${generationId}-${nonce}`;
    state.authorReviewSemanticValidationIdempotencyKey = key.slice(0, 256);
    return state.authorReviewSemanticValidationIdempotencyKey;
  }

  const SEMANTIC_ESCALATION_EXECUTION_CONTRACT = 'bounded_semantic_segments_v1';

  function escalationPlanAuthorizationSignature(plan) {
    return JSON.stringify({
      executionContractId: String((plan || {}).execution_contract_id || ''),
      providerId: String((plan || {}).provider_id || ''),
      modelId: String((plan || {}).model_id || ''),
      pricingVersionId: String((plan || {}).pricing_version_id || ''),
      plannedCallCount: Number((plan || {}).planned_call_count || 0),
      estimatedMaximumCost: Number((plan || {}).estimated_maximum_cost || 0)
    });
  }

  async function loadEscalationPlan(generationId) {
    const plan = await apiFetch(
      `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/semantic-validation/plan`,
      { cache: 'no-store' }
    );
    if (String(plan.execution_contract_id || '') !== SEMANTIC_ESCALATION_EXECUTION_CONTRACT) {
      throw new Error('The Italus server must be restarted before escalation. No provider request was sent.');
    }
    if (plan.provider_ready !== true) {
      throw new Error('The bound provider did not pass the non-billable escalation readiness check.');
    }
    return plan;
  }

  function confirmEscalationPlan(plan, { hasUnsavedEdits = false, refreshed = false } = {}) {
    return new Promise((resolve) => {
      document.getElementById('author-semantic-escalation-modal')?.remove();
      const modal = document.createElement('div');
      modal.id = 'author-semantic-escalation-modal';
      modal.className = 'workspace-modal-backdrop workspace-escalation-modal';
      const rates = plan.rates_per_mtok || {};
      const saveNotice = hasUnsavedEdits
        ? 'Unsaved prose edits will be saved before escalation.'
        : 'The current prose is already saved. No author-edit ledger event will be created.';
      const refreshedNotice = refreshed
        ? '<p class="workspace-warning-note">The escalation plan changed after saving the current prose. Review the refreshed plan before billing.</p>'
        : '';
      modal.innerHTML = `
        <div class="workspace-escalation-modal-card" role="dialog" aria-modal="true" aria-labelledby="author-semantic-escalation-title">
          <h3 id="author-semantic-escalation-title">Escalate Validation to Provider</h3>
          <p>This checks the current prose; it does not generate replacement prose.</p>
          ${refreshedNotice}
          <dl class="workspace-definition-list">
            ${definition('Provider / Model', `${plan.provider_id || '—'} / ${plan.model_id || '—'}`)}
            ${definition('Semantic cards checked', String(plan.semantic_rule_count || plan.unresolved_rule_count || 0))}
            ${definition('Planned billable calls', String(plan.planned_call_count || 0))}
            ${definition('Pricing', `USD ${rates.input_per_mtok || '0'} input / ${rates.output_per_mtok || '0'} output per MTok`)}
            ${definition('Estimated maximum cost', `USD $${Number(plan.estimated_maximum_cost || 0).toFixed(6)}`)}
          </dl>
          <p>${saveNotice}</p>
          <p>Cards update only after Italus accepts the complete escalation for the exact saved text.</p>
          <div class="workspace-escalation-actions">
            <button type="button" class="workspace-escalation-primary" id="author-semantic-save-escalate" data-tooltip="Confirm the displayed bounded billable provider audit." title="Start billable provider audit">Escalate to Provider</button>
            <button type="button" class="workspace-escalation-secondary" id="author-semantic-cancel" data-tooltip="Close this estimate without sending a provider request." title="Return without a provider charge">Continue Editing</button>
          </div>
        </div>`;
      mainPanel.appendChild(modal);
      modal.querySelector('#author-semantic-save-escalate')?.addEventListener('click', () => { modal.remove(); resolve('escalate'); });
      modal.querySelector('#author-semantic-cancel')?.addEventListener('click', () => { modal.remove(); resolve('cancel'); });
    });
  }

  async function executeAuthorSemanticValidation() {
    const generationId = String(state.authorReviewGenerationId || '').trim();
    if (!generationId || state.authorReviewSemanticValidationRunning) return;

    let plan;
    state.authorReviewEscalationStatus = {
      kind: 'working', title: 'Preparing escalation', message: 'Checking the saved draft, provider binding, pricing, and bounded call plan.'
    };
    try {
      plan = await loadEscalationPlan(generationId);
    } catch (error) {
      const escalationReason = error.message || String(error);
      const noEligibleRules = escalationReason.includes('This exact saved candidate has no unresolved narrative rules eligible for semantic validation.');
      if (noEligibleRules) {
        state.authorReviewError = '';
        state.authorReviewEscalationStatus = {
          kind: 'success',
          title: 'No escalation needed',
          message: 'All narrative requirements eligible for provider validation already pass for this saved draft. Nothing was sent to the provider, and no charge was incurred.'
        };
      } else {
        state.authorReviewError = `Escalation estimate could not be prepared: ${escalationReason}`;
        state.authorReviewEscalationStatus = { kind: 'error', title: 'Escalation could not start', message: `${state.authorReviewError} No provider request was sent.` };
      }
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
      return;
    }
    const hasUnsavedEdits = state.authorReviewEditorDraft !== null;
    let choice = await confirmEscalationPlan(plan, { hasUnsavedEdits });
    if (choice === 'cancel') return;
    const editor = document.getElementById('author-review-content');
    const displayedText = editor ? editor.value : '';
    const savedText = editor ? editor.defaultValue : '';
    const content = displayedText === savedText.replace(/\r\n?/g, '\n') ? savedText : displayedText;
    state.authorReviewEscalationStatus = {
      kind: 'working', title: 'Saving current prose', message: hasUnsavedEdits ? 'Saving the author’s current edits before escalation.' : 'The prose is unchanged; no author-edit ledger event will be created.'
    };
    try {
      const saved = await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/review`,
        {
          method: 'POST',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
          body: JSON.stringify({ action: 'save', content })
        }
      );
      state.authorReviewStatus = saved;
      state.authorReviewEditorDraft = null;
    } catch (error) {
      state.authorReviewError = `Current text could not be saved for escalation: ${error.message || String(error)}`;
      state.authorReviewEscalationStatus = { kind: 'error', title: 'Escalation could not start', message: `${state.authorReviewError} No provider request was sent.` };
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
      return;
    }

    try {
      state.authorReviewEscalationStatus = {
        kind: 'working', title: 'Authorizing escalation', message: 'Refreshing provider, model, pricing, call count, and maximum-cost authorization.'
      };
      const refreshedPlan = await loadEscalationPlan(generationId);
      if (escalationPlanAuthorizationSignature(plan) !== escalationPlanAuthorizationSignature(refreshedPlan)) {
        choice = await confirmEscalationPlan(refreshedPlan, { refreshed: true });
        if (choice === 'cancel') return;
      }
      plan = refreshedPlan;
    } catch (error) {
      state.authorReviewError = `Escalation estimate could not be refreshed: ${error.message || String(error)}`;
      state.authorReviewEscalationStatus = { kind: 'error', title: 'Escalation could not start', message: `${state.authorReviewError} No provider request was sent.` };
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
      return;
    }

    state.authorReviewSemanticValidationRunning = true;
    state.authorReviewError = '';
    state.authorReviewEscalationStatus = {
      kind: 'working',
      title: 'Provider escalation in progress',
      message: `Submitting ${Number(plan.planned_call_count || 0)} bounded billable call${Number(plan.planned_call_count || 0) === 1 ? '' : 's'}. Cards remain unchanged until the complete receipt is accepted.`
    };
    paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
    const idempotencyKey = semanticValidationIdempotencyKey(generationId);
    state.authorReviewEscalationProgress = {
      status: 'running', progress: {
        phase: 'preparing_provider_audit', phase_index: 1, phase_total: 4,
        author_message: 'Italus is preparing the bounded provider audit and immutable billing identity.'
      }
    };
    pollProviderEscalationProgress(generationId);
    try {
      const response = await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/semantic-validation/execute`,
        {
          method: 'POST',
          headers: {
            Accept: 'application/json',
            'Idempotency-Key': idempotencyKey,
            'X-Italus-Provider-Id': String(plan.provider_id || ''),
            'X-Italus-Model-Id': String(plan.model_id || ''),
            'X-Italus-Pricing-Version-Id': String(plan.pricing_version_id || ''),
            'X-Italus-Maximum-Cost': String(plan.estimated_maximum_cost || '0'),
            'X-Italus-Execution-Contract': String(plan.execution_contract_id || '')
          }
        }
      );
      state.authorReviewSemanticValidationIdempotencyKey = '';
      await loadAuthorReviewGeneration(generationId, { render: false });
      const verdicts = Array.isArray(response.verdicts) ? response.verdicts : [];
      const counts = verdicts.reduce((acc, item) => {
        const verdict = String((item && item.verdict) || 'UNKNOWN').toUpperCase();
        acc[verdict] = (acc[verdict] || 0) + 1;
        return acc;
      }, {});
      setLog(
        `Semantic validation completed: ${counts.PASS || 0} PASS, ${counts.FAIL || 0} FAIL, ${counts.UNKNOWN || 0} UNKNOWN.`
      );
      state.authorReviewEscalationStatus = {
        kind: 'success', title: 'Provider escalation completed',
        message: `${counts.PASS || 0} PASS, ${counts.FAIL || 0} FAIL, ${counts.UNKNOWN || 0} UNKNOWN. The cards now reflect the accepted complete receipt.`
      };
    } catch (error) {
      state.authorReviewError = error.message || String(error);
      const attemptState = error && error.detail && error.detail.details
        ? error.detail.details.provider_call_attempted
        : null;
      if (attemptState === false) state.authorReviewSemanticValidationIdempotencyKey = '';
      state.authorReviewEscalationStatus = {
        kind: 'error', title: 'Provider escalation did not complete',
        message: `${state.authorReviewError}${attemptState === false ? ' No provider request was sent.' : ' Italus retained the request identity to prevent duplicate billing.'}`
      };
      setLog(`Semantic validation failed: ${state.authorReviewError}`);
    } finally {
      if (state.authorReviewEscalationProgressTimer) window.clearTimeout(state.authorReviewEscalationProgressTimer);
      state.authorReviewEscalationProgressTimer = null;
      state.authorReviewEscalationProgress = null;
      state.authorReviewSemanticValidationRunning = false;
    }

    if (state.activeSection === 'validation') {
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
    }
  }

  async function submitAuthorValidationResolutions() {
    const generationId = String(state.authorReviewGenerationId || '').trim();
    if (!generationId || state.authorReviewResolutionSaving) return;

    const selectedRuleIds = Array.from(
      document.querySelectorAll('[data-author-validation-rule]:checked')
    ).map((input) => String(input.dataset.ruleId || '').trim()).filter(Boolean);
    const noteElement = document.getElementById('author-validation-resolution-note');
    const note = String(noteElement ? noteElement.value : '').trim();

    if (!selectedRuleIds.length) {
      state.authorReviewError = 'Select at least one eligible non-PASS editorial validation rule.';
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
      return;
    }
    if (note.length < 3) {
      state.authorReviewError = 'Enter a short resolution note before confirming narrative rules.';
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
      return;
    }

    state.authorReviewResolutionSaving = true;
    state.authorReviewError = '';
    paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
    try {
      const response = await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/review/resolutions`,
        {
          method: 'POST',
          headers: {
            Accept: 'application/json',
            'Content-Type': 'application/json'
          },
          body: JSON.stringify({
            rule_ids: selectedRuleIds,
            note
          })
        }
      );
      state.authorReviewStatus = response;
      state.authorReviewValidation = response.validation || state.authorReviewValidation;
      setLog(
        `Narrative validation resolution recorded for ${selectedRuleIds.length} rule(s).`
      );
    } catch (error) {
      state.authorReviewError = error.message || String(error);
      setLog(`Narrative validation resolution failed: ${state.authorReviewError}`);
    } finally {
      state.authorReviewResolutionSaving = false;
    }

    if (state.activeSection === 'validation') {
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
    }
  }


  async function useHistoricalRevisionAsWorkingCopy() {
    const generationId = String(state.authorReviewGenerationId || '').trim();
    const versionId = String(state.authorReviewSelectedVersionId || '').trim();
    const revision = (state.authorReviewVersionHistory || []).find(
      (item) => String(item.version_id || '') === versionId
    );
    if (!generationId || !revision || revision.is_current === true || state.authorReviewSaving) return;

    state.authorReviewSaving = true;
    state.authorReviewPendingAction = 'save';
    state.authorReviewError = '';
    paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
    try {
      const commitResult = await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/review`,
        {
          method: 'POST',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
          body: JSON.stringify({ action: 'save', content: String(revision.content || '') })
        }
      );
      state.approvedContinuityRefreshResult = commitResult.next_chapter_knowledge_refresh || null;
      await loadAuthorReviewGeneration(generationId, { render: false });
      setLog('Historical wording was copied into a new append-only author revision. Earlier versions remain unchanged.');
    } catch (error) {
      state.authorReviewError = error.message || String(error);
      setLog(`Saved revision could not become the working copy: ${state.authorReviewError}`);
    } finally {
      state.authorReviewSaving = false;
      state.authorReviewPendingAction = '';
    }
    if (state.activeSection === 'validation') {
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
    }
  }


  async function submitAuthorReviewAction(action) {
    const generationId = String(state.authorReviewGenerationId || '').trim();
    if (!generationId || state.authorReviewSaving) return;

    const normalizedAction = String(action || '').trim().toLowerCase();
    if (!['save', 'edit', 'accept', 'reject'].includes(normalizedAction)) return;

    const editor = document.getElementById('author-review-content');
    const displayedText = editor ? editor.value : '';
    const savedText = editor ? editor.defaultValue : '';
    const content = displayedText === savedText.replace(/\r\n?/g, '\n') ? savedText : displayedText;
    if (normalizedAction === 'reject') {
      const confirmed = window.confirm(
        'Reject this generated draft? The rejection is recorded in provenance and cannot be replaced by a different terminal decision. No provider call starts automatically; Generate Replacement Draft will become available afterward.'
      );
      if (!confirmed) return;
    }

    if (normalizedAction === 'save' || normalizedAction === 'edit' || normalizedAction === 'accept') {
      state.authorReviewEditorDraft = content;
    }
    state.authorReviewSaving = true;
    state.authorReviewPendingAction = normalizedAction;
    state.authorReviewLocalProgress = null;
    state.authorReviewLocalOutcome = null;
    state.authorReviewError = '';
    paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
    try {
      const revalidate = normalizedAction === 'edit';
      const body = revalidate ? { content } : { action: normalizedAction };
      if (!revalidate && (normalizedAction === 'save' || normalizedAction === 'accept')) body.content = content;

      if (revalidate) pollLocalRevalidationProgress(generationId);
      const response = await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/review${revalidate ? '/revalidate' : ''}`,
        {
          method: 'POST',
          headers: {
            Accept: 'application/json',
            'Content-Type': 'application/json'
          },
          body: JSON.stringify(body)
        }
      );

      if (revalidate) {
        try {
          const terminalProgress = await apiFetch(
            `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/review/revalidate/progress`,
            { cache: 'no-store' }
          );
          if (terminalProgress && terminalProgress.status === 'completed') {
            state.authorReviewLocalProgress = terminalProgress;
            if (state.activeSection === 'validation') {
              paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
            }
          }
        } catch (_) {
          // The completed POST remains authoritative if the terminal progress read is unavailable.
        }
      }

      state.authorReviewStatus = response;
      const localResult = response.local_semantic_validation && typeof response.local_semantic_validation === 'object'
        ? response.local_semantic_validation : null;
      if (normalizedAction === 'edit') state.authorReviewLocalOutcome = localResult;
      if (normalizedAction !== 'save') {
        state.authorReviewValidation = response.validation || state.authorReviewValidation;
      }
      state.authorReviewEditorDraft = null;
      try {
        const versions = await apiFetch(
          `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/review/versions`,
          { cache: 'no-store' }
        );
        state.authorReviewVersionHistory = Array.isArray(versions.revisions) ? versions.revisions : [];
        state.authorReviewSelectedVersionId = String(versions.current_version_id || response.current_version_id || '');
      } catch (versionError) {
        state.authorReviewError = `Author review was recorded, but saved revision history could not be refreshed: ${versionError.message || String(versionError)}`;
      }
      if (normalizedAction === 'edit') state.authorValidationReportDirty = false;
      try {
        state.authorReviewClassification = await apiFetch(
          `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/provenance-classification`,
          { cache: 'no-store' }
        );
      } catch (classificationError) {
        state.authorReviewClassification = null;
        state.authorReviewError = (
          `Author review was recorded, but provenance classification could not be loaded: `
          + (classificationError.message || String(classificationError))
        );
      }
      try {
        state.authorReviewContinuity = await apiFetch(
          `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/approved-continuity`,
          { cache: 'no-store' }
        );
        state.authorReviewContinuitySelection = [];
      } catch (continuityError) {
        state.authorReviewContinuity = null;
        state.approvedContinuityError = (
          `Author review was recorded, but Approved Continuity readiness could not be loaded: `
          + (continuityError.message || String(continuityError))
        );
      }
      const stateLabel = labelFor(response.review_state || normalizedAction);
      setLog(`Author review recorded: ${stateLabel}. ${localSemanticValidationMessage(response.local_semantic_validation)}`);
    } catch (error) {
      state.authorReviewError = error.message || String(error);
      setLog(`Author review could not be recorded: ${state.authorReviewError}`);
    } finally {
      if (state.authorReviewLocalProgressTimer) window.clearTimeout(state.authorReviewLocalProgressTimer);
      state.authorReviewLocalProgressTimer = null;
      state.authorReviewLocalProgress = null;
      state.authorReviewSaving = false;
      state.authorReviewPendingAction = '';
    }

    if (state.activeSection === 'validation') {
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
    }
  }

  async function pollLocalRevalidationProgress(generationId) {
    if (!state.authorReviewSaving || state.authorReviewPendingAction !== 'edit'
        || String(state.authorReviewGenerationId || '') !== String(generationId || '')) return;
    try {
      const result = await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/review/revalidate/progress`,
        { cache: 'no-store' }
      );
      if (result && (result.status === 'running' || result.status === 'completed')) {
        state.authorReviewLocalProgress = result;
        if (state.activeSection === 'validation') {
          paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
        }
      }
    } catch (_) {
      // The owning POST remains authoritative; transient polling failures do not alter cards.
    }
    if (state.authorReviewSaving && state.authorReviewPendingAction === 'edit') {
      state.authorReviewLocalProgressTimer = window.setTimeout(
        () => pollLocalRevalidationProgress(generationId), 1200
      );
    }
  }

  async function pollProviderGenerationProgress(idempotencyKey) {
    if (!state.generationExecuting || !idempotencyKey) return;
    try {
      const result = await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/generation/execute/progress`,
        { cache: 'no-store', headers: { 'Idempotency-Key': idempotencyKey } }
      );
      if (result && (result.status === 'running' || result.status === 'completed')) {
        state.authorReviewGenerationProgress = result;
        if (state.activeSection === 'validation') {
          paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
        } else if (state.activeSection === 'generation') {
          paintWorkspaceGenerationProgress();
        }
      }
    } catch (_) {
      // The owning generation POST remains authoritative.
    }
    if (state.generationExecuting) {
      state.authorReviewGenerationProgressTimer = window.setTimeout(
        () => pollProviderGenerationProgress(idempotencyKey), 1200
      );
    }
  }

  async function pollProviderEscalationProgress(generationId) {
    if (!state.authorReviewSemanticValidationRunning || !generationId) return;
    try {
      const result = await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/semantic-validation/progress`,
        { cache: 'no-store' }
      );
      if (result && result.status === 'running') {
        state.authorReviewEscalationProgress = result;
        if (state.activeSection === 'validation') {
          paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
        }
      }
    } catch (_) {
      // The owning provider audit POST remains authoritative.
    }
    if (state.authorReviewSemanticValidationRunning) {
      state.authorReviewEscalationProgressTimer = window.setTimeout(
        () => pollProviderEscalationProgress(generationId), 1200
      );
    }
  }

  function localSemanticValidationMessage(result) {
    const value = result && typeof result === 'object' ? result : {};
    const status = String(value.status || '').toLowerCase();
    if (status === 'completed') {
      return value.idempotent_replay
        ? 'Local semantic validation was replayed for this exact policy and model. No billable authoring model was called.'
        : 'Locally revalidated with Ollama against the current policy and model. No billable authoring model was called.';
    }
    if (status === 'in_progress') return 'Local semantic validation is already in progress. No billable authoring model was called.';
    if (status === 'not_required') return 'No eligible local semantic rules required evaluation. No billable authoring model was called.';
    if (status === 'unavailable') return `${String(value.author_message || 'Local validator unavailable—no semantic cards were updated.')} ${String(value.message || value.reason || 'unknown reason')}. No billable authoring model was called.`;
    if (status === 'skipped') return `Local semantic validation was skipped: ${String(value.reason || 'candidate not reviewable')}. No billable authoring model was called.`;
    return 'Local semantic validation returned no execution status. No billable authoring model was called.';
  }

  async function submitApprovedContinuityCommit() {
    const generationId = String(state.authorReviewGenerationId || '').trim();
    if (!generationId || state.approvedContinuitySaving) return;

    const continuity = state.authorReviewContinuity || {};
    if (continuity.status !== 'ready' || continuity.commit_ready !== true) return;

    const missingRequired = approvedContinuityState.missingRequired(
      continuity,
      state.authorReviewContinuitySelection
    );
    if (missingRequired.length) {
      state.approvedContinuityError = 'A required event verified in the accepted prose must remain selected. Restore it, or reopen the chapter if the event should not be established.';
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
      window.setTimeout(() => document.getElementById('approved-continuity-required-warning')?.focus(), 0);
      return;
    }

    const established = (state.authorReviewContinuitySelection || []).map((key) => {
      const separator = key.indexOf('::');
      return {
        type: separator >= 0 ? key.slice(0, separator) : '',
        target_ref: separator >= 0 ? key.slice(separator + 2) : ''
      };
    }).filter((item) => item.type && item.target_ref);

    const confirmed = window.confirm(
      'Commit this author-accepted chapter to Approved Continuity? '
      + 'The checked events and reveals will become established story continuity and feed later Chapter Knowledge.'
    );
    if (!confirmed) return;

    state.approvedContinuitySaving = true;
    state.approvedContinuityError = '';
    paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});

    try {
      await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/approved-continuity/commit`,
        {
          method: 'POST',
          headers: {
            Accept: 'application/json',
            'Content-Type': 'application/json'
          },
          body: JSON.stringify({ established })
        }
      );
      state.authorReviewContinuity = await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/approved-continuity`,
        { cache: 'no-store' }
      );
      state.authorReviewContinuitySelection = [];
      setLog('Approved Continuity committed. Story eligibility and Chapter Knowledge now consume the integrity-validated continuity state.');
    } catch (error) {
      state.approvedContinuityError = error.message || String(error);
      setLog(`Approved Continuity could not be committed: ${state.approvedContinuityError}`);
    } finally {
      state.approvedContinuitySaving = false;
    }

    if (state.activeSection === 'validation') {
      paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
    }
  }

  function showApprovedContinuityReopenModal() {
    const generationId = String(state.authorReviewGenerationId || '').trim();
    const continuity = state.authorReviewContinuity || {};
    const core = continuity.approved_continuity || {};
    if (!generationId || core.reopen_allowed !== true || state.approvedContinuityReopening) return;

    document.getElementById('approved-continuity-reopen-modal')?.remove();
    const modal = document.createElement('div');
    modal.id = 'approved-continuity-reopen-modal';
    modal.className = 'workspace-modal-backdrop';
    modal.innerHTML = `
      <div class="workspace-modal-card" role="dialog" aria-modal="true" aria-labelledby="approved-continuity-reopen-title">
        <h3 id="approved-continuity-reopen-title">Reopen Latest Chapter</h3>
        <p>This opens a documented correction cycle. The prior acceptance and continuity commit remain in the ledger as superseded history. Reopening is not billable.</p>
        <label class="chapter-planner-field">
          Correction type
          <select id="approved-continuity-reopen-mode">
            <option value="text_correction">Text correction only</option>
            <option value="planner_and_text_correction">Chapter Plan and text correction</option>
          </select>
        </label>
        <label class="chapter-planner-field">
          Reason for reopening
          <textarea id="approved-continuity-reopen-reason" rows="4" maxlength="2000" placeholder="Describe the correction and why it is needed."></textarea>
        </label>
        <div class="workspace-warning-note"><strong>After reopening:</strong> Revalidate the corrected text, accept it, and commit Approved Continuity again. New chapter generation stays blocked during correction.</div>
        <div id="approved-continuity-reopen-error" class="workspace-error-note" role="alert" hidden></div>
        <div class="workspace-action-row">
          <button type="button" id="approved-continuity-reopen-confirm" class="primary-action">Reopen Chapter</button>
          <button type="button" id="approved-continuity-reopen-cancel" class="secondary-action">Cancel</button>
        </div>
      </div>`;
    document.body.appendChild(modal);
    modal.querySelector('#approved-continuity-reopen-cancel')?.addEventListener('click', () => modal.remove());
    let submitStarted = false;
    modal.querySelector('#approved-continuity-reopen-confirm')?.addEventListener('click', async () => {
      if (submitStarted || state.approvedContinuityReopening) return;
      const confirmButton = modal.querySelector('#approved-continuity-reopen-confirm');
      const cancelButton = modal.querySelector('#approved-continuity-reopen-cancel');
      const errorNode = modal.querySelector('#approved-continuity-reopen-error');
      const mode = String(modal.querySelector('#approved-continuity-reopen-mode')?.value || 'text_correction');
      const reason = String(modal.querySelector('#approved-continuity-reopen-reason')?.value || '').trim();
      if (reason.length < 10) {
        state.approvedContinuityError = 'Enter at least 10 characters explaining why this chapter must be reopened.';
        if (errorNode) {
          errorNode.textContent = state.approvedContinuityError;
          errorNode.hidden = false;
        }
        modal.querySelector('#approved-continuity-reopen-reason')?.focus();
        return;
      }
      submitStarted = true;
      state.approvedContinuityReopening = true;
      state.approvedContinuityError = '';
      if (errorNode) {
        errorNode.textContent = '';
        errorNode.hidden = true;
      }
      if (confirmButton) {
        confirmButton.disabled = true;
        confirmButton.textContent = 'Opening Chapter…';
      }
      if (cancelButton) cancelButton.disabled = true;
      const reopenId = `reopen_${window.crypto?.randomUUID ? window.crypto.randomUUID().replace(/-/g, '') : `${Date.now()}_${Math.random().toString(16).slice(2)}`}`;
      try {
        await apiFetch(
          `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/approved-continuity/reopen`,
          {
            method: 'POST',
            headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
            body: JSON.stringify({ reopen_id: reopenId, reason, mode })
          }
        );
        modal.remove();
        state.authorLibrary = null;
        await ensureAuthorLibrary(true);
        await loadAuthorReviewGeneration(generationId, { render: false });
        setLog('Chapter reopened. Make the correction, Save & Revalidate, accept the draft, and approve continuity again.');
      } catch (error) {
        const detail = String(error.message || error || '').trim();
        state.approvedContinuityError = detail
          ? `Italus could not reopen this chapter: ${detail}`
          : 'Italus could not reopen this chapter. Review the correction type and reason, then try again.';
        if (errorNode) {
          errorNode.textContent = state.approvedContinuityError;
          errorNode.hidden = false;
        }
        setLog(state.approvedContinuityError);
        submitStarted = false;
        if (confirmButton) {
          confirmButton.disabled = false;
          confirmButton.textContent = 'Reopen Chapter';
        }
        if (cancelButton) cancelButton.disabled = false;
      } finally {
        state.approvedContinuityReopening = false;
        if (state.activeSection === 'validation') {
          paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
        }
      }
    });
  }

  function showApprovedContinuityScopeChangeModal() {
    document.getElementById('approved-continuity-reopen-modal')?.remove();
    const modal = document.createElement('div');
    modal.id = 'approved-continuity-reopen-modal';
    modal.className = 'workspace-modal-backdrop';
    modal.innerHTML = `
      <div class="workspace-modal-card" role="dialog" aria-modal="true" aria-labelledby="approved-continuity-scope-title">
        <h3 id="approved-continuity-scope-title">Expand Correction Scope</h3>
        <p>The original text-only reopening remains in the audit history. This adds permission to amend the Chapter Plan during the same correction cycle.</p>
        <label class="chapter-planner-field">
          Reason for changing scope
          <textarea id="approved-continuity-scope-reason" rows="4" maxlength="2000" placeholder="Explain why the Chapter Plan must also change."></textarea>
        </label>
        <div class="workspace-warning-note"><strong>Still blocked:</strong> New generation remains unavailable until the corrected draft is revalidated, accepted, and recommitted to Approved Continuity.</div>
        <div class="workspace-action-row">
          <button type="button" id="approved-continuity-scope-confirm" class="primary-action">Expand Scope</button>
          <button type="button" id="approved-continuity-scope-cancel" class="secondary-action">Cancel</button>
        </div>
      </div>`;
    document.body.appendChild(modal);
    modal.querySelector('#approved-continuity-scope-cancel')?.addEventListener('click', () => modal.remove());
    modal.querySelector('#approved-continuity-scope-confirm')?.addEventListener('click', () => {
      const reason = String(modal.querySelector('#approved-continuity-scope-reason')?.value || '').trim();
      if (reason.length < 10) {
        state.approvedContinuityError = 'Enter at least 10 characters explaining the Chapter Plan scope change.';
        modal.querySelector('#approved-continuity-scope-reason')?.focus();
        return;
      }
      modal.remove();
      void expandApprovedContinuityReopenScope(reason);
    });
  }

  async function expandApprovedContinuityReopenScope(explanation) {
    const generationId = String(state.authorReviewGenerationId || '').trim();
    const continuity = state.authorReviewContinuity || {};
    const core = continuity.approved_continuity || {};
    const reopening = continuity.reopening || core.generation_reopening || {};
    const reopenId = String(reopening.reopen_id || '').trim();
    if (!generationId || !reopenId || reopening.mode !== 'text_correction' || state.approvedContinuityScopeChanging) return;
    explanation = String(explanation || '').trim();
    if (explanation.length < 10) return;
    state.approvedContinuityScopeChanging = true;
    state.approvedContinuityError = '';
    paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
    const scopeChangeId = `scope_${window.crypto?.randomUUID ? window.crypto.randomUUID().replace(/-/g, '') : `${Date.now()}_${Math.random().toString(16).slice(2)}`}`;
    try {
      await apiFetch(
        `/api/provider/projects/${encodeURIComponent(projectId)}/generation/${encodeURIComponent(generationId)}/approved-continuity/reopen/scope`,
        {
          method: 'POST',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
          body: JSON.stringify({
            reopen_id: reopenId,
            scope_change_id: scopeChangeId,
            reason: explanation,
            mode: 'planner_and_text_correction'
          })
        }
      );
      state.authorLibrary = null;
      await ensureAuthorLibrary(true);
      await loadAuthorReviewGeneration(generationId, { render: false });
      setLog('Correction scope expanded. Chapter Plan and text changes are permitted; generation remains blocked.');
    } catch (error) {
      state.approvedContinuityError = error.message || String(error);
      setLog(`Correction scope could not be expanded: ${state.approvedContinuityError}`);
    } finally {
      state.approvedContinuityScopeChanging = false;
      if (state.activeSection === 'validation') {
        paintAuthorReviewPanel((state.bootstrap || {}).manifest || {}, state.bootstrap || {});
      }
    }
  }

  function renderExportReadinessPanel(manifest, context, bootstrap) {
    setHeading('Export Readiness');

    const projectIdValue = (manifest && manifest.project_id) || projectId || '<project_id>';
    const exportRoot = `data/projects/${projectIdValue}/exports/`;
    const exportChecks = [
      {
        label: 'Manuscript Export',
        status: 'Pending',
        detail: 'Full manuscript export waits for project-local generated content.'
      },
      {
        label: 'Chapter Export',
        status: 'Pending',
        detail: 'Chapter export waits for project-scoped chapter and scene records.'
      },
      {
        label: 'Metadata Export',
        status: 'Pending',
        detail: 'Project metadata export is not wired to the workspace yet.'
      },
      {
        label: 'Export Storage',
        status: 'Pending',
        detail: `Future export output location: ${exportRoot}`
      }
    ];

    mainPanel.innerHTML = `
      <div class="workspace-content workspace-validation-export-readiness-20260708 workspace-validation-export-contrast-fix-20260708">
        <p class="placeholder">
          Read-only export readiness panel. This page shows what must be connected before project exports can be produced.
        </p>

        <section class="workspace-panel">
          <h3>Export Pipeline Status</h3>
          <dl class="workspace-definition-list">
            ${definition('Project ID', projectIdValue)}
            ${definition('Exports', bootstrap && bootstrap.exports_enabled ? 'Enabled' : 'Locked')}
            ${definition('Runtime Ready', bootstrap && bootstrap.runtime_ready ? 'Ready' : 'Not ready')}
            ${definition('Generation', bootstrap && bootstrap.generation_enabled ? 'Enabled' : 'Locked')}
          </dl>
          <div class="workspace-disabled-note">
            No files are exported from this workspace.
          </div>
        </section>

        <section class="workspace-panel">
          <h3>Export Readiness Gates</h3>
          <div class="workspace-readiness-grid">
            ${exportChecks.map(readinessCard).join('')}
          </div>
        </section>

        <section class="workspace-panel">
          <h3>Export Boundary</h3>
          <div class="workspace-lock-grid">
            ${lockCard('Build Manuscript Files', 'Blocked')}
            ${lockCard('Write Export Files', 'Blocked')}
            ${lockCard('Download Package', 'Blocked')}
            ${lockCard('Publish Output', 'Blocked')}
          </div>
          <div class="workspace-disabled-note">
            Export remains locked until generated content, validation results, and output storage are migrated.
          </div>
        </section>
      </div>
    `;
  }

  function readinessCard(item) {
    return `
      <article class="workspace-readiness-card">
        <header>
          <strong>${escapeHtml(item.label)}</strong>
          <span>${escapeHtml(item.status)}</span>
        </header>
        <p>${escapeHtml(item.detail)}</p>
      </article>
    `;
  }


  async function renderProviderStatusPanel(manifest, bootstrap) {
    setHeading('Provider Configuration Status');
    mainPanel.innerHTML = `
      <div class="workspace-content">
        <p class="placeholder">Loading authoritative provider configuration…</p>
      </div>
    `;

    let providerSummary;
    try {
      providerSummary = await loadProviderWorkspaceSummary();
    } catch (error) {
      if (state.activeSection !== 'provider_status') return;
      mainPanel.innerHTML = `
        <div class="workspace-content">
          <div class="workspace-disabled-note">Provider status could not be loaded: ${escapeHtml(error.message || String(error))}</div>
        </div>
      `;
      return;
    }
    if (state.activeSection !== 'provider_status') return;

    const binding = providerSummary.binding || null;
    const providers = Array.isArray(providerSummary.provider_catalog)
      ? providerSummary.provider_catalog
      : [];
    const cards = providers.map((provider) => providerStatusCard(provider, providerSummary)).join('');
    const providerLabel = binding ? boundProviderLabel(providerSummary) : 'Not bound';
    const modelLabel = binding ? (binding.model_id || '—') : 'Not bound';
    const lock = providerSummary.binding_lock || {};
    const execution = providerSummary.execution || {};
    const providerExecutionAllowed = execution.provider_execution_allowed === true;

    mainPanel.innerHTML = `
      <div class="workspace-content workspace-provider-status-panel workspace-provider-author-view-cleanup-20260708">
        <p class="placeholder">
          Read-only provider status from the same Provider 33.1 authority used by Provider Settings.
          This page does not return API keys, call providers, or enable generation.
        </p>

        <section class="workspace-panel workspace-provider-summary">
          <h3>Project Provider Status</h3>
          <div class="workspace-provider-summary-grid">
            ${statCard('Bound Provider', providerLabel)}
            ${statCard('Bound Model', modelLabel)}
            ${statCard('Provider Lock', lock.locked ? 'Locked after usage' : 'Changeable before usage')}
            ${statCard('Provider Execution', providerExecutionAllowed ? 'Available' : 'Blocked')}
          </div>
          <div class="workspace-disabled-note">
            ${providerExecutionAllowed
              ? 'Project-local provider execution capability is available. This status panel never calls a provider; credentials and Generation Readiness are checked separately.'
              : escapeHtml(execution.reason || 'Project-local provider execution capability is unavailable.')}
          </div>
        </section>

        <section class="workspace-panel">
          <h3>Provider Catalog</h3>
          <div class="workspace-provider-grid">
            ${cards || '<p class="placeholder">No provider catalog entries are available.</p>'}
          </div>
        </section>

        <div class="workspace-disabled-note">
          Italus shows credential status only. API-key values are never shown in Workspace.
        </div>
      </div>
    `;
  }

  function boundProviderLabel(providerSummary) {
    const binding = (providerSummary && providerSummary.binding) || {};
    const providerId = String(binding.provider_id || '').toLowerCase();
    const catalog = Array.isArray(providerSummary && providerSummary.provider_catalog)
      ? providerSummary.provider_catalog
      : [];
    const provider = catalog.find(
      (item) => String((item && item.provider_id) || '').toLowerCase() === providerId
    );
    return provider
      ? String(provider.label || provider.provider_id || 'Unknown Provider')
      : labelFor(providerId || 'Unknown Provider');
  }

  function providerStatusCard(provider, providerSummary) {
    const providerId = String((provider && provider.provider_id) || '').toLowerCase();
    const binding = (providerSummary && providerSummary.binding) || {};
    const selected = providerId && providerId === String(binding.provider_id || '').toLowerCase();
    const profiles = Array.isArray(providerSummary && providerSummary.configured_profiles)
      ? providerSummary.configured_profiles
      : [];
    const configured = profiles.some(
      (profile) => String((profile && profile.provider_id) || '').toLowerCase() === providerId
    );
    const enabled = Boolean(provider && provider.configuration_enabled);
    const executionEnabled = Boolean(provider && provider.execution_enabled);
    const badge = selected
      ? 'BOUND'
      : !enabled
        ? 'EXPERIMENTAL / DISABLED'
        : configured
          ? 'CONFIGURED'
          : 'AVAILABLE';
    const useLabel = selected
      ? 'Bound to this project'
      : !enabled
        ? 'Not available for project binding'
        : configured
          ? 'Configured profile available'
          : 'Profile not configured';

    return `
      <article class="workspace-provider-card ${selected ? 'selected' : ''}">
        <header>
          <strong>${escapeHtml((provider && provider.label) || providerId || 'Unknown Provider')}</strong>
          ${statusBadge(badge)}
        </header>
        <p>${escapeHtml(
          enabled
            ? (executionEnabled
              ? 'Direct provider configuration and project-local execution capability are available. Credential and Generation Readiness checks remain separate.'
              : 'Direct provider configuration is available, but project-local execution capability is blocked.')
            : 'Experimental placeholder only. Configuration and execution are disabled.'
        )}</p>
        <dl class="workspace-definition-list compact">
          ${definition('Workspace Use', useLabel)}
          ${definition('Credential Status', labelFor((provider && provider.credential_status) || 'unknown'))}
          ${definition('Model Catalog', labelFor((provider && provider.model_catalog_status) || 'not loaded'))}
          ${definition('Execution Capability', executionEnabled ? 'Available' : 'Unavailable')}
        </dl>
      </article>
    `;
  }

  function renderArchiveView(manifest, wizard) {
    setHeading('Archive');
    mainPanel.innerHTML = `
      <div class="workspace-content">
        <p class="placeholder">
          Project archiving is not available yet. No project data is changed from this page.
        </p>
        <dl class="workspace-definition-list">
          ${definition('Project', manifest.project_name)}
          ${definition('Project Status', lifecycleLabel(manifest.lifecycle_state), { humanReadable: true })}
        </dl>
        <details class="workspace-technical-details">
          <summary>Technical Details</summary>
          <dl class="workspace-definition-list compact">
            ${definition('Workspace Access', wizard && wizard.can_enter_workspace ? 'Open' : 'Blocked')}
            ${definition('Resume Target', labelFor(wizard && wizard.resume_target), { humanReadable: true })}
          </dl>
        </details>
        <div class="workspace-disabled-note">Archive controls will be added after the project lifecycle workflow is finalized.</div>
      </div>
    `;
  }

  function renderDisabled(title, reason) {
    setHeading(title);
    mainPanel.innerHTML = `
      <div class="workspace-content workspace-navigation-detail-20260707">
        <p class="placeholder">${escapeHtml(reason)}</p>
        ${runtimeLockPanel(state.bootstrap || {})}
        <div class="workspace-disabled-note">
          This feature is intentionally unavailable until the related writing workflow is ready.
        </div>
      </div>
    `;
  }


  function friendlyNumericIdentifier(value, prefix) {
    const raw = String(value || '').trim();
    const pattern = new RegExp(`^${prefix}_(\\d+)$`, 'i');
    const match = raw.match(pattern);

    if (!match) {
      return labelFor(raw || '—');
    }

    return `${labelFor(prefix)} ${Number(match[1])}`;
  }

  function friendlyChapterIdentifier(value) {
    const raw = String(value || '').trim();
    const match = raw.match(/^BOOK_(\d+)_CH_(\d+)$/i);

    if (!match) {
      return labelFor(raw || '—');
    }

    return `Book ${Number(match[1])}, Chapter ${Number(match[2])}`;
  }

  function chapterBookLabel(record) {
    const numberValue = Number(record && record.book_number);
    const idMatch = String(
      (record && record.book_id) || ''
    ).match(/BOOK_(\d+)/i);
    const parsedNumber = idMatch ? Number(idMatch[1]) : 0;
    const bookNumber = Number.isFinite(numberValue) && numberValue > 0
      ? numberValue
      : parsedNumber;
    const title = String(
      (record && record.book_title) || ''
    ).trim();

    if (bookNumber && title) {
      return `Book ${bookNumber}: ${title}`;
    }

    if (bookNumber) {
      return `Book ${bookNumber}`;
    }

    if (title) {
      return title;
    }

    return friendlyNumericIdentifier(
      record && record.book_id,
      'BOOK'
    );
  }

  function formatCell(value) {
    if (Array.isArray(value)) {
      return value.join(', ');
    }
    if (value && typeof value === 'object') {
      return JSON.stringify(value);
    }
    return value === undefined || value === null || value === '' ? '—' : String(value);
  }


  function readinessGate(label, status, detail) {
    const normalized = String(status || '').toLowerCase();
    return `
      <article class="workspace-readiness-gate ${normalized}">
        <div>
          <strong>${escapeHtml(label)}</strong>
          <span>${escapeHtml(detail)}</span>
        </div>
        <em>${escapeHtml(status)}</em>
      </article>
    `;
  }

  function runtimeLockPanel(bootstrap) {
    const runtimeReady = Boolean(bootstrap.runtime_ready);
    const generationEnabled = Boolean(bootstrap.generation_enabled);
    const validationEnabled = Boolean(bootstrap.validation_enabled);
    const exportsEnabled = Boolean(bootstrap.exports_enabled);
    const capability = (bootstrap && bootstrap.production_runtime_capability) || {};
    const readOnly = Boolean(bootstrap && bootstrap.read_only);

    return `
      <section class="workspace-panel workspace-runtime-lock-panel">
        <h3>Production Runtime</h3>
        <p>
          Project-local production generation is ${generationEnabled ? 'available' : (readOnly ? 'installed but read-only for this project' : 'not currently available')}.
          Book/chapter execution remains governed by Generation Readiness. Export is a separate capability.
        </p>
        <div class="workspace-lock-grid">
          ${lockCard('Project-local Runtime Storage', runtimeReady ? 'Ready' : 'Blocked')}
          ${lockCard('Prompt Builder Routing', capability.prompt_builder_ready ? 'Project-local' : 'Blocked')}
          ${lockCard('Provider Execution Boundary', capability.provider_execution_ready ? 'Migrated' : 'Blocked')}
          ${lockCard('Generation Execution', generationEnabled ? 'Available' : (readOnly ? 'Read-only' : 'Blocked'))}
          ${lockCard('Validation Runtime', validationEnabled ? 'Enabled' : 'Disabled')}
          ${lockCard('Export Pipeline', exportsEnabled ? 'Enabled' : 'Locked')}
        </div>
        ${renderRuntimeReadinessGateMap(bootstrap)}
      </section>
    `;
  }


  function renderRuntimeReadinessGateMap(bootstrap) {
    const gates = Array.isArray(bootstrap.runtime_readiness_gates) && bootstrap.runtime_readiness_gates.length
      ? bootstrap.runtime_readiness_gates
      : fallbackRuntimeReadinessGates(bootstrap);

    return `
      <section class="workspace-runtime-gate-map workspace-runtime-readiness-gate-map-20260707">
        <header>
          <h3>Production Capability Map</h3>
          <p>Read-only migration capability map. It does not replace per-book/chapter Generation Readiness.</p>
        </header>
        <div class="workspace-runtime-gate-grid">
          ${gates.map(runtimeReadinessGateCard).join('')}
        </div>
      </section>
    `;
  }

  function fallbackRuntimeReadinessGates(bootstrap) {
    const runtimeReady = Boolean(bootstrap.runtime_ready);
    const generationEnabled = Boolean(bootstrap.generation_enabled);
    const validationEnabled = Boolean(bootstrap.validation_enabled);
    const exportsEnabled = Boolean(bootstrap.exports_enabled);
    const capability = (bootstrap && bootstrap.production_runtime_capability) || {};
    const readOnly = Boolean(bootstrap && bootstrap.read_only);

    return [
      {
        label: 'Project Lifecycle',
        status: 'ready',
        owner: 'workspace service',
        reason: readOnly ? 'Archived project is available in read-only workspace mode.' : 'Project is allowed to enter the workspace shell.',
        next_step: readOnly ? 'Keep archived project actions read-only.' : 'Use Generation Readiness for a selected book/chapter.'
      },
      {
        label: 'Canon Approval',
        status: 'ready',
        owner: 'canon setup',
        reason: 'Canon approval is complete for workspace access.',
        next_step: 'Per-position freshness remains enforced by Generation Readiness.'
      },
      {
        label: 'Project-local Runtime Storage',
        status: runtimeReady ? 'ready' : 'blocked',
        owner: 'runtime storage service',
        reason: runtimeReady ? 'Project-local runtime storage is available.' : 'Project-local runtime storage is not ready.',
        next_step: runtimeReady ? 'No migration action is required.' : 'Initialize/repair project-local runtime storage before generation.'
      },
      {
        label: 'Prompt Builder Routing',
        status: capability.prompt_builder_ready ? 'ready' : 'blocked',
        owner: 'generation control',
        reason: capability.prompt_builder_ready ? 'Production prompt construction is project-local.' : 'Project-local Prompt Builder routing is unavailable.',
        next_step: 'No legacy prompt fallback is permitted.'
      },
      {
        label: 'AI Provider Execution Boundary',
        status: capability.provider_execution_ready ? 'ready' : 'blocked',
        owner: 'provider execution service',
        reason: capability.provider_execution_ready
          ? 'The migrated provider execution boundary is available; provider credentials are checked separately.'
          : 'The migrated provider execution boundary is unavailable.',
        next_step: 'Provider/model/credential validity is checked before execution.'
      },
      {
        label: 'Validation Runtime',
        status: validationEnabled ? 'ready' : 'blocked',
        owner: 'validation service',
        reason: validationEnabled ? 'Structured validation is integrated.' : 'Validation runtime is unavailable for this project.',
        next_step: 'Generated candidates still require Author Review.'
      },
      {
        label: 'Export Pipeline',
        status: exportsEnabled ? 'ready' : 'blocked',
        owner: 'export workflow',
        reason: exportsEnabled ? 'Exports are enabled.' : 'Workspace exports remain unavailable.',
        next_step: 'Export does not block project-local generation.'
      },
      {
        label: 'Generation Capability',
        status: generationEnabled ? 'ready' : 'blocked',
        owner: 'generation control',
        reason: generationEnabled
          ? 'Project-local production generation capability is available.'
          : (readOnly ? 'Generation is installed but archived projects are read-only.' : 'Project-local generation capability is unavailable.'),
        next_step: generationEnabled
          ? 'Select a book/chapter and run Generation Readiness before any provider call.'
          : 'Resolve the blocking production capability state before generation.'
      }
    ];
  }

  function runtimeReadinessGateCard(gate) {
    const status = String(gate.status || 'locked').toLowerCase();
    const normalized = ['ready', 'blocked', 'locked'].includes(status) ? status : 'locked';
    const gateLabel = gate.label || gate.id || 'Runtime Gate';
    const targetSection = runtimeGateTargetSection(gateLabel);
    const targetLabel = labelFor(targetSection);

    return `
      <article class="workspace-runtime-gate-card workspace-gate-panel-navigation-v2-20260708 ${escapeHtml(normalized)}">
        <header>
          <strong>${escapeHtml(gateLabel)}</strong>
          ${statusBadge((gate.status || 'locked').toUpperCase())}
        </header>
        <em>${escapeHtml(gate.owner || 'unassigned')}</em>
        <p>${escapeHtml(gate.reason || 'No reason provided.')}</p>
        <small>Next: ${escapeHtml(gate.next_step || gate.nextStep || 'No next step defined.')}</small>
        <div class="workspace-runtime-gate-navigation" aria-label="Read-only navigation target">
          <span>Navigation target: ${escapeHtml(targetLabel)}</span>
          <button
            type="button"
            class="workspace-runtime-gate-link"
            data-runtime-gate-section="${escapeHtml(targetSection)}"
            data-runtime-gate-label="${escapeHtml(gateLabel)}"
            data-runtime-gate-target-label="${escapeHtml(targetLabel)}"
          >
            Open panel: ${escapeHtml(targetLabel)}
          </button>
        </div>
      </article>
    `;
  }

  function runtimeGateTargetSection(label) {
    const normalizedLabel = String(label || '').toLowerCase();

    if (normalizedLabel.includes('canon')) return 'canon_dashboard';
    if (normalizedLabel.includes('storage')) return 'runtime_storage_preview';
    if (normalizedLabel.includes('provider')) return 'provider_status';
    if (normalizedLabel.includes('validation')) return 'validation';
    if (normalizedLabel.includes('export')) return 'output';

    return 'dashboard';
  }


  function lockCard(label, value) {
    return `
      <article class="workspace-lock-card">
        <span>${escapeHtml(label)}</span>
        <strong>${escapeHtml(value)}</strong>
      </article>
    `;
  }

  function statusBadge(value) {
    return `<span class="workspace-status-badge">${escapeHtml(value || '—')}</span>`;
  }




  function renderNoProject() {
    setHeading('Workspace');
    if (modeLabel) modeLabel.textContent = 'No Project';
    if (mainPanel) {
      mainPanel.innerHTML = `
        <p class="placeholder">
          No project_id was provided. Return to Existing Projects and open a workspace-ready project.
        </p>
      `;
    }
    setLog('No project was selected. Return to Existing Projects and open a workspace-ready project.');
  }

  function renderError(message) {
    setHeading('Workspace Error');
    if (mainPanel) {
      mainPanel.innerHTML = `<p class="placeholder workspace-error">${escapeHtml(message)}</p>`;
    }
  }

  function packetMatchesCanonIds(canonId, canonIds) {
    const normalized = String(canonId || '');
    return canonIds.some((expectedId) => {
      const expected = String(expectedId || '');
      return normalized === expected || normalized.startsWith(`${expected}_`);
    });
  }

  function packetStatusRow(packet) {
    return `
      <tr>
        <td>${escapeHtml(packet.canon_id || '—')}</td>
        <td>${escapeHtml(packet.status || '—')}</td>
        <td>${packet.required ? 'Required' : 'Optional'}</td>
        <td>${escapeHtml(packet.relative_path || '—')}</td>
        <td>${escapeHtml(packet.description || '—')}</td>
      </tr>
    `;
  }

  function referenceRow(canonId, ref) {
    if (!ref) {
      return `
        <tr>
          <td>${escapeHtml(canonId)}</td>
          <td>—</td>
          <td>—</td>
          <td>No approved reference found.</td>
        </tr>
      `;
    }

    const files = Array.isArray(ref.source_files)
      ? ref.source_files.map((file) => escapeHtml(file.display_path || file.relative_path || '')).join('<br>')
      : '—';

    return `
      <tr>
        <td>${escapeHtml(canonId)}</td>
        <td>${escapeHtml(ref.approval_type || '—')}</td>
        <td>${escapeHtml(ref.role || '—')}</td>
        <td>${files || '—'}</td>
      </tr>
    `;
  }

  async function apiFetch(url, options) {
    const response = await fetch(url, Object.assign({
      method: 'GET',
      headers: { Accept: 'application/json' }
    }, options || {}));

    const text = await response.text();
    let payload = {};
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch (error) {
        throw new Error(`Invalid JSON response from ${url}`);
      }
    }

    if (!response.ok) {
      const detail = payload.detail;
      const validationMessages = Array.isArray(detail)
        ? detail.map((item) => String((item && item.msg) || '').trim()).filter(Boolean)
        : [];
      const message = validationMessages.length
        ? validationMessages.join(' ')
        : payload.detail && typeof payload.detail === 'object'
          ? String(payload.detail.message || payload.detail.code || response.statusText || 'Request failed')
          : String(detail || response.statusText || 'Request failed');
      const requestError = new Error(message);
      requestError.detail = detail && typeof detail === 'object' ? detail : null;
      requestError.code = String((requestError.detail && requestError.detail.code) || '');
      requestError.httpStatus = response.status;
      throw requestError;
    }

    return payload;
  }

  function setHeading(value) {
    if (heading) heading.textContent = value;
  }

  function setLog(value) {
    if (runtimeLog) runtimeLog.textContent = value;
  }

  function setText(id, value) {
    const node = document.getElementById(id);
    if (node) node.textContent = value;
  }

  function flattenMenu(groups) {
    const result = {};
    groups.forEach((group) => {
      (group.items || []).forEach((item) => {
        result[item.menu_id] = item;
      });
    });
    return result;
  }

  function statCard(label, value, options = {}) {
    const valueClass = options.humanReadable ? ' class="human-readable-value"' : '';
    return `
      <article class="workspace-stat-card">
        <span>${escapeHtml(label)}</span>
        <strong${valueClass}>${escapeHtml(value)}</strong>
      </article>
    `;
  }

  function definition(label, value, options = {}) {
    const valueClass = options.humanReadable ? ' class="human-readable-value"' : '';
    return `<div><dt>${escapeHtml(label)}</dt><dd${valueClass}>${escapeHtml(value)}</dd></div>`;
  }

  function table(headers, rows) {
    return `
      <div class="workspace-table-wrap">
        <table class="workspace-table">
          <thead>
            <tr>${headers.map((header) => `<th>${escapeHtml(header)}</th>`).join('')}</tr>
          </thead>
          <tbody>${rows || `<tr><td colspan="${headers.length}">No data available.</td></tr>`}</tbody>
        </table>
      </div>
    `;
  }

  function chapterDecoratorOptions() {
    return [
      ['none', 'None'],
      ['classic_flourish', 'Classic Flourish — ───── ✦ ─────'],
      ['botanical', 'Botanical — ───── ❦ ─────'],
      ['celestial', 'Celestial — ─── ✧ ✦ ✧ ───'],
      ['ornamental_diamond', 'Ornamental Diamond — ─── ◇ ◆ ◇ ───']
    ];
  }

  function chapterDecoratorValue(value) {
    const normalized = String(value || 'none').trim();
    return chapterDecoratorOptions().some(([candidate]) => candidate === normalized) ? normalized : 'none';
  }

  function chapterDecoratorGlyph(value) {
    return {
      classic_flourish: '───── ✦ ─────',
      botanical: '───── ❦ ─────',
      celestial: '─── ✧ ✦ ✧ ───',
      ornamental_diamond: '─── ◇ ◆ ◇ ───'
    }[chapterDecoratorValue(value)] || '';
  }

  function chapterMetadata(bookNumber, chapterNumber) {
    const current = (state.chapterPlan || {}).chapter || {};
    if (
      Number(current.book_number || state.chapterPlanBookNumber || 0) === Number(bookNumber)
      && Number(current.chapter_number || state.chapterPlanChapterNumber || 0) === Number(chapterNumber)
    ) {
      return {
        title: String(current.chapter_title || '').trim(),
        decorator: chapterDecoratorValue(current.chapter_decorator)
      };
    }
    const items = ((((state.authorLibrary || {}).universal || {}).chapters || {}).items || []);
    const item = items.find((chapter) =>
      Number(chapter.book_number || 0) === Number(bookNumber)
      && Number(chapter.chapter_number || 0) === Number(chapterNumber)
    ) || {};
    return {
      title: String(item.chapter_title || '').trim(),
      decorator: chapterDecoratorValue(item.chapter_decorator)
    };
  }

  function chapterCompactText(bookNumber, chapterNumber, explicitTitle = null, includeBook = true) {
    const metadata = chapterMetadata(bookNumber, chapterNumber);
    const title = explicitTitle == null ? metadata.title : String(explicitTitle || '').trim();
    const prefix = includeBook ? `Book ${Number(bookNumber) || 1}, ` : '';
    return `${prefix}Chapter ${Number(chapterNumber) || 1}${title ? ` · ${title}` : ''}`;
  }

  function chapterIdentityMarkup(bookNumber, chapterNumber, metadata = {}, variant = 'surface') {
    if (!Number(chapterNumber)) return '';
    const chapterTitle = String((metadata || {}).title || '').trim();
    const decorator = chapterDecoratorValue((metadata || {}).decorator || 'none');
    const glyph = chapterTitle ? chapterDecoratorGlyph(decorator) : '';
    return `
      <div class="chapter-identity chapter-identity-${escapeHtml(variant)}" data-book-number="${number(bookNumber)}" data-chapter-number="${number(chapterNumber)}">
        <span class="chapter-identity-number">CHAPTER ${number(chapterNumber)}</span>
        ${glyph ? `<span class="chapter-identity-decorator" aria-hidden="true">${escapeHtml(glyph)}</span>` : ''}
        ${chapterTitle ? `<span class="chapter-identity-title">${escapeHtml(chapterTitle)}</span>` : ''}
      </div>
    `;
  }

  function syncChapterTitlePreview() {
    const title = String(document.getElementById('chapter-plan-title')?.value || '').trim();
    const decorator = chapterDecoratorValue(document.getElementById('chapter-plan-decorator')?.value);
    const titleNode = document.getElementById('chapter-title-preview-name');
    const decoratorNode = document.getElementById('chapter-title-preview-decorator');
    if (titleNode) {
      titleNode.textContent = title;
      titleNode.hidden = !title;
    }
    if (decoratorNode) {
      decoratorNode.textContent = chapterDecoratorGlyph(decorator);
      decoratorNode.hidden = !title || decorator === 'none';
    }
  }

  function number(value) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed.toLocaleString() : '—';
  }

  function safeHttpUrl(value) {
    const raw = String(value || '').trim();
    if (!raw) return '';
    try {
      const parsed = new URL(raw);
      if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return '';
      return parsed.href;
    } catch (error) {
      return '';
    }
  }

  function formatMoney(value, currency) {
    const amount = Number(value);
    if (!Number.isFinite(amount)) return '—';
    const code = String(currency || 'USD').trim().toUpperCase() || 'USD';
    try {
      return new Intl.NumberFormat(undefined, {
        style: 'currency',
        currency: code,
        minimumFractionDigits: 2,
        maximumFractionDigits: amount > 0 && amount < 0.01 ? 6 : 2
      }).format(amount);
    } catch (error) {
      const digits = amount > 0 && amount < 0.01 ? 6 : 2;
      return `${code} ${amount.toFixed(digits)}`;
    }
  }

  const lifecycleLabels = {
    DRAFT_SETUP: 'Draft Setup',
    CANON_IN_PROGRESS: 'Canon Setup in Progress',
    READY_FOR_WORKSPACE: 'Ready for Workspace',
    ACTIVE: 'Active',
    ARCHIVED: 'Archived'
  };

  function lifecycleLabel(value) {
    const raw = String(value || '').trim();
    return lifecycleLabels[raw] || labelFor(raw || 'Unknown');
  }

  function providerProgressPhaseLabel(value) {
    const phase = String(value || '').trim();
    const labels = {
      preparing_provider_request: 'Preparing provider request',
      composition_started: 'Provider composition pass',
      composition_completed: 'Composition pass accepted',
      editorial_started: 'Provider editorial pass',
      editorial_completed: 'Editorial pass accepted',
      committing_provider_receipt: 'Committing generation receipt',
      local_validation: 'Italus validation',
      preparing_provider_audit: 'Preparing provider audit',
      provider_semantic_review: 'Provider validation batches',
      reconciling_provider_results: 'Reconciling exact evidence',
      committing_provider_receipt: 'Committing validation receipt',
      completed: 'Completed'
    };
    return labels[phase] || labelFor(phase || 'preparing_provider_request');
  }

  function labelFor(value) {
    return String(value || '')
      .replace(/_/g, ' ')
      .replace(/\b\w/g, (char) => char.toUpperCase());
  }

  function escapeHtml(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }
})();
