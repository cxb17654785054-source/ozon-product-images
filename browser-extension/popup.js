// ─── 1688数据采集器 - Popup JS ───
// 管理商品采集、存储、批量流水线执行

const API_BASE = 'http://localhost:8000';
let collection = [];
let currentTab = 'collect';
let manualImageAssets = [];

function normalize1688Url(url) {
  try {
    const parsed = new URL(url || '');
    const offerMatch = parsed.href.match(/\/offer\/(\d+)\.html/i);
    if (offerMatch) return `https://detail.1688.com/offer/${offerMatch[1]}.html`;
    parsed.hash = '';
    parsed.search = '';
    return parsed.href;
  } catch (e) {
    return url || '';
  }
}

function is1688OfferUrl(url) {
  return /(?:detail\.)?1688\.com\/offer\/\d+\.html/i.test(url || '');
}

function sendTabMessageWithTimeout(tabId, message, timeoutMs) {
  return Promise.race([
    chrome.tabs.sendMessage(tabId, message),
    new Promise((_, reject) => {
      setTimeout(() => reject(new Error('tab_message_timeout_' + timeoutMs + 'ms')), timeoutMs);
    }),
  ]);
}

function isCollectorPingReady(ping) {
  return !!(ping && (ping.loaded || ping.success || ping.ready));
}

function hasMeaningfulCollectionValue(value) {
  if (value === undefined || value === null) return false;
  if (typeof value === 'string') {
    const trimmed = value.trim();
    return trimmed !== '' && trimmed !== '[]' && trimmed !== '"[]"';
  }
  if (Array.isArray(value)) return value.length > 0;
  if (typeof value === 'number') return value > 0;
  return true;
}

function mergeFreshCollectionProduct(existing, fresh) {
  const merged = Object.assign({}, existing || {});
  Object.keys(fresh || {}).forEach((key) => {
    const freshValue = fresh[key];
    if (hasMeaningfulCollectionValue(freshValue) || !hasMeaningfulCollectionValue(merged[key])) {
      merged[key] = freshValue;
    }
  });

  ['id', 'collectedAt', 'sell_price_rub', 'logistics_type', 'fulfillment'].forEach((key) => {
    if (hasMeaningfulCollectionValue(existing && existing[key]) && !hasMeaningfulCollectionValue(fresh && fresh[key])) {
      merged[key] = existing[key];
    }
  });

  const productUrl = normalize1688Url(merged.url_1688 || merged.url || '');
  merged.url_1688 = productUrl;
  merged.url = productUrl || merged.url || '';
  merged.collectedAt = (existing && existing.collectedAt) || new Date().toISOString();
  merged.updatedAt = new Date().toISOString();
  return merged;
}

// ─── 初始化 ───
document.addEventListener('DOMContentLoaded', async () => {
  console.log('[Popup] 初始化中...');

  await checkConnection();
  await checkCurrentPage();
  await loadCollection();

  // 绑定所有按钮事件
  bindEvents();

  // 监听storage变化，实时更新列表
  chrome.storage.onChanged.addListener((changes, namespace) => {
    if (namespace === 'local' && changes.collection) {
      collection = changes.collection.newValue || [];
      renderCollectionList();
      updateCounts();
      updateBatchButtonState();
    }
  });

  console.log('[Popup] 初始化完成, 商品数量:', collection.length);
});

// ─── 绑定所有事件 ───
function bindEvents() {
  // Tab切换
  const tabCollect = document.getElementById('tab-collect');
  const tabList = document.getElementById('tab-list');
  if (tabCollect) tabCollect.addEventListener('click', () => switchTab('collect'));
  if (tabList) tabList.addEventListener('click', () => switchTab('list'));

  // 采集按钮
  const btnCollect = document.getElementById('btn-collect');
  if (btnCollect) btnCollect.addEventListener('click', collectCurrentPage);

  const btnImageAssets = document.getElementById('btn-image-assets');
  if (btnImageAssets) btnImageAssets.addEventListener('click', loadManualImageAssets);

  const btnSelectDetailAssets = document.getElementById('btn-select-detail-assets');
  if (btnSelectDetailAssets) btnSelectDetailAssets.addEventListener('click', selectOnlyDetailAssets);

  const btnSaveImageAssets = document.getElementById('btn-save-image-assets');
  if (btnSaveImageAssets) btnSaveImageAssets.addEventListener('click', saveManualImageAssets);

  // 批量处理按钮
  const btnBatch = document.getElementById('btn-batch');
  if (btnBatch) {
    btnBatch.addEventListener('click', async function() {
      console.log('[Popup] 批量按钮点击事件触发!');
      await runBatchPipeline();
    });
    console.log('[Popup] 批量按钮点击事件已绑定');
  }

  // 同步到平台按钮
  const btnSync = document.getElementById('btn-sync-platform');
  if (btnSync) {
    btnSync.addEventListener('click', async function() {
      console.log('[Popup] 同步到平台按钮点击事件触发!');
      await syncCollectionToBackend({ showProgress: true });
    });
  }

  // 刷新按钮
  const btnRefresh = document.getElementById('btn-refresh');
  if (btnRefresh) btnRefresh.addEventListener('click', loadCollection);

  // 保存价格按钮
  const btnSavePrice = document.getElementById('btn-save-price');
  if (btnSavePrice) btnSavePrice.addEventListener('click', saveProductPrice);

  // 使用事件委托处理动态生成的列表项
  const collectionList = document.getElementById('collection-list');
  if (collectionList) {
    collectionList.addEventListener('click', handleListClick);
  }

  // 导出结果按钮（动态生成的按钮，使用事件委托）
  const pipelineResult = document.getElementById('pipeline-result');
  if (pipelineResult) {
    pipelineResult.addEventListener('click', (e) => {
      if (e.target.id === 'btn-export' || e.target.closest('#btn-export')) {
        exportResults();
      }
    });
  }

  console.log('[Popup] 所有事件绑定完成');
}

// ─── 处理列表点击（事件委托）───
function handleListClick(e) {
  const target = e.target;

  // 删除按钮
  if (target.classList.contains('del')) {
    e.stopPropagation();
    const index = parseInt(target.dataset.index);
    if (!isNaN(index)) deleteItem(index);
    return;
  }

  // 商品项
  const item = target.closest('.collected-item');
  if (item) {
    const index = parseInt(item.dataset.index);
    if (!isNaN(index)) selectItem(index);
  }
}

// ─── 更新批量按钮状态 ───
function updateBatchButtonState() {
  const btn = document.getElementById('btn-batch');
  if (!btn) {
    console.error('[Popup] 找不到批量按钮!');
    return;
  }
  btn.disabled = collection.length === 0;
  console.log('[Popup] 批量按钮状态:', btn.disabled ? '禁用' : '可用', '商品数量:', collection.length);
}

// ─── 检查当前页面是否为1688 ───
async function checkCurrentPage() {
  const btn = document.getElementById('btn-collect');

  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (tab && tab.url && tab.url.includes('1688.com')) {
      btn.disabled = false;
      btn.innerHTML = '<span>📋</span> 采集当前页商品';
    } else {
      btn.disabled = true;
      btn.innerHTML = '<span>⚠️</span> 请先打开1688商品页';
    }
  } catch(e) {
    btn.disabled = true;
    btn.innerHTML = '<span>❌</span> 无法获取页面信息';
  }
}

async function ensureContentScriptReady(tabId) {
  try {
    const ping = await sendTabMessageWithTimeout(tabId, { type: 'PING_COLLECTOR' }, 3000);
    if (isCollectorPingReady(ping)) {
      return { ready: true, injected: false, ping };
    }
  } catch (firstError) {
    console.log('[Popup] Content script ping failed, trying injection:', firstError && firstError.message);
  }

  try {
    await chrome.scripting.executeScript({
      target: { tabId },
      files: ['content.js'],
    });
    await new Promise(resolve => setTimeout(resolve, 1200));
    const pingAfterInject = await sendTabMessageWithTimeout(tabId, { type: 'PING_COLLECTOR' }, 5000);
    if (isCollectorPingReady(pingAfterInject)) {
      return { ready: true, injected: true, ping: pingAfterInject };
    }
    return {
      ready: false,
      injected: true,
      error: 'content_script_ping_not_ready',
      ping: pingAfterInject || null,
    };
  } catch (injectError) {
    return {
      ready: false,
      injected: false,
      error: injectError.message || 'content_script_unavailable',
    };
  }
}

// ─── 连接检查 ───
async function checkConnection() {
  const dot = document.getElementById('status-dot');
  const text = document.getElementById('status-text');

  try {
    const res = await fetch(`${API_BASE}/api/health`, { signal: AbortSignal.timeout(3000) });
    if (res.ok) {
      dot.className = 'status-dot ready';
      text.textContent = '✅ 平台已连接';
      return true;
    }
  } catch(e) {
    dot.className = 'status-dot';
    text.textContent = '⚠️ 平台未连接 (请启动ozon-platform)';
  }
  return false;
}

// ─── Tab切换 ───
function switchTab(tab) {
  console.log('[Popup] 切换Tab到:', tab);
  currentTab = tab;

  const tabCollect = document.getElementById('tab-collect');
  const tabList = document.getElementById('tab-list');
  const panelCollect = document.getElementById('panel-collect');
  const panelList = document.getElementById('panel-list');

  if (tabCollect) tabCollect.className = tab === 'collect' ? 'tab active' : 'tab';
  if (tabList) tabList.className = tab === 'list' ? 'tab active' : 'tab';
  if (panelCollect) panelCollect.style.display = tab === 'collect' ? 'block' : 'none';
  if (panelList) panelList.style.display = tab === 'list' ? 'block' : 'none';

  console.log('[Popup] Tab切换完成, 当前Tab:', currentTab);

  // 切换到列表时刷新数据
  if (tab === 'list') {
    console.log('[Popup] 切换到列表Tab, 刷新数据');
    loadCollection();
  }
}

// ─── 从当前Tab页面采集 ───
async function collectCurrentPage() {
  const btn = document.getElementById('btn-collect');
  if (!btn) {
    console.error('[Popup] 找不到采集按钮');
    return;
  }

  btn.disabled = true;
  btn.innerHTML = '<span class="loading"></span> 采集中...';

  try {
    // 先检查当前标签页
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });

    if (!tab || !tab.id) {
      showMsg('collect-msg', '❌ 无法获取当前标签页', 'error');
      btn.disabled = false;
      btn.innerHTML = '<span>📋</span> 采集当前页商品';
      return;
    }

    // 检查是否在1688页面
    if (!tab.url || !tab.url.includes('1688.com')) {
      showMsg('collect-msg', '❌ 请先打开1688商品详情页', 'error');
      btn.disabled = false;
      btn.innerHTML = '<span>📋</span> 采集当前页商品';
      return;
    }

    const readiness = await ensureContentScriptReady(tab.id);
    if (!readiness.ready) {
      throw new Error('Content script未加载，自动注入失败: ' + (readiness.error || 'unknown'));
    }

    const collectResult = await chrome.runtime.sendMessage({
      type: 'COLLECT_CURRENT_OFFER_V2',
      tabId: tab.id,
    });

    if (collectResult && collectResult.productData) {
      const product = collectResult.productData;

      // 检查是否有有效数据
      if (!product.name && !product.price_cny) {
        showMsg('collect-msg', '❌ 页面无有效商品数据', 'error');
      } else {
        const diagnosticText = formatCollectorDiagnostics(extractCollectorDiagnostics(product));
        const saveResult = await saveToCollection(product, { syncBackend: false });
        if (collectResult && collectResult.backendSync && collectResult.backendSync.success) {
          const replayText = collectResult.backendSync.idempotent_replay ? '，后端已重放更新' : '，后端已新增';
          showMsg('collect-msg', `✅ 已采集并写入平台库${replayText}: ${product.name || '商品'} ${diagnosticText}`, 'success');
        } else {
          const syncError = formatBackendSyncError(collectResult && collectResult.backendSync);
          showMsg('collect-msg', `⚠️ 已采到插件本地，但没有写入平台库：${syncError} ${diagnosticText}`, 'error');
        }
        updateCounts();
        await openImageSelectionAfterCollection();
      }
    } else {
      const errMsg = collectResult?.error || '页面无商品数据';
      showMsg('collect-msg', `❌ ${errMsg}`, 'error');
    }
  } catch(e) {
    console.error('采集错误:', e);
    showMsg('collect-msg', '❌ ' + (e.message || '未知错误'), 'error');
  }

  btn.disabled = false;
  btn.innerHTML = '<span>📋</span> 采集当前页商品';
}

async function openImageSelectionAfterCollection() {
  const panel = document.getElementById('manual-image-assets');
  if (panel) panel.classList.add('show');
  try {
    await loadManualImageAssets();
  } catch (e) {
    console.warn('[Popup] 自动打开图片选择失败:', e);
  }
}

function escapeManualAssetText(value) {
  return String(value || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function roleLabel(role) {
  const labels = { main: '主图', gallery: '轮播图', sku: 'SKU图', detail: '详情图', video: '视频', unknown: '未知' };
  return labels[role] || labels.unknown;
}

async function loadManualImageAssets() {
  const panel = document.getElementById('manual-image-assets');
  const meta = document.getElementById('image-assets-meta');
  const content = document.getElementById('image-assets-content');
  const btn = document.getElementById('btn-image-assets');
  if (!panel || !meta || !content || !btn) return;

  panel.classList.add('show');
  meta.textContent = 'scanning...';
  content.innerHTML = '<div class="empty">正在扫描当前页图片...</div>';
  btn.disabled = true;

  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id || !tab.url || !tab.url.includes('1688.com')) {
      throw new Error('open_1688_offer_page_first');
    }
    const readiness = await ensureContentScriptReady(tab.id);
    if (!readiness.ready) {
      throw new Error(readiness.error || 'content_script_unavailable');
    }
    const response = await sendTabMessageWithTimeout(tab.id, { type: 'GET_IMAGE_ASSETS' }, 12000);
    if (!response || !response.success) {
      throw new Error((response && response.error) || 'image_asset_scan_failed');
    }
    manualImageAssets = response.assets || [];
    renderManualImageAssets();
  } catch (e) {
    manualImageAssets = [];
    meta.textContent = 'scan failed';
    content.innerHTML = `<div class="empty">扫描失败：${escapeManualAssetText(e.message || e)}</div>`;
  } finally {
    btn.disabled = false;
  }
}

function renderManualImageAssets() {
  const panel = document.getElementById('manual-image-assets');
  const meta = document.getElementById('image-assets-meta');
  const content = document.getElementById('image-assets-content');
  if (!panel || !meta || !content) return;
  panel.classList.add('show');
  const counts = manualImageAssets.reduce((acc, item) => {
    const role = item.role || 'unknown';
    acc[role] = (acc[role] || 0) + 1;
    return acc;
  }, {});
  meta.textContent = `共 ${manualImageAssets.length} 张，详情图 ${counts.detail || 0} 张`;

  if (manualImageAssets.length === 0) {
    content.innerHTML = '<div class="empty">没有扫描到可用图片</div>';
    return;
  }

  content.innerHTML = manualImageAssets.map((asset, index) => {
    const role = asset.role || 'unknown';
    const checked = role === 'detail' ? 'checked' : '';
    const safeUrl = escapeManualAssetText(asset.url);
    const safeSource = escapeManualAssetText(asset.source || '');
    return `
      <div class="asset-card ${checked ? 'selected' : ''}" data-index="${index}">
        <img src="${safeUrl}" alt="">
        <div class="asset-card-body">
          <label class="asset-card-row">
            <input type="checkbox" class="manual-asset-check" ${checked}>
            <span>${roleLabel(role)}</span>
          </label>
          <select class="manual-asset-role">
            ${['main', 'gallery', 'sku', 'detail', 'unknown'].map(option => (
              `<option value="${option}" ${option === role ? 'selected' : ''}>${roleLabel(option)}</option>`
            )).join('')}
          </select>
          <div class="asset-card-row" title="${safeSource}">${safeSource || 'selector'}</div>
        </div>
      </div>`;
  }).join('');

  content.querySelectorAll('.asset-card').forEach(card => {
    card.addEventListener('change', () => {
      const checkbox = card.querySelector('.manual-asset-check');
      card.classList.toggle('selected', !!(checkbox && checkbox.checked));
    });
  });
}

function selectOnlyDetailAssets() {
  document.querySelectorAll('#image-assets-content .asset-card').forEach(card => {
    const checkbox = card.querySelector('.manual-asset-check');
    const select = card.querySelector('.manual-asset-role');
    const isDetail = select && select.value === 'detail';
    if (checkbox) checkbox.checked = !!isDetail;
    card.classList.toggle('selected', !!isDetail);
  });
}

function collectSelectedManualAssets() {
  const selected = [];
  document.querySelectorAll('#image-assets-content .asset-card').forEach((card) => {
    const index = Number(card.dataset.index);
    const sourceAsset = manualImageAssets[index];
    const checkbox = card.querySelector('.manual-asset-check');
    const select = card.querySelector('.manual-asset-role');
    if (!sourceAsset || !checkbox || !checkbox.checked) return;
    const role = select ? select.value : (sourceAsset.role || 'unknown');
    selected.push({
      url: sourceAsset.url,
      role,
      source: sourceAsset.source || 'manual-image-assets',
      order: selected.length + 1,
      width: Number(sourceAsset.width || 0),
      height: Number(sourceAsset.height || 0),
      use_for_ai: role === 'detail',
      use_for_translation: role !== 'video'
    });
  });
  return selected;
}

async function resolveBackendProductIdForImageAssets(tab) {
  const currentUrl = normalize1688Url(tab.url || '');
  const existing = collection.find(item => normalize1688Url(item.url_1688 || item.url || '') === currentUrl);
  if (existing && existing.platform_product_id) return existing.platform_product_id;

  const readiness = await ensureContentScriptReady(tab.id);
  if (!readiness.ready) throw new Error(readiness.error || 'content_script_unavailable');
  const response = await sendTabMessageWithTimeout(tab.id, { type: 'GET_PRODUCT_DATA' }, 20000);
  if (!response || !response.success || !response.data) {
    throw new Error((response && response.error) || 'current_page_capture_failed');
  }

  const product = response.data;
  product.url_1688 = normalize1688Url(product.url_1688 || product.url || tab.url || '');
  product.url = product.url_1688 || product.url || '';
  const saved = await saveToCollection(product, { syncBackend: true });
  if (saved && saved.backendSync && saved.backendSync.success) {
    return saved.backendSync.product_id;
  }
  const refreshed = collection.find(item => normalize1688Url(item.url_1688 || item.url || '') === product.url_1688);
  if (refreshed && refreshed.platform_product_id) return refreshed.platform_product_id;
  throw new Error(formatBackendSyncError(saved && saved.backendSync));
}

async function saveManualImageAssets() {
  const btn = document.getElementById('btn-save-image-assets');
  const selectedAssets = collectSelectedManualAssets();
  if (selectedAssets.length === 0) {
    showMsg('collect-msg', '请先选择要保存的图片', 'error');
    return;
  }
  if (btn) btn.disabled = true;

  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id || !tab.url || !tab.url.includes('1688.com')) {
      throw new Error('open_1688_offer_page_first');
    }
    const productId = await resolveBackendProductIdForImageAssets(tab);
    const res = await fetch(`${API_BASE}/api/collection/products/${productId}/image-assets`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ assets: selectedAssets })
    });
    const result = await res.json();
    if (!res.ok || !result.success) {
      throw new Error((result && result.detail) || (result && result.error) || 'image_assets_save_failed');
    }
    const aiImageCount = Array.isArray(result.selected_ai_images)
      ? result.selected_ai_images.length
      : Number(result.selected_ai_images || 0);
    showMsg('collect-msg', `图片已保存：${result.downloaded || 0} 张，AI详情图 ${aiImageCount} 张`, 'success');
  } catch (e) {
    showMsg('collect-msg', `图片保存失败：${e.message || e}`, 'error');
  } finally {
    if (btn) btn.disabled = false;
  }
}

// ─── 采集当前商品（手动模式）───
async function collectManual(data) {
  await saveToCollection(data);
}

// ─── 保存到本地存储 ───
async function saveToCollection(product, options = {}) {
  const productUrl = normalize1688Url(product.url_1688 || product.url || '');
  product.url_1688 = productUrl;
  product.url = productUrl || product.url || '';

  // 确保唯一性：平台幂等也是按规范化 1688 URL，不再按 name+price 猜。
  const exists = productUrl
    ? collection.find(p => normalize1688Url(p.url_1688 || p.url || '') === productUrl)
    : null;
  if (exists) {
    Object.assign(exists, mergeFreshCollectionProduct(exists, product));
    await chrome.storage.local.set({ collection });
    document.getElementById('current-product').innerHTML = renderProductCard(exists);
    updateCounts();
    updateBatchButtonState();
    const backendSync = options.syncBackend === false ? null : await syncProductToBackend(exists);
    return { storedLocal: true, duplicate: true, backendSync };
  }

  // 添加采集时间
  product = mergeFreshCollectionProduct(null, product);
  product.id = Date.now().toString();

  collection.push(product);
  await chrome.storage.local.set({ collection });

  // 更新当前商品显示
  document.getElementById('current-product').innerHTML = renderProductCard(product);

  // 更新计数
  updateCounts();

  // 启用批量按钮
  updateBatchButtonState();

  // Popup 采集路径也必须入库，否则“已采集”只代表插件本地缓存。
  const backendSync = options.syncBackend === false ? null : await syncProductToBackend(product);
  return { storedLocal: true, duplicate: false, backendSync };
}

function buildStorePayload(product) {
  const dimensions = product.dimensions || {};
  const priceRange = product.price_range || {};
  const skuOptions = product.sku_options || [];
  const skuPrices = buildStoreSkuPrices(product.sku_prices || [], skuOptions, product.price_cny || 0);
  const mainSkuPrice = Number(product.main_sku_price || 0);
  const effectivePrice = mainSkuPrice > 0 ? mainSkuPrice : Number(product.price_cny || 0);

  return {
    name: product.name || '',
    category: product.category || '',
    keyword_ru: product.keyword_ru || '',
    price_cny: effectivePrice,
    price_range_min: Number(priceRange.min || product.price_range_min || 0),
    price_range_max: Number(priceRange.max || product.price_range_max || 0),
    weight_g: Number(product.weight_g || 0),
    length_cm: Number(dimensions.length || product.length_cm || 0),
    width_cm: Number(dimensions.width || product.width_cm || 0),
    height_cm: Number(dimensions.height || product.height_cm || 0),
    sell_price_rub: Number(product.sell_price_rub || 0),
    supplier: product.supplier || '',
    url_1688: normalize1688Url(product.url_1688 || product.url || ''),
    logistics_type: product.logistics_type || 'express_small',
    fulfillment: product.fulfillment || 'rfbs',
    shipping_fee: product.shipping_fee !== undefined ? Number(product.shipping_fee) : -1,
    is_free_shipping: Boolean(product.is_free_shipping),
    main_image: product.main_image || '',
    images: product.images || [],
    min_order: Number(product.min_order || 0),
    description: (product.description || '').substring(0, 10000),
    sales_count: Number(product.sales_count || 0),
    sku_options: skuOptions,
    sku_prices: skuPrices,
    sku_weights: product.sku_weights || [],
    sku_images: product.sku_images || [],
    sku_yinliu_flags: product.sku_yinliu_flags || [],
    sku_selected_index: product.main_sku_index ?? product.sku_selected_index ?? 0,
    main_sku_name: product.main_sku_name || '',
    main_sku_price: mainSkuPrice || Number(product.price_cny || 0),
    needs_manual_selection: Boolean(product.needs_manual_selection),
    review_count: Number(product.review_count || 0),
    page_html: product.page_html || '',
    all_images: product.all_images || '[]',
    api_data: product.api_data || '',
  };
}

function diagnoseStorePayload(product, payload) {
  const missing = [];
  const weak = [];

  if (!payload.name) missing.push('name');
  if (!payload.url_1688) missing.push('url_1688');
  if (!payload.price_cny || payload.price_cny <= 0) missing.push('price_cny');
  if (!payload.supplier) weak.push('supplier');
  if (!payload.main_image && (!payload.images || payload.images.length === 0)) weak.push('image');
  if (!payload.weight_g || payload.weight_g <= 0) weak.push('weight_g');
  if (!payload.length_cm || !payload.width_cm || !payload.height_cm) weak.push('dimensions');
  if (!payload.page_html) weak.push('page_html');
  if (!payload.api_data) weak.push('api_data');

  return {
    local_id: product.id || '',
    name: payload.name || product.name || '',
    url_1688: payload.url_1688 || '',
    missing,
    weak,
  };
}

function extractCollectorDiagnostics(product) {
  if (!product) return null;
  if (product.collector_diagnostics) return product.collector_diagnostics;
  if (product.collectorDiagnostics) return product.collectorDiagnostics;
  try {
    const apiData = typeof product.api_data === 'string' ? JSON.parse(product.api_data || '{}') : (product.api_data || {});
    if (apiData.collectorDiagnostics) return apiData.collectorDiagnostics;
    const summary = apiData.imageCaptureSummary || {};
    const byRole = summary.by_role || summary.byRole || {};
    return {
      buildTag: apiData.collectorBuildTag || '',
      image_total: summary.total || 0,
      detail_image_count: byRole.detail_image || 0,
      selling_point_image_count: byRole.selling_point_image || 0,
      unknown_image_count: byRole.unknown_image || 0,
      detail_url_image_count: (summary.samples || []).filter(item => {
        return ((item && item.selection_reason) || '').indexOf('1688_description_detail_url') >= 0;
      }).length
    };
  } catch (e) {
    return null;
  }
}

function formatCollectorDiagnostics(diagnostics) {
  if (!diagnostics) return '';
  const parts = [];
  const build = diagnostics.buildTag || diagnostics.build || '';
  if (build) parts.push('build=' + build);
  if (diagnostics.image_total !== undefined) parts.push('images=' + diagnostics.image_total);
  if (diagnostics.detail_image_count !== undefined) parts.push('detail=' + diagnostics.detail_image_count);
  if (diagnostics.detail_url_image_count !== undefined) parts.push('detailUrl=' + diagnostics.detail_url_image_count);
  if (diagnostics.has_button !== undefined) parts.push('button=' + Boolean(diagnostics.has_button));
  return parts.length ? '[' + parts.join(' ') + ']' : '';
}

function buildStoreSkuPrices(prices, options, fallbackPrice) {
  const cleanPrices = (prices || []).map(Number).filter(p => p > 0);
  if (options && options.length > 0) {
    return options.map((_, index) => cleanPrices[index] || Number(fallbackPrice || 0));
  }
  return cleanPrices;
}

async function syncProductToBackend(product) {
  const payload = buildStorePayload(product);
  const collectorDiagnostics = extractCollectorDiagnostics(product);
  if (!payload.name || !payload.url_1688) {
    return {
      success: false,
      error: 'missing_required_fields',
      diagnostics: diagnoseStorePayload(product, payload),
      collector_diagnostics: collectorDiagnostics,
    };
  }

  try {
    const result = await chrome.runtime.sendMessage({
      type: 'SYNC_TO_BACKEND',
      productData: payload,
    });

    if (result && result.success) {
      product.platform_product_id = result.product_id;
      product.platform_backend = result.backend;
      product.platform_synced_at = new Date().toISOString();
      return result;
    }
    return {
      success: false,
      error: (result && result.error) || 'sync_failed',
      endpoint: result && result.endpoint,
      status: result && result.status,
      attempts: result && result.attempts,
      payload_size: result && result.payload_size,
      collector_diagnostics: collectorDiagnostics,
    };
  } catch (e) {
    return { success: false, error: e.message || 'sync_exception', collector_diagnostics: collectorDiagnostics };
  }
}

function formatBackendSyncError(result) {
  if (!result) return 'no_sync_result';
  const parts = [];
  if (result.error) parts.push(result.error);
  if (result.endpoint) parts.push('endpoint=' + result.endpoint);
  if (result.status !== undefined) parts.push('status=' + result.status);
  if (result.payload_size !== undefined) parts.push('payload=' + result.payload_size);
  if (Array.isArray(result.attempts) && result.attempts.length > 0) {
    const last = result.attempts[result.attempts.length - 1];
    parts.push('last=' + (last.endpoint || '') + '/' + (last.status || 0));
  }
  const collectorDiagnostics = formatCollectorDiagnostics(result.collector_diagnostics);
  if (collectorDiagnostics) parts.push(collectorDiagnostics);
  return parts.join('；') || 'sync_failed';
}

async function refreshCurrent1688ProductBeforeSync(options = {}) {
  const msgId = options.messageId || 'batch-msg';
  let tab;
  try {
    const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
    tab = tabs && tabs[0];
  } catch (e) {
    console.log('[Popup] 无法读取当前标签页:', e.message);
    return { refreshed: false, reason: 'active_tab_unavailable' };
  }

  if (!tab || !tab.id || !is1688OfferUrl(tab.url || '')) {
    return { refreshed: false, reason: 'not_1688_offer_page' };
  }

  if (options.showProgress) {
    showMsg(msgId, '当前是1688商品页，先重新采当前页详情图，再同步...', 'info');
  }

  const readiness = await ensureContentScriptReady(tab.id);
  if (!readiness.ready) {
    return { refreshed: false, reason: 'content_script_unavailable', error: readiness.error };
  }
  const response = await sendTabMessageWithTimeout(tab.id, { type: 'GET_PRODUCT_DATA' }, 20000);

  if (!response || !response.success || !response.data) {
    return {
      refreshed: false,
      reason: 'current_page_capture_failed',
      error: (response && response.error) || 'no_product_data',
    };
  }

  const product = response.data;
  const productUrl = normalize1688Url(product.url_1688 || product.url || tab.url || '');
  product.url_1688 = productUrl;
  product.url = productUrl || product.url || '';

  const existingIndex = productUrl
    ? collection.findIndex(p => normalize1688Url(p.url_1688 || p.url || '') === productUrl)
    : -1;

  if (existingIndex >= 0) {
    collection[existingIndex] = mergeFreshCollectionProduct(collection[existingIndex], product);
  } else {
    const merged = mergeFreshCollectionProduct(null, product);
    merged.id = Date.now().toString();
    collection.push(merged);
  }

  await chrome.storage.local.set({ collection });
  renderCollectionList();
  updateCounts();
  updateBatchButtonState();

  return {
    refreshed: true,
    productUrl,
    collectionCount: collection.length,
  };
}

async function syncCollectionToBackend(options = {}) {
  if (options.refreshCurrentPage !== false) {
    const refreshResult = await refreshCurrent1688ProductBeforeSync({
      showProgress: options.showProgress,
      messageId: 'batch-msg',
    });
    console.log('[Popup] 同步前刷新当前页结果:', refreshResult);
  }

  if (collection.length === 0) {
    showMsg('batch-msg', '没有可同步的商品', 'error');
    return { successCount: 0, failedCount: 0 };
  }

  if (options.showProgress) {
    showMsg('batch-msg', `开始同步 ${collection.length} 个商品到平台库...`, 'info');
  }

  let successCount = 0;
  let replayCount = 0;
  let failedCount = 0;
  let missingUrlCount = 0;
  let incompleteFactCount = 0;
  const failures = [];

  for (let i = 0; i < collection.length; i++) {
    const payload = buildStorePayload(collection[i]);
    const diagnostics = diagnoseStorePayload(collection[i], payload);
    if (diagnostics.missing.includes('url_1688')) missingUrlCount += 1;
    if (diagnostics.weak.length > 0) incompleteFactCount += 1;

    const result = await syncProductToBackend(collection[i]);
    if (result.success) {
      successCount += 1;
      if (result.idempotent_replay) replayCount += 1;
    } else {
      failedCount += 1;
      failures.push({
        index: i + 1,
        name: collection[i].name || '',
        error: result.error,
        diagnostics: result.diagnostics || diagnostics,
      });
    }
  }

  await chrome.storage.local.set({ collection });

  if (options.showProgress) {
    const countText = `本地 ${collection.length}，成功 ${successCount}，重放 ${replayCount}，失败 ${failedCount}`;
    const factText = incompleteFactCount > 0 ? `；${incompleteFactCount} 个只是入库，事实不完整，不能当上架候选` : '';
    const missingText = missingUrlCount > 0 ? `；${missingUrlCount} 个缺1688链接` : '';
    const msg = failedCount === 0
      ? `✅ 同步完成：${countText}${factText}`
      : `⚠️ 同步完成：${countText}${missingText}${factText}`;
    showMsg('batch-msg', msg, failedCount === 0 ? 'success' : 'error');
  }

  console.log('[Popup] 同步结果:', {
    localCount: collection.length,
    successCount,
    replayCount,
    failedCount,
    missingUrlCount,
    incompleteFactCount,
    failures,
  });
  return {
    localCount: collection.length,
    successCount,
    replayCount,
    failedCount,
    missingUrlCount,
    incompleteFactCount,
    failures,
  };
}

// ─── 加载采集列表 ───
async function loadCollection() {
  const stored = await chrome.storage.local.get(['collection']);
  collection = stored.collection || [];

  console.log('[Popup] 加载商品列表, 数量:', collection.length);

  renderCollectionList();
  updateCounts();
  updateBatchButtonState();
}

// ─── 渲染采集列表 ───
function renderCollectionList() {
  const container = document.getElementById('collection-list');
  const listCount = document.getElementById('list-count');
  const tabCount = document.getElementById('tab-count');

  if (listCount) listCount.textContent = collection.length;
  if (tabCount) tabCount.textContent = collection.length;

  if (collection.length === 0) {
    container.innerHTML = `
      <div class="empty">
        <div class="empty-icon">📦</div>
        暂无已采集商品
        <div style="font-size:11px;margin-top:4px">在1688商品页点击「采集此商品」</div>
      </div>`;
    return;
  }

  container.innerHTML = collection.map((p, i) => `
    <div class="collected-item" data-index="${i}">
      <span style="font-size:11px;color:#64748b;min-width:20px">#${i+1}</span>
      <span class="name" title="${p.name}">${p.name}</span>
      <span class="price">¥${p.price_cny || 0}</span>
      ${p.sell_price_rub ? `<span style="font-size:10px;color:#10b981">${p.sell_price_rub}₽</span>` : ''}
      <span class="del" data-index="${i}">✕</span>
    </div>
  `).join('');
}

let selectedProductIndex = -1;

// ─── 选择商品 ───
async function selectItem(index) {
  selectedProductIndex = index;
  const product = collection[index];

  // 显示编辑面板
  const pricingSection = document.getElementById('pricing-section');
  const editProductCard = document.getElementById('edit-product-card');

  if (!pricingSection || !editProductCard) {
    console.error('[Popup] 找不到定价编辑区域');
    return;
  }

  pricingSection.style.display = 'block';
  editProductCard.innerHTML = `
    <div style="font-size:13px;font-weight:600;color:#fff;margin-bottom:8px">${product.name}</div>
    <div style="font-size:12px;color:#94a3b8">
      采购价: <span style="color:#10b981">¥${product.price_cny || 0}</span> |
      重量: ${product.weight_g || 0}g
    </div>
    <div id="price-suggestion" style="margin-top:8px;font-size:12px;color:#64748b">
      ⏳ 正在计算建议售价...
    </div>
  `;

  // 自动获取定价建议
  try {
    const res = await fetch(`${API_BASE}/api/selection/manual/pipeline`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        product: {
          name: product.name,
          price_cny: product.price_cny || 0,
          weight_g: product.weight_g || 0,
          sell_price_rub: product.sell_price_rub || 0,
          category: product.category || '',
        },
        run_competitor_analysis: false,
        run_scoring: false,
        run_content: false,
      }),
    });
    const data = await res.json();

    const priceSuggestion = document.getElementById('price-suggestion');
    const inputPriceRub = document.getElementById('input-price-rub');

    if (data.pricing && priceSuggestion && inputPriceRub) {
      const suggested = data.pricing.min_profitable_price * 1.3; // 建议30%利润空间
      const minPrice = data.pricing.min_profitable_price;

      priceSuggestion.innerHTML = `
        <div style="color:#10b981">✅ 最低盈利价: ${minPrice}₽</div>
        <div style="color:#ff6b35">💡 建议售价: ${Math.round(suggested)}₽</div>
      `;

      // 自动填充建议售价
      inputPriceRub.value = Math.round(suggested);
      inputPriceRub.min = minPrice;
    }
  } catch(e) {
    const priceSuggestion = document.getElementById('price-suggestion');
    if (priceSuggestion) {
      priceSuggestion.innerHTML = `
        <div style="color:#f87171">❌ 获取定价失败，请手动输入</div>
      `;
    }
  }

  const inputPriceRub = document.getElementById('input-price-rub');
  if (inputPriceRub) inputPriceRub.focus();
}

// ─── 保存商品售价 ───
async function saveProductPrice() {
  if (selectedProductIndex < 0) return;

  const priceInput = document.getElementById('input-price-rub');
  if (!priceInput) return;

  const sellPrice = parseFloat(priceInput.value);

  if (!sellPrice || sellPrice <= 0) {
    showMsg('batch-msg', '请输入有效售价', 'error');
    return;
  }

  collection[selectedProductIndex].sell_price_rub = sellPrice;
  await chrome.storage.local.set({ collection });

  renderCollectionList();

  const pricingSection = document.getElementById('pricing-section');
  if (pricingSection) pricingSection.style.display = 'none';

  showMsg('batch-msg', `✅ 已设置售价: ${sellPrice}₽`, 'success');
}

// ─── 删除商品 ───
async function deleteItem(index) {
  collection.splice(index, 1);
  await chrome.storage.local.set({ collection });
  renderCollectionList();
  updateCounts();

  const btnBatch = document.getElementById('btn-batch');
  if (btnBatch) btnBatch.disabled = collection.length === 0;
}

// ─── 渲染商品卡片 ───
function renderProductCard(p) {
  // 运费显示
  let shippingDisplay = '';
  if (p.is_free_shipping) {
    shippingDisplay = '<span style="color:#10b981">包邮</span>';
  } else if (p.shipping_fee === -1) {
    shippingDisplay = '<span style="color:#f59e0b">到付</span>';
  } else if (p.shipping_fee > 0) {
    shippingDisplay = `<span style="color:#64748b">¥${p.shipping_fee}</span>`;
  } else {
    shippingDisplay = '<span style="color:#64748b">未知</span>';
  }

  // 价格区间
  let priceDisplay = `¥${p.price_cny || 0}`;
  if (p.price_range && p.price_range.max > p.price_range.min) {
    priceDisplay = `¥${p.price_range.min} - ¥${p.price_range.max}`;
  }

  // 图片预览
  let imageHtml = '';
  if (p.main_image) {
    imageHtml = `<img src="${p.main_image}" style="width:60px;height:60px;object-fit:cover;border-radius:6px;margin-right:10px" onerror="this.style.display='none'">`;
  }

  // 销量
  let salesDisplay = '';
  if (p.sales_count > 0) {
    if (p.sales_count >= 10000) {
      salesDisplay = `<span style="color:#10b981;font-size:10px">${(p.sales_count/10000).toFixed(1)}万销量</span>`;
    } else {
      salesDisplay = `<span style="color:#10b981;font-size:10px">${p.sales_count}销量</span>`;
    }
  }

  return `
    <div class="product-card" style="display:flex;align-items:flex-start">
      ${imageHtml}
      <div style="flex:1">
        <div class="product-name" style="font-size:13px">${p.name || '未知商品'}</div>
        <div style="display:flex;gap:12px;margin-top:4px;flex-wrap:wrap">
          <span style="font-size:12px;color:#10b981;font-weight:600">${priceDisplay}</span>
          <span style="font-size:11px;color:#64748b">运费: ${shippingDisplay}</span>
          ${salesDisplay}
        </div>
        <div style="font-size:10px;color:#64748b;margin-top:4px">
          ${p.weight_g ? `重量: ${p.weight_g}g` : ''}
          ${p.min_order > 1 ? `| 起订: ${p.min_order}件` : ''}
          ${p.category ? `<br>类目: ${p.category.substring(0, 30)}` : ''}
        </div>
        ${p.supplier ? `<div style="font-size:10px;color:#64748b;margin-top:2px">供应商: ${p.supplier.substring(0, 20)}</div>` : ''}
        ${p.images && p.images.length > 1 ? `<div style="font-size:10px;color:#64748b;margin-top:2px">📷 ${p.images.length}张图片</div>` : ''}
      </div>
    </div>`;
}

// ─── 更新计数 ───
function updateCounts() {
  const collectCount = document.getElementById('collect-count');
  const listCount = document.getElementById('list-count');
  const tabCount = document.getElementById('tab-count');

  if (collectCount) collectCount.textContent = collection.length;
  if (listCount) listCount.textContent = collection.length;
  if (tabCount) tabCount.textContent = collection.length;
}

// ─── 显示消息 ───
function showMsg(id, text, type = 'info') {
  const el = document.getElementById(id);
  el.className = `msg show ${type}`;
  el.textContent = text;
  setTimeout(() => { el.className = 'msg'; }, 4000);
}

// ─── 批量运行选品流水线 ───
async function runBatchPipeline() {
  console.log('[Popup] 批量处理按钮点击!');
  console.log('[Popup] 当前商品数量:', collection.length);

  if (collection.length === 0) {
    showMsg('batch-msg', '没有已采集的商品', 'error');
    return;
  }

  const btn = document.getElementById('btn-batch');
  if (!btn) {
    console.error('[Popup] 找不到批量按钮!');
    return;
  }

  btn.disabled = true;
  btn.innerHTML = '<span class="loading"></span> 执行中...';

  showMsg('batch-msg', `开始批量处理 ${collection.length} 个商品...`, 'info');

  const syncResult = await syncCollectionToBackend({ showProgress: false });
  if (syncResult.failedCount > 0) {
    showMsg(
      'batch-msg',
      `平台入库失败 ${syncResult.failedCount} 个，先修同步，不继续批量处理`,
      'error'
    );
    btn.disabled = false;
    btn.innerHTML = '<span>🚀</span> 批量处理';
    return;
  }

  // 显示进度面板
  const pipelinePanel = document.getElementById('pipeline-panel');
  if (pipelinePanel) {
    pipelinePanel.style.display = 'block';
  }
  switchTab('collect'); // 切回采集面板看进度

  const results = [];
  const steps = ['定价验证', '竞品采集', '商品评分', '上架推荐'];

  // 渲染进度步骤
  const stepsContainer = document.getElementById('pipeline-steps');
  if (stepsContainer) {
    stepsContainer.innerHTML = steps.map((s, i) => `
      <div style="display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid #1e293b" id="step-${i}">
        <div style="width:20px;height:20px;border-radius:50%;background:#1e293b;color:#64748b;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700" id="step-icon-${i}">${i+1}</div>
        <span style="font-size:13px;color:#64748b" id="step-text-${i}">${s}</span>
      </div>
    `).join('');
  }

  // 为每个商品调用批量流水线API
  for (let i = 0; i < collection.length; i++) {
    const product = collection[i];
    const productName = product.name.substring(0, 30);

    // 更新进度
    const pipelineResult = document.getElementById('pipeline-result');
    if (pipelineResult) {
      pipelineResult.innerHTML = `
        <div class="result-box">
          <div style="font-size:12px;font-weight:600;margin-bottom:8px;color:#ff6b35">
            正在处理 (${i+1}/${collection.length}): ${productName}
          </div>
          <div id="product-result-${i}"></div>
        </div>`;
    }

    try {
      // 如果没有售价，先获取定价建议
      let sellPrice = product.sell_price_rub || 0;
      if (!sellPrice || sellPrice <= 0) {
        // 先调用定价API获取建议售价
        const priceRes = await fetch(`${API_BASE}/api/selection/manual/pipeline`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            product: {
              name: product.name,
              price_cny: product.price_cny || 0,
              weight_g: product.weight_g || 0,
              sell_price_rub: 0,
              category: product.category || '',
            },
            run_competitor_analysis: false,
            run_scoring: false,
            run_content: false,
          }),
        });
        const priceData = await priceRes.json();

        if (priceData.pricing) {
          // 使用最低盈利价 + 30%利润空间
          sellPrice = Math.round(priceData.pricing.min_profitable_price * 1.3);
          product.sell_price_rub = sellPrice;
        }
      }

      // 调用统一的流水线API
      const res = await fetch(`${API_BASE}/api/selection/manual/pipeline`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          product: {
            name: product.name,
            category: product.category || '',
            keyword_ru: product.keyword_ru || product.name,
            price_cny: product.price_cny || 0,
            price_range: product.price_range || {},
            weight_g: product.weight_g || 0,
            weight_text: product.weight_text || '',
            sell_price_rub: sellPrice,
            supplier: product.supplier || '',
            url_1688: product.url || '',
            logistics_type: product.logistics_type || 'express_small',
            fulfillment: product.fulfillment || 'rfbs',
            shipping_fee: product.shipping_fee ?? -1,
            shipping_text: product.shipping_text || '',
            is_free_shipping: product.is_free_shipping || false,
            main_image: product.main_image || '',
            images: product.images || [],
            min_order: product.min_order || 0,
            sku_options: product.sku_options || [],
            description: product.description || '',
            sales_count: product.sales_count || 0,
            review_count: product.review_count || 0,
          },
          run_competitor_analysis: true,
          run_scoring: true,
          run_content: true,
        }),
      });
      const pipelineResult = await res.json();

      // 转换格式以匹配旧结构
      results.push({
        product: product,
        verdict: pipelineResult.verdict,
        margin_rate: pipelineResult.pricing?.margin_rate || 0,
        profit_rub: pipelineResult.pricing?.profit_rub || 0,
        min_price: pipelineResult.pricing?.min_profitable_price || 0,
        competitor_count: pipelineResult.competitors?.competitor_count || 0,
        avg_price: pipelineResult.competitors?.avg_price || 0,
        total_score: pipelineResult.score?.total_score || 0,
        title_ru: pipelineResult.content?.title_ru_seo || '',
        keywords: pipelineResult.content?.keywords || [],
        suggested_price: pipelineResult.content?.price_suggestion?.suggested || 0,
        recommendation: pipelineResult.recommendation,
        steps_completed: pipelineResult.steps_completed || [],
      });
    } catch(e) {
      results.push({ product, error: e.message });
    }
  }

  // 所有商品处理完成
  const passed = results.filter(r => r.verdict !== 'rejected').length;
  const pipelineResult = document.getElementById('pipeline-result');
  if (pipelineResult) {
    pipelineResult.innerHTML = `
      <div class="result-box" style="margin-top:8px">
        <div style="font-size:14px;font-weight:700;color:#10b981;margin-bottom:8px">✅ 批量处理完成</div>
        <div class="result-row">
          <span class="result-label">总商品数</span>
          <span class="result-value big">${collection.length}</span>
        </div>
        <div class="result-row">
          <span class="result-label">通过验证</span>
          <span class="result-value good">${passed}个</span>
        </div>
        <div class="result-row">
          <span class="result-label">未通过</span>
          <span class="result-value bad">${collection.length - passed}个</span>
        </div>
      </div>

      <div style="margin-top:10px;max-height:200px;overflow-y:auto">
        ${results.map((r, idx) => `
          <div style="background:#1e293b;border-radius:8px;padding:10px;margin-bottom:6px">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <span style="font-size:12px;font-weight:600;color:#fff">${r.product?.name?.substring(0, 40) || '商品' + (idx+1)}</span>
              <span style="font-size:12px;font-weight:600;color:${r.verdict === 'rejected' ? '#f87171' : '#10b981'}">${r.verdict === 'rejected' ? '❌ 拒绝' : r.verdict === 'warning' ? '⚠️ 警告' : '✅ 通过'}</span>
            </div>
            <div style="font-size:11px;color:#64748b;margin-top:4px">
              采购价: ¥${r.product?.price_cny || 0} | 售价: ${r.product?.sell_price_rub || 0}₽ | 利润率: ${r.margin_rate || 0}%
            </div>
            ${r.title_ru ? `<div style="font-size:11px;color:#ff6b35;margin-top:4px">俄文标题: ${r.title_ru.substring(0, 60)}...</div>` : ''}
            ${r.error ? `<div style="font-size:11px;color:#f87171;margin-top:4px">错误: ${r.error}</div>` : ''}
          </div>
        `).join('')}
      </div>

      <button class="btn btn-success" style="margin-top:12px;width:100%" id="btn-export">
        <span>📥</span> 导出选品结果
      </button>`;
  }

  btn.disabled = false;
  btn.innerHTML = '<span>🚀</span> 批量处理';
}

// ─── 单商品流水线 ───
async function runSinglePipeline(product, index) {
  const result = { product, verdict: 'unknown', margin_rate: 0 };

  // ── Step 2: 定价验证 ──
  const stepIcon0 = document.getElementById('step-icon-0');
  const stepText0 = document.getElementById('step-text-0');

  if (stepIcon0) stepIcon0.style.cssText = 'background:#ff6b35;color:#fff';
  if (stepText0) stepText0.style.color = '#ff6b35';

  try {
    const pricingRes = await fetch(`${API_BASE}/api/selection/pricing/validate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        purchase_price_cny: product.price_cny || 0,
        weight_g: product.weight_g || 0,
        selling_price_rub: product.sell_price_rub || 0,
        category: product.category || 'default',
        fulfillment: 'rfbs',
        length_cm: product.length_cm || 0,
        width_cm: product.width_cm || 0,
        height_cm: product.height_cm || 0,
      }),
    });
    const pricing = await pricingRes.json();

    result.verdict = pricing.verdict || 'unknown';
    result.margin_rate = pricing.margin_rate || 0;
    result.profit_rub = pricing.profit_rub || 0;
    result.min_price = pricing.min_profitable_price_rub || 0;

    if (stepIcon0) {
      stepIcon0.innerHTML = result.verdict === 'rejected' ? '✕' : '✓';
      stepIcon0.style.cssText = result.verdict === 'rejected'
        ? 'background:#f87171;color:#fff'
        : 'background:#10b981;color:#fff';
    }

  } catch(e) {
    result.error = '定价验证失败: ' + e.message;
    if (stepIcon0) {
      stepIcon0.innerHTML = '✕';
      stepIcon0.style.cssText = 'background:#f87171;color:#fff';
    }
    return result;
  }

  // 如果定价被拒绝，跳过后续步骤
  if (result.verdict === 'rejected') {
    ['step-icon-1', 'step-icon-2', 'step-icon-3'].forEach((id, idx) => {
      const el = document.getElementById(id);
      if (el) {
        el.innerHTML = '–';
        el.style.cssText = 'background:#334155;color:#64748b';
      }
    });
    return result;
  }

  // ── Step 3: 竞品采集 ──
  const stepIcon1 = document.getElementById('step-icon-1');
  const stepText1 = document.getElementById('step-text-1');

  if (stepIcon1) stepIcon1.style.cssText = 'background:#ff6b35;color:#fff';
  if (stepText1) stepText1.style.color = '#ff6b35';

  try {
    const compRes = await fetch(`${API_BASE}/api/selection/competitors/search`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        keyword_ru: product.keyword_ru || product.name,
        keyword_cn: product.category || '',
        max_products: 10,
      }),
    });
    const comp = await compRes.json();
    result.competitor_count = comp.competitor_count || 0;
    result.avg_price = comp.price_analysis?.avg_price_rub || 0;

    if (stepIcon1) {
      stepIcon1.innerHTML = '✓';
      stepIcon1.style.cssText = 'background:#10b981;color:#fff';
    }

  } catch(e) {
    if (stepIcon1) {
      stepIcon1.innerHTML = '✕';
      stepIcon1.style.cssText = 'background:#f87171;color:#fff';
    }
  }

  // ── Step 4: 商品评分 ──
  const stepIcon2 = document.getElementById('step-icon-2');
  const stepText2 = document.getElementById('step-text-2');

  if (stepIcon2) stepIcon2.style.cssText = 'background:#ff6b35;color:#fff';
  if (stepText2) stepText2.style.color = '#ff6b35';

  try {
    const scoreRes = await fetch(`${API_BASE}/api/loss-prevention/validate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        product_name: product.name,
        purchase_price_cny: product.price_cny || 0,
        weight_g: product.weight_g || 0,
        proposed_price_rub: product.sell_price_rub || 0,
        category: product.category || 'default',
        length_cm: product.length_cm || 0,
        width_cm: product.width_cm || 0,
        height_cm: product.height_cm || 0,
      }),
    });
    const score = await scoreRes.json();
    result.score = score.passed !== undefined ? (score.passed ? '通过' : '未通过') : '未知';
    result.total_score = score.total_score || 0;

    if (stepIcon2) {
      stepIcon2.innerHTML = '✓';
      stepIcon2.style.cssText = 'background:#10b981;color:#fff';
    }

  } catch(e) {
    if (stepIcon2) {
      stepIcon2.innerHTML = '✕';
      stepIcon2.style.cssText = 'background:#f87171;color:#fff';
    }
  }

  // ── Step 5: 内容生成 ──
  const stepIcon3 = document.getElementById('step-icon-3');
  const stepText3 = document.getElementById('step-text-3');

  if (stepIcon3) stepIcon3.style.cssText = 'background:#ff6b35;color:#fff';
  if (stepText3) stepText3.style.color = '#ff6b35';

  try {
    const contentRes = await fetch(`${API_BASE}/api/selection/content/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        title_cn: product.name,
        category: product.category || '',
        purchase_price_cny: product.price_cny || 0,
        selling_price_rub: product.sell_price_rub || 0,
        competitor_titles: [],
        product_features: [],
        main_image_url: '',
        gallery_urls: [],
      }),
    });
    const content = await contentRes.json();
    result.title_ru = content.title_ru_seo || content.title_ru || '';
    result.keywords = content.keywords || [];
    result.suggested_price = content.price_suggestion?.suggested_price_rub || 0;

    if (stepIcon3) {
      stepIcon3.innerHTML = '✓';
      stepIcon3.style.cssText = 'background:#10b981;color:#fff';
    }

  } catch(e) {
    if (stepIcon3) {
      stepIcon3.innerHTML = '✕';
      stepIcon3.style.cssText = 'background:#f87171;color:#fff';
    }
  }

  return result;
}

// ─── 导出结果 ───
async function exportResults() {
  const collection = await chrome.storage.local.get(['pipelineResults']);
  const results = collection.pipelineResults || [];

  // 复制到剪贴板
  const text = JSON.stringify(results, null, 2);
  navigator.clipboard.writeText(text).then(() => {
    showMsg('batch-msg', '✅ 选品结果已复制到剪贴板!', 'success');
  }).catch(() => {
    prompt('结果:', text);
  });
}

// ─── 监听来自background/content的消息 ───
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  console.log('[Popup] 收到消息:', msg.type);
  if (msg.type === 'COLLECTION_UPDATED') {
    // 刷新列表
    loadCollection();
    reply({ success: true });
  }
  return true;
});
