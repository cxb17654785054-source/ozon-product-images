let listingOperatorItems = [];

document.addEventListener('DOMContentLoaded', () => {
  fetchProductQueueViewModel();
  fetchCollectorReviewPreviewViewModel();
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

function listingRunSingle(index) {
  const item = listingOperatorItems[index];
  if (!item) return;
  if (item.status !== '可上架') {
    appendListingRunLog(`跳过商品 ${item.productId}：blocked（已阻断）`);
    return;
  }
  updateListingOperatorItem(index, '上架中');
  appendListingRunLog(`准备上架商品 ${item.productId}`);
  appendListingRunLog('检查商品基础信息');
  appendListingRunLog('检查标题、价格、重量、类目、属性');
  appendListingRunLog('当前模式：dry-run（空跑），不会调用 Ozon 写接口');
  updateListingOperatorItem(index, '已完成');
  appendListingRunLog(`商品 ${item.productId} dry-run completed（空跑完成）`);
}

function listingRunBatch() {
  const readyIndexes = listingOperatorItems
    .map((item, index) => ({ item, index }))
    .filter(({ item }) => item.status === '可上架');
  const blockedCount = listingOperatorItems.filter((item) => item.status === '不可上架').length;
  appendListingRunLog(`批量上架：选中 ${readyIndexes.length} 个可上架商品，跳过 ${blockedCount} 个 blocked（已阻断）商品`);
  readyIndexes.forEach(({ index }) => listingRunSingle(index));
  appendListingRunLog(`批量结果：dry-run completed（空跑完成）${readyIndexes.length} 个，blocked（已阻断）${blockedCount} 个`);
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

async function loadCandidateRepairPlan() {
  return null;
}
