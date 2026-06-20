// ─── 1688商品采集器 v3.0 ───
// 基于真实1688页面结构分析优化

(function() {
  var COLLECTOR_BUILD_TAG = 'detail-image-fix-20260613';
  if (window.__ozonCollectorContentReady) {
    console.log('[采集器 v3.0] 内容脚本已就绪，跳过重复注入');
    return;
  }
  window.__ozonCollectorContentLoaded = true;
  window.__ozonCollectorBuildTag = COLLECTOR_BUILD_TAG;

  function _hasMeaningfulCollectionValue(value) {
    if (value === undefined || value === null) return false;
    if (typeof value === 'string') {
      var trimmed = value.trim();
      return trimmed !== '' && trimmed !== '[]' && trimmed !== '"[]"';
    }
    if (Array.isArray(value)) return value.length > 0;
    if (typeof value === 'number') return value > 0;
    return true;
  }

  function _sleep(ms) {
    return new Promise(function(resolve) { setTimeout(resolve, ms); });
  }

  var ALI_DETAIL_ENDPOINTS = [
    'http://127.0.0.1:8000/api/collection/1688-detail/',
    'http://localhost:8000/api/collection/1688-detail/',
    'http://127.0.0.1:8001/api/collection/1688-detail/',
    'http://localhost:8001/api/collection/1688-detail/',
  ];

  function getPayloadSize(productData) {
    try {
      return JSON.stringify(productData || {}).length;
    } catch(e) {
      return 0;
    }
  }

  function _mergeFreshCollectionProduct(existing, fresh) {
    var merged = Object.assign({}, existing || {});
    Object.keys(fresh || {}).forEach(function(key) {
      var freshValue = fresh[key];
      if (_hasMeaningfulCollectionValue(freshValue) || !_hasMeaningfulCollectionValue(merged[key])) {
        merged[key] = freshValue;
      }
    });

    ['id', 'collectedAt', 'sell_price_rub', 'logistics_type', 'fulfillment'].forEach(function(key) {
      if (_hasMeaningfulCollectionValue(existing && existing[key]) && !_hasMeaningfulCollectionValue(fresh && fresh[key])) {
        merged[key] = existing[key];
      }
    });
    merged.url_1688 = normalize1688Url(merged.url_1688 || merged.url || '');
    merged.url = merged.url_1688 || merged.url || '';
    merged.collectedAt = (existing && existing.collectedAt) || new Date().toISOString();
    merged.updatedAt = new Date().toISOString();
    return merged;
  }

  function _diagnoseProductData(productData) {
    var missing = [];
    var weak = [];
    if (!productData.name) missing.push('name');
    if (!productData.url_1688) missing.push('url_1688');
    if (!productData.price_cny || productData.price_cny <= 0) missing.push('price_cny');
    if (!productData.length_cm || !productData.width_cm || !productData.height_cm) weak.push('dimensions');
    if (!productData.page_html) weak.push('page_html');
    if (!productData.api_data) weak.push('api_data');
    if (!productData.main_image && (!productData.images || productData.images.length === 0)) weak.push('image');
    return { missing: missing, weak: weak };
  }

  function _syncToBackend(productData, btn) {
    function markSuccess(result) {
      console.log('[采集] 后端同步成功:', result);
      btn.innerHTML = '✅ 已同步!';
      btn.style.background = '#10b981';
      btn.style.pointerEvents = '';
      btn.title = '已写入平台库 | product_id=' + (result.product_id || '');
      openFloatingImageSelection(productData, result);
    }

    function markFailure(result) {
      var errMsg = formatBackendSyncError(result);
      btn.innerHTML = '⚠️ 同步失败';
      btn.style.background = '#ef4444';
      btn.title = '点击重试 | ' + errMsg;
      btn.onclick = function() {
        btn.innerHTML = '⏳ 重试中...';
        btn.style.background = '#3b82f6';
        _syncToBackend(productData, btn);
      };
      console.log('[采集] 后端同步失败:', result);
    }

    try {
      console.log('[采集] sync diagnostics:', _diagnoseProductData(productData));
      chrome.runtime.sendMessage({ type: 'SYNC_TO_BACKEND', productData: productData }, function(syncResult) {
        var runtimeError = chrome.runtime && chrome.runtime.lastError ? chrome.runtime.lastError.message : '';
        if (syncResult && syncResult.success) {
          markSuccess(syncResult);
        } else {
          var backgroundResult = syncResult || {
            success: false,
            error: runtimeError || 'background_no_response',
            status: 0,
            attempts: [],
            payload_size: getPayloadSize(productData),
          };
          console.log('[采集] 后台同步失败:', backgroundResult);
          markFailure(backgroundResult);
        }
      });
    } catch(e) {
      console.log('[采集] 同步异常:', e.message);
      markFailure({
        success: false,
        error: e.message,
        status: 0,
        attempts: [],
        payload_size: getPayloadSize(productData),
      });
    }
  }

  'use strict';

  console.log('[采集器 v3.0] 内容脚本已加载');


  // ═══════════════════════════════════════════════════════
  // 工具函数
  // ═══════════════════════════════════════════════════════

  function normalize1688Url(url) {
    try {
      var parsed = new URL(url || window.location.href);
      var offerMatch = parsed.href.match(/\/offer\/(\d+)\.html/i);
      if (offerMatch) return 'https://detail.1688.com/offer/' + offerMatch[1] + '.html';
      parsed.hash = '';
      parsed.search = '';
      return parsed.href;
    } catch(e) {
      return url || window.location.href;
    }
  }

  function formatBackendSyncError(result) {
    if (!result) return '已采到插件本地，但没有写入平台库：后台无响应';
    var detail = result.error || result.message || result.status || '未知错误';
    if (result.endpoint) detail += ' | endpoint=' + result.endpoint;
    if (result.status !== undefined) detail += ' | status=' + result.status;
    if (result.payload_size) detail += ' | payload=' + result.payload_size;
    if (result.attempts && result.attempts.length) {
      detail += ' | attempts=' + result.attempts.map(function(attempt) {
        return (attempt.endpoint || '') + ':' + (attempt.status || 0);
      }).join(',');
    }
    return '已采到插件本地，但没有写入平台库：' + detail;
  }

  function parseDimensionNumber(value, unit) {
    var num = parseFloat(value);
    if (!num || num <= 0) return 0;
    unit = (unit || 'cm').toLowerCase();
    if (unit === 'mm' || unit === '毫米') return Math.round((num / 10) * 100) / 100;
    if (unit === 'm' || unit === '米') return Math.round((num * 100) * 100) / 100;
    return Math.round(num * 100) / 100;
  }

  function parseDimensionsFromText(text) {
    text = (text || '').replace(/\s+/g, ' ');
    if (!text) return {};

    var tableMatch = text.match(/长\s*\(?cm\)?\s*宽\s*\(?cm\)?\s*高\s*\(?cm\)?[^0-9]{0,80}(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)/i);
    if (tableMatch) {
      return {
        length: parseDimensionNumber(tableMatch[1], 'cm'),
        width: parseDimensionNumber(tableMatch[2], 'cm'),
        height: parseDimensionNumber(tableMatch[3], 'cm')
      };
    }

    var tripletMatch = text.match(/(?:包装尺寸|尺寸|规格|package\s*size|dimensions?)\s*[:：=]?\s*(\d+(?:\.\d+)?)\s*(mm|cm|毫米|厘米|m|米)?\s*[xX*×]\s*(\d+(?:\.\d+)?)\s*(mm|cm|毫米|厘米|m|米)?\s*[xX*×]\s*(\d+(?:\.\d+)?)\s*(mm|cm|毫米|厘米|m|米)?/i);
    if (tripletMatch) {
      var unit = tripletMatch[6] || tripletMatch[4] || tripletMatch[2] || 'cm';
      return {
        length: parseDimensionNumber(tripletMatch[1], unit),
        width: parseDimensionNumber(tripletMatch[3], unit),
        height: parseDimensionNumber(tripletMatch[5], unit)
      };
    }

    function labeled(labels) {
      var pattern = new RegExp('(?:' + labels + ')\\s*[:：=]?\\s*(\\d+(?:\\.\\d+)?)\\s*(mm|cm|毫米|厘米|m|米)?', 'i');
      var match = text.match(pattern);
      return match ? parseDimensionNumber(match[1], match[2] || 'cm') : 0;
    }
    var length = labeled('length|长|长度');
    var width = labeled('width|宽|宽度');
    var height = labeled('height|高|高度');
    if (length && width && height) return { length: length, width: width, height: height };
    return {};
  }

  function extractDimensions() {
    var chunks = [];
    try {
      document.querySelectorAll('table').forEach(function(tbl) {
        chunks.push(tbl.innerText || tbl.textContent || '');
      });
      ['[class*="weight"]', '[class*="spec"]', '[class*="detail"]', '[class*="attribute"]', '[class*="param"]'].forEach(function(sel) {
        document.querySelectorAll(sel).forEach(function(el) {
          chunks.push(el.innerText || el.textContent || '');
        });
      });
      chunks.push(document.body ? (document.body.innerText || '') : '');
    } catch(e) {}
    return parseDimensionsFromText(chunks.join('\n'));
  }

  // 从多个span组合的元素中提取文本
  function extractTextFromSpans(el) {
    if (!el) return '';
    const spans = el.querySelectorAll('span');
    if (spans.length > 0) {
      return Array.from(spans).map(s => s.textContent.trim()).join('');
    }
    return el.textContent.trim();
  }

  // 提取数字
  function extractNumber(text) {
    if (!text) return 0;
    // 处理 "+" 号
    const clean = text.replace('+', '');
    const match = clean.match(/[\d.]+/);
    return match ? parseFloat(match[0]) : 0;
  }

  // ═══════════════════════════════════════════════════════
  // SKU API 拦截器
  // ═══════════════════════════════════════════════════════
  function interceptSkuApi() {
    window.__ozon_captured_sku_api = [];

    // 拦截 XMLHttpRequest
    var origOpen = XMLHttpRequest.prototype.open;
    var origSend = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.open = function(method, url) {
      this.__ozon_url = typeof url === 'string' ? url : (url || '');
      return origOpen.apply(this, arguments);
    };
    XMLHttpRequest.prototype.send = function() {
      var xhr = this;
      var url = xhr.__ozon_url || '';
      xhr.addEventListener('load', function() {
        if (url.indexOf('h5api.m.1688.com') >= 0 || url.indexOf('/offer/') > -1 || url.indexOf('mtop.ali') >= 0) {
          try {
            var data = JSON.parse(xhr.responseText);
            if (data) {
              console.log('[采集] XHR已捕获:', url.substring(0, 80));
              window.__ozon_captured_sku_api.push({
                url: url,
                data: xhr.responseText.substring(0, 30000),
                ts: Date.now()
              });
            }
          } catch(e) {}
        }
      });
      return origSend.apply(this, arguments);
    };

    // 拦截 fetch
    if (window.fetch) {
      var origFetch = window.fetch;
      window.fetch = function(input, init) {
        var url = typeof input === 'string' ? input : (input && input.url) || '';
        return origFetch.apply(this, arguments).then(function(response) {
          if (url.indexOf('h5api.m.1688.com') >= 0 || url.indexOf('/offer/') > -1 || url.indexOf('mtop.ali') >= 0) {
            var clone = response.clone();
            clone.text().then(function(text) {
              window.__ozon_captured_sku_api.push({
                url: url,
                data: text.substring(0, 30000),
                ts: Date.now()
              });
            }).catch(function(){});
          }
          return response;
        });
      };
    }
    console.log('[采集] SKU API拦截器已安装');
  }

  // ═══════════════════════════════════════════════════════
  // 1. 商品标题采集
  // ═══════════════════════════════════════════════════════
  function extractTitle() {
    console.log('[采集] 开始采集商品标题...');

        const selectors = [
      '.module-od-title h1',
      '.title-content h1',
      'h1[data-spm-anchor-id*="productTitle"]',
      '.offer-detail-title, #offer-detail-title',
    ];
    for (const sel of selectors) {
      const el = document.querySelector(sel);
      if (el) {
        const text = el.textContent.trim();
        if (text && text.length > 5 && text.length < 200) {
          console.log('[采集] 标题:', text.substring(0, 50));
          return text;
        }
      }
    }
    const allH1s = document.querySelectorAll('h1');
    for (const h1 of allH1s) {
      const text = h1.textContent.trim();
      if (text.length >= 10 && text.length < 200 && !text.includes('有限公司') && !text.includes('店铺')) {
        console.log('[采集] 标题(回退):', text.substring(0, 50));
        return text;
      }
    }
    console.log('[采集] 标题采集失败');
    return '1688商品';
  }

  // ═══════════════════════════════════════════════════════
  // 2. 价格采集
  // ═══════════════════════════════════════════════════════
  function extractPrice() {
    console.log('[采集] 开始采集价格...');
    let price = 0;
    let priceRange = { min: 0, max: 0 };
    const allPrices = [];
    const mainSelectors = ['.price-info', '.price-comp', '.od-price-container'];
    for (const sel of mainSelectors) {
      const el = document.querySelector(sel);
      if (el) {
        var text = extractTextFromSpans(el);
        var nums = text.match(/[\d.]+/g);
        if (nums) {
          var parsed = nums.map(parseFloat).filter(function(n){return n>0&&n<100000;});
          if (parsed.length > 0) {
            price = Math.max.apply(null, parsed);
            parsed.forEach(function(n){if(!allPrices.includes(n))allPrices.push(n);});
            break;
          }
        }
      }
    }
    document.querySelectorAll('.offer-price').forEach(function(el) {
      const num = extractNumber(extractTextFromSpans(el));
      if (num > 0 && num < 10000) allPrices.push(num);
    });
    if (allPrices.length > 1) {
      allPrices.sort(function(a,b){return a-b;});
      var refPrice = price || allPrices[Math.floor(allPrices.length/2)];
      var filtered = allPrices.filter(function(p) { return p >= refPrice * 0.2 && p <= refPrice * 10; });
      if (filtered.length >= 2) { priceRange.min = Math.min(...filtered); priceRange.max = Math.max(...filtered); }
      else { priceRange.min = Math.min(...allPrices); priceRange.max = Math.max(...allPrices); }
    } else if (allPrices.length === 1) {
      priceRange.min = priceRange.max = allPrices[0];
    }
    console.log('[采集] 最终价格:', price, '区间:', priceRange.min, '-', priceRange.max);
    return { price, priceRange };
  }

  // ═══════════════════════════════════════════════════════
  // 3. 重量采集
  // ═══════════════════════════════════════════════════════
  function extractWeight() {
    console.log('[采集] 开始采集重量...');
    let weight = 0;
    let weightText = '';
    let dimensions = {};
    let skuWeights = [];  // SKU级重量数组

    // Priority 1: 商品件重尺/包装表 only records evidence in api_data.
    // It can be box/package/merchant total weight, so never write weight_g/sku_weights from it.
    try {
      var allTables = document.querySelectorAll('table');
      for (var ti = 0; ti < allTables.length; ti++) {
        var tbl = allTables[ti];
        var rows = tbl.querySelectorAll('tr');
        
        if (rows.length >= 2) {
          var headerRow = rows[0];
          var headers = headerRow.querySelectorAll('th, td');
          var headerTexts = [];
          for (var hi = 0; hi < headers.length; hi++) {
            headerTexts.push(headers[hi].textContent.trim());
          }
          
          // 表头必须包含"重量(g)"或"重量"
          var hasWeightHeader = false;
          var weightColIndex = -1;
          for (var hi = 0; hi < headerTexts.length; hi++) {
            if (/重量\s*\(?g\)?/i.test(headerTexts[hi])) {
              hasWeightHeader = true;
              weightColIndex = hi;
              break;
            }
          }
          
          if (hasWeightHeader) {
            var foundWeights = [];
            for (var ri = 1; ri < rows.length; ri++) {
              var dataRow = rows[ri];
              var cells = dataRow.querySelectorAll('td');
              if (cells.length >= 2) {
                // 取重量列（通常是最后一列或weightColIndex）
                var targetCol = weightColIndex >= 0 && weightColIndex < cells.length ? weightColIndex : cells.length - 1;
                var cellText = cells[targetCol].textContent.trim();
                var numMatch = cellText.match(/^(\d+(?:\.\d+)?)$/);
                if (numMatch) {
                  var val = parseFloat(numMatch[1]);
                  if (val >= 5 && val <= 10000) {
                    foundWeights.push(val);
                  }
                }
              }
            }
            
            if (foundWeights.length > 0) {
              console.log('[采集] 件重尺重量仅作为风险证据，不写入商品重量:', foundWeights);
              break;
            }
          }
        }
      }
    } catch(e) { console.log('[采集] 件重尺读取失败:', e.message); }

    // Priority 2: window.context product page info only.
    // productPackInfo.unitWeight can be packaging/box/merchant total weight on 1688;
    // keep it in api_data evidence, but do not write it as product weight.
    if (!weightText) {
    try {
      var ctxData = window.context && window.context.result && window.context.result.data;
      if (ctxData) {
        var ppi = ctxData.productDetailModule && ctxData.productDetailModule.productPageInfo;
        if (!weightText && ppi && ppi.pieceWeightScale && ppi.pieceWeightScale.pieceWeightScaleInfo) {
          var pwsList = ppi.pieceWeightScale.pieceWeightScaleInfo;
          if (pwsList.length > 0 && pwsList[0].weight) {
            var w = parseFloat(pwsList[0].weight);
            if (w > 5 && w < 50000) {
              weight = w;
              weightText = weight + 'g (context)';
            }
          }
        }
      }
    } catch(e) {}
    }

    // Priority 3: labeled product facts rendered as plain detail text.
    if (!weightText) {
      try {
        var weightChunks = [];
        document.querySelectorAll('table, [class*="weight"], [class*="spec"], [class*="detail"], [class*="attribute"], [class*="param"]').forEach(function(el) {
          var txt = (el.innerText || el.textContent || '').trim();
          if (txt) weightChunks.push(txt);
        });
        var weightFactText = weightChunks.join('\n').replace(/\s+/g, ' ');
        var riskyWeightContext = /(productPackInfo|unitWeight|包装信息|商品件重尺|箱装|箱规|装箱|总量|总重|箱重|整箱|体积重)/i;
        var labeledWeightMatch = weightFactText.match(/(?:产品净重|单品净重|净重|单品毛重|毛重|单重|件重|netWeight|grossWeight|pieceWeight)\s*(?:\(\s*(g|kg|克|千克|公斤)\s*\))?\s*[:：=]?\s*(\d+(?:\.\d+)?)\s*(g|kg|克|千克|公斤)?/i);
        if (!labeledWeightMatch && !riskyWeightContext.test(weightFactText)) {
          labeledWeightMatch = weightFactText.match(/(?:产品重量|重量|weight)\s*(?:\(\s*(g|kg|克|千克|公斤)\s*\))?\s*[:：=]?\s*(\d+(?:\.\d+)?)\s*(g|kg|克|千克|公斤)?/i);
        }
        if (labeledWeightMatch) {
          var weightUnit = (labeledWeightMatch[3] || labeledWeightMatch[1] || 'g').toLowerCase();
          var parsedWeight = parseFloat(labeledWeightMatch[2]);
          if (weightUnit === 'kg' || weightUnit === '千克' || weightUnit === '公斤') parsedWeight = parsedWeight * 1000;
          if (parsedWeight >= 5 && parsedWeight <= 50000) {
            weight = Math.round(parsedWeight);
            weightText = weight + 'g (详情重量标签)';
            skuWeights = [weight];
            console.log('[采集] 从详情重量标签提取重量:', weight);
          }
        }
      } catch(e) { console.log('[采集] 详情重量标签读取失败:', e.message); }
    }

    dimensions = extractDimensions();
    if (dimensions.length && dimensions.width && dimensions.height) {
      console.log('[采集] 从页面提取尺寸:', dimensions);
    }

    console.log('[采集] 最终重量:', weight, 'g', weightText, 'SKU重量:', skuWeights);
    return { weight: weight, weightText: weightText, dimensions: dimensions, skuWeights: skuWeights };
  }

  // ═══════════════════════════════════════════════════════
  // 4. 运费采集
  // ═══════════════════════════════════════════════════════
  function extractShipping() {
    console.log('[采集] 开始采集运费...');
    let shippingFee = -1;
    let shippingText = '';
    let isFreeShipping = false;
    let shipFrom = '';
    const feeEls = document.querySelectorAll('[class*="freight"], [class*="postage"], [class*="shipping"], .item-price-delivery');
    feeEls.forEach(function(el) {
      const text = el.textContent.trim();
      if (text.includes('运费')) {
        shippingText = text;
        const match = text.match(/[¥￥](\d+(\.\d+)?)/);
        if (match) shippingFee = parseFloat(match[1]);
        if (text.includes('包邮') || text.includes('免运费')) isFreeShipping = true;
        const fromMatch = text.match(/(?:从|发货地|发货)[：:]*\s*([^\s，,]+)/);
        if (fromMatch) shipFrom = fromMatch[1];
      }
    });
    if (shippingFee === -1) {
      const pageText = document.body.innerText;
      const m = pageText.match(/运费[：:]*\s*[¥￥]?\s*(\d+(\.\d+)?)/);
      if (m) shippingFee = parseFloat(m[1]);
      if (/包邮/.test(pageText)) isFreeShipping = true;
    }
    console.log('[采集] 运费:', shippingFee, '元');
    return { shippingFee, shippingText, isFreeShipping, shipFrom };
  }

  // ═══════════════════════════════════════════════════════
  // 5. 主图与图片采集
  // ═══════════════════════════════════════════════════════
  function extractImages() {
    console.log('[采集] 开始采集图片...');
    let mainImage = '';
    let images = [];
    const seen = new Set();
    const gallerySelectors = ['.sm-gallery img', '[class*="gallery"] img', '[class*="magnifier"] img', '[class*="preview"] img', '.offer-detail-main-img'];
    for (const sel of gallerySelectors) {
      const imgs = document.querySelectorAll(sel);
      if (imgs.length > 0) {
        imgs.forEach(function(img) {
          let src = img.src || img.dataset.src;
          if (src && !src.includes('placeholder')) {
            src = src.replace('_.webp', '').replace('.webp', '');
            if (!seen.has(src)) { seen.add(src); images.push(src); if (!mainImage) mainImage = src; }
          }
        });
        if (images.length > 0) break;
      }
    }
    images = [...new Set(images)].slice(0, 20);
    console.log('[采集] 最终图片数量:', images.length);
    return { images, mainImage };
  }

  // ═══════════════════════════════════════════════════════
  // 6. 供应商采集
  // ═══════════════════════════════════════════════════════
  function extractSupplier() {
    console.log('[采集] 开始采集供应商...');
    const selectors = ['[class*="supplier"] a, [class*="supplier"] span', '[class*="company"] a', '.company-name a', 'a[href*="seller"]', '[class*="shop"] a'];
    for (const sel of selectors) {
      const el = document.querySelector(sel);
      if (el) {
        const text = el.textContent.trim();
        if (text && text.length > 2 && text.length < 100) { console.log('[采集] 供应商:', text); return text; }
      }
    }
    const pageText = document.body.innerText;
    const match = pageText.match(/([一-鿿]{2,}(?:有限公司|厂|店|行|商贸|经营部))/);
    if (match) { console.log('[采集] 供应商(文本):', match[1]); return match[1]; }
    return '';
  }

  // ═══════════════════════════════════════════════════════
  // 7. 店铺信息采集
  // ═══════════════════════════════════════════════════════
  function extractShopInfo() {
    const shopInfo = { name: '', category: '', year: '', returnRate: '', serviceScore: '', shipPunctuality: '' };
    try {
      const el = document.querySelector('.shop-category-name');
      if (el) shopInfo.category = el.textContent.replace('主营：', '').trim();
    } catch(e) {}
    return shopInfo;
  }

  // ═══════════════════════════════════════════════════════
  // 8. 类目采集
  // ═══════════════════════════════════════════════════════
  function extractCategory() {
    console.log('[采集] 开始采集团类目...');
    const selectors = ['.shop-category-name', '[class*="crumb"] a:last-child', '[class*="breadcrumb"] a:last-child'];
    for (const sel of selectors) {
      const el = document.querySelector(sel);
      if (el) {
        const text = el.textContent.replace('主营：', '').trim();
        if (text && text.length > 1 && text.length < 50) { console.log('[采集] 类目:', text); return text; }
      }
    }
    return '';
  }

  // ═══════════════════════════════════════════════════════
  // 9.1 检测用户已选择的SKU（关键！解决主图不匹配问题）
  // ═══════════════════════════════════════════════════════
  function detectUserSelectedSku() {
    console.log('[采集] 检测用户是否已选择SKU...');

    try {
      // 方法1：检测1688页面上被选中的SKU选项
      // 1688的SKU选择机制：用户在数量输入框中输入数量才算真正选择
      var skuItems = document.querySelectorAll('.expand-view-item, .sku-item, .obj-sku-item');
      for (var i = 0; i < skuItems.length; i++) {
        var item = skuItems[i];
        // 检查是否有数量输入（value > 0）
        // 1688使用ant-input-number-input类
        var input = item.querySelector('.ant-input-number-input, input[type=text], input[type=number]');
        if (input) {
          var value = parseInt(input.value) || 0;
          if (value > 0) {
            var skuName = item.textContent.trim().split(/[\n\t]/)[0].substring(0, 100);
            // 提取价格
            var priceMatch = item.textContent.match(/[¥￥]([\d.]+)/);
            var price = priceMatch ? parseFloat(priceMatch[1]) : 0;
            console.log('[采集] 找到用户选择的SKU（通过数量）:', skuName.substring(0,30), '数量:', value, '价格:', price);
            return {
              name: skuName,
              price: price,
              index: -1,
              element: item
            };
          }
        }
      }

      // 方法1.5：检查是否有任何视觉选中标记（border/outline变化）
      for (var i = 0; i < skuItems.length; i++) {
        var item = skuItems[i];
        var style = window.getComputedStyle(item);
        // 检查是否有明显的边框或轮廓变化
        if (style.borderWidth !== '0px' || style.outlineWidth !== '0px') {
          var skuName = item.textContent.trim().split(/[\n\t]/)[0].substring(0, 100);
          var priceMatch = item.textContent.match(/[¥￥](\d+(?:\.\d+)?)/);
          var price = priceMatch ? parseFloat(priceMatch[1]) : 0;
          console.log('[采集] 找到用户选择的SKU（通过样式）:', skuName.substring(0,30));
          return {
            name: skuName,
            price: price,
            index: -1,
            element: item
          };
        }
      }

      // 方法2：检测页面URL中的SKU参数（有些1688页面会在URL中记录选择的SKU）
      var urlParams = new URLSearchParams(window.location.search);
      var skuId = urlParams.get('skuId') || urlParams.get('sku_id') || urlParams.get('specId');
      if (skuId) {
        console.log('[采集] URL中发现SKU参数:', skuId);
        // 从页面数据中查找对应的SKU名称和价格
        var skuData = findSkuById(skuId);
        if (skuData) {
          return skuData;
        }
      }

      // 方法3：检测window.__INIT_DATA中的当前选中SKU
      try {
        var initData = window.__INIT_DATA;
        if (initData && initData.globalData && initData.globalData.skuInfoMap) {
          var skuMap = initData.globalData.skuInfoMap;
          // 查找是否有默认选中的SKU
          for (var k in skuMap) {
            var sku = skuMap[k];
            if (sku.selected || sku.isSelected || sku.canBook) {
              console.log('[采集] __INIT_DATA中发现选中SKU:', k.substring(0,30));
              return {
                name: k,
                price: parseFloat(sku.price || sku.salePrice || 0),
                index: -1
              };
            }
          }
        }
      } catch(e) {}

      // 方法4：检测价格区域显示的当前价格（用户选择SKU后价格会更新）
      // 这是最可靠的方法！用户点击SKU后，页面价格会实时更新
      var currentPriceEl = document.querySelector('.price-value, .price-now, [class*="price"][class*="current"], .price-comp .value, .price-text');
      if (currentPriceEl) {
        var priceText = currentPriceEl.textContent.trim();
        var priceMatch = priceText.match(/[\d.]+/);
        if (priceMatch) {
          var currentPrice = parseFloat(priceMatch[0]);
          if (currentPrice > 0) {
            console.log('[采集] 检测到当前显示价格:', currentPrice);
            // 尝试找到匹配这个价格的SKU名称
            var matchedSku = findSkuByPrice(currentPrice);
            if (matchedSku) {
              console.log('[采集] 从当前价格推断SKU:', matchedSku.name.substring(0,30));
              return matchedSku;
            }
          }
        }
      }

      // 方法5：直接读取window.__INIT_DATA中的当前选中SKU（最准确）
      try {
        var initData = window.__INIT_DATA;
        if (initData && initData.globalData && initData.globalData.skuInfoMap) {
          var skuMap = initData.globalData.skuInfoMap;
          // 查找是否有默认选中的SKU
          for (var k in skuMap) {
            var sku = skuMap[k];
            // 检查各种可能的选中标记
            if (sku.selected || sku.isSelected || sku.canBook || sku.booked) {
              console.log('[采集] __INIT_DATA中发现选中SKU:', k.substring(0,30));
              return {
                name: k,
                price: parseFloat(sku.price || sku.salePrice || 0),
                index: -1
              };
            }
          }
        }
      } catch(e) {}

    } catch(e) {
      console.log('[采集] 用户SKU检测失败:', e.message);
    }

    console.log('[采集] 未检测到用户选择的SKU');
    return null;
  }

  // 从SKU元素提取价格
  function extractPriceFromSkuElement(el) {
    try {
      // 向上查找价格元素
      var parent = el.parentElement;
      for (var i = 0; i < 5 && parent; i++) {
        var priceEl = parent.querySelector('[class*="price"]');
        if (priceEl) {
          var match = priceEl.textContent.match(/[\d.]+/);
          if (match) return parseFloat(match[0]);
        }
        parent = parent.parentElement;
      }
    } catch(e) {}
    return 0;
  }

  // 根据SKU ID查找SKU信息
  function findSkuById(skuId) {
    try {
      var initData = window.__INIT_DATA;
      if (initData && initData.globalData && initData.globalData.skuInfoMap) {
        var skuMap = initData.globalData.skuInfoMap;
        for (var k in skuMap) {
          var sku = skuMap[k];
          if (sku.skuId === skuId || sku.specId === skuId) {
            return {
              name: k,
              price: parseFloat(sku.price || sku.salePrice || 0),
              index: -1
            };
          }
        }
      }
    } catch(e) {}
    return null;
  }

  // 根据价格查找SKU
  function findSkuByPrice(targetPrice) {
    try {
      var skuMap = null;

      // 方法1：从window.__INIT_DATA获取
      var initData = window.__INIT_DATA;
      if (initData && initData.globalData && initData.globalData.skuInfoMap) {
        skuMap = initData.globalData.skuInfoMap;
      }

      // 方法2：从HTML中提取
      if (!skuMap) {
        try {
          var html = document.body.innerHTML;
          if (html.indexOf('skuInfoMap') !== -1) {
            var braceCount = 0, startPos = html.indexOf('"skuInfoMap"');
            var jsonStart = html.indexOf('{', startPos + 11);
            for (var ji = jsonStart; ji < html.length; ji++) {
              if (html[ji] === '{') braceCount++;
              if (html[ji] === '}') braceCount--;
              if (braceCount === 0) {
                var fullJson = html.substring(jsonStart, ji + 1);
                skuMap = JSON.parse(fullJson);
                console.log('[采集] findSkuByPrice: 从HTML提取到', Object.keys(skuMap).length, '个SKU');
                break;
              }
            }
          }
        } catch(e) {}
      }

      if (skuMap) {
        var candidates = [];
        for (var k in skuMap) {
          var sku = skuMap[k];
          var price = parseFloat(sku.price || sku.salePrice || sku.discountPrice || 0);
          // 价格匹配（允许0.5元误差）
          if (Math.abs(price - targetPrice) < 0.5) {
            candidates.push({
              name: k,
              price: price,
              index: -1
            });
          }
        }
        console.log('[采集] findSkuByPrice: 找到', candidates.length, '个匹配价格', targetPrice, '的SKU');
        // 如果只有一个匹配，返回它
        if (candidates.length === 1) return candidates[0];
        // 如果有多个，返回第一个非引流款
        var keywords = ['配件','补差价','运费','赠品','样品','包装','替换装','小号','mini'];
        for (var i = 0; i < candidates.length; i++) {
          var isYinliu = false;
          for (var j = 0; j < keywords.length; j++) {
            if (candidates[i].name.indexOf(keywords[j]) !== -1) {
              isYinliu = true;
              break;
            }
          }
          if (!isYinliu) return candidates[i];
        }
        return candidates[0];
      }
    } catch(e) {
      console.log('[采集] findSkuByPrice失败:', e.message);
    }
    return null;
  }

  // ═══════════════════════════════════════════════════════
  // 9.2 SKU规格采集（主图匹配 + 用户选择检测）
  // ═══════════════════════════════════════════════════════
  function extractSkuOptions() {
    console.log('[采集] 开始采集SKU（主图匹配 + 用户选择检测）...');

    var skuOptions = [];
    var skuPrices = [];
    var skuImages = [];
    var mainSkuIndex = -1;
    var mainSkuName = '';
    var mainSkuPrice = 0;
    var needsManualSelection = false; // 标记是否需要手动选择

    // ★ 新增：检测用户是否已在页面上选择了SKU
    var userSelectedSku = detectUserSelectedSku();

    // ★ 新增：如果检测失败，尝试从页面当前价格推断
    if (!userSelectedSku) {
      try {
        // 直接读取页面上显示的价格（用户选择SKU后价格会实时更新）
        var priceSelectors = [
          '.price-value',
          '.price-now',
          '.price-text',
          '.price-comp .value',
          '.price-container .value',
          '[class*="price"]',
          '.od-price-container .price'
        ];
        for (var pi = 0; pi < priceSelectors.length; pi++) {
          var priceEl = document.querySelector(priceSelectors[pi]);
          if (priceEl) {
            var priceText = priceEl.textContent.trim();
            // 提取数字价格
            var priceMatch = priceText.match(/(\d+(?:\.\d+)?)/);
            if (priceMatch) {
              var currentPrice = parseFloat(priceMatch[1]);
              if (currentPrice > 0 && currentPrice < 10000) {
                console.log('[采集] 从页面检测到当前价格:', currentPrice, '选择器:', priceSelectors[pi]);
                // 用这个价格去匹配SKU
                userSelectedSku = findSkuByPrice(currentPrice);
                if (userSelectedSku) {
                  console.log('[采集] ★ 通过当前价格推断用户选择的SKU:', userSelectedSku.name.substring(0,30));
                  break;
                }
              }
            }
          }
        }
      } catch(e) {
        console.log('[采集] 当前价格检测失败:', e.message);
      }
    }

    if (userSelectedSku) {
      console.log('[采集] ★ 用户已手动选择SKU:', userSelectedSku.name.substring(0,30), '价格:', userSelectedSku.price);
      mainSkuName = userSelectedSku.name;
      mainSkuPrice = userSelectedSku.price;
      mainSkuIndex = userSelectedSku.index;
      needsManualSelection = false; // 用户已选择，不需要手动选择
    }

    // 获取主图URL（仅当用户未选择时才需要匹配）
    var mainImageUrl = '';
    var mainImgId = '';
    if (!userSelectedSku) {
      try {
        var mainImgEl = document.querySelector('.sm-gallery img, [class*="gallery"] img, [class*="magnifier"] img');
        if (mainImgEl) {
          mainImageUrl = mainImgEl.src || mainImgEl.dataset.src || '';
          mainImageUrl = mainImageUrl.replace('_.webp', '').replace('.webp', '');
          mainImgId = mainImageUrl.split('/').pop().split('.')[0].split('_')[0];
          console.log('[采集] 主图URL:', mainImageUrl.substring(0, 80));
          console.log('[采集] 主图ID:', mainImgId);
        }
      } catch(e) {}
    }

    // 从页面DOM获取SKU图片与名称的对应关系（关键！）
    var skuImgMap = {}; // {skuName: imageUrl}
    try {
      var allImgs = document.querySelectorAll('img');
      var seen = {};
      for (var i = 0; i < allImgs.length; i++) {
        var img = allImgs[i];
        var src = (img.src || img.dataset.src || '').replace('_.webp', '').replace('.webp', '');
        if (!src || src.indexOf('alicdn.com') === -1) continue;

        var imgId = src.split('/').pop().split('.')[0].split('_')[0];
        if (seen[imgId]) continue;
        seen[imgId] = true;

        // 获取SKU名称（从父元素或祖父元素）
        var parent = img.parentElement;
        var grandParent = parent ? parent.parentElement : null;
        var text = (grandParent ? grandParent.textContent : (parent ? parent.textContent : '')).trim();

        // 检查是否包含SKU关键词
        var skuKeywords = ['猫球', '狗球', '遥控', '带绳', '齿轮', '跳跳', '猫耳', '横纹', '竖纹', '星星', '花朵', '爪印', '宠物', '凸款', '凹款', '格纹', '五叶', '宇宙', '旋涡', '蜻蜓', '曲奇', '绳子', '发光', '激光', '炫彩'];
        var isSkuImg = false;
        for (var ki = 0; ki < skuKeywords.length; ki++) {
          if (text.indexOf(skuKeywords[ki]) !== -1) {
            isSkuImg = true;
            break;
          }
        }

        if (isSkuImg && text.length > 2 && text.length < 100) {
          // 提取SKU名称（取第一个有效部分）
          var skuName = text.split(/[¥￥\d]/)[0].trim().substring(0, 50);
          if (skuName && !skuImgMap[skuName]) {
            skuImgMap[skuName] = src;
          }
        }
      }
      console.log('[采集] 从页面DOM提取到', Object.keys(skuImgMap).length, '个SKU图片');
    } catch(e) {
      console.log('[采集] DOM提取SKU图片失败:', e.message);
    }

    // 从 api_data 提取SKU信息
    try {
      var ctxData = window.__INIT_DATA || (window.context && window.context.result && window.context.result.data) || {};
      var skuInfoMap = ctxData.skuInfoMap || (ctxData.globalData && ctxData.globalData.skuInfoMap) || null;

      // 如果全局变量中没有，尝试从HTML中提取
      if (!skuInfoMap || Object.keys(skuInfoMap).length === 0) {
        try {
          var html = document.body.innerHTML;
          if (html.indexOf('skuInfoMap') !== -1) {
            var skuMatch = html.match(/"skuInfoMap"\s*:\s*(\{[^}]+\{[^}]*\}[^}]*\})/);
            if (skuMatch) {
              var braceCount = 0, startPos = html.indexOf('"skuInfoMap"');
              var jsonStart = html.indexOf('{', startPos + 11);
              for (var ji = jsonStart; ji < html.length; ji++) {
                if (html[ji] === '{') braceCount++;
                if (html[ji] === '}') braceCount--;
                if (braceCount === 0) {
                  var fullJson = html.substring(jsonStart, ji + 1);
                  skuInfoMap = JSON.parse(fullJson);
                  console.log('[采集] 从HTML提取到', Object.keys(skuInfoMap).length, '个SKU');
                  break;
                }
              }
            }
          }
        } catch(e) {
          console.log('[采集] HTML提取SKU失败:', e.message);
        }
      }

      if (skuInfoMap && Object.keys(skuInfoMap).length > 0) {
        console.log('[采集] 从api_data提取到', Object.keys(skuInfoMap).length, '个SKU');

        var skuList = [];
        for (var k in skuInfoMap) {
          var v = skuInfoMap[k];
          var skuImg = v.skuImage || v.image || v.img || '';
          skuImg = skuImg.replace('_.webp', '').replace('.webp', '');

          // 如果skuInfoMap中没有图片，尝试从DOM获取
          if (!skuImg && skuImgMap[k]) {
            skuImg = skuImgMap[k];
          }

          skuList.push({
            name: k,
            price: parseFloat(v.price || v.salePrice || v.discountPrice || 0),
            image: skuImg,
            specId: v.specId || v.skuId || ''
          });
        }

        // 主图匹配：找与主图最相似的SKU（仅当用户未选择时）
        if (userSelectedSku && skuList.length > 0) {
          // ★ 用户已选择SKU，在skuList中找到匹配的
          for (var i = 0; i < skuList.length; i++) {
            if (skuList[i].name === userSelectedSku.name) {
              mainSkuIndex = i;
              mainSkuName = skuList[i].name;
              mainSkuPrice = skuList[i].price;
              console.log('[采集] ★ 用户选择的SKU在列表中找到: 索引', i, mainSkuName.substring(0,30));
              break;
            }
          }
          // 如果没找到精确匹配，尝试模糊匹配
          if (mainSkuIndex < 0) {
            for (var i = 0; i < skuList.length; i++) {
              if (skuList[i].name.indexOf(userSelectedSku.name) !== -1 || userSelectedSku.name.indexOf(skuList[i].name) !== -1) {
                mainSkuIndex = i;
                mainSkuName = skuList[i].name;
                mainSkuPrice = skuList[i].price;
                console.log('[采集] ★ 用户选择的SKU模糊匹配: 索引', i, mainSkuName.substring(0,30));
                break;
              }
            }
          }
          // 如果还是没找到，使用用户选择的价格来匹配
          if (mainSkuIndex < 0 && userSelectedSku.price > 0) {
            for (var i = 0; i < skuList.length; i++) {
              if (Math.abs(skuList[i].price - userSelectedSku.price) < 0.1) {
                mainSkuIndex = i;
                mainSkuName = skuList[i].name;
                mainSkuPrice = skuList[i].price;
                console.log('[采集] ★ 用户选择的SKU通过价格匹配: 索引', i, mainSkuName.substring(0,30));
                break;
              }
            }
          }
        } else if (mainImgId && skuList.length > 0) {
          // 主图匹配逻辑
          var bestMatch = null;
          var bestScore = 0;

          for (var i = 0; i < skuList.length; i++) {
            var sku = skuList[i];
            if (sku.image) {
              var skuImgId = sku.image.split('/').pop().split('.')[0].split('_')[0];
              // 精确匹配图片ID
              if (skuImgId === mainImgId) {
                bestMatch = i;
                bestScore = 1.0;
                console.log('[采集] SKU', i, sku.name.substring(0,20), '精确匹配!');
                break;
              }
              // 计算图片URL相似度
              var score = imageSimilarity(mainImageUrl, sku.image);
              console.log('[采集] SKU', i, sku.name.substring(0,20), '相似度:', score);
              if (score > bestScore) {
                bestScore = score;
                bestMatch = i;
              }
            }
          }

          if (bestMatch !== null && bestScore >= 0.8) {
            mainSkuIndex = bestMatch;
            mainSkuName = skuList[bestMatch].name;
            mainSkuPrice = skuList[bestMatch].price;
            console.log('[采集] 主图匹配成功: SKU', bestMatch, mainSkuName.substring(0,30), '相似度:', bestScore);
          } else {
            // 没有精确匹配，标记需要手动选择
            needsManualSelection = true;
            console.log('[采集] ⚠️ 主图无法精确匹配任何SKU，需要手动选择！');

            // 仍然选择一个非引流款作为默认
            var sortedPrices = skuList.map(function(s) { return s.price; }).filter(function(p) { return p > 0; }).sort(function(a,b) { return a-b; });
            var medianPrice = sortedPrices.length > 0 ? sortedPrices[Math.floor(sortedPrices.length / 2)] : 0;
            var foundNonYinliu = false;
            for (var i = 0; i < skuList.length; i++) {
              var p = skuList[i].price;
              var n = (skuList[i].name || '').toLowerCase();
              // 跳过引流款：价格低于中位数50%或名称包含引流关键词
              var isYinliu = false;
              var yinliuKeywords = ['配件','补差价','运费','赠品','样品','包装','替换装','小号','mini','体验装','试用','配饰','周边','小样','简易','简装','散装','零件','备用'];
              for (var k = 0; k < yinliuKeywords.length; k++) { if (n.indexOf(yinliuKeywords[k]) !== -1) { isYinliu = true; break; } }
              if (!isYinliu && medianPrice > 0 && p < medianPrice * 0.5) { isYinliu = true; }
              if (p > 0 && !isYinliu) {
                mainSkuIndex = i;
                mainSkuName = skuList[i].name;
                mainSkuPrice = p;
                foundNonYinliu = true;
                console.log('[采集] 无匹配，取第一个非引流SKU:', mainSkuName.substring(0,30), '价格:', p);
                break;
              }
            }
            // 如果没找到非引流款，取第一个有效价格的SKU
            if (!foundNonYinliu) {
              for (var i = 0; i < skuList.length; i++) {
                if (skuList[i].price > 0) {
                  mainSkuIndex = i;
                  mainSkuName = skuList[i].name;
                  mainSkuPrice = skuList[i].price;
                  console.log('[采集] 无匹配，取第一个有效SKU:', mainSkuName.substring(0,30));
                  break;
                }
              }
            }
          }
        }

        // 保存SKU信息
        // ★ 如果用户已选择特定SKU，只保留那个SKU
        if (userSelectedSku && mainSkuIndex >= 0) {
          // 只保留用户选择的SKU
          skuOptions = [skuList[mainSkuIndex].name];
          skuPrices = [skuList[mainSkuIndex].price];
          skuImages = [skuList[mainSkuIndex].image];
          mainSkuIndex = 0; // 重新设置为0，因为现在只有一个SKU
          console.log('[采集] ★ 用户选择了特定SKU，只保留该SKU:', skuOptions[0].substring(0,30));
        } else {
          // 保存所有SKU信息
          for (var i = 0; i < skuList.length; i++) {
            skuOptions.push(skuList[i].name);
            skuPrices.push(skuList[i].price);
            skuImages.push(skuList[i].image);
          }
        }
      }
    } catch(e) {
      console.log('[采集] api_data提取失败:', e.message);
    }

    // 如果没有提取到SKU，用主价格
    if (skuOptions.length === 0) {
      skuOptions = ['默认规格'];
      skuPrices = [0];
      skuImages = [mainImageUrl];
      mainSkuIndex = 0;
      mainSkuName = '默认规格';
    }

    // 确保mainSkuIndex有效
    if (mainSkuIndex < 0 || mainSkuIndex >= skuOptions.length) {
      mainSkuIndex = 0;
      mainSkuName = skuOptions[0] || '';
      mainSkuPrice = skuPrices[0] || 0;
      needsManualSelection = true;
    }

    if (needsManualSelection) {
      console.log('[采集] ⚠️ 此商品需要手动选择SKU！');
    }

    console.log('[采集] 最终主SKU:', mainSkuIndex, mainSkuName.substring(0,30), '价格:', mainSkuPrice);

    return {
      skuOptions: skuOptions,
      skuPrices: skuPrices,
      skuImages: skuImages,
      mainSkuIndex: mainSkuIndex,
      mainSkuName: mainSkuName,
      mainSkuPrice: mainSkuPrice,
      needsManualSelection: needsManualSelection
    };
  }

  // 图片URL相似度计算
  function imageSimilarity(url1, url2) {
    if (!url1 || !url2) return 0;

    // 提取图片ID部分
    var id1 = '', id2 = '';
    var match1 = url1.match(/ibank\/([A-Za-z0-9]+)/);
    var match2 = url2.match(/ibank\/([A-Za-z0-9]+)/);

    if (match1) id1 = match1[1];
    if (match2) id2 = match2[1];

    // 如果图片ID相同，高度相似
    if (id1 && id2 && id1 === id2) return 1.0;

    // 比较URL路径相似度
    var path1 = url1.split('?')[0].split('/').slice(-3).join('/');
    var path2 = url2.split('?')[0].split('/').slice(-3).join('/');

    if (path1 === path2) return 0.9;

    // 比较文件名前缀
    var file1 = url1.split('/').pop().split('.')[0].split('_')[0];
    var file2 = url2.split('/').pop().split('.')[0].split('_')[0];

    if (file1 && file2 && file1.substring(0,15) === file2.substring(0,15)) return 0.7;

    // 基础相似度
    if (url1.indexOf('alicdn.com') > -1 && url2.indexOf('alicdn.com') > -1) return 0.3;

    return 0;
  }

  // ═══════════════════════════════════════════════════════
  // 10. 起订量采集
  // ═══════════════════════════════════════════════════════
  function collectMinOrderEvidence() {
    const minOrderPatterns = [
      /(\d{1,5})\s*(?:个|件|套|只|pcs?|pieces?)\s*(?:起批|起订)/i,
      /(?:最小起订量|最少订购|min\s*order)[^0-9]{0,20}(\d{1,5})\s*(?:个|件|套|只|pcs?|pieces?)/i,
      /(?:起批|起订)[^0-9¥￥$]{0,20}(\d{1,5})\s*(?:个|件|套|只|pcs?|pieces?)/i
    ];

    function parseMinOrderFromText(text) {
      if (!text || !/(起批|起订|最小起订量|最少订购|min\s*order)/i.test(text)) return 0;
      for (const pattern of minOrderPatterns) {
        const match = text.match(pattern);
        if (match) {
          const value = parseInt(match[1], 10);
          if (Number.isFinite(value) && value >= 1 && value <= 10000) {
            return {
              value: value,
              text: match[0].trim(),
              sourceText: text
            };
          }
        }
      }
      return null;
    }

    const candidateSelectors = [
      '.od-price-container',
      '.price-comp',
      '.price-info',
      '[class*="price"]',
      '[class*="moq"]',
      '[class*="order"]',
      '[class*="batch"]',
      '[class*="amount"]'
    ];

    for (const selector of candidateSelectors) {
      const nodes = document.querySelectorAll(selector);
      for (let i = 0; i < nodes.length && i < 30; i++) {
        const evidence = parseMinOrderFromText((nodes[i].textContent || '').trim().slice(0, 300));
        if (evidence && evidence.value > 0) {
          return {
            value: evidence.value,
            text: evidence.text,
            sourceText: evidence.sourceText,
            source: 'visible price/order area',
            selector: selector
          };
        }
      }
    }

    const allNodes = document.querySelectorAll('span, div, li, td, th');
    for (let i = 0; i < allNodes.length && i < 2000; i++) {
      const text = (allNodes[i].textContent || '').trim();
      if (text.length > 160) continue;
      const evidence = parseMinOrderFromText(text);
      if (evidence && evidence.value > 0) {
        return {
          value: evidence.value,
          text: evidence.text,
          sourceText: evidence.sourceText,
          source: 'visible keyword-near text'
        };
      }
    }

    return null;
  }

  function extractMinOrder() {
    console.log('[采集] 开始采集起订量...');

    let minOrder = 0;
    const evidence = collectMinOrderEvidence();
    if (evidence && evidence.value > 0) {
      console.log('[采集] 起订量(' + evidence.source + '):', evidence.value);
      return evidence.value;
    }

    console.log('[采集] 起订量未找到明确证据，保持未知:', minOrder);
    return minOrder;
  }

  // ═══════════════════════════════════════════════════════
  // 11. 销量和评价采集
  // ═══════════════════════════════════════════════════════
  function extractSalesAndReviews() {
    console.log('[采集] 开始采集销量和评价...');

    let salesCount = 0;
    let salesText = '';
    let reviewCount = 0;

    // 从 .offer-sales 元素获取销量
    const salesElements = document.querySelectorAll('.offer-sales, [class*="sales"]');
    salesElements.forEach(el => {
      const text = el.textContent.trim();
      if (text.includes('已售')) {
        salesText = text;
        const match = text.match(/(\d+)/);
        if (match) {
          let num = parseInt(match[1]);
          if (text.includes('+')) num; // 已经是处理过的
          salesCount = num;
        }
      }
    });

    // 从页面文本获取评价数
    const pageText = document.body.innerText;
    const reviewMatch = pageText.match(/(?:评价|评论)[：:]*\s*(\d+)/);
    if (reviewMatch) {
      reviewCount = parseInt(reviewMatch[1]);
    }

    // 获取"想买"人数 (修复正则表达式错误)
    const wantMatch = pageText.match(/(\d+)\+?\s*想买/);
    let wantCount = wantMatch ? parseInt(wantMatch[1]) : 0;

    console.log('[采集] 销量:', salesCount, salesText, '想买:', wantCount, '评价:', reviewCount);
    return { salesCount, salesText, wantCount, reviewCount };
  }

  // ═══════════════════════════════════════════════════════
  // 12. 库存采集
  // ═══════════════════════════════════════════════════════
  function extractStock() {
    console.log('[采集] 开始采集库存...');

    let stock = 0;

    // 从 .item-price-stock 获取库存
    const stockEl = document.querySelector('.item-price-stock');
    if (stockEl) {
      const text = stockEl.textContent;
      const match = text.match(/库存\s*(\d+)/);
      if (match) {
        stock = parseInt(match[1]);
        console.log('[采集] 库存:', stock);
        return stock;
      }
    }

    // 从页面文本匹配
    const pageText = document.body.innerText;
    const stockMatch = pageText.match(/库存[：:]*\s*(\d+)/);
    if (stockMatch) {
      stock = parseInt(stockMatch[1]);
    }

    console.log('[采集] 库存:', stock);
    return stock;
  }

  // ═══════════════════════════════════════════════════════
  // 13. 商品属性详情采集
  // ═══════════════════════════════════════════════════════
  function extractProductAttributes() {
    console.log('[采集] 开始采集商品属性...');

    const attributes = {};

    // 从属性区域获取所有属性
    const attrArea = document.querySelector('[class*="attr"], .product-attr');
    if (attrArea) {
      const items = attrArea.querySelectorAll('li, tr, [class*="item"]');

      items.forEach(item => {
        const text = item.textContent.trim();
        // 解析 "属性名 属性值" 格式
        const parts = text.split(/[：:]/);
        if (parts.length >= 2) {
          const key = parts[0].trim();
          const value = parts.slice(1).join(':').trim();

          // 排除无用属性
          if (key &&
              value &&
              !key.includes('全部参数') &&
              !key.includes('是否支持APP') &&
              key.length < 20 &&
              value.length < 50) {
            attributes[key] = value;
          }
        }
      });
    }

    // 提取常见重要属性
    const importantAttrs = [
      '品牌', '型号', '货号', '材质', '产地', '颜色', '规格', '尺寸',
      '重量', '产品重量', '包装', '用途', '适用对象', '是否可拆'
    ];

    const extracted = {};
    importantAttrs.forEach(attr => {
      if (attributes[attr]) {
        extracted[attr] = attributes[attr];
      }
    });

    console.log('[采集] 商品属性:', extracted);
    return extracted;
  }

  // ═══════════════════════════════════════════════════════
  // 14. 商品描述采集（从详情区域）
  // ═══════════════════════════════════════════════════════
  function extractDescription() {
    console.log('[采集] 开始采集商品描述...');

    // 从详情描述区域获取
    const descSelectors = [
      '#mod-detail-description',
      '.detail-description',
      '[class*="description"]',
      '.desc-content'
    ];

    for (const sel of descSelectors) {
      const el = document.querySelector(sel);
      if (el) {
        const text = el.textContent.trim();
        if (text.length > 50) {
          console.log('[采集] 描述长度:', text.length);
          return text.substring(0, 2000);
        }
      }
    }

    return '';
  }

  // ═══════════════════════════════════════════════════════
  // 主采集函数
  // ═══════════════════════════════════════════════════════
  function extractProductFromDetailPage() {
    console.log('\n[采集] ═════════════════════════════════════════');
    console.log('[采集] 开始全面采集商品数据');
    console.log('[采集] ═════════════════════════════════════════\n');

    // 依次采集各个字段
    const name = extractTitle();
    const { price, priceRange } = extractPrice();
    const { weight, weightText, dimensions, skuWeights } = extractWeight();
    const { shippingFee, shippingText, isFreeShipping, shipFrom } = extractShipping();
    const { images, mainImage } = extractImages();
    const supplier = extractSupplier();
    const shopInfo = extractShopInfo();
    const category = extractCategory();
    const { skuOptions, skuPrices, skuImages, mainSkuIndex, mainSkuName, mainSkuPrice, needsManualSelection } = extractSkuOptions();
    const minOrder = extractMinOrder();
    const { salesCount, salesText, wantCount, reviewCount } = extractSalesAndReviews();
    const stock = extractStock();
    const attributes = extractProductAttributes();
    const description = extractDescription();
    var capturedImages = captureAllImages();

    // 构建完整商品数据
    const normalizedUrl = normalize1688Url(window.location.href);

    const product = {
      // 基本信息
      name: name,
      price_cny: price,
      price_range: priceRange,
      price_range_text: skuPrices.length > 0 ? `${Math.min(...skuPrices)}-${Math.max(...skuPrices)}` : '',

      // 重量和尺寸
      weight_g: weight,
      weight_text: weightText,
      sku_weights: skuWeights,
      dimensions: dimensions,
      length_cm: dimensions.length || 0,
      width_cm: dimensions.width || 0,
      height_cm: dimensions.height || 0,

      // 运费
      shipping_fee: shippingFee,
      shipping_text: shippingText,
      is_free_shipping: isFreeShipping,
      ship_from: shipFrom,

      // 图片
      main_image: mainImage,
      images: images,
      image_count: images.length,

      // 供应商和店铺
      supplier: supplier,
      shop_info: shopInfo,

      // 类目
      category: category,

      // SKU
      sku_options: skuOptions,
      sku_prices: skuPrices,
      sku_images: skuImages || [],
      sku_weights: skuWeights,
      main_sku_index: mainSkuIndex,
      main_sku_name: mainSkuName,
      main_sku_price: mainSkuPrice,
      needs_manual_selection: needsManualSelection || false,

      // 交易信息
      min_order: minOrder,
      sales_count: salesCount,
      sales_text: salesText,
      want_count: wantCount,
      review_count: reviewCount,
      stock: stock,

      // 属性
      attributes: attributes,

      // 描述
      description: description,

      // 系统字段
      url: normalizedUrl,
      url_1688: normalizedUrl,
      collectedAt: new Date().toISOString(),
      id: Date.now().toString()
    };
    product._capturedImages = capturedImages;

    console.log('\n[采集] ═════════════════════════════════════════');
    console.log('[采集] 采集完成！');
    console.log('[采集] ═════════════════════════════════════════');
    console.log('[采集] 商品名称:', product.name);
    console.log('[采集] 采购价格:', product.price_cny, '元');
    console.log('[采集] 价格区间:', product.price_range);
    console.log('[采集] SKU价格:', product.sku_prices);
    console.log('[采集] 商品重量:', product.weight_g, 'g');
    console.log('[采集] 尺寸:', product.dimensions);
    console.log('[采集] 运费:', product.shipping_fee, '元', product.is_free_shipping ? '(包邮)' : '');
    console.log('[采集] 发货地:', product.ship_from);
    console.log('[采集] 图片数量:', product.image_count, '张');
    console.log('[采集] 供应商:', product.supplier);
    console.log('[采集] 店铺信息:', product.shop_info);
    console.log('[采集] 类目:', product.category);
    console.log('[采集] SKU选项:', skuOptions.length, '个');
    console.log('[采集] 起订量:', product.min_order);
    console.log('[采集] 销量:', product.sales_text || product.salesCount);
    console.log('[采集] 想买:', product.want_count);
    console.log('[采集] 库存:', product.stock);
    console.log('[采集] 商品属性:', Object.keys(attributes).length, '个');
    console.log('[采集] ═════════════════════════════════════════\n');

    // 验证关键字段
    const warnings = [];
    if (!name || name === '1688商品') warnings.push('❌ 标题未采集到');
    if (price === 0 && skuPrices.length === 0) warnings.push('❌ 价格未采集到');
    if (!weight || weight <= 0) console.info('[采集] 重量未在前台字段直接命中，已保留页面原始证据供后台分析');
    if (images.length === 0) warnings.push('❌ 图片未采集到');
    if (!supplier) warnings.push('⚠️ 供应商未采集到');

    if (warnings.length > 0) {
      console.warn('[采集] 采集警告:', warnings.join(', '));
    }

    return product;
  }

  // ─── 构建发送到后端的商品数据 ───
  var BACKEND_LIMITS = {
    page_html: 45000,
    all_images: 90000,
    api_data: 500000
  };

  function truncateForBackend(value, limit) {
    value = value || '';
    if (typeof value !== 'string') value = String(value);
    return value.length > limit ? value.substring(0, limit) : value;
  }

  function compactImageForBackend(item) {
    return {
      url: item.url || '',
      source_role: item.source_role || 'unknown_image',
      image_role_reason: item.image_role_reason || '',
      selection_reason: item.selection_reason || '',
      natural_width: item.natural_width || 0,
      natural_height: item.natural_height || 0,
      dom_context: truncateForBackend(item.dom_context || '', 240),
      alt: truncateForBackend(item.alt || '', 160)
    };
  }

  function imageRolePriority(item) {
    var role = (item && item.source_role) || 'unknown_image';
    if (role === 'detail_image') return 0;
    if (role === 'sku_image') return 1;
    if (role === 'selling_point_image') return 2;
    if (role === 'unknown_image') return 3;
    if (role === 'main_image') return 4;
    if (role === 'gallery_image') return 5;
    return 6;
  }

  function serializeImagesForBackend(images) {
    var sorted = (images || []).slice().sort(function(a, b) {
      return imageRolePriority(a) - imageRolePriority(b);
    });
    var kept = [];
    for (var i = 0; i < sorted.length && kept.length < 80; i++) {
      if (!sorted[i] || !sorted[i].url) continue;
      kept.push(compactImageForBackend(sorted[i]));
      var encoded = JSON.stringify(kept);
      if (encoded.length > BACKEND_LIMITS.all_images) {
        kept.pop();
        break;
      }
    }
    return JSON.stringify(kept);
  }

  function markOmitted(omittedFields, field) {
    if (omittedFields.indexOf(field) === -1) omittedFields.push(field);
  }

  function trimContextString(context, path, maxLength, omittedFields) {
    var target = context;
    for (var i = 0; i < path.length - 1; i++) {
      if (!target || typeof target !== 'object') return;
      target = target[path[i]];
    }
    var key = path[path.length - 1];
    if (!target || typeof target[key] !== 'string') return;
    if (target[key].length > maxLength) {
      target[key] = target[key].substring(0, maxLength);
      markOmitted(omittedFields, path.join('.') + '_tail');
    }
  }

  function trimContextArray(context, path, maxLength, omittedFields) {
    var target = context;
    for (var i = 0; i < path.length - 1; i++) {
      if (!target || typeof target !== 'object') return;
      target = target[path[i]];
    }
    var key = path[path.length - 1];
    if (!target || !Array.isArray(target[key])) return;
    if (target[key].length > maxLength) {
      target[key] = target[key].slice(0, maxLength);
      markOmitted(omittedFields, path.join('.') + '_tail');
    }
  }

  function deleteContextField(context, path, omittedFields) {
    var target = context;
    for (var i = 0; i < path.length - 1; i++) {
      if (!target || typeof target !== 'object') return;
      target = target[path[i]];
    }
    var key = path[path.length - 1];
    if (!target || target[key] === undefined) return;
    delete target[key];
    markOmitted(omittedFields, path.join('.'));
  }

  function serializeContextForBackend(context) {
    var omittedFields = [];
    function encode() {
      return JSON.stringify(context);
    }

    var encoded = encode();
    if (encoded.length <= BACKEND_LIMITS.api_data) return encoded;

    context.api_data_truncated = true;
    context.omittedFields = omittedFields;

    trimContextString(context, ['detailEvidencePacket', 'detail_html'], 120000, omittedFields);
    trimContextString(context, ['detailEvidencePacket', 'visible_text'], 60000, omittedFields);
    trimContextString(context, ['rawContext'], 40000, omittedFields);
    trimContextString(context, ['capturedApi'], 40000, omittedFields);
    trimContextString(context, ['specSnapshot', 'text'], 20000, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'rendered_image_urls'], 160, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'scroll_seen_image_urls'], 180, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'scroll_seen_text_samples'], 40, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'shadow_image_urls'], 120, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'shadow_text_samples'], 30, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'detail_fact_snippets'], 24, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'shadow_host_debug'], 30, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'node_debug'], 40, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'iframe_debug'], 20, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'detail_image_urls'], 140, omittedFields);
    trimContextArray(context, ['specSnapshot', 'pairs'], 120, omittedFields);

    encoded = encode();
    if (encoded.length <= BACKEND_LIMITS.api_data) return encoded;

    trimContextString(context, ['detailEvidencePacket', 'detail_html'], 60000, omittedFields);
    trimContextString(context, ['detailEvidencePacket', 'visible_text'], 30000, omittedFields);
    trimContextString(context, ['rawContext'], 20000, omittedFields);
    trimContextString(context, ['capturedApi'], 20000, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'rendered_image_urls'], 80, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'scroll_seen_image_urls'], 80, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'shadow_image_urls'], 80, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'shadow_text_samples'], 20, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'detail_fact_snippets'], 16, omittedFields);
    trimContextArray(context, ['detailEvidencePacket', 'node_debug'], 20, omittedFields);

    encoded = encode();
    if (encoded.length <= BACKEND_LIMITS.api_data) return encoded;

    deleteContextField(context, ['detailEvidencePacket', 'detail_html'], omittedFields);
    deleteContextField(context, ['detailEvidencePacket', 'node_debug'], omittedFields);
    deleteContextField(context, ['detailEvidencePacket', 'iframe_debug'], omittedFields);
    deleteContextField(context, ['rawContext'], omittedFields);
    deleteContextField(context, ['capturedApi'], omittedFields);

    encoded = encode();
    if (encoded.length <= BACKEND_LIMITS.api_data) return encoded;

    var packet = context.detailEvidencePacket || {};
    var fallback = {
      api_data_truncated: true,
      api_data_compaction_failed: true,
      omittedFields: omittedFields,
      contextFacts: context.contextFacts || {},
      visibleFactSnapshot: context.visibleFactSnapshot || {},
      minOrderEvidence: context.minOrderEvidence || null,
      specSnapshot: {
        pairs: ((context.specSnapshot && context.specSnapshot.pairs) || []).slice(0, 40),
        text: ((context.specSnapshot && context.specSnapshot.text) || '').substring(0, 8000)
      },
      imageCaptureSummary: context.imageCaptureSummary || {},
      detailEvidencePacket: {
        captured_at: packet.captured_at || '',
        url: packet.url || window.location.href,
        node_count: packet.node_count || 0,
        visible_text: (packet.visible_text || '').substring(0, 12000),
        detail_image_urls: (packet.detail_image_urls || []).slice(0, 80),
        rendered_image_urls: (packet.rendered_image_urls || []).slice(0, 50),
        scroll_seen_image_urls: (packet.scroll_seen_image_urls || []).slice(0, 50),
        scroll_seen_text_samples: (packet.scroll_seen_text_samples || []).slice(0, 15),
        shadow_image_urls: (packet.shadow_image_urls || []).slice(0, 50),
        shadow_text_samples: (packet.shadow_text_samples || []).slice(0, 12),
        detail_fact_snippets: (packet.detail_fact_snippets || []).slice(0, 12),
        scroll_debug: (packet.scroll_debug || []).slice(0, 10)
      }
    };
    return JSON.stringify(fallback);
  }

  function buildProductData(product) {
    function detectYinliuSkus(skus, prices) {
      if (!skus || !prices || skus.length === 0 || prices.length === 0) return [];
      if (skus.length !== prices.length) return [];
      var flags = new Array(skus.length).fill(false);
      var median = prices.slice().sort(function(a,b){return a-b})[Math.floor(prices.length/2)];
      var keywords = ['配件','补差价','运费','赠品','样品','包装','替换装','小号','mini','体验装','试用','配饰','周边','小样','简易','简装','散装','零件','备用'];
      for (var i = 0; i < skus.length; i++) {
        var n = (skus[i]||'').toLowerCase(), p = prices[i];
        for (var k = 0; k < keywords.length; k++) { if (n.indexOf(keywords[k]) !== -1) { flags[i]=true; break; } }
        if (!flags[i] && median>0 && p<median*0.5) flags[i]=true;
        // 移除过激的短名低价判定（颜色/尺码等单维度SKU名通常很短但非引流）
      }
      return flags;
    }
    var yinliuFlags = detectYinliuSkus(product.sku_options, product.sku_prices);
    var suggestedIndex = -1;
    for (var i = 0; i < (yinliuFlags||[]).length; i++) { if (!yinliuFlags[i]) { suggestedIndex=i; break; } }
    // 使用主SKU价格作为商品价格，避免使用引流款价格
    var effectivePrice = product.main_sku_price > 0 ? product.main_sku_price : product.price_cny;
    // 如果主SKU价格无效，尝试使用第一个非引流款SKU价格
    if (effectivePrice <= 0 && suggestedIndex >= 0 && product.sku_prices && product.sku_prices[suggestedIndex] > 0) {
      effectivePrice = product.sku_prices[suggestedIndex];
    }
    var capturedImages = product._capturedImages || captureAllImages();
    var backendPageHtml = truncateForBackend(captureSkuHtml(), BACKEND_LIMITS.page_html);
    var backendAllImages = serializeImagesForBackend(capturedImages);
    var backendApiData = captureContextDataWithSpecs(capturedImages);
    var collectorDiagnostics = buildCollectorDiagnostics(product, capturedImages);
    window.__ozonLastCollectorDiagnostics = collectorDiagnostics;
    console.log('[采集] backend payload sizes:', {
      page_html: backendPageHtml.length,
      all_images: backendAllImages.length,
      api_data: backendApiData.length
    });

    return {
      name: product.name, category: product.category||'', keyword_ru: '',
      price_cny: effectivePrice,
      price_range_min: (product.price_range&&product.price_range.min)||0,
      price_range_max: (product.price_range&&product.price_range.max)||0,
      weight_g: product.weight_g,
      length_cm: (product.dimensions&&product.dimensions.length)||product.length_cm||0,
      width_cm: (product.dimensions&&product.dimensions.width)||product.width_cm||0,
      height_cm: (product.dimensions&&product.dimensions.height)||product.height_cm||0,
      sell_price_rub: 0, supplier: product.supplier||'', url_1688: normalize1688Url(product.url_1688||product.url||''),
      logistics_type: 'express_small', fulfillment: 'rfbs',
      shipping_fee: product.shipping_fee !== undefined ? product.shipping_fee : -1,
      is_free_shipping: product.is_free_shipping||false,
      main_image: product.main_image||'', images: product.images||[],
      min_order: product.min_order||0,
      description: (product.description||'').substring(0,10000),
      sales_count: product.sales_count||0,
      sku_options: product.sku_options||[],
      sku_prices: buildSkuPrices(product.sku_prices, product.sku_options, product.price_cny),
      sku_weights: product.sku_weights||[],
      sku_images: product.sku_images||[],
      sku_selected_index: product.main_sku_index || 0,
      main_sku_name: product.main_sku_name || '',
      main_sku_price: product.main_sku_price || product.price_cny,
      needs_manual_selection: product.needs_manual_selection || false,
      review_count: product.review_count||0,
      sku_yinliu_flags: yinliuFlags,
      page_html: backendPageHtml,
      all_images: backendAllImages,
      api_data: backendApiData,
      collector_diagnostics: collectorDiagnostics,
      detail_evidence_packet: captureDetailEvidencePacket(),
    };
  }


  function filterMainSku(options, prices, mainPrice) {
    if (!options || options.length === 0) return {options: [], prices: []};
    var accessories = ["滤芯","滤芯","替换","配件","包装","赠品","样品","配送","专用","护翼","护网","清洁","刷子"];
    var filtered = [];
    var filteredPrices = [];
    for (var i = 0; i < options.length; i++) {
      var name = options[i];
      var price = (prices && i < prices.length) ? prices[i] : mainPrice;
      var isAccessory = false;
      for (var a = 0; a < accessories.length; a++) {
        if (name.indexOf(accessories[a]) >= 0) { isAccessory = true; break; }
      }
      if (isAccessory) continue;
      if (mainPrice > 0 && price < mainPrice * 0.3) continue;
      if (name.length > 20 || name.length < 2) continue;
      filtered.push(name);
      filteredPrices.push(price || mainPrice);
    }
    if (filtered.length === 0) {
      filtered = [options[0]];
      filteredPrices = [mainPrice || (prices ? prices[0] : 0)];
    }
    return {options: [filtered[0]], prices: [filteredPrices[0]]};
  }

  function buildSkuPrices(prices, options, mainPrice) {
    // Normalize: ensure prices is an array with actual values
    prices = prices || [];
    prices = prices.filter(function(p) { return p > 0; }); // Remove zeros/invalid prices

    // Case 1: perfect match with valid prices
    if (prices.length > 0 && options && prices.length === options.length) {
      return prices;
    }

    // Case 2: have options but no/partial/mismatched/invalid prices - use fallback
    if (options && options.length > 0) {
      var result = [];
      for (var i = 0; i < options.length; i++) {
        var price = 0;
        // Try captured API data first
        if (prices.length > 0 && i < prices.length && prices[i] > 0) {
          price = prices[i];
        } else {
          // Try to find this option's price from captured API data
          var found = _findPriceInCaptured(options[i]);
          if (found > 0) {
            price = found;
          } else if (mainPrice > 0) {
            price = mainPrice;
          }
        }
        result.push(price);
      }
      return result;
    }

    // Case 3: no options, return valid prices or empty
    return prices;
  }

  function _findPriceInCaptured(optName) {
    var apiData = window.__ozon_captured_sku_api || [];
    for (var i = 0; i < apiData.length; i++) {
      var re = new RegExp(optName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '[^}]{0,50}"?(?:price|skuPrice|salePrice)"?\\s*:\\s*"?([\\d.]+)', 'i');
      var m = apiData[i].data.match(re);
      if (m) return parseFloat(m[1]);
    }
    return 0;
  }

  function capturePageData() {
    try {
      var srcs = [window.initData, window.g_skuData, window.g_config, window.__INITIAL_STATE__, window.context ? (window.context.result && window.context.result.data) : null];
      for (var si = 0; si < srcs.length; si++) {
        var d = srcs[si];
        if (d) {
          var s = typeof d === "string" ? d : JSON.stringify(d);
          if (s.indexOf("price") > -1 && (s.indexOf("sku") > -1 || s.indexOf("spec") > -1)) {
            console.log("[pageData] found", s.substring(0, 100));
            return s.substring(0, 50000);
          }
        }
      }
      return "";
    } catch(e) { return ""; }
  }

  function captureSpecSnapshot() {
    try {
      var selectors = [
        '[class*="spec"]',
        '[class*="param"]',
        '[class*="detail"]',
        '[class*="attribute"]',
        'table'
      ];
      var nodes = [];
      selectors.forEach(function(sel) {
        document.querySelectorAll(sel).forEach(function(el) {
          if (nodes.indexOf(el) === -1 && el.textContent && el.textContent.trim().length > 0) {
            nodes.push(el);
          }
        });
      });
      var pairs = [];
      nodes.slice(0, 80).forEach(function(el) {
        el.querySelectorAll('tr, li, [class*="item"], [class*="row"]').forEach(function(row) {
          var cells = row.querySelectorAll('th, td, span, div');
          if (cells.length >= 2) {
            var key = (cells[0].textContent || '').trim().replace(/\s+/g, ' ');
            var value = (cells[cells.length - 1].textContent || '').trim().replace(/\s+/g, ' ');
            if (key && value && key !== value && key.length <= 80 && value.length <= 200) {
              pairs.push({ key: key, value: value });
            }
          }
        });
      });
      var text = nodes.map(function(el) {
        return (el.textContent || '').trim().replace(/\s+/g, ' ');
      }).filter(Boolean).join('\n').substring(0, 20000);
      return { pairs: pairs.slice(0, 120), text: text };
    } catch(e) {
      return { pairs: [], text: '' };
    }
  }

  function summarizeImageCapture(images) {
    var summary = {
      total: 0,
      by_role: {
        detail_image: 0,
        selling_point_image: 0,
        main_image: 0,
        gallery_image: 0,
        sku_image: 0,
        unknown_image: 0
      },
      samples: []
    };
    try {
      (images || []).forEach(function(item) {
        if (!item || !item.url) return;
        summary.total += 1;
        var role = item.source_role || 'unknown_image';
        if (summary.by_role[role] === undefined) summary.by_role[role] = 0;
        summary.by_role[role] += 1;
        if (summary.samples.length < 12) {
          summary.samples.push({
            url: item.url,
            source_role: role,
            image_role_reason: item.image_role_reason || '',
            selection_reason: item.selection_reason || '',
            natural_width: item.natural_width || 0,
            natural_height: item.natural_height || 0,
            dom_context: (item.dom_context || '').substring(0, 240)
          });
        }
      });
    } catch(e) {}
    return summary;
  }

  function extractOfferIdFromUrl(url) {
    var match = String(url || '').match(/\/offer\/(\d+)\.html/);
    return match ? match[1] : '';
  }

  function parseBackendApiData(apiData) {
    if (!apiData) return {};
    if (typeof apiData === 'object') return apiData;
    try {
      return JSON.parse(apiData);
    } catch(e) {
      return { rawContext: String(apiData).substring(0, 40000) };
    }
  }

  async function fetchAliDetailFallback(offerId) {
    var attempts = [];
    for (var i = 0; i < ALI_DETAIL_ENDPOINTS.length; i++) {
      var endpoint = ALI_DETAIL_ENDPOINTS[i] + encodeURIComponent(offerId);
      try {
        var resp = await fetch(endpoint, { method: 'GET' });
        if (resp.ok) {
          return {
            success: true,
            endpoint: endpoint,
            status: resp.status,
            data: await resp.json(),
            attempts: attempts.concat([{ endpoint: endpoint, status: resp.status, success: true }])
          };
        }
        var text = await resp.text();
        attempts.push({ endpoint: endpoint, status: resp.status, success: false, error: text.substring(0, 500) });
      } catch(e) {
        attempts.push({ endpoint: endpoint, status: 0, success: false, error: e.message });
      }
    }
    return {
      success: false,
      error: attempts.length ? attempts[attempts.length - 1].error : 'ali_detail_fallback_not_attempted',
      attempts: attempts
    };
  }

  async function enrichProductDataWithAliDetailFallback(productData) {
    var offerId = extractOfferIdFromUrl(productData && productData.url_1688);
    if (!offerId) return productData;

    var detailResult = await fetchAliDetailFallback(offerId);
    var context = parseBackendApiData(productData.api_data);
    context.ali1688DetailApiFallback = {
      attempted_at: new Date().toISOString(),
      offer_id: offerId,
      success: !!detailResult.success,
      endpoint: detailResult.endpoint || '',
      status: detailResult.status || 0,
      error: detailResult.error || '',
      attempts: (detailResult.attempts || []).map(function(attempt) {
        return {
          endpoint: attempt.endpoint || '',
          status: attempt.status || 0,
          success: !!attempt.success,
          error: attempt.error || ''
        };
      }),
      normalized_detail: detailResult.success ? detailResult.data : null
    };
    if (productData.collector_diagnostics) {
      productData.collector_diagnostics.ali_detail_api_fallback = {
        attempted: true,
        success: !!detailResult.success,
        status: detailResult.status || 0,
        error: detailResult.error || ''
      };
    }
    productData.api_data = serializeContextForBackend(context);
    return productData;
  }

  function buildCollectorDiagnostics(product, capturedImages) {
    var summary = summarizeImageCapture(capturedImages || []);
    var detailUrlImageCount = 0;
    try {
      (capturedImages || []).forEach(function(item) {
        var reason = (item && item.selection_reason) || '';
        if (reason.indexOf('1688_description_detail_url') >= 0) {
          detailUrlImageCount += 1;
        }
      });
    } catch(e) {}
    return {
      build: COLLECTOR_BUILD_TAG,
      buildTag: COLLECTOR_BUILD_TAG,
      ready: !!window.__ozonCollectorContentReady,
      has_button: !!document.getElementById('ozon-collect-btn'),
      url_1688: product ? normalize1688Url(product.url_1688 || product.url || '') : normalize1688Url(window.location.href || ''),
      image_total: summary.total || 0,
      detail_image_count: (summary.by_role && summary.by_role.detail_image) || 0,
      selling_point_image_count: (summary.by_role && summary.by_role.selling_point_image) || 0,
      unknown_image_count: (summary.by_role && summary.by_role.unknown_image) || 0,
      detail_url_image_count: detailUrlImageCount
    };
  }

  function captureContextDataWithSpecs(capturedImages) {
    var specSnapshot = captureSpecSnapshot();
    var contextText = captureContextData();
    var context = {};
    if (contextText) {
      try {
        context = JSON.parse(contextText);
      } catch(e) {
        context = { rawContext: contextText.substring(0, 40000) };
      }
    }
    context.specSnapshot = specSnapshot;
    context.collectorBuildTag = COLLECTOR_BUILD_TAG;
    context.imageCaptureSummary = summarizeImageCapture(capturedImages || []);
    context.collectorDiagnostics = buildCollectorDiagnostics(null, capturedImages || []);
    context.detailEvidencePacket = captureDetailEvidencePacket();
    var minOrderEvidence = collectMinOrderEvidence();
    if (minOrderEvidence && minOrderEvidence.value > 0) {
      context.visibleFactSnapshot = context.visibleFactSnapshot || {};
      context.visibleFactSnapshot.minOrder = minOrderEvidence.value;
      context.visibleFactSnapshot.minOrderText = minOrderEvidence.text;
      context.visibleFactSnapshot.minOrderSourceText = minOrderEvidence.sourceText;
      context.visibleFactSnapshot.minOrderSource = minOrderEvidence.source;
      context.minOrderEvidence = {
        value: minOrderEvidence.value,
        text: minOrderEvidence.text,
        sourceText: minOrderEvidence.sourceText,
        source: minOrderEvidence.source
      };
    }
    return serializeContextForBackend(context);
  }

  function collectOpenShadowDomEvidence(options) {
    options = options || {};
    var maxHosts = options.maxHosts || 32;
    var maxImages = options.maxImages || 120;
    var maxTextSamples = options.maxTextSamples || 30;
    var maxHtmlSamples = options.maxHtmlSamples || 20;
    var maxFactSnippets = options.maxFactSnippets || 24;
    var evidence = {
      host_debug: [],
      image_urls: [],
      text_samples: [],
      html_samples: [],
      fact_snippets: []
    };
    var seenHosts = [];
    var seenRoots = [];
    var seenImages = {};
    var seenSamples = {};
    var keywords = ['净重', '毛总', '毛重', '重量', '尺寸', '规格', '650', '750'];

    function decodeShadowHtmlEntities(value) {
      if (!value || typeof value !== 'string') return '';
      try {
        var textarea = document.createElement('textarea');
        textarea.innerHTML = value;
        return textarea.value || value;
      } catch(e) {
        return value;
      }
    }
    function normalizeShadowImageUrl(url) {
      if (!url || typeof url !== 'string') return '';
      var cleaned = decodeShadowHtmlEntities(url).trim().replace(/\\\//g, '/').replace(/["']/g, '');
      if (cleaned.indexOf('//') === 0) cleaned = 'https:' + cleaned;
      if (cleaned.indexOf('http') !== 0) return '';
      if (cleaned.indexOf('alicdn.com') === -1 && cleaned.indexOf('1688.com') === -1) return '';
      if (cleaned.indexOf('placeholder') !== -1 || /\.svg(?:\?|$)/i.test(cleaned)) return '';
      return cleaned.replace('_.webp', '').replace('.webp', '');
    }
    function firstShadowSrcFromSrcset(srcset) {
      if (!srcset || typeof srcset !== 'string') return '';
      var parts = srcset.split(',');
      for (var i = 0; i < parts.length; i++) {
        var candidate = parts[i].trim().split(/\s+/)[0];
        if (normalizeShadowImageUrl(candidate)) return candidate;
      }
      return '';
    }
    function elementLabel(el) {
      var parts = [];
      var cursor = el;
      for (var depth = 0; cursor && depth < 4; depth++) {
        var tag = (cursor.tagName || '').toLowerCase();
        var id = cursor.id ? ('#' + cursor.id) : '';
        var cls = typeof cursor.className === 'string' && cursor.className ? ('.' + cursor.className.trim().replace(/\s+/g, '.')).substring(0, 160) : '';
        if (tag || id || cls) parts.push((tag + id + cls).substring(0, 180));
        cursor = cursor.parentElement || (cursor.getRootNode && cursor.getRootNode().host) || null;
      }
      return parts.join(' < ');
    }
    function isDetailShadowContext(context) {
      return /v-detail-o|offer-detail|mod-detail|detail-desc|description|html-description|rich-text|desc|详情|参数|规格|净重|毛重|重量/i.test(context || '');
    }
    function rectFor(el) {
      try {
        var rect = el.getBoundingClientRect ? el.getBoundingClientRect() : { width: 0, height: 0, top: 0 };
        return {
          width: Math.round((el.naturalWidth || rect.width || el.offsetWidth || 0)),
          height: Math.round((el.naturalHeight || rect.height || el.offsetHeight || 0)),
          top: Math.round((rect.top || 0) + (window.scrollY || 0))
        };
      } catch(e) {
        return { width: 0, height: 0, top: 0 };
      }
    }
    function keywordIndex(text) {
      var best = -1;
      for (var i = 0; i < keywords.length; i++) {
        var idx = text.indexOf(keywords[i]);
        if (idx >= 0 && (best < 0 || idx < best)) best = idx;
      }
      return best;
    }
    function rememberText(text, context, source) {
      if (!text || evidence.text_samples.length >= maxTextSamples) return;
      var normalized = String(text).replace(/\s+/g, ' ').trim();
      if (!normalized) return;
      var hitIndex = keywordIndex(normalized);
      var start = hitIndex >= 0 ? Math.max(0, hitIndex - 500) : 0;
      var sampleText = normalized.substring(start, start + 1800);
      var key = source + ':' + context + ':' + sampleText.substring(0, 120);
      if (seenSamples[key]) return;
      seenSamples[key] = true;
      var sample = {
        source: source || 'shadow_dom_text_sample',
        context: (context || '').substring(0, 300),
        has_weight_hint: hitIndex >= 0,
        text: sampleText
      };
      evidence.text_samples.push(sample);
      if (hitIndex >= 0 && evidence.fact_snippets.length < maxFactSnippets) {
        evidence.fact_snippets.push({
          source: 'shadow_dom_fact_snippet',
          context: sample.context,
          text: sampleText
        });
      }
    }
    function rememberHtml(html, context) {
      if (!html || evidence.html_samples.length >= maxHtmlSamples) return;
      evidence.html_samples.push({
        source: 'shadow_dom_html_sample',
        context: (context || '').substring(0, 300),
        html: String(html).substring(0, 12000)
      });
    }
    function rememberImage(url, el, context, source) {
      if (evidence.image_urls.length >= maxImages) return;
      var normalized = normalizeShadowImageUrl(url);
      if (!normalized || seenImages[normalized]) return;
      seenImages[normalized] = true;
      var rect = rectFor(el || {});
      evidence.image_urls.push({
        url: normalized,
        source: source || 'shadow_dom_img_or_lazy_attribute',
        width: rect.width,
        height: rect.height,
        top: rect.top,
        context: (context || '').substring(0, 400)
      });
    }
    function imageUrlsFromText(text) {
      var urls = [];
      if (!text || typeof text !== 'string') return urls;
      var decoded = decodeShadowHtmlEntities(text).replace(/\\\//g, '/');
      [
        /https?:\/\/[^"'\\\s<>)]*(?:alicdn|1688)[^"'\\\s<>)]*\.(?:jpg|jpeg|png|webp)/ig,
        /\/\/[^"'\\\s<>)]*(?:alicdn|1688)[^"'\\\s<>)]*\.(?:jpg|jpeg|png|webp)/ig
      ].forEach(function(pattern) {
        var matches = decoded.match(pattern) || [];
        matches.forEach(function(match) { urls.push(match); });
      });
      return urls;
    }
    function visitRoot(root, ownerContext, depth) {
      if (!root || depth > 6 || seenRoots.indexOf(root) >= 0) return;
      seenRoots.push(root);
      var elements = [];
      try {
        elements = Array.prototype.slice.call(root.querySelectorAll('*'));
      } catch(e) {
        return;
      }
      elements.forEach(function(el) {
        if (!el.shadowRoot || seenHosts.length >= maxHosts || seenHosts.indexOf(el) >= 0) return;
        seenHosts.push(el);
        var context = elementLabel(el);
        var shadowText = (el.shadowRoot.textContent || '').trim();
        var shadowHtml = el.shadowRoot.innerHTML || '';
        var detailContext = isDetailShadowContext(context) || isDetailShadowContext(shadowText.substring(0, 1000));
        evidence.host_debug.push({
          tag: (el.tagName || '').toLowerCase(),
          context: context.substring(0, 300),
          is_detail_context: detailContext,
          text_len: shadowText.length,
          html_len: shadowHtml.length,
          img_count: el.shadowRoot.querySelectorAll ? el.shadowRoot.querySelectorAll('img').length : 0
        });
        rememberText(shadowText, context, detailContext ? 'shadow_dom_detail_text_sample' : 'shadow_dom_text_sample');
        rememberHtml(shadowHtml, context);
        if (detailContext) {
          imageUrlsFromText(shadowHtml).forEach(function(url) {
            rememberImage(url, el, context, 'shadow_dom_detail_image_url');
          });
        }
        visitRoot(el.shadowRoot, context, depth + 1);
      });
      try {
        root.querySelectorAll('img').forEach(function(img) {
          var imgContext = (ownerContext + ' < ' + elementLabel(img)).substring(0, 500);
          var detailContext = isDetailShadowContext(imgContext);
          [
            img.currentSrc,
            img.src,
            img.getAttribute('data-src'),
            img.getAttribute('data-original'),
            img.getAttribute('data-lazy-src'),
            img.getAttribute('data-lazyload-src'),
            img.getAttribute('data-img'),
            img.getAttribute('data-url'),
            img.getAttribute('original-src'),
            img.getAttribute('lazy-src'),
            firstShadowSrcFromSrcset(img.getAttribute('srcset'))
          ].forEach(function(url) {
            rememberImage(url, img, imgContext, detailContext ? 'shadow_dom_detail_image_url' : 'shadow_dom_img_or_lazy_attribute');
          });
        });
      } catch(e) {}
      try {
        root.querySelectorAll('[style*="background"]').forEach(function(el) {
          var styleText = el.getAttribute('style') || '';
          var matches = styleText.match(/url\(([^)]+)\)/g) || [];
          matches.forEach(function(match) {
            var url = match.replace(/^url\(/, '').replace(/\)$/, '').replace(/["']/g, '');
            var context = (ownerContext + ' < ' + elementLabel(el)).substring(0, 500);
            rememberImage(url, el, context, isDetailShadowContext(context) ? 'shadow_dom_detail_image_url' : 'shadow_dom_background_image');
          });
        });
      } catch(e) {}
    }

    visitRoot(document, 'document', 0);
    return evidence;
  }

  function captureDetailEvidencePacket() {
    var selectors = [
      '[class*="offer-detail"]',
      '[id*="offer-detail"]',
      '[class*="detail-desc"]',
      '[id*="detail-desc"]',
      '[class*="description"]',
      '[id*="description"]',
      '[class*="rich-text"]',
      '[class*="rich-text-component"]',
      '[class*="detail"]',
      '[id*="detail"]'
    ];
    var nodes = [];
    selectors.forEach(function(selector) {
      document.querySelectorAll(selector).forEach(function(el) {
        if (nodes.indexOf(el) < 0) nodes.push(el);
      });
    });
    var visibleTextParts = [];
    var detailHtmlParts = [];
    var detailImageUrls = [];
    var renderedImageUrls = [];
    var nodeDebug = [];
    var iframeDebug = [];
    var shadowEvidence = collectOpenShadowDomEvidence({
      maxHosts: 40,
      maxImages: 160,
      maxTextSamples: 40,
      maxHtmlSamples: 24,
      maxFactSnippets: 32
    });
    var seen = {};
    var renderedSeen = {};
    var fastImageEvidence = null;
    try {
      if (window.Ozon1688ImageExtractor && window.Ozon1688ImageExtractor.extractPageImageEvidence) {
        fastImageEvidence = window.Ozon1688ImageExtractor.extractPageImageEvidence(document, window);
      }
    } catch(e) {
      console.log('[采集] fast image evidence packet failed:', e.message);
    }
    function packetDecodeHtmlEntities(value) {
      if (!value || typeof value !== 'string') return '';
      try {
        var textarea = document.createElement('textarea');
        textarea.innerHTML = value;
        return textarea.value || value;
      } catch(e) {
        return value;
      }
    }
    function packetFirstSrcFromSrcset(srcset) {
      if (!srcset || typeof srcset !== 'string') return '';
      var parts = srcset.split(',');
      for (var i = 0; i < parts.length; i++) {
        var candidate = parts[i].trim().split(/\s+/)[0];
        if (candidate) return candidate;
      }
      return '';
    }
    function packetImageUrlsFromText(text) {
      var urls = [];
      if (!text || typeof text !== 'string') return urls;
      var decoded = packetDecodeHtmlEntities(text).replace(/\\\//g, '/');
      [
        /https?:\/\/[^"'\\\s<>)]*(?:alicdn|1688)[^"'\\\s<>)]*\.(?:jpg|jpeg|png|webp)/ig,
        /\/\/[^"'\\\s<>)]*(?:alicdn|1688)[^"'\\\s<>)]*\.(?:jpg|jpeg|png|webp)/ig
      ].forEach(function(pattern) {
        var matches = decoded.match(pattern) || [];
        matches.forEach(function(url) { urls.push(url); });
      });
      return urls;
    }
    function packetNormalizeImageUrl(url) {
      try {
        if (window.Ozon1688ImageExtractor && window.Ozon1688ImageExtractor.normalizeImageUrl) {
          return window.Ozon1688ImageExtractor.normalizeImageUrl(url, window.location.href);
        }
      } catch(e) {}
      try {
        var normalized = packetDecodeHtmlEntities(String(url || '')).trim().replace(/\\\//g, '/').replace(/^url\(/, '').replace(/\)$/, '').replace(/^['"]|['"]$/g, '');
        if (!normalized || normalized.indexOf('data:') === 0 || normalized.indexOf('blob:') === 0) return '';
        if (normalized.indexOf('//') === 0) normalized = 'https:' + normalized;
        if (normalized.charAt(0) === '/') {
          try {
            normalized = new URL(normalized, window.location.href).href;
          } catch(e) {}
        }
        if (normalized.indexOf('http') !== 0) return '';
        if (normalized.indexOf('alicdn.com') === -1 && normalized.indexOf('1688.com') === -1) return '';
        if (normalized.indexOf('placeholder') !== -1 || /\.svg(?:[?#]|$)/i.test(normalized)) return '';
        normalized = normalized.replace(/(\.(?:jpg|jpeg|png|gif|webp))_(?:b|sum)\.(?:jpg|jpeg|png|gif|webp)([?#].*)?$/i, '$1$2');
        var sizeMatch = normalized.match(/^(.+?\.(?:jpg|jpeg|png|gif|bmp|heic|webp))_[^/?#]+(?:\.(?:jpg|jpeg|png|gif|webp))?([?#].*)?$/i);
        if (sizeMatch) normalized = sizeMatch[1] + (sizeMatch[2] || '');
        var lower = normalized.toLowerCase();
        if (lower.indexOf('dmtracking.1688.com') >= 0) return '';
        if (lower.indexOf('/cms/upload/') >= 0) return '';
        if (/[-_]tps-\d+-\d+\./i.test(lower)) return '';
        if (/-\d+-tps-\d+-\d+\./i.test(lower)) return '';
        if (/\/tfs\/.*-\d{1,3}-\d{1,3}\./i.test(lower)) return '';
        return normalized;
      } catch(e) {
        return '';
      }
    }
    function rememberUrl(url) {
      var normalized = '';
      try {
        normalized = packetNormalizeImageUrl(url);
        if (!normalized) return;
        if (seen[normalized]) return;
        seen[normalized] = true;
        detailImageUrls.push(normalized);
      } catch(e) {}
    }
    function rememberRenderedUrl(url, meta) {
      var normalized = '';
      try {
        normalized = packetNormalizeImageUrl(url);
        if (!normalized) return;
        if (renderedSeen[normalized]) return;
        renderedSeen[normalized] = true;
        meta = meta || {};
        renderedImageUrls.push({
          url: normalized,
          tag: meta.tag || '',
          source: meta.source || '',
          width: meta.width || 0,
          height: meta.height || 0,
          top: meta.top || 0,
          context: (meta.context || '').substring(0, 300)
        });
      } catch(e) {}
    }
    function elementContext(el) {
      var parts = [];
      var cursor = el;
      for (var depth = 0; cursor && depth < 5; depth++) {
        var tag = (cursor.tagName || '').toLowerCase();
        var id = cursor.id ? ('#' + cursor.id) : '';
        var cls = typeof cursor.className === 'string' && cursor.className ? ('.' + cursor.className.trim().replace(/\s+/g, '.')) : '';
        var spm = cursor.getAttribute && cursor.getAttribute('data-spm') ? ('[data-spm=' + cursor.getAttribute('data-spm') + ']') : '';
        if (tag || id || cls || spm) parts.push((tag + id + cls + spm).substring(0, 160));
        cursor = cursor.parentElement;
      }
      return parts.join(' < ');
    }
    function rectMeta(el) {
      try {
        var rect = el.getBoundingClientRect();
        return {
          width: Math.round(rect.width || el.offsetWidth || 0),
          height: Math.round(rect.height || el.offsetHeight || 0),
          top: Math.round((rect.top || 0) + (window.scrollY || 0))
        };
      } catch(e) {
        return {width: 0, height: 0, top: 0};
      }
    }
    function collectRenderedDocumentImages() {
      document.querySelectorAll('img').forEach(function(img) {
        var rect = rectMeta(img);
        [
          img.currentSrc,
          img.src,
          img.getAttribute('data-src'),
          img.getAttribute('data-original'),
          img.getAttribute('data-lazy-src'),
          img.getAttribute('data-lazyload-src'),
          img.getAttribute('data-img'),
          img.getAttribute('data-url'),
          img.getAttribute('original-src'),
          img.getAttribute('lazy-src'),
          packetFirstSrcFromSrcset(img.getAttribute('srcset'))
        ].forEach(function(url) {
          rememberRenderedUrl(url, {
            tag: 'img',
            source: 'document_img_or_lazy_attribute',
            width: img.naturalWidth || rect.width,
            height: img.naturalHeight || rect.height,
            top: rect.top,
            context: elementContext(img)
          });
        });
      });
      document.querySelectorAll('source').forEach(function(sourceEl) {
        var parent = sourceEl.parentElement || sourceEl;
        var rect = rectMeta(parent);
        rememberRenderedUrl(packetFirstSrcFromSrcset(sourceEl.getAttribute('srcset')), {
          tag: 'source',
          source: 'picture_source_srcset',
          width: rect.width,
          height: rect.height,
          top: rect.top,
          context: elementContext(parent)
        });
      });
      document.querySelectorAll('[style*="background"]').forEach(function(el) {
        var styleText = el.getAttribute('style') || '';
        var rect = rectMeta(el);
        var matches = styleText.match(/url\(([^)]+)\)/g) || [];
        matches.forEach(function(match) {
          var url = match.replace(/^url\(/, '').replace(/\)$/, '').replace(/["']/g, '');
          rememberRenderedUrl(url, {
            tag: (el.tagName || '').toLowerCase(),
            source: 'inline_css_background_image',
            width: rect.width,
            height: rect.height,
            top: rect.top,
            context: elementContext(el)
          });
        });
      });
      document.querySelectorAll('iframe').forEach(function(frame) {
        var rect = rectMeta(frame);
        iframeDebug.push({
          src: (frame.getAttribute('src') || '').substring(0, 500),
          width: rect.width,
          height: rect.height,
          top: rect.top,
          context: elementContext(frame).substring(0, 300)
        });
        try {
          var doc = frame.contentDocument;
          if (!doc) return;
          doc.querySelectorAll('img').forEach(function(img) {
            var frameRect = rectMeta(img);
            [
              img.currentSrc,
              img.src,
              img.getAttribute('data-src'),
              img.getAttribute('data-original'),
              packetFirstSrcFromSrcset(img.getAttribute('srcset'))
            ].forEach(function(url) {
              rememberRenderedUrl(url, {
                tag: 'iframe img',
                source: 'same_origin_iframe_img',
                width: img.naturalWidth || frameRect.width,
                height: img.naturalHeight || frameRect.height,
                top: rect.top + frameRect.top,
                context: elementContext(frame) + ' :: ' + elementContext(img)
              });
            });
          });
        } catch(e) {}
      });
    }
    if (fastImageEvidence && fastImageEvidence.detail_image_urls) {
      fastImageEvidence.detail_image_urls.forEach(function(url) {
        rememberUrl(url);
        rememberRenderedUrl(url, {
          tag: 'fast extractor',
          source: 'fast_structured_detail_image',
          width: 0,
          height: 0,
          top: 0,
          context: 'structured detail image evidence'
        });
      });
    }
    collectRenderedDocumentImages();
    (shadowEvidence.image_urls || []).forEach(function(item) {
      rememberUrl(item.url);
      rememberRenderedUrl(item.url, {
        tag: 'shadow img',
        source: item.source || 'shadow_dom_img_or_lazy_attribute',
        width: item.width || 0,
        height: item.height || 0,
        top: item.top || 0,
        context: item.context || ''
      });
    });
    (shadowEvidence.text_samples || []).forEach(function(item) {
      if (item && item.text) visibleTextParts.push(String(item.text).substring(0, 3000));
    });
    (shadowEvidence.html_samples || []).forEach(function(item) {
      if (item && item.html) detailHtmlParts.push(String(item.html).substring(0, 12000));
    });
    nodes.forEach(function(el) {
      var text = (el.innerText || el.textContent || '').trim();
      var html = el.innerHTML || '';
      var rect = rectMeta(el);
      nodeDebug.push({
        tag: (el.tagName || '').toLowerCase(),
        id: el.id || '',
        className: (typeof el.className === 'string' ? el.className : '').substring(0, 220),
        text_len: text.length,
        html_len: html.length,
        img_count: el.querySelectorAll('img').length,
        top: rect.top,
        width: rect.width,
        height: rect.height
      });
      if (text) visibleTextParts.push(text.substring(0, 8000));
      if (html) detailHtmlParts.push(html.substring(0, 20000));
      el.querySelectorAll('img').forEach(function(img) {
        [
          img.currentSrc,
          img.src,
          img.getAttribute('data-src'),
          img.getAttribute('data-original'),
          img.getAttribute('data-lazy-src'),
          img.getAttribute('data-lazyload-src'),
          img.getAttribute('data-img'),
          img.getAttribute('data-url'),
          img.getAttribute('original-src'),
          img.getAttribute('lazy-src'),
          packetFirstSrcFromSrcset(img.getAttribute('srcset'))
        ].forEach(rememberUrl);
      });
      packetImageUrlsFromText(html).forEach(rememberUrl);
    });
    return {
      captured_at: new Date().toISOString(),
      url: window.location.href,
      node_count: nodes.length,
      visible_text: visibleTextParts.join('\n').substring(0, 30000),
      detail_html: detailHtmlParts.join('\n').substring(0, 60000),
      detail_image_urls: detailImageUrls.slice(0, 160),
      fast_image_evidence: fastImageEvidence ? {
        main_image_urls: (fastImageEvidence.main_image_urls || []).slice(0, 40),
        gallery_image_urls: (fastImageEvidence.gallery_image_urls || []).slice(0, 80),
        sku_image_urls: (fastImageEvidence.sku_image_urls || []).slice(0, 120),
        detail_image_urls: (fastImageEvidence.detail_image_urls || []).slice(0, 160),
        groups: (fastImageEvidence.groups || []).slice(0, 220)
      } : null,
      rendered_image_urls: renderedImageUrls.slice(0, 240),
      scroll_seen_image_urls: (window.__ozon_scroll_seen_images || []).slice(0, 300),
      scroll_seen_text_samples: (window.__ozon_scroll_seen_text_samples || []).slice(0, 60),
      scroll_debug: (window.__ozon_scroll_debug || []).slice(0, 20),
      shadow_image_urls: (shadowEvidence.image_urls || []).slice(0, 160),
      shadow_text_samples: (shadowEvidence.text_samples || []).slice(0, 40),
      detail_fact_snippets: (shadowEvidence.fact_snippets || []).slice(0, 32),
      shadow_host_debug: (shadowEvidence.host_debug || []).slice(0, 40),
      node_debug: nodeDebug.slice(0, 80),
      iframe_debug: iframeDebug.slice(0, 30)
    };
  }

  function captureContextData() {
    console.log("[dbg] captureContextData called");
    // Method 0: 1688 window.context script facts. Content scripts may not see page globals directly.
    try {
      var contextScripts = document.querySelectorAll('script');
      for (var csi = 0; csi < contextScripts.length; csi++) {
        var contextScriptText = contextScripts[csi].textContent || '';
        if (contextScriptText.indexOf('productPackInfo') === -1 || contextScriptText.indexOf('unitWeight') === -1) continue;
        var unitWeightMatch = contextScriptText.match(/"productPackInfo"[\s\S]{0,600}?"unitWeight"\s*:\s*"?(\d+(?:\.\d+)?)"?/);
        if (unitWeightMatch) {
          console.log("[dbg] extracted productPackInfo.unitWeight from window.context script");
          return JSON.stringify({
            contextFacts: {
              productPackInfo: {
                fields: {
                  unitWeight: unitWeightMatch[1],
                  source: 'window.context script'
                }
              }
            }
          });
        }
      }
    } catch(e) {
      console.log("[dbg] context script productPackInfo extraction error:", e.message);
    }
    // Method 1: 直接读 window.__INIT_DATA（页面脚本已执行，全局变量可用）
    try {
      if (window.__INIT_DATA) {
        console.log("[dbg] window.__INIT_DATA found, keys:", Object.keys(window.__INIT_DATA).join(','));
        return JSON.stringify({initData: window.__INIT_DATA});
      }
    } catch(e) {
      console.log("[dbg] __INIT_DATA direct error:", e.message);
    }
    // Method 1.5: 从 <script> 标签提取 __INIT_DATA（关键！1688可能不暴露到window）
    try {
      var scripts = document.querySelectorAll('script');
      for (var si = 0; si < scripts.length; si++) {
        var txt = scripts[si].textContent || '';
        if (txt.indexOf('__INIT_DATA') !== -1 && txt.indexOf('globalData') !== -1) {
          // 尝试提取 JSON
          var match = txt.match(/__INIT_DATA\s*=\s*(\{[\s\S]*?\});?\s*(?:<\/script>|$)/);
          if (match) {
            try {
              var parsed = JSON.parse(match[1]);
              console.log("[dbg] extracted __INIT_DATA from script tag, keys:", Object.keys(parsed).join(','));
              return JSON.stringify({initData: parsed});
            } catch(parseErr) {
              // JSON解析失败，尝试提取关键部分
              console.log("[dbg] script tag JSON parse failed, trying substring extraction");
            }
          }
        }
      }
    } catch(e) {
      console.log("[dbg] script tag extraction error:", e.message);
    }
    // Method 2: window.initData
    try {
      if (window.initData) {
        console.log("[dbg] using window.initData");
        return JSON.stringify({initData: window.initData});
      }
    } catch(e) {}
    // Method 3: window.context (完整路径)
    try {
      var ctx = window.context;
      if (ctx && ctx.result && ctx.result.data) {
        var d = ctx.result.data;
        var contextFacts = {};
        if (d.productPackInfo) contextFacts.productPackInfo = d.productPackInfo;
        if (d.productDetailModule && d.productDetailModule.productPageInfo) {
          contextFacts.productPageInfo = d.productDetailModule.productPageInfo;
        }
        if (Object.keys(contextFacts).length > 0) {
          console.log("[dbg] using context product facts");
          return JSON.stringify({contextFacts: contextFacts});
        }
        if (d.Root && d.Root.fields && d.Root.fields.dataJson) {
          var dj = d.Root.fields.dataJson;
          if (dj && dj.skuModel) {
            console.log("[dbg] using context.skuModel");
            return JSON.stringify({skuModel: dj.skuModel});
          }
        }
      }
    } catch(e) {}
    // Method 3.5: 从 HTML body 中直接提取 skuInfoMap（关键后备方案！）
    try {
      var html = document.body.innerHTML;
      if (html.indexOf('skuInfoMap') !== -1) {
        // 提取 skuInfoMap JSON 对象
        var skuMatch = html.match(/"skuInfoMap"\s*:\s*(\{[^}]+\{[^}]*\}[^}]*\})/);
        if (skuMatch) {
          console.log("[dbg] found skuInfoMap in HTML body");
          // 尝试解析为 JSON
          try {
            var skuMapStr = skuMatch[1];
            // 找到完整的 JSON 对象（可能嵌套）
            var braceCount = 0, startPos = html.indexOf('"skuInfoMap"');
            var jsonStart = html.indexOf('{', startPos + 11);
            for (var ji = jsonStart; ji < html.length; ji++) {
              if (html[ji] === '{') braceCount++;
              if (html[ji] === '}') braceCount--;
              if (braceCount === 0) {
                var fullJson = html.substring(jsonStart, ji + 1);
                var skuInfoMap = JSON.parse(fullJson);
                console.log("[dbg] extracted skuInfoMap from HTML, SKUs:", Object.keys(skuInfoMap).length);
                return JSON.stringify({skuInfoMap: skuInfoMap});
              }
            }
          } catch(e) {
            console.log("[dbg] skuInfoMap parse error:", e.message);
          }
        }
      }
    } catch(e) {
      console.log("[dbg] HTML extraction error:", e.message);
    }
    // Method 4: captured SKU API data (XHR/fetch interceptor)
    try {
      var captured = window.__ozon_captured_sku_api;
      if (captured && captured.length > 0) {
        for (var ci = captured.length - 1; ci >= 0; ci--) {
          var item = captured[ci];
          if (item.data && item.data.indexOf('sku') >= 0 && item.data.indexOf('price') >= 0) {
            console.log("[dbg] using captured API data from", item.url.substring(0,60));
            return JSON.stringify({capturedApi: item.data.substring(0, 50000)});
          }
        }
      }
    } catch(e) {}
    // DIAGNOSTIC: dump what data IS available
    console.log("[DIAG] __INIT_DATA in script tags: false");
    console.log("[DIAG] window.initData:", typeof window.initData);
    console.log("[DIAG] window.context:", typeof window.context);
    console.log("[DIAG] window.__ozon_captured_sku_api:", window.__ozon_captured_sku_api ? window.__ozon_captured_sku_api.length : 0);
    if (window.__ozon_captured_sku_api && window.__ozon_captured_sku_api.length > 0) {
      for (var di = 0; di < window.__ozon_captured_sku_api.length; di++) {
        console.log("[DIAG] captured[" + di + "].url:", (window.__ozon_captured_sku_api[di].url || "").substring(0, 80));
      }
    }
    console.log("[dbg] no data found");
    return "";
  }

  async function preloadDetailImagesBeforeCapture() {
    try {
      var originalX = window.scrollX || 0;
      var originalY = window.scrollY || 0;
      window.__ozon_scroll_seen_images = [];
      window.__ozon_scroll_seen_text_samples = [];
      window.__ozon_scroll_debug = [];
      var scrollSeen = {};
      var scrollTextSeen = {};
      function normalizeScrollSeenUrl(url) {
        if (!url || typeof url !== 'string') return '';
        var cleaned = url.trim().replace(/\\\//g, '/').replace(/["']/g, '');
        if (cleaned.indexOf('//') === 0) cleaned = 'https:' + cleaned;
        if (cleaned.indexOf('http') !== 0) return '';
        if (cleaned.indexOf('alicdn.com') === -1 && cleaned.indexOf('1688.com') === -1) return '';
        if (cleaned.indexOf('placeholder') !== -1 || /\.svg(?:\?|$)/i.test(cleaned)) return '';
        return cleaned;
      }
      function rememberScrollImage(url, el, source) {
        try {
          var normalized = normalizeScrollSeenUrl(url);
          if (!normalized || scrollSeen[normalized]) return;
          scrollSeen[normalized] = true;
          var rect = el && el.getBoundingClientRect ? el.getBoundingClientRect() : {width: 0, height: 0, top: 0};
          window.__ozon_scroll_seen_images.push({
            url: normalized,
            source: source || '',
            width: Math.round((el && el.naturalWidth) || rect.width || 0),
            height: Math.round((el && el.naturalHeight) || rect.height || 0),
            top: Math.round((rect.top || 0) + (window.scrollY || 0)),
            scroll_y: Math.round(window.scrollY || 0),
            target: window.__ozon_current_scroll_target || '',
            target_scroll_top: Math.round(window.__ozon_current_scroll_top || 0),
            context: el && el.className ? String(el.className).substring(0, 240) : ''
          });
        } catch(e) {}
      }
      function rememberScrollTextSample() {
        try {
          var text = (document.body && (document.body.innerText || document.body.textContent) || '').trim();
          if (!text) return;
          var key = (window.__ozon_current_scroll_target || '') + ':' + Math.round(window.__ozon_current_scroll_top || window.scrollY || 0);
          if (scrollTextSeen[key]) return;
          scrollTextSeen[key] = true;
          var keywords = ['净重', '毛重', '毛总', '重量', '尺寸', '规格', '650', '750'];
          var hitIndex = -1;
          for (var i = 0; i < keywords.length; i++) {
            var idx = text.indexOf(keywords[i]);
            if (idx >= 0 && (hitIndex < 0 || idx < hitIndex)) hitIndex = idx;
          }
          var start = hitIndex >= 0 ? Math.max(0, hitIndex - 500) : 0;
          window.__ozon_scroll_seen_text_samples.push({
            target: window.__ozon_current_scroll_target || '',
            target_scroll_top: Math.round(window.__ozon_current_scroll_top || 0),
            window_scroll_y: Math.round(window.scrollY || 0),
            has_weight_hint: hitIndex >= 0,
            text: text.substring(start, start + 1800)
          });
        } catch(e) {}
      }
      function firstScrollSrcFromSrcset(srcset) {
        if (!srcset || typeof srcset !== 'string') return '';
        var parts = srcset.split(',');
        for (var i = 0; i < parts.length; i++) {
          var candidate = parts[i].trim().split(/\s+/)[0];
          if (candidate) return candidate;
        }
        return '';
      }
      function captureImagesAtCurrentScroll() {
        document.querySelectorAll('img').forEach(function(img) {
          [
            img.currentSrc,
            img.src,
            img.getAttribute('data-src'),
            img.getAttribute('data-original'),
            img.getAttribute('data-lazy-src'),
            img.getAttribute('data-lazyload-src'),
            img.getAttribute('data-img'),
            img.getAttribute('data-url'),
            img.getAttribute('original-src'),
            img.getAttribute('lazy-src'),
            firstScrollSrcFromSrcset(img.getAttribute('srcset'))
          ].forEach(function(url) {
            rememberScrollImage(url, img, 'scroll_seen_img_or_lazy_attribute');
          });
        });
        document.querySelectorAll('[style*="background"]').forEach(function(el) {
          var matches = (el.getAttribute('style') || '').match(/url\(([^)]+)\)/g) || [];
          matches.forEach(function(match) {
            rememberScrollImage(
              match.replace(/^url\(/, '').replace(/\)$/, '').replace(/["']/g, ''),
              el,
              'scroll_seen_background_image'
            );
          });
        });
        captureShadowImagesAtCurrentScroll();
        rememberScrollTextSample();
      }
      function captureShadowImagesAtCurrentScroll() {
        try {
          var shadowEvidence = collectOpenShadowDomEvidence({
            maxHosts: 40,
            maxImages: 120,
            maxTextSamples: 12,
            maxHtmlSamples: 4,
            maxFactSnippets: 12
          });
          (shadowEvidence.image_urls || []).forEach(function(item) {
            rememberScrollImage(item.url, null, item.source || 'shadow_dom_img_or_lazy_attribute');
          });
          (shadowEvidence.text_samples || []).forEach(function(item) {
            if (!item || !item.text) return;
            var key = 'shadow:' + (item.context || '') + ':' + String(item.text).substring(0, 100);
            if (scrollTextSeen[key]) return;
            scrollTextSeen[key] = true;
            window.__ozon_scroll_seen_text_samples.push({
              target: window.__ozon_current_scroll_target || '',
              target_scroll_top: Math.round(window.__ozon_current_scroll_top || 0),
              window_scroll_y: Math.round(window.scrollY || 0),
              has_weight_hint: !!item.has_weight_hint,
              source: item.source || 'shadow_dom_text_sample',
              context: item.context || '',
              text: String(item.text).substring(0, 1800)
            });
          });
        } catch(e) {}
      }
      function scrollTargetName(target, index) {
        if (target === window) return 'window';
        var tag = (target.tagName || '').toLowerCase();
        var id = target.id ? ('#' + target.id) : '';
        var cls = typeof target.className === 'string' && target.className ? ('.' + target.className.trim().replace(/\s+/g, '.')).substring(0, 120) : '';
        return (tag + id + cls) || ('element_' + index);
      }
      function collectScrollableTargets() {
        var targets = [window];
        var seenTargets = [];
        document.querySelectorAll('body, main, #root, #app, [class], [id]').forEach(function(el) {
          try {
            if (!el || seenTargets.indexOf(el) >= 0) return;
            seenTargets.push(el);
            var scrollHeight = el.scrollHeight || 0;
            var clientHeight = el.clientHeight || 0;
            if (scrollHeight <= clientHeight + 250) return;
            var style = window.getComputedStyle ? window.getComputedStyle(el) : null;
            var overflowY = style ? (style.overflowY || style.overflow || '') : '';
            var rect = el.getBoundingClientRect();
            var likelyScrollable = /auto|scroll|overlay/i.test(overflowY) || rect.height >= 300 || el === document.body;
            if (likelyScrollable) targets.push(el);
          } catch(e) {}
        });
        targets.sort(function(a, b) {
          var ah = a === window ? Math.max(document.body ? document.body.scrollHeight : 0, document.documentElement ? document.documentElement.scrollHeight : 0) : (a.scrollHeight || 0);
          var bh = b === window ? Math.max(document.body ? document.body.scrollHeight : 0, document.documentElement ? document.documentElement.scrollHeight : 0) : (b.scrollHeight || 0);
          return bh - ah;
        });
        return targets.slice(0, 8);
      }
      function targetScrollHeight(target) {
        if (target === window) {
          return Math.max(
            document.body ? document.body.scrollHeight : 0,
            document.documentElement ? document.documentElement.scrollHeight : 0
          );
        }
        return target.scrollHeight || 0;
      }
      function targetViewportHeight(target) {
        if (target === window) return window.innerHeight || 900;
        return target.clientHeight || 600;
      }
      function targetCurrentScroll(target) {
        if (target === window) return window.scrollY || document.documentElement.scrollTop || document.body.scrollTop || 0;
        return target.scrollTop || 0;
      }
      function setTargetScroll(target, x, y) {
        if (target === window) {
          window.scrollTo(x, y);
        } else {
          target.scrollTop = y;
          target.dispatchEvent(new Event('scroll', { bubbles: true }));
        }
      }
      var targets = collectScrollableTargets();
      var totalStops = 0;
      for (var t = 0; t < targets.length; t++) {
        var target = targets[t];
        var name = scrollTargetName(target, t);
        var originalTargetScroll = targetCurrentScroll(target);
        var previousHeight = -1;
        for (var pass = 0; pass < 3; pass++) {
          var maxY = targetScrollHeight(target);
          var viewport = targetViewportHeight(target);
          var heightStable = pass > 0 && Math.abs(maxY - previousHeight) < 80;
          var stops = [];
          for (var y = 0; y < maxY; y += Math.max(420, Math.floor(viewport * 0.75))) {
            stops.push(y);
          }
          if (maxY > 0) stops.push(maxY);
          var maxStops = Math.min(stops.length, 42);
          window.__ozon_scroll_debug.push({
            target: name,
            dynamic_pass: pass,
            height_stable: heightStable,
            scroll_height: Math.round(maxY),
            viewport_height: Math.round(viewport),
            stop_count: maxStops,
            original_scroll_top: Math.round(originalTargetScroll)
          });
          for (var i = 0; i < maxStops; i++) {
            window.__ozon_current_scroll_target = name;
            window.__ozon_current_scroll_top = stops[i];
            setTargetScroll(target, originalX, stops[i]);
            window.dispatchEvent(new Event('scroll'));
            await _sleep(360);
            captureImagesAtCurrentScroll();
            totalStops += 1;
          }
          if (heightStable) break;
          previousHeight = maxY;
          await _sleep(420);
        }
        setTargetScroll(target, originalX, originalTargetScroll);
      }
      await _sleep(900);
      captureImagesAtCurrentScroll();
      window.scrollTo(originalX, originalY);
      window.dispatchEvent(new Event('scroll'));
      await _sleep(120);
      console.log('[采集] 已预加载详情区图片，滚动目标:', targets.length, '滚动点:', totalStops, '滚动期间图片:', window.__ozon_scroll_seen_images.length);
    } catch(e) {
      console.log('[采集] 详情图预加载失败:', e.message);
    }
  }

  function captureAllImages() {
    try {
      var items = [];
      var seen = {};
      function decodeHtmlEntities(value) {
        if (!value || typeof value !== 'string') return '';
        try {
          var textarea = document.createElement('textarea');
          textarea.innerHTML = value;
          return textarea.value || value;
        } catch(e) {
          return value;
        }
      }
      function normalizeImageUrl(url) {
        try {
          if (window.Ozon1688ImageExtractor && window.Ozon1688ImageExtractor.normalizeImageUrl) {
            return window.Ozon1688ImageExtractor.normalizeImageUrl(url, window.location.href);
          }
        } catch(e) {}
        if (!url || typeof url !== 'string') return '';
        var cleaned = decodeHtmlEntities(url).trim();
        if (!cleaned || cleaned.indexOf('data:') === 0 || cleaned.indexOf('blob:') === 0) return '';
        if (cleaned.indexOf('//') === 0) cleaned = 'https:' + cleaned;
        cleaned = cleaned.replace(/["'\\]/g, '').replace('_.webp', '').replace('.webp', '');
        if (cleaned.indexOf('http') !== 0) return '';
        if (cleaned.indexOf('.1688.com') === -1 && cleaned.indexOf('alicdn.com') === -1) return '';
        if (cleaned.indexOf('placeholder') !== -1 || cleaned.indexOf('/icon') !== -1) return '';
        if (/\.svg(?:\?|$)/i.test(cleaned)) return '';
        if (cleaned.indexOf('dmtracking.1688.com') >= 0) return '';
        if (/[-_]tps-\d+-\d+\./i.test(cleaned)) return '';
        if (/-\d+-tps-\d+-\d+\./i.test(cleaned)) return '';
        if (/\/tfs\/.*-\d{1,3}-\d{1,3}\./i.test(cleaned)) return '';
        if (/\.(?:search|summ|sum)\./i.test(cleaned)) return '';
        if (/\.(?:220x220|310x310|250x250)\./i.test(cleaned) || /_\d{2,3}x\d{2,3}\./i.test(cleaned)) return '';
        if (cleaned.indexOf('-0-tbvideo') >= 0 || cleaned.indexOf('/cms/upload/') >= 0) return '';
        cleaned = cleaned.replace(/(\.(?:jpg|jpeg|png|gif|webp))_(?:b|sum)\.(?:jpg|jpeg|png|gif|webp)([?#].*)?$/i, '$1$2');
        return cleaned;
      }
      function imageOwnerIdsFromUrl(url) {
        var ids = [];
        var text = String(url || '');
        var bangMatches = text.match(/!!(\d{8,})/g) || [];
        bangMatches.forEach(function(match) {
          ids.push(match.replace('!!', ''));
        });
        var underscoreMatches = text.match(/_!!(\d{8,})/g) || [];
        underscoreMatches.forEach(function(match) {
          ids.push(match.replace('_!!', ''));
        });
        return ids.filter(function(id, index) { return ids.indexOf(id) === index; });
      }
      function firstSrcFromSrcset(srcset) {
        if (!srcset || typeof srcset !== 'string') return '';
        var parts = srcset.split(',');
        for (var i = 0; i < parts.length; i++) {
          var candidate = parts[i].trim().split(/\s+/)[0];
          if (normalizeImageUrl(candidate)) return candidate;
        }
        return '';
      }
      function normalizeDetailUrl(url) {
        if (!url || typeof url !== 'string') return '';
        var cleaned = decodeHtmlEntities(url).trim().replace(/\\\//g, '/').replace(/["']/g, '');
        if (cleaned.indexOf('//') === 0) cleaned = 'https:' + cleaned;
        if (cleaned.indexOf('http') !== 0) return '';
        if (cleaned.indexOf('itemcdn.tmall.com/1688offer/') === -1 && cleaned.indexOf('alicdn.com') === -1 && cleaned.indexOf('1688.com') === -1) return '';
        return cleaned;
      }
      function extractImageUrlsFromText(text) {
        var urls = [];
        if (!text || typeof text !== 'string') return urls;
        var decoded = decodeHtmlEntities(text).replace(/\\\//g, '/');
        var patterns = [
          /https?:\/\/[^"'\\\s<>)]*(?:alicdn|1688)[^"'\\\s<>)]*\.(?:jpg|jpeg|png|webp)/ig,
          /\/\/[^"'\\\s<>)]*(?:alicdn|1688)[^"'\\\s<>)]*\.(?:jpg|jpeg|png|webp)/ig
        ];
        patterns.forEach(function(pattern) {
          var matches = decoded.match(pattern) || [];
          matches.forEach(function(url) { urls.push(url); });
        });
        return urls;
      }
      function extract1688DescriptionDetailUrls() {
        var urls = [];
        var seenDetailUrls = {};
        var foundStructuredDetailUrl = false;
        function addDetailUrl(url) {
          var normalized = normalizeDetailUrl(url);
          if (!normalized || seenDetailUrls[normalized]) return;
          seenDetailUrls[normalized] = true;
          urls.push(normalized);
        }
        function addStructuredDetailUrl(url) {
          var before = urls.length;
          addDetailUrl(url);
          if (urls.length > before) foundStructuredDetailUrl = true;
        }
        function visitStructuredContext(value, depth, seenObjects) {
          if (!value || depth > 8) return;
          if (typeof value !== 'object') return;
          if (seenObjects.indexOf(value) >= 0) return;
          seenObjects.push(value);
          if (
            value.description &&
            value.description.fields &&
            typeof value.description.fields.detailUrl === 'string'
          ) {
            addStructuredDetailUrl(value.description.fields.detailUrl);
          }
          if (value.fields && typeof value.fields.detailUrl === 'string') {
            addStructuredDetailUrl(value.fields.detailUrl);
          }
          if (typeof value.detailUrl === 'string') {
            var keys = Object.keys(value).join(' ').toLowerCase();
            if (keys.indexOf('description') >= 0 || keys.indexOf('fields') >= 0) {
              addStructuredDetailUrl(value.detailUrl);
            }
          }
          Object.keys(value).slice(0, 120).forEach(function(key) {
            if (/recommend|similar|related|shop|seller|ads?|marketing|banner/i.test(key)) return;
            visitStructuredContext(value[key], depth + 1, seenObjects);
          });
        }
        try {
          [
            window.context,
            window.__INIT_DATA,
            window.__INITIAL_STATE__,
            window.__GLOBAL_DATA__,
            window.__PAGE_DATA__
          ].forEach(function(contextValue) {
            visitStructuredContext(contextValue, 0, []);
          });
        } catch(e) {
          console.log('[采集] 结构化详情入口读取异常:', e.message);
        }
        // Structured detailUrl can point at stale/cross-offer description content on 1688.
        // Keep scanning scripts so current-offer detail entries can also be collected.
        document.querySelectorAll('script').forEach(function(script) {
          var text = script.textContent || '';
          if (text.indexOf('detailUrl') === -1 && text.indexOf('description') === -1) return;
          var decoded = decodeHtmlEntities(text).replace(/\\\//g, '/');
          var matches = decoded.match(/["']detailUrl["']\s*:\s*["']([^"']+)["']/ig) || [];
          matches.forEach(function(match) {
            var valueMatch = match.match(/["']detailUrl["']\s*:\s*["']([^"']+)["']/i);
            if (valueMatch) addDetailUrl(valueMatch[1]);
          });
          var fieldMatches = decoded.match(/https?:\/\/itemcdn\.tmall\.com\/1688offer\/[^"',\s<>)}]+/ig) || [];
          fieldMatches.forEach(addDetailUrl);
        });
        return urls;
      }
      function fetchTextSync(url) {
        try {
          var xhr = new XMLHttpRequest();
          xhr.open('GET', url, false);
          xhr.send(null);
          if (xhr.status >= 200 && xhr.status < 300) return xhr.responseText || '';
          console.log('[采集] 详情入口读取失败:', url, xhr.status);
        } catch(e) {
          console.log('[采集] 详情入口读取异常:', url, e.message);
        }
        return '';
      }
      function collectTrustedOwnerIds() {
        var ownerIds = {};
        function addUrl(url) {
          var normalized = normalizeImageUrl(url);
          imageOwnerIdsFromUrl(normalized).forEach(function(id) {
            ownerIds[id] = true;
          });
        }
        document.querySelectorAll('img').forEach(function(img) {
          var context = domContext(img).toLowerCase();
          var isProductImage = (
            context.indexOf('gallery') >= 0 ||
            context.indexOf('preview') >= 0 ||
            context.indexOf('magnifier') >= 0 ||
            context.indexOf('carousel') >= 0 ||
            context.indexOf('main-image') >= 0 ||
            context.indexOf('sku') >= 0 ||
            context.indexOf('主图') >= 0
          );
          if (!isProductImage) return;
          [
            img.currentSrc,
            img.src,
            img.getAttribute('data-src'),
            img.getAttribute('data-original'),
            img.getAttribute('data-lazy-src'),
            img.getAttribute('data-lazyload-src'),
            img.getAttribute('data-img'),
            img.getAttribute('data-url'),
            img.getAttribute('original-src'),
            img.getAttribute('lazy-src'),
            firstSrcFromSrcset(img.getAttribute('srcset'))
          ].forEach(addUrl);
        });
        return ownerIds;
      }
      var trustedOwnerIds = collectTrustedOwnerIds();
      function isSameProductOwner(url) {
        var trusted = Object.keys(trustedOwnerIds);
        if (!trusted.length) return true;
        var ids = imageOwnerIdsFromUrl(url);
        if (!ids.length) return true;
        return ids.some(function(id) { return !!trustedOwnerIds[id]; });
      }
      function classifyImage(meta) {
        if (meta && meta.source_role) {
          return {role: meta.source_role, reason: meta.selection_reason || 'fast_image_extractor'};
        }
        var contextParts = [];
        var el = meta.element;
        for (var depth = 0; el && depth < 4; depth++) {
          contextParts.push(el.id || '');
          contextParts.push(el.className || '');
          contextParts.push(el.getAttribute && (el.getAttribute('data-spm') || ''));
          el = el.parentElement;
        }
        var reason = (meta.selection_reason || '').toLowerCase();
        var url = meta.url || '';
        var context = (contextParts.join(' ') + ' ' + (meta.context || '') + ' ' + (meta.alt || '')).toLowerCase();
        var ratio = meta.width > 0 ? meta.height / meta.width : 0;
        var specContext = (
          context.indexOf('规格') >= 0 ||
          context.indexOf('参数') >= 0 ||
          context.indexOf('尺寸') >= 0 ||
          context.indexOf('重量') >= 0 ||
          context.indexOf('净重') >= 0 ||
          context.indexOf('毛重') >= 0 ||
          context.indexOf('spec') >= 0 ||
          context.indexOf('parameter') >= 0 ||
          context.indexOf('package') >= 0
        );
        var explicitDetailContext = (
          context.indexOf('offer-detail') >= 0 ||
          context.indexOf('mod-detail') >= 0 ||
          context.indexOf('detail-desc') >= 0 ||
          context.indexOf('description') >= 0 ||
          context.indexOf('html-description') >= 0 ||
          context.indexOf('v-detail-o') >= 0 ||
          context.indexOf('desc') >= 0 ||
          context.indexOf('rich') >= 0 ||
          context.indexOf('详情') >= 0
        );
        var galleryContext = (
          context.indexOf('gallery') >= 0 ||
          context.indexOf('preview') >= 0 ||
          context.indexOf('magnifier') >= 0 ||
          context.indexOf('carousel') >= 0 ||
          context.indexOf('main-image') >= 0 ||
          context.indexOf('主图') >= 0
        );
        if (
          context.indexOf('sku') >= 0 ||
          context.indexOf('sku-prop') >= 0 ||
          context.indexOf('sku-item') >= 0 ||
          context.indexOf('sku-list') >= 0
        ) return {role: 'sku_image', reason: 'sku_context'};
        if (
          context.indexOf('卖点') >= 0 ||
          context.indexOf('selling') >= 0 ||
          context.indexOf('feature') >= 0 ||
          context.indexOf('benefit') >= 0 ||
          context.indexOf('优势') >= 0 ||
          context.indexOf('场景') >= 0 ||
          context.indexOf('功能') >= 0
        ) return {role: 'selling_point_image', reason: 'selling_point_context'};
        if (galleryContext) {
          return {role: 'gallery_image', reason: 'gallery_context'};
        }
        if (reason.indexOf('shadow_dom_detail_image_url') >= 0) {
          return {role: 'detail_image', reason: 'shadow_dom_detail_image_url'};
        }
        if (
          (reason.indexOf('1688_detail_source') >= 0 || reason.indexOf('1688_description_detail_url') >= 0) &&
          !isSameProductOwner(url)
        ) {
          return {role: 'unknown_image', reason: 'detail_source_owner_mismatch'};
        }
        if (reason.indexOf('detail_evidence_packet') >= 0 && !isSameProductOwner(url)) {
          return {role: 'unknown_image', reason: 'detail_evidence_owner_mismatch'};
        }
        // 优先处理 detailEvidencePacket 的图片 - 这些是真正的详情图
        if (reason.indexOf('detail_evidence_packet') >= 0) {
          // 大尺寸图片（>=400px）更可能是详情图
          if (meta.width >= 400 || meta.height >= 400) {
            return {role: 'detail_image', reason: 'detail_evidence_packet_large_image'};
          }
          // 中等尺寸但有详情上下文的也是详情图
          if (meta.width >= 200 || meta.height >= 200) {
            return {role: 'detail_image', reason: 'detail_evidence_packet_medium_image'};
          }
          return {role: 'detail_image', reason: 'detail_evidence_packet_candidate'};
        }
        if (reason.indexOf('1688_detail_source') >= 0 || reason.indexOf('1688_description_detail_url') >= 0) {
          return {role: 'detail_image', reason: '1688_detail_source_url'};
        }
        if (reason.indexOf('detail_container') >= 0 && (explicitDetailContext || specContext)) {
          return {role: 'detail_image', reason: 'detail_container_html_url'};
        }
        if (explicitDetailContext && !galleryContext) {
          return {role: 'detail_image', reason: ratio >= 2.2 ? 'tall_image_ratio_with_detail_context' : 'detail_dom_context'};
        }
        if (ratio >= 2.2 && specContext && !galleryContext) {
          return {role: 'unknown_image', reason: 'tall_spec_image_without_detail_source'};
        }
        if (ratio >= 2.2) {
          return {role: 'unknown_image', reason: 'tall_image_without_detail_source'};
        }
        return {role: 'unknown_image', reason: 'no_strong_role_signal'};
      }
      function domContext(img) {
        var parts = [];
        var el = img;
        for (var depth = 0; el && depth < 4; depth++) {
          var tag = (el.tagName || '').toLowerCase();
          var id = el.id ? ('#' + el.id) : '';
          var cls = typeof el.className === 'string' && el.className ? ('.' + el.className.trim().replace(/\s+/g, '.')) : '';
          if (tag || id || cls) parts.push((tag + id + cls).substring(0, 160));
          el = el.parentElement;
        }
        return parts.join(' < ');
      }
      function pushImage(url, meta) {
        var s = normalizeImageUrl(url);
        if (!s || seen[s]) return;
        seen[s] = true;
        meta = meta || {};
        meta.url = s;
        var classification = classifyImage(meta);
        var role = classification.role || 'unknown_image';
        items.push({
          url: s,
          source_role: role,
          image_role_reason: classification.reason || '',
          natural_width: meta.width || 0,
          natural_height: meta.height || 0,
          alt: meta.alt || '',
          dom_context: meta.element ? domContext(meta.element) : (meta.context || ''),
          selection_reason: meta.selection_reason || role,
          index: items.length
        });
      }
      function pushDetailEvidencePacketImages(packet) {
        if (!packet || typeof packet !== 'object') return;
        [
          ['detail_image_urls', 'detail_evidence_packet_detail_image_urls'],
          ['rendered_image_urls', 'detail_evidence_packet_rendered_image_urls'],
          ['scroll_seen_image_urls', 'detail_evidence_packet_scroll_seen_image_urls'],
          ['shadow_image_urls', 'detail_evidence_packet_shadow_image_urls']
        ].forEach(function(pair) {
          var field = pair[0];
          var reason = pair[1];
          var values = packet[field] || [];
          if (!Array.isArray(values)) return;
          values.forEach(function(item) {
            var url = typeof item === 'string' ? item : (item && item.url);
            if (!url) return;
            pushImage(url, {
              width: (item && item.width) || 0,
              height: (item && item.height) || 0,
              context: ((item && item.context) || '') + ' detailEvidencePacket 详情 description',
              selection_reason: reason
            });
          });
        });
      }
      if (window.Ozon1688ImageExtractor && window.Ozon1688ImageExtractor.extractPageImageEvidence) {
        try {
          var fastEvidence = window.Ozon1688ImageExtractor.extractPageImageEvidence(document, window);
          (fastEvidence.groups || []).forEach(function(item) {
            var role = 'unknown_image';
            if (item.type === 'detail') role = 'detail_image';
            if (item.type === 'sku') role = 'sku_image';
            if (item.type === 'main') role = 'main_image';
            if (item.type === 'gallery') role = 'gallery_image';
            pushImage(item.url, {
              width: item.width || 0,
              height: item.height || 0,
              context: [item.type, item.groupName, item.source, 'fast_image_extractor'].join(' '),
              selection_reason: 'fast_image_extractor_' + item.type,
              source_role: role
            });
          });
        } catch(e) {
          console.log('[采集] fast image extractor failed:', e.message);
        }
      }
      var shadowEvidence = collectOpenShadowDomEvidence({
        maxHosts: 40,
        maxImages: 180,
        maxTextSamples: 20,
        maxHtmlSamples: 12,
        maxFactSnippets: 20
      });
      (shadowEvidence.image_urls || []).forEach(function(item) {
        pushImage(item.url, {
          width: item.width || 0,
          height: item.height || 0,
          context: item.context || 'shadow_dom',
          selection_reason: item.source || 'shadow_dom_img_or_lazy_attribute'
        });
      });
      document.querySelectorAll('img').forEach(function(img) {
        var urls = [
          img.currentSrc,
          img.src,
          img.getAttribute('data-src'),
          img.getAttribute('data-original'),
          img.getAttribute('data-lazy-src'),
          img.getAttribute('data-lazyload-src'),
          img.getAttribute('data-img'),
          img.getAttribute('data-url'),
          img.getAttribute('original-src'),
          img.getAttribute('lazy-src'),
          img.getAttribute('srcset'),
          firstSrcFromSrcset(img.getAttribute('srcset'))
        ];
        urls.forEach(function(url) {
          pushImage(url, {
            element: img,
            width: img.naturalWidth || parseFloat(img.getAttribute('width')) || 0,
            height: img.naturalHeight || parseFloat(img.getAttribute('height')) || 0,
            alt: img.alt || '',
            selection_reason: 'dom_img_or_lazy_attribute'
          });
        });
      });
      document.querySelectorAll('[style*="background"]').forEach(function(el) {
        var styleText = el.getAttribute('style') || '';
        var matches = styleText.match(/url\(([^)]+)\)/g) || [];
        matches.forEach(function(match) {
          var url = match.replace(/^url\(/, '').replace(/\)$/, '').replace(/["']/g, '');
          pushImage(url, {
            element: el,
            width: parseFloat(el.offsetWidth) || 0,
            height: parseFloat(el.offsetHeight) || 0,
            context: 'background-image',
            selection_reason: 'css_background_image'
          });
        });
      });
      var detailSelectors = [
        '[class*="offer-detail"]',
        '[id*="offer-detail"]',
        '[class*="detail-desc"]',
        '[id*="detail-desc"]',
        '[class*="description"]',
        '[id*="description"]',
        '[class*="rich-text"]',
        '[class*="rich-text-component"]'
      ];
      detailSelectors.forEach(function(sel) {
        document.querySelectorAll(sel).forEach(function(el) {
          var html = (el.innerHTML || '').substring(0, 120000);
          var urlMatches = extractImageUrlsFromText(html);
          urlMatches.forEach(function(url) {
            pushImage(url, {
              element: el,
              width: 0,
              height: 0,
              context: sel + ' html_image_url 详情 description',
              selection_reason: 'detail_container_html_url'
            });
          });
        });
      });
      document.querySelectorAll('script').forEach(function(script) {
        var text = (script.textContent || '').substring(0, 180000);
        if (text.indexOf('alicdn') === -1 && text.indexOf('1688') === -1) return;
        var normalizedText = text.replace(/\\\//g, '/');
        var matches = extractImageUrlsFromText(text);
        matches.forEach(function(url) {
          var pos = normalizedText.indexOf(url);
          var nearby = pos >= 0 ? normalizedText.substring(Math.max(0, pos - 180), Math.min(normalizedText.length, pos + url.length + 180)).toLowerCase() : '';
          var isDetailSource = /detail|desc|description|offerdetail|offer_detail|richtext|rich_text|详情|参数|规格|净重|毛重|尺寸/.test(nearby);
          pushImage(url, {
            width: 0,
            height: 0,
            context: isDetailSource ? ('script_image_url ' + nearby.substring(0, 240)) : 'script_image_url',
            selection_reason: isDetailSource ? '1688_detail_source_script_url' : 'script_or_api_image_url'
          });
        });
      });
      if (window.__ozon_captured_sku_api && window.__ozon_captured_sku_api.length) {
        window.__ozon_captured_sku_api.forEach(function(apiItem) {
          var text = (apiItem && apiItem.data || '').substring(0, 120000);
          var normalizedText = text.replace(/\\\//g, '/');
          var matches = extractImageUrlsFromText(text);
          matches.forEach(function(url) {
            var pos = normalizedText.indexOf(url);
            var nearby = pos >= 0 ? normalizedText.substring(Math.max(0, pos - 180), Math.min(normalizedText.length, pos + url.length + 180)).toLowerCase() : '';
            var isDetailSource = /detail|desc|description|offerdetail|offer_detail|richtext|rich_text|详情|参数|规格|净重|毛重|尺寸/.test(nearby);
            pushImage(url, {
              width: 0,
              height: 0,
              context: isDetailSource ? ('captured_api_image_url ' + nearby.substring(0, 240)) : 'captured_api_image_url',
              selection_reason: isDetailSource ? '1688_detail_source_api_url' : 'captured_api_image_url'
            });
          });
        });
      }
      extract1688DescriptionDetailUrls().forEach(function(detailUrl) {
        var detailText = fetchTextSync(detailUrl).substring(0, 300000);
        extractImageUrlsFromText(detailText).forEach(function(url) {
          pushImage(url, {
            width: 0,
            height: 0,
            context: 'description.fields.detailUrl ' + detailUrl + ' 详情 description',
            selection_reason: '1688_description_detail_url'
          });
        });
      });
      pushDetailEvidencePacketImages(captureDetailEvidencePacket());
      items.sort(function(a, b) {
        var priority = {detail_image: 0, selling_point_image: 1, unknown_image: 2, sku_image: 3, main_image: 4, gallery_image: 5};
        return (priority[a.source_role] || 9) - (priority[b.source_role] || 9);
      });
      return items.slice(0, 80);
    } catch(e) {
      console.log('[采集] 图片采集失败:', e.message);
      return [];
    }
  }

  function captureSkuHtml() {
    try {
      var el = document.querySelector("#page-content, .main-content, [class*='detail'], [class*='product'], #content, .content, [id*='detail'], main, [role='main']");
      if (el) return el.innerHTML.substring(0, 50000);
      return (document.body && document.body.innerHTML.substring(0, 50000)) || '';
    } catch(e) {}
    return '';
  }

  // ═══════════════════════════════════════════════════════
  // SKU选择提示框
  // ═══════════════════════════════════════════════════════
  function showSkuSelectionPrompt(product) {
    // 移除已有的提示框
    var existingPrompt = document.getElementById('ozon-sku-prompt');
    if (existingPrompt) existingPrompt.remove();

    var prompt = document.createElement('div');
    prompt.id = 'ozon-sku-prompt';
    prompt.innerHTML = `
      <div style="font-size:16px;font-weight:600;margin-bottom:12px;">⚠️ 请先选择SKU规格</div>
      <div style="font-size:13px;color:#666;margin-bottom:16px;line-height:1.6;">
        此商品有多个SKU规格，无法自动匹配。<br>
        <strong style="color:#ff6b35;">操作方法：</strong>在SKU数量框中输入数量（如输入1），然后点击采集按钮。
      </div>
      <div style="font-size:12px;color:#999;margin-bottom:12px;">
        当前默认选择: <strong style="color:#ff6b35;">${(product.main_sku_name || '').substring(0,40)}</strong> (¥${product.main_sku_price || 0})
      </div>
      <div style="display:flex;gap:8px;">
        <button id="ozon-sku-confirm" style="padding:8px 16px;background:#ff6b35;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;">
          使用默认SKU采集
        </button>
        <button id="ozon-sku-cancel" style="padding:8px 16px;background:#e5e5e5;color:#333;border:none;border-radius:6px;cursor:pointer;font-size:13px;">
          关闭
        </button>
      </div>
    `;
    prompt.style.cssText = `
      position: fixed;
      top: 50%;
      left: 50%;
      transform: translate(-50%, -50%);
      z-index: 9999999;
      background: #fff;
      padding: 20px 24px;
      border-radius: 12px;
      box-shadow: 0 8px 32px rgba(0,0,0,0.3);
      font-family: 'Segoe UI', system-ui, sans-serif;
      max-width: 400px;
    `;

    document.body.appendChild(prompt);

    // 确认按钮：使用默认SKU采集
    document.getElementById('ozon-sku-confirm').addEventListener('click', async function() {
      prompt.remove();
      // 强制采集（使用默认SKU）
      product.needs_manual_selection = false;
      var btn = document.getElementById('ozon-collect-btn');
      if (btn) {
        btn.innerHTML = '⏳ 采集中...';
        btn.style.pointerEvents = 'none';
        btn.style.background = '#3b82f6';

        if (typeof chrome !== 'undefined' && chrome.storage && chrome.storage.local) {
          chrome.storage.local.get(['collection'], async (result) => {
            const collection = result.collection || [];
            const productUrl = normalize1688Url(product.url_1688 || product.url || '');
            const productData = await enrichProductDataWithAliDetailFallback(buildProductData(product));
            const existingIndex = collection.findIndex(p => normalize1688Url(p.url_1688 || p.url || '') === productUrl);
            if (existingIndex >= 0) {
              collection[existingIndex] = _mergeFreshCollectionProduct(collection[existingIndex], productData);
            } else {
              collection.push(_mergeFreshCollectionProduct(null, productData));
            }
            chrome.storage.local.set({ collection }, () => {});
            btn.innerHTML = '✅ 采集成功!';
            btn.style.background = '#10b981';
            try { chrome.runtime.sendMessage({ type: 'COLLECTION_UPDATED', count: collection.length }, () => {}); } catch(e) {}
            _syncToBackend(productData, btn);
          });
        } else {
          var productData = await enrichProductDataWithAliDetailFallback(buildProductData(product));
          _syncToBackend(productData, btn);
        }
      }
    });

    // 关闭按钮
    document.getElementById('ozon-sku-cancel').addEventListener('click', function() {
      prompt.remove();
    });

    // 10秒后自动关闭
    setTimeout(function() {
      if (document.getElementById('ozon-sku-prompt')) {
        prompt.remove();
      }
    }, 10000);
  }

  // ═══════════════════════════════════════════════════════
  function addFloatingButton() {
    if (document.getElementById('ozon-collect-btn')) return;
    if (!document.head || !document.body) {
      setTimeout(addFloatingButton, 500);
      return;
    }

    const btn = document.createElement('div');
    btn.id = 'ozon-collect-btn';
    btn.dataset.ozonCollectorBuild = COLLECTOR_BUILD_TAG;
    btn.title = 'Ozon collector ' + COLLECTOR_BUILD_TAG;
    btn.innerHTML = '📋 采集此商品';
    btn.style.cssText = `
      position: fixed;
      top: 50%;
      right: 20px;
      transform: translateY(-50%);
      z-index: 999999;
      background: linear-gradient(135deg, #ff6b35, #ff8f5a);
      color: #fff;
      padding: 14px 20px;
      border-radius: 28px;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
      box-shadow: 0 4px 20px rgba(255, 107, 53, 0.5);
      font-family: 'Segoe UI', system-ui, sans-serif;
      display: flex;
      align-items: center;
      gap: 8px;
      transition: all 0.3s;
      user-select: none;
    `;

    btn.addEventListener('click', async function() {
      btn.innerHTML = '⏳ 采集中...';
      btn.style.pointerEvents = 'none';

      // 等待SKU API数据到达（最长2.5秒）
      await new Promise(function(resolve) {
        var start = Date.now();
        function check() {
          if ((window.__ozon_captured_sku_api || []).length > 0 || (Date.now() - start) > 2500) {
            resolve();
          } else {
            setTimeout(check, 300);
          }
        }
        check();
      });

      const product = extractProductFromDetailPage();

      // ★ 如果需要手动选择SKU，显示提示
      if (product.needs_manual_selection) {
        showSkuSelectionPrompt(product);
        btn.innerHTML = '⚠️ 请先选择SKU';
        btn.style.background = '#f59e0b';
        btn.style.pointerEvents = '';
        setTimeout(function() {
          btn.innerHTML = '📋 采集此商品';
          btn.style.background = '';
        }, 5000);
        return;
      }

      // 总是同步到后端：新商品存本地后同步，已采集的也重新同步
      if (typeof chrome !== 'undefined' && chrome.storage && chrome.storage.local) {
        chrome.storage.local.get(['collection'], async (result) => {
          const collection = result.collection || [];
          const productUrl = normalize1688Url(product.url_1688 || product.url || '');
          const productData = await enrichProductDataWithAliDetailFallback(buildProductData(product));
          const existingIndex = collection.findIndex(p => normalize1688Url(p.url_1688 || p.url || '') === productUrl);

      if (existingIndex < 0) {
            collection.push(_mergeFreshCollectionProduct(null, productData));
            btn.innerHTML = '🔄 同步中...';
            btn.style.background = '#10b981';
          } else {
            collection[existingIndex] = _mergeFreshCollectionProduct(collection[existingIndex], productData);
            btn.innerHTML = '🔄 重新同步...';
            btn.style.background = '#3b82f6';
          }

          chrome.storage.local.set({ collection }, () => {});
          try { chrome.runtime.sendMessage({ type: 'COLLECTION_UPDATED', count: collection.length }, () => {}); } catch(e) {}
          _syncToBackend(productData, btn);
        });
      } else {
        btn.innerHTML = '🔄 同步中...';
        btn.style.background = '#3b82f6';
        var productData = await enrichProductDataWithAliDetailFallback(buildProductData(product));
        _syncToBackend(productData, btn);
      }

      // 8秒后重置按钮
      setTimeout(function() {
        if (btn.innerHTML !== '✅ 已同步!' && btn.innerHTML !== '⚠️ 同步失败') {
          btn.innerHTML = '📋 采集此商品';
          btn.style.background = '';
          btn.style.pointerEvents = '';
        }
      }, 8000);
    });
    console.log('[采集] 悬浮按钮已添加');

    // 添加悬浮效果样式
    const style = document.createElement('style');
    style.textContent = `
      #ozon-collect-btn:hover {
        transform: translateY(-50%) scale(1.08);
        box-shadow: 0 6px 30px rgba(255, 107, 53, 0.6);
      }
      #ozon-collect-btn.needs-sku {
        background: linear-gradient(135deg, #f59e0b, #fbbf24) !important;
        animation: pulse 1.5s infinite;
      }
      @keyframes pulse {
        0% { box-shadow: 0 4px 20px rgba(245, 158, 11, 0.5); }
        50% { box-shadow: 0 4px 30px rgba(245, 158, 11, 0.8); }
        100% { box-shadow: 0 4px 20px rgba(245, 158, 11, 0.5); }
      }
    `;
    document.head.appendChild(style);
    document.body.appendChild(btn);
    window.__ozonCollectorContentReady = true;
  }

  function collectManualImageAssets() {
    var selectorGroups = [
      { role: 'main', selectors: ['#dt-tab img', '.detail-gallery-turn img.detail-gallery-img', '.img-list-wrapper img.od-gallery-img', '.od-scroller-item span', '.v-image-cover'] },
      { role: 'sku', selectors: ['.pc-sku-wrapper .prop-item-inner-wrapper', '.sku-item-wrapper', '.specification-cell', '.sku-filter-button', '.expand-view-item', '.feature-item img'] },
      { role: 'detail', selectors: ['.de-description-detail img', '#detailContentContainer img', '.html-description img'] },
      { role: 'video', selectors: ['.lib-video video'] }
    ];
    var seen = {};
    var assets = [];

    function decodeHtmlEntities(value) {
      if (!value || typeof value !== 'string') return '';
      try {
        var textarea = document.createElement('textarea');
        textarea.innerHTML = value;
        return textarea.value || value;
      } catch(e) {
        return value;
      }
    }

    function normalizeAssetUrl(url) {
      if (!url || typeof url !== 'string') return '';
      var cleaned = decodeHtmlEntities(url).trim().replace(/["'\\]/g, '');
      if (!cleaned || cleaned.indexOf('data:') === 0 || cleaned.indexOf('blob:') === 0) return '';
      if (cleaned.indexOf('//') === 0) cleaned = 'https:' + cleaned;
      if (cleaned.indexOf('http') !== 0) return '';
      if (cleaned.indexOf('alicdn.com') === -1 && cleaned.indexOf('1688.com') === -1) return '';
      cleaned = cleaned.replace(/(\.(?:jpg|jpeg|png|gif|webp))_(?:b|sum)\.(?:jpg|jpeg|png|gif|webp)([?#].*)?$/i, '$1$2');
      cleaned = cleaned.replace(/(\.(?:jpg|jpeg|png|gif|webp))_[^?#]+([?#].*)?$/i, '$1$2');
      return cleaned;
    }

    function firstSrcFromSrcset(srcset) {
      if (!srcset || typeof srcset !== 'string') return '';
      var parts = srcset.split(',');
      for (var i = 0; i < parts.length; i++) {
        var candidate = parts[i].trim().split(/\s+/)[0];
        if (normalizeAssetUrl(candidate)) return candidate;
      }
      return '';
    }

    function backgroundUrl(el) {
      var value = '';
      try {
        value = (el.style && el.style.backgroundImage) || window.getComputedStyle(el).backgroundImage || '';
      } catch(e) {}
      var match = value.match(/url\(["']?([^"')]+)["']?\)/i);
      return match ? match[1] : '';
    }

    function candidateUrls(el) {
      return [
        el.currentSrc,
        el.src,
        el.getAttribute && el.getAttribute('data-lazyload-src'),
        el.getAttribute && el.getAttribute('data-src'),
        el.getAttribute && el.getAttribute('data-original'),
        el.getAttribute && firstSrcFromSrcset(el.getAttribute('srcset')),
        backgroundUrl(el)
      ];
    }

    function mapCapturedImageRole(sourceRole) {
      if (sourceRole === 'detail_image') return 'detail';
      if (sourceRole === 'main_image') return 'main';
      if (sourceRole === 'gallery_image') return 'gallery';
      if (sourceRole === 'sku_image') return 'sku';
      if (sourceRole === 'selling_point_image') return 'detail';
      return '';
    }

    function elementContext(el) {
      if (!el) return '';
      var parts = [];
      for (var depth = 0; el && depth < 4; depth++) {
        parts.push(el.id || '');
        parts.push(typeof el.className === 'string' ? el.className : '');
        parts.push(el.getAttribute && (el.getAttribute('alt') || el.getAttribute('title') || el.getAttribute('aria-label') || ''));
        el = el.parentElement;
      }
      return parts.join(' ');
    }

    function isPageChromeAsset(url, source, el) {
      var text = [url, source, elementContext(el)].join(' ').toLowerCase();
      if (/dmtracking\.1688\.com|\/cms\/upload\/|\.svg(?:\?|$)|placeholder|\/icon/i.test(text)) return true;
      if (/[-_]tps-\d{1,4}-\d{1,4}\.|-\d+-tps-\d{1,4}-\d{1,4}\.|\/tfs\/.*-\d{1,4}-\d{1,4}\./i.test(text)) return true;
      return /logo|header|footer|navbar|sidebar|toolbar|favorite|collect|backtop|back-top|customer|service|wangwang|assistant|ai-logo|qrcode/.test(text);
    }

    function addAsset(url, role, source, el) {
      var normalized = normalizeAssetUrl(url);
      if (!normalized || seen[normalized]) return;
      if (isPageChromeAsset(normalized, source, el)) return;
      seen[normalized] = true;
      assets.push({
        url: normalized,
        role: role,
        source: source,
        order: assets.length + 1,
        width: Number((el && (el.naturalWidth || el.videoWidth || el.clientWidth)) || 0),
        height: Number((el && (el.naturalHeight || el.videoHeight || el.clientHeight)) || 0),
        use_for_ai: role === 'detail',
        use_for_translation: role !== 'video'
      });
    }

    function addCapturedImageAsset(item) {
      var sourceRole = (item && item.source_role) || '';
      var role = mapCapturedImageRole(sourceRole);
      if (!role) return;
      addAsset(
        item.url,
        role,
        item.image_role_reason || item.selection_reason || sourceRole || 'captureAllImages',
        {
          naturalWidth: item.natural_width || 0,
          naturalHeight: item.natural_height || 0,
          clientWidth: item.natural_width || 0,
          clientHeight: item.natural_height || 0
        }
      );
    }

    function collectManualDetailShadowAssets() {
      document.querySelectorAll('.html-description, v-detail-a').forEach(function(host) {
        var shadowRoot = host && host.shadowRoot;
        if (!shadowRoot || !shadowRoot.querySelectorAll) return;
        shadowRoot.querySelectorAll('img, source, video, [style]').forEach(function(el) {
          candidateUrls(el).forEach(function(url) {
            addAsset(url, 'detail', 'detail shadowRoot', el);
          });
        });
      });
    }

    try {
      captureAllImages().forEach(addCapturedImageAsset);
    } catch(e) {
      console.log('[閲囬泦] classified image evidence failed:', e.message);
    }

    selectorGroups.forEach(function(group) {
      group.selectors.forEach(function(selector) {
        document.querySelectorAll(selector).forEach(function(el) {
          candidateUrls(el).forEach(function(url) {
            addAsset(url, group.role, selector, el);
          });
        });
      });
    });

    collectManualDetailShadowAssets();

    var offerMatch = String(window.location.href || '').match(/\/offer\/(\d+)\.html/i);
    return {
      success: true,
      offer_id: offerMatch ? offerMatch[1] : '',
      url: window.location.href,
      assets: assets
    };
  }

  function escapeFloatingImageText(value) {
    return String(value || '').replace(/[&<>"']/g, function(ch) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch];
    });
  }

  function floatingRoleLabel(role) {
    return {
      main: '主图',
      gallery: '轮播图',
      sku: 'SKU图',
      detail: '详情图',
      video: '视频',
      unknown: '未分类'
    }[role || 'unknown'] || role || '未分类';
  }

  function openFloatingImageSelection(productData, syncResult) {
    try {
      var scanned = collectManualImageAssets();
      renderFloatingImageSelection((scanned && scanned.assets) || [], productData || {}, syncResult || {});
    } catch(e) {
      renderFloatingImageSelection([], productData || {}, syncResult || {}, e.message || String(e));
    }
  }

  function renderFloatingImageSelection(assets, productData, syncResult, scanError) {
    var old = document.getElementById('ozon-image-select-dialog');
    if (old) old.remove();

    var productId = syncResult && syncResult.product_id;
    var detailCount = (assets || []).filter(function(asset) { return (asset.role || '') === 'detail'; }).length;
    var dialog = document.createElement('div');
    dialog.id = 'ozon-image-select-dialog';
    dialog.innerHTML = `
      <div class="ozon-image-dialog-backdrop"></div>
      <div class="ozon-image-dialog-panel">
        <div class="ozon-image-dialog-head">
          <div>
            <div class="ozon-image-dialog-title">选择要下载/保存的图片</div>
            <div class="ozon-image-dialog-subtitle">共 ${assets.length} 张，详情图 ${detailCount} 张。默认勾选详情图，但可以自由取消。</div>
          </div>
          <button type="button" class="ozon-image-dialog-close" aria-label="close">×</button>
        </div>
        <div class="ozon-image-dialog-actions">
          <button type="button" id="ozon-select-detail-images">只选详情图</button>
          <button type="button" id="ozon-select-all-images">全选</button>
          <button type="button" id="ozon-select-no-images">全不选</button>
          <button type="button" id="ozon-save-selected-images">保存/下载所选</button>
        </div>
        <div id="ozon-image-select-status" class="${scanError ? 'error' : ''}">${scanError ? escapeFloatingImageText(scanError) : (productId ? '已同步到平台，可以保存图片。' : '商品未同步到平台，不能保存图片，请先修复同步。')}</div>
        <div class="ozon-image-grid">
          ${(assets || []).map(function(asset, index) {
            var role = asset.role || 'unknown';
            var checked = role === 'detail';
            var safeUrl = escapeFloatingImageText(asset.url);
            var safeSource = escapeFloatingImageText(asset.source || '');
            return `
              <div class="ozon-image-card ${checked ? 'selected' : ''}" data-index="${index}">
                <img src="${safeUrl}" alt="">
                <div class="ozon-image-card-body">
                  <label class="ozon-image-row">
                    <input type="checkbox" class="ozon-image-checkbox" ${checked ? 'checked' : ''}>
                    <span>${floatingRoleLabel(role)}</span>
                  </label>
                  <select class="ozon-image-role">
                    ${['main', 'gallery', 'sku', 'detail', 'unknown'].map(function(option) {
                      return `<option value="${option}" ${option === role ? 'selected' : ''}>${floatingRoleLabel(option)}</option>`;
                    }).join('')}
                  </select>
                  <div class="ozon-image-source" title="${safeSource}">${safeSource || 'selector'}</div>
                </div>
              </div>`;
          }).join('')}
        </div>
      </div>`;

    var oldStyle = document.getElementById('ozon-image-select-dialog-style');
    if (oldStyle) oldStyle.remove();
    var style = document.createElement('style');
    style.id = 'ozon-image-select-dialog-style';
    style.textContent = `
      #ozon-image-select-dialog { position: fixed; inset: 0; z-index: 2147483647; font-family: "Segoe UI", system-ui, sans-serif; }
      #ozon-image-select-dialog .ozon-image-dialog-backdrop { position: absolute; inset: 0; background: rgba(15, 23, 42, 0.62); }
      #ozon-image-select-dialog .ozon-image-dialog-panel { position: absolute; top: 4vh; left: 50%; transform: translateX(-50%); width: min(980px, calc(100vw - 48px)); height: min(92vh, 900px); overflow: hidden; background: #111827; color: #f9fafb; border: 1px solid rgba(255,255,255,0.18); border-radius: 18px; box-shadow: 0 24px 80px rgba(0,0,0,0.45); display: flex; flex-direction: column; }
      #ozon-image-select-dialog .ozon-image-dialog-head { flex: 0 0 auto; display: flex; justify-content: space-between; gap: 16px; padding: 18px 20px 12px; border-bottom: 1px solid rgba(255,255,255,0.12); }
      #ozon-image-select-dialog .ozon-image-dialog-title { font-size: 20px; font-weight: 700; }
      #ozon-image-select-dialog .ozon-image-dialog-subtitle { color: #cbd5e1; font-size: 13px; margin-top: 4px; }
      #ozon-image-select-dialog .ozon-image-dialog-close { width: 34px; height: 34px; border: 0; border-radius: 999px; background: #374151; color: #fff; font-size: 24px; cursor: pointer; }
      #ozon-image-select-dialog .ozon-image-dialog-actions { flex: 0 0 auto; display: flex; gap: 10px; flex-wrap: wrap; padding: 12px 20px; }
      #ozon-image-select-dialog button { border: 0; border-radius: 10px; padding: 9px 13px; background: #334155; color: #fff; cursor: pointer; font-weight: 600; }
      #ozon-image-select-dialog #ozon-save-selected-images { background: #10b981; }
      #ozon-image-select-dialog #ozon-save-selected-images:disabled { opacity: 0.6; cursor: not-allowed; }
      #ozon-image-select-status { flex: 0 0 auto; margin: 0 20px 12px; padding: 10px 12px; border-radius: 10px; background: rgba(59,130,246,0.16); color: #bfdbfe; font-size: 13px; }
      #ozon-image-select-status.error { background: rgba(239,68,68,0.16); color: #fecaca; }
      #ozon-image-select-dialog .ozon-image-grid { flex: 1 1 auto; min-height: 0; padding: 0 20px 20px; overflow-y: auto; overflow-x: hidden; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); grid-auto-rows: minmax(340px, max-content); align-content: start; gap: 16px; }
      #ozon-image-select-dialog .ozon-image-card { min-height: 340px !important; border: 2px solid rgba(148,163,184,0.28); border-radius: 14px; overflow: hidden; background: #1f2937; display: flex !important; flex-direction: column !important; }
      #ozon-image-select-dialog .ozon-image-card.selected { border-color: #10b981; box-shadow: 0 0 0 2px rgba(16,185,129,0.18); }
      #ozon-image-select-dialog .ozon-image-card img { width: 100% !important; height: 260px !important; min-height: 260px !important; flex: 0 0 260px !important; object-fit: contain !important; background: #0f172a; display: block !important; }
      #ozon-image-select-dialog .ozon-image-card-body { flex: 1 1 auto; padding: 10px; display: grid; gap: 8px; align-content: start; }
      #ozon-image-select-dialog .ozon-image-row { display: flex; align-items: center; gap: 8px; font-weight: 700; }
      #ozon-image-select-dialog .ozon-image-checkbox { width: 18px; height: 18px; }
      #ozon-image-select-dialog .ozon-image-role { width: 100%; border-radius: 8px; padding: 7px; background: #0f172a; color: #fff; border: 1px solid #475569; }
      #ozon-image-select-dialog .ozon-image-source { color: #94a3b8; font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      @media (max-width: 720px) { #ozon-image-select-dialog .ozon-image-grid { grid-template-columns: 1fr; } }
    `;
    document.head.appendChild(style);
    document.body.appendChild(dialog);

    dialog.querySelector('.ozon-image-dialog-close').addEventListener('click', function() { dialog.remove(); });
    dialog.querySelector('.ozon-image-dialog-backdrop').addEventListener('click', function() { dialog.remove(); });
    dialog.querySelectorAll('.ozon-image-card').forEach(function(card) {
      card.addEventListener('change', function() {
        var checkbox = card.querySelector('.ozon-image-checkbox');
        card.classList.toggle('selected', !!(checkbox && checkbox.checked));
      });
    });
    dialog.querySelector('#ozon-select-detail-images').addEventListener('click', function() {
      setFloatingImageChecks(function(card) {
        var select = card.querySelector('.ozon-image-role');
        return !!(select && select.value === 'detail');
      });
    });
    dialog.querySelector('#ozon-select-all-images').addEventListener('click', function() {
      setFloatingImageChecks(function() { return true; });
    });
    dialog.querySelector('#ozon-select-no-images').addEventListener('click', function() {
      setFloatingImageChecks(function() { return false; });
    });
    dialog.querySelector('#ozon-save-selected-images').addEventListener('click', function() {
      saveFloatingSelectedImageAssets(productData, syncResult);
    });
  }

  function setFloatingImageChecks(predicate) {
    document.querySelectorAll('#ozon-image-select-dialog .ozon-image-card').forEach(function(card) {
      var checkbox = card.querySelector('.ozon-image-checkbox');
      var checked = !!predicate(card);
      if (checkbox) checkbox.checked = checked;
      card.classList.toggle('selected', checked);
    });
  }

  function collectSelectedFloatingImageAssets() {
    var selected = [];
    document.querySelectorAll('#ozon-image-select-dialog .ozon-image-card').forEach(function(card) {
      var checkbox = card.querySelector('.ozon-image-checkbox');
      var select = card.querySelector('.ozon-image-role');
      var img = card.querySelector('img');
      if (!checkbox || !checkbox.checked || !img || !img.src) return;
      var role = select ? select.value : 'unknown';
      selected.push({
        url: img.src,
        role: role,
        source: (card.querySelector('.ozon-image-source') || {}).textContent || 'floating-image-selector',
        order: selected.length + 1,
        use_for_ai: role === 'detail',
        use_for_translation: role !== 'video'
      });
    });
    return selected;
  }

  async function saveFloatingSelectedImageAssets(productData, syncResult) {
    var status = document.getElementById('ozon-image-select-status');
    var btn = document.getElementById('ozon-save-selected-images');
    var productId = syncResult && syncResult.product_id;
    var selectedAssets = collectSelectedFloatingImageAssets();
    function show(message, isError) {
      if (!status) return;
      status.textContent = message;
      status.classList.toggle('error', !!isError);
    }
    if (!productId) {
      show('商品未同步到平台，不能保存图片，请先修复同步/重试。', true);
      return;
    }
    if (selectedAssets.length === 0) {
      show('请先选择要保存的图片。', true);
      return;
    }
    if (btn) btn.disabled = true;
    show('正在保存图片...', false);
    try {
      chrome.runtime.sendMessage({
        type: 'SAVE_IMAGE_ASSETS',
        productId: productId,
        assets: selectedAssets,
        backendHint: syncResult && (syncResult.backend || syncResult.endpoint || '')
      }, function(result) {
        var runtimeError = chrome.runtime && chrome.runtime.lastError ? chrome.runtime.lastError.message : '';
        if (result && result.success) {
          var aiCount = Array.isArray(result.selected_ai_images) ? result.selected_ai_images.length : Number(result.selected_ai_images || 0);
          var failures = Array.isArray(result.failure_details) ? result.failure_details : [];
          var failureText = failures.slice(0, 3).map(function(item) {
            return (item.role || 'image') + ': ' + ((item.error || item.url || 'unknown_error') + '').slice(0, 120);
          }).join(' | ');
          show('图片已保存：下载 ' + (result.downloaded || 0) + ' 张，失败 ' + (result.failed || 0) + ' 张，AI详情图 ' + aiCount + ' 张。' + (failureText ? ' 失败原因：' + failureText : ''), !!(result.failed || 0));
        } else {
          var error = (result && (result.detail || result.error)) || runtimeError || 'image_assets_save_failed';
          var attemptSummary = (result && result.attempt_summary) || '';
          if (!attemptSummary && result && Array.isArray(result.attempts)) {
            attemptSummary = result.attempts.slice(0, 4).map(function(attempt) {
              return (attempt.endpoint || '') + ' -> ' + (attempt.status || 'fetch_failed') + ' ' + ((attempt.error || '') + '').slice(0, 120);
            }).join(' | ');
          }
          show('图片保存/下载失败：' + error, true);
        }
        if (!result || !result.success) {
          var finalError = (result && (result.detail || result.error)) || runtimeError || 'image_assets_save_failed';
          var finalAttempts = (result && result.attempt_summary) || '';
          show('图片保存/下载失败：' + finalError + (finalAttempts ? ' | attempts: ' + finalAttempts : ''), true);
        }
        if (btn) btn.disabled = false;
      });
      return;
    } catch(e) {
      show('图片保存/下载失败：' + (e.message || e), true);
      if (btn) btn.disabled = false;
    }
  }

  // ═══════════════════════════════════════════════════════
  // 消息监听
  // ═══════════════════════════════════════════════════════
  chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
    console.log('[采集器] 收到消息:', msg.type);

    if (msg.type === 'PING_COLLECTOR') {
      sendResponse({
        success: true,
        loaded: true,
        buildTag: COLLECTOR_BUILD_TAG,
        ready: !!window.__ozonCollectorContentReady,
        hasButton: !!document.getElementById('ozon-collect-btn')
      });
      return false;
    }

    if (msg.type === 'GET_PRODUCT_DATA') {
      (async function() {
        try {
        const product = extractProductFromDetailPage();
        const productData = await enrichProductDataWithAliDetailFallback(buildProductData(product));
        sendResponse({ success: true, data: productData, diagnostics: productData.collector_diagnostics });
        } catch (e) {
        console.error('[采集器] 采集失败:', e);
        sendResponse({ success: false, error: e.message });
        }
      })();
    }
    if (msg.type === 'GET_IMAGE_ASSETS') {
      try {
        sendResponse(collectManualImageAssets());
      } catch (e) {
        console.error('[采集器] 图片素材扫描失败:', e);
        sendResponse({ success: false, error: e.message });
      }
      return false;
    }
    return true; // 保持消息通道开放
  });

  // ═══════════════════════════════════════════════════════
  // 初始化
  // ═══════════════════════════════════════════════════════
  function init() {
    interceptSkuApi();
    console.log('[采集] 页面状态:', document.readyState);

    if (document.readyState === 'complete') {
      setTimeout(addFloatingButton, 1000);
    } else {
      setTimeout(addFloatingButton, 1500);
      window.addEventListener('load', () => setTimeout(addFloatingButton, 1000));
    }
  }

  setTimeout(init, 500);

})();
