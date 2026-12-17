(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.ItalusValidationCardDetails = api;
})(typeof window !== 'undefined' ? window : globalThis, function () {
  function text(value) {
    return String(value == null ? '' : value).trim();
  }

  function humanize(value) {
    const words = text(value).replace(/_/g, ' ');
    return words ? words.charAt(0).toUpperCase() + words.slice(1) : '';
  }

  function labels(refs) {
    return (Array.isArray(refs) ? refs : [])
      .map((reference) => text((reference || {}).label))
      .filter(Boolean);
  }

  function describePass(item) {
    const card = item || {};
    const status = text(card.status).toUpperCase();
    if (status !== 'PASS' && status !== 'PASS_BY_AUTHOR') return null;

    const type = text(card.rule_type).toUpperCase();
    const parameters = card.parameters || {};
    const details = card.details || {};
    const rows = [];

    if (type === 'CHAPTER_RESTRICTION') {
      const rule = text(details.governing_rule || card.instruction);
      if (rule) rows.push({ label: 'Restriction', value: rule });
    } else if (type === 'FORBIDDEN_FUTURE_KNOWLEDGE') {
      const rule = text(details.governing_rule || card.instruction);
      if (rule) rows.push({ label: 'Reveal boundary', value: rule });
    } else if (type === 'REQUIRED_PARTICIPANTS') {
      const required = labels(parameters.required_participant_refs);
      if (required.length) rows.push({ label: 'Required participants', value: required.join('; ') });
    } else if (type === 'REQUIRED_LOCATIONS') {
      const required = labels(parameters.required_location_refs);
      if (required.length) rows.push({
        label: required.length === 1 ? 'Required location' : 'Required locations',
        value: required.join('; ')
      });
      if ((parameters.location_scope_policy || {}).inherit_unnamed_sublocations === true) {
        rows.push({
          label: 'Location behavior',
          value: 'Surrounding settings inherit the selected parent location until the prose explicitly moves elsewhere.'
        });
      }
    } else if (type === 'POV_CONTRACT') {
      const pov = text(parameters.pov_type_label) || humanize(parameters.pov_type);
      const style = text(parameters.omniscient_style_label) || humanize(parameters.omniscient_style);
      const interiorAccess = humanize(parameters.interior_access);
      const authorized = labels(parameters.character_refs);
      const headHopping = humanize(parameters.head_hopping);
      if (pov) rows.push({ label: 'POV', value: pov });
      if (style) rows.push({ label: 'Style', value: style });
      if (interiorAccess) rows.push({ label: 'Interior access', value: interiorAccess });
      if (authorized.length) rows.push({
        label: authorized.length === 1 ? 'Authorized interior character' : 'Authorized interior characters',
        value: authorized.join('; ')
      });
      if (headHopping) rows.push({ label: 'Head-hopping', value: headHopping });
    } else if (type === 'CHAPTER_DIRECTION') {
      const development = humanize(parameters.development_type);
      if (development) rows.push({ label: 'Development', value: development });
      (Array.isArray(parameters.components) ? parameters.components : []).forEach((component) => {
        const label = text((component || {}).author_label);
        const requirement = text((component || {}).requirement);
        if (label && requirement) rows.push({ label, value: requirement });
      });
    }

    return rows.length ? {
      summary: type === 'CHAPTER_DIRECTION' ? 'Chapter Direction details' : 'What passed',
      rows
    } : null;
  }

  function describeReview(item) {
    const card = item || {};
    const status = text(card.status).toUpperCase();
    if (status !== 'REVIEW' && status !== 'UNKNOWN') return null;

    const details = card.details || {};
    const rows = [];
    const rule = text(details.governing_rule || card.instruction);
    const entity = text(details.rule_entity);
    const action = text(details.author_action);
    if (rule) rows.push({ label: 'Governing rule', value: rule });
    if (entity) rows.push({ label: 'Entity', value: entity });
    if (action) rows.push({ label: 'Author action', value: action });
    if (text(card.rule_type).toUpperCase() === 'CHAPTER_DIRECTION') {
      const development = humanize((card.parameters || {}).development_type);
      if (development) rows.push({ label: 'Development', value: development });
      (Array.isArray(details.component_results) ? details.component_results : []).forEach((component) => {
        const label = text((component || {}).author_label);
        const componentStatus = humanize((component || {}).status);
        if (label) rows.push({ label, value: componentStatus || 'Review' });
      });
    }
    const evidence = (Array.isArray(details.evidence) ? details.evidence : [])
      .map((entry) => text((entry || {}).excerpt))
      .filter(Boolean);
    (Array.isArray(details.component_results) ? details.component_results : []).forEach((component) => {
      (Array.isArray((component || {}).evidence) ? component.evidence : []).forEach((value) => {
        const excerpt = text(value);
        if (excerpt && !evidence.includes(excerpt)) evidence.push(excerpt);
      });
    });

    if (!rows.length && !evidence.length) return null;
    return { summary: 'What to review', rows, evidence };
  }

  function describeEditorialObservations(value) {
    const parsed = Number.parseInt((value || {}).count, 10);
    const count = Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
    return {
      closed: {
        chevron: '▶',
        label: `${count} optional prose observations available`,
        action: 'Expand to review'
      },
      open: {
        chevron: '▼',
        label: 'Optional prose observations',
        action: 'Collapse'
      }
    };
  }

  return { describePass, describeReview, describeEditorialObservations };
});
