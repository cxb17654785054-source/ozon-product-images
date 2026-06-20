(function(root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.Ozon1688ImageExtractor = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function() {
  function decodeHtmlEntities(value) {
    if (!value || typeof value !== 'string') return '';
    return value
      .replace(/&amp;/g, '&')
      .replace(/&quot;/g, '"')
      .replace(/&#39;/g, "'")
      .replace(/&lt;/g, '<')
      .replace(/&gt;/g, '>');
  }

  function getOriginalImageUrl(url) {
    if (!url || typeof url !== 'string') return '';
    var cleaned = url.trim();
    cleaned = cleaned.replace(/(\.(?:jpg|jpeg|png|gif|webp))_(?:b|sum)\.(?:jpg|jpeg|png|gif|webp)([?#].*)?$/i, '$1$2');
    var match = cleaned.match(/^(.+?\.(?:jpg|jpeg|png|gif|bmp|heic|webp))_[^/?#]+(?:\.(?:jpg|jpeg|png|gif|webp))?([?#].*)?$/i);
    if (match) return match[1] + (match[2] || '');
    return cleaned;
  }

  function isPageChromeAsset(url) {
    var value = String(url || '').toLowerCase();
    if (!value) return true;
    if (value.indexOf('dmtracking.1688.com') >= 0) return true;
    if (value.indexOf('/cms/upload/') >= 0) return true;
    if (/[-_]tps-\d+-\d+\./i.test(value)) return true;
    if (/-\d+-tps-\d+-\d+\./i.test(value)) return true;
    if (/\/tfs\/.*-\d{1,3}-\d{1,3}\./i.test(value)) return true;
    if (value.indexOf('-0-tbvideo') >= 0) return true;
    return false;
  }

  function normalizeImageUrl(url, baseUrl) {
    if (!url || typeof url !== 'string') return '';
    var cleaned = decodeHtmlEntities(url).trim().replace(/\\\//g, '/').replace(/^url\(/, '').replace(/\)$/, '').replace(/^['"]|['"]$/g, '');
    if (!cleaned || cleaned.indexOf('data:') === 0 || cleaned.indexOf('blob:') === 0) return '';
    if (cleaned.indexOf('//') === 0) cleaned = 'https:' + cleaned;
    if (cleaned.charAt(0) === '/' && baseUrl) {
      try {
        cleaned = new URL(cleaned, baseUrl).href;
      } catch(e) {}
    }
    if (cleaned.indexOf('http') !== 0) return '';
    if (cleaned.indexOf('alicdn.com') === -1 && cleaned.indexOf('1688.com') === -1) return '';
    if (cleaned.indexOf('placeholder') !== -1 || /\.svg(?:[?#]|$)/i.test(cleaned)) return '';
    cleaned = getOriginalImageUrl(cleaned);
    if (isPageChromeAsset(cleaned)) return '';
    return cleaned;
  }

  function firstSrcFromSrcset(srcset) {
    if (!srcset || typeof srcset !== 'string') return '';
    var parts = srcset.split(',');
    for (var i = 0; i < parts.length; i++) {
      var candidate = parts[i].trim().split(/\s+/)[0];
      if (candidate) return candidate;
    }
    return '';
  }

  function imageUrlFromStyle(styleText) {
    if (!styleText || typeof styleText !== 'string') return '';
    var match = styleText.match(/url\(([^)]+)\)/i);
    return match ? match[1].replace(/^['"]|['"]$/g, '') : '';
  }

  function elementText(el) {
    if (!el) return '';
    return String(el.textContent || el.innerText || '').trim();
  }

  function elementUrl(el) {
    if (!el) return '';
    var attrs = [
      el.currentSrc,
      el.src,
      el.getAttribute && el.getAttribute('src'),
      el.getAttribute && el.getAttribute('data-src'),
      el.getAttribute && el.getAttribute('data-original'),
      el.getAttribute && el.getAttribute('data-lazy-src'),
      el.getAttribute && el.getAttribute('data-lazyload-src'),
      el.getAttribute && el.getAttribute('data-img'),
      el.getAttribute && el.getAttribute('data-url'),
      el.getAttribute && el.getAttribute('original-src'),
      el.getAttribute && el.getAttribute('lazy-src'),
      firstSrcFromSrcset(el.getAttribute && el.getAttribute('srcset')),
      imageUrlFromStyle(el.getAttribute && el.getAttribute('style'))
    ];
    for (var i = 0; i < attrs.length; i++) {
      if (attrs[i]) return attrs[i];
    }
    return '';
  }

  function extractImageUrlsFromText(text, baseUrl) {
    var urls = [];
    if (!text || typeof text !== 'string') return urls;
    var seen = {};
    var decoded = decodeHtmlEntities(text).replace(/\\\//g, '/');
    [
      /https?:\/\/[^"'\\\s<>)]*(?:alicdn|1688)[^"'\\\s<>)]*\.(?:jpg|jpeg|png|gif|webp)(?:_[^"'\\\s<>)]*)?/ig,
      /\/\/[^"'\\\s<>)]*(?:alicdn|1688)[^"'\\\s<>)]*\.(?:jpg|jpeg|png|gif|webp)(?:_[^"'\\\s<>)]*)?/ig
    ].forEach(function(pattern) {
      var matches = decoded.match(pattern) || [];
      matches.forEach(function(url) {
        var normalized = normalizeImageUrl(url, baseUrl);
        if (!normalized || seen[normalized]) return;
        seen[normalized] = true;
        urls.push(normalized);
      });
    });
    return urls;
  }

  function addEvidence(result, type, url, meta) {
    var normalized = normalizeImageUrl(url, meta && meta.baseUrl);
    if (!normalized || result._seen[normalized]) return;
    result._seen[normalized] = true;
    if (type === 'main') result.main_image_urls.push(normalized);
    if (type === 'gallery') result.gallery_image_urls.push(normalized);
    if (type === 'sku') result.sku_image_urls.push(normalized);
    if (type === 'detail') result.detail_image_urls.push(normalized);
    result.groups.push({
      key: (meta && meta.key) || type,
      url: normalized,
      width: (meta && meta.width) || 0,
      height: (meta && meta.height) || 0,
      index: result.groups.length + 1,
      groupKey: (meta && meta.groupKey) || type,
      groupName: (meta && meta.groupName) || type,
      type: type,
      source: (meta && meta.source) || ''
    });
  }

  function collectScriptDetailImages(doc, win, result, baseUrl) {
    var scripts = doc.querySelectorAll('script') || [];
    for (var i = 0; i < scripts.length; i++) {
      var text = scripts[i].textContent || '';
      if (text.indexOf('alicdn') === -1 && text.indexOf('1688') === -1 && text.indexOf('detailUrl') === -1) continue;
      extractImageUrlsFromText(text, baseUrl).forEach(function(url) {
        var normalizedText = text.replace(/\\\//g, '/');
        var pos = normalizedText.indexOf(url);
        var nearby = pos >= 0 ? normalizedText.substring(Math.max(0, pos - 240), Math.min(normalizedText.length, pos + url.length + 240)).toLowerCase() : normalizedText.toLowerCase();
        var isDetail = /detail|desc|description|richtext|rich_text|detailurl|offer_detail|offerdetail/.test(nearby);
        if (isDetail) {
          addEvidence(result, 'detail', url, {baseUrl: baseUrl, groupName: 'detail', source: 'script_detail_url'});
        }
      });
    }
  }

  function collectDomDetailImages(doc, result, baseUrl) {
    var selector = '[class*="offer-detail"], [id*="offer-detail"], [class*="detail-desc"], [id*="detail-desc"], [class*="description"], [id*="description"], [class*="rich-text"], [class*="rich-text-component"]';
    var nodes = doc.querySelectorAll(selector) || [];
    for (var i = 0; i < nodes.length; i++) {
      var html = nodes[i].innerHTML || '';
      extractImageUrlsFromText(html, baseUrl).forEach(function(url) {
        addEvidence(result, 'detail', url, {baseUrl: baseUrl, groupName: 'detail', source: 'dom_detail_html'});
      });
      var imgs = nodes[i].querySelectorAll ? nodes[i].querySelectorAll('img') : [];
      for (var j = 0; j < imgs.length; j++) {
        addEvidence(result, 'detail', elementUrl(imgs[j]), {
          baseUrl: baseUrl,
          width: imgs[j].naturalWidth || 0,
          height: imgs[j].naturalHeight || 0,
          groupName: 'detail',
          source: 'dom_detail_img'
        });
      }
    }
  }

  function collectSkuImages(doc, result, baseUrl) {
    var skuSelector = '.sku-item, .prop-item, [class*="sku-item"], [class*="prop-item"]';
    var nodes = doc.querySelectorAll(skuSelector) || [];
    var imageSelectors = ['.prop-img', '.sku-item-image', '.ant-image-img', '.item-image-icon', '.label-image-icon', '.single-sku-img-pop', 'img'];
    var nameSelectors = ['.prop-name', '.sku-item-name', '.item-label', '.label-name', '.normal-text'];
    for (var i = 0; i < nodes.length; i++) {
      var imageEl = null;
      var nameEl = null;
      for (var a = 0; a < imageSelectors.length && !imageEl; a++) {
        imageEl = nodes[i].querySelector && nodes[i].querySelector(imageSelectors[a]);
      }
      for (var b = 0; b < nameSelectors.length && !nameEl; b++) {
        nameEl = nodes[i].querySelector && nodes[i].querySelector(nameSelectors[b]);
      }
      var name = elementText(nameEl) || 'sku';
      addEvidence(result, 'sku', elementUrl(imageEl), {baseUrl: baseUrl, groupName: name, source: 'sku_selector'});
    }
  }

  function collectGalleryImages(doc, result, baseUrl) {
    var selector = '#recyclerview .detail-gallery-turn-wrapper .detail-gallery-img, #screen .od-gallery-turn-item-wrapper .od-gallery-img, #content .od-scroller-item .v-image-cover, #content .od-picture-gallery-list .v-image-cover, [class*="gallery"] img, [class*="carousel"] img';
    var nodes = doc.querySelectorAll(selector) || [];
    for (var i = 0; i < nodes.length; i++) {
      addEvidence(result, i === 0 ? 'main' : 'gallery', elementUrl(nodes[i]), {
        baseUrl: baseUrl,
        width: nodes[i].naturalWidth || nodes[i].offsetWidth || 0,
        height: nodes[i].naturalHeight || nodes[i].offsetHeight || 0,
        groupName: i === 0 ? 'main' : 'gallery',
        source: 'gallery_selector'
      });
    }
  }

  function extractPageImageEvidence(doc, win) {
    doc = doc || (typeof document !== 'undefined' ? document : null);
    win = win || (typeof window !== 'undefined' ? window : {});
    var baseUrl = (win.location && win.location.href) || '';
    var result = {
      main_image_urls: [],
      gallery_image_urls: [],
      sku_image_urls: [],
      detail_image_urls: [],
      groups: [],
      _seen: {}
    };
    if (!doc || !doc.querySelectorAll) {
      delete result._seen;
      return result;
    }
    collectScriptDetailImages(doc, win, result, baseUrl);
    collectDomDetailImages(doc, result, baseUrl);
    collectSkuImages(doc, result, baseUrl);
    collectGalleryImages(doc, result, baseUrl);
    delete result._seen;
    return result;
  }

  return {
    decodeHtmlEntities: decodeHtmlEntities,
    getOriginalImageUrl: getOriginalImageUrl,
    normalizeImageUrl: normalizeImageUrl,
    isPageChromeAsset: isPageChromeAsset,
    extractImageUrlsFromText: extractImageUrlsFromText,
    extractPageImageEvidence: extractPageImageEvidence
  };
});
