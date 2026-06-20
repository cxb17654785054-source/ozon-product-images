/**
 * 1688 Product Extractor — 6-path SKU extraction + multi-source attributes
 * Original source: Desktop/s/_engine.js EXTRACT_JS (~400 lines)
 *
 * Injected via CDP Runtime.evaluate into any 1688 detail page.
 * Returns JSON with: offerId, title, price, freight, weightG, packInfo,
 *                    specs[], images[], skus[]
 *
 * 6 SKU paths scored and auto-selected:
 *   path1: ctx.skuModel.result (old structure)
 *   path2: ctx.skuModel (new structure)
 *   path3: ctx.tradeModel
 *   path4: ctx.skuInfo
 *   path5: skuMapOriginal (price map)
 *   path6: window.context.result.global.globalData.model.tradeModel.skuMap (latest SPA)
 *
 * 4 attribute sources:
 *   ctx.productAttributes, ctx.productAttr, ctx.attrModule, ctx.spuAttrModel
 *
 * 3 price paths:
 *   skuMapOriginal[0].price, offerMinPrice/offerPriceDisplay, DOM fallback
 *
 * Usage (via CDP):
 *   const result = await page.evaluate(extract1688Product);
 *   const data = JSON.parse(result);
 */

(function() {
  var result = {
    offerId: '',
    title: '',
    price: 0,
    freight: 0,
    weightG: 0,
    packInfo: { lengthMm: 200, widthMm: 200, heightMm: 200 },
    specs: [],
    images: [],
    skus: [],
    description: ''
  };
  try {
    var ctx = window.context && window.context.result && window.context.result.data;
    if (ctx) {
      // Title — try multiple paths
      result.title = (ctx.productDetailModule && ctx.productDetailModule.subjectDesc)
        || (ctx.productTitle && ctx.productTitle.fields && ctx.productTitle.fields.title)
        || (ctx.product && ctx.product.fields && ctx.product.fields.subject)
        || document.title.replace(/ - 阿里巴巴$/, '') || '';
      // OfferId
      result.offerId = (ctx.productDetailModule && ctx.productDetailModule.offerId)
        || (ctx.product && ctx.product.fields && ctx.product.fields.offerId)
        || (function() { var m = location.href.match(/offer\/(\d+)/); return m ? m[1] : ''; })()
        || '';
      // Price — try multiple paths
      var pm = ctx.mainPrice && ctx.mainPrice.fields && ctx.mainPrice.fields.finalPriceModel;
      if (pm) {
        var twp = pm.tradeWithoutPromotion;
        var skuMap = twp && twp.skuMapOriginal;
        if (skuMap && skuMap.length > 0) {
          var firstSku = skuMap[0];
          var priceVal = firstSku.price;
          if (!priceVal) {
            var ov = Object.values(firstSku);
            if (ov.length > 0 && typeof ov[0] === 'object' && ov[0] !== null) {
              priceVal = ov[0].price;
            }
          }
          if (priceVal) {
            var priceStr = String(priceVal);
            var match = priceStr.match(/\d+\.?\d*/);
            result.price = match ? parseFloat(match[0]) : 0;
          }
        }
        if (!result.price && twp) {
          var minP = twp.offerMinPrice || twp.offerPriceDisplay;
          if (minP) {
            var pMatch = String(minP).match(/(\d+\.?\d*)/);
            if (pMatch) result.price = parseFloat(pMatch[1]);
          }
        }
        // Freight from price model
        var freightModel = twp && twp.freightModel;
        if (freightModel && freightModel.postageAmt) {
          var freightStr = String(freightModel.postageAmt);
          var freightMatch = freightStr.match(/(\d+\.?\d*)/);
          if (freightMatch) result.freight = parseFloat(freightMatch[0]);
        }
      }
      // Freight: shippingServices.fields.freightInfo
      if (!result.freight) {
        var ss = ctx.shippingServices && ctx.shippingServices.fields;
        if (ss && ss.freightInfo) {
          var fi = ss.freightInfo;
          if (fi.marketingFreePostage === true || fi.freeEndAmount === 0) {
            result.freight = 0;
            result._freightConfirmed = true;
          } else if (fi.deliveryFee && fi.deliveryFee.amount) {
            var daMatch = String(fi.deliveryFee.amount).match(/(\d+\.?\d*)/);
            if (daMatch) result.freight = parseFloat(daMatch[1]);
          }
        }
      }
      // Images
      if (ctx.gallery && ctx.gallery.fields && ctx.gallery.fields.offerImgList) {
        result.images = ctx.gallery.fields.offerImgList.map(function(u) {
          return u.replace(/\.webp.*/, '.jpg').replace(/\/_\d+x\d+/, '');
        });
      }
      // Weight + Dimensions
      if (ctx.productPackInfo && ctx.productPackInfo.fields) {
        var ppi = ctx.productPackInfo.fields;
        if (ppi.unitWeight) {
          result.weightG = parseFloat(ppi.unitWeight) * 1000;
        }
        if (!result.weightG && ppi.pieceWeightScale && ppi.pieceWeightScale.pieceWeightScaleInfo && ppi.pieceWeightScale.pieceWeightScaleInfo.length > 0) {
          var pws = ppi.pieceWeightScale.pieceWeightScaleInfo[0];
          if (pws.weight) result.weightG = parseFloat(pws.weight);
          if (pws.length) result.packInfo.lengthMm = parseFloat(pws.length) * 10;
          if (pws.width) result.packInfo.widthMm = parseFloat(pws.width) * 10;
          if (pws.height) result.packInfo.heightMm = parseFloat(pws.height) * 10;
        }
        result._pieceWeightScale = ppi.pieceWeightScale || null;
      }
      // Product attributes / specs — 4 sources
      try {
        var attrSources = [ctx.productAttributes, ctx.productAttr, ctx.attrModule, ctx.spuAttrModel];
        for (var asi = 0; asi < attrSources.length; asi++) {
          var attrSrc = attrSources[asi];
          if (!attrSrc) continue;
          var attrList = null;
          if (Array.isArray(attrSrc)) {
            attrList = attrSrc;
          } else if (typeof attrSrc === 'object') {
            attrList = attrSrc.attributes || attrSrc.result || attrSrc.fields || attrSrc.data || attrSrc.list || null;
            if (attrList && !Array.isArray(attrList)) {
              if (attrList.attributes && Array.isArray(attrList.attributes)) attrList = attrList.attributes;
              else if (attrList.result && Array.isArray(attrList.result)) attrList = attrList.result;
              else attrList = null;
            }
            if (!attrList && typeof attrSrc === 'object') {
              var keys = Object.keys(attrSrc);
              if (keys.length > 0 && keys.every(function(k) { return !isNaN(k); })) {
                attrList = keys.map(function(k) { return attrSrc[k]; });
              }
            }
          }
          if (attrList && attrList.length) {
            attrList.forEach(function(a) {
              if (!a || typeof a !== 'object') return;
              var k = a.attrName || a.name || a.label || a.key || a.propertyName || a.propName || '';
              var v = a.attrValue || a.value || a.val || a.propertyValue || a.propValue || '';
              if (typeof v === 'object' && v !== null) {
                v = v.name || v.value || v.label || v.text || v.content || (Array.isArray(v) ? v.map(function(x){return x.name||x.value||x;}).join(',') : JSON.stringify(v));
              }
              if (Array.isArray(v)) {
                v = v.map(function(x) { return (typeof x === 'object') ? (x.name || x.value || JSON.stringify(x)) : String(x); }).join(',');
              }
              if (k && v) result.specs.push({ key: String(k).trim(), value: String(v).trim() });
            });
            if (result.specs.length > 0) break;
          }
        }
      } catch(specErr) {}
      // Also try globalLogisticsModel for specs
      try {
        if (ctx.globalLogisticsModel && ctx.globalLogisticsModel.attributes) {
          ctx.globalLogisticsModel.attributes.forEach(function(a) {
            if (a.name && a.value) result.specs.push({ key: a.name, value: a.value });
          });
        }
      } catch(e2) {}
      // SKU path scoring — evaluate all 6 paths
      var skuPaths = [];
      // Path 1: ctx.skuModel.result
      if (ctx.skuModel && ctx.skuModel.result) {
        var sl1 = ctx.skuModel.result.skuInfoList || ctx.skuModel.result.skuList || [];
        var sp1 = ctx.skuModel.result.skuPropertyList || ctx.skuModel.result.specList || [];
        skuPaths.push({skuList: sl1, specList: sp1, isSkuMapPath: false, score: (sl1.length > 1 ? 3 : 0) + (sp1.length ? 2 : 0) + 1, label: 'path1_skuModel.result'});
      }
      // Path 2: ctx.skuModel directly
      if (ctx.skuModel) {
        var sl2 = ctx.skuModel.skuInfoList || ctx.skuModel.skuList || [];
        var sp2 = ctx.skuModel.skuPropertyList || ctx.skuModel.specList || [];
        if (sl2.length) skuPaths.push({skuList: sl2, specList: sp2, isSkuMapPath: false, score: (sl2.length > 1 ? 3 : 0) + (sp2.length ? 2 : 0) + 1, label: 'path2_skuModel'});
      }
      // Path 3: ctx.tradeModel
      if (ctx.tradeModel) {
        var sl3 = ctx.tradeModel.skuInfoList || ctx.tradeModel.skuList || [];
        var sp3 = ctx.tradeModel.skuPropertyList || ctx.tradeModel.specList || [];
        if (sl3.length) skuPaths.push({skuList: sl3, specList: sp3, isSkuMapPath: false, score: (sl3.length > 1 ? 3 : 0) + (sp3.length ? 2 : 0) + 1, label: 'path3_tradeModel'});
      }
      // Path 4: ctx.skuInfo
      if (ctx.skuInfo) {
        var sp4 = ctx.skuPropertyList || ctx.skuProps || [];
        skuPaths.push({skuList: ctx.skuInfo, specList: sp4, isSkuMapPath: false, score: (ctx.skuInfo.length > 1 ? 3 : 0) + (sp4.length ? 2 : 0) + 1, label: 'path4_skuInfo'});
      }
      // Path 5: skuMapOriginal
      var pm5 = ctx.mainPrice && ctx.mainPrice.fields && ctx.mainPrice.fields.finalPriceModel;
      var twp5 = pm5 && pm5.tradeWithoutPromotion;
      if (twp5 && twp5.skuMapOriginal && twp5.skuMapOriginal.length > 0) {
        skuPaths.push({skuList: twp5.skuMapOriginal, specList: [], isSkuMapPath: true, score: (twp5.skuMapOriginal.length > 1 ? 3 : 0) + 2, label: 'path5_skuMapOriginal'});
      }
      // Path 6: window.context.result.global.globalData.model.tradeModel.skuMap
      try {
        var _wc = window.context;
        var newModel = _wc && _wc.result && _wc.result.global && _wc.result.global.globalData && _wc.result.global.globalData.model;
        if (newModel && newModel.tradeModel && newModel.tradeModel.skuMap && newModel.tradeModel.skuMap.length > 0) {
          var newSkuMap = newModel.tradeModel.skuMap;
          var newSpecList = (newModel.offerDetail && newModel.offerDetail.skuProps) || [];
          skuPaths.push({skuList: newSkuMap, specList: newSpecList, isSkuMapPath: true, score: (newSkuMap.length > 1 ? 3 : 0) + (newSpecList.length ? 2 : 0) + 3, label: 'path6_newTradeModel'});
        }
        if (!result.freight && newModel && newModel.tradeModel) {
          var tm = newModel.tradeModel;
          if (tm.freightModel && tm.freightModel.postageAmt) {
            var freightStr6 = String(tm.freightModel.postageAmt);
            var freightMatch6 = freightStr6.match(/(\d+\.?\d*)/);
            if (freightMatch6) result.freight = parseFloat(freightMatch6[1]);
          }
        }
      } catch(e6) {}
      // Select best path
      skuPaths.sort(function(a, b) { return b.score - a.score; });
      var bestPath = skuPaths.length > 0 ? skuPaths[0] : null;
      var skuList = bestPath ? bestPath.skuList : null;
      var specList = bestPath ? bestPath.specList : null;
      var isSkuMapPath = bestPath ? bestPath.isSkuMapPath : false;
      result._skuDebug = JSON.stringify({bestPath: bestPath ? bestPath.label : 'none', bestScore: bestPath ? bestPath.score : 0, paths: skuPaths.map(function(p) { return p.label + '=' + p.score; }), allPaths: {path1: !!(ctx.skuModel && ctx.skuModel.result), path2: !!ctx.skuModel, path3: !!ctx.tradeModel, path4: !!ctx.skuInfo, path5: !!(twp5 && twp5.skuMapOriginal)}, skuLen: skuList ? skuList.length : 0, specLen: specList ? specList.length : 0});
      if (skuList && skuList.length > 0) {
        // Build specValueId→imageUrl mapping
        var specImgMap = {};
        if (specList && specList.length) {
          specList.forEach(function(spec) {
            var optList = spec.specValueList || spec.values || spec.options || [];
            optList.forEach(function(opt) {
              var vid = String(opt.specValueId || opt.id || opt.valueId || '');
              var imgUrl = opt.imageUrl || opt.image || opt.imgUrl || opt.specImg || '';
              if (vid && imgUrl) specImgMap[vid] = imgUrl;
            });
          });
        }
        skuList.forEach(function(sku, idx) {
          var propParts = [];
          var skuImgUrl = '';
          if (isSkuMapPath && sku.specAttrs) {
            propParts.push(sku.specAttrs);
          } else if (specList && specList.length) {
            specList.forEach(function(spec) {
              var sid = spec.specId || spec.propertyId || spec.propId || spec.id;
              var val = sku[sid];
              if (val) {
                var valStr = String(val);
                var optList = spec.specValueList || spec.values || spec.options || [];
                var opt = optList.find(function(v) { return String(v.specValueId || v.id || v.valueId) === valStr; });
                if (opt) propParts.push(opt.specValueName || opt.name || opt.label || '');
                if (!skuImgUrl && specImgMap[valStr]) skuImgUrl = specImgMap[valStr];
              }
            });
          }
          if (!propParts.length && sku.specValue) propParts.push(sku.specValue);
          if (!propParts.length && sku.displayName) propParts.push(sku.displayName);
          // Per-SKU price
          var skuPrice = result.price;
          if (isSkuMapPath && sku.price) {
            var spMatch = String(sku.price).match(/(\d+\.?\d*)/);
            if (spMatch) skuPrice = parseFloat(spMatch[0]);
          } else {
            var pm2 = ctx.mainPrice && ctx.mainPrice.fields && ctx.mainPrice.fields.finalPriceModel;
            if (pm2) {
              var skuMap2 = pm2.tradeWithoutPromotion && pm2.tradeWithoutPromotion.skuMapOriginal;
              if (skuMap2 && skuMap2[idx]) {
                var skuPriceObj = Object.values(skuMap2[idx])[0];
                if (skuPriceObj && skuPriceObj.price) {
                  var skuPriceStr = String(skuPriceObj.price);
                  var skuPriceMatch = skuPriceStr.match(/(\d+\.?\d*)/);
                  if (skuPriceMatch) skuPrice = parseFloat(skuPriceMatch[0]);
                }
              }
            }
          }
          if (skuPrice === result.price && (sku.price || sku.priceRange)) {
            var pRaw = String(sku.price || sku.priceRange);
            var pMatch = pRaw.match(/(\d+\.?\d*)/);
            if (pMatch) skuPrice = parseFloat(pMatch[0]);
          }
          // Per-SKU weight
          var skuWeightG = result.weightG || 100;
          if (result._pieceWeightScale && result._pieceWeightScale.pieceWeightScaleInfo) {
            var pwsList = result._pieceWeightScale.pieceWeightScaleInfo;
            var skuIdStr = String(sku.skuId || sku.id || '');
            var matched = pwsList.find(function(pws) { return String(pws.skuId) === skuIdStr; });
            if (matched && matched.weight) {
              skuWeightG = parseFloat(matched.weight);
            } else if (pwsList.length === 1 && pwsList[0].weight) {
              skuWeightG = parseFloat(pwsList[0].weight);
            }
          }
          result.skus.push({
            prop: propParts.join(' / ') || '默认',
            price: skuPrice || result.price,
            weightG: skuWeightG,
            specId: sku.specId || sku.id || ('SKU_' + idx),
            img: sku.imageUrl || sku.specImg || skuImgUrl || ''
          });
        });
      }
    }
  } catch(e) {}
  // DOM fallback: freight
  if (!result._freightConfirmed) {
    var freightSelectors = [
      '[data-title*="运费"]', '[data-title*="快递"]', '[data-title*="邮费"]',
      '.logistics-info', '.delivery-info', '.shipping-info',
      '[class*="logistic"]', '[class*="shipping"]', '[class*="delivery"]',
      '[class*="freight"]', '[class*="postage"]'
    ];
    for (var fi = 0; fi < freightSelectors.length; fi++) {
      var freightEl = document.querySelector(freightSelectors[fi]);
      if (freightEl) {
        var ftText = freightEl.textContent || '';
        if (ftText.match(/包邮|免邮|免运费|免快递/)) { result.freight = 0; result._freightConfirmed = true; break; }
        var ft = ftText.match(/运费[^\n]{0,10}?[¥￥]?(\d+\.?\d*)/) || ftText.match(/[¥￥](\d+\.?\d*)/);
        if (ft && parseFloat(ft[1]) > 0 && parseFloat(ft[1]) < 1000) { result.freight = parseFloat(ft[1]); result._freightConfirmed = true; break; }
      }
    }
    if (!result._freightConfirmed) {
      var bodyText = (document.body || document.documentElement).textContent || '';
      if (bodyText.match(/包邮|免邮|免运费/)) { result.freight = 0; result._freightConfirmed = true; }
      else {
        var freightBodyMatch = bodyText.match(/运费[^\n]{0,10}?[¥￥]?(\d+\.?\d*)/);
        if (freightBodyMatch && parseFloat(freightBodyMatch[1]) > 0) {
          result.freight = parseFloat(freightBodyMatch[1]);
          result._freightConfirmed = true;
        }
      }
    }
  }
  // DOM fallback: title
  if (!result.title) {
    var t = document.querySelector('.subject-desc') || document.querySelector('h1') || document.title;
    if (t) result.title = t.textContent || t.innerText || '';
  }
  // DOM fallback: specs
  if (!result.specs.length) {
    var specLis = document.querySelectorAll('.decision-attributes-list li, .core-attributes > ul > li, #productSpecs li, .product-specs li, .offer-attr-item');
    specLis.forEach(function(li) {
      var ps = li.querySelectorAll('p');
      if (ps.length >= 2) {
        result.specs.push({ key: ps[0].textContent.trim(), value: ps[1].textContent.trim() });
      } else {
        var k = li.querySelector('.attr-name, .name, span:first-child');
        var v = li.querySelector('.attr-value, .value, span:last-child');
        if (k && v) result.specs.push({ key: k.textContent.trim(), value: v.textContent.trim() });
      }
    });
  }
  // DOM fallback: weight
  if (!result.weightG) {
    var packRows = document.querySelectorAll('.offer-pack-info-list tr, .piece-weight-scale tr');
    packRows.forEach(function(row) {
      var text = row.textContent || '';
      if (text.match(/重量|weight/i)) {
        var nums = text.match(/(\d+\.?\d*)/g);
        if (nums && nums.length) {
          var wVal = parseFloat(nums[nums.length - 1]);
          if (wVal > 0) result.weightG = wVal;
        }
      }
    });
    if (!result.weightG) {
      var weightEl = document.querySelector('[data-title*="重量"], [data-title*="毛重"], .weight-value');
      if (weightEl) {
        var wt = weightEl.textContent.match(/(\d+\.?\d*)/);
        if (wt) result.weightG = parseFloat(wt[1]);
      }
    }
  }
  // DOM fallback: images
  if (!result.images.length) {
    var imgs = document.querySelectorAll('#detail-gallery-img img, .offer-detail-img, .product-detail-img');
    imgs.forEach(function(img) {
      var u = img.src || img.getAttribute('data-src');
      if (u) result.images.push(u.replace(/\.webp.*/, '.jpg').replace(/\/\d+x\d+/, ''));
    });
  }
  // DOM fallback: SKU
  if (!result.skus.length) {
    var skuEls = document.querySelectorAll('.sku-item, [class*="sku-item"], .obj-attr-item, [class*="obj-sku"]');
    if (!skuEls.length) {
      skuEls = document.querySelectorAll('.spec-container li, .attr-list li, [class*="spec-list"] li, [class*="attr-list"] li');
    }
    if (!skuEls.length) {
      skuEls = document.querySelectorAll('[class*="sku"]');
    }
    skuEls.forEach(function(el) {
      var skuName = el.querySelector('.sku-name, .name, span, img[alt]') || el;
      var priceEl = el.querySelector('.price, .sku-price');
      var imgEl = el.querySelector('img');
      var p = priceEl ? parseFloat(priceEl.textContent.match(/\d+\.?\d*/)[0]) : result.price;
      var text = (skuName.textContent || skuName.alt || '').trim();
      if (text && text.length < 50) {
        result.skus.push({
          prop: text,
          price: p,
          weightG: result.weightG || 100,
          img: imgEl ? (imgEl.src || imgEl.getAttribute('data-src') || '').replace(/\.webp.*/, '.jpg') : ''
        });
      }
    });
  }
  // Default SKU
  if (!result.skus.length) {
    result.skus.push({ prop: '默认', price: result.price || 10, weightG: result.weightG || 100 });
  }
    // === Matrix SKU dedup: detect combinatorial grids (color × feature) ===
  // If SKUs have color prefixes at same prices, they are matrix grid combos.
  // Strip the color prefix and merge by feature + price.
  (function() {
    if (!result.skus || result.skus.length < 3) return;

    var colorWords = ['黑', '灰', '蓝', '白', '红', '绿', '黄', '粉', '紫', '棕',
                      '橙', '银', '金', '橘', '米', '咖', '青', '杏', '肉', '肤',
                      '透明', '渐变', '黑色', '白色', '灰色', '蓝色', '红色', '绿色',
                      '粉色', '紫色', '棕色', '橙色', '银色', '金色', '米色', '咖色',
                      '橘色', '青色', '杏色', '肤色', '透明色'];

    var startsWithColor = function(s) {
      for (var ci = 0; ci < colorWords.length; ci++) {
        if (s.indexOf(colorWords[ci]) === 0) return colorWords[ci];
      }
      return null;
    };

    var stripColor = function(s) {
      var cw = startsWithColor(s);
      if (cw) {
        var rest = s.slice(cw.length);
        rest = rest.replace(/^[-\u2014\u2013~\s]+/, '');
        return rest || s;
      }
      // Check for color word anywhere, not just at start
      for (var ci = 0; ci < colorWords.length; ci++) {
        var idx = s.indexOf(colorWords[ci]);
        if (idx > 1) {
          var before = s.slice(0, idx).replace(/[-\u2014\u2013~\s]+$/, '');
          var after = s.slice(idx + colorWords[ci].length).replace(/^[-\u2014\u2013~\s]+/, '');
          if (before && after) return before + '-' + after;
          if (after) return after;
        }
      }
      return s;
    };

    // Check if this is a color matrix: count SKUs with color at start
    var colorStartCount = 0;
    for (var si = 0; si < result.skus.length; si++) {
      if (startsWithColor(result.skus[si].prop)) colorStartCount++;
    }
    if (colorStartCount < result.skus.length * 0.5) return; // not a color matrix

    // Group by stripped name + price
    var groups = {};
    for (var si = 0; si < result.skus.length; si++) {
      var sk = result.skus[si];
      var stripped = stripColor(sk.prop);
      var key = stripped + '|' + Math.round(sk.price);
      if (!groups[key]) {
        groups[key] = {
          prop: stripped,
          price: sk.price,
          weightG: sk.weightG,
          specId: sk.specId,
          img: sk.img || '',
          count: 0,
        };
      }
      groups[key].count++;
      // Keep the first image found
      if (sk.img && !groups[key].img) groups[key].img = sk.img;
    }

    var deduped = [];
    for (var k in groups) {
      if (groups.hasOwnProperty(k)) deduped.push(groups[k]);
    }

    if (deduped.length > 0 && deduped.length < result.skus.length) {
      var msg = 'matrix dedup: ' + result.skus.length + ' -> ' + deduped.length;
      if (typeof console !== 'undefined') console.log('[1688Extract] ' + msg);
      result._skuDebug = (result._skuDebug || '') + ' | ' + msg;
      result.skus = deduped;
    }
  })();

// Offer ID from URL
  var offerMatch = location.href.match(/offer\/(\d+)/);
  if (offerMatch) result.offerId = offerMatch[1];
  return JSON.stringify(result);
})();
