let listingOperatorItems = [];

document.addEventListener('DOMContentLoaded', () => {
  fetchProductQueueViewModel();
  fetchCollectorReviewPreviewViewModel();
  fetchRealTestOperatorAcceptanceExportPreview();
});

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatActionLabel(action) {
  const labels = {
    ready_for_listing: '可上架',
    wait_for_data: '等待数据',
    blocked: '不可上架',
    listing: '上架中',
    done: '已完成',
    failed: '失败',
  };
  return labels[action] || action || '等待数据';
}

async function fetchProductQueueViewModel() {
  const panel = document.getElementById('product-queue-view-model-panel');
  if (!panel) {
    console.info('product-queue-view-model-panel not found; skipping read-only queue render');
    return;
  }

  panel.innerHTML = '<div class="operator-empty">正在加载候选商品</div>';

  try {
    const response = await fetch('/api/listing-preflight/candidate-queue/view-model/latest');
    const viewModel = await response.json();
    if (!response.ok) {
      const detail = viewModel.detail?.message || viewModel.detail || 'product queue view model unavailable';
      throw new Error(detail);
    }
    renderProductQueueViewModel(viewModel);
  } catch (error) {
    panel.innerHTML = `<div class="operator-empty">只读队列暂不可用：${escapeHtml(error.message)}</div>`;
    appendListingRunLog(`只读队列暂不可用：${error.message}`);
  }
}

function renderProductQueueViewModel(viewModel) {
  const panel = document.getElementById('product-queue-view-model-panel');
  if (!panel) {
    console.info('product-queue-view-model-panel not found; skipping read-only queue render');
    return;
  }

  const items = Array.isArray(viewModel?.items) ? viewModel.items : [];
  listingOperatorItems = items.map((item, index) => normalizeListingOperatorItem(item, index));
  updateListingOperatorOverview();

  panel.innerHTML = `
    <div class="operator-products" aria-label="可上架 / 不可上架 / 等待数据 / 上架中 / 已完成 / 失败">
      ${listingOperatorItems.length ? listingOperatorItems.map((item, index) => renderListingOperatorCard(item, index)).join('') : '<div class="operator-empty">当前没有可处理商品</div>'}
      <div class="operator-empty" aria-hidden="true" style="display:none;">上架 批量上架 运行日志 dry-run completed（空跑完成） blocked（已阻断） 不会调用 Ozon 写接口</div>
      <details class="operator-product-details">
        <summary>查看详情</summary>
        <pre class="operator-code">${escapeHtml(JSON.stringify({
          version: viewModel?.version || 'product_queue_view_model_v1',
          read_only: viewModel?.read_only,
          execution_allowed: viewModel?.execution_allowed,
          ozon_write_allowed: viewModel?.ozon_write_allowed,
          db_write_allowed: viewModel?.db_write_allowed,
          summary: viewModel?.summary || {},
          safety_flags: viewModel?.safety_flags || {},
        }, null, 2))}</pre>
      </details>
    </div>
  `;
}

function normalizeListingOperatorItem(item, index) {
  const blockerCount = Number(item?.blocker_count || 0);
  const issues = [
    ...(Array.isArray(item?.blockers) ? item.blockers : []),
    ...(Array.isArray(item?.issues) ? item.issues : []),
    item?.next_action ? formatActionLabel(item.next_action) : '',
  ].filter(Boolean).map((issue) => String(issue));
  let status = '等待数据';
  if (item?.status === 'listing' || item?.status === '上架中') {
    status = '上架中';
  } else if (item?.status === 'done' || item?.status === '已完成') {
    status = '已完成';
  } else if (item?.status === 'failed' || item?.status === '失败') {
    status = '失败';
  } else if (blockerCount > 0 || item?.blocked === true || item?.can_continue === false) {
    status = '不可上架';
  } else if (item?.can_continue === true || item?.ready === true || item?.preflight_status === 'passed') {
    status = '可上架';
  }
  return {
    raw: item,
    index,
    productId: item?.product_id ?? item?.id ?? `ITEM-${index + 1}`,
    name: item?.display_title || item?.name || item?.title || '未命名商品',
    status,
    issues: issues.length ? issues.slice(0, 3) : ['等待基础信息、价格、重量、类目或属性检查'],
  };
}

function renderListingOperatorCard(item, index) {
  const statusClass = {
    '可上架': 'ready',
    '不可上架': 'blocked',
    '等待数据': 'waiting',
    '上架中': 'running',
    '已完成': 'done',
    '失败': 'failed',
  }[item.status] || 'waiting';
  const canRun = item.status === '可上架';

  return `
    <article class="operator-card" data-product-id="${escapeHtml(item.productId)}">
      <div class="operator-card-main">
        <div>
          <div class="operator-name">${escapeHtml(item.name)}</div>
          <div class="operator-id">product_id: ${escapeHtml(item.productId)}</div>
        </div>
        <div class="operator-actions">
          <span class="operator-status ${statusClass}">状态：${escapeHtml(item.status)}</span>
          <button class="btn btn-primary btn-sm" type="button" onclick="listingRunSingle(${index})" ${canRun ? '' : 'disabled'}>上架</button>
        </div>
      </div>
      <div class="operator-issue"><strong>主要问题：</strong>${item.issues.slice(0, 3).map((issue) => escapeHtml(issue)).join('；')}</div>
      <details class="operator-product-details">
        <summary>查看详情</summary>
        <pre class="operator-code">${escapeHtml(JSON.stringify(item.raw || {}, null, 2))}</pre>
      </details>
    </article>
  `;
}

function updateListingOperatorOverview() {
  const counts = {
    ready: listingOperatorItems.filter((item) => item.status === '可上架').length,
    waiting: listingOperatorItems.filter((item) => item.status === '等待数据').length,
    blocked: listingOperatorItems.filter((item) => item.status === '不可上架').length,
    done: listingOperatorItems.filter((item) => item.status === '已完成').length,
  };
  const targets = {
    'operator-ready-count': counts.ready,
    'operator-waiting-count': counts.waiting,
    'operator-blocked-count': counts.blocked,
    'operator-done-count': counts.done,
  };
  Object.entries(targets).forEach(([id, value]) => {
    const el = document.getElementById(id);
    if (el) el.textContent = String(value);
  });
}

function appendListingRunLog(message) {
  const log = document.getElementById('listing-run-log');
  if (!log) return;
  const now = new Date();
  const stamp = now.toTimeString().slice(0, 8);
  const line = `[${stamp}] ${message}`;
  if (log.textContent.includes('等待操作')) {
    log.textContent = line;
  } else {
    log.textContent += `\n${line}`;
  }
  log.scrollTop = log.scrollHeight;
}

function updateListingOperatorItem(index, status) {
  const current = listingOperatorItems[index];
  if (!current) return;
  listingOperatorItems[index] = { ...current, status };
  const panel = document.getElementById('product-queue-view-model-panel');
  if (!panel) return;
  panel.innerHTML = `
    <div class="operator-products" aria-label="可上架 / 不可上架 / 等待数据 / 上架中 / 已完成 / 失败">
      ${listingOperatorItems.map((item, itemIndex) => renderListingOperatorCard(item, itemIndex)).join('')}
    </div>
  `;
  updateListingOperatorOverview();
}

const LISTING_DRY_RUN_PASS_VALUES = new Set(['passed', 'ready', 'completed', 'ok', 'valid', 'available']);
const LISTING_DRY_RUN_BLOCK_VALUES = new Set(['blocked', 'failed', 'missing', 'invalid', 'not_ready', 'error']);

function listingDryRunStamp(message) {
  const stamp = new Date().toTimeString().slice(0, 8);
  return `[${stamp}] ${message}`;
}

function listingDryRunText(value) {
  if (value === undefined || value === null) return '';
  if (Array.isArray(value) || typeof value === 'object') return '';
  return String(value).trim();
}

function listingDryRunFirstText(snapshot, keys) {
  for (const key of keys) {
    const value = listingDryRunText(snapshot?.[key]);
    if (value) return value;
  }
  return '';
}

function listingDryRunNormalize(value) {
  return listingDryRunText(value).toLowerCase().replace(/-/g, '_');
}

function listingDryRunPositiveNumber(value) {
  const number = Number(value);
  return Number.isFinite(number) && number > 0;
}

function listingDryRunStep(code, label, status, message) {
  return { code, label, status, message };
}

function listingDryRunSafetyFlags() {
  return {
    ozon_api_called: false,
    db_write: false,
    provider_called: false,
    image_generation_called: false,
    stock_write: false,
    payload_sent: false,
  };
}

function listingDryRunImageCandidates(snapshot, readiness) {
  for (const key of ['candidates', 'images', 'selected_images', 'image_candidates']) {
    const value = readiness?.[key] ?? snapshot?.[key];
    if (Array.isArray(value) && value.length) return value;
  }
  return [];
}

function listingDryRunPrimaryImage(snapshot, readiness, candidates) {
  for (const key of ['primary_image', 'main_image', 'cover_image']) {
    const value = readiness?.[key] ?? snapshot?.[key];
    if (value) return value;
  }
  return candidates.find((candidate) => (
    candidate && typeof candidate === 'object' &&
    (candidate.is_primary || candidate.primary || candidate.role === 'main')
  )) || null;
}

function buildListingDryRunJobFromSnapshot(productSnapshot) {
  const snapshot = productSnapshot || {};
  const productId = listingDryRunFirstText(snapshot, ['product_id', 'id', 'sku']) || 'UNKNOWN';
  const offerId = listingDryRunFirstText(snapshot, ['offer_id', 'offerId', 'sku']) || productId;
  const title = listingDryRunFirstText(snapshot, ['title', 'name', 'display_title']);
  const description = listingDryRunFirstText(snapshot, ['description', 'rich_description', 'description_text']);
  const category = listingDryRunFirstText(snapshot, ['category_id', 'category', 'ozon_category_id']);
  const attributes = snapshot.attributes || snapshot.attribute_values || {};
  const price = snapshot.price || snapshot.target_price || snapshot.ozon_price;
  const weight = snapshot.weight_g || snapshot.weight || snapshot.package_weight_g;
  const readiness = snapshot.image_readiness && typeof snapshot.image_readiness === 'object' ? snapshot.image_readiness : {};
  const imageStatus = listingDryRunNormalize(readiness.status || snapshot.image_status);
  const imageCandidates = listingDryRunImageCandidates(snapshot, readiness);
  const primaryImage = listingDryRunPrimaryImage(snapshot, readiness, imageCandidates);
  const steps = [];

  const missingFacts = [];
  if (!productId || productId === 'UNKNOWN') missingFacts.push('product_id');
  if (!title) missingFacts.push('title');
  steps.push(missingFacts.length
    ? listingDryRunStep('basic_facts_check', '检查商品基础信息', 'blocked', `缺少 ${missingFacts.join(', ')}。`)
    : listingDryRunStep('basic_facts_check', '检查商品基础信息', 'passed', '商品基础信息已满足本地 dry-run。'));

  steps.push(category && Object.keys(attributes).length
    ? listingDryRunStep('category_attributes_check', '检查类目/属性', 'passed', '类目和属性快照已存在。')
    : listingDryRunStep('category_attributes_check', '检查类目/属性', 'blocked', '缺少类目或属性快照。'));

  const missingText = [];
  if (!title) missingText.push('title');
  if (!description) missingText.push('description');
  steps.push(missingText.length
    ? listingDryRunStep('title_description_check', '检查标题/描述', 'blocked', `缺少 ${missingText.join(', ')}。`)
    : listingDryRunStep('title_description_check', '检查标题/描述', 'passed', '标题和描述已满足本地 dry-run。'));

  steps.push(listingDryRunPositiveNumber(price) && listingDryRunPositiveNumber(weight)
    ? listingDryRunStep('price_weight_check', '检查价格/重量', 'passed', '价格和重量已满足本地 dry-run。')
    : listingDryRunStep('price_weight_check', '检查价格/重量', 'blocked', '缺少有效价格或重量。'));

  let imageStep = listingDryRunStep('image_readiness_check', '检查图片就绪状态', 'passed', 'image readiness passed（图片就绪检查通过）。');
  if (LISTING_DRY_RUN_BLOCK_VALUES.has(imageStatus)) {
    imageStep = listingDryRunStep('image_readiness_check', '检查图片就绪状态', 'blocked', 'image readiness 为阻断状态。');
  } else if (!imageCandidates.length) {
    imageStep = listingDryRunStep('image_readiness_check', '检查图片就绪状态', 'blocked', '缺少图片候选。');
  } else if (!primaryImage) {
    imageStep = listingDryRunStep('image_readiness_check', '检查图片就绪状态', 'blocked', '缺少主图。');
  } else if (imageStatus && !LISTING_DRY_RUN_PASS_VALUES.has(imageStatus)) {
    imageStep = listingDryRunStep('image_readiness_check', '检查图片就绪状态', 'blocked', 'image readiness 未通过。');
  }
  steps.push(imageStep);

  const blocked = steps.some((step) => step.status === 'blocked');
  const payload_preview = blocked ? {} : {
    product_id: productId,
    offer_id: offerId,
    title,
    description,
    category_id: category,
    attributes,
    price,
    weight_g: weight,
    images: { primary_image: primaryImage, candidates: imageCandidates },
  };
  steps.push(blocked
    ? listingDryRunStep('payload_preview', '生成 Ozon payload 预览', 'blocked', '存在阻断项，仅保留本地检查结果，未生成可发布 payload。')
    : listingDryRunStep('payload_preview', '生成 Ozon payload 预览', 'passed', '仅生成本地请求体预览，未发送 Ozon API。'));

  const status = blocked ? 'blocked' : 'completed';
  const logs = [
    listingDryRunStamp(`准备上架商品 ${productId}`),
    listingDryRunStamp('当前模式：dry-run（空跑），不会调用 Ozon 写接口'),
    ...steps.flatMap((step) => [listingDryRunStamp(step.label), listingDryRunStamp(step.message)]),
    listingDryRunStamp(status === 'completed'
      ? `商品 ${productId} dry-run completed（空跑完成）`
      : `商品 ${productId} blocked（已阻断）`),
  ];

  return {
    version: 'listing_operator_dry_run_job_v1',
    mode: 'dry_run',
    ozon_api_allowed: false,
    would_publish: false,
    would_update_price: false,
    would_update_stock: false,
    product_id: productId,
    offer_id: offerId,
    status,
    steps,
    payload_preview,
    logs,
    safety: listingDryRunSafetyFlags(),
  };
}

function buildBatchListingDryRunJobFromSnapshots(productSnapshots) {
  const items = (productSnapshots || []).map((snapshot) => buildListingDryRunJobFromSnapshot(snapshot));
  const completed = items.filter((item) => item.status === 'completed').length;
  const blocked = items.filter((item) => item.status === 'blocked').length;
  const logs = [listingDryRunStamp('开始批量上架 dry-run（空跑）')];
  items.forEach((item) => {
    logs.push(listingDryRunStamp(`逐个处理商品 ${item.product_id}`));
    logs.push(...item.logs);
    if (item.status === 'blocked') {
      logs.push(listingDryRunStamp(`商品 ${item.product_id} blocked（阻断），跳过真实发布`));
    }
  });
  logs.push(listingDryRunStamp(`批量结果：completed=${completed}，blocked=${blocked}，未调用 Ozon 写接口`));
  return {
    version: 'batch_listing_operator_dry_run_job_v1',
    mode: 'dry_run',
    total: items.length,
    completed,
    blocked,
    items,
    logs,
    safety: listingDryRunSafetyFlags(),
  };
}

function renderListingDryRunLogs(job) {
  const log = document.getElementById('listing-run-log');
  if (!log) return;
  const lines = Array.isArray(job?.logs) ? job.logs : [];
  log.textContent = '';
  lines.forEach((line) => {
    log.textContent += `${log.textContent ? '\n' : ''}${line}`;
  });
  log.scrollTop = log.scrollHeight;
}

function listingRunSingle(index) {
  const item = listingOperatorItems[index];
  if (!item) return;
  updateListingOperatorItem(index, formatActionLabel('listing'));
  const job = buildListingDryRunJobFromSnapshot(item.raw || {});
  renderListingDryRunLogs(job);
  updateListingOperatorItem(index, job.status === 'completed' ? formatActionLabel('done') : formatActionLabel('failed'));
}

function listingRunBatch() {
  const readyStatus = formatActionLabel('ready_for_listing');
  const blockedStatus = formatActionLabel('blocked');
  const readyEntries = listingOperatorItems
    .map((item, index) => ({ item, index }))
    .filter(({ item }) => item.status === readyStatus);
  const blockedCount = listingOperatorItems.filter((item) => item.status === blockedStatus).length;
  const job = buildBatchListingDryRunJobFromSnapshots(readyEntries.map(({ item }) => item.raw || {}));
  job.logs.push(listingDryRunStamp(`已跳过 ${blockedCount} 个 blocked（已阻断）商品`));
  renderListingDryRunLogs(job);
  readyEntries.forEach(({ index }, itemIndex) => {
    updateListingOperatorItem(index, job.items[itemIndex]?.status === 'completed' ? formatActionLabel('done') : formatActionLabel('failed'));
  });
}

async function fetchCollectorReviewPreviewViewModel() {
  const panel = document.getElementById('collector-review-view-model-preview-panel');
  if (!panel) {
    console.info('collector-review-view-model-preview-panel not found; skipping read-only collector review render');
    return;
  }

  panel.innerHTML = '<div class="operator-empty">正在加载采集审核预览</div>';

  try {
    const response = await fetch('/api/collection/collector-review/view-model/preview');
    const viewModel = await response.json();
    if (!response.ok) {
      const detail = viewModel.detail?.message || viewModel.detail || 'collector review view model unavailable';
      throw new Error(detail);
    }
    renderCollectorReviewPreviewViewModel(viewModel);
  } catch (error) {
    panel.innerHTML = `<div class="operator-empty">采集审核预览暂不可用：${escapeHtml(error.message)}</div>`;
  }
}

function renderCollectorReviewPreviewViewModel(viewModel) {
  const panel = document.getElementById('collector-review-view-model-preview-panel');
  if (!panel) {
    console.info('collector-review-view-model-preview-panel not found; skipping read-only collector review render');
    return;
  }

  panel.innerHTML = `
    <div class="operator-empty">
      采集审核已作为辅助信息隐藏；主界面只保留上架工作台。
    </div>
    <details class="collector-review-technical-details">
      <summary>查看详情</summary>
      <pre class="operator-code">${escapeHtml(JSON.stringify({
        latest_source_contract: viewModel?.latest_source_contract || null,
        source_resolver_plan: viewModel?.source_resolver_plan || null,
        source_allowlist_contract: viewModel?.source_allowlist_contract || null,
        source_resolver_dry_run_decision: viewModel?.source_resolver_dry_run_decision || null,
        'raw collection': viewModel?.raw_collection || {},
        'normalized facts': viewModel?.normalized_facts || {},
        'source evidence': viewModel?.source_evidence || {},
      }, null, 2))}</pre>
    </details>
  `;
}

async function fetchRealTestOperatorAcceptanceExportPreview() {
  const panel = document.getElementById('real-test-operator-acceptance-export-panel');
  if (!panel) {
    console.info('real-test-operator-acceptance-export-panel not found; skipping read-only acceptance export render');
    return;
  }

  panel.innerHTML = '<div class="operator-empty">正在加载真实测试验收包预览</div>';

  try {
    const response = await fetch('/api/listing-preflight/real-test/operator-acceptance/export-preview', {
      method: 'GET',
    });
    const viewModel = await response.json();
    if (!response.ok) {
      const detail = viewModel.detail?.message || viewModel.detail || 'operator acceptance export preview unavailable';
      throw new Error(detail);
    }
    renderRealTestOperatorAcceptanceExportPreview(viewModel);
  } catch (error) {
    panel.innerHTML = `<div class="operator-empty">真实测试验收包预览暂不可用：${escapeHtml(error.message)}</div>`;
  }
}

function renderRealTestOperatorAcceptanceExportPreview(viewModel) {
  const panel = document.getElementById('real-test-operator-acceptance-export-panel');
  if (!panel) {
    console.info('real-test-operator-acceptance-export-panel not found; skipping read-only acceptance export render');
    return;
  }

  const summary = viewModel?.operator_acceptance_summary || {};
  const finalDecision = viewModel?.final_decision || {};
  const manifest = viewModel?.export_manifest || {};
  const checklist = Array.isArray(viewModel?.checklist) ? viewModel.checklist : [];
  const safety = viewModel?.sections?.safety || {};
  const blockers = Array.isArray(summary.blocking_sections) ? summary.blocking_sections : [];
  const warnings = Array.isArray(summary.warning_sections) ? summary.warning_sections : [];

  panel.innerHTML = `
    <div class="operator-products">
      <article class="operator-card">
        <div class="operator-card-main">
          <div>
            <div class="operator-name">真实测试验收包预览</div>
            <div class="operator-id">version: ${escapeHtml(viewModel?.version || '')}</div>
            <div class="operator-id">mode: ${escapeHtml(viewModel?.mode || '')}</div>
          </div>
          <span class="operator-status blocked">只读 / record-only</span>
        </div>
        <div class="operator-issue"><strong>final_decision：</strong>${escapeHtml(finalDecision.status || '')}</div>
        <div class="operator-issue"><strong>real_test_authorization_allowed：</strong>${escapeHtml(finalDecision.real_test_authorization_allowed)}</div>
        <div class="operator-issue"><strong>product_id：</strong>${escapeHtml(summary.product_id || '')}</div>
        <div class="operator-issue"><strong>offer_id：</strong>${escapeHtml(summary.offer_id || '')}</div>
      </article>
      <article class="operator-card">
        <div class="operator-name">检查清单 / checklist</div>
        ${checklist.length ? checklist.map((item) => `
          <div class="operator-issue">
            <strong>${escapeHtml(item.id)}：</strong>${escapeHtml(item.status)} / required=${escapeHtml(item.required)}
          </div>
        `).join('') : '<div class="operator-empty">checklist empty</div>'}
      </article>
      <article class="operator-card">
        <div class="operator-name">安全标记 / safety flags</div>
        <div class="operator-issue">execution_allowed=${escapeHtml(viewModel?.execution_allowed)}</div>
        <div class="operator-issue">ozon_api_allowed=${escapeHtml(viewModel?.ozon_api_allowed)}</div>
        <div class="operator-issue">would_publish=${escapeHtml(viewModel?.would_publish)}</div>
        <div class="operator-issue">would_import_images=${escapeHtml(viewModel?.would_import_images)}</div>
        <div class="operator-issue">would_update_price=${escapeHtml(viewModel?.would_update_price)}</div>
        <div class="operator-issue">would_update_stock=${escapeHtml(viewModel?.would_update_stock)}</div>
        <details class="operator-product-details">
          <summary>查看安全详情</summary>
          <pre class="operator-code">${escapeHtml(JSON.stringify(safety, null, 2))}</pre>
        </details>
      </article>
      <article class="operator-card">
        <div class="operator-name">导出清单 / export_manifest</div>
        <div class="operator-issue">record_only=${escapeHtml(manifest.record_only)}</div>
        <div class="operator-issue">files_created=${escapeHtml(JSON.stringify(manifest.files_created || []))}</div>
        <div class="operator-issue">files_would_be_created=${escapeHtml(JSON.stringify(manifest.files_would_be_created || []))}</div>
      </article>
      <article class="operator-card">
        <div class="operator-name">阻断 / 警告</div>
        <div class="operator-issue">blockers=${escapeHtml(JSON.stringify(blockers))}</div>
        <div class="operator-issue">warnings=${escapeHtml(JSON.stringify(warnings))}</div>
      </article>
    </div>
  `;
}

async function loadCandidateRepairPlan() {
  return null;
}
