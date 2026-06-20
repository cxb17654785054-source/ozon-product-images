// Background Service Worker.
// Owns all backend writes for the 1688 collector.
console.log('[1688 collector] Background started');

const BACKENDS = [
  'http://localhost:8000',
  'http://localhost:8001',
  'http://127.0.0.1:8000',
  'http://127.0.0.1:8001',
];

chrome.runtime.onInstalled.addListener((details) => {
  console.log('[1688 collector] installed:', details.reason);
  chrome.storage.local.set({ collection: [], pipelineResults: [] });
});

async function syncToBackend(productData) {
  var lastError = '';
  var payloadSize = JSON.stringify(productData || {}).length;
  var attempts = [];
  console.log('[1688 collector] backend sync payload chars:', payloadSize);

  for (var i = 0; i < BACKENDS.length; i++) {
    var url = BACKENDS[i] + '/api/collection/store';
    try {
      var resp = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(productData),
      });
      if (resp.ok) {
        var json = await resp.json();
        console.log('[1688 collector] backend sync success:', url, json.product_id);
        return {
          success: true,
          backend: url,
          endpoint: url,
          status: resp.status,
          product_id: json.product_id,
          idempotent_replay: Boolean(json.idempotent_replay),
          offer_id: json.offer_id || '',
          canonical_url: json.canonical_url || '',
          collected_at: json.collected_at || '',
          updated_at: json.updated_at || '',
          visible_in_frontend: json.visible_in_frontend !== false,
          attempts: attempts.concat([{ endpoint: url, status: resp.status, success: true }]),
          payload_size: payloadSize,
        };
      }

      var errText = await resp.text();
      lastError = 'HTTP ' + resp.status + ': ' + errText.substring(0, 500);
      attempts.push({ endpoint: url, status: resp.status, success: false, error: lastError });
      console.log('[1688 collector] backend returned error:', url, lastError);
    } catch (e) {
      lastError = e.message;
      attempts.push({ endpoint: url, status: 0, success: false, error: lastError });
      console.log('[1688 collector] backend unavailable:', url, e.message);
    }
  }

  console.log('[1688 collector] all backend sync attempts failed:', lastError);
  return {
    success: false,
    error: lastError || 'all_backends_failed',
    endpoint: attempts.length > 0 ? attempts[attempts.length - 1].endpoint : '',
    status: attempts.length > 0 ? attempts[attempts.length - 1].status : 0,
    attempts: attempts,
    payload_size: payloadSize,
  };
}

function summarizeAttempts(attempts) {
  return (attempts || []).map(function(attempt) {
    var endpoint = attempt.endpoint || '';
    var status = attempt.status || 0;
    var error = (attempt.error || '').replace(/\s+/g, ' ').substring(0, 180);
    return endpoint + ' -> ' + (status || 'fetch_failed') + (error ? ' ' + error : '');
  }).join(' | ');
}

function firstUsefulAttemptError(attempts) {
  var list = attempts || [];
  for (var i = 0; i < list.length; i++) {
    if (list[i].status && list[i].error) return list[i].error;
  }
  for (var j = 0; j < list.length; j++) {
    if (list[j].error) return list[j].error;
  }
  return '';
}

async function saveImageAssetsToBackend(productId, assets, backendHint) {
  var bases = [];
  function remember(raw) {
    if (!raw || typeof raw !== 'string') return;
    var base = raw.replace(/\/api\/collection\/store.*$/i, '').replace(/\/api\/collection\/.*$/i, '');
    if (base && bases.indexOf(base) === -1) bases.push(base);
  }
  remember(backendHint);
  BACKENDS.forEach(remember);

  var attempts = [];
  var payload = JSON.stringify({ assets: assets || [] });
  for (var i = 0; i < bases.length; i++) {
    var endpoint = bases[i] + '/api/collection/products/' + productId + '/image-assets';
    try {
      var resp = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: payload,
      });
      var text = await resp.text();
      var json = {};
      try { json = text ? JSON.parse(text) : {}; } catch(e) {}
      if (resp.ok && json && json.success) {
        json.endpoint = endpoint;
        json.attempts = attempts.concat([{ endpoint: endpoint, status: resp.status, success: true }]);
        return json;
      }
      var error = (json && (json.detail || json.error)) || text || ('HTTP ' + resp.status);
      attempts.push({ endpoint: endpoint, status: resp.status, success: false, error: error });
    } catch (e) {
      attempts.push({ endpoint: endpoint, status: 0, success: false, error: e.message });
    }
  }

  return {
    success: false,
    error: firstUsefulAttemptError(attempts) || 'image_assets_save_not_attempted',
    attempt_summary: summarizeAttempts(attempts),
    attempts: attempts,
    payload_size: payload.length,
  };
}

function sendTabMessageWithTimeout(tabId, message, timeoutMs) {
  return Promise.race([
    chrome.tabs.sendMessage(tabId, message),
    new Promise(function(_, reject) {
      setTimeout(function() {
        reject(new Error('tab_message_timeout_' + timeoutMs + 'ms'));
      }, timeoutMs);
    }),
  ]);
}

async function injectCollectorContentScript(tabId, reason) {
  try {
    await chrome.scripting.executeScript({
      target: { tabId: tabId },
      files: ['image_extractor.js', 'content.js'],
    });
    console.log('[1688 collector] content script injected:', reason, tabId);
    return true;
  } catch (e) {
    console.log('[1688 collector] content script injection failed:', reason, tabId, e.message);
    return false;
  }
}

async function ensureCollectorContentReady(tabId) {
  try {
    var ping = await sendTabMessageWithTimeout(tabId, { type: 'PING_COLLECTOR' }, 3000);
    if (ping && (ping.loaded || ping.success || ping.ready)) {
      return { ready: true, injected: false, ping: ping };
    }
  } catch (firstError) {
    console.log('[1688 collector] content ping failed, trying injection:', firstError && firstError.message);
  }

  var injected = await injectCollectorContentScript(tabId, 'collect_current_offer_v2');
  if (!injected) {
    return { ready: false, injected: false, error: 'content_script_injection_failed' };
  }

  await new Promise(function(resolve) { setTimeout(resolve, 1200); });
  try {
    var pingAfterInject = await sendTabMessageWithTimeout(tabId, { type: 'PING_COLLECTOR' }, 5000);
    return {
      ready: !!(pingAfterInject && (pingAfterInject.loaded || pingAfterInject.success || pingAfterInject.ready)),
      injected: true,
      ping: pingAfterInject || null,
      error: pingAfterInject ? '' : 'content_script_ping_empty',
    };
  } catch (injectError) {
    return {
      ready: false,
      injected: true,
      error: injectError.message || 'content_script_unavailable',
    };
  }
}

async function collectCurrentOfferV2(tabId) {
  if (!tabId) {
    return { success: false, error: 'missing_tab_id' };
  }

  var readiness = await ensureCollectorContentReady(tabId);
  if (!readiness.ready) {
    return { success: false, error: readiness.error || 'content_script_not_ready', readiness: readiness };
  }

  var pageResult = await sendTabMessageWithTimeout(tabId, { type: 'GET_PRODUCT_DATA' }, 25000);
  if (!pageResult || !pageResult.success || !pageResult.data) {
    return {
      success: false,
      error: (pageResult && pageResult.error) || 'page_product_data_unavailable',
      readiness: readiness,
      pageResult: pageResult || null,
    };
  }

  var productData = pageResult.data;
  const backendSync = await syncToBackend(productData);
  return {
    success: !!(backendSync && backendSync.success),
    productData: productData,
    backendSync: backendSync,
    diagnostics: pageResult.diagnostics || productData.collector_diagnostics || null,
    readiness: readiness,
    visible_in_frontend: !!(backendSync && backendSync.visible_in_frontend),
    error: backendSync && backendSync.success ? '' : ((backendSync && backendSync.error) || 'backend_sync_failed'),
  };
}

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  console.log('[1688 collector] message:', msg.type);

  if (msg.type === 'COLLECT_CURRENT_OFFER_V2') {
    collectCurrentOfferV2(msg.tabId).then(function(result) {
      reply(result);
    }).catch(function(e) {
      reply({ success: false, error: e.message || 'collect_current_offer_v2_failed' });
    });
    return true;
  }

  if (msg.type === 'SYNC_TO_BACKEND') {
    syncToBackend(msg.productData).then(function(result) {
      reply(result);
    });
    return true;
  }

  if (msg.type === 'SAVE_IMAGE_ASSETS') {
    saveImageAssetsToBackend(msg.productId, msg.assets, msg.backendHint).then(function(result) {
      reply(result);
    });
    return true;
  }

  if (msg.type === 'COLLECTION_UPDATED') {
    reply({ success: true });
    return true;
  }

  if (msg.type === 'GET_COLLECTION') {
    chrome.storage.local.get(['collection'], (result) => {
      reply({ success: true, collection: result.collection || [] });
    });
    return true;
  }

  return true;
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.status === 'complete' && tab.url && tab.url.includes('1688.com')) {
    console.log('[1688 collector] 1688 page loaded:', tab.url);
    injectCollectorContentScript(tabId, 'tab_complete');
  }
});
