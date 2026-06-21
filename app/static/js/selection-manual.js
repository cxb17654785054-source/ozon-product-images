let products = [];
let selectedProduct = null;
let pipelineResult = null;
let preflightResult = null;
let imageEvidenceResult = null;
let imageEvidenceMax = 8;
let pipelineRunning = false;
let candidateQueue = null;
let candidateRepairPlan = null;
let lowReviewReplacementPlan = null;
let lowReviewRefillPackage = null;
let lowReviewCollectionBrief = null;
let categoryFamilyOperatorFillBrief = null;
let categoryFamilyApprovalWorkbookValidation = null;
let manualImageSelection = new Set();
let manualImageSelectionSavedAt = null;

document.addEventListener('DOMContentLoaded', () => {
  checkCDPStatus();
  loadCandidateQueue();
  fetchProductQueueViewModel();
  fetchCollectorReviewPreviewViewModel();
  refreshProducts();
});

function notify(message, type = 'info') {
  if (window.Toast && typeof window.Toast[type] === 'function') {
    window.Toast[type](message);
    return;
  }
  console.log(`[${type}] ${message}`);
}

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

function formatMoney(value, currency = 'RUB') {
  const num = Number(value || 0);
  if (!num) return '-';
  return `${num.toLocaleString('ru-RU', { maximumFractionDigits: 0 })} ${currency}`;
}

function proxyImage(url) {
  if (!url) return '';
  return (url.includes('alicdn.com') || url.includes('1688.com'))
    ? `/api/collection/image-proxy?url=${encodeURIComponent(url)}`
    : url;
}

function isMarketplaceRemoteImage(url) {
  return typeof url === 'string' && (url.includes('alicdn.com') || url.includes('1688.com'));
}

function isProduct38(productOrId) {
  const id = typeof productOrId === 'object' ? productOrId?.id : productOrId;
  return Number(id) === 38;
}

function imageAssetUrlFromLocalPath(localPath) {
  if (!localPath || typeof localPath !== 'string') return '';
  const normalized = localPath.replaceAll('\\', '/');
  const marker = 'data/collection_images/';
  const index = normalized.indexOf(marker);
  if (index === -1) return '';
  return `/image-assets/${normalized.slice(index + marker.length)}`;
}

function localImageUrl(item) {
  if (!item || typeof item === 'string') return '';
  if (item.local_url && item.local_url.startsWith('/image-assets/')) return item.local_url;
  return imageAssetUrlFromLocalPath(item.local_path);
}

function imageDisplayUrl(item) {
  const localUrl = localImageUrl(item);
  if (localUrl) return localUrl;
  const remoteUrl = typeof item === 'string' ? item : (item?.url || item?.source_url || '');
  return proxyImage(remoteUrl);
}

function product38LocalEvidenceImage() {
  if (!isProduct38(selectedProduct)) return '';
  const images = imageEvidenceResult?.selected_ai_images || [];
  for (const item of images) {
    const localUrl = localImageUrl(item);
    if (localUrl) return localUrl;
  }
  return '';
}

function safeProductListImage(product) {
  if (isProduct38(product)) {
    return product38LocalEvidenceImage();
  }
  if (isMarketplaceRemoteImage(product?.main_image)) return '';
  return proxyImage(product?.main_image);
}

function safeProductMainImage(product, fallbackUrl = '') {
  if (isProduct38(product)) {
    return product38LocalEvidenceImage();
  }
  const image = product?.main_image || fallbackUrl;
  if (isMarketplaceRemoteImage(image)) return '';
  return proxyImage(image);
}

function getImageEvidenceMax() {
  const input = document.getElementById('image-evidence-max');
  const value = Number(input?.value || 8);
  if (!Number.isFinite(value)) return imageEvidenceMax;
  imageEvidenceMax = Math.min(12, Math.max(1, Math.round(value)));
  return imageEvidenceMax;
}

function setStep(step) {
  document.querySelectorAll('.listing-step').forEach((el) => {
    const n = Number(el.dataset.step);
    el.classList.toggle('active', n === step);
    el.classList.toggle('done', n < step);
  });
}

function formatActionLabel(action) {
  const labels = {
    run_guarded_preflight: '可进入 guarded dry-run',
    collect_missing_evidence: '补齐缺失证据',
    collect_review_rating_evidence: '补齐评价量/评分证据',
    repair_content_keyword_alignment: '修复内容关键词对齐',
    repair_price_band: '修复价格带',
    reject_candidate: '拒绝候选',
  };
  return labels[action] || action || '-';
}

async function loadCandidateQueue() {
  const body = document.getElementById('candidate-queue-body');
  const subtitle = document.getElementById('candidate-queue-subtitle');
  if (!body) return;
  body.innerHTML = '<div class="listing-empty" style="padding:24px;">正在加载候选队列</div>';

  try {
    const response = await fetch('/api/listing-preflight/candidate-queue/latest');
    const data = await response.json();
    if (!response.ok || data.success === false) {
      const detail = data.detail?.message || data.detail || '候选队列加载失败';
      throw new Error(detail);
    }
    candidateQueue = data;
    if (subtitle) {
      subtitle.textContent = `来源 ${data.source_run || '-'} · ${data.read_only ? '只读' : '非只读'}`;
    }
    renderCandidateQueue(data);
    loadCandidateRepairPlan();
    loadLowReviewReplacementPlan();
  } catch (error) {
    body.innerHTML = `<div class="listing-empty" style="padding:24px;">候选队列不可用：${escapeHtml(error.message)}</div>`;
  }
}

async function fetchProductQueueViewModel() {
  const panel = document.getElementById('product-queue-view-model-panel');
  if (!panel) {
    console.info('product-queue-view-model-panel not found; skipping read-only queue render');
    return;
  }

  panel.innerHTML = '<div class="listing-empty" style="padding:24px;">正在加载只读候选商品队列</div>';

  try {
    const response = await fetch('/api/listing-preflight/candidate-queue/view-model/latest');
    const viewModel = await response.json();
    if (!response.ok) {
      const detail = viewModel.detail?.message || viewModel.detail || 'product queue view model unavailable';
      throw new Error(detail);
    }
    renderProductQueueViewModel(viewModel);
  } catch (error) {
    panel.innerHTML = `<div class="listing-empty" style="padding:24px;">只读队列暂不可用：${escapeHtml(error.message)}</div>`;
  }
}

function renderProductQueueViewModel(viewModel) {
  const panel = document.getElementById('product-queue-view-model-panel');
  if (!panel) {
    console.info('product-queue-view-model-panel not found; skipping read-only queue render');
    return;
  }

  const summary = viewModel?.summary || {};
  const items = Array.isArray(viewModel?.items) ? viewModel.items : [];
  const safetyFlags = viewModel?.safety_flags || {};
  const forbiddenActions = new Set([
    'publish_to_ozon',
    'update_stock',
    'update_price',
    ...(Array.isArray(safetyFlags.forbidden_actions) ? safetyFlags.forbidden_actions : []),
  ]);

  panel.innerHTML = `
    <div class="listing-section" style="margin:0;padding:0;border:0;">
      <div class="listing-meta">
        <span class="listing-chip">version=${escapeHtml(viewModel?.version || 'product_queue_view_model_v1')}</span>
        <span class="listing-chip ${viewModel?.read_only === true ? 'ok' : 'fail'}">read_only=${escapeHtml(viewModel?.read_only)}</span>
        <span class="listing-chip ${viewModel?.execution_allowed ? 'fail' : 'ok'}">execution_allowed=${escapeHtml(viewModel?.execution_allowed)}</span>
        <span class="listing-chip ${viewModel?.ozon_write_allowed ? 'fail' : 'ok'}">ozon_write_allowed=${escapeHtml(viewModel?.ozon_write_allowed)}</span>
        <span class="listing-chip ${viewModel?.db_write_allowed ? 'fail' : 'ok'}">db_write_allowed=${escapeHtml(viewModel?.db_write_allowed)}</span>
      </div>
      <div class="candidate-queue-summary" style="margin-top:12px;">
        <div class="listing-metric"><span>total</span><strong>${escapeHtml(summary.total || 0)}</strong></div>
        <div class="listing-metric"><span>blocked</span><strong>${escapeHtml(summary.blocked || 0)}</strong></div>
        <div class="listing-metric"><span>can_continue</span><strong>${escapeHtml(summary.can_continue || 0)}</strong></div>
        <div class="listing-metric"><span>needs_review</span><strong>${escapeHtml(summary.needs_review || 0)}</strong></div>
        <div class="listing-metric"><span>needs_authorization</span><strong>${escapeHtml(summary.needs_authorization || 0)}</strong></div>
      </div>
      <div class="listing-meta" style="margin-top:12px;">
        ${Array.from(forbiddenActions).map((action) => `<span class="listing-chip fail">forbidden_actions: ${escapeHtml(action)} 禁止</span>`).join('')}
      </div>
      <div class="candidate-queue-list" style="margin-top:12px;">
        ${items.length ? items.map((item) => `
          <div class="candidate-repair-item">
            <div class="candidate-repair-title">
              <strong>ID ${escapeHtml(item.product_id ?? '-')}</strong>
              <span>${escapeHtml(item.display_title || 'Untitled product')}</span>
            </div>
            <div class="listing-meta">
              <span class="listing-chip">stage=${escapeHtml(item.stage || '-')}</span>
              <span class="listing-chip">preflight_status=${escapeHtml(item.preflight_status || '-')}</span>
              <span class="listing-chip">image_status=${escapeHtml(item.image_status || '-')}</span>
              <span class="listing-chip">authorization_status=${escapeHtml(item.authorization_status || '-')}</span>
              <span class="listing-chip">blocker_count=${escapeHtml(item.blocker_count || 0)}</span>
              <span class="listing-chip">next_action=${escapeHtml(item.next_action || 'open_detail')}</span>
            </div>
          </div>
        `).join('') : '<div class="listing-empty" style="padding:24px;">当前暂无只读候选商品</div>'}
      </div>
    </div>
  `;
}

async function fetchCollectorReviewPreviewViewModel() {
  const panel = document.getElementById('collector-review-view-model-preview-panel');
  if (!panel) {
    console.info('collector-review-view-model-preview-panel not found; skipping read-only collector review render');
    return;
  }

  panel.innerHTML = '<div class="listing-empty" style="padding:24px;">正在加载采集审核预览</div>';

  try {
    const response = await fetch('/api/collection/collector-review/view-model/preview');
    const viewModel = await response.json();
    if (!response.ok) {
      const detail = viewModel.detail?.message || viewModel.detail || 'collector review view model unavailable';
      throw new Error(detail);
    }
    renderCollectorReviewPreviewViewModel(viewModel);
  } catch (error) {
    panel.innerHTML = `<div class="listing-empty" style="padding:24px;">采集审核预览暂不可用：${escapeHtml(error.message)}</div>`;
  }
}

function renderCollectorReviewPreviewViewModel(viewModel) {
  const panel = document.getElementById('collector-review-view-model-preview-panel');
  if (!panel) {
    console.info('collector-review-view-model-preview-panel not found; skipping read-only collector review render');
    return;
  }

  const renderReadonlyJson = (title, value) => `
    <div class="listing-section" style="margin:12px 0 0;padding-top:12px;">
      <h3>${escapeHtml(title)}</h3>
      <pre class="listing-code" style="margin-top:10px;white-space:pre-wrap;">${escapeHtml(JSON.stringify(value ?? {}, null, 2))}</pre>
    </div>
  `;
  const latestSourceContract = viewModel?.latest_source_contract || null;
  const sourceResolverPlan = viewModel?.source_resolver_plan || null;
  const sourceAllowlistContract = viewModel?.source_allowlist_contract || null;
  const sourceResolverDryRunDecision = viewModel?.source_resolver_dry_run_decision || null;
  const sourceContractCopy = {
    source_status: {
      NO_SOURCE_AVAILABLE: '最新采集数据源未接入',
    },
    fallback_mode: {
      PREVIEW_ONLY_OR_EMPTY: '仅预览 / 空状态兜底',
    },
    reason: {
      'latest source not connected yet': '最新采集数据源尚未接入，当前只展示预览数据',
    },
  };
  const sourceContractFieldLabels = {
    source_status: '数据源状态',
    fallback_mode: '兜底模式',
    reason: '原因',
    db_read_allowed: '允许读取 DB',
    artifact_read_allowed: '允许读取产物',
    data_dir_read_allowed: '允许读取 data 目录',
    pipeline_entry_allowed: '允许进入流水线',
    provider_calls_allowed: '允许调用供应商',
    ozon_write_allowed: '允许写入 Ozon',
  };
  const sourceContractFields = [
    'source_status',
    'fallback_mode',
    'reason',
    'db_read_allowed',
    'artifact_read_allowed',
    'data_dir_read_allowed',
    'pipeline_entry_allowed',
    'provider_calls_allowed',
    'ozon_write_allowed',
  ];
  const renderLatestSourceContract = () => {
    if (!latestSourceContract) {
      return `
        <div class="listing-section" style="margin:12px 0 0;padding-top:12px;">
          <h3>最新数据源契约</h3>
          <div class="listing-empty" style="padding:12px;">最新数据源契约暂不可用</div>
        </div>
      `;
    }
    const chips = sourceContractFields.map((field) => {
      const value = latestSourceContract[field];
      const allowedField = field.endsWith('_allowed');
      const chipClass = allowedField ? (value ? 'fail' : 'ok') : '';
      const readableValue = allowedField
        ? (value ? '允许' : '禁止')
        : (sourceContractCopy[field]?.[value] || value || '-');
      const rawValue = value === undefined || value === null ? '-' : value;
      return `
        <span class="listing-chip ${chipClass}">
          ${escapeHtml(sourceContractFieldLabels[field] || field)}：${escapeHtml(readableValue)}
          <small style="opacity:.72;">（${escapeHtml(field)}=${escapeHtml(rawValue)}）</small>
        </span>
      `;
    }).join('');
    const emptyStateNotice = latestSourceContract.source_status === 'NO_SOURCE_AVAILABLE' ? `
      <div class="listing-empty" style="margin-top:10px;padding:12px;">
        <strong>当前仅展示采集审核预览</strong>
        <div style="margin-top:6px;">最新采集数据源尚未接入</div>
        <div style="margin-top:6px;">不会读取数据库、data 目录或产物文件</div>
        <div style="margin-top:6px;">不会触发采集、流水线或 Ozon 写入</div>
      </div>
    ` : '';
    return `
      <div class="listing-section" style="margin:12px 0 0;padding-top:12px;">
        <h3>最新数据源契约</h3>
        ${emptyStateNotice}
        <div class="listing-meta" style="margin-top:10px;">${chips}</div>
      </div>
    `;
  };
  const sourceResolverCopy = {
    resolver_status: {
      PLANNED_ONLY: '解析器仅处于计划中',
    },
    next_allowed_step: {
      DEFINE_ALLOWLIST_ONLY: '下一步只能定义允许读取范围',
    },
    booleans: {
      source_resolution_allowed: {
        false: '当前不会解析真实数据源',
      },
      db_read_allowed: {
        false: '禁止读取数据库',
      },
      artifact_read_allowed: {
        false: '禁止读取产物文件',
      },
      data_dir_read_allowed: {
        false: '禁止读取 data 目录',
      },
    },
    source_kinds: {
      in_memory_preview: '内存预览数据',
      explicit_allowlisted_readonly_artifact: '显式允许的只读产物',
    },
  };
  const sourceResolverFieldLabels = {
    resolver_status: '解析器状态',
    next_allowed_step: '下一步',
    source_resolution_allowed: '真实数据源解析',
    db_read_allowed: '数据库读取',
    artifact_read_allowed: '产物文件读取',
    data_dir_read_allowed: 'data 目录读取',
    planned_source_kinds: '计划数据源类型',
    forbidden_sources: '禁止数据源',
  };
  const sourceResolverFields = [
    'resolver_status',
    'next_allowed_step',
    'source_resolution_allowed',
    'db_read_allowed',
    'artifact_read_allowed',
    'data_dir_read_allowed',
    'planned_source_kinds',
    'forbidden_sources',
  ];
  const renderSourceResolverPlan = () => {
    if (!sourceResolverPlan) {
      return `
        <div class="listing-section" style="margin:12px 0 0;padding-top:12px;">
          <h3>数据源解析器方案</h3>
          <div class="listing-empty" style="padding:12px;">数据源解析器方案暂不可用</div>
        </div>
      `;
    }
    const formatResolverValue = (field, value) => {
      if (field === 'planned_source_kinds' && Array.isArray(value)) {
        return value.map((item) => sourceResolverCopy.source_kinds[item] || item).join(' / ') || '-';
      }
      if (field === 'forbidden_sources' && Array.isArray(value)) {
        return value.join(' / ') || '-';
      }
      if (typeof value === 'boolean') {
        return sourceResolverCopy.booleans[field]?.[String(value)] || (value ? '允许' : '禁止');
      }
      return sourceResolverCopy[field]?.[value] || value || '-';
    };
    const chips = sourceResolverFields.map((field) => {
      const value = sourceResolverPlan[field];
      const allowedField = field.endsWith('_allowed');
      const chipClass = allowedField ? (value ? 'fail' : 'ok') : '';
      const readableValue = formatResolverValue(field, value);
      const rawValue = Array.isArray(value) ? value.join(', ') : (value === undefined || value === null ? '-' : value);
      return `
        <span class="listing-chip ${chipClass}">
          ${escapeHtml(sourceResolverFieldLabels[field] || field)}：${escapeHtml(readableValue)}
          <small style="opacity:.72;">（${escapeHtml(field)}=${escapeHtml(rawValue)}）</small>
        </span>
      `;
    }).join('');
    const plannedOnlyNotice = sourceResolverPlan.resolver_status === 'PLANNED_ONLY' ? `
      <div class="listing-empty" style="margin-top:10px;padding:12px;">
        <strong>当前仅展示解析器设计方案</strong>
        <div style="margin-top:6px;">尚未启用真实数据源解析</div>
        <div style="margin-top:6px;">不会读取数据库、data 目录或产物文件</div>
        <div style="margin-top:6px;">不会触发采集、流水线或 Ozon 写入</div>
      </div>
    ` : '';
    return `
      <div class="listing-section" style="margin:12px 0 0;padding-top:12px;">
        <h3>数据源解析器方案</h3>
        ${plannedOnlyNotice}
        <div class="listing-meta" style="margin-top:10px;">${chips}</div>
      </div>
    `;
  };
  const allowlistStatusCopy = {
    DEFINED_BUT_NOT_ENABLED: '允许读取清单已定义但未启用',
  };
  const dryRunDecisionCopy = {
    BLOCKED_WAITING_FOR_ALLOWLIST_ENABLEMENT: '等待启用允许读取清单，当前阻断',
  };
  const formatReadonlyValue = (field, value) => {
    if (field === 'allowlist_status') {
      return allowlistStatusCopy[value] || value || '-';
    }
    if (field === 'decision') {
      return dryRunDecisionCopy[value] || value || '-';
    }
    if (field === 'source_read_allowed' && value === false) {
      return '当前禁止读取真实数据源';
    }
    if (field === 'would_read_sources' && Array.isArray(value) && value.length === 0) {
      return '本次不会读取任何来源';
    }
    if (Array.isArray(value)) {
      return value.length ? value.join(' / ') : '-';
    }
    if (field === 'would_write' && value === false) {
      return '本次不会写入任何数据';
    }
    if (typeof value === 'boolean') {
      return value ? '允许' : '禁止';
    }
    return value || '-';
  };
  const renderReadonlyFieldChips = (fields, source, labels) => fields.map((field) => {
    const value = source?.[field];
    const blockedBoolean = typeof value === 'boolean' && value === false;
    const chipClass = blockedBoolean ? 'ok' : (value === true && field.endsWith('_allowed') ? 'fail' : '');
    const rawValue = Array.isArray(value) ? value.join(', ') : (value === undefined || value === null ? '-' : value);
    return `
      <span class="listing-chip ${chipClass}">
        ${escapeHtml(labels[field] || field)}：${escapeHtml(formatReadonlyValue(field, value))}
        <small style="opacity:.72;">（${escapeHtml(field)}=${escapeHtml(rawValue)}）</small>
      </span>
    `;
  }).join('');
  const renderSourceAllowlistContract = () => {
    if (!sourceAllowlistContract) {
      return `
        <div class="listing-section" style="margin:12px 0 0;padding-top:12px;">
          <h3>数据源允许读取清单</h3>
          <div class="listing-empty" style="padding:12px;">数据源允许读取清单暂不可用</div>
        </div>
      `;
    }
    const fields = [
      'allowlist_status',
      'read_only',
      'source_read_allowed',
      'db_read_allowed',
      'artifact_read_allowed',
      'data_dir_read_allowed',
      'allowed_source_kinds',
      'allowed_paths',
      'allowed_tables',
      'forbidden_sources',
    ];
    const labels = {
      allowlist_status: 'allowlist 状态',
      read_only: '是否只读',
      source_read_allowed: '是否允许真实数据源读取',
      db_read_allowed: '是否允许 DB 读取',
      artifact_read_allowed: '是否允许 artifact 读取',
      data_dir_read_allowed: '是否允许 data 目录读取',
      allowed_source_kinds: 'allowed source kinds',
      allowed_paths: 'allowed paths',
      allowed_tables: 'allowed tables',
      forbidden_sources: 'forbidden sources',
    };
    return `
      <div class="listing-section" style="margin:12px 0 0;padding-top:12px;">
        <h3>数据源允许读取清单</h3>
        <div class="listing-empty" style="margin-top:10px;padding:12px;">
          <strong>当前仅展示允许读取规则</strong>
          <div style="margin-top:6px;">尚未启用真实数据源读取</div>
          <div style="margin-top:6px;">不会读取数据库、data 目录或产物文件</div>
          <div style="margin-top:6px;">不会触发采集、流水线或 Ozon 写入</div>
        </div>
        <div class="listing-meta" style="margin-top:10px;">
          ${renderReadonlyFieldChips(fields, sourceAllowlistContract, labels)}
        </div>
      </div>
    `;
  };
  const renderSourceResolverDryRunDecision = () => {
    if (!sourceResolverDryRunDecision) {
      return `
        <div class="listing-section" style="margin:12px 0 0;padding-top:12px;">
          <h3>解析器空跑决策</h3>
          <div class="listing-empty" style="padding:12px;">解析器空跑决策暂不可用</div>
        </div>
      `;
    }
    const fields = [
      'decision',
      'source_resolution_allowed',
      'would_read_sources',
      'would_write',
      'next_step',
    ];
    const labels = {
      decision: 'decision 决策',
      source_resolution_allowed: 'source_resolution_allowed 是否允许数据源解析',
      would_read_sources: 'would_read_sources 将读取来源',
      would_write: 'would_write 是否会写入',
      next_step: 'next_step 下一步',
    };
    return `
      <div class="listing-section" style="margin:12px 0 0;padding-top:12px;">
        <h3>解析器空跑决策</h3>
        <div class="listing-empty" style="margin-top:10px;padding:12px;">
          <strong>解析器当前只做空跑判断</strong>
          <div style="margin-top:6px;">不会读取数据库、data 目录或产物文件</div>
          <div style="margin-top:6px;">不会触发采集、流水线或 Ozon 写入</div>
        </div>
        <div class="listing-meta" style="margin-top:10px;">
          ${renderReadonlyFieldChips(fields, sourceResolverDryRunDecision, labels)}
        </div>
      </div>
    `;
  };
  const allowlistWaiting = sourceAllowlistContract?.allowlist_status === 'DEFINED_BUT_NOT_ENABLED'
    || sourceResolverDryRunDecision?.decision === 'BLOCKED_WAITING_FOR_ALLOWLIST_ENABLEMENT';
  const reviewStatusText = allowlistWaiting
    ? '当前采集审核：等待只读数据源启用'
    : '当前采集审核：暂不可继续';
  const renderOperatorSummary = () => `
    <div class="listing-section" style="margin:0;padding:0;border:0;">
      <div class="listing-section" style="margin:0 0 12px;padding:12px;">
        <h3>当前状态</h3>
        <div class="listing-empty" style="margin-top:10px;padding:12px;">
          <strong>${escapeHtml(reviewStatusText)}</strong>
        </div>
      </div>
      <div class="listing-section" style="margin:0 0 12px;padding:12px;">
        <h3>阻断原因</h3>
        <ul style="margin:10px 0 0;padding-left:20px;">
          <li>当前还没有启用只读数据源</li>
          <li>不会读取数据库、data 目录或产物文件</li>
          <li>不会触发采集、流水线或 Ozon 写入</li>
        </ul>
      </div>
      <div class="listing-section" style="margin:0 0 12px;padding:12px;">
        <h3>下一步建议</h3>
        <ul style="margin:10px 0 0;padding-left:20px;">
          <li>等待管理员启用只读来源</li>
          <li>或返回商品队列，先处理已有可审核商品</li>
          <li>本页面当前只用于查看状态，不会执行任何写操作</li>
        </ul>
      </div>
      <div class="listing-empty" style="padding:12px;">
        <strong>只读安全锁已开启：</strong>本页面不会发布商品、改价、改库存或写入数据。
      </div>
    </div>
  `;
  const renderTechnicalDetails = () => `
    <details class="collector-review-technical-details" style="margin-top:12px;">
      <summary>查看技术详情</summary>
      <div class="listing-section" style="margin:12px 0 0;padding-top:12px;">
        <div class="listing-meta">
          <span class="listing-chip">version=${escapeHtml(viewModel?.version || 'collector_review_view_model_v1')}</span>
          <span class="listing-chip">product_id=${escapeHtml(viewModel?.product_id ?? '-')}</span>
          <span class="listing-chip">quality_status=${escapeHtml(viewModel?.quality_status || '-')}</span>
          <span class="listing-chip">collector_quality_score=${escapeHtml(viewModel?.collector_quality_score ?? 0)}</span>
          <span class="listing-chip">next_action=${escapeHtml(viewModel?.next_action || '-')}</span>
        </div>
        <div class="listing-meta" style="margin-top:12px;">
          <span class="listing-chip ${viewModel?.read_only === true ? 'ok' : 'fail'}">read_only=${escapeHtml(viewModel?.read_only)}</span>
          <span class="listing-chip ${viewModel?.execution_allowed ? 'fail' : 'ok'}">execution_allowed=${escapeHtml(viewModel?.execution_allowed)}</span>
          <span class="listing-chip ${viewModel?.ozon_write_allowed ? 'fail' : 'ok'}">ozon_write_allowed=${escapeHtml(viewModel?.ozon_write_allowed)}</span>
          <span class="listing-chip ${viewModel?.db_write_allowed ? 'fail' : 'ok'}">db_write_allowed=${escapeHtml(viewModel?.db_write_allowed)}</span>
          <span class="listing-chip ${viewModel?.pipeline_entry_allowed ? 'fail' : 'ok'}">pipeline_entry_allowed=${escapeHtml(viewModel?.pipeline_entry_allowed)}</span>
        </div>
        ${renderReadonlyJson('raw collection', viewModel?.raw_fields || {})}
        ${renderReadonlyJson('normalized facts', viewModel?.normalized_fields || {})}
        ${renderReadonlyJson('source evidence', viewModel?.source_evidence || [])}
        ${renderReadonlyJson('blockers', viewModel?.blockers || [])}
        ${renderReadonlyJson('latest_source_contract', latestSourceContract || {})}
        ${renderLatestSourceContract()}
        ${renderReadonlyJson('source_resolver_plan', sourceResolverPlan || {})}
        ${renderSourceResolverPlan()}
        ${renderReadonlyJson('source_allowlist_contract', sourceAllowlistContract || {})}
        ${renderSourceAllowlistContract()}
        ${renderReadonlyJson('source_resolver_dry_run_decision', sourceResolverDryRunDecision || {})}
        ${renderSourceResolverDryRunDecision()}
        ${renderReadonlyJson('safety contract', {
          read_only: viewModel?.read_only,
          execution_allowed: viewModel?.execution_allowed,
          ozon_write_allowed: viewModel?.ozon_write_allowed,
          db_write_allowed: viewModel?.db_write_allowed,
          pipeline_entry_allowed: viewModel?.pipeline_entry_allowed,
          safety_flags: viewModel?.safety_flags || {},
        })}
      </div>
    </details>
  `;

  panel.innerHTML = `
    <div class="listing-section" style="margin:0;padding:0;border:0;">
      ${renderOperatorSummary()}
      ${renderTechnicalDetails()}
    </div>
  `;
}

async function loadCandidateRepairPlan() {
  const body = document.getElementById('candidate-repair-plan-body');
  if (!body) return;
  body.innerHTML = '<div class="listing-empty" style="padding:24px;">正在加载批量修复计划</div>';

  try {
    const response = await fetch('/api/listing-preflight/candidate-queue/repair-plan/latest');
    const data = await response.json();
    if (!response.ok || data.success === false) {
      const detail = data.detail?.message || data.detail || '批量修复计划加载失败';
      throw new Error(detail);
    }
    candidateRepairPlan = data;
    renderCandidateRepairPlan(data);
  } catch (error) {
    body.innerHTML = `<div class="listing-empty" style="padding:24px;">批量修复计划不可用：${escapeHtml(error.message)}</div>`;
  }
}

async function loadLowReviewReplacementPlan() {
  const body = document.getElementById('low-review-replacement-plan-body');
  if (!body) return;
  body.innerHTML = '<div class="listing-empty" style="padding:24px;">正在加载低评论护城河候选补采计划</div>';

  try {
    const response = await fetch('/api/listing-preflight/candidate-queue/low-review-replacement-plan/latest');
    const data = await response.json();
    if (!response.ok || data.success === false) {
      const detail = data.detail?.message || data.detail || '低评论护城河候选补采计划加载失败';
      throw new Error(detail);
    }
    lowReviewReplacementPlan = data;
    renderLowReviewReplacementPlan(data);
    loadLowReviewRefillPackage();
  } catch (error) {
    body.innerHTML = `<div class="listing-empty" style="padding:24px;">低评论护城河候选补采计划不可用：${escapeHtml(error.message)}</div>`;
  }
}

async function loadLowReviewRefillPackage() {
  const body = document.getElementById('low-review-refill-package-body');
  if (!body) return;
  body.innerHTML = '<div class="listing-empty" style="padding:24px;">正在加载可执行补采包</div>';

  try {
    const response = await fetch('/api/listing-preflight/candidate-queue/low-review-refill-package/latest');
    const data = await response.json();
    if (!response.ok || data.success === false) {
      const detail = data.detail?.message || data.detail || '可执行补采包加载失败';
      throw new Error(detail);
    }
    lowReviewRefillPackage = data;
    renderLowReviewRefillPackage(data);
    loadLowReviewCollectionBrief();
  } catch (error) {
    body.innerHTML = `<div class="listing-empty" style="padding:24px;">可执行补采包不可用：${escapeHtml(error.message)}</div>`;
  }
}

async function loadLowReviewCollectionBrief() {
  const body = document.getElementById('low-review-collection-brief-body');
  if (!body) return;
  body.innerHTML = '<div class="listing-empty" style="padding:24px;">正在加载人工补采清单</div>';

  try {
    const response = await fetch('/api/listing-preflight/candidate-queue/low-review-collection-brief/latest');
    const data = await response.json();
    if (!response.ok || data.success === false) {
      const detail = data.detail?.message || data.detail || '人工补采清单加载失败';
      throw new Error(detail);
    }
    lowReviewCollectionBrief = data;
    renderLowReviewCollectionBrief(data);
    loadCategoryFamilyOperatorFillBrief();
  } catch (error) {
    body.innerHTML = `<div class="listing-empty" style="padding:24px;">人工补采清单不可用：${escapeHtml(error.message)}</div>`;
    loadCategoryFamilyOperatorFillBrief();
  }
}

async function loadCategoryFamilyOperatorFillBrief() {
  const body = document.getElementById('category-family-operator-fill-brief-body');
  if (!body) return;
  body.innerHTML = '<div class="listing-empty" style="padding:24px;">正在加载类目族映射人工填表</div>';

  try {
    const response = await fetch('/api/listing-preflight/category-family/operator-fill-brief/latest');
    const data = await response.json();
    if (!response.ok || data.success === false) {
      const detail = data.detail?.message || data.detail || '类目族映射人工填表加载失败';
      throw new Error(detail);
    }
    categoryFamilyOperatorFillBrief = data;
    renderCategoryFamilyOperatorFillBrief(data);
    loadCategoryFamilyApprovalWorkbookValidation();
  } catch (error) {
    body.innerHTML = `<div class="listing-empty" style="padding:24px;">类目族映射人工填表不可用：${escapeHtml(error.message)}</div>`;
    loadCategoryFamilyApprovalWorkbookValidation();
  }
}

async function loadCategoryFamilyApprovalWorkbookValidation() {
  const body = document.getElementById('category-family-approval-workbook-validation-body');
  if (!body) return;
  body.innerHTML = '<div class="listing-empty" style="padding:24px;">正在加载工作簿安全校验</div>';

  try {
    const response = await fetch('/api/listing-preflight/category-family/approval-workbook-validation/latest');
    const data = await response.json();
    if (!response.ok || data.success === false) {
      const detail = data.detail?.message || data.detail || '工作簿安全校验加载失败';
      throw new Error(detail);
    }
    categoryFamilyApprovalWorkbookValidation = data;
    renderCategoryFamilyApprovalWorkbookValidation(data);
  } catch (error) {
    body.innerHTML = `<div class="listing-empty" style="padding:24px;">工作簿安全校验不可用：${escapeHtml(error.message)}</div>`;
  }
}

function renderCategoryFamilyApprovalWorkbookValidation(data) {
  const body = document.getElementById('category-family-approval-workbook-validation-body');
  if (!body) return;

  const summary = data.summary || {};
  const approvalFiles = data.approval_files || [];
  const invalidRows = data.invalid_rows || [];

  body.innerHTML = `
    <div class="listing-meta">
      <span class="listing-chip ${data.read_only ? 'ok' : 'fail'}">read_only=${escapeHtml(data.read_only)}</span>
      <span class="listing-chip ${data.local_template_write_performed ? 'fail' : 'ok'}">local_template_write_performed=${escapeHtml(data.local_template_write_performed)}</span>
      <span class="listing-chip ${data.ozon_write_performed ? 'fail' : 'ok'}">ozon_write_performed=${escapeHtml(data.ozon_write_performed)}</span>
      <span class="listing-chip ${data.price_write_performed ? 'fail' : 'ok'}">price_write_performed=${escapeHtml(data.price_write_performed)}</span>
      <span class="listing-chip ${data.stock_write_performed ? 'fail' : 'ok'}">stock_write_performed=${escapeHtml(data.stock_write_performed)}</span>
      <span class="listing-chip ${data.warehouse_write_performed ? 'fail' : 'ok'}">warehouse_write_performed=${escapeHtml(data.warehouse_write_performed)}</span>
      <span class="listing-chip ${data.batch_write_performed ? 'fail' : 'ok'}">batch_write_performed=${escapeHtml(data.batch_write_performed)}</span>
    </div>
    <div class="listing-grid" style="margin-top:12px;">
      <div class="listing-metric"><span>工作簿行</span><strong>${escapeHtml(summary.source_row_count || 0)}</strong></div>
      <div class="listing-metric"><span>完整可转</span><strong>${escapeHtml(summary.complete_row_count || 0)}</strong></div>
      <div class="listing-metric"><span>空白跳过</span><strong>${escapeHtml(summary.skipped_blank_row_count || 0)}</strong></div>
      <div class="listing-metric"><span>无效行</span><strong>${escapeHtml(summary.invalid_row_count || 0)}</strong></div>
    </div>
    <div class="listing-section">
      <h3>本地审批文件预览</h3>
      <pre class="listing-code">${escapeHtml(approvalFiles.map((item) => `${item.family_key}: ${item.output_path}`).join('\n') || data.output_dir || '-')}</pre>
    </div>
    <div class="listing-section">
      <h3>无效行</h3>
      <div class="candidate-repair-list">
        ${invalidRows.map((row) => `
          <div class="candidate-repair-item">
            <div class="candidate-repair-title">
              <strong>row ${escapeHtml(row.row_index)}</strong>
              <span>${escapeHtml(row.family_key || '-')}</span>
            </div>
            <span class="listing-chip fail">${escapeHtml(row.error_code || 'invalid')}</span>
          </div>
        `).join('') || '<div class="listing-empty" style="padding:18px;">没有无效行</div>'}
      </div>
    </div>
  `;
}

function renderCategoryFamilyOperatorFillBrief(data) {
  const body = document.getElementById('category-family-operator-fill-brief-body');
  if (!body) return;

  const summary = data.summary || {};
  const focusRows = data.focus_rows || [];
  const rejectedPairs = data.rejected_pairs || [];
  const commands = data.next_local_commands || [];

  body.innerHTML = `
    <div class="listing-meta">
      <span class="listing-chip ${data.read_only ? 'ok' : 'fail'}">read_only=${escapeHtml(data.read_only)}</span>
      <span class="listing-chip ${data.ozon_write_performed ? 'fail' : 'ok'}">ozon_write_performed=${escapeHtml(data.ozon_write_performed)}</span>
      <span class="listing-chip ${data.price_write_performed ? 'fail' : 'ok'}">price_write_performed=${escapeHtml(data.price_write_performed)}</span>
      <span class="listing-chip ${data.stock_write_performed ? 'fail' : 'ok'}">stock_write_performed=${escapeHtml(data.stock_write_performed)}</span>
      <span class="listing-chip ${data.warehouse_write_performed ? 'fail' : 'ok'}">warehouse_write_performed=${escapeHtml(data.warehouse_write_performed)}</span>
      <span class="listing-chip ${data.batch_write_performed ? 'fail' : 'ok'}">batch_write_performed=${escapeHtml(data.batch_write_performed)}</span>
    </div>
    <div class="listing-grid" style="margin-top:12px;">
      <div class="listing-metric"><span>待填商品族</span><strong>${escapeHtml(summary.pending_row_count || 0)}</strong></div>
      <div class="listing-metric"><span>已完整</span><strong>${escapeHtml(summary.complete_row_count || 0)}</strong></div>
      <div class="listing-metric"><span>LP-7 焦点</span><strong>${escapeHtml(summary.focus_row_count || 0)}</strong></div>
      <div class="listing-metric"><span>禁用 pair</span><strong>${escapeHtml(summary.rejected_pair_count || rejectedPairs.length)}</strong></div>
    </div>
    <div class="candidate-repair-list">
      ${focusRows.map((row) => `
        <div class="candidate-repair-item">
          <div class="candidate-repair-title">
            <strong>${escapeHtml(row.row_id)} / ${escapeHtml(row.family_key)}</strong>
            <span>${escapeHtml((row.sample_run_ids || []).join(', ') || data.focus_run_id || '-')}</span>
          </div>
          <div class="listing-meta">
            ${(row.fields_to_fill || []).map((field) => `<span class="listing-chip warn">${escapeHtml(field)}</span>`).join('')}
          </div>
          <pre class="listing-code">${escapeHtml((row.sample_payload_paths || []).join('\n'))}</pre>
        </div>
      `).join('') || '<div class="listing-empty" style="padding:18px;">没有 LP-7 焦点行</div>'}
    </div>
    <div class="listing-section">
      <h3>已拒绝 pair，禁止复用</h3>
      <div class="candidate-repair-list">
        ${rejectedPairs.map((pair) => `
          <div class="candidate-repair-item">
            <div class="candidate-repair-title">
              <strong>${escapeHtml(pair.description_category_id)}/${escapeHtml(pair.type_id)}</strong>
              <span>${escapeHtml(pair.error_code || 'description_category_has_no_description_type')}</span>
            </div>
          </div>
        `).join('') || '<div class="listing-empty" style="padding:18px;">没有拒绝 pair</div>'}
      </div>
      <pre class="listing-code">17028968/95238 description_category_has_no_description_type</pre>
    </div>
    <div class="listing-section">
      <h3>下一步本地命令</h3>
      <pre class="listing-code">${escapeHtml(commands.join('\n'))}</pre>
    </div>
  `;
}

function renderLowReviewCollectionBrief(data) {
  const body = document.getElementById('low-review-collection-brief-body');
  if (!body) return;

  const items = data.collection_items || data.collection_list || [];

  body.innerHTML = `
    <div class="listing-meta">
      <span class="listing-chip ${data.read_only ? 'ok' : 'fail'}">read_only=${escapeHtml(data.read_only)}</span>
      <span class="listing-chip ${data.ozon_write_performed ? 'fail' : 'ok'}">ozon_write_performed=${escapeHtml(data.ozon_write_performed)}</span>
      <span class="listing-chip ${data.price_write_performed ? 'fail' : 'ok'}">price_write_performed=${escapeHtml(data.price_write_performed)}</span>
      <span class="listing-chip ${data.stock_write_performed ? 'fail' : 'ok'}">stock_write_performed=${escapeHtml(data.stock_write_performed)}</span>
      <span class="listing-chip ${data.warehouse_write_performed ? 'fail' : 'ok'}">warehouse_write_performed=${escapeHtml(data.warehouse_write_performed)}</span>
    </div>
    <div class="listing-grid" style="margin-top:12px;">
      <div class="listing-metric"><span>缺证据商品</span><strong>${escapeHtml(data.collection_item_count || items.length)}</strong></div>
      <div class="listing-metric"><span>每商品样本</span><strong>${escapeHtml(data.required_samples_per_product || 3)}</strong></div>
      <div class="listing-metric"><span>评价量上限</span><strong>${escapeHtml(data.target_review_count_max || 1000)}</strong></div>
    </div>
    <div class="candidate-repair-list">
      ${items.map((item) => `
        <div class="candidate-repair-item">
          <div class="candidate-repair-title">
            <strong>ID ${escapeHtml(item.product_id)}</strong>
            <span>${escapeHtml(item.keyword)}</span>
          </div>
          <div class="listing-meta">
            <span class="listing-chip">rating >= ${escapeHtml(item.rating_min || data.target_rating_min || 4.0)}</span>
            <span class="listing-chip">review_count <= ${escapeHtml(item.review_count_max || data.target_review_count_max || 1000)}</span>
            <span class="listing-chip">samples >= ${escapeHtml(item.required_samples || data.required_samples_per_product || 3)}</span>
          </div>
          <pre class="listing-code">${escapeHtml([
            item.ozon_search_url,
            item.sample_file_path || item.sample_template_path,
          ].filter(Boolean).join('\n'))}</pre>
        </div>
      `).join('') || '<div class="listing-empty" style="padding:18px;">没有人工补采项</div>'}
    </div>
  `;
}

function renderLowReviewRefillPackage(data) {
  const body = document.getElementById('low-review-refill-package-body');
  if (!body) return;

  const collection = data.collection_list || [];
  const templates = data.sample_json_templates || [];
  const commands = data.import_commands || [];

  body.innerHTML = `
    <div class="listing-meta">
      <span class="listing-chip ${data.read_only ? 'ok' : 'fail'}">read_only=${escapeHtml(data.read_only)}</span>
      <span class="listing-chip ${data.ozon_write_performed ? 'fail' : 'ok'}">ozon_write_performed=${escapeHtml(data.ozon_write_performed)}</span>
      <span class="listing-chip ${data.price_write_performed ? 'fail' : 'ok'}">price_write_performed=${escapeHtml(data.price_write_performed)}</span>
      <span class="listing-chip ${data.stock_write_performed ? 'fail' : 'ok'}">stock_write_performed=${escapeHtml(data.stock_write_performed)}</span>
    </div>
    <div class="listing-grid" style="margin-top:12px;">
      <div class="listing-metric"><span>补采候选</span><strong>${escapeHtml(data.collection_item_count || 0)}</strong></div>
      <div class="listing-metric"><span>禁回流 high_review_moat</span><strong>${escapeHtml((data.excluded_high_moat_product_ids || []).length)}</strong></div>
      <div class="listing-metric"><span>模板文件</span><strong>${escapeHtml(templates.length)}</strong></div>
    </div>
    <div class="candidate-repair-list">
      ${collection.map((item) => `
        <div class="candidate-repair-item">
          <div class="candidate-repair-title">
            <strong>ID ${escapeHtml(item.product_id)}</strong>
            <span>${escapeHtml(item.keyword)}</span>
          </div>
          <div class="listing-meta">
            <span class="listing-chip warn">${escapeHtml(item.status)}</span>
            <span class="listing-chip">review_count <= ${escapeHtml(item.target_review_count_max)}</span>
            <span class="listing-chip">rating >= ${escapeHtml(item.target_rating_min)}</span>
            <span class="listing-chip">samples >= ${escapeHtml(item.required_public_review_sample_size)}</span>
          </div>
          <pre class="listing-code">${escapeHtml(item.sample_template_path)}</pre>
        </div>
      `).join('') || '<div class="listing-empty" style="padding:18px;">没有可执行补采候选</div>'}
    </div>
    <div class="listing-section">
      <h3>导入命令</h3>
      <pre class="listing-code">${escapeHtml(commands.join('\n') || 'py tools\\persist_public_ozon_review_evidence.py --product-id <ID> --input <JSON>')}</pre>
    </div>
    <div class="listing-section">
      <h3>DB-only acceptance 复验</h3>
      <pre class="listing-code">${escapeHtml(data.db_only_acceptance_recheck_command || '')}</pre>
    </div>
  `;
}

function renderLowReviewReplacementPlan(data) {
  const body = document.getElementById('low-review-replacement-plan-body');
  if (!body) return;

  const refill = data.refill_collection_plan || {};
  const replacements = data.replacement_items || [];
  const keywordRequirements = refill.keyword_requirements || [];

  body.innerHTML = `
    <div class="listing-meta">
      <span class="listing-chip ${data.read_only ? 'ok' : 'fail'}">read_only=${escapeHtml(data.read_only)}</span>
      <span class="listing-chip ${data.ozon_write_performed ? 'fail' : 'ok'}">ozon_write_performed=${escapeHtml(data.ozon_write_performed)}</span>
      <span class="listing-chip ${data.price_write_performed ? 'fail' : 'ok'}">price_write_performed=${escapeHtml(data.price_write_performed)}</span>
      <span class="listing-chip ${data.stock_write_performed ? 'fail' : 'ok'}">stock_write_performed=${escapeHtml(data.stock_write_performed)}</span>
      <span class="listing-chip fail">replace_candidate</span>
    </div>
    <div class="listing-grid" style="margin-top:12px;">
      <div class="listing-metric"><span>替换商品</span><strong>${escapeHtml(data.replacement_item_count || 0)}</strong></div>
      <div class="listing-metric"><span>最大评价量</span><strong>${escapeHtml(refill.target_review_count_max || '-')}</strong></div>
      <div class="listing-metric"><span>最低评分</span><strong>${escapeHtml(refill.target_rating_min || '-')}</strong></div>
      <div class="listing-metric"><span>样本数</span><strong>${escapeHtml(refill.required_public_review_sample_size || '-')}</strong></div>
    </div>
    <div class="candidate-repair-list">
      ${replacements.map((item) => `
        <div class="candidate-repair-item">
          <div class="candidate-repair-title">
            <strong>ID ${escapeHtml(item.product_id)}</strong>
            <span>${escapeHtml(item.name || '')}</span>
          </div>
          <div class="listing-meta">
            <span class="listing-chip fail">${escapeHtml(item.replacement_reason || 'high_review_moat')}</span>
            ${(item.blocker_codes || []).map((code) => `<span class="listing-chip fail">${escapeHtml(code)}</span>`).join('')}
          </div>
        </div>
      `).join('') || '<div class="listing-empty" style="padding:18px;">当前没有高评论护城河替换项</div>'}
    </div>
    <div class="listing-section">
      <h3>下一批低评价量证据要求</h3>
      <div class="listing-meta">
        ${(refill.source_product_ids || []).map((id) => `<span class="listing-chip">ID ${escapeHtml(id)}</span>`).join('') || '<span class="listing-chip">无</span>'}
      </div>
      <div class="candidate-repair-list">
        ${keywordRequirements.slice(0, 6).map((item) => `
          <div class="candidate-repair-item">
            <div class="candidate-repair-title">
              <strong>ID ${escapeHtml(item.product_id)}</strong>
              <span>${escapeHtml(item.keyword)}</span>
            </div>
            <small>review_count <= ${escapeHtml(item.target_review_count_max)} / rating >= ${escapeHtml(item.target_rating_min)} / samples >= ${escapeHtml(item.required_public_review_sample_size)}</small>
          </div>
        `).join('') || '<div class="listing-empty" style="padding:18px;">没有可补采关键词</div>'}
      </div>
      <pre class="listing-code">${escapeHtml(refill.validation_command || '')}</pre>
    </div>
  `;
}

function renderCandidateRepairPlan(data) {
  const body = document.getElementById('candidate-repair-plan-body');
  if (!body) return;

  const items = data.repair_items || [];
  const renderActions = (actions) => (actions || []).map((action) => `
    <div class="candidate-repair-action">
      <span class="listing-chip warn">${escapeHtml(formatActionLabel(action.action))}</span>
      <small>${escapeHtml((action.required_evidence || []).join(' / '))}</small>
    </div>
  `).join('');

  body.innerHTML = `
    <div class="listing-meta">
      <span class="listing-chip ${data.read_only ? 'ok' : 'fail'}">read_only=${escapeHtml(data.read_only)}</span>
      <span class="listing-chip ${data.ozon_write_performed ? 'fail' : 'ok'}">ozon_write_performed=${escapeHtml(data.ozon_write_performed)}</span>
      <span class="listing-chip ${data.price_write_performed ? 'fail' : 'ok'}">price_write_performed=${escapeHtml(data.price_write_performed)}</span>
      <span class="listing-chip ${data.stock_write_performed ? 'fail' : 'ok'}">stock_write_performed=${escapeHtml(data.stock_write_performed)}</span>
      <span class="listing-chip fail">blocked_until_real_evidence_is_imported</span>
    </div>
    <div class="listing-meta" style="margin-top:10px;">
      <span class="listing-chip">来源：${escapeHtml(data.source_run || '-')}</span>
      <span class="listing-chip">修复商品：${Number(data.repair_item_count || 0)}</span>
    </div>
    <div class="candidate-repair-list">
      ${items.slice(0, 6).map((item) => `
        <div class="candidate-repair-item">
          <div class="candidate-repair-title">
            <strong>ID ${escapeHtml(item.product_id)}</strong>
            <span>${escapeHtml(item.name || '')}</span>
          </div>
          <div class="listing-meta">
            ${(item.failed_gates || []).slice(0, 6).map((gate) => `<span class="listing-chip fail">${escapeHtml(gate)}</span>`).join('')}
          </div>
          ${renderActions(item.repair_actions)}
        </div>
      `).join('') || '<div class="listing-empty" style="padding:24px;">当前没有待修复商品</div>'}
    </div>
  `;
}

function renderCandidateQueue(data) {
  const body = document.getElementById('candidate-queue-body');
  if (!body) return;

  const queue = data.candidate_queue || {};
  const counts = queue.group_counts_by_recommendation || {};
  const groups = queue.queues || {};
  const topTask = (queue.top_repair_tasks || [])[0] || null;
  const nextBatchIds = queue.next_batch_product_ids || [];
  const blockers = data.global_blockers || [];
  const automaticBlocked = !data.ready_for_guarded_dry_run_count || blockers.length > 0;

  const renderIds = (items) => {
    const values = (items || []).map((item) => item.product_id ?? item).filter((value) => value !== undefined);
    if (!values.length) return '<span class="listing-chip">无</span>';
    return values.slice(0, 8).map((id) => `<span class="listing-chip">ID ${escapeHtml(id)}</span>`).join('');
  };

  body.innerHTML = `
    <div class="candidate-queue-summary">
      <div class="listing-metric"><span>推荐</span><strong>${Number(counts.recommend || 0)}</strong></div>
      <div class="listing-metric"><span>待修复</span><strong>${Number(counts.needs_repair || 0)}</strong></div>
      <div class="listing-metric"><span>拒绝</span><strong>${Number(counts.reject || 0)}</strong></div>
      <div class="listing-metric"><span>可 dry-run</span><strong>${Number(data.ready_for_guarded_dry_run_count || 0)}</strong></div>
    </div>
    <div class="listing-section" style="margin:14px 0 0;padding:0;border:0;">
      <div class="listing-meta">
        <span class="listing-chip ${data.read_only ? 'ok' : 'fail'}">read_only=${escapeHtml(data.read_only)}</span>
        <span class="listing-chip ${data.ozon_write_performed ? 'fail' : 'ok'}">ozon_write_performed=${escapeHtml(data.ozon_write_performed)}</span>
        <span class="listing-chip ${automaticBlocked ? 'fail' : 'ok'}">
          ${automaticBlocked ? '当前不能自动上架' : '允许进入 guarded dry-run'}
        </span>
      </div>
      ${blockers.length ? `
        <div class="listing-meta" style="margin-top:10px;">
          ${blockers.map((item) => `<span class="listing-chip fail">${escapeHtml(item)}</span>`).join('')}
        </div>
      ` : ''}
      <div class="listing-meta" style="margin-top:10px;">
        <span class="listing-chip warn">Top 修复任务：${escapeHtml(formatActionLabel(topTask?.action || 'collect_review_rating_evidence'))}</span>
        <span class="listing-chip">下一批：${nextBatchIds.length ? nextBatchIds.map((id) => `ID ${escapeHtml(id)}`).join(', ') : '无'}</span>
      </div>
    </div>
    <div class="candidate-queue-grid">
      <div class="candidate-queue-group">
        <strong>推荐</strong>
        <div class="candidate-queue-list">${renderIds(groups.recommend)}</div>
      </div>
      <div class="candidate-queue-group">
        <strong>待修复</strong>
        <div class="candidate-queue-list">${renderIds(groups.needs_repair)}</div>
      </div>
      <div class="candidate-queue-group">
        <strong>拒绝</strong>
        <div class="candidate-queue-list">${renderIds(groups.reject)}</div>
      </div>
    </div>
  `;
}

function parsePublicReviewEvidencePayload() {
  const input = document.getElementById('public-review-json');
  if (!input) throw new Error('public review JSON input not found');
  const raw = input.value.trim();
  if (!raw) throw new Error('请粘贴真实 Ozon 样本 JSON');
  const payload = JSON.parse(raw);
  if (Array.isArray(payload)) {
    throw new Error('JSON 必须包含 scraped_at 和 samples 字段');
  }
  return payload;
}

function renderPublicReviewEvidenceResult(data, mode = 'validate') {
  const body = document.getElementById('public-review-evidence-result');
  if (!body) return;
  const supplement = data.supplement || data.market_evidence || {};
  body.innerHTML = `
    <h3>${mode === 'import' ? '导入结果' : '只读校验结果'}</h3>
    <div class="listing-meta">
      <span class="listing-chip ${data.success ? 'ok' : 'fail'}">success=${escapeHtml(data.success)}</span>
      <span class="listing-chip ${data.read_only ? 'ok' : 'warn'}">read_only=${escapeHtml(data.read_only)}</span>
      <span class="listing-chip ${data.ozon_write_performed ? 'fail' : 'ok'}">ozon_write_performed=${escapeHtml(data.ozon_write_performed)}</span>
      <span class="listing-chip ${data.price_write_performed ? 'fail' : 'ok'}">price_write_performed=${escapeHtml(data.price_write_performed)}</span>
      <span class="listing-chip ${data.stock_write_performed ? 'fail' : 'ok'}">stock_write_performed=${escapeHtml(data.stock_write_performed)}</span>
    </div>
    <div class="listing-grid">
      <div class="listing-metric"><span>样本量</span><strong>${escapeHtml(supplement.review_rating_sample_size || '-')}</strong></div>
      <div class="listing-metric"><span>平均评价量</span><strong>${escapeHtml(supplement.avg_review_count || '-')}</strong></div>
      <div class="listing-metric"><span>平均评分</span><strong>${escapeHtml(supplement.avg_rating || '-')}</strong></div>
    </div>
    ${data.acceptance_command ? `
      <div class="listing-section">
        <h3>导入后 DB-only acceptance 复验</h3>
        <pre class="listing-code">${escapeHtml(data.acceptance_command)}</pre>
      </div>
    ` : ''}
  `;
}

async function validatePublicReviewEvidence() {
  try {
    const payload = parsePublicReviewEvidencePayload();
    const response = await fetch('/api/listing-preflight/public-review-evidence/validate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok || data.success === false) {
      const detail = data.detail?.message || data.detail || 'public review validation failed';
      throw new Error(detail);
    }
    renderPublicReviewEvidenceResult(data, 'validate');
    notify('真实 Ozon 样本 JSON 校验通过', 'success');
  } catch (error) {
    const body = document.getElementById('public-review-evidence-result');
    if (body) {
      body.innerHTML = `<div class="listing-empty" style="padding:18px;">校验失败：${escapeHtml(error.message)}</div>`;
    }
    notify(`校验失败：${error.message}`, 'error');
  }
}

async function importPublicReviewEvidence() {
  try {
    const payload = parsePublicReviewEvidencePayload();
    const productIdInput = document.getElementById('public-review-product-id');
    const productId = Number(productIdInput?.value || selectedProduct?.id || 0);
    if (!productId) throw new Error('必须填写商品 ID 或先选择商品');
    const response = await fetch(`/api/listing-preflight/public-review-evidence/import/${productId}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok || data.success === false) {
      const detail = data.detail?.message || data.detail || 'public review import failed';
      throw new Error(detail);
    }
    renderPublicReviewEvidenceResult(data, 'import');
    notify('public review 证据已通过正式持久化入口导入', 'success');
    loadCandidateQueue();
  } catch (error) {
    const body = document.getElementById('public-review-evidence-result');
    if (body) {
      body.innerHTML = `<div class="listing-empty" style="padding:18px;">导入失败：${escapeHtml(error.message)}</div>`;
    }
    notify(`导入失败：${error.message}`, 'error');
  }
}

async function recheckPublicReviewEvidence() {
  try {
    const response = await fetch('/api/listing-preflight/public-review-evidence/recheck', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
    });
    const data = await response.json();
    if (!response.ok || data.success === false) {
      const detail = data.detail?.message || data.detail || 'DB-only acceptance recheck failed';
      throw new Error(detail);
    }
    const body = document.getElementById('public-review-evidence-result');
    if (body) {
      body.innerHTML = `
        <h3>DB-only acceptance 复验结果</h3>
        <div class="listing-meta">
          <span class="listing-chip ${data.read_only ? 'ok' : 'fail'}">read_only=${escapeHtml(data.read_only)}</span>
          <span class="listing-chip ${data.ozon_write_performed ? 'fail' : 'ok'}">ozon_write_performed=${escapeHtml(data.ozon_write_performed)}</span>
          <span class="listing-chip ${data.price_write_performed ? 'fail' : 'ok'}">price_write_performed=${escapeHtml(data.price_write_performed)}</span>
          <span class="listing-chip ${data.stock_write_performed ? 'fail' : 'ok'}">stock_write_performed=${escapeHtml(data.stock_write_performed)}</span>
          <span class="listing-chip">include_json_fallback=${escapeHtml(data.include_json_fallback)}</span>
        </div>
        <div class="listing-grid">
          <div class="listing-metric"><span>pass</span><strong>${escapeHtml(data.pass)}</strong></div>
          <div class="listing-metric"><span>样本数</span><strong>${escapeHtml(data.sample_count)}</strong></div>
          <div class="listing-metric"><span>可 dry-run</span><strong>${escapeHtml(data.ready_for_guarded_dry_run_count)}</strong></div>
        </div>
        <div class="listing-section">
          <h3>输出目录</h3>
          <pre class="listing-code">${escapeHtml(data.output_dir || '-')}</pre>
        </div>
        ${data.global_blockers?.length ? `
          <div class="listing-meta">
            ${data.global_blockers.map((item) => `<span class="listing-chip fail">${escapeHtml(item)}</span>`).join('')}
          </div>
        ` : ''}
      `;
    }
    notify('DB-only acceptance 复验完成', 'success');
    loadCandidateQueue();
  } catch (error) {
    const body = document.getElementById('public-review-evidence-result');
    if (body) {
      body.innerHTML = `<div class="listing-empty" style="padding:18px;">复验失败：${escapeHtml(error.message)}</div>`;
    }
    notify(`复验失败：${error.message}`, 'error');
  }
}

async function checkCDPStatus() {
  const indicator = document.getElementById('cdp-indicator');
  const text = document.getElementById('cdp-status-text');
  try {
    const response = await fetch('/api/ops/chrome-cdp/status');
    const data = await response.json();
    const ok = Boolean(data.connected || data.running || data.success);
    indicator.className = `status-dot ${ok ? 'online' : 'warning'}`;
    text.textContent = ok ? '浏览器已连接，可读取 Ozon Seller 市场数据' : '未连接浏览器，分析时可能需要登录 Ozon Seller';
  } catch (error) {
    indicator.className = 'status-dot offline';
    text.textContent = '浏览器状态检查失败';
  }
}

async function startChromeCDP() {
  notify('正在启动 Chrome', 'info');
  try {
    const response = await fetch('/api/ops/browser/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ browser_type: 'chrome' }),
    });
    const data = await response.json();
    if (!response.ok || data.success === false) throw new Error(data.detail || data.error || '启动失败');
    notify(data.already_running ? 'Chrome 已在运行' : 'Chrome 已启动', 'success');
    setTimeout(checkCDPStatus, 1500);
  } catch (error) {
    notify(`Chrome 启动失败：${error.message}`, 'error');
  }
}

async function refreshProducts() {
  const list = document.getElementById('product-list');
  list.innerHTML = '<div class="listing-empty">正在加载商品</div>';
  try {
    const response = await fetch('/api/collection/products?limit=80');
    const data = await response.json();
    if (!response.ok || data.success === false) throw new Error(data.detail || '商品加载失败');
    products = data.products || [];
    document.getElementById('product-count').textContent = `${products.length} 件`;
    renderProductList();
    if (!selectedProduct && products.length) {
      const product38 = products.find((product) => isProduct38(product));
      await selectProduct((product38 || products[0]).id);
    }
  } catch (error) {
    list.innerHTML = `<div class="listing-empty">加载失败：${escapeHtml(error.message)}</div>`;
  }
}

function renderProductList() {
  const list = document.getElementById('product-list');
  const keyword = document.getElementById('product-search').value.trim().toLowerCase();
  const filtered = products.filter((product) => {
    const haystack = `${product.name || ''} ${product.category || ''} ${product.keyword_ru || ''}`.toLowerCase();
    return !keyword || haystack.includes(keyword);
  });

  if (!filtered.length) {
    list.innerHTML = '<div class="listing-empty">没有匹配的商品</div>';
    return;
  }

  list.innerHTML = filtered.map((product) => {
    const statusClass = product.pipeline_status === 'completed' ? 'ok' : (product.pipeline_status === 'failed' ? 'fail' : 'warn');
    const image = safeProductListImage(product);
    return `
      <button class="listing-item ${selectedProduct?.id === product.id ? 'active' : ''}" onclick="selectProduct(${product.id})">
        ${image ? `<img class="listing-thumb" src="${escapeHtml(image)}" alt="">` : '<div class="listing-thumb"></div>'}
        <div>
          <div class="listing-item-title">${escapeHtml(product.name || '未命名商品')}</div>
          <div class="listing-meta">
            <span class="listing-chip">${escapeHtml(product.category || '未分类')}</span>
            <span class="listing-chip">${Number(product.weight_g || 0)}g</span>
            <span class="listing-chip ${statusClass}">${escapeHtml(product.verdict || product.pipeline_status || 'pending')}</span>
          </div>
        </div>
      </button>
    `;
  }).join('');
}

async function selectProduct(productId) {
  try {
    const response = await fetch(`/api/collection/products/${productId}`);
    const data = await response.json();
    if (!response.ok || data.success === false) throw new Error(data.detail || '读取商品失败');
    selectedProduct = data.product;
    pipelineResult = selectedProduct.pipeline_result || null;
    preflightResult = null;
    imageEvidenceResult = null;
    setStep(1);
    renderProductList();
    renderProductDetail();
    loadExistingImageEvidence(productId);
  } catch (error) {
    notify(`读取商品失败：${error.message}`, 'error');
  }
}

function renderProductDetail() {
  if (!selectedProduct) return;
  document.getElementById('detail-title').textContent = selectedProduct.name || '未命名商品';
  const updatedAt = selectedProduct.updated_at ? new Date(selectedProduct.updated_at).toLocaleString('zh-CN') : '未同步';
  document.getElementById('detail-subtitle').textContent = `ID ${selectedProduct.id} · ${selectedProduct.category || '未分类'} · ${updatedAt}`;

  const images = selectedProduct.images || [];
  const result = pipelineResult || {};
  const finalRec = result.final_recommendation || result.recommendation || null;
  const recommended = Boolean(result.passed || finalRec);
  const mainImage = safeProductMainImage(selectedProduct, images[0]);
  const detailCount = Number(imageEvidenceResult?.counts?.detail || 0);
  const selectedAiCount = (imageEvidenceResult?.selected_ai_images || []).length;

  document.getElementById('detail-body').innerHTML = `
    <div style="display:grid;grid-template-columns:120px minmax(0,1fr);gap:16px;align-items:start;">
      ${mainImage ? `<img src="${escapeHtml(mainImage)}" alt="" style="width:120px;height:120px;border-radius:8px;object-fit:cover;background:rgba(255,255,255,0.08);">` : '<div style="width:120px;height:120px;border-radius:8px;background:rgba(255,255,255,0.08);"></div>'}
      <div>
        <div class="listing-meta">
          <span class="listing-chip">采购 ${formatMoney(selectedProduct.price_cny, 'CNY')}</span>
          <span class="listing-chip">售价 ${formatMoney(selectedProduct.sell_price_rub)}</span>
          <span class="listing-chip">${Number(selectedProduct.length_cm || 0)} x ${Number(selectedProduct.width_cm || 0)} x ${Number(selectedProduct.height_cm || 0)} cm</span>
          <span class="listing-chip">${images.length} 图</span>
          <span class="listing-chip">详情候选 ${detailCount}</span>
          <span class="listing-chip">AI 待读 ${selectedAiCount}</span>
        </div>
        <div class="listing-actions">
          <button class="btn btn-primary" onclick="runPipeline(${selectedProduct.id})" ${pipelineRunning ? 'disabled' : ''}>
            <i class="fas fa-chart-line"></i>
            分析商品
          </button>
          <button class="btn btn-secondary" onclick="runPreflight()" ${recommended ? '' : 'disabled'} title="分析通过后生成 Ozon 本地上架预检">
            <i class="fas fa-clipboard-check"></i>
            上架预检
          </button>
          <button class="btn btn-ghost" onclick="runImageEvidenceAnalysis(${selectedProduct.id}, false)">
            <i class="fas fa-images"></i>
            整理详情图
          </button>
          ${imageEvidenceResult && !imageEvidenceResult.blocker ? `
          <button class="btn btn-ghost" onclick="runImageEvidenceAnalysis(${selectedProduct.id}, true)">
            <i class="fas fa-eye"></i>
            AI 分析详情图
          </button>
          ` : ''}
          <button class="btn btn-ghost" onclick="refreshProducts()">
            <i class="fas fa-rotate-right"></i>
            刷新
          </button>
        </div>
        <div class="image-evidence-toolbar">
          <label class="image-evidence-limit" for="image-evidence-max">
            AI 分析上限
            <input id="image-evidence-max" type="number" min="1" max="12" step="1" value="${escapeHtml(imageEvidenceMax)}">
            张
          </label>
        </div>
      </div>
    </div>
    ${renderAnalysis(result)}
    ${renderImageEvidence(imageEvidenceResult)}
    ${preflightResult ? renderPreflight(preflightResult) : ''}
  `;
}

function renderAnalysis(result) {
  if (!result || Object.keys(result).length === 0) {
    return `
      <div class="listing-section">
        <h3>分析结果</h3>
        <div class="listing-empty" style="padding:24px;">尚未分析。点击“分析商品”后，系统会写回推荐结论。</div>
      </div>
    `;
  }

  if (result.fail_reason) {
    return `
      <div class="listing-section">
        <h3>分析结果</h3>
        <span class="listing-chip fail">未通过</span>
        <p style="margin-top:10px;color:var(--text-secondary);font-size:13px;">${escapeHtml(result.fail_reason)}</p>
      </div>
    `;
  }

  const rec = result.final_recommendation || result.recommendation || {};
  const summary = rec.summary || {};
  return `
    <div class="listing-section">
      <h3>分析结果</h3>
      <div class="listing-grid">
        <div class="listing-metric"><span>推荐分</span><strong>${escapeHtml(rec.final_score ?? rec.total_score ?? '-')}</strong></div>
        <div class="listing-metric"><span>建议售价</span><strong>${formatMoney(summary.sell_price || rec.suggested_price_rub || selectedProduct.sell_price_rub)}</strong></div>
        <div class="listing-metric"><span>利润率</span><strong>${summary.margin_rate ? `${Number(summary.margin_rate).toFixed(1)}%` : '-'}</strong></div>
      </div>
      <div class="listing-meta" style="margin-top:12px;">
        <span class="listing-chip ok">${escapeHtml(rec.grade || rec.message || '建议继续预检')}</span>
        <span class="listing-chip">${escapeHtml(rec.action || selectedProduct.verdict || 'recommend')}</span>
      </div>
    </div>
  `;
}

function renderImageEvidence(result) {
  if (!result) return '';
  const counts = result.counts || {};
  const selectedCount = (result.selected_ai_images || []).length;
  const vision = result.vision || null;
  const findingCount = Number(vision?.finding_count || 0);
  const detailReady = Number(counts.detail || 0) > 0 && selectedCount > 0 && !result.blocker;
  const visionMeta = getVisionStatusMeta(vision, result);
  const blockerText = formatImageEvidenceBlocker(result.blocker, vision?.blocker);
  const selectedImages = renderSelectedImageThumbs(result.selected_ai_images || []);
  return `
    <div class="listing-section">
      <h3>图片证据分析</h3>
      <div class="image-evidence-status">
        <div class="image-evidence-state ${detailReady ? 'ok' : 'fail'}">
          <strong>${detailReady ? '详情图已准备好' : '详情图不足'}</strong>
          <span>${detailReady ? `已识别 ${Number(counts.detail || 0)} 张详情候选，选出 ${selectedCount} 张给 AI。` : '没有可用于 AI 的详情图候选。'}</span>
        </div>
        <div class="image-evidence-state ${visionMeta.tone}">
          <strong>${escapeHtml(visionMeta.title)}</strong>
          <span>${escapeHtml(visionMeta.description)}</span>
        </div>
        <div class="image-evidence-state ${findingCount > 0 ? 'ok' : 'warn'}">
          <strong>${findingCount > 0 ? '已提取事实' : '还没有事实结果'}</strong>
          <span>${findingCount > 0 ? `AI 提取到 ${findingCount} 条尺寸、重量或卖点事实。` : '下一步先修 AI 授权或模型配置，再写回商品事实。'}</span>
        </div>
      </div>
      <div class="listing-grid">
        <div class="listing-metric"><span>全部图片</span><strong>${Number(counts.total || 0)}</strong></div>
        <div class="listing-metric"><span>详情候选</span><strong>${Number(counts.detail || 0)}</strong></div>
        <div class="listing-metric"><span>AI 选中</span><strong>${selectedCount}</strong></div>
        <div class="listing-metric"><span>主图</span><strong>${Number(counts.main || 0)}</strong></div>
        <div class="listing-metric"><span>轮播图</span><strong>${Number(counts.gallery || 0)}</strong></div>
        <div class="listing-metric"><span>SKU 图</span><strong>${Number(counts.sku || 0)}</strong></div>
        <div class="listing-metric"><span>未知图</span><strong>${Number(counts.unknown || 0)}</strong></div>
        <div class="listing-metric"><span>AI 状态</span><strong>${escapeHtml(formatVisionStatusLabel(vision))}</strong></div>
        <div class="listing-metric"><span>提取事实</span><strong>${findingCount}</strong></div>
      </div>
      ${blockerText ? `<div class="image-evidence-alert">${escapeHtml(blockerText)}</div>` : ''}
      ${selectedImages}
      ${renderVisionFindings(vision)}
      ${result.manifest_path ? `<p style="margin-top:10px;color:var(--text-tertiary);font-size:12px;">证据文件：${escapeHtml(result.manifest_path)}</p>` : ''}
    </div>
  `;
}

function getVisionStatusMeta(vision, result) {
  if (result?.blocker === 'detail_images_missing') {
    return {
      tone: 'fail',
      title: 'AI 未启动',
      description: '缺少详情图候选，先重新采集或导入商品页图片。',
    };
  }
  if (!vision) {
    return {
      tone: 'warn',
      title: 'AI 未运行',
      description: '已整理图片证据，可手动点击“AI 分析详情图”。',
    };
  }
  if (vision.status === 'vision_analysis_completed') {
    return {
      tone: 'ok',
      title: 'AI 分析完成',
      description: `读取 ${Number(vision.selected_image_count || 0)} 张详情图，提取 ${Number(vision.finding_count || 0)} 条事实。`,
    };
  }
  if (vision.status === 'vision_provider_error') {
    return {
      tone: 'fail',
      title: 'AI 授权失败',
      description: '详情图已经准备好，但 MiniMax 返回 401，请检查 API secret key 配置。',
    };
  }
  if (vision.status === 'vision_not_configured') {
    return {
      tone: 'fail',
      title: 'AI 未配置',
      description: '需要配置 SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY 或 MINIMAX_API_KEY。',
    };
  }
  if (vision.status === 'vision_model_unsupported_for_images') {
    return {
      tone: 'fail',
      title: '模型不支持图片',
      description: '详情图分析需要支持图片输入的模型，例如 MiniMax-M3。',
    };
  }
  return {
    tone: 'warn',
    title: vision.status || 'AI 状态未知',
    description: vision.blocker || 'AI 返回了非完成状态，请查看下方提示。',
  };
}

function formatVisionStatusLabel(vision) {
  if (!vision) return '未运行';
  if (vision.status === 'vision_analysis_completed') return '分析完成';
  if (vision.status === 'vision_provider_error') return '授权失败';
  if (vision.status === 'vision_unavailable') return '未配置';
  if (vision.status === 'vision_parse_error') return '解析失败';
  return vision.status || '未知';
}

function formatImageEvidenceBlocker(manifestBlocker, visionBlocker) {
  if (manifestBlocker === 'detail_images_missing') {
    return '未找到详情图候选，已停止 AI 图片分析。';
  }
  if (!visionBlocker) return '';
  if (visionBlocker.includes('vision provider request layer')) {
    return 'AI 服务请求失败：详情图已下载并选好，但 MiniMax 授权失败或服务拒绝请求。优先检查 SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY / MINIMAX_API_KEY 是否是 API secret key。';
  }
  if (visionBlocker.includes('requires MiniMax-M3')) {
    return '当前模型不支持图片输入，请改用 MiniMax-M3 这类视觉模型。';
  }
  if (visionBlocker.includes('required')) {
    return 'AI 图片分析未配置，请补齐视觉模型 provider 和 API key 环境变量。';
  }
  return visionBlocker;
}

function renderSelectedImageThumbs(images) {
  if (!images.length) {
    return '<div class="listing-empty" style="padding:18px;">还没有选出可交给 AI 的详情图</div>';
  }
  const urls = images.map(item => typeof item === 'string' ? item : (item.url || '')).filter(Boolean);
  const selectedCount = urls.filter(url => manualImageSelection.has(url)).length;
  const counter = selectedCount > 0 ? `<div class="listing-chip ok" style="margin-bottom:10px;">已人工选中 ${selectedCount} 张</div>` : '';
  const saveBtn = `
    <div class="listing-actions" style="margin-top:10px;">
      <button class="btn btn-primary btn-sm" onclick="saveManualImageSelection()">保存人工选择</button>
      <button class="btn btn-ghost btn-sm" onclick="clearManualImageSelection()">清空</button>
    </div>
  `;
  return `
    <div class="listing-section">
      <h3>人工选择详情图（本地 v1）</h3>
      ${counter}
      <div class="image-evidence-grid">
        ${images.map((item, index) => {
          const url = typeof item === 'string' ? item : (item.url || item.source_url || '');
          const displayUrl = imageDisplayUrl(item);
          const role = typeof item === 'string' ? 'detail' : (item.role || 'detail');
          const isSelected = manualImageSelection.has(url);
          return `
            <div class="image-evidence-thumb ${isSelected ? 'selected' : ''}" data-url="${escapeHtml(url)}" onclick="toggleManualImageSelection(this.dataset.url)" style="cursor:pointer;border:${isSelected ? '2px solid #0a84ff' : '1px solid rgba(255,255,255,0.08)'};">
              <img src="${escapeHtml(displayUrl)}" alt="详情图 ${index + 1}" loading="lazy">
              <small>${index + 1}. ${escapeHtml(role)}${isSelected ? ' ✓' : ''}</small>
            </div>
          `;
        }).join('')}
      </div>
      ${saveBtn}
      ${manualImageSelectionSavedAt ? `<p style="margin-top:8px;color:var(--text-tertiary);font-size:11px;">上次保存：${escapeHtml(manualImageSelectionSavedAt)}</p>` : ''}
    </div>
  `;
}

function renderVisionFindings(vision) {
  if (!vision) return '';
  const findings = Array.isArray(vision.findings) ? vision.findings : [];
  if (!findings.length) {
    return '<div class="image-evidence-alert">AI 暂未提取到尺寸、重量、起订量等可入库事实。</div>';
  }
  return `
    <div class="listing-section">
      <h3>AI 提取结果</h3>
      <div class="listing-grid">
        ${findings.slice(0, 12).map((finding) => `
          <div class="listing-metric">
            <span>${escapeHtml(finding.field || finding.fact_type || 'fact')}</span>
            <strong>${escapeHtml(finding.value ?? '-')}</strong>
            <span>${escapeHtml(finding.unit || finding.evidence_text || '')}</span>
          </div>
        `).join('')}
      </div>
    </div>
  `;
}

async function loadExistingImageEvidence(productId) {
  try {
    const response = await fetch(`/api/collection/products/${productId}/image-evidence`, {
      method: 'GET',
    });
    const data = await response.json();
    if (!response.ok || data.success === false) throw new Error(data.detail || '读取图片证据失败');
    if (!selectedProduct || Number(selectedProduct.id) !== Number(productId)) return;
    imageEvidenceResult = data;
    await loadManualImageSelection(productId);
    renderProductDetail();
  } catch (error) {
    console.warn('读取已有图片证据失败', error);
  }
}

async function loadManualImageSelection(productId) {
  try {
    const resp = await fetch(`/api/collection/products/${productId}/manual-image-selection`);
    const data = await resp.json();
    if (resp.ok && data.success) {
      manualImageSelection = new Set(data.selected_urls || []);
      manualImageSelectionSavedAt = data.updated_at || null;
    }
  } catch (e) {
    console.warn('读取人工选择失败', e);
    manualImageSelection = new Set();
    manualImageSelectionSavedAt = null;
  }
}

function toggleManualImageSelection(url) {
  if (!url) return;
  if (manualImageSelection.has(url)) {
    manualImageSelection.delete(url);
  } else {
    manualImageSelection.add(url);
  }
  renderProductDetail();
}

function clearManualImageSelection() {
  manualImageSelection.clear();
  renderProductDetail();
}

async function saveManualImageSelection() {
  if (!selectedProduct) return;
  const productId = selectedProduct.id;
  try {
    const resp = await fetch(`/api/collection/products/${productId}/manual-image-selection`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ selected_urls: Array.from(manualImageSelection) }),
    });
    const data = await resp.json();
    if (!resp.ok || data.success === false) throw new Error(data.detail || '保存失败');
    manualImageSelectionSavedAt = data.updated_at || null;
    notify(`已保存 ${data.selected_count} 张人工选择到本地`, 'success');
    renderProductDetail();
  } catch (error) {
    notify(`保存人工选择失败：${error.message}`, 'error');
  }
}

async function runImageEvidenceAnalysis(productId, runAi = false) {
  if (!selectedProduct) return;
  const maxAiImages = getImageEvidenceMax();
  notify(runAi ? '正在让 AI 读取详情图' : '正在下载并整理图片证据', 'info');
  try {
    const response = await fetch(`/api/collection/products/${productId}/image-evidence`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ download: true, max_ai_images: maxAiImages, run_ai: runAi }),
    });
    const data = await response.json();
    if (!response.ok || data.success === false) throw new Error(data.detail || '图片证据分析失败');
    imageEvidenceResult = data;
    if (runAi) {
      const meta = getVisionStatusMeta(data.vision, data);
      notify(meta.title === 'AI 分析完成' ? 'AI 详情图分析完成' : meta.description, meta.tone === 'fail' ? 'error' : 'warning');
    } else {
      notify(data.blocker ? '图片证据已整理，但详情图不足，未启动 AI' : '图片证据已整理，详情图候选已选出', data.blocker ? 'warning' : 'success');
    }
  } catch (error) {
    notify(`图片证据分析失败：${error.message}`, 'error');
  } finally {
    renderProductDetail();
  }
}

async function runPipeline(productId) {
  if (pipelineRunning) return;
  pipelineRunning = true;
  setStep(2);
  document.getElementById('detail-body').insertAdjacentHTML('afterbegin', '<div id="pipeline-loading" class="listing-chip warn">正在分析商品</div>');
  try {
    const productResponse = await fetch(`/api/collection/products/${productId}`);
    const productData = await productResponse.json();
    if (!productResponse.ok || productData.success === false) throw new Error(productData.detail || '读取商品失败');

    const response = await fetch('/api/selection/manual/pipeline-v2', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ product: productData.product }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || data.fail_reason || '分析失败');
    pipelineResult = data;
    selectedProduct.pipeline_result = data;
    selectedProduct.sell_price_rub = data.final_recommendation?.summary?.sell_price || selectedProduct.sell_price_rub;
    notify(data.passed ? '分析完成，可以进入上架预检' : '分析完成，但未达到推荐条件', data.passed ? 'success' : 'warning');
  } catch (error) {
    notify(`分析失败：${error.message}`, 'error');
  } finally {
    pipelineRunning = false;
    renderProductDetail();
  }
}

async function runPreflight() {
  if (!selectedProduct) return;
  setStep(3);
  notify('正在生成本地上架预检包', 'info');
  try {
    const response = await fetch(`/api/listing-preflight/from-collected/${selectedProduct.id}`, { method: 'POST' });
    const data = await response.json();
    if (!response.ok || data.success === false) throw new Error(data.detail || '预检失败');
    preflightResult = data;
    notify(data.report.ready_for_high_quality_submit ? '预检通过，可执行 dry-run' : '预检发现阻断项', data.report.ready_for_high_quality_submit ? 'success' : 'warning');
  } catch (error) {
    notify(`预检失败：${error.message}`, 'error');
  } finally {
    renderProductDetail();
  }
}

function renderPreflight(result) {
  const report = result.report || {};
  const checks = report.checks || [];
  const ready = Boolean(report.ready_for_high_quality_submit);
  const dryRunDone = Boolean(preflightResult?.guarded_submit?.mode === 'dry_run');
  const dryRunSuccess = dryRunDone && !preflightResult?.guarded_submit?.error;
  const realSubmitDone = Boolean(preflightResult?.guarded_submit?.mode === 'real');

  return `
    <div class="listing-section">
      <h3>上架预检</h3>
      <div class="listing-grid">
        <div class="listing-metric"><span>商品卡评分</span><strong>${report.score ?? 0}</strong></div>
        <div class="listing-metric"><span>质量等级</span><strong>${escapeHtml(report.quality_level || 'LOW')}</strong></div>
        <div class="listing-metric"><span>可高质量提交</span><strong>${ready ? '是' : '否'}</strong></div>
      </div>
      <div class="listing-section">
        ${checks.map((check) => `
          <div class="listing-check">
            <span class="listing-chip ${check.status === 'PASS' ? 'ok' : (check.status === 'WARN' ? 'warn' : 'fail')}">${escapeHtml(check.status)}</span>
            <div>
              <strong>${escapeHtml(check.label)}</strong><br>
              <small>${escapeHtml(check.detail)}</small>
            </div>
            <small>${Number(check.points || 0)}</small>
          </div>
        `).join('')}
      </div>
      ${report.blockers?.length ? `
        <div class="listing-section">
          <h3>必须修复</h3>
          ${report.blockers.map((item) => `<div class="listing-chip fail" style="margin:0 6px 6px 0;">${escapeHtml(item)}</div>`).join('')}
        </div>
      ` : ''}
      ${preflightResult?.guarded_submit ? `
        <div class="listing-section">
          <h3>Guarded Submit 状态</h3>
          <div class="listing-meta">
            <span class="listing-chip ${preflightResult.guarded_submit.mode === 'real' ? 'ok' : 'warn'}">${escapeHtml(preflightResult.guarded_submit.mode || 'dry_run')}</span>
            <span class="listing-chip">
              Ozon API 写入: ${preflightResult.guarded_submit.ozon_write_performed ? '✓ 已执行' : '未执行'}
            </span>
            <span class="listing-chip ok">无库存变动</span>
            ${preflightResult.guarded_submit.api_result?.task_id ? `<span class="listing-chip">Task ID: ${escapeHtml(preflightResult.guarded_submit.api_result.task_id)}</span>` : ''}
          </div>
          ${preflightResult.guarded_submit.api_result ? `
            <div style="margin-top:8px;">
              <small style="color:var(--text-tertiary);">提交时间: ${escapeHtml(preflightResult.guarded_submit.submitted_at || '-')}</small>
            </div>
          ` : ''}
        </div>
      ` : ''}
      <div class="listing-actions">
        <button class="btn btn-success" onclick="confirmDryRun()" ${ready ? '' : 'disabled'}>
          <i class="fas fa-flask"></i>
          Guarded dry-run
        </button>
        <button class="btn btn-primary" onclick="confirmRealSubmit()" ${dryRunSuccess && !realSubmitDone ? '' : 'disabled'} title="dry-run 成功后可正式上架">
          <i class="fas fa-cloud-upload-alt"></i>
          正式上架到 Ozon
        </button>
        <button class="btn btn-secondary" onclick="togglePayload()">
          <i class="fas fa-code"></i>
          查看 payload
        </button>
      </div>
      <pre id="payload-view" class="listing-code hidden">${
        escapeHtml(JSON.stringify(result.payload || {}, null, 2))
      }</pre>
      <div id="real-submit-confirm" class="listing-section" style="display:none;">
        <h3>确认正式上架</h3>
        <p style="color:var(--text-secondary);font-size:13px;margin-bottom:12px;">
          正式上架将调用 Ozon API 创建商品卡。<strong>不会自动设置库存</strong>，需你在 Ozon Seller 后台手动设置。
        </p>
        <div class="listing-meta" style="margin-bottom:12px;">
          <span class="listing-chip warn">⚠️ 确认令牌</span>
        </div>
        <code style="display:block;padding:8px 12px;background:rgba(0,0,0,0.2);border-radius:6px;margin-bottom:12px;font-size:12px;">
          CREATE_CARD:${escapeHtml(preflightResult?.run_id || '')}
        </code>
        <div class="listing-actions">
          <button class="btn btn-success" onclick="executeRealSubmit()">
            <i class="fas fa-check"></i>
            确认上架
          </button>
          <button class="btn btn-ghost" onclick="cancelRealSubmit()">
            取消
          </button>
        </div>
      </div>
    </div>
  `;
}

function togglePayload() {
  const el = document.getElementById('payload-view');
  if (el) el.classList.toggle('hidden');
}

function toggleAuxiliaryPanel(contentId, button) {
  const content = document.getElementById(contentId);
  if (!content) return;
  const expanded = content.hasAttribute('hidden');
  if (expanded) {
    content.removeAttribute('hidden');
  } else {
    content.setAttribute('hidden', '');
  }
  if (button) {
    button.setAttribute('aria-expanded', String(expanded));
  }
}

function confirmRealSubmit() {
  const el = document.getElementById('real-submit-confirm');
  if (el) el.style.display = 'block';
}

function cancelRealSubmit() {
  const el = document.getElementById('real-submit-confirm');
  if (el) el.style.display = 'none';
}

async function executeRealSubmit() {
  if (!preflightResult?.run_id) return;
  setStep(5);
  const confirmation = `CREATE_CARD:${preflightResult.run_id}`;
  try {
    const response = await fetch(`/api/listing-preflight/${preflightResult.run_id}/guarded-submit`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode: 'real', confirmation }),
    });
    const data = await response.json();
    if (!response.ok || data.success === false) {
      const detail = data.detail?.message || data.detail || 'real submit failed';
      throw new Error(detail);
    }
    notify('商品已成功上架到 Ozon！请在 Ozon Seller 后台设置库存。', 'success');
    preflightResult.guarded_submit = data;
    renderProductDetail();
  } catch (error) {
    notify(`上架失败：${error.message}`, 'error');
  }
}

async function confirmDryRun() {
  if (!preflightResult?.run_id) return;
  setStep(4);
  try {
    const response = await fetch(`/api/listing-preflight/${preflightResult.run_id}/guarded-submit`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode: 'dry_run' }),
    });
    const data = await response.json();
    if (!response.ok || data.success === false) {
      const detail = data.detail?.message || data.detail || 'guarded dry-run failed';
      throw new Error(detail);
    }
    notify('Guarded dry-run completed. No Ozon write and no stock mutation.', 'success');
    preflightResult.guarded_submit = data;
    renderProductDetail();
  } catch (error) {
    notify(`dry-run 失败：${error.message}`, 'error');
  }
}
