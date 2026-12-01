'use strict';

(() => {
  const $ = id => document.getElementById(id);
  const NS = 'http://www.w3.org/2000/svg';
  const Wizard = window.AnonimWizard;
  const I18n = window.AnonimI18n || {
    t: value => value, locale: 'es', onChange() {}, unbindText() {},
    bindText: (node, value) => { if (node) node.textContent = value; },
    bindAttribute: (node, name, value) => node.setAttribute(name, value)
  };
  const t = value => I18n.t(value);
  const BUSY_STATES = new Set(['analysing', 'exporting']);
  const CATEGORY_NAMES = {
    PERSONA: 'Persona', EMPRESA: 'Empresa', DNI_NIF: 'DNI / NIF', DIRECCION: 'Dirección',
    NSS: 'Seguridad Social', CUENTA: 'Cuenta bancaria', REFERENCIA: 'Referencia',
    CODIGO: 'Código', EMAIL: 'Correo electrónico', TELEFONO: 'Teléfono', OTRO: 'Otra área'
  };
  const STATE_NAMES = {
    empty: 'Sin documento', analysing: 'Analizando', ready: 'En revisión', exporting: 'Verificando copia',
    verified: 'Copia verificada', failed: 'Proceso detenido', cancelled: 'Cancelado'
  };
  let config = null;
  let sessionExpired = false;
  let status = { state: 'empty', pages: [] };
  let currentFile = null;
  let pageIndex = 0;
  let selectedId = null;
  let tool = 'select';
  let preview = 'original';
  let verifiedPreviewKey = '';
  let operation = false;
  let generation = 0;
  let pollTimer = null;
  let imageKey = '';
  let imageLoaded = false;
  let drag = null;
  let transientRect = null;
  let exportDirty = false;
  let coverStyle = 'white';
  let coverStyleChanged = false;
  let lastServerError = '';
  let uploadConfirmed = false;
  let uploadPaused = false;
  let uploadTimer = null;
  let chooseModel = false;
  let reviewAfterError = false;
  let pendingAction = '';
  let pendingMutation = null;
  let pendingAnalysis = null;
  let discardIntent = null;
  let discardBinding = false;
  let lastStage = '';
  let stageTransition = null;
  let transitionStage = '';
  let entranceAnimation = null;
  const motionPreference = window.matchMedia('(prefers-reduced-motion: reduce)');

  const motionChanged = () => {
    if (!motionPreference.matches) return;
    stageTransition?.skipTransition();
    stageTransition = null;
    entranceAnimation?.cancel();
    entranceAnimation = null;
    render();
  };
  if (motionPreference.addEventListener) motionPreference.addEventListener('change', motionChanged);
  else motionPreference.addListener?.(motionChanged);

  const page = () => (status.pages || []).find(item => item.index === pageIndex);
  const regions = () => page()?.regions || [];
  const selectedRegion = () => regions().find(item => item.id === selectedId);
  const isBusy = () => operation || BUSY_STATES.has(status.state) || status.reset_pending === true || status.workflow_busy === true;
  const hasCase = () => Boolean(status.document_id);
  const canEdit = () => Boolean(page()) && !isBusy() && preview === 'original' && imageLoaded;
  const snapshot = () => ({ status, generation, hasFile: Boolean(currentFile), uploadConfirmed,
    chooseModel, reviewAfterError, operation, pendingAction,
    exportDirty: exportDirty || coverStyleChanged || (hasCase() && coverStyle !== (status.cover_style || 'white')) });
  const isVerified = () => Wizard.mayDownload(snapshot());
  const context = () => ({ document_id: status.document_id, revision: status.revision });
  const rawTextIds = new Set(['file-name', 'document-title', 'step-file-detail']);
  const text = (id, value) => {
    const node = $(id);
    if (rawTextIds.has(id)) { I18n.unbindText(node); node.textContent = value; }
    else I18n.bindText(node, value);
  };
  const show = (id, visible) => { $(id).hidden = !visible; };
  const categoryName = category => t(CATEGORY_NAMES[category] || category);

  function element(tag, className, value) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (value !== undefined) node.textContent = value;
    return node;
  }

  function svgElement(tag, attributes = {}) {
    const node = document.createElementNS(NS, tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
    return node;
  }

  function announceError(error) {
    text('message-text', sessionExpired ? 'La sesión ha caducado.' : error instanceof Error ? error.message : String(error));
    show('message', true);
  }

  function clearError() { if (!sessionExpired) show('message', false); }

  async function api(path, options = {}) {
    const headers = new Headers(options.headers || {});
    const method = options.method || 'GET';
    if (method !== 'GET') headers.set('X-Anonim-Token', config.token);
    if (options.json !== undefined) headers.set('Content-Type', 'application/json');
    let response;
    try {
      const request = fetch(path, {
        method, headers, credentials: 'same-origin', cache: 'no-store',
        body: options.json !== undefined ? JSON.stringify(options.json) : options.body
      });
      if (method !== 'GET') pendingMutation = request;
      response = await request;
    } catch {
      throw new Error('No se pudo conectar con el proceso local. Comprueba que Anonim sigue abierto.');
    }
    if (response.ok && response.status === 204) return null;
    let data;
    try { data = await response.json(); } catch {
      throw new Error('El proceso local devolvió una respuesta no válida. Vuelve a intentarlo.');
    }
    if (!response.ok) {
      const error = new Error(typeof data?.error === 'string' ? data.error : 'No se pudo completar la operación.');
      error.status = response.status;
      if (response.status === 401 && !sessionExpired) {
        sessionExpired = true;
        stopPolling();
        show('dismiss-message', false);
        show('restart-session', true);
        announceError(error);
      }
      throw error;
    }
    return data;
  }

  function stopPolling() {
    if (pollTimer !== null) clearTimeout(pollTimer);
    pollTimer = null;
  }

  function schedulePoll() {
    stopPolling();
    if (sessionExpired || (!BUSY_STATES.has(status.state) && status.reset_pending !== true)) return;
    const expectedGeneration = generation;
    pollTimer = setTimeout(async () => {
      pollTimer = null;
      try {
        const next = await api('/api/status');
        if (expectedGeneration === generation) applyStatus(next);
      } catch (error) {
        if (expectedGeneration !== generation) return;
        announceError(error);
        schedulePoll();
      }
    }, 1000);
  }

  function applyStatus(next, exportedStyle) {
    if (!next || !Object.hasOwn(STATE_NAMES, next.state) || !Array.isArray(next.pages)) {
      throw new Error('El estado recibido no es válido. Recarga la página para recuperar el caso.');
    }
    if (!Wizard.acceptsStatus(snapshot(), next, generation)) return;
    const changedCase = status.document_id !== next.document_id;
    if (drag?.kind === 'erase' && (changedCase || status.revision !== next.revision)) cancelPointer();
    if (changedCase) {
      coverStyle = next.cover_style === 'black' ? 'black' : 'white';
      coverStyleChanged = false;
    } else if (exportedStyle === coverStyle && next.cover_style === exportedStyle
      && ['exporting', 'verified'].includes(next.state)) {
      coverStyleChanged = false;
    }
    status = next;
    exportDirty = false;
    const serverError = next.error ? `${next.document_id}:${next.revision}:${next.error}` : '';
    if (serverError && serverError !== lastServerError) announceError(next.error);
    lastServerError = serverError;
    if (changedCase) {
      selectedId = null;
      pageIndex = next.pages[0]?.index ?? 0;
      imageKey = '';
      imageLoaded = false;
      preview = 'original';
      drag = null;
      transientRect = null;
      reviewAfterError = false;
    }
    if (!page()) pageIndex = next.pages[0]?.index ?? 0;
    if (!selectedRegion()) selectedId = null;
    if (!isVerified()) preview = 'original';
    render();
    schedulePoll();
  }

  function render() {
    const nextPreview = Wizard.verifiedPreview(snapshot(), verifiedPreviewKey, preview);
    preview = nextPreview.preview;
    verifiedPreviewKey = nextPreview.verifiedKey;
    // Controls and URLs must reflect current permissions before native panel painting is deferred.
    renderControls();
    renderExport();
    const nextStage = Wizard.stage(snapshot());
    const changed = lastStage && nextStage !== lastStage;
    const reducedMotion = motionPreference.matches;
    if (stageTransition && nextStage === transitionStage) {
      paint();
      return;
    }
    if (stageTransition) {
      stageTransition.skipTransition();
      stageTransition = null;
    }
    if (changed && entranceAnimation) {
      entranceAnimation.cancel();
      entranceAnimation = null;
    }
    if (changed && !reducedMotion && document.startViewTransition) {
      const transition = document.startViewTransition(paint);
      stageTransition = transition;
      transitionStage = nextStage;
      transition.ready.catch(() => {});
      transition.updateCallbackDone.catch(() => {});
      transition.finished.catch(() => {}).finally(() => {
        if (stageTransition === transition) stageTransition = null;
      });
    } else {
      paint();
      if (changed && !reducedMotion) {
        const animation = $('main-content').animate([{ opacity: 0, transform: 'translateY(10px)' },
          { opacity: 1, transform: 'translateY(0)' }], { duration: 280, easing: 'cubic-bezier(.16,1,.3,1)' });
        entranceAnimation = animation;
        const finished = () => { if (entranceAnimation === animation) entranceAnimation = null; };
        animation.finished.then(finished, finished);
      }
    }
  }

  function paint() {
    renderWizard();
    if (['review', 'verified'].includes(Wizard.stage(snapshot()))) renderImage();
    renderControls();
    renderPages();
    renderRegions();
    renderOverlay();
    renderExport();
    window.AnonimExtras?.update(status, isBusy());
  }

  function renderWizard() {
    const stage = Wizard.stage(snapshot());
    document.body.dataset.stage = stage;
    const reviewing = stage === 'review' || stage === 'verified';
    show('wizard-stage', !reviewing);
    show('review-workspace', reviewing);
    show('pages-section', reviewing);
    show('upload-panel', stage === 'empty' || stage === 'upload');
    show('model-panel', stage === 'model');
    show('processing-panel', stage === 'processing' || stage === 'export');
    show('error-panel', stage === 'error');
    $('drop-zone').classList.toggle('file-accepted', stage === 'upload');
    const exporting = stage === 'export';
    text('processing-eyebrow', exporting ? '04 — PREPARANDO TU COPIA' : 'MODELO CONFIRMADO');
    text('processing-title', exporting ? 'Preparando copia…' : 'Analizando…');
    text('processing-copy', exporting ? 'Creando una copia y comprobando las áreas seleccionadas. La descarga aparecerá cuando termine la verificación.' : 'El documento se está leyendo en tu equipo. Enseguida podrás revisar cada sugerencia.');
    text('error-detail', status.error || 'No se ha podido completar el proceso. Puedes volver a intentarlo o empezar con otro archivo.');
    $('retry-model').disabled = !currentFile || isBusy();
    show('return-review', status.pages.length > 0);
    show('back-review', stage === 'model');
    show('upload-next', stage === 'upload' && uploadPaused);
    show('change-model', false);
    const approved = status.pages.length > 0 && status.pages.every(item => item.reviewed && item.ocr_reviewed);
    const order = { empty: 0, upload: 0, model: 1, processing: 2, review: 2, export: 3, verified: 3, error: 2 };
    for (const [index, name] of ['file', 'model', 'review', 'export'].entries()) {
      const node = $(`step-${name}`);
      const complete = index === 0 ? Boolean(currentFile || hasCase()) : index === 1 ? hasCase() && stage !== 'model' || stage === 'processing' : index === 2 ? approved && ['review', 'export', 'verified'].includes(stage) : isVerified();
      node.classList.toggle('complete', complete);
      node.classList.toggle('current', order[stage] === index && !complete);
      if (order[stage] === index) node.setAttribute('aria-current', 'step');
      else node.removeAttribute('aria-current');
    }
    text('step-file-detail', currentFile?.name || status.filename || t('Elige un PDF para empezar'));
    const engine = stage === 'model' || stage === 'processing' && pendingAction === 'analyze' ? chosenEngine() : status.engine;
    text('step-model-detail', engine ? engine === 'specialist' ? 'Especialista · más recursos' : 'Lite · menor consumo' : 'A tu ritmo, en tu equipo');
    const count = status.pages.filter(item => item.reviewed && item.ocr_reviewed).length;
    text('step-review-detail', status.pages.length ? `${count} de ${status.pages.length} páginas revisadas` : 'Tú tienes la última palabra');
    text('step-export-detail', isVerified() ? 'Áreas seleccionadas verificadas' : exporting ? 'Verificando áreas seleccionadas' : 'Verifica y descarga');
    if (stage !== lastStage) {
      const target = { model: 'model-title', processing: 'processing-title', export: 'processing-title', review: 'document-view', verified: 'document-view' }[stage];
      if (target && lastStage && !$('privacy-dialog').open && !$('discard-dialog').open) $(target).focus({ preventScroll: true });
      lastStage = stage;
    }
  }

  function chosenEngine() { return document.querySelector('input[name="engine"]:checked')?.value || 'lite'; }
  function syncThreads() { $('threads').value = String(Wizard.recommendedThreads(config?.engines?.[chosenEngine()])); }

  function renderControls() {
    const busy = isBusy();
    const active = hasCase();
    const stage = Wizard.stage(snapshot());
    const currentPage = page();
    if (drag?.kind === 'erase' && (busy || preview !== 'original' || !currentPage)) cancelPointer();
    const engineAvailable = Boolean(config?.engines?.[chosenEngine()]?.available);
    $('engine-options').disabled = !config || busy;
    for (const input of document.querySelectorAll('input[name="engine"]')) {
      input.disabled = !config || busy || !config.engines?.[input.value]?.available;
    }
    $('threads').disabled = !config || busy;
    $('pdf-file').disabled = !config || busy;
    $('drop-zone').classList.toggle('disabled', !config || busy);
    $('drop-zone').setAttribute('aria-disabled', String(!config || busy));
    $('analyze').disabled = !config || busy || !currentFile || !engineAvailable || !config.ocr_available;
    text('analyze', 'Analizar →');
    show('reanalysis-note', active && Boolean(currentFile));
    $('clear-document').disabled = !config || discardBinding || pendingAction === 'reset' || (!active && !currentFile && !operation && status.reset_pending !== true);
    text('clear-document', pendingAction === 'reset' ? '…' : '＋');
    const newFileLabel = pendingAction === 'reset' ? 'Preparando nuevo archivo' : status.reset_pending === true ? 'Reintentar nuevo archivo' : 'Nuevo archivo';
    I18n.bindAttribute($('clear-document'), 'aria-label', newFileLabel);
    I18n.bindAttribute($('clear-document'), 'title', newFileLabel);
    $('change-model').disabled = busy;
    text('file-name', currentFile?.name || t('Suelta un PDF'));
    text('file-help', pendingAction === 'reset' || status.reset_pending === true ? 'Preparando…' : currentFile ? uploadPaused ? 'Elegir otro archivo' : 'Listo ✓' : 'Elegir archivo');
    text('document-title', active ? status.filename || t('Documento PDF') : t('Tu documento, bajo revisión'));
    const engineName = config?.engines?.[status.engine]?.name || (status.engine === 'specialist' ? 'Especialista' : 'Ligero (Lite)');
    text('document-meta', active ? `${engineName} · ${status.pages.length} página${status.pages.length === 1 ? '' : 's'} · Revisa también lo que no está marcado.` : 'Comprueba las sugerencias y añade las áreas que falten.');
    text('case-state', STATE_NAMES[status.state]);
    $('case-state').className = `state-pill ${status.state === 'verified' ? 'verified' : status.state === 'failed' ? 'failed' : ''}`;
    const processing = stage === 'processing' || stage === 'export';
    show('progress-panel', processing);
    if (processing) {
      const progress = status.progress || {};
      const stageName = progress.stage;
      text('progress-title', stage === 'export' ? 'Comprobando la copia' : stageName === 'ocr' ? 'Leyendo páginas con OCR' : 'Detectando posibles datos');
      const total = Number(progress.total);
      const done = Number(progress.done);
      if (total > 0 && Number.isFinite(done)) {
        $('progress').max = total;
        $('progress').value = Math.max(0, Math.min(done, total));
        text('progress-count', `${Math.min(done, total)} / ${total}`);
      } else {
        $('progress').removeAttribute('value');
        text('progress-count', '');
      }
      text('progress-detail', 'Nuevo archivo cancela el proceso y elimina el caso local.');
    }
    for (const name of ['select', 'draw', 'erase']) {
      $(`${name}-tool`).disabled = !currentPage || busy || preview !== 'original' || !imageLoaded;
      $(`${name}-tool`).classList.toggle('active', tool === name);
      $(`${name}-tool`).setAttribute('aria-pressed', String(tool === name));
    }
    $('draw-category').disabled = !canEdit();
    $('zoom').disabled = !currentPage;
    show('draw-category-wrap', tool === 'draw');
    text('tool-hint', preview === 'export' ? 'Copia verificada. Vuelve a Original para ajustar marcas y verificar una nueva copia.' : tool === 'draw' ? 'Rodear: arrastra un rectángulo que incluya el dato, la firma o el código completo. Esta zona se cubrirá en la copia.' : tool === 'erase' ? 'Borrar marcas: pulsa una sugerencia o arrastra para rodear las que quieras retirar. Sólo se borran las totalmente incluidas.' : 'Ajustar: selecciona una marca y arrastra sus bordes. Comprueba también los datos sin marcar.');
    show('preview-switch', isVerified());
    $('view-original').classList.toggle('active', preview === 'original');
    $('view-export').classList.toggle('active', preview === 'export');
    $('view-original').setAttribute('aria-pressed', String(preview === 'original'));
    $('view-export').setAttribute('aria-pressed', String(preview === 'export'));
  }

  function renderPages() {
    const list = $('page-list');
    list.replaceChildren();
    const approved = status.pages.filter(item => item.reviewed && item.ocr_reviewed).length;
    text('review-count', `${approved} / ${status.pages.length}`);
    show('pages-empty', status.pages.length === 0);
    show('page-legend', status.pages.length > 0);
    const position = status.pages.findIndex(item => item.index === pageIndex);
    show('page-navigation', status.pages.length > 0);
    text('page-current', String(position + 1));
    text('page-total', String(status.pages.length));
    I18n.bindAttribute($('page-position'), 'aria-label', `Página ${position + 1} de ${status.pages.length}`);
    $('page-prev').disabled = isBusy() || position <= 0;
    $('page-next').disabled = isBusy() || position < 0 || position >= status.pages.length - 1;
    for (const item of status.pages) {
      const button = element('button', `page-button${item.index === pageIndex ? ' active' : ''}`);
      button.type = 'button';
      button.disabled = isBusy();
      button.setAttribute('aria-current', item.index === pageIndex ? 'page' : 'false');
      const reviewed = item.reviewed && item.ocr_reviewed;
      button.setAttribute('aria-label', t(`Página ${item.index + 1}, ${reviewed ? 'revisada' : 'pendiente de revisión'}`));
      const thumbnail = element('span', 'page-icon', String(item.index + 1));
      thumbnail.setAttribute('aria-hidden', 'true');
      const info = element('span', 'page-info', t(`Página ${item.index + 1}`));
      info.append(element('small', '', t(`${item.regions.filter(region => region.selected).length} áreas seleccionadas`)));
      const dot = element('span', `review-dot ${reviewed ? 'reviewed' : 'pending'}`);
      dot.setAttribute('aria-hidden', 'true');
      button.append(thumbnail, info, dot);
      button.addEventListener('click', () => changePage(item.index));
      list.append(button);
    }
  }

  function changePage(index) {
    if (isBusy() || (index === pageIndex && imageLoaded)) return;
    pageIndex = index;
    selectedId = null;
    drag = null;
    transientRect = null;
    render();
    $('viewer').scrollTop = 0;
    $('viewer').scrollLeft = 0;
  }

  function renderImage() {
    const currentPage = page();
    show('viewer-empty', !currentPage);
    show('page-paper', Boolean(currentPage));
    if (!currentPage) {
      $('page-image').removeAttribute('src');
      imageKey = '';
      imageLoaded = false;
      return;
    }
    const key = `${status.document_id}:${currentPage.index}:${preview}:${preview === 'export' ? status.revision : ''}`;
    I18n.bindAttribute($('page-image'), 'alt', `${preview === 'export' ? 'Copia verificada' : 'Documento original'}, página ${currentPage.index + 1}`);
    $('page-paper').classList.toggle('drawing', tool === 'draw' && preview === 'original');
    $('page-paper').classList.toggle('clean-preview', preview === 'export');
    if (key !== imageKey) {
      imageKey = key;
      imageLoaded = false;
      show('image-loading', true);
      const expectedGeneration = generation;
      const image = $('page-image');
      const query = new URLSearchParams({ document_id: status.document_id });
      if (preview === 'export') { query.set('view', 'export'); query.set('revision', status.revision); }
      image.onload = () => {
        if (generation !== expectedGeneration || imageKey !== key) return;
        imageLoaded = true;
        show('image-loading', false);
        fitPage();
        renderControls();
        renderRegions();
        renderOverlay();
      };
      image.onerror = () => {
        if (generation !== expectedGeneration || imageKey !== key) return;
        imageLoaded = false;
        text('image-loading', 'No se ha podido cargar la página.');
        show('image-loading', true);
        announceError('No se ha podido mostrar esta página. Vuelve a seleccionarla o recarga el caso antes de anonimizar.');
        imageKey = '';
        renderControls();
      };
      text('image-loading', 'Cargando página…');
      image.src = `/api/page/${currentPage.index}?${query}`;
    }
    fitPage();
  }

  function fitPage() {
    const currentPage = page();
    if (!currentPage) return;
    const ratio = Number(currentPage.height) / Number(currentPage.width);
    if (!Number.isFinite(ratio) || ratio <= 0) return;
    const available = Math.max(120, $('viewer').clientWidth - (window.innerWidth <= 640 ? 24 : window.innerWidth <= 1190 ? 32 : 48));
    const scale = $('zoom').value;
    const width = scale === 'fit' ? available : Number(currentPage.width) * (96 / 72) * Number(scale) / 100;
    $('page-paper').style.width = `${Math.max(120, width)}px`;
    $('page-paper').style.height = `${Math.max(120, width) * ratio}px`;
  }

  function renderRegions() {
    const list = $('region-list');
    list.replaceChildren();
    text('region-count', String(regions().length));
    text('selected-count', `${regions().filter(item => item.selected).length} seleccionadas`);
    const currentPage = page();
    const warnings = currentPage?.ocr_warning_count || 0;
    show('ocr-warning', warnings > 0);
    text('ocr-warning-text', `${warnings} aviso${warnings === 1 ? '' : 's'} de lectura OCR. Comprueba el texto y los límites de las áreas con especial atención.`);
    if (!regions().length) list.append(element('p', 'region-empty', t(currentPage ? 'No hay áreas en esta página. Revisa el contenido y dibuja las que sean necesarias.' : 'Las sugerencias aparecerán aquí. También puedes dibujar un área manual.')));
    for (const region of regions()) {
      const card = element('div', `region-card${region.id === selectedId ? ' current' : ''}${region.selected ? '' : ' excluded'}`);
      const checkbox = element('input');
      checkbox.type = 'checkbox';
      checkbox.checked = Boolean(region.selected);
      checkbox.disabled = !canEdit();
      checkbox.setAttribute('aria-label', `${t('Cubrir')} ${region.label || categoryName(region.category)}`);
      checkbox.addEventListener('change', () => mutateRegion({ op: 'update', id: region.id, selected: checkbox.checked }));
      const button = element('button');
      button.type = 'button';
      button.disabled = isBusy() || preview !== 'original';
      button.setAttribute('aria-pressed', String(region.id === selectedId));
      const topline = element('span', 'region-topline');
      topline.append(element('span', 'region-category', categoryName(region.category).toLocaleUpperCase(I18n.locale)));
      if (region.uncertain) topline.append(element('span', 'region-uncertain', t('Revisar')));
      button.append(topline, element('span', 'region-label', region.label || t('Área sin etiqueta')));
      button.append(element('span', 'region-value', region.value || t('Área dibujada manualmente')));
      const source = String(region.source || '').toLowerCase();
      button.append(element('span', 'region-source', t(source.includes('ocr') ? 'Lectura OCR' : source.includes('manual') ? 'Añadida manualmente' : 'Sugerencia del detector')));
      button.addEventListener('click', () => selectRegion(region.id));
      card.append(checkbox, button);
      list.append(card);
    }
    const selected = selectedRegion();
    show('region-detail', Boolean(selected) && preview === 'original');
    if (selected) {
      text('detail-reason', selected.reason || 'Ajusta el área para incluir el dato completo sin cubrir el contenido que quieras conservar.');
      const labelSelect = $('region-label');
      labelSelect.replaceChildren();
      const labels = [...new Set(status.pages.flatMap(item => item.regions).filter(item => item.category === selected.category).map(item => item.label).filter(Boolean))];
      for (const label of labels) {
        const option = element('option', '', label);
        option.value = label;
        option.selected = label === selected.label;
        labelSelect.append(option);
      }
      labelSelect.disabled = !canEdit() || labels.length < 2;
      $('delete-region').disabled = !canEdit();
    }
  }

  function selectRegion(id) {
    selectedId = id;
    renderRegions();
    renderOverlay();
  }

  function renderOverlay() {
    const overlay = $('region-overlay');
    overlay.replaceChildren();
    if (preview !== 'original') return;
    const eraseIds = new Set(drag?.kind === 'erase' && drag.moved ? enclosedRegions(transientRect) : []);
    const ordered = [...regions()].sort((a, b) => Number(a.id === selectedId) - Number(b.id === selectedId));
    for (const region of ordered) {
      const bounds = transientRect && region.id === selectedId ? transientRect : region.rect;
      if (!Array.isArray(bounds) || bounds.length !== 4) continue;
      const [x0, y0, x1, y1] = bounds.map(value => value * 1000);
      // A square fill retains the full rectangle; only the visual outline is rounded.
      overlay.append(svgElement('rect', { x: x0, y: y0, width: x1 - x0, height: y1 - y0, class: `mask-fill${region.selected ? '' : ' excluded'}${region.id === selectedId ? ' selected' : ''}${eraseIds.has(region.id) ? ' erase-target' : ''}` }));
      const radius = Math.min(5, (x1 - x0) / 4, (y1 - y0) / 4);
      const rect = svgElement('rect', { x: x0, y: y0, width: x1 - x0, height: y1 - y0, rx: radius, ry: radius, 'data-region': region.id, class: `mask-rect${region.selected ? '' : ' excluded'}${region.id === selectedId ? ' selected' : ''}`, tabindex: 0, role: 'button', 'aria-label': `${region.label || categoryName(region.category)}, ${t(region.selected ? 'seleccionada para cubrir' : 'sin cubrir')}` });
      overlay.append(rect);
      const label = svgElement('text', { x: x0 + 3, y: Math.max(12, y0 - 5), class: `mask-label${region.selected ? '' : ' excluded'}` });
      label.textContent = region.label || categoryName(region.category);
      overlay.append(label);
      if (region.id === selectedId && canEdit()) {
        for (const [handle, x, y] of [['nw', x0, y0], ['n', (x0 + x1) / 2, y0], ['ne', x1, y0], ['e', x1, (y0 + y1) / 2], ['se', x1, y1], ['s', (x0 + x1) / 2, y1], ['sw', x0, y1], ['w', x0, (y0 + y1) / 2]]) {
          overlay.append(svgElement('rect', { x: x - 5, y: y - 5, width: 10, height: 10, 'data-region': region.id, 'data-handle': handle, class: 'resize-handle' }));
        }
      }
    }
    if ((drag?.kind === 'draw' || drag?.kind === 'erase' && drag.moved) && transientRect) {
      const [x0, y0, x1, y1] = transientRect;
      overlay.append(svgElement('rect', { x: x0 * 1000, y: y0 * 1000, width: (x1 - x0) * 1000, height: (y1 - y0) * 1000, rx: 5, ry: 5, class: drag.kind === 'erase' ? 'erase-selection' : 'draft-rect' }));
    }
    text('erase-selection-status', drag?.kind === 'erase' && drag.moved
      ? `${eraseIds.size} marcas dentro del área. Suelta para borrarlas.` : '');
  }

  function enclosedRegions(rect) {
    if (!rect) return [];
    return regions().filter(region => region.rect[0] >= rect[0] && region.rect[1] >= rect[1]
      && region.rect[2] <= rect[2] && region.rect[3] <= rect[3]).map(region => region.id);
  }

  function renderExport() {
    const selectedCount = status.pages.reduce((count, item) => count + item.regions.filter(region => region.selected).length, 0);
    text('export-review-count', '');
    I18n.bindAttribute($('export-review-count'), 'aria-label', `${selectedCount} áreas seleccionadas`);
    const verified = isVerified();
    for (const style of ['white', 'black']) {
      $(`cover-style-${style}`).checked = style === coverStyle;
      $(`cover-style-${style}`).disabled = isBusy() || !hasCase();
    }
    show('verified-panel', verified);
    show('export', !verified);
    $('export').disabled = selectedCount < 1 || isBusy() || !hasCase();
    text('export-help', verified ? 'La copia está lista. Compruébala antes de compartirla.' : selectedCount ? 'Comprueba las áreas seleccionadas y anonimiza la copia.' : 'Selecciona al menos un área para anonimizar.');
    if (verified) {
      const report = status.export;
      text('verified-detail', `${report.pages ?? status.pages.length} páginas · ${report.selected_regions ?? status.pages.reduce((count, item) => count + item.regions.filter(region => region.selected).length, 0)} áreas cubiertas.${report.labels_without_space ? ` ${report.labels_without_space} etiquetas no caben completas; revisa la copia.` : ''}`);
      const query = new URLSearchParams({ document_id: status.document_id, revision: status.revision });
      $('download-pdf').href = `/api/download/pdf?${query}`;
      $('download-text').href = `/api/download/text?${query}`;
      show('download-text', Boolean(report.text_available));
      show('download-more', Boolean(report.text_available));
      if (!report.text_available) closeDownloadMenu();
    } else {
      $('download-pdf').removeAttribute('href');
      $('download-text').removeAttribute('href');
      show('download-text', false);
      show('download-more', false);
      closeDownloadMenu();
    }
  }

  async function refreshAfterFailure(expectedGeneration) {
    try {
      const next = await api('/api/status');
      if (generation === expectedGeneration) applyStatus(next);
    } catch { /* Keep the current case blocked only while this request is pending. */ }
  }

  async function caseMutation(path, payload, invalidates = false) {
    if (isBusy() || !hasCase()) return;
    clearError();
    const expectedGeneration = generation;
    const snapshot = context();
    operation = true;
    pendingAction = path === '/api/export' ? 'export' : '';
    if (invalidates) { preview = 'original'; exportDirty = true; }
    render();
    try {
      const next = await api(path, { method: 'POST', json: { ...snapshot, ...payload } });
      if (generation !== expectedGeneration) return;
      const exportedStyle = path === '/api/export' && next.document_id === snapshot.document_id
        && next.revision >= snapshot.revision ? payload.cover_style : undefined;
      if (next.state) applyStatus(next, exportedStyle);
      else {
        const fresh = await api('/api/status');
        if (generation === expectedGeneration) applyStatus(fresh);
      }
      return status;
    } catch (error) {
      if (generation !== expectedGeneration) return;
      announceError(error);
      await refreshAfterFailure(expectedGeneration);
    } finally {
      if (generation === expectedGeneration) { operation = false; pendingAction = ''; render(); schedulePoll(); }
    }
  }

  function mutateRegion(payload) { return caseMutation('/api/region', payload, true); }

  async function acceptFile(file) {
    if (!file || isBusy() || !config) return;
    clearError();
    const error = Wizard.fileError(file, config.limits.max_mib);
    if (error) { $('pdf-file').value = ''; return announceError(error); }
    const expectedGeneration = generation;
    let header;
    try { header = await file.slice(0, 1024).arrayBuffer(); }
    catch { return announceError('No se ha podido leer el archivo. Vuelve a elegirlo.'); }
    if (expectedGeneration !== generation) return;
    if (!Wizard.hasPdfHeader(header)) { $('pdf-file').value = ''; return announceError('El archivo no contiene una cabecera PDF válida. Elige otro PDF.'); }
    currentFile = file;
    coverStyle = 'white';
    coverStyleChanged = false;
    uploadConfirmed = false;
    uploadPaused = false;
    chooseModel = false;
    if (uploadTimer !== null) clearTimeout(uploadTimer);
    render();
    uploadTimer = setTimeout(() => {
      uploadTimer = null;
      if (expectedGeneration !== generation || currentFile !== file) return;
      uploadConfirmed = true;
      render();
    }, window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 850);
  }

  async function analyze() {
    if (isBusy() || !currentFile || !config?.engines?.[chosenEngine()]?.available || !config.ocr_available) return;
    clearError();
    const expectedGeneration = ++generation;
    stopPolling();
    operation = true;
    pendingAction = 'analyze';
    chooseModel = false;
    reviewAfterError = false;
    syncThreads();
    const form = new FormData();
    form.append('pdf', currentFile);
    form.append('engine', chosenEngine());
    form.append('threads', $('threads').value);
    if (hasCase()) {
      form.append('document_id', status.document_id);
      form.append('revision', String(status.revision));
    }
    render();
    let analysisRequest = null;
    try {
      analysisRequest = api('/api/analyze', { method: 'POST', body: form });
      pendingAnalysis = analysisRequest;
      const result = await analysisRequest;
      if (generation !== expectedGeneration) return;
      if (!result.document_id) throw new Error('No se ha recibido el identificador del documento.');
      const next = await api('/api/status');
      if (generation === expectedGeneration) applyStatus(next);
    } catch (error) {
      if (generation !== expectedGeneration) return;
      announceError(error);
      await refreshAfterFailure(expectedGeneration);
    } finally {
      if (pendingAnalysis === analysisRequest) pendingAnalysis = null;
      if (generation === expectedGeneration) { operation = false; pendingAction = ''; render(); schedulePoll(); }
    }
  }

  async function confirmDiscard(intent) {
    if (!intent || discardBinding) return;
    const changed = () => generation !== intent.generation || currentFile !== intent.file;
    const staleError = () => new Error('La revisión ha cambiado. No se ha descartado el nuevo documento. Vuelve a abrir Nuevo archivo.');
    discardBinding = true;
    renderControls();
    try {
      if (changed()) throw staleError();
      let documentToClear = intent.documentId;
      if (intent.analysisToFinish) {
        const result = await intent.analysisToFinish.catch(() => null);
        if (result) {
          if (!result.document_id) throw staleError();
          documentToClear = result.document_id;
        }
      }
      if (changed()) throw staleError();
      // Bind to the case seen at open or that exact pending analysis result.
      // A replacement received through polling is never adopted by this dialog.
      if (status.document_id && status.document_id !== documentToClear
          && (!intent.analysisToFinish || status.document_id !== intent.documentId)) throw staleError();
      await clearDocument(intent, documentToClear);
    } catch (error) {
      announceError(error);
    } finally {
      discardBinding = false;
      renderControls();
    }
  }

  async function clearDocument(intent, documentToClear) {
    if (!config || pendingAction === 'reset' || (!hasCase() && !currentFile && !operation && status.reset_pending !== true)) return;
    clearError();
    window.AnonimExtras?.reset();
    const reset = Wizard.reset(snapshot());
    const needsServer = intent.needsServer;
    const mutationToFinish = intent.mutationToFinish;
    const expectedGeneration = generation = reset.generation;
    stopPolling();
    if (uploadTimer !== null) clearTimeout(uploadTimer);
    uploadTimer = null;
    operation = true;
    pendingAction = 'reset';
    coverStyle = 'white';
    coverStyleChanged = false;
    currentFile = null;
    uploadConfirmed = false;
    uploadPaused = false;
    chooseModel = false;
    reviewAfterError = false;
    exportDirty = true;
    selectedId = null;
    drag = null;
    transientRect = null;
    preview = 'original';
    imageKey = '';
    imageLoaded = false;
    $('page-image').removeAttribute('src');
    $('pdf-file').value = '';
    tool = 'select';
    $('zoom').value = 'fit';
    render();
    try {
      // A just-started request may create a new case or advance its revision.
      // Await it before asking the server for the exact context to cancel.
      if (needsServer) {
        if (mutationToFinish) await mutationToFinish.catch(() => null);
        if (generation !== expectedGeneration) return;
        const cleared = await Wizard.clearServerCase(documentToClear, {
          readStatus: () => api('/api/status'),
          deleteDocument: context => api('/api/document', { method: 'DELETE', json: context }),
          isCurrent: () => generation === expectedGeneration
        });
        if (!cleared) return;
        await Wizard.waitForReset({
          readStatus: () => api('/api/status'),
          isCurrent: () => generation === expectedGeneration,
          pause: milliseconds => new Promise(resolve => setTimeout(resolve, milliseconds)),
          now: () => performance.now()
        });
      }
      if (generation !== expectedGeneration) return;
      applyStatus(reset.status);
    } catch (error) {
      if (generation !== expectedGeneration) return;
      announceError(error);
      await refreshAfterFailure(expectedGeneration);
    } finally {
      if (generation === expectedGeneration) { operation = false; pendingAction = ''; render(); schedulePoll(); }
    }
  }

  function pointerPosition(event) {
    const bounds = $('region-overlay').getBoundingClientRect();
    return [Math.max(0, Math.min(1, (event.clientX - bounds.left) / bounds.width)), Math.max(0, Math.min(1, (event.clientY - bounds.top) / bounds.height))];
  }

  function startPointer(event) {
    if (!canEdit() || event.button !== 0 || !event.isPrimary) return;
    const start = pointerPosition(event);
    const hit = event.target.closest('[data-region]');
    if (tool === 'erase') {
      selectedId = null;
      drag = { kind: 'erase', start, clientStart: [event.clientX, event.clientY], moved: false,
        hitId: hit?.getAttribute('data-region'), revision: status.revision,
        pointerId: event.pointerId, generation, page: pageIndex };
      transientRect = [start[0], start[1], start[0], start[1]];
    } else if (tool === 'draw') {
      selectedId = null;
      drag = { kind: 'draw', start, pointerId: event.pointerId, generation, page: pageIndex };
      transientRect = [start[0], start[1], start[0], start[1]];
    } else if (hit) {
      selectedId = hit.getAttribute('data-region');
      const region = selectedRegion();
      if (!region) return;
      drag = { kind: hit.hasAttribute('data-handle') ? 'resize' : 'move', handle: hit.getAttribute('data-handle'), original: [...region.rect], start, pointerId: event.pointerId, generation, page: pageIndex };
      transientRect = [...region.rect];
    } else {
      selectedId = null;
      renderRegions();
      renderOverlay();
      return;
    }
    $('region-overlay').setPointerCapture(event.pointerId);
    event.preventDefault();
    renderRegions();
    renderOverlay();
  }

  function movePointer(event) {
    if (!drag || drag.pointerId !== event.pointerId) return;
    if (drag.generation !== generation || drag.page !== pageIndex || !canEdit()) return cancelPointer();
    if (drag.kind === 'erase' && drag.revision !== status.revision) return cancelPointer();
    const [x, y] = pointerPosition(event);
    const [sx, sy] = drag.start;
    const minimum = .002;
    if (drag.kind === 'draw' || drag.kind === 'erase') {
      if (drag.kind === 'erase' && Math.hypot(event.clientX - drag.clientStart[0], event.clientY - drag.clientStart[1]) >= 4) drag.moved = true;
      transientRect = [Math.min(sx, x), Math.min(sy, y), Math.max(sx, x), Math.max(sy, y)];
    } else if (drag.kind === 'move') {
      const [x0, y0, x1, y1] = drag.original;
      const dx = Math.max(-x0, Math.min(1 - x1, x - sx));
      const dy = Math.max(-y0, Math.min(1 - y1, y - sy));
      transientRect = [x0 + dx, y0 + dy, x1 + dx, y1 + dy];
    } else {
      let [x0, y0, x1, y1] = drag.original;
      if (drag.handle.includes('w')) x0 = Math.min(x, x1 - minimum);
      if (drag.handle.includes('e')) x1 = Math.max(x, x0 + minimum);
      if (drag.handle.includes('n')) y0 = Math.min(y, y1 - minimum);
      if (drag.handle.includes('s')) y1 = Math.max(y, y0 + minimum);
      transientRect = [Math.max(0, x0), Math.max(0, y0), Math.min(1, x1), Math.min(1, y1)];
    }
    event.preventDefault();
    renderOverlay();
  }

  function cancelPointer() {
    const previous = drag;
    drag = null;
    transientRect = null;
    if (previous && $('region-overlay').hasPointerCapture(previous.pointerId)) $('region-overlay').releasePointerCapture(previous.pointerId);
    renderOverlay();
  }

  function endPointer(event) {
    if (!drag || drag.pointerId !== event.pointerId) return;
    movePointer(event);
    if (!drag) return;
    const completed = drag;
    const rect = transientRect ? [...transientRect] : null;
    const regionId = selectedId;
    cancelPointer();
    if (!rect || completed.generation !== generation || completed.page !== pageIndex) return;
    if (completed.kind === 'erase') {
      if (!canEdit() || completed.revision !== status.revision) return;
      if (!completed.moved) {
        if (completed.hitId && regions().some(region => region.id === completed.hitId)) {
          selectedId = completed.hitId;
          deleteSelected();
        }
      } else if (rect[2] - rect[0] >= .002 && rect[3] - rect[1] >= .002) {
        const ids = enclosedRegions(rect);
        if (ids.length) mutateRegion({ op: 'delete_many', page: pageIndex, ids });
      }
      return;
    }
    if (rect[2] - rect[0] < .002 || rect[3] - rect[1] < .002) return;
    if (completed.kind === 'draw') {
      mutateRegion({ op: 'add', page: pageIndex, rect, category: $('draw-category').value });
    } else if (completed.original.some((value, index) => Math.abs(value - rect[index]) > .0002)) {
      mutateRegion({ op: 'update', id: regionId, rect });
    }
  }

  $('dismiss-message').addEventListener('click', clearError);
  $('restart-session').addEventListener('click', () => window.location.reload());
  $('pdf-file').addEventListener('change', event => acceptFile(event.target.files[0]));
  $('drop-zone').addEventListener('keydown', event => {
    if ((event.key === 'Enter' || event.key === ' ') && !isBusy() && config) {
      event.preventDefault();
      $('pdf-file').click();
    }
  });
  $('drop-zone').addEventListener('dragover', event => {
    event.preventDefault();
    if (!isBusy()) $('drop-zone').classList.add('dragover');
  });
  $('drop-zone').addEventListener('dragleave', () => $('drop-zone').classList.remove('dragover'));
  $('drop-zone').addEventListener('drop', event => {
    event.preventDefault();
    $('drop-zone').classList.remove('dragover');
    if (event.dataTransfer.files.length !== 1) return announceError('Elige un solo PDF cada vez.');
    acceptFile(event.dataTransfer.files[0]);
  });
  for (const input of document.querySelectorAll('input[name="engine"]')) input.addEventListener('change', () => { syncThreads(); render(); });
  $('analyze').addEventListener('click', analyze);
  $('clear-document').addEventListener('click', () => {
    if (!config || discardBinding || pendingAction === 'reset' || (!hasCase() && !currentFile && !operation && status.reset_pending !== true) || $('discard-dialog').open) return;
    discardIntent = { generation, file: currentFile, documentId: status.document_id || null,
      needsServer: hasCase() || operation || status.reset_pending === true,
      mutationToFinish: pendingMutation, analysisToFinish: pendingAction === 'analyze' ? pendingAnalysis : null };
    $('discard-dialog').showModal();
  });
  $('discard-confirm').addEventListener('click', () => {
    const intent = discardIntent;
    discardIntent = null;
    $('discard-dialog').close();
    confirmDiscard(intent);
  });
  $('discard-cancel').addEventListener('click', () => { discardIntent = null; $('discard-dialog').close(); });
  $('discard-dialog').addEventListener('cancel', () => { discardIntent = null; });
  $('discard-dialog').addEventListener('close', () => { if (!$('discard-dialog').open) discardIntent = null; });
  $('select-tool').addEventListener('click', () => { tool = 'select'; cancelPointer(); renderControls(); renderOverlay(); });
  $('draw-tool').addEventListener('click', () => { tool = 'draw'; selectedId = null; cancelPointer(); render(); });
  $('erase-tool').addEventListener('click', () => { tool = 'erase'; selectedId = null; cancelPointer(); render(); });
  function openModel() {
    if (isBusy() || !currentFile) return;
    chooseModel = true;
    uploadConfirmed = true;
    render();
  }
  $('change-model').addEventListener('click', openModel);
  $('retry-model').addEventListener('click', openModel);
  $('back-review').addEventListener('click', () => {
    if (isBusy()) return;
    chooseModel = false;
    if (!hasCase()) {
      if (uploadTimer !== null) clearTimeout(uploadTimer);
      uploadTimer = null;
      uploadConfirmed = false;
      uploadPaused = true;
    }
    render();
  });
  $('upload-next').addEventListener('click', () => {
    if (!currentFile || isBusy()) return;
    uploadPaused = false;
    uploadConfirmed = true;
    render();
  });
  $('return-review').addEventListener('click', () => { reviewAfterError = true; render(); });
  $('privacy-open').addEventListener('click', () => $('privacy-dialog').showModal());
  for (const id of ['privacy-close', 'privacy-done']) $(id).addEventListener('click', () => $('privacy-dialog').close());
  for (const id of ['download-pdf', 'download-text']) $(id).addEventListener('click', event => { if (!isVerified()) event.preventDefault(); });
  function closeDownloadMenu() {
    show('download-menu', false);
    $('download-more').setAttribute('aria-expanded', 'false');
  }
  $('download-more').addEventListener('click', () => {
    if (!isVerified() || !status.export?.text_available) return;
    const opening = $('download-menu').hidden;
    show('download-menu', opening);
    $('download-more').setAttribute('aria-expanded', String(opening));
    if (opening) {
      positionFloating($('download-menu'), $('download-controls'), 'right');
      $('download-menu').querySelector('a:not([hidden]), button:not([hidden])')?.focus();
    }
  });
  $('download-controls').addEventListener('keydown', event => {
    if (event.key !== 'Escape' || $('download-menu').hidden) return;
    event.preventDefault();
    closeDownloadMenu();
    $('download-more').focus();
  });
  document.addEventListener('click', event => {
    if (!(event.target instanceof Element) || !event.target.closest('#download-controls')) closeDownloadMenu();
  });
  function positionFloating(panel, anchor, align = 'left') {
    const rect = anchor.getBoundingClientRect();
    const margin = 12;
    const available = Math.max(80, window.innerHeight - margin * 2);
    panel.style.maxHeight = `${Math.min(available, panel.classList.contains('regions-section') ? 530 : available)}px`;
    const width = panel.offsetWidth;
    const height = panel.offsetHeight;
    const left = align === 'right' ? rect.right - width : rect.left;
    const above = rect.top - height - 8;
    const top = above >= margin ? above : Math.min(rect.bottom + 8, window.innerHeight - height - margin);
    panel.style.left = `${Math.max(margin, Math.min(left, window.innerWidth - width - margin))}px`;
    panel.style.top = `${Math.max(margin, top)}px`;
  }
  function positionOpenPanels() {
    if (!$('download-menu').hidden) positionFloating($('download-menu'), $('download-controls'), 'right');
    if ($('regions-panel').open) positionFloating($('regions-panel').querySelector('.regions-section'), $('regions-toggle'));
  }
  $('regions-panel').addEventListener('toggle', positionOpenPanels);
  $('regions-panel').addEventListener('keydown', event => {
    if (event.key === 'Escape' && $('regions-panel').open) {
      event.preventDefault();
      $('regions-panel').open = false;
      $('regions-toggle').focus();
    }
  });
  document.addEventListener('click', event => {
    if (event.target instanceof Element && !event.target.closest('#regions-panel')) $('regions-panel').open = false;
  });
  window.addEventListener('resize', positionOpenPanels);
  window.addEventListener('scroll', positionOpenPanels, true);
  function adjacentPage(offset) {
    const position = status.pages.findIndex(item => item.index === pageIndex);
    const target = status.pages[position + offset];
    if (target) changePage(target.index);
  }
  $('page-prev').addEventListener('click', () => adjacentPage(-1));
  $('page-next').addEventListener('click', () => adjacentPage(1));
  $('zoom').addEventListener('change', fitPage);
  $('view-original').addEventListener('click', () => { preview = 'original'; render(); });
  $('view-export').addEventListener('click', () => { if (isVerified()) { preview = 'export'; render(); } });
  for (const style of ['white', 'black']) $(`cover-style-${style}`).addEventListener('change', () => {
    if (isBusy() || !hasCase() || !$(`cover-style-${style}`).checked || coverStyle === style) return;
    coverStyle = style;
    coverStyleChanged = true;
    preview = 'original';
    render();
    // Native stage painting can be deferred; revoke companion links in this same event.
    window.AnonimExtras?.update(status, isBusy());
  });
  $('export').addEventListener('click', () => {
    if (status.pages.some(item => item.regions.some(region => region.selected))) {
      caseMutation('/api/export', {cover_style: coverStyle});
    }
  });
  $('region-label').addEventListener('change', () => {
    if (canEdit() && selectedRegion()) mutateRegion({ op: 'update', id: selectedId, label: $('region-label').value });
  });
  function deleteSelected() {
    if (!canEdit() || !selectedRegion()) return;
    mutateRegion({ op: 'delete', id: selectedId });
  }
  $('delete-region').addEventListener('click', deleteSelected);
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && drag) { cancelPointer(); return; }
    if (event.defaultPrevented || document.querySelector('dialog[open]')) return;
    if (event.target instanceof Element && event.target.closest('input, textarea, select, [contenteditable="true"]')) return;
    if ((event.key === 'Delete' || event.key === 'Backspace') && canEdit() && selectedRegion()) {
      event.preventDefault();
      deleteSelected();
    }
  });
  $('region-overlay').addEventListener('keydown', event => {
    const hit = event.target.closest('[data-region]');
    if (hit && (event.key === 'Enter' || event.key === ' ') && canEdit()) {
      event.preventDefault();
      if (tool === 'erase') { selectedId = hit.getAttribute('data-region'); deleteSelected(); }
      else selectRegion(hit.getAttribute('data-region'));
    }
  });
  $('region-overlay').addEventListener('pointerdown', startPointer);
  $('region-overlay').addEventListener('pointermove', movePointer);
  $('region-overlay').addEventListener('pointerup', endPointer);
  $('region-overlay').addEventListener('pointercancel', cancelPointer);
  $('region-overlay').addEventListener('lostpointercapture', () => { if (drag) cancelPointer(); });
  new ResizeObserver(fitPage).observe($('viewer'));

  async function initialize() {
    try {
      config = await api('/api/config');
      if (!config.token || !config.engines || !config.limits || !Array.isArray(config.categories)) throw new Error('No se ha podido cargar la configuración local.');
      syncThreads();
      text('upload-limit', `PDF · hasta ${config.limits.max_mib} MiB y ${config.limits.max_pages} páginas`);
      for (const engine of ['lite', 'specialist']) text(`${engine}-availability`, config.engines[engine]?.available ? '' : config.engines[engine]?.detail || 'No disponible en este equipo');
      show('ocr-resource', !config.ocr_available);
      text('ocr-resource', 'OCR no disponible. Falta un recurso local; el proceso no puede completar la verificación.');
      for (const category of config.categories) {
        const option = element('option', '', categoryName(category));
        option.value = category;
        option.selected = category === 'OTRO';
        $('draw-category').append(option);
      }
      render();
      applyStatus(await api('/api/status'));
    } catch (error) {
      announceError(error);
      renderControls();
    }
  }
  window.AnonimExtras?.connect({api, mutate:caseMutation, status:()=>status, context,
    busy:isBusy, verified:isVerified, error:announceError,
    notice:value=>{ if (!sessionExpired) { text('message-text', value); show('message', true); } }});
  I18n.onChange(() => {
    cancelPointer();
    for (const option of $('draw-category').options) option.textContent = categoryName(option.value);
    render();
  });
  initialize();
})();
