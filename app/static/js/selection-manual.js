let listingOperatorItems = [];

const PRODUCT_38_STOCK_ONLY_ITEM = {
  product_id: 38,
  offer_id: 'PLATFORM-38',
  ozon_product_id: '5178756010',
  sku: '4805980873',
  display_title: 'Product 38 / PLATFORM-38',
  stage: 'READY_FOR_STOCK_ONLY',
  status: 'READY_FOR_STOCK_ONLY',
  collector_quality_score: 100,
  preflight_status: 'ready_for_stock_only',
  ozon_card_status: 'created',
  image_status: 'imported',
  price_status: 'ready',
  attribute_status: 'ready',
  authorization_status: 'record_only_reviewed',
  blocker_count: 1,
  blockers: ['真实补库存上线前必须填写 warehouse_id'],
  next_action: '填写 warehouse_id 后补库存上线',
  warehouse_configured: false,
  warehouse_id: null,
  real_stock_publish_allowed: true,
  readiness_note: 'Product 38 已到 READY_FOR_STOCK_ONLY；仓库已建好时，填写 warehouse_id 后只补 stock=1，不批量、不改价、不重建商品卡、不重新导图。',
  safe_actions: [
    'open_collector_review',
    'open_manual_image_selection',
    'inspect_local_preflight_status',
    'run_readonly_dry_run',
    'execute_product_38_stock_publish',
    'open_export_preview',
  ],
  forbidden_actions: [
    'update_price',
    'create_product_card',
    'import_images',
    'batch_publish',
  ],
  read_only: true,
  execution_allowed: true,
  ozon_write_allowed: true,
  db_write_allowed: false,
};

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

function generateLocalCollectionPreview() {
  const input = document.getElementById('operator-1688-url-input');
  const message = document.getElementById('operator-1688-preview-message');
  const value = input?.value?.trim() || '';
  if (message) {
    message.textContent = value
      ? `已生成本地采集预览占位：${value}。本轮只读 UI 演练，不访问 1688。`
      : '请先粘贴 1688 商品链接。本轮只读 UI 演练，不访问 1688。';
  }
  appendListingRunLog('1688 URL 入口只生成本地预览提示；未访问 1688，未外部采集。');
}

function formatActionLabel(action) {
  const labels = {
    ready_for_listing: '可进入上架前检查',
    wait_for_data: '等待数据',
    blocked: '不可上架',
    listing: '试运行中',
    done: '试运行完成',
    failed: '试运行阻断',
    ready_for_stock_only: 'READY_FOR_STOCK_ONLY',
    READY_FOR_STOCK_ONLY: 'READY_FOR_STOCK_ONLY',
    continue_local_preflight_only: '继续只读上架前检查',
    check_release_policy_requirements: '系统 gate 检查发布条件',
    review_candidate_contract: '采集审核',
    resolve_blockers: '处理阻断问题',
  };
  return labels[action] || action || '等待数据';
}

async function fetchProductQueueViewModel() {
  const panel = document.getElementById('product-queue-view-model-panel');
  if (!panel) {
    console.info('product-queue-view-model-panel not found; skipping read-only queue render');
    return;
  }

  panel.innerHTML = '<div class="operator-empty">正在加载商品队列</div>';

  try {
    const response = await fetch('/api/listing-preflight/candidate-queue/view-model/latest');
    const viewModel = await response.json();
    if (!response.ok) {
      const detail = viewModel.detail?.message || viewModel.detail || 'product queue view model unavailable';
      throw new Error(detail);
    }
    renderProductQueueViewModel(viewModel);
  } catch (error) {
    const fallback = buildProduct38FallbackViewModel(String(error.message || error));
    renderProductQueueViewModel(fallback);
    appendListingRunLog(`只读商品队列接口不可用，已显示 Product 38 本地只读状态：${error.message}`);
  }
}

function buildProduct38FallbackViewModel(reason) {
  return {
    version: 'product_queue_view_model_v1',
    read_only: true,
    execution_allowed: false,
    ozon_write_allowed: false,
    db_write_allowed: false,
    summary: {
      total: 1,
      blocked: 0,
      can_continue: 0,
      needs_review: 0,
      needs_authorization: 0,
      ready_for_stock_only: 1,
    },
    items: [{ ...PRODUCT_38_STOCK_ONLY_ITEM, source_note: reason || 'local fallback' }],
    forbidden_actions: PRODUCT_38_STOCK_ONLY_ITEM.forbidden_actions,
    safety_flags: {
      read_only: true,
      execution_allowed: false,
      ozon_write_allowed: false,
      db_write_allowed: false,
      external_collection_allowed: false,
      image_provider_allowed: false,
    },
  };
}

function ensureProduct38QueueItem(viewModel) {
  const items = Array.isArray(viewModel?.items) ? viewModel.items.slice() : [];
  const hasProduct38 = items.some((item) => String(item?.product_id) === '38' || item?.offer_id === 'PLATFORM-38');
  if (!hasProduct38) {
    items.unshift(PRODUCT_38_STOCK_ONLY_ITEM);
  }
  return { ...(viewModel || {}), items };
}

function renderProductQueueViewModel(viewModel) {
  const panel = document.getElementById('product-queue-view-model-panel');
  if (!panel) {
    console.info('product-queue-view-model-panel not found; skipping read-only queue render');
    return;
  }

  const normalizedViewModel = ensureProduct38QueueItem(viewModel);
  const items = Array.isArray(normalizedViewModel.items) ? normalizedViewModel.items : [];
  listingOperatorItems = items.map((item, index) => normalizeListingOperatorItem(item, index));
  updateListingOperatorOverview();

  panel.innerHTML = `
    <div class="operator-products" aria-label="商品队列 / Product Queue">
      ${listingOperatorItems.length ? listingOperatorItems.map((item, index) => renderListingOperatorCard(item, index)).join('') : '<div class="operator-empty">当前没有可处理商品；请从 1688 URL 入口生成本地采集预览。</div>'}
      <details class="operator-product-details">
        <summary>查看只读队列详情</summary>
        <pre class="operator-code">${escapeHtml(JSON.stringify({
          version: normalizedViewModel?.version || 'product_queue_view_model_v1',
          read_only: normalizedViewModel?.read_only,
          execution_allowed: normalizedViewModel?.execution_allowed,
          ozon_write_allowed: normalizedViewModel?.ozon_write_allowed,
          db_write_allowed: normalizedViewModel?.db_write_allowed,
          summary: normalizedViewModel?.summary || {},
          safety_flags: normalizedViewModel?.safety_flags || {},
        }, null, 2))}</pre>
      </details>
    </div>
  `;
}

function normalizeListingOperatorItem(item, index) {
  const productId = item?.product_id ?? item?.id ?? `ITEM-${index + 1}`;
  const isProduct38 = String(productId) === '38' || item?.offer_id === 'PLATFORM-38';
  const rawStatus = item?.status || item?.stage || item?.preflight_status || '';
  const blockerCount = Number(item?.blocker_count || 0);
  const issues = [
    ...(Array.isArray(item?.blockers) ? item.blockers : []),
    ...(Array.isArray(item?.issues) ? item.issues : []),
    item?.readiness_note || '',
    item?.next_action ? `下一步：${formatActionLabel(item.next_action)}` : '',
  ].filter(Boolean).map((issue) => String(issue));

  let status = '等待数据';
  if (isProduct38 || String(rawStatus).toUpperCase() === 'READY_FOR_STOCK_ONLY' || rawStatus === 'ready_for_stock_only') {
    status = 'READY_FOR_STOCK_ONLY';
  } else if (item?.status === 'listing') {
    status = '试运行中';
  } else if (item?.status === 'done') {
    status = '试运行完成';
  } else if (item?.status === 'failed') {
    status = '试运行阻断';
  } else if (blockerCount > 0 || item?.blocked === true || item?.can_continue === false) {
    status = '不可上架';
  } else if (item?.can_continue === true || item?.ready === true || item?.preflight_status === 'passed') {
    status = '可进入上架前检查';
  }

  return {
    raw: item,
    index,
    productId,
    offerId: item?.offer_id || '',
    warehouseId: item?.warehouse_id || '',
    realStockPublishAllowed: item?.real_stock_publish_allowed === true,
    name: item?.display_title || item?.name || item?.title || '未命名商品',
    status,
    issues: issues.length ? issues.slice(0, 4) : ['等待基础信息、采集审核或上架前检查。'],
  };
}

function renderListingOperatorCard(item, index) {
  const statusClass = {
    '可进入上架前检查': 'ready',
    'READY_FOR_STOCK_ONLY': 'stock-only',
    '不可上架': 'blocked',
    '等待数据': 'waiting',
    '试运行中': 'running',
    '试运行完成': 'done',
    '试运行阻断': 'failed',
  }[item.status] || 'waiting';
  const isStockOnly = item.status === 'READY_FOR_STOCK_ONLY';
  const stockPublishControl = isStockOnly && item.realStockPublishAllowed ? `
      <div class="operator-issue product-38-real-publish">
        <strong>真实发布最后一步：</strong>
        <span>仅对 Product 38 / PLATFORM-38 执行真实库存上线，不批量，不改价，不重建商品卡，不重新导图。</span>
        <div class="operator-actions">
          <label class="operator-inline-field">
            warehouse_id
            <input
              id="product-38-warehouse-id-${index}"
              type="number"
              min="1"
              step="1"
              value="${escapeHtml(item.warehouseId)}"
              placeholder="填写已建好的 Ozon 仓库 ID"
            >
          </label>
          <button
            class="btn btn-danger btn-sm"
            type="button"
            data-action="execute-product-38-stock-publish"
            onclick="executeProduct38StockPublish(${index})"
          >真实发布：补库存上线</button>
        </div>
        <div class="operator-issue" id="product-38-stock-publish-result-${index}">等待输入 warehouse_id 后执行。</div>
      </div>
  ` : '';

  const guardedNoopPlanButton = `
    <button
      class="btn btn-secondary btn-sm"
      type="button"
      data-action="run-guarded-real-test-noop-plan"
      onclick="runGuardedRealTestNoopPlan(${index})"
    >真实测试预演</button>
  `;

  const guardedOperatorPackageButton = `
    <button
      class="btn btn-secondary btn-sm"
      type="button"
      data-action="run-guarded-real-test-operator-package"
      onclick="runGuardedRealTestOperatorPackage(${index})"
    >总控包预览</button>
  `;

  return `
    <article class="operator-card" data-product-id="${escapeHtml(item.productId)}">
      <div class="operator-card-main">
        <div>
          <div class="operator-name">${escapeHtml(item.name)}</div>
          <div class="operator-id">product_id: ${escapeHtml(item.productId)}${item.offerId ? ` / offer_id: ${escapeHtml(item.offerId)}` : ''}</div>
        </div>
        <div class="operator-actions">
          <span class="operator-status ${statusClass}">状态：${escapeHtml(item.status)}</span>
          <button class="btn btn-secondary btn-sm" type="button" data-action="open-collector-review" onclick="scrollToOperatorStep('collector-review')">采集审核</button>
          <button class="btn btn-secondary btn-sm" type="button" data-action="open-manual-image-selection" onclick="scrollToOperatorStep('manual-image-selection')">手动选图</button>
          <button class="btn btn-secondary btn-sm" type="button" data-action="open-listing-preflight-preview" onclick="scrollToOperatorStep('listing-preflight-preview')">上架前检查</button>
          <button class="btn btn-primary btn-sm" type="button" data-action="run-readonly-dry-run" onclick="listingRunSingle(${index})">只读试运行</button>
          ${guardedNoopPlanButton}
          ${guardedOperatorPackageButton}
        </div>
      </div>
      <div class="operator-issue"><strong>运营判断：</strong>${isStockOnly ? '已到 READY_FOR_STOCK_ONLY；确认 warehouse_id 后，可只对 Product 38 补 stock=1 上线。' : '请按下方问题继续审核。'}</div>
      <div class="operator-issue"><strong>主要问题：</strong>${item.issues.map((issue) => escapeHtml(issue)).join('；')}</div>
      ${stockPublishControl}
      <div id="guarded-real-test-noop-plan-result-${index}" class="operator-issue" style="display:none;"></div>
      <div id="guarded-real-test-operator-package-result-${index}" class="operator-issue" style="display:none;"></div>
      <details class="operator-product-details">
        <summary>查看详情</summary>
        <pre class="operator-code">${escapeHtml(JSON.stringify(item.raw || {}, null, 2))}</pre>
      </details>
    </article>
  `;
}

function scrollToOperatorStep(id) {
  const target = document.getElementById(id);
  if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function updateListingOperatorOverview() {
  const counts = {
    ready: listingOperatorItems.filter((item) => item.status === '可进入上架前检查').length,
    waiting: listingOperatorItems.filter((item) => item.status === '等待数据').length,
    stockOnly: listingOperatorItems.filter((item) => item.status === 'READY_FOR_STOCK_ONLY').length,
    blocked: listingOperatorItems.filter((item) => item.status === '不可上架' || item.status === '试运行阻断').length,
  };
  const targets = {
    'operator-ready-count': counts.ready,
    'operator-waiting-count': counts.waiting,
    'operator-stock-only-count': counts.stockOnly,
    'operator-blocked-count': counts.blocked,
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

function buildListingDryRunJobFromSnapshot(productSnapshot) {
  const snapshot = productSnapshot || {};
  const productId = snapshot.product_id || snapshot.id || 'UNKNOWN';
  const offerId = snapshot.offer_id || productId;
  const isStockOnly = String(productId) === '38' || offerId === 'PLATFORM-38';
  const steps = [
    {
      code: 'collector_review',
      label: '采集审核',
      status: 'passed',
      message: '采集审核预览可读；本次不触发外部采集。',
    },
    {
      code: 'manual_image_selection',
      label: '手动选图',
      status: 'passed',
      message: '手动选图入口可见；不生成图片，不 OCR，不调用 vision。',
    },
    {
      code: 'listing_preflight_preview',
      label: '上架前检查预览',
      status: isStockOnly ? 'stock_only' : 'read_only',
      message: isStockOnly
        ? 'Product 38 已到 READY_FOR_STOCK_ONLY；真实执行只会补 stock=1，不改价、不重建商品卡、不重新导图。'
        : '仅生成本地上架前检查预览。',
    },
    {
      code: 'readonly_export_preview',
      label: '导出预览',
      status: 'record_only',
      message: '导出预览为 record-only（仅记录），不会创建文件，不会调用 Ozon API。',
    },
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
    status: isStockOnly ? 'READY_FOR_STOCK_ONLY' : 'read_only_preview',
    steps,
    payload_preview: {},
    logs: [
      `[${new Date().toTimeString().slice(0, 8)}] 开始 Product ${productId} 只读试运行。`,
      '[dry-run] 不会发布，不会改价，不会改库存，不会调用 Ozon API（Ozon 接口）。',
      ...steps.map((step) => `[${step.status}] ${step.label}：${step.message}`),
      isStockOnly
        ? '[READY_FOR_STOCK_ONLY] 下一步是在 Product 38 卡片填写 warehouse_id，然后点击“真实发布：补库存上线”。'
        : '[read_only_preview] 当前仅完成本地预览。',
    ],
    safety: {
      ozon_api_called: false,
      db_write: false,
      provider_called: false,
      image_generation_called: false,
      stock_write: false,
      payload_sent: false,
    },
  };
}

function buildBatchListingDryRunJobFromSnapshots(productSnapshots) {
  const snapshots = productSnapshots?.length ? productSnapshots : [PRODUCT_38_STOCK_ONLY_ITEM];
  const items = snapshots.map((snapshot) => buildListingDryRunJobFromSnapshot(snapshot));
  return {
    version: 'batch_listing_operator_dry_run_job_v1',
    mode: 'dry_run',
    total: items.length,
    completed: 0,
    blocked: 0,
    ready_for_stock_only: items.filter((item) => item.status === 'READY_FOR_STOCK_ONLY').length,
    items,
    logs: [
      '[dry-run] 开始只读试运行。',
      ...items.flatMap((item) => item.logs),
      '[dry-run] 批量写操作未启用；未调用 Ozon 写接口。',
    ],
    safety: {
      ozon_api_called: false,
      db_write: false,
      provider_called: false,
      image_generation_called: false,
      stock_write: false,
      payload_sent: false,
    },
  };
}

function renderListingDryRunLogs(job) {
  const log = document.getElementById('listing-run-log');
  if (!log) return;
  const lines = Array.isArray(job?.logs) ? job.logs : [];
  log.textContent = lines.join('\n');
  log.scrollTop = log.scrollHeight;
}

async function listingRunSingle(index) {
  const item = listingOperatorItems[index];
  const log = document.getElementById('listing-run-log');

  if (!item?.productId) {
    const errorMsg = '错误：当前商品缺少 product_id，无法调用 C3 dry-run command endpoint。';
    if (log) log.textContent = errorMsg;
    appendListingRunLog(errorMsg);
    return;
  }

  // C4: Wire to C3 dry-run command endpoint
  if (log) log.textContent = `正在调用 C3 dry-run command endpoint: /api/listing-preflight/one-click/dry-run/${item.productId}...`;

  try {
    const response = await fetch(`/api/listing-preflight/one-click/dry-run/${item.productId}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
    });

    const data = await response.json();

    if (!response.ok) {
      const detail = data.detail?.message || data.detail?.error || data.detail || 'C3 dry-run command 失败';
      throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    }

    // Transform C3 response to logs format for rendering
    const logs = [];
    logs.push(`[C3-dry-run] 商品 ID: ${item.productId}`);
    logs.push(`[C3-dry-run] mode: ${data.mode}, execution_allowed: ${data.execution_allowed}, ozon_api_allowed: ${data.ozon_api_allowed}, real_write_allowed: ${data.real_write_allowed}`);

    // Safety flags
    const safety = data.safety || {};
    logs.push(`[safety] read_only=${safety.read_only}, no_ozon_api_call=${safety.no_ozon_api_call}, no_stock_write=${safety.no_stock_write}, no_price_write=${safety.no_price_write}`);

    // would_* flags (always false in dry-run)
    logs.push(`[would_flags] would_publish=${data.would_publish}, would_update_price=${data.would_update_price}, would_update_stock=${data.would_update_stock}, would_import_images=${data.would_import_images}`);

    // ready_actions summary
    const readyActions = data.ready_actions || [];
    if (readyActions.length > 0) {
      logs.push(`[ready_actions] ${readyActions.join(', ')}`);
    } else {
      logs.push(`[ready_actions] 无 READY 动作`);
    }

    // Preflight summary
    const preflightSummary = data.preflight_summary || {};
    logs.push(`[preflight] score=${preflightSummary.score}, quality_level=${preflightSummary.quality_level}, blockers=${preflightSummary.blockers?.length || 0}`);

    logs.push(`[C3-dry-run] C3 dry-run command 完成，未调用 Ozon API，未写 DB`);

    renderListingDryRunLogs({ logs });
    appendListingRunLog(`[C3-dry-run] 商品 ${item.productId} C3 dry-run command 成功`);

    // C4: Render C3 dry-run results (includes C1 action plan + C2 executor dry-run)
    renderOneClickListingDryRunResult(data, index);
  } catch (error) {
    const errorMsg = `C3 dry-run command 失败：${error.message}`;
    if (log) log.textContent = errorMsg;
    appendListingRunLog(errorMsg);
  }
}

function renderOneClickListingDryRunResult(data, index) {
  const panel = document.getElementById('one-click-listing-action-plan-panel');
  if (!panel) {
    console.info('one-click-listing-action-plan-panel not found; skipping C3 dry-run result render');
    return;
  }

  // C4: Render full C3 dry-run result (action plan + executor dry-run + final decision)
  const actionPlan = data?.one_click_listing_action_plan;
  const executorDryRun = data?.one_click_guarded_executor_dry_run;
  const productIdentity = data?.product_identity || {};

  if (!actionPlan && !executorDryRun) {
    panel.innerHTML = '<div class="operator-empty">C3 dry-run 结果暂不可用</div>';
    return;
  }

  const lines = [];

  // Title and subtitle
  lines.push('<div class="operator-panel-head" style="border-bottom: 1px solid var(--glass-border); padding-bottom: 10px;">');
  lines.push('<div>');
  lines.push(`<div class="operator-panel-title">一键上架 Dry-Run Command 结果</div>`);
  lines.push(`<div class="operator-panel-subtitle">C3 endpoint: 只读试运行，不会执行真实 Ozon 操作</div>`);
  lines.push('</div>');
  lines.push(`<span class="operator-status blocked">dry_run（只读试运行）</span>`);
  lines.push('</div>');

  // Mode and top-level safety flags
  lines.push(`<div class="operator-issue" style="padding-top: 10px;"><strong>mode：</strong>${escapeHtml(data.mode || 'dry_run')}</div>`);
  lines.push(`<div class="operator-issue"><strong>顶层执行开关：</strong>execution_allowed=${data.execution_allowed}, ozon_api_allowed=${data.ozon_api_allowed}, real_write_allowed=${data.real_write_allowed}</div>`);
  lines.push(`<div class="operator-issue"><strong>would_* flags：</strong>would_publish=${data.would_publish}, would_update_price=${data.would_update_price}, would_update_stock=${data.would_update_stock}, would_import_images=${data.would_import_images}</div>`);

  // Product identity
  lines.push(`<div class="operator-issue"><strong>商品身份：</strong>product_id=${escapeHtml(productIdentity.product_id || 'N/A')}, offer_id=${escapeHtml(productIdentity.offer_id || 'N/A')}, ozon_product_id=${escapeHtml(productIdentity.ozon_product_id || 'N/A')}, sku=${escapeHtml(productIdentity.sku || 'N/A')}</div>`);

  // ready_actions summary
  const readyActions = data.ready_actions || [];
  lines.push(`<div class="operator-issue"><strong>ready_actions：</strong>${readyActions.length > 0 ? readyActions.join(', ') : '无'}</div>`);

  // Safety flags from C3
  const safety = data.safety || {};
  lines.push(`<div class="operator-issue"><strong>safety flags：</strong>read_only=${safety.read_only}, no_ozon_api_call=${safety.no_ozon_api_call}, no_stock_write=${safety.no_stock_write}, no_price_write=${safety.no_price_write}, no_image_import=${safety.no_image_import}, no_publish=${safety.no_publish}, no_warehouse_write=${safety.no_warehouse_write}</div>`);

  // Preflight summary
  const preflightSummary = data.preflight_summary || {};
  lines.push(`<div class="operator-issue"><strong>preflight_summary：</strong>score=${preflightSummary.score}, quality_level=${preflightSummary.quality_level}, blockers=${preflightSummary.blockers?.length || 0}</div>`);

  // C1 Action Plan section
  if (actionPlan) {
    const apVersion = actionPlan.version || 'unknown';
    const apFinalDecision = actionPlan.final_decision || 'UNKNOWN';
    const apSummary = actionPlan.summary || {};
    const apActions = actionPlan.actions || [];

    lines.push('<div style="padding-top: 12px; border-top: 1px solid var(--glass-border);">');
    lines.push(`<div><strong>C1 动作计划 / Action Plan</strong></div>`);
    lines.push(`<div class="operator-issue" style="padding-top: 8px;"><strong>version：</strong>${escapeHtml(apVersion)}</div>`);

    const apDecisionClass = {
      'READY_FOR_GUARDED_EXECUTOR': 'ready',
      'PARTIAL_READY': 'stock-only',
      'BLOCKED': 'blocked',
    }[apFinalDecision] || 'waiting';
    lines.push(`<div class="operator-issue"><strong>final_decision：</strong><span class="operator-status ${apDecisionClass}">${escapeHtml(apFinalDecision)}</span></div>`);
    lines.push(`<div class="operator-issue"><strong>摘要：</strong>READY=${apSummary.ready_count || 0}, NO_OP=${apSummary.noop_count || 0}, BLOCKED=${apSummary.blocked_count || 0}, total=${apSummary.total || 5}</div>`);
    lines.push('</div>');
  }

  // C2 Executor Dry-Run section
  if (executorDryRun) {
    const edrVersion = executorDryRun.version || 'unknown';
    const edrSteps = executorDryRun.steps || [];
    const edrSummary = executorDryRun.summary || {};

    lines.push('<div style="padding-top: 12px; border-top: 1px solid var(--glass-border);">');
    lines.push(`<div><strong>C2 Executor Dry-Run</strong></div>`);
    lines.push(`<div class="operator-issue" style="padding-top: 8px;"><strong>version：</strong>${escapeHtml(edrVersion)}</div>`);
    lines.push(`<div class="operator-issue"><strong>摘要：</strong>skipped_no_op=${edrSummary.skipped_no_op_count || 0}, dry_run_ready=${edrSummary.dry_run_ready_count || 0}, blocked=${edrSummary.blocked_count || 0}, total=${edrSummary.total || 5}</div>`);

    // Steps in fixed order
    lines.push('<div style="padding-top: 8px;"><strong>执行器步骤：</strong></div>');
    lines.push('<div class="operator-products" style="padding-top: 8px;">');

    edrSteps.forEach((step, i) => {
      const actionName = step.action || `ACTION-${i + 1}`;
      const planStatus = step.plan_status || 'UNKNOWN';
      const executorStatus = step.executor_status || 'UNKNOWN';
      const reason = step.reason || 'N/A';
      const attempted = step.attempted;
      const executed = step.executed;

      const executorStatusClass = {
        'SKIPPED_NO_OP': 'done',
        'DRY_RUN_READY_NOT_EXECUTED': 'ready',
        'BLOCKED': 'blocked',
      }[executorStatus] || 'waiting';

      let statusDescription = '';
      if (executorStatus === 'SKIPPED_NO_OP') {
        statusDescription = '已完成，已跳过（NO_OP）';
      } else if (executorStatus === 'DRY_RUN_READY_NOT_EXECUTED') {
        statusDescription = '条件满足，dry-run 试运行未执行';
      } else if (executorStatus === 'BLOCKED') {
        statusDescription = '条件不满足，自动阻断';
      } else {
        statusDescription = '状态未知';
      }

      lines.push(`<article class="operator-card">`);
      lines.push(`<div class="operator-card-main">`);
      lines.push(`<div><div class="operator-name">${escapeHtml(actionName)}</div></div>`);
      lines.push(`<span class="operator-status ${executorStatusClass}">${escapeHtml(executorStatus)}</span>`);
      lines.push('</div>');
      lines.push(`<div class="operator-issue"><strong>plan_status：</strong>${escapeHtml(planStatus)}</div>`);
      lines.push(`<div class="operator-issue"><strong>executor_status：</strong>${escapeHtml(statusDescription)}</div>`);
      lines.push(`<div class="operator-issue"><strong>原因码：</strong>${escapeHtml(reason)}</div>`);
      lines.push(`<div class="operator-issue"><strong>执行标记：</strong>attempted=${attempted}, executed=${executed}</div>`);
      lines.push(`<div class="operator-issue"><strong>执行开关：</strong>execution_allowed=${step.execution_allowed}, ozon_api_allowed=${step.ozon_api_allowed}, real_write_allowed=${step.real_write_allowed}</div>`);
      lines.push('</article>');
    });

    lines.push('</div>');
    lines.push('</div>');
  }

  // Safety note
  lines.push(`<div class="operator-issue" style="padding-top: 12px; border-top: 1px solid var(--glass-border);"><strong>安全说明：</strong>所有 execution_allowed / ozon_api_allowed / real_write_allowed 均为 false，所有 would_* flags 均为 false。不会执行真实 Ozon 操作。</div>`);

  panel.innerHTML = lines.join('');
}

function renderOneClickListingActionPlan(data, index) {
  const panel = document.getElementById('one-click-listing-action-plan-panel');
  if (!panel) {
    console.info('one-click-listing-action-plan-panel not found; skipping action plan render');
    return;
  }

  const plan = data?.one_click_listing_action_plan;
  if (!plan) {
    panel.innerHTML = '<div class="operator-empty">自动上架动作计划暂不可用</div>';
    return;
  }

  const version = plan.version || 'unknown';
  const finalDecision = plan.final_decision || 'UNKNOWN';
  const summary = plan.summary || {};
  const actions = plan.actions || [];

  const lines = [];

  // Title and subtitle
  lines.push('<div class="operator-panel-head" style="border-bottom: 1px solid var(--glass-border); padding-bottom: 10px;">');
  lines.push('<div>');
  lines.push(`<div class="operator-panel-title">一键上架动作计划 / One-Click Listing Action Plan</div>`);
  lines.push(`<div class="operator-panel-subtitle">只读计划，不会执行真实 Ozon 操作</div>`);
  lines.push('</div>');
  lines.push(`<span class="operator-status blocked">record-only（仅记录）</span>`);
  lines.push('</div>');

  // Version
  lines.push(`<div class="operator-issue" style="padding-top: 10px;"><strong>version：</strong>${escapeHtml(version)}</div>`);

  // Final decision
  const decisionClass = {
    'READY_FOR_GUARDED_EXECUTOR': 'ready',
    'PARTIAL_READY': 'stock-only',
    'BLOCKED': 'blocked',
  }[finalDecision] || 'waiting';
  lines.push(`<div class="operator-issue"><strong>final_decision：</strong><span class="operator-status ${decisionClass}">${escapeHtml(finalDecision)}</span></div>`);

  // Summary
  lines.push(`<div class="operator-issue"><strong>摘要：</strong>READY=${summary.ready_count || 0}, NO_OP=${summary.noop_count || 0}, BLOCKED=${summary.blocked_count || 0}, total=${summary.total || 5}</div>`);

  // Execution flags (all must be false)
  lines.push(`<div class="operator-issue"><strong>执行开关（只读）：</strong>execution_allowed=${plan.execution_allowed}, ozon_api_allowed=${plan.ozon_api_allowed}, real_write_allowed=${plan.real_write_allowed}</div>`);

  // Product identity
  const productIdentity = plan.product_identity || {};
  lines.push(`<div class="operator-issue"><strong>商品身份：</strong>product_id=${escapeHtml(productIdentity.product_id || 'N/A')}, offer_id=${escapeHtml(productIdentity.offer_id || 'N/A')}, ozon_product_id=${escapeHtml(productIdentity.ozon_product_id || 'N/A')}, sku=${escapeHtml(productIdentity.sku || 'N/A')}</div>`);

  // Action list
  lines.push('<div style="padding-top: 12px;"><strong>动作列表：</strong></div>');
  lines.push('<div class="operator-products" style="padding-top: 8px;">');

  actions.forEach((action, i) => {
    const actionName = action.action || `ACTION-${i + 1}`;
    const status = action.status || 'UNKNOWN';
    const reason = action.reason || 'N/A';

    const statusClass = {
      'READY': 'ready',
      'NO_OP': 'done',
      'BLOCKED': 'blocked',
    }[status] || 'waiting';

    // Build status description for readability
    let statusDescription = '';
    if (status === 'NO_OP') {
      statusDescription = '已完成，自动跳过';
    } else if (status === 'READY') {
      statusDescription = '条件满足，未来可执行';
    } else if (status === 'BLOCKED') {
      statusDescription = '条件不满足，自动阻断';
    } else {
      statusDescription = '状态未知';
    }

    lines.push(`<article class="operator-card">`);
    lines.push(`<div class="operator-card-main">`);
    lines.push(`<div><div class="operator-name">${escapeHtml(actionName)}</div></div>`);
    lines.push(`<span class="operator-status ${statusClass}">${escapeHtml(status)}</span>`);
    lines.push('</div>');
    lines.push(`<div class="operator-issue"><strong>状态：</strong>${escapeHtml(statusDescription)}</div>`);
    lines.push(`<div class="operator-issue"><strong>原因码：</strong>${escapeHtml(reason)}</div>`);
    lines.push(`<div class="operator-issue"><strong>执行开关：</strong>execution_allowed=${action.execution_allowed}, ozon_api_allowed=${action.ozon_api_allowed}, real_write_allowed=${action.real_write_allowed}</div>`);
    lines.push('</article>');
  });

  lines.push('</div>');

  // Safety note
  lines.push(`<div class="operator-issue" style="padding-top: 12px;"><strong>安全说明：</strong>所有 execution_allowed / ozon_api_allowed / real_write_allowed 均为 false，不会执行真实 Ozon 操作。</div>`);

  panel.innerHTML = lines.join('');
}

async function executeProduct38StockPublish(index) {
  const item = listingOperatorItems[index] || { raw: PRODUCT_38_STOCK_ONLY_ITEM };
  const resultEl = document.getElementById(`product-38-stock-publish-result-${index}`);
  const input = document.getElementById(`product-38-warehouse-id-${index}`);
  const button = document.querySelector(`[data-action="execute-product-38-stock-publish"][onclick="executeProduct38StockPublish(${index})"]`);
  const warehouseId = Number(input?.value || 0);

  if (!resultEl) return;
  if (String(item.productId) !== '38' || item.offerId !== 'PLATFORM-38') {
    resultEl.textContent = '已拒绝：这个真实发布按钮只允许 Product 38 / PLATFORM-38。';
    return;
  }
  if (!Number.isInteger(warehouseId) || warehouseId <= 0) {
    resultEl.textContent = '请先填写有效的 warehouse_id（正整数）。';
    return;
  }

  resultEl.textContent = '正在执行真实库存上线：只补 Product 38 stock=1，不批量、不改价、不重建商品卡、不重新导图。';
  if (button) button.disabled = true;

  try {
    const response = await fetch('/api/listing-preflight/product-38/execute-stock-publish', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        product_id: 38,
        offer_id: 'PLATFORM-38',
        warehouse_id: warehouseId,
      }),
    });
    const data = await response.json();
    if (!response.ok) {
      const detail = data.detail?.message || data.detail?.error || data.detail || '真实库存上线失败';
      throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    }
    resultEl.textContent = `${data.message || 'Product 38 已完成库存上线'}；warehouse_id=${data.warehouse_id}；stock=${data.stock}；改价=${data.price_changed ? '是' : '否'}；重建商品卡=${data.product_recreated ? '是' : '否'}；重新导图=${data.images_reimported ? '是' : '否'}。`;
    appendListingRunLog(`[real-stock-publish] Product 38 SUCCESS warehouse_id=${data.warehouse_id} stock=${data.stock}`);
  } catch (error) {
    resultEl.textContent = `真实库存上线失败：${error.message}`;
    appendListingRunLog(`[real-stock-publish] Product 38 FAILED ${error.message}`);
  } finally {
    if (button) button.disabled = false;
  }
}

function listingRunBatch() {
  const job = buildBatchListingDryRunJobFromSnapshots(listingOperatorItems.map((item) => item.raw || {}));
  renderListingDryRunLogs(job);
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
    <article class="operator-card">
      <div class="operator-card-main">
        <div>
          <div class="operator-name">采集审核预览</div>
          <div class="operator-id">collector_review_view_model_v1 / read-only（只读）</div>
        </div>
        <span class="operator-status ready">可读</span>
      </div>
      <div class="operator-issue">标题、图片证据、规格、价格和缺字段请在详情中核对；没有数据时不会静默隐藏。</div>
      <details class="collector-review-technical-details">
        <summary>查看采集审核详情</summary>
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
    </article>
  `;
}

async function fetchRealTestOperatorAcceptanceExportPreview() {
  const panel = document.getElementById('real-test-operator-acceptance-export-panel');
  if (!panel) {
    console.info('real-test-operator-acceptance-export-panel not found; skipping read-only acceptance export render');
    return;
  }

  panel.innerHTML = '<div class="operator-empty">正在加载导出预览</div>';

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
    panel.innerHTML = `<div class="operator-empty">导出预览暂不可用：${escapeHtml(error.message)}</div>`;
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

  panel.innerHTML = `
    <div class="operator-products">
      <article class="operator-card">
        <div class="operator-card-main">
          <div>
            <div class="operator-name">导出预览 / Export Preview</div>
            <div class="operator-id">version: ${escapeHtml(viewModel?.version || '')}</div>
            <div class="operator-id">mode: ${escapeHtml(viewModel?.mode || '')}</div>
          </div>
          <span class="operator-status blocked">record-only（仅记录）</span>
        </div>
        <div class="operator-issue"><strong>final_decision：</strong>${escapeHtml(finalDecision.status || '')}</div>
        <div class="operator-issue"><strong>real_test_authorization_allowed：</strong>${escapeHtml(finalDecision.real_test_authorization_allowed)}</div>
        <div class="operator-issue"><strong>product_id：</strong>${escapeHtml(summary.product_id || 'Product 38 以队列卡为准')}</div>
        <div class="operator-issue"><strong>安全说明：</strong>不会发布、不会改价、不会改库存、不会调用 Ozon API（Ozon 接口）。</div>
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
        <div class="operator-name">只读安全标记 / safety flags</div>
        <div class="operator-issue">execution_allowed=${escapeHtml(viewModel?.execution_allowed)}</div>
        <div class="operator-issue">ozon_api_allowed=${escapeHtml(viewModel?.ozon_api_allowed)}</div>
        <div class="operator-issue">would_publish=${escapeHtml(viewModel?.would_publish)}</div>
        <div class="operator-issue">would_import_images=${escapeHtml(viewModel?.would_import_images)}</div>
        <div class="operator-issue">would_update_price=${escapeHtml(viewModel?.would_update_price)}</div>
        <div class="operator-issue">would_update_stock=${escapeHtml(viewModel?.would_update_stock)}</div>
      </article>
      <article class="operator-card">
        <div class="operator-name">导出清单 / export_manifest</div>
        <div class="operator-issue">record_only=${escapeHtml(manifest.record_only)}</div>
        <div class="operator-issue">files_created=${escapeHtml(JSON.stringify(manifest.files_created || []))}</div>
        <div class="operator-issue">files_would_be_created=${escapeHtml(JSON.stringify(manifest.files_would_be_created || []))}</div>
      </article>
    </div>
  `;
}

async function loadCandidateRepairPlan() {
  return null;
}

async function runGuardedRealTestOperatorPackage(index) {
  const item = listingOperatorItems[index];
  const resultEl = document.getElementById(`guarded-real-test-operator-package-result-${index}`);
  const log = document.getElementById('listing-run-log');

  if (!item?.productId) {
    const errorMsg = '错误：当前商品缺少 product_id，无法调用 guarded real-test operator package endpoint。';
    if (resultEl) {
      resultEl.style.display = 'block';
      resultEl.textContent = errorMsg;
    }
    appendListingRunLog(errorMsg);
    return;
  }

  if (resultEl) {
    resultEl.style.display = 'block';
    resultEl.textContent = '正在调用 guarded real-test operator package endpoint...';
  }

  appendListingRunLog(`[guarded-operator-package] 正在请求商品 ${item.productId} 的总控包预览...`);

  try {
    const response = await fetch(`/api/listing-preflight/from-collected/${item.productId}/guarded-real-test-operator-package`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ requested_action: 'FULL_REAL_TEST' }),
    });

    const data = await response.json();

    if (!response.ok) {
      const detail = data.detail?.message || data.detail?.error || data.detail || 'guarded real-test operator package 失败';
      throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    }

    // Extract operator package from response
    const pkg = data.guarded_real_test_operator_package || data;

    // Render the operator package result
    const lines = [];
    lines.push(`<strong>总控包预览结果（只读）：</strong>`);
    lines.push(`模式: ${escapeHtml(pkg.mode)} | 版本: ${escapeHtml(pkg.version)}`);
    lines.push(`package_status: ${escapeHtml(pkg.package_status)}`);

    // Final decision
    const finalDecision = pkg.final_decision || {};
    lines.push(`<hr><strong>最终判定：</strong>`);
    lines.push(`decision: ${escapeHtml(finalDecision.decision || 'N/A')}`);
    lines.push(`execution_allowed: ${finalDecision.execution_allowed} | ozon_api_allowed: ${finalDecision.ozon_api_allowed} | real_write_allowed: ${finalDecision.real_write_allowed}`);
    lines.push(`原因: ${escapeHtml(finalDecision.reason || 'N/A')}`);

    // Product identity
    const productIdentity = pkg.product_identity || {};
    lines.push(`<hr><strong>商品身份：</strong>`);
    lines.push(`product_id: ${escapeHtml(productIdentity.product_id || 'N/A')} | offer_id: ${escapeHtml(productIdentity.offer_id || 'N/A')}`);
    lines.push(`ozon_product_id: ${escapeHtml(productIdentity.ozon_product_id || 'N/A')} | sku: ${escapeHtml(productIdentity.sku || 'N/A')}`);
    lines.push(`real_state_status: ${escapeHtml(productIdentity.real_state_status || 'N/A')}`);

    // Summary
    const summary = pkg.summary || {};
    lines.push(`<hr><strong>汇总状态：</strong>`);
    lines.push(`质量状态: ${escapeHtml(summary.quality_status || 'N/A')} | 图片状态: ${escapeHtml(summary.image_status || 'N/A')}`);
    lines.push(`图片门控: ${escapeHtml(summary.image_gate_status || 'N/A')} | 商品卡发布: ${escapeHtml(summary.card_publish_status || 'N/A')}`);
    lines.push(`可售发布: ${escapeHtml(summary.sellable_release_status || 'N/A')} | 真实状态: ${escapeHtml(summary.real_state_status || 'N/A')}`);
    lines.push(`NoOp计划: ${escapeHtml(summary.noop_plan_status || 'N/A')} | 执行准备: ${escapeHtml(summary.real_execution_readiness_status || 'N/A')}`);

    // Operator view
    const operatorView = pkg.operator_view || {};
    lines.push(`<hr><strong>运营视图：</strong>`);
    lines.push(`next_allowed_system_action: ${escapeHtml(operatorView.next_allowed_system_action || 'N/A')}`);
    if (operatorView.what_is_ready && operatorView.what_is_ready.length > 0) {
      lines.push(`<strong>已就绪：</strong>${operatorView.what_is_ready.map(r => escapeHtml(r)).join('、')}`);
    } else {
      lines.push(`<strong>已就绪：</strong>无`);
    }
    if (operatorView.what_is_blocked && operatorView.what_is_blocked.length > 0) {
      lines.push(`<strong>被阻断：</strong>${operatorView.what_is_blocked.map(b => escapeHtml(b)).join('、')}`);
    } else {
      lines.push(`<strong>被阻断：</strong>无`);
    }
    if (operatorView.next_forbidden_actions && operatorView.next_forbidden_actions.length > 0) {
      lines.push(`<strong>禁止操作：</strong>${operatorView.next_forbidden_actions.map(a => escapeHtml(a)).join('、')}`);
    }

    // Blockers
    if (pkg.blockers && pkg.blockers.length > 0) {
      lines.push(`<hr><strong>阻断问题：</strong>${pkg.blockers.map(b => escapeHtml(b)).join('、')}`);
    } else {
      lines.push(`<hr><strong>阻断问题：</strong>无`);
    }

    // Warnings
    if (pkg.warnings && pkg.warnings.length > 0) {
      lines.push(`<strong>警告：</strong>${pkg.warnings.map(w => escapeHtml(w)).join('、')}`);
    }

    // Safety flags
    const safety = pkg.safety || {};
    lines.push(`<hr><strong>安全标记（只读）：</strong>`);
    lines.push(`read_only: ${safety.read_only} | execution_allowed: ${safety.execution_allowed} | ozon_api_allowed: ${safety.ozon_api_allowed}`);
    lines.push(`real_write_allowed: ${safety.real_write_allowed} | db_write_allowed: ${safety.db_write_allowed} | network_calls_allowed: ${safety.network_calls_allowed}`);
    lines.push(`provider_calls_allowed: ${safety.provider_calls_allowed} | secret_read_allowed: ${safety.secret_read_allowed} | browser_profile_read_allowed: ${safety.browser_profile_read_allowed}`);
    lines.push(`would_call_ozon: ${safety.would_call_ozon} | would_create_card: ${safety.would_create_card} | would_publish: ${safety.would_publish}`);
    lines.push(`would_update_stock: ${safety.would_update_stock} | would_update_price: ${safety.would_update_price} | would_import_images: ${safety.would_import_images}`);

    lines.push(`<hr><strong>安全说明：</strong>不会调用 Ozon，不会写 DB，不会更新库存/价格/图片/商品卡。`);

    if (resultEl) {
      resultEl.innerHTML = lines.join('<br>');
    }

    appendListingRunLog(`[guarded-operator-package] 商品 ${item.productId} 总控包预览完成：package_status=${pkg.package_status}, execution_allowed=${finalDecision.execution_allowed}`);
  } catch (error) {
    const errorMsg = `总控包预览失败：${error.message}`;
    if (resultEl) {
      resultEl.style.display = 'block';
      resultEl.textContent = errorMsg;
    }
    appendListingRunLog(`[guarded-operator-package] 商品 ${item.productId} 失败：${error.message}`);
  }
}

async function runGuardedRealTestNoopPlan(index) {
  const item = listingOperatorItems[index];
  const resultEl = document.getElementById(`guarded-real-test-noop-plan-result-${index}`);
  const log = document.getElementById('listing-run-log');

  if (!item?.productId) {
    const errorMsg = '错误：当前商品缺少 product_id，无法调用 guarded real-test no-op plan endpoint。';
    if (resultEl) {
      resultEl.style.display = 'block';
      resultEl.textContent = errorMsg;
    }
    appendListingRunLog(errorMsg);
    return;
  }

  if (resultEl) {
    resultEl.style.display = 'block';
    resultEl.textContent = '正在调用 guarded real-test no-op plan endpoint...';
  }

  appendListingRunLog(`[guarded-noop-plan] 正在请求商品 ${item.productId} 的真实测试预演...`);

  try {
    const response = await fetch(`/api/listing-preflight/from-collected/${item.productId}/guarded-real-test-noop-plan`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ requested_action: 'FULL_REAL_TEST' }),
    });

    const data = await response.json();

    if (!response.ok) {
      const detail = data.detail?.message || data.detail?.error || data.detail || 'guarded real-test no-op plan 失败';
      throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    }

    // Render the no-op plan result
    const lines = [];
    lines.push(`<strong>真实测试预演结果（只读）：</strong>`);
    lines.push(`模式: ${escapeHtml(data.mode)} | 请求动作: ${escapeHtml(data.requested_action)}`);
    lines.push(`最终判定: ${escapeHtml(data.final_decision)}`);
    lines.push(`execution_allowed: ${data.execution_allowed} | ozon_api_allowed: ${data.ozon_api_allowed}`);
    lines.push(`would_call_ozon: ${data.would_call_ozon}`);
    lines.push(`would_create_card: ${data.would_create_card} | would_publish: ${data.would_publish}`);
    lines.push(`would_update_stock: ${data.would_update_stock} | would_update_price: ${data.would_update_price}`);
    lines.push(`would_import_images: ${data.would_import_images}`);

    if (data.blockers && data.blockers.length > 0) {
      lines.push(`<strong>阻断问题：</strong>${data.blockers.map(b => escapeHtml(b)).join('、')}`);
    } else {
      lines.push(`<strong>阻断问题：</strong>无`);
    }

    if (data.reasons && data.reasons.length > 0) {
      lines.push(`<strong>原因：</strong>${data.reasons.map(r => escapeHtml(r)).join('、')}`);
    }

    lines.push(`<strong>安全说明：</strong>不会调用 Ozon，不会写 DB，不会更新库存/价格/图片/商品卡。`);

    // B17: Render real_execution_readiness section
    const readiness = data.real_execution_readiness || {};
    lines.push(`<hr><strong>真实执行准备状态（只读）：</strong>`);
    lines.push(`readiness_status: ${escapeHtml(readiness.readiness_status || 'N/A')}`);
    lines.push(`execution_allowed: ${readiness.execution_allowed} | ozon_api_allowed: ${readiness.ozon_api_allowed} | real_write_allowed: ${readiness.real_write_allowed}`);
    lines.push(`create_card_ready: ${readiness.create_card_ready} | publish_card_ready: ${readiness.publish_card_ready} | sellable_release_ready: ${readiness.sellable_release_ready}`);
    lines.push(`stock_update_ready: ${readiness.stock_update_ready} | price_update_ready: ${readiness.price_update_ready} | image_import_ready: ${readiness.image_import_ready}`);
    lines.push(`would_call_ozon: ${readiness.would_call_ozon} | would_create_card: ${readiness.would_create_card} | would_publish: ${readiness.would_publish}`);
    lines.push(`would_update_stock: ${readiness.would_update_stock} | would_update_price: ${readiness.would_update_price} | would_import_images: ${readiness.would_import_images}`);

    if (readiness.blockers && readiness.blockers.length > 0) {
      lines.push(`<strong>准备阻断：</strong>${readiness.blockers.map(b => escapeHtml(b)).join('、')}`);
    } else {
      lines.push(`<strong>准备阻断：</strong>无`);
    }

    lines.push(`<strong>备注：</strong>当前不具备真实执行条件，真实写入未放行。`);

    if (resultEl) {
      resultEl.innerHTML = lines.join('<br>');
    }

    appendListingRunLog(`[guarded-noop-plan] 商品 ${item.productId} 真实测试预演完成：execution_allowed=${data.execution_allowed}, ozon_api_allowed=${data.ozon_api_allowed}`);
  } catch (error) {
    const errorMsg = `真实测试预演失败：${error.message}`;
    if (resultEl) {
      resultEl.style.display = 'block';
      resultEl.textContent = errorMsg;
    }
    appendListingRunLog(`[guarded-noop-plan] 商品 ${item.productId} 失败：${error.message}`);
  }
}
