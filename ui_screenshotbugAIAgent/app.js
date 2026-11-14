/**
 * AITester4x - Screenshot to Bug Reporter (client)
 *
 * Builds the multipart payload by hand instead of serialising the <form>:
 * n8n indexes the parts positionally (field-0 .. field-4) into the Form
 * Trigger's formFields array, so the parts must always be present and in order.
 * An empty file input would otherwise send a zero-byte file part.
 */

(function () {
  'use strict';

  var MAX_EDGE = 1920;
  var COMPRESS_OVER_BYTES = 3.4 * 1024 * 1024; // Vercel request-body ceiling is 4.5 MB
  var MAX_ACCEPTED_BYTES = 10 * 1024 * 1024;
  var CLIENT_TIMEOUT_MS = 90_000;

  var form = document.getElementById('bug-form');
  var dropzone = document.getElementById('dropzone');
  var fileInput = document.getElementById('file-input');
  var preview = document.getElementById('preview');
  var previewImg = document.getElementById('preview-img');
  var previewName = document.getElementById('preview-name');
  var previewSize = document.getElementById('preview-size');
  var removeBtn = document.getElementById('remove-file');
  var fileError = document.getElementById('err-field-0');
  var submitBtn = document.getElementById('submit-btn');
  var btnLabel = submitBtn.querySelector('.btn-label');
  var status = document.getElementById('form-status');

  var successPanel = document.getElementById('success-panel');
  var successSummary = document.getElementById('success-summary');
  var errorPanel = document.getElementById('error-panel');
  var errorMessage = document.getElementById('error-message');
  var errorDetail = document.getElementById('error-detail');
  var fileAnotherBtn = document.getElementById('file-another');
  var retryBtn = document.getElementById('retry');

  var configBanner = document.getElementById('config-banner');
  var configBannerText = document.getElementById('config-banner-text');
  var settingsDialog = document.getElementById('settings-dialog');
  var settingsSummary = document.getElementById('settings-summary');

  var selectedFile = null;
  var previewUrl = null;
  var busy = false;
  var ticker = null;

  var inputLogs = document.getElementById('field-input-1');
  var inputSteps = document.getElementById('field-input-2');
  var inputEnvironment = document.getElementById('field-input-4');

  /* ------------------------------------------------------------ helpers -- */

  function formatBytes(bytes) {
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(0) + ' KB';
    return (bytes / 1024 / 1024).toFixed(1) + ' MB';
  }

  function selectedSeverity() {
    var checked = form.querySelector('input[name="severity"]:checked');
    return checked ? checked.value : '';
  }

  function setStatus(text) {
    status.textContent = text || '';
  }

  function setBusy(next) {
    busy = next;
    submitBtn.disabled = next;
    submitBtn.classList.toggle('is-busy', next);

    if (ticker) {
      clearInterval(ticker);
      ticker = null;
    }

    if (next) {
      var startedAt = Date.now();
      btnLabel.textContent = 'Working…';
      setStatus('Uploading your screenshot…');
      ticker = setInterval(function () {
        var seconds = Math.round((Date.now() - startedAt) / 1000);
        setStatus(
          seconds < 4
            ? 'Uploading your screenshot…'
            : seconds < 12
              ? 'Analysing the screenshot with the vision model…'
              : 'Drafting the report and creating the Jira issue… (' + seconds + 's)'
        );
      }, 1000);
    } else {
      btnLabel.textContent = 'Draft & file bug';
    }
  }

  function showFileError(message) {
    if (message) {
      fileError.textContent = message;
      fileError.hidden = false;
    } else {
      fileError.textContent = '';
      fileError.hidden = true;
    }
  }

  /* ----------------------------------------------------------- file pick -- */

  function setFile(file) {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      previewUrl = null;
    }

    selectedFile = file || null;

    if (!selectedFile) {
      preview.hidden = true;
      previewImg.removeAttribute('src');
      dropzone.classList.remove('has-file');
      fileInput.value = '';
      return;
    }

    previewUrl = URL.createObjectURL(selectedFile);
    previewImg.src = previewUrl;
    previewName.textContent = selectedFile.name;
    previewSize.textContent =
      formatBytes(selectedFile.size) +
      (selectedFile.type ? ' · ' + selectedFile.type.replace('image/', '').toUpperCase() : '');
    preview.hidden = false;
    dropzone.classList.add('has-file');
    showFileError(null);
  }

  /**
   * Screenshots are often full-page captures. Above the threshold we downscale
   * to MAX_EDGE on the long edge and re-encode as JPEG so the upload fits
   * inside Vercel's body limit. n8n does no server-side type checking on form
   * uploads, so the binary key stays "Screenshot" either way.
   */
  function compressIfNeeded(file) {
    if (file.size <= COMPRESS_OVER_BYTES) return Promise.resolve(file);

    return createImageBitmap(file)
      .then(function (bitmap) {
        var scale = Math.min(1, MAX_EDGE / Math.max(bitmap.width, bitmap.height));
        var width = Math.max(1, Math.round(bitmap.width * scale));
        var height = Math.max(1, Math.round(bitmap.height * scale));

        var canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;

        var ctx = canvas.getContext('2d');
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, width, height);
        ctx.drawImage(bitmap, 0, 0, width, height);
        if (bitmap.close) bitmap.close();

        return new Promise(function (resolve) {
          canvas.toBlob(
            function (blob) {
              if (!blob || blob.size >= file.size) {
                resolve(file);
                return;
              }
              var base = file.name.replace(/\.[^.]+$/, '');
              resolve(
                new File([blob], base + '.jpg', { type: 'image/jpeg', lastModified: Date.now() })
              );
            },
            'image/jpeg',
            0.85
          );
        });
      })
      .catch(function () {
        return file; // codec unavailable - send the original and let the size guard decide
      });
  }

  function acceptFile(file) {
    if (!file) return;

    if (!/^image\//.test(file.type) && !/\.(jpe?g|png|webp|gif)$/i.test(file.name)) {
      showFileError('That file is not an image. Use a PNG, JPG, WEBP or GIF screenshot.');
      return;
    }

    if (file.size > MAX_ACCEPTED_BYTES) {
      showFileError(
        'That image is ' + formatBytes(file.size) + '. The limit is 10 MB — crop or resize it first.'
      );
      return;
    }

    setFile(file);
  }

  fileInput.addEventListener('change', function () {
    acceptFile(fileInput.files && fileInput.files[0]);
  });

  ['dragenter', 'dragover'].forEach(function (type) {
    dropzone.addEventListener(type, function (event) {
      event.preventDefault();
      dropzone.classList.add('is-dragging');
    });
  });

  ['dragleave', 'dragend'].forEach(function (type) {
    dropzone.addEventListener(type, function () {
      dropzone.classList.remove('is-dragging');
    });
  });

  dropzone.addEventListener('drop', function (event) {
    event.preventDefault();
    dropzone.classList.remove('is-dragging');
    var files = event.dataTransfer && event.dataTransfer.files;
    if (files && files.length) acceptFile(files[0]);
  });

  // Dropping outside the dropzone would otherwise make the browser navigate to the file.
  window.addEventListener('dragover', function (event) {
    event.preventDefault();
  });
  window.addEventListener('drop', function (event) {
    event.preventDefault();
  });

  removeBtn.addEventListener('click', function () {
    setFile(null);
    fileInput.focus();
  });

  /* -------------------------------------------------------------- submit -- */

  function resetForm() {
    form.reset();
    setFile(null);
    showFileError(null);
    setStatus('');
  }

  function showSuccess(file, elapsedSeconds) {
    successSummary.textContent = '';

    var rows = [
      ['Screenshot', file.name + ' (' + formatBytes(file.size) + ')'],
      ['Severity', selectedSeverity() || 'Not specified — the AI will infer it'],
      ['Error logs', inputLogs.value.trim() ? 'Included' : 'Not provided'],
      ['Steps', inputSteps.value.trim() ? 'Included' : 'Not provided'],
      ['Environment', inputEnvironment.value.trim() || 'Not provided'],
      ['Time', elapsedSeconds + 's'],
    ];

    rows.forEach(function (row) {
      var dt = document.createElement('dt');
      dt.textContent = row[0];
      var dd = document.createElement('dd');
      dd.textContent = row[1];
      successSummary.appendChild(dt);
      successSummary.appendChild(dd);
    });

    successPanel.hidden = false;
    successPanel.focus();
  }

  function showFailure(message, detail) {
    errorMessage.textContent = message;
    if (detail) {
      errorDetail.textContent = detail;
      errorDetail.hidden = false;
    } else {
      errorDetail.textContent = '';
      errorDetail.hidden = true;
    }
    errorPanel.hidden = false;
    errorPanel.focus();
  }

  function buildPayload(file) {
    var data = new FormData();
    data.append('field-0', file, file.name);
    data.append('field-1', inputLogs.value.trim());
    data.append('field-2', inputSteps.value.trim());
    data.append('field-3', selectedSeverity());
    data.append('field-4', inputEnvironment.value.trim());
    return data;
  }

  form.addEventListener('submit', function (event) {
    event.preventDefault();
    if (busy) return;

    if (!selectedFile) {
      showFileError('Attach a screenshot before filing the bug.');
      dropzone.scrollIntoView({ behavior: 'smooth', block: 'center' });
      fileInput.focus();
      return;
    }

    showFileError(null);
    setBusy(true);

    var startedAt = Date.now();
    var controller = new AbortController();
    var timeoutId = setTimeout(function () {
      controller.abort();
    }, CLIENT_TIMEOUT_MS);

    compressIfNeeded(selectedFile)
      .then(function (file) {
        if (file !== selectedFile) {
          setStatus('Compressed ' + formatBytes(selectedFile.size) + ' to ' + formatBytes(file.size) + '.');
        }
        return fetch('/api/submit', {
          method: 'POST',
          body: buildPayload(file),
          signal: controller.signal,
        }).then(function (response) {
          return response.json().catch(function () {
            return { ok: response.ok, message: 'Unexpected response from the server.' };
          }).then(function (payload) {
            return { response: response, payload: payload, file: file };
          });
        });
      })
      .then(function (result) {
        clearTimeout(timeoutId);
        setBusy(false);

        if (result.payload && result.payload.ok) {
          setStatus('');
          showSuccess(result.file, Math.max(1, Math.round((Date.now() - startedAt) / 1000)));
          return;
        }

        showFailure(
          (result.payload && result.payload.message) ||
            'The n8n workflow did not accept the upload.',
          result.payload && result.payload.detail
        );
        setStatus('Submission failed.');
      })
      .catch(function (error) {
        clearTimeout(timeoutId);
        setBusy(false);

        if (error && error.name === 'AbortError') {
          showFailure(
            'The request took longer than 90 seconds and was stopped.',
            'The workflow may still be running in n8n — check Jira before retrying.'
          );
        } else {
          showFailure('Could not reach the upload service.', error && error.message);
        }
        setStatus('Submission failed.');
      });
  });

  fileAnotherBtn.addEventListener('click', function () {
    successPanel.hidden = true;
    resetForm();
    window.scrollTo({ top: 0, behavior: 'smooth' });
    fileInput.focus();
  });

  retryBtn.addEventListener('click', function () {
    errorPanel.hidden = true;
    setStatus('');
  });

  [successPanel, errorPanel].forEach(function (panel) {
    panel.addEventListener('click', function (event) {
      if (event.target === panel) panel.hidden = true;
    });
    panel.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') panel.hidden = true;
    });
  });

  /* ----------------------------------------------------------- settings -- */

  function renderConfig(payload) {
    settingsSummary.textContent = '';

    var rows = payload && payload.configured
      ? [
          ['Status', 'Connected'],
          ['Endpoint', payload.host + payload.path],
          ['Configured by', payload.source],
          ['Upload limit', formatBytes(payload.maxBodyBytes || 4 * 1024 * 1024)],
        ]
      : [['Status', 'Not configured'], ['Detail', (payload && payload.message) || 'Unknown']];

    rows.forEach(function (row) {
      var dt = document.createElement('dt');
      dt.textContent = row[0];
      var dd = document.createElement('dd');
      dd.textContent = row[1];
      settingsSummary.appendChild(dt);
      settingsSummary.appendChild(dd);
    });

    if (payload && payload.configured) {
      configBanner.hidden = true;
    } else {
      configBanner.hidden = false;
      if (payload && payload.message) configBannerText.textContent = payload.message;
    }
  }

  function loadConfig() {
    return fetch('/api/submit', { headers: { accept: 'application/json' } })
      .then(function (response) {
        return response.json();
      })
      .then(renderConfig)
      .catch(function () {
        renderConfig({ ok: false, configured: false, message: 'Could not reach the upload service.' });
      });
  }

  document.getElementById('open-settings').addEventListener('click', function () {
    if (typeof settingsDialog.showModal === 'function') {
      settingsDialog.showModal();
    } else {
      settingsDialog.setAttribute('open', '');
    }
  });

  document.getElementById('close-settings').addEventListener('click', function () {
    settingsDialog.close();
  });

  document.getElementById('recheck-config').addEventListener('click', function () {
    configBannerText.textContent = 'Checking…';
    loadConfig();
  });

  document.getElementById('test-connection').addEventListener('click', function () {
    var button = this;
    button.disabled = true;
    button.textContent = 'Testing…';
    loadConfig().then(function () {
      button.disabled = false;
      button.textContent = 'Test connection';
    });
  });

  loadConfig();
})();
