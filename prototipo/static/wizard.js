'use strict';

// UI-only state: the server remains the authority for reviews and verified exports.
(function (root, factory) {
  const wizard = factory();
  if (typeof module === 'object' && module.exports) module.exports = wizard;
  else root.AnonimWizard = wizard;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  const states = new Set(['empty', 'analysing', 'ready', 'exporting', 'verified', 'failed', 'cancelled']);

  function mayDownload(snapshot) {
    const status = snapshot.status || {};
    return status.state === 'verified' && status.export?.verified === true
      && typeof status.document_id === 'string' && status.document_id.length > 0
      && Number.isInteger(status.revision) && status.revision >= 0
      && Array.isArray(status.pages) && status.pages.length > 0
      && !snapshot.operation && !snapshot.exportDirty
      && (snapshot.expectedRevision === undefined || snapshot.expectedRevision === status.revision);
  }

  function verifiedPreview(snapshot, previousKey, currentPreview) {
    if (!mayDownload(snapshot)) {
      return { preview: 'original', verifiedKey: snapshot.status?.document_id ? previousKey : '' };
    }
    const verifiedKey = `${snapshot.status.document_id}:${snapshot.status.revision}`;
    return { preview: verifiedKey !== previousKey ? 'export' : currentPreview === 'export' ? 'export' : 'original', verifiedKey };
  }

  function pageReviewPayload({ page, imageLoaded, busy, preview }) {
    if (!page || !Number.isInteger(page.index) || !imageLoaded || busy || preview !== 'original'
      || (page.reviewed === true && page.ocr_reviewed === true)) return null;
    return { page: page.index, ocr_confirmed: true };
  }

  function recommendedThreads(engine) { return engine?.recommended_threads === 4 ? 4 : 1; }

  function stage(snapshot) {
    const status = snapshot.status || {};
    if (snapshot.pendingAction === 'reset') return 'empty';
    if (snapshot.pendingAction === 'analyze' || status.state === 'analysing') return 'processing';
    if (snapshot.pendingAction === 'export' || status.state === 'exporting') return 'export';
    if (snapshot.chooseModel && snapshot.hasFile) return 'model';
    if (snapshot.reviewAfterError && status.document_id && status.pages?.length) return 'review';
    if (status.state === 'failed' || status.state === 'cancelled') return 'error';
    if (mayDownload(snapshot)) return 'verified';
    if (status.document_id && status.pages?.length) return 'review';
    if (snapshot.hasFile) return snapshot.uploadConfirmed ? 'model' : 'upload';
    return 'empty';
  }

  function reset(snapshot) {
    return { status: { state: 'empty', pages: [] }, generation: (snapshot.generation || 0) + 1,
      hasFile: false, uploadConfirmed: false, chooseModel: false, operation: false, pendingAction: '', exportDirty: false };
  }

  function acceptsStatus(snapshot, next, expectedGeneration) {
    if (expectedGeneration !== snapshot.generation || !next || !states.has(next.state) || !Array.isArray(next.pages)) return false;
    const previous = snapshot.status || {};
    return !(previous.document_id && previous.document_id === next.document_id
      && Number.isInteger(previous.revision) && (!Number.isInteger(next.revision) || next.revision < previous.revision));
  }

  function fileError(file, maxMib) {
    if (!file || (!String(file.name || '').toLowerCase().endsWith('.pdf') && file.type !== 'application/pdf')) return 'Elige un archivo PDF.';
    if (!Number.isFinite(file.size) || file.size <= 0) return 'El PDF está vacío. Elige otro archivo.';
    if (file.size > maxMib * 1024 * 1024) return `El PDF supera el límite de ${maxMib} MiB.`;
    return '';
  }

  function hasPdfHeader(buffer) {
    const bytes = new Uint8Array(buffer);
    const signature = [37, 80, 68, 70, 45];
    for (let index = 0; index <= Math.min(bytes.length, 1024) - signature.length; index++) {
      if (signature.every((byte, offset) => bytes[index + offset] === byte)) return true;
    }
    return false;
  }

  async function clearServerCase(documentId, { readStatus, deleteDocument, isCurrent }) {
    let conflictedRevision = null;
    for (let attempt = 0; attempt < 2; attempt++) {
      const latest = await readStatus();
      if (!isCurrent()) return false;
      if (latest?.state === 'empty' && !latest.document_id) return true;
      if (!documentId || latest?.document_id !== documentId) {
        throw new Error('El documento ha cambiado. No se ha eliminado el nuevo caso. Compruébalo antes de usar Nuevo archivo otra vez.');
      }
      if (!Number.isInteger(latest.revision) || latest.revision < 0) {
        throw new Error('No se ha recibido una revisión válida para eliminar el caso.');
      }
      if (conflictedRevision !== null && latest.revision <= conflictedRevision) {
        throw new Error('No se ha podido eliminar el caso: el conflicto no corresponde a una revisión más reciente. Vuelve a intentarlo.');
      }
      try {
        await deleteDocument({ document_id: documentId, revision: latest.revision });
        return isCurrent();
      } catch (error) {
        if (error.status !== 409) throw error;
        if (attempt === 1) throw new Error('El documento sigue cambiando. No se ha eliminado el caso. Vuelve a usar Nuevo archivo cuando termine el cambio.');
        conflictedRevision = latest.revision;
      }
    }
    return false;
  }

  async function waitForReset({ readStatus, isCurrent, pause, now, timeoutMs = 10000 }) {
    const deadline = now() + timeoutMs;
    while (isCurrent()) {
      const latest = await readStatus();
      if (!isCurrent()) return false;
      if (latest?.document_id) throw new Error('El documento ha cambiado durante la limpieza. No se ha eliminado el nuevo caso.');
      if (latest?.state !== 'empty') throw new Error('No se ha recibido un estado válido de limpieza del caso.');
      if (latest.reset_pending !== true) return true;
      const remaining = deadline - now();
      if (remaining <= 0) throw new Error('La limpieza del proceso anterior está tardando más de lo previsto. Espera a que termine antes de cargar otro archivo.');
      await pause(Math.min(75, remaining));
    }
    return false;
  }

  return { stage, mayDownload, verifiedPreview, pageReviewPayload, recommendedThreads, reset, acceptsStatus, fileError, hasPdfHeader, clearServerCase, waitForReset };
});
