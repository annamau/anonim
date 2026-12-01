'use strict';

(() => {
  const $ = id => document.getElementById(id);
  const I18n = window.AnonimI18n;
  const names = {PERSONA:'Persona', EMPRESA:'Empresa', DNI_NIF:'DNI / NIF', DIRECCION:'Dirección', NSS:'Seguridad Social', CUENTA:'Cuenta bancaria', REFERENCIA:'Referencia', CODIGO:'Código', EMAIL:'Correo', TELEFONO:'Teléfono', OTRO:'Otro dato'};
  let host;
  let busy = false;
  let previousCase;
  let previousRevision;
  let mappingGeneration = 0;
  let restorationGeneration = 0;
  let restorationToken = null;
  let expiryTimer = null;
  const openers = new WeakMap();

  function node(tag, text, className) {
    const result = document.createElement(tag);
    if (text !== undefined) I18n.bindText(result, text);
    if (className) result.className = className;
    return result;
  }

  function rawNode(tag, value, className) {
    const result = node(tag, undefined, className);
    result.textContent = value;
    return result;
  }

  function error(id, value) {
    I18n.bindText($(id), value instanceof Error ? value.message : String(value || ''));
    $(id).hidden = !value;
  }

  function closeMenu() {
    $('extras-menu').hidden = true;
    $('extras-open').setAttribute('aria-expanded', 'false');
  }

  function showDialog(id, opener = document.activeElement) {
    closeMenu();
    if ($('download-menu')) $('download-menu').hidden = true;
    $('download-more')?.setAttribute('aria-expanded', 'false');
    openers.set($(id), opener);
    $(id).showModal();
  }

  function clearMapping() {
    mappingGeneration += 1;
    $('mapping-form').reset();
    $('mapping-rows').replaceChildren();
    error('mapping-error', '');
  }

  function clearRestoration(clearServer = true) {
    restorationGeneration += 1;
    restorationToken = null;
    if (expiryTimer !== null) clearTimeout(expiryTimer);
    expiryTimer = null;
    $('restoration-form').reset();
    $('restoration-form').hidden = false;
    $('restoration-preview').hidden = true;
    $('restoration-changes').replaceChildren();
    I18n.bindText($('restoration-summary'), '');
    I18n.bindText($('restoration-unused'), '');
    $('restoration-reviewed').checked = false;
    $('restoration-confirm').disabled = true;
    $('restoration-confirm').hidden = false;
    $('restoration-download').hidden = true;
    $('restoration-download').removeAttribute('href');
    error('restoration-error', '');
    if (clearServer && host) void host.api('/api/restoration', {method:'DELETE'}).catch(() => {});
  }

  function refreshTerms() {
    const list = $('applied-terms');
    list.replaceChildren();
    for (const term of host.status().features?.terms || []) {
      const row = node('li');
      row.append(node('span', term.operation === 'include' ? 'Cubrir' : 'Conservar'), document.createTextNode(`: ${term.term}`));
      list.append(row);
    }
    if (!list.children.length) list.append(node('li', 'Todavía no hay términos.'));
  }

  function update(status, rootBusy = false) {
    if (!host) return;
    const caseId = status.document_id || null;
    const changed = previousCase !== undefined && (previousCase !== caseId || previousRevision !== status.revision);
    if (changed) {
      for (const id of ['terms-dialog', 'mapping-dialog']) if ($(id).open) $(id).close();
      clearMapping();
      if (previousCase !== status.document_id) {
        if ($('restoration-dialog').open) $('restoration-dialog').close();
        clearRestoration();
      }
    }
    previousCase = status.document_id || null;
    previousRevision = status.revision;
    const blocked = rootBusy || busy || status.workflow_busy;
    $('extras-terms').disabled = blocked || !status.pages?.length;
    $('extras-undo').disabled = blocked || !status.features?.can_undo;
    $('extras-restore').disabled = blocked;
    $('mapping-open').disabled = blocked || !host.verified();
    $('term-submit').disabled = blocked;
    $('mapping-submit').disabled = blocked;
    $('restoration-submit').disabled = blocked;
    const verified = host.verified();
    $('mapping-open').hidden = !verified;
    for (const [id, kind, available] of [
      ['download-mapping','mapping',status.features?.mapping_available],
      ['download-prompt','prompt',status.features?.prompt_available]
    ]) {
      const link = $(id);
      link.hidden = !verified || !available;
      if (verified && available) link.href = `/api/download/${kind}?${new URLSearchParams(host.context())}`;
      else link.removeAttribute('href');
    }
    // Equivalences are useful even when the OCR companion is empty.
    if (verified) $('download-more').hidden = false;
    const select = $('term-category');
    if (!select.options.length) {
      for (const category of Object.keys(names)) {
        const option = node('option', names[category]);
        option.value = category;
        select.append(option);
      }
    }
    refreshTerms();
  }

  async function openMapping() {
    if (busy || !host.verified()) return;
    clearMapping();
    const generation = mappingGeneration;
    const context = host.context();
    busy = true;
    update(host.status(), host.busy());
    try {
      const data = await host.api('/api/mapping/candidates?' + new URLSearchParams(context));
      if (generation !== mappingGeneration || context.document_id !== host.status().document_id || context.revision !== host.status().revision) return;
      if (!data.candidates?.length) throw new Error('No hay etiquetas de texto para guardar. Las áreas gráficas no tienen una equivalencia de Word.');
      for (const row of data.candidates) {
        const wrapper = node('div', undefined, 'mapping-row');
        const input = node('input');
        input.id = 'mapping-value-' + row.label;
        input.dataset.label = row.label;
        input.maxLength = 500;
        input.required = true;
        input.autocomplete = 'off';
        const label = rawNode('label', '[' + row.label + ']');
        label.htmlFor = input.id;
        wrapper.append(label);
        if (row.values.length === 1) input.value = row.values[0];
        else {
          const choice = node('select', undefined, 'mapping-options');
          const readingsLabel = () => choice.setAttribute('aria-label', `${I18n.t('Lecturas de')} ${row.label}`);
          readingsLabel();
          // The safe label remains unchanged; only its UI prefix is translated.
          choice.dataset.readingLabel = row.label;
          choice.append(node('option', 'Elige una lectura o escribe el dato correcto'));
          for (const value of row.values) {
            const option = rawNode('option', value);
            option.value = value;
            choice.append(option);
          }
          choice.addEventListener('change', () => { input.value = choice.selectedIndex ? choice.value : ''; $('mapping-reviewed').checked = false; });
          wrapper.append(choice);
        }
        input.addEventListener('input', () => { $('mapping-reviewed').checked = false; });
        wrapper.append(input);
        $('mapping-rows').append(wrapper);
      }
      showDialog('mapping-dialog', $('mapping-open'));
    } catch (failure) { host.error(failure); }
    finally { busy = false; update(host.status(), host.busy()); }
  }

  function showRestoration(data) {
    restorationToken = data.token;
    $('restoration-form').hidden = true;
    $('restoration-preview').hidden = false;
    I18n.bindText($('restoration-summary'), `${data.report.replacements} sustituciones para revisar`);
    $('restoration-changes').replaceChildren();
    for (const change of data.report.previews || []) {
      const box = node('div', undefined, 'restoration-change');
      box.append(rawNode('p', change.before, 'restoration-before'), rawNode('p', change.after, 'restoration-after'));
      $('restoration-changes').append(box);
    }
    const unused = data.report.unused_labels?.length || 0;
    I18n.bindText($('restoration-unused'), unused ? `${unused} etiquetas del mapa no aparecen en este borrador.` : '');
    $('restoration-summary').focus();
    expiryTimer = setTimeout(() => {
      clearRestoration();
      error('restoration-error', 'La vista previa ha caducado. Vuelve a cargar los archivos.');
    }, Math.min(300, Number(data.expires_in) || 300) * 1000);
  }

  function connect(callbacks) {
    host = callbacks;
    const control = node('div', undefined, 'extras-control');
    const launcher = node('button', undefined, 'extras-launch');
    launcher.id = 'extras-open'; launcher.type = 'button';
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 20 20'); svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('fill', 'none'); svg.setAttribute('stroke', 'currentColor');
    const gear = document.createElementNS(svg.namespaceURI, 'path');
    gear.setAttribute('d', 'm8 2-.5 2-1.3.8-2-.6-2 3.5 1.5 1.4v1.8l-1.5 1.4 2 3.5 2-.6 1.3.8.5 2h4l.5-2 1.3-.8 2 .6 2-3.5-1.5-1.4V9.1l1.5-1.4-2-3.5-2 .6-1.3-.8-.5-2Z');
    const centre = document.createElementNS(svg.namespaceURI, 'circle');
    centre.setAttribute('cx', '10'); centre.setAttribute('cy', '10'); centre.setAttribute('r', '2.5');
    svg.append(gear, centre); launcher.append(svg);
    I18n.bindAttribute(launcher, 'title', 'Ajustes');
    I18n.bindAttribute(launcher, 'aria-label', 'Ajustes'); launcher.setAttribute('aria-expanded', 'false'); launcher.setAttribute('aria-controls', 'extras-menu');
    const menu = node('div', undefined, 'extras-menu'); menu.id = 'extras-menu'; menu.hidden = true;
    for (const [id, title] of [['extras-undo','Deshacer · Ctrl/⌘ Z'],['extras-terms','Términos del documento'],['extras-restore','Restaurar un Word']]) {
      const button = node('button', title); button.id = id; button.type = 'button'; menu.append(button);
    }
    const languageLabel = node('label', 'Idioma', 'extras-language-label'); languageLabel.htmlFor = 'ui-language';
    const language = node('select', undefined, 'extras-language'); language.id = 'ui-language';
    for (const [value, name] of [['es', 'Español'], ['en', 'English']]) {
      const option = rawNode('option', name); option.value = value; language.append(option);
    }
    language.value = I18n.locale;
    language.addEventListener('change', () => { if (!I18n.setLocale(language.value)) language.value = I18n.locale; });
    menu.append(languageLabel, language);
    control.append(launcher, menu);
    document.querySelector('.header-actions').prepend(control);
    const mappingButton = node('button', 'Guardar equivalencias', 'extras-download'); mappingButton.id = 'mapping-open'; mappingButton.type = 'button';
    const downloadMapping = node('a', 'Equivalencias (.anonim)', 'extras-download'); downloadMapping.id = 'download-mapping'; downloadMapping.download = 'equivalencias.anonim'; downloadMapping.hidden = true;
    const downloadPrompt = node('a', 'Texto para IA', 'extras-download'); downloadPrompt.id = 'download-prompt'; downloadPrompt.download = 'texto-para-ia.txt'; downloadPrompt.hidden = true;
    $('download-menu').append(mappingButton, downloadMapping, downloadPrompt);
    launcher.addEventListener('click', () => { menu.hidden = !menu.hidden; launcher.setAttribute('aria-expanded', String(!menu.hidden)); });
    document.addEventListener('pointerdown', event => { if (!control.contains(event.target)) closeMenu(); });
    $('extras-undo').addEventListener('click', () => { closeMenu(); void host.mutate('/api/undo', {}, true); });
    $('extras-terms').addEventListener('click', () => { error('terms-error',''); refreshTerms(); showDialog('terms-dialog', $('extras-terms')); });
    $('extras-restore').addEventListener('click', () => { clearRestoration(); showDialog('restoration-dialog', launcher); });
    mappingButton.addEventListener('click', openMapping);
    I18n.onChange(() => {
      language.value = I18n.locale;
      for (const choice of $('mapping-rows').querySelectorAll('[data-reading-label]')) choice.setAttribute('aria-label', `${I18n.t('Lecturas de')} ${choice.dataset.readingLabel}`);
    });
    for (const button of document.querySelectorAll('[data-close-extra]')) button.addEventListener('click', () => $(button.dataset.closeExtra).close());
    for (const id of ['terms-dialog','mapping-dialog','restoration-dialog']) {
      $(id).addEventListener('close', () => {
        if (id === 'mapping-dialog') clearMapping();
        if (id === 'terms-dialog') { $('terms-form').reset(); $('applied-terms').replaceChildren(); }
        if (id === 'restoration-dialog') clearRestoration();
        const opener = openers.get($(id));
        if (opener?.isConnected && !opener.hidden && !opener.disabled) opener.focus();
        else launcher.focus();
      });
    }
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape') closeMenu();
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z' && !event.shiftKey && !event.target.closest('input,textarea,select,[contenteditable=true]') && !document.querySelector('dialog[open]') && !host.busy() && !busy && host.status().features?.can_undo) {
        event.preventDefault(); void host.mutate('/api/undo', {}, true);
      }
    });
    $('term-operation').addEventListener('change', () => { $('term-category-wrap').hidden = $('term-operation').value === 'exclude'; });
    $('terms-form').addEventListener('submit', async event => {
      event.preventDefault();
      if (busy || host.busy()) return;
      error('terms-error','');
      const payload = {operation:$('term-operation').value, term:$('custom-term').value};
      if (payload.operation === 'include') payload.category = $('term-category').value;
      const result = await host.mutate('/api/terms', payload, true);
      if (result) $('terms-dialog').close();
    });
    $('mapping-form').addEventListener('submit', async event => {
      event.preventDefault();
      if (busy || host.busy()) return;
      if ($('mapping-password').value !== $('mapping-password-again').value) return error('mapping-error', 'Las contraseñas no coinciden.');
      const replacements = {};
      for (const input of $('mapping-rows').querySelectorAll('input[data-label]')) replacements[input.dataset.label] = input.value;
      const password = $('mapping-password').value;
      $('mapping-password').value = $('mapping-password-again').value = '';
      const generation = mappingGeneration;
      const result = await host.mutate('/api/mapping', {replacements,password,mapping_reviewed:$('mapping-reviewed').checked}, false);
      if (generation !== mappingGeneration) return;
      if (result) {
        $('mapping-dialog').close();
        host.notice('Equivalencias protegidas. Descarga el archivo .anonim y el «Texto para IA» desde la flecha de descargas.');
      } else error('mapping-error', 'No se guardaron las equivalencias. Comprueba los datos y vuelve a introducir la contraseña.');
    });
    $('restoration-form').addEventListener('submit', async event => {
      event.preventDefault();
      if (busy || host.busy()) return;
      error('restoration-error','');
      const form = new FormData();
      form.append('mapping', $('restoration-mapping').files[0]); form.append('word', $('restoration-word').files[0]); form.append('password', $('restoration-password').value);
      $('restoration-password').value = '';
      const generation = ++restorationGeneration;
      busy = true; update(host.status(), host.busy());
      try {
        const data = await host.api('/api/restoration/preview', {method:'POST',body:form});
        if (generation === restorationGeneration && $('restoration-dialog').open) showRestoration(data);
      } catch (failure) { if (generation === restorationGeneration) error('restoration-error', failure); }
      finally { busy = false; update(host.status(), host.busy()); }
    });
    $('restoration-reviewed').addEventListener('change', () => { $('restoration-confirm').disabled = !$('restoration-reviewed').checked || !restorationToken || busy; });
    $('restoration-confirm').addEventListener('click', async () => {
      if (busy || !restorationToken || !$('restoration-reviewed').checked) return;
      const token = restorationToken; const generation = restorationGeneration;
      busy = true; $('restoration-confirm').disabled = true;
      try {
        await host.api('/api/restoration/confirm', {method:'POST',json:{token,reviewed:true}});
        if (generation !== restorationGeneration) return;
        $('restoration-download').href = '/api/restoration/download/' + encodeURIComponent(token);
        $('restoration-download').hidden = false; $('restoration-confirm').hidden = true;
        $('restoration-download').focus();
      } catch (failure) { if (generation === restorationGeneration) error('restoration-error', failure); }
      finally { busy = false; update(host.status(), host.busy()); }
    });
    update(host.status(), host.busy());
  }

  window.AnonimExtras = {connect,update,reset() {
    for (const id of ['terms-dialog','mapping-dialog','restoration-dialog']) if ($(id)?.open) $(id).close();
    clearMapping(); clearRestoration(); closeMenu();
  }};
})();
